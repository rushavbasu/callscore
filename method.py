"""The "How scoring works" page. Weights, bands, guidance points and examples are read from the scoring code,
so this page cannot quietly drift away from it. Keep the written rules in step with scorecard.measure()."""
import json
import pathlib
from html import escape as e

import charts as ch
import nifty
import plain
import scorecard as sc
from charts import LABELS

# key: (why it matters, [steps], example words)
PARTS = {
    "results": (
        "What already happened is the firmest thing said on a call. A confident tone means little if the figures are going the wrong way.",
        ["Take every sentence from the company's speakers that names a business measure (such as revenue, profit or margin) and also gives a number.",
         "Leave out sentences about the future, and sentences only about costs.",
         "The first direction word decides: in “margins fell even though sales rose” the sentence counts as a fall.",
         "Balance = (rises − falls) ÷ (rises + falls + 3). The +3 stops two or three sentences from looking like a landslide.",
         "This part counts when the call has at least 3 such sentences."],
        "Rise: up, grew, increased, record, improved, higher. Fall: down, declined, decreased, lower, dropped, loss."),
    "outlook": (
        "This is what leaders say about the months ahead. A raised forecast with figures says more than general words.",
        ["Take every sentence about the future (expect, forecast, outlook, next quarter, on track to).",
         "80% of the starting mark is how positive those sentences are, compared with other calls.",
         "20% is the share of them that contain a number, compared with other calls.",
         "Points are then added or taken away for what happened to the company's forecast (table below).",
         "The result is kept between 0 and 100."],
        "expect, anticipate, forecast, guidance, outlook, we will, next quarter, next year, second half."),
    "sentiment": (
        "Word choice shows how comfortable leaders are. Because they almost always sound positive, only sounding more positive than usual earns marks.",
        ["Count positive and negative business words in everything the company's speakers say.",
         "A “not”, “no” or “never” just before a positive word turns it negative (“we did not see strong demand”).",
         "70% of the mark is the balance of positive and negative words.",
         "30% rewards using fewer hedging words per 10,000 words."],
        "Positive: strong, record, growth, momentum, confident. Negative: decline, weak, pressure, challenge, delay. "
        "Hedging: headwinds, softness, uncertainty, cautious, choppy, transitory, too early."),
    "qa": (
        "Prepared speeches are polished in advance. The question session shows what analysts are worried about and how directly leaders answer.",
        ["Pair each analyst question with the answers that follow it.",
         "Half the mark: how few answers contain an avoiding phrase.",
         "Half the mark: how few worried or hedging words the questions contain.",
         "This part counts when the call has at least 3 questions with answers."],
        "“we're not going to comment”, “too early to say”, “we don't guide to that”, “stay tuned”, “remains to be seen”."),
    "drivers": (
        "This shows which areas leaders and analysts talked about as going well, and which as going badly.",
        ["Sort sentences into ten topics (listed below). A topic needs at least 3 sentences to count.",
         "For each topic, count sentences that lean positive and sentences that lean negative.",
         "Topic balance = (positive − negative) ÷ (positive + negative + 3).",
         "Average the balances, giving the topics talked about most the most weight."],
        "demand, pricing, competition, tariffs, supply, regulation, costs, investment, dividends, economy."),
}
MEASURES = {  # raw measure: (part, plain name, lower is better, how to show it)
    "results": ("results", "Balance of rising and falling figures", False, "{:+.2f}"),
    "fwd_tone": ("outlook", "How positive the statements about the future were", False, "{:+.2f}"),
    "fwd_numbers": ("outlook", "Share of future statements with a number", False, "{:.0%}"),
    "tone": ("sentiment", "Balance of positive and negative words", False, "{:+.2f}"),
    "hedging": ("sentiment", "Hedging words per 10,000 words", True, "{:.0f}"),
    "deflect": ("qa", "Share of answers that avoided the question", True, "{:.0%}"),
    "concern": ("qa", "Worried words per 100 words of questions", True, "{:.1f}"),
    "themes": ("drivers", "Average topic balance", False, "{:+.2f}"),
}


def guidance_table():
    rows = "".join(
        f"<tr><th scope=row>{plain.GUIDANCE[g][0]}</th><td>{plain.GUIDANCE[g][1]}</td>"
        f"<td><span class='pill {'good' if p > 0 else 'bad' if p < 0 else 'mid'}'>{p:+d}</span></td></tr>"
        for g, p in sc.GUIDANCE_POINTS.items())
    return f"<div class=scroll><table class='data words-wrap'><thead><tr><th>What the company did</th><th>Meaning</th><th>Points</th></tr></thead><tbody>{rows}</tbody></table></div>"


def bands():
    tops = [100] + [floor - 1 for floor, _ in sc.BANDS[:-1]]
    parts = [(floor, top, name) for (floor, name), top in zip(sc.BANDS, tops)][::-1]
    scale = "".join(f"<div class='{ch.tone((lo + hi) // 2)}' style='flex:{hi - lo + 1}' tabindex=0 data-tip='{name}: {lo} to {hi}. "
                    f"{plain.VERDICT[name].capitalize()}.'><b>{name}</b><span>{lo}–{hi}</span></div>" for lo, hi, name in parts)
    rows = "".join(f"<tr><th scope=row>{ch.badge(name, (lo + hi) // 2)}</th><td>{lo} to {hi}</td><td>{plain.VERDICT[name].capitalize()}.</td></tr>"
                   for lo, hi, name in parts[::-1])
    return (f"<div class=scale>{scale}</div><div class=scroll><table class='data words-wrap'><thead><tr><th>Verdict</th><th>Score</th>"
            f"<th>In everyday words</th></tr></thead><tbody>{rows}</tbody></table></div>")


def part_cards():
    cards = []
    for i, (key, (why, steps, words)) in enumerate(PARTS.items(), 1):
        extra = guidance_table() if key == "outlook" else ""
        if key == "drivers":
            extra = "<div class=scroll><table class='data words-wrap'><thead><tr><th>Topic</th><th>Covers</th></tr></thead><tbody>" + "".join(
                f"<tr><th scope=row>{e(t)}</th><td>{plain.TOPICS[t]}</td></tr>" for t in sc.THEMES) + "</tbody></table></div>"
        cards.append(f"""<section class=card id='part-{key}'><div class='line-flex between'><h2>{i}. {LABELS[key]}</h2>
<span class=chip>{sc.WEIGHTS[key]}% of the score</span></div><div class=weight><i style='width:{sc.WEIGHTS[key] * 4}%'></i></div>
<p><b>Why it counts:</b> {why}</p><p><b>What it measures:</b> {plain.PILLARS[key]}</p>
<details><summary>How it is worked out, step by step</summary><ol>{''.join(f'<li>{s}</li>' for s in steps)}</ol>
<p class='muted small'><b>Example words and phrases:</b> {words}</p></details>
{f'<details><summary>{"Forecast points" if key == "outlook" else "The ten topics"}</summary>{extra}</details>' if extra else ''}</section>""")
    return f"<div class='grid two'>{''.join(cards)}</div>"


def example(c, reference):
    """One company's latest score, worked through."""
    r = c["history"][-1]
    used = sum(sc.WEIGHTS[k] for k in r["pillars"])
    parts = "".join(
        f"<tr><th scope=row>{LABELS[k]}</th><td>{r['pillars'][k]}</td><td>× {sc.WEIGHTS[k]}%</td>"
        f"<td><b>{r['pillars'][k] * sc.WEIGHTS[k] / used:.1f}</b><i class='meter {ch.tone(r['pillars'][k])}' "
        f"style='width:{r['pillars'][k] * sc.WEIGHTS[k] / 25:.0f}%'></i></td></tr>" for k in LABELS if k in r["pillars"])
    strips = []
    for key, (part, name, lower, form) in MEASURES.items():
        if key not in r["raw"]:
            continue
        value = r["raw"][key]
        rank = sc.percentile(value, reference[key])
        rank = 100 - rank if lower else rank
        strips.append(f"<div class=strip-row><div><b>{name}</b><br><span class='muted small'>{LABELS[part]}"
                      f"{' &middot; lower is better' if lower else ''}</span></div>{ch.strip(reference[key], value, form, lower)}"
                      f"<div class=strip-mark><b>{e(form.format(value))}</b><span class='pill {ch.tone(round(rank))}'>beats {rank:.0f}%</span></div></div>")
    points = sc.GUIDANCE_POINTS[r["guidance"]]
    name = nifty.COMPANIES.get(c["symbol"], [c.get("name", c["symbol"])])[0]
    return f"""<p>{e(name)}, call of {plain.date(r['date'])}: forecast reading <b>{plain.GUIDANCE[r['guidance']][0].lower()}</b>
({points:+d} points in the outlook part).</p><h3>Step 1: compare each measure with {len(reference['tone'])} Nifty 100 calls</h3>
<p class='muted small'>Each grey dot is one reference call. The white line is this company. Better is always towards the right.</p>{''.join(strips)}
<h3 style='margin-top:22px'>Step 2: blend the five parts</h3><div class=scroll><table class=data><thead><tr><th>Part</th><th>Mark out of 100</th><th>Weight</th>
<th>Adds to the score</th></tr></thead><tbody>{parts}<tr class=me><th scope=row>Final score</th><td></td><td></td>
<td><b>{r['score']}</b> {ch.badge(r['verdict'], r['score'])}</td></tr></tbody></table></div>
<p class='muted small'>The weights are shared among the parts listed. Rounding can shift the total by a point.</p>"""


def calculator():
    sliders = "".join(
        f"<label class=slider><span>{LABELS[k]} <small>({w}%)</small></span><input type=range min=0 max=100 value=50 "
        f"data-weight={w} aria-label='{LABELS[k]}'><output>50</output></label>" for k, w in sc.WEIGHTS.items())
    levels = ",".join(f"{floor}:{name}" for floor, name in sc.BANDS)
    return (f"<section class=card data-calculator data-bands='{levels}'><div class=calc><div>{sliders}</div>"
            "<div class=result aria-live=polite><b>50</b><span class='badge mid'>Mixed</span></div></div></section>")


def proof():
    """The latest share price test, as saved by backtest.py."""
    path = pathlib.Path(__file__).parent / "data" / "backtest.json"
    if not path.exists():
        return ""
    t = json.loads(path.read_text(encoding="utf-8"))
    rows = "".join(f"<tr><th scope=row>{g['name']}</th><td>{g['calls']}</td><td>{ch.pill(g['d1'])}</td><td>{ch.pill(g['d5'])}</td>"
                   f"<td>{g['beat']:.0%}</td></tr>" for g in t["groups"])
    one, five = t["link"]["d1"], t["link"]["d5"]
    clear = [name for name, x in (("after 1 day", one), ("after 5 days", five)) if x["chance"] < 0.05]
    verdict = (f"A link stronger than luck explains showed up {' and '.join(clear)}." if clear else
               "No link stronger than luck explains showed up.")
    return f"""<h2 class=part id=proof>Share prices after the calls</h2><section class=card><p>Tested on {plain.date(t['run'])} on {t['calls']} calls by
{t['companies']} companies, held from {plain.date(t['from'])} to {plain.date(t['to'])}. Each figure is the share price move minus the Nifty 50 index move.</p>
<div class=scroll><table class=data><thead><tr><th>Verdict</th><th>Calls</th><th>Average after 1 day</th><th>Average after 5 days</th>
<th>Beat the index over 5 days</th></tr></thead><tbody>{rows}</tbody></table></div>
<p><b>Result:</b> the link between score and price move (correlation) was {one['correlation']:+.2f} after 1 day and {five['correlation']:+.2f} after
5 days, on a scale where 0 is no link and 1 is a perfect one. {verdict} The score describes the call; it is not a reason to buy or sell shares.</p></section>"""


def body(companies):
    reference = sc.reference()
    options = "".join(f"<option value='{e(c['symbol'])}'>{e(nifty.COMPANIES.get(c['symbol'], [c.get('name', c['symbol'])])[0])}</option>" for c in companies)
    examples = "".join(f"<div data-option='{e(c['symbol'])}'{' hidden' if i else ''}>{example(c, reference)}</div>"
                       for i, c in enumerate(companies))
    flow = "".join(f"<li><b>{head}</b><span>{text}</span></li>" for head, text in (
        ("Read", "The transcript is turned into a list of who said what."),
        ("Separate", "Company speakers, analysts and the phone operator are told apart. Legal warnings are ignored."),
        ("Measure", "Eight things are counted, such as rising figures, hedging words and avoided questions."),
        ("Compare", "Each count is ranked against the same count from other Nifty 100 calls."),
        ("Blend", "Five parts are combined by weight into one score out of 100."),
        ("Explain", "The score gets a verdict, with the quotes behind it.")))
    weights = ch.metric_bars([(LABELS[k], w, f"{w}%", "mid", False, f"{LABELS[k]}: {w}%") for k, w in sc.WEIGHTS.items()], full=100)
    jumps = "".join(f"<a href='#{k}'>{t}</a>" for k, t in (("big", "The idea"), ("parts", "Five parts"), ("rank", "Ranking"),
                    ("worked", "Worked example"), ("try", "Try it"), ("verdicts", "Verdicts"), ("proof", "Share prices"), ("limits", "What it measures")))
    return f"""<h1>How scoring works</h1>
<p class=sub>Every rule behind the score out of 100, and why it is there.</p><nav class=jumps aria-label='On this page'>{jumps}</nav>
<h2 class=part id=big>The idea</h2><p class=intro>Company leaders nearly always sound upbeat. So the question is not “did they sound positive?”
but “did this call look better or worse than a normal one?” That is why <b>50 means usual</b>, higher is better than usual and lower is worse.
The same fixed rules score every company; no human opinion or AI model decides a score.</p><ol class=flow>{flow}</ol>
<section class=card><h2>How much each part counts</h2>{weights}<p class='muted small'>Past results and the outlook count most because they are the
closest to hard facts. Tone, questions and topics add colour and are easier to polish. The weights were chosen before the scores
were compared with share prices, and have not been changed since.</p></section>
<h2 class=part id=parts>The five parts</h2><p class=intro>Open a card to see the exact steps.</p>{part_cards()}
<h2 class=part id=rank>Why marks are ranks</h2><section class=card><p>A raw count means nothing by itself. Is 30 hedging words per 10,000 a lot?
The only way to know is to compare. A mark of 70 means the call did better on that measure than about 70 out of 100 comparison calls.
The comparison set is {len(reference['tone'])} calls by Nifty 100 companies. For hedging words, avoided answers and worried questions, fewer is better,
so the rank is flipped.</p></section>
<h2 class=part id=worked>A worked example</h2><section class=card data-choose><label for=pick>Choose a company</label>
<select id=pick>{options}</select>{examples}</section>
<h2 class=part id=try>Try it yourself</h2><p class=intro>Move the sliders to see how the five parts combine.</p>{calculator()}
<h2 class=part id=verdicts>What the verdicts mean</h2><section class=card>{bands()}</section>
<section class=card style='margin-top:18px'><h2>How calls are linked together</h2><ul>
<li>A topic is <b>good news</b> when clearly more of its sentences are positive than negative (balance of 0.20 or more).</li>
<li>It is a <b>worry</b> when the balance is below 0.05 and at least one sentence is negative. Even a mild lean counts, because companies sound positive by default.</li>
<li>A worry is flagged as lasting when it appears in two or more calls in a row, new when it was absent last time, and faded when it has gone.</li>
<li>The main reason for a rise or fall is the part whose weighted mark moved the most.</li></ul></section>
{proof()}
<h2 class=part id=limits>What the score measures</h2><section class=card><ul>
<li>It measures the words used on the call: figures quoted, forecasts, word choice, questions and topics.</li>
<li>Banks use words such as “loss” as part of their business, so a bank's own earlier calls are its fairest comparison.</li>
<li>The written summaries of the latest calls were prepared by an AI model from each transcript, and each page links to that transcript.</li>
<li>It is not investment advice.</li></ul></section>"""
