"""The "against its industry" section of a company page: summary, charts and a table."""
from html import escape as e

import charts as ch
import peers
import prices


def shown(key, row, market):
    """One metric as readers should see it."""
    value = row[key]
    if value is None:
        return "loss-making" if key == "pe" and row.get("loss") else "\u2013"
    if key == "score":
        return str(value)
    if key in peers.PERCENT:
        return f"{value * 100:+.1f}%" if key != "margin" else f"{value * 100:.1f}%"
    if key == "pe":
        return f"{value:.1f}×"
    return ch.compact(value, row["currency"])


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def summary(c, me):
    """Plain sentences: where the company is ahead of and behind the middle of its group."""
    ahead, behind = [], []
    for key, (title, _, better) in peers.METRICS.items():
        place = better and peers.standing(c["rows"], c["symbol"], key)
        if place:
            gap = me[key] - place[2]
            if abs(gap) > 1e-9:
                (ahead if gap > 0 else behind).append(title.lower())
    parts = []
    if ahead:
        parts.append(f"{me['name']} is ahead of the middle of its group on: {', '.join(ahead)}.")
    if behind:
        parts.append(f"It is behind on: {', '.join(behind)}.")
    return " ".join(parts) or f"{me['name']} is level with the middle of its group."


def tiles(c, me):
    out = []
    for key in ("year", "growth", "margin", "value"):
        title, meaning, better = peers.METRICS[key]
        place = peers.standing(c["rows"], c["symbol"], key)
        if not place:
            continue
        rank, count, middle = place
        kind = "mid" if not better or abs(me[key] - middle) < 1e-9 else "good" if me[key] > middle else "bad"
        word = {"good": "&#9650; Ahead of the middle", "bad": "&#9660; Behind the middle", "mid": "&#9679; "}[kind]
        if kind == "mid":
            word += "Middle of the group" if better else "Size, not a rating"
        out.append(f"<div class='card tile' data-tip='{e(meaning)}'><span>{title}</span><b>{e(shown(key, me, c['market']))}</b>"
                   f"<small>{ordinal(rank)} {'largest' if key == 'value' else 'highest'} of {count} &middot; middle: {e(shown(key, {**me, key: middle}, c['market']))}</small>"
                   f"<span class='badge {kind}'>{word}</span></div>")
    return f"<div class='grid tiles'>{''.join(out)}</div>"


def metric_card(c, key):
    title, meaning, _ = peers.METRICS[key]
    have = sorted((r for r in c["rows"] if r[key] is not None), key=lambda r: -r[key])
    if len(have) < 2:
        return ""
    middle = peers.standing(c["rows"], have[0]["symbol"], key)[2]
    signed = key in ("year", "month", "growth", "margin")
    items = [(r["name"], r[key], shown(key, r, c["market"]),
              ("good" if r[key] >= 0 else "bad") if signed else ch.tone(r[key]) if key == "score" else "mid",
              r["symbol"] == c["symbol"], f"{r['name']}: {shown(key, r, c['market'])}") for r in have]
    losses = [r["name"] for r in c["rows"] if key == "pe" and r[key] is None and r.get("loss")]
    note = f"<p class='muted small'>Making a loss, so no ratio: {e(', '.join(losses))}.</p>" if losses else ""
    return (f"<section class=card><h3>{title}</h3><p class='muted small'>{meaning}</p>"
            f"{ch.metric_bars(items, middle, shown(key, {**have[0], key: middle}, c['market']))}{note}</section>")


def table(c):
    heads = "".join(f"<th data-tip='{e(meaning)}'><button>{title}</button></th>" for title, meaning, _ in peers.METRICS.values())
    scale = {key: max((abs(r[key]) for r in c["rows"] if r[key] is not None), default=0) or 1 for key in peers.METRICS}
    best = {key: max((r[key] for r in c["rows"] if r[key] is not None), default=None) for key, v in peers.METRICS.items() if v[2]}
    rows = []
    for r in c["rows"]:
        cells = []
        for key in peers.METRICS:
            value, text = r[key], shown(key, r, c["market"])
            if value is None:
                cells.append(f"<td data-v='' class=muted>{text}</td>")
                continue
            kind = ("good" if value >= 0 else "bad") if key in peers.PERCENT else ch.tone(value) if key == "score" else "mid"
            star = "<span class=star title='Highest in the group'>&#9733;</span> " if best.get(key) == value else ""
            arrow = ("&#9650; " if value >= 0 else "&#9660; ") if key in peers.PERCENT and key != "margin" else ""
            cells.append(f"<td data-v='{value}'>{star}{arrow}{e(text)}<i class='meter {kind}' style='width:{abs(value) / scale[key] * 100:.0f}%'></i></td>")
        link = f"<a href='{e(r['symbol'])}.html'>{e(r['name'])}</a>" if r["score"] is not None else e(r["name"])
        me = r["symbol"] == c["symbol"]
        rows.append(f"<tr{' class=me' if me else ''}><th scope=row data-v='{e(r['name'])}'>{link}"
                    f"{' <span class=chip>this company</span>' if me else ''}</th>{''.join(cells)}</tr>")
    return (f"<div class=scroll><table class='data sortable compact'><thead><tr><th><button>Company</button></th>{heads}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>")


def section(c):
    me = next(r for r in c["rows"] if r["symbol"] == c["symbol"])
    names = {r["symbol"]: r["name"] for r in c["rows"]}
    races = [(key, label, ch.race(c["series"], c["symbol"], names, days)) for key, label, days in
             (("y", "1 year", 365), ("h", "6 months", 182), ("q", "3 months", 91))] if c["symbol"] in c["series"] else []
    races = [r for r in races if r[2]]
    race = ""
    if races:
        buttons = "".join(f"<button data-tab='{k}'{' class=on' if not i else ''}>{label}</button>" for i, (k, label, _) in enumerate(races))
        panels = "".join(f"<div data-panel='{k}'{' hidden' if i else ''}>{chart}</div>" for i, (k, _, chart) in enumerate(races))
        keys = "".join(f"<button class='key{' on' if s == c['symbol'] else ''}' data-hl='{e(s)}' aria-pressed=false>{e(n)}</button>"
                       for s, n in names.items() if s in c["series"])
        race = (f"<section class=card style='margin-bottom:18px' data-tabs data-highlight><div class='line-flex between'>"
                f"<h2>Share price race</h2><div class=filters style='margin:0'>{buttons}</div></div>"
                f"<p class='muted small'>Every company starts at 0% on the left, so the lines show which share price grew or shrank the most. "
                f"The white line is {e(me['name'])}. Click a name to pick out another company.</p>"
                f"<div class=keys>{keys}</div>{panels}</section>")
    cards = "".join(metric_card(c, key) for key in peers.METRICS)
    note = f" {c['note']}" if c["note"] else ""
    return f"""<h2 class=part id=industry>How it compares with its industry</h2>
<p class=intro>{e(me['name'])} next to {len(c['rows']) - 1} other companies in <b>{e(c['group'])}</b>.{e(note)} Share prices update hourly
and company figures daily.</p>
<p class=lead>{e(summary(c, me))}</p>{tiles(c, me)}{race}
<div class='grid three'>{cards}</div>
<section class=card><h2>Side by side</h2><p class='muted small'>Click a column heading to sort. &#9733; marks the highest figure where higher is
generally better. Point at a heading to see what it means. The thin bar under each figure shows its size next to the others.</p>{table(c)}
<p class='muted small'>Source: Yahoo Finance. Company figures are the latest it publishes.</p></section>"""
