"""The company page and the shared page frame. All outside text is escaped.
The dashboard lives in dashboard.py."""
import datetime as dt
import pathlib
from html import escape as e

import charts as ch
import plain
import prices
import scorecard as sc
from charts import LABELS

HERE = pathlib.Path(__file__).parent
CSS = (HERE / "ui.css").read_text(encoding="utf-8")
# wrapped so its names cannot clash with a page's own script (the upload form has one)
SCRIPT = "(() => {" + (HERE / "ui.js").read_text(encoding="utf-8") + "})();"
# runs before the page paints, so the chosen look never flashes the other one first
THEME = ("try{var t=localStorage.getItem('theme')}catch(e){}"
         "document.documentElement.dataset.theme=t||(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark')")
ICONS = {"dash": "<path d='M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z'/>",
         "method": "<path d='M5 4h14v16H5zM8 9h8M8 13h8M8 17h5' fill='none' stroke-width='2'/>",
         "upload": "<path d='M12 16V5M7 9l5-5 5 5M5 19h14' fill='none' stroke-width='2'/>"}
NAV = (("dash", "index.html", "Dashboard"), ("method", "method.html", "How scoring works"), ("upload", "upload", "Score a new call"))
STATIC = False  # True when building the public site: no upload page, and no server to ask for status
GUIDANCE = {"raised": "good", "lowered": "bad", "withdrawn": "bad", "reaffirmed": "mid", "provided": "mid", "not provided": "mid"}
ARROWS = {"raised": "&#9650; ", "lowered": "&#9660; ", "withdrawn": "&#9660; ", "reaffirmed": "&#9679; "}


def page(title, body, active="", live=None):
    """live: time of the market data (seconds since 1970) for pages served by the app; None for a saved copy."""
    links = "".join(f"<a href='{href}'{' class=on aria-current=page' if active == key else ''}>"
                    f"<svg viewBox='0 0 24 24' aria-hidden=true>{ICONS[key]}</svg><span>{name}</span></a>" for key, href, name in NAV if not (STATIC and key == "upload"))
    badge = (f"<span id=live class=chip data-version={int(live)}{' data-status=version.json' if STATIC else ''} role=status><i></i><b>Live</b><span></span></span>" if live
             else "<span class=chip>Saved copy</span>")
    reload = " data-reload=1" if live and active != "upload" else ""
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{e(title)}</title><script>{THEME}</script><style>{CSS}</style></head><body{reload}>"
            f"<nav class=top><a class=brand href='index.html' aria-label='CallScore home'><i></i><span>CallScore</span></a>{links}"
            f"<div class=tools>{badge}<button id=theme type=button aria-label='Switch between light and dark'></button></div></nav>"
            f"<main>{body}</main><div id=tip role=tooltip></div><div id=offline role=alertdialog aria-live=assertive hidden><div><h2></h2><p></p></div></div>"
            f"<script>{SCRIPT}</script></body></html>")


def guidance_chip(g):
    text, meaning = plain.GUIDANCE[g]
    shown = f"data-tip='{e(meaning)}'>{ARROWS.get(g, '')}{text}</span>"
    return f"<span class='badge {GUIDANCE[g]}' {shown}" if g in ARROWS else f"<span class=chip {shown}"


def source(url, text="Read the full transcript"):
    """A link to where a call came from. Only web addresses are linked."""
    return (f"<a class=source href='{e(url)}' target=_blank rel='noopener noreferrer'>{text} &#8599;</a>"
            if url.startswith(("https://", "http://")) else "")


# ---------- reading the results ----------
def drivers(r):
    """(good news, worries) as topic names, strongest first. Near-even topics are neither."""
    t = r["themes"]
    good = sorted((n for n in t if ch.stance(t[n]) == "good"), key=lambda n: -t[n]["net"])
    bad = sorted((n for n in t if ch.stance(t[n]) == "bad"), key=lambda n: t[n]["net"])
    return good, bad


def streak(history, theme, side):
    """How many calls in a row, ending with the latest, had this topic on this side (0 good, 1 bad)."""
    n = 0
    for r in reversed(history):
        if theme not in drivers(r)[side]:
            break
        n += 1
    return n


def connections(history):
    """[(kind, headline, text)] saying how the calls link together. history is oldest first."""
    if len(history) < 2:
        return []
    now, before = history[-1], history[-2]
    scores = [r["score"] for r in history]
    step, whole = scores[-1] - scores[-2], scores[-1] - scores[0]
    if max(scores) - min(scores) < 8:
        shape, kind, means = "Steady", "mid", "The calls were much alike."
    elif all(b >= a - 2 for a, b in zip(scores, scores[1:])):
        shape, kind, means = "Getting better", "good", "Each call was as good as or better than the one before."
    elif all(b <= a + 2 for a, b in zip(scores, scores[1:])):
        shape, kind, means = "Getting worse", "bad", "Each call was the same as or worse than the one before."
    else:
        shape, kind = "Up and down", "good" if step >= 8 else "bad" if step <= -8 else "mid"
        means = "The calls swung both ways."
    path = " &rarr; ".join(map(str, scores))
    direction = "the same as" if not whole else f"{abs(whole)} points {'higher' if whole > 0 else 'lower'} than"
    out = [(kind, f"{shape} over {len(history)} calls",
            f"Scores from oldest to newest: {path}. The latest is {direction} the oldest shown. {means}")]
    shared = [k for k in now["pillars"] if k in before["pillars"]]
    if shared and abs(step) >= 3:
        move = (max if step > 0 else min)(shared, key=lambda k: sc.WEIGHTS[k] * (now["pillars"][k] - before["pillars"][k]))
        out.append(("good" if step > 0 else "bad", f"Biggest reason for the latest {'rise' if step > 0 else 'fall'}",
                    f"&ldquo;{e(LABELS[move])}&rdquo; moved from {before['pillars'][move]} to {now['pillars'][move]} out of 100. "
                    f"This part looks at: {plain.PILLARS[move][0].lower()}{plain.PILLARS[move][1:]}"))
    trail = "".join(f"<br>{e(plain.period(r))}: {plain.GUIDANCE[r['guidance']][0].lower()}" for r in history)
    changed = [r for r in history if r["guidance"] in ("raised", "lowered", "withdrawn")]
    out.append(("mid" if not changed else GUIDANCE[changed[-1]["guidance"]], "The company's own forecast, call by call", trail[4:]))
    good, bad = drivers(now)
    _, old_bad = drivers(before)
    lasting = [t for t in bad if streak(history, t, 1) >= 2]
    new = [t for t in bad if t not in lasting]
    faded = [t for t in old_bad if t not in bad]
    for head, topics, side, text in (("Worries that have stayed", lasting, "bad", "came up as a worry on this call and the one before."),
                                     ("New worries", new, "bad", "came up as a worry on this call and not on the one before."),
                                     ("Worries that have faded", faded, "good", "was a worry on the call before and not on this one.")):
        if topics:
            out.append((side, head, "<br>".join(f"<b>{e(t)}</b> ({plain.TOPICS[t]}) {text}" for t in topics[:4])))
    steady = [t for t in good if streak(history, t, 0) >= 3]
    if steady:
        out.append(("good", "Steady strengths",
                    f"{e(plain.listing(steady[:4]))} sounded like good news on at least the last three calls."))
    return out


# ---------- company page ----------
def tile(label, value, note=""):
    return f"<div class='card tile'><span>{label}</span><b>{value}</b><small>{note}</small></div>"


def bullets(items):
    return "<ul class=points>" + "".join(f"<li>{plain.gloss(e(x))}</li>" for x in items) + "</ul>"


def said(items):
    """Sentences from the call itself, used when there is no written summary."""
    return "".join(f"<blockquote>&ldquo;{plain.gloss(e(q['text']))}&rdquo;<cite>{e(q['speaker'])}</cite></blockquote>" for q in items)


def explained(r, summary):
    """The latest call: what happened that led to its score."""
    good, bad = drivers(r)
    why = summary["why"] if summary else plain.facts(r, good, bad)
    blocks = [f"<article class='card wide-card'><h3>What happened</h3><p class=lead>{plain.gloss(e(why))}</p></article>"]
    if summary:
        for head, key, kind in (("What went well", "good", "good"), ("What went badly", "bad", "bad"), ("What the company plans", "plans", "mid")):
            if summary.get(key):
                blocks.append(f"<article class='card edge {kind}'><h3>{head}</h3>{bullets(summary[key])}</article>")
        if summary.get("asked"):
            rows = "".join(f"<dt>{plain.gloss(e(q))}</dt><dd>{plain.gloss(e(a))}</dd>" for q, a in summary["asked"])
            blocks.append(f"<article class='card edge mid'><h3>What analysts asked, and the replies</h3><dl class=asked>{rows}</dl></article>")
    else:
        for head, key, kind in (("Figures that went up", "good_numbers", "good"), ("Figures that went down", "bad_numbers", "bad"),
                                ("What they said about the months ahead", "outlook_quotes", "mid"),
                                ("What analysts asked", "worries", "mid")):
            if r[key]:
                blocks.append(f"<article class='card edge {kind}'><h3>{head}</h3>{said(r[key][:3])}</article>")
    return f"<div class='grid two'>{''.join(blocks)}</div>"


def price_section(name, history, market):
    """Share price chart, then how far the price has moved since each call."""
    if not market:
        return ""
    days, currency = market["days"], market["currency"]
    rows = [(r, prices.since(days, r["date"]), prices.since(market["market_days"], r["date"])) for r in history if r.get("date")]
    rows = [(r, s, m) for r, s, m in rows if s and m]
    ago = lambda n: str(dt.date.fromisoformat(days[-1][0]) - dt.timedelta(days=n))
    asof = plain.date(days[-1][0])
    money = lambda v: ch.money(v, currency)
    marks = [(r["date"], plain.period(r)) for r, _, _ in rows]
    first = str(dt.date.fromisoformat(rows[0][0]["date"]) - dt.timedelta(days=45)) if rows else ago(365)
    ranges = ([("calls", "Since first call", first)] if rows else []) + [("y", "1 year", ago(365)), ("h", "6 months", ago(182)),
                                                                         ("q", "3 months", ago(91)), ("all", "5 years", days[0][0])]
    buttons = "".join(f"<button data-tab={key}{' class=on' if not i else ''}>{text}</button>" for i, (key, text, _) in enumerate(ranges))
    charts = "".join(f"<div data-panel={key}{' hidden' if i else ''}>{ch.price_chart([d for d in days if d[0] >= start], marks, currency)}</div>"
                     for i, (key, _, start) in enumerate(ranges))
    chart = (f"<section class=card data-tabs><div class='line-flex between'><h2>Share price over time</h2>"
             f"<span class=chip>Latest: {money(days[-1][1])} on {asof}</span></div><div class=filters role=group aria-label='Time range'>{buttons}</div>{charts}"
             + ("<p class='muted small'>Each numbered dashed line is an earnings call. Point at the chart to read the price on any day.</p>" if rows else "")
             + "</section>")
    head = "<h2 class=part id=price>The share price</h2><p class=intro>A share is a small slice of ownership in a company. Its price is what investors pay for one slice."
    if not rows:
        return f"{head}</p>{chart}"

    bars, table = [], []
    widest = max(abs(x["change"]) for _, s, m in rows for x in (s, m)) or 1
    for n, (r, s, m) in reversed(list(enumerate(rows, 1))):
        for label, x, kind in ((f"Call {n}: {plain.period(r)}", s, "good" if s["change"] >= 0 else "bad"),
                               (f"{market['market_name']}, same days", m, "mid")):
            tip = f"{label}: {plain.percent(x['change'])} from {plain.date(x['base_date'])} to {asof}"
            bars.append((label, x["change"] / widest, tip, None, plain.percent(x["change"]), kind))
        gap = (s["change"] - m["change"]) * 100
        verdict = ("<span class='pill mid'>&#9679; About the same</span>" if abs(gap) < 1 else
                   f"<span class='pill {'good' if gap > 0 else 'bad'}'>{'&#9650;' if gap > 0 else '&#9660;'} {abs(gap):.1f} points "
                   f"{'better' if gap > 0 else 'worse'}</span>")
        week = ch.pill(s["week"]) if s["week"] is not None else "<span class='pill mid'>too soon</span>"
        table.append(f"<tr><th scope=row data-v={n}>Call {n}: {e(plain.period(r))}<br><span class='muted small'>{plain.date(r['date'])}</span></th>"
                     f"<td data-v={r['score']}><b>{r['score']}</b> {ch.badge(r['verdict'], r['score'])}</td>"
                     f"<td data-v={s['base']}>{money(s['base'])} &rarr; <b>{money(s['now'])}</b></td>"
                     f"<td data-v={s['change']}>{ch.pill(s['change'])}</td><td data-v={m['change']}>{ch.pill(m['change'])}</td>"
                     f"<td data-v={gap}>{verdict}</td><td data-v='{'' if s['week'] is None else s['week']}'>{week}</td></tr>")
    heads = (("Earnings call", "Numbered as on the price chart."), ("Call score", "This call's score out of 100."),
             ("Price then &rarr; now", "Closing price just before the call, and the latest price."),
             ("Share price change", "How much the price has moved since just before the call."),
             (f"{e(market['market_name'])} change", "How much the whole market moved over the same days."),
             ("Against the market", "The company's change minus the market's change."),
             ("First week", "Move over the first five trading days after the call."))
    columns = "".join(f"<th data-tip='{tip}'><button>{title}</button></th>" for title, tip in heads)
    latest, stock, whole = rows[-1]
    return f"""{head} {e(plain.price(stock, whole, name, market['market_name'], latest['date']))}
Many things move a share price, not only the call.</p>{chart}
<section class=card><h2>Change in share price since each call</h2>
<p class='muted small'>From the closing price just before each call to {asof}. The second bar in each pair is the {e(market['market_name'])}, an index of
{e(market['market_about'])}, over the same days. Bars to the right are rises; bars to the left are falls.</p>
<div class=wide>{ch.diverging(bars)}</div>
<div class=scroll><table class='data sortable'><thead><tr>{columns}</tr></thead><tbody>{''.join(table)}</tbody></table></div>
<p class='muted small'>Click a column heading to sort. Prices: Yahoo Finance daily closing prices, refreshed hourly; today's figure changes
while the market is open. Dividends are left out.</p></section>"""


def previous_card(r, older):
    good, bad = drivers(r)
    story = f"Score {r['score']} out of 100 ({r['verdict'].lower()}): {plain.VERDICT[r['verdict']]}. {plain.facts(r, good, bad)}"
    return f"""<article class=card><div class='line-flex between'><div><h3>{e(plain.period(r))}</h3><span class='muted small'>{'Call of ' + plain.date(r['date']) if r.get('date') else ''}</span></div>
<span class=num>{r['score']}</span></div><p class=line-flex>{ch.badge(r['verdict'], r['score'])}{ch.delta(r['score'] - older['score']) if older else ''}{guidance_chip(r['guidance'])}</p>
<p>{plain.gloss(e(story))}</p>{source(r.get('url', ''))}</article>"""


def pillar_notes(pillars):
    return "<dl class=notes>" + "".join(
        f"<div><dt>{e(LABELS[k])}: {pillars[k]} &middot; {plain.level(pillars[k])} <span class='muted small'>(weight {sc.WEIGHTS[k]})</span></dt>"
        f"<dd>{plain.PILLARS[k]}</dd></div>" for k in LABELS if k in pillars) + "</dl>"


def company(title, history, subtitle="", about="", market=None, industry="", summary=None):
    """history: scored calls oldest first, the last one featured; empty if the company has no transcripts.
    market: share prices from prices.for_company(). industry: ready-made comparison section.
    summary: the written summary of the latest call, or None."""
    now = history[-1] if history else None
    before = history[-2] if len(history) > 1 else None
    if summary and (not now or summary["date"] != now.get("date")):
        summary = None  # written about a different call
    share = price_section(title, history, market)
    quote = ""
    if market and len(market["days"]) > 1:
        (_, previous), (asof, close) = market["days"][-2:]
        quote = (f"<p class=line-flex><span class=chip>Share price: <b>{ch.money(close, market['currency'])}</b> on {plain.date(asof)}</span>"
                 f"{ch.pill(close / previous - 1, ' on the day')}</p>")
    top = (f"<p class=small><a href='index.html'>&larr; All companies</a></p><header class=title><h1>{e(title)}</h1>"
           + (f"<p class=about>{e(about)}</p>" if about else "") + (f"<p class=sub>{e(subtitle)}</p>" if subtitle else "") + f"{quote}</header>")

    body, hero, story = "", "", ""
    if now:
        good, bad = drivers(now)
        short = summary["short"] if summary else plain.facts(now, good, bad)
        label = f"Latest call: {e(plain.period(now))}{' &middot; ' + plain.date(now['date']) if now.get('date') else ''}"
        hero = f"""<section class='card hero'>{ch.ring(now['score'])}<div>
<p class=line-flex style='margin-top:0'><span class=chip>{label}</span>{ch.badge(now['verdict'], now['score'])}{ch.delta(now['score'] - before['score']) if before else ''}{guidance_chip(now['guidance'])}</p>
<h2>The short version</h2><p class=lead>{plain.gloss(e(short))}</p>{source(now.get('url', ''), 'Read this call')}</div></section>"""
        asked = now["questions"] >= 3
        tiles = ((tile("Figures up / down", f"{now['results_up']} / {now['results_down']}", "figures leaders quoted") if "results" in now["pillars"] else "")
                 + tile("Careful words", f"{now['hedges_per_10k']:.0f}", "in every 10,000 words")
                 + (tile("Analyst questions", now["questions"], "asked on the call")
                    + tile("Answers avoided", round(now["raw"].get("deflect", 0) * now["questions"]), "replies with no direct answer") if asked else ""))
        if before:
            themes = [n for n in sc.THEMES if sum(n in r["themes"] for r in history) >= 2]
            grid = ch.heatmap([plain.period(r) for r in history], [(n, [r["themes"].get(n) for r in history]) for n in themes])
            threads = "".join(f"<li class={kind}><b>{e(head)}</b><div class=small>{detail}</div></li>" for kind, head, detail in connections(history))
            cards = "".join(previous_card(r, history[i - 1] if i else None) for i, r in reversed(list(enumerate(history[:-1]))))
            story = f"""<h2 class=part id=history>How the calls connect</h2>
<section class=card><ul class=threads>{threads}</ul></section>
<section class=card><h2>Topics, call by call</h2>{grid}<p class='muted small'>Each square shows how a topic sounded on that call. Point at a square for details.</p></section>
<h2 class=part>Earlier calls, newest first</h2><div class='grid timeline'>{cards}</div>"""
        theme_items = [(n, t["net"], f"{n} ({plain.TOPICS[n]}): {t['n_good']} positive and {t['n_bad']} negative sentences out of {t['mentions']}",
                        None, {"good": "good", "bad": "worry", "mid": "even"}[ch.stance(t)], ch.stance(t))
                       for n, t in sorted(now["themes"].items(), key=lambda kv: -kv[1]["net"])]
        body = f"""<h2 class=part id=explained>The latest call, explained</h2>{explained(now, summary)}<div class='grid tiles'>{tiles}</div>
<h2 class=part id=score>How the score is made up</h2>
<p class=intro>Each part is compared with calls by other Nifty 100 companies: 50 is usual, higher is better.</p>
<div class='grid two'><section class=card><h2>The parts of this score</h2>{ch.pillar_bars(now['pillars'], before and before['pillars'])}{pillar_notes(now['pillars'])}</section>
<section class=card><h2>Score for each call</h2>{ch.trend([(plain.period(r), r['score']) for r in history])}
<h2>How upbeat or careful the leaders sounded</h2>{ch.tone_mix(now['tone_mix'])}
<h2>How each topic sounded</h2>{ch.diverging(theme_items)}
<p class='muted small'>Bars to the right: more positive than negative sentences. Bars to the left: the reverse.</p></section></div>{story}"""

    words = plain.glossary(hero + body + industry)
    jumps = "".join(f"<a href='#{key}'>{text}</a>" for key, text, there in
                    (("price", "Share price", share), ("explained", "Latest call", body), ("score", "The score", body),
                     ("history", "Over time", story), ("industry", "Against rivals", industry), ("words", "Word list", words)) if there)
    return f"""{top}{hero}<nav class=jumps aria-label='On this page'>{jumps}</nav>{share}{body}{industry}
{f'<h2 class=part id=words>Word list</h2><section class=card><dl class=words>{words}</dl></section>' if words else ''}
<p class=foot>Scores come from fixed rules applied to the words said on each call{'; the summary of the latest call was written from its transcript by an AI model' if summary else ''}.
This is not investment advice.</p>"""
