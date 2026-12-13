"""Small inline SVG/HTML charts. No chart library. Every text value passed in is escaped here.

Green and red mark good and bad, light purple-blue marks neutral. Colour never carries meaning alone:
each coloured mark also has a number, a symbol or a word beside it. Palette checked for colour-blind
separation on black with the dataviz validator.
"""
import bisect, datetime as dt, math
from html import escape as e

LABELS = {"results": "Recent business results", "outlook": "What they expect next", "sentiment": "How confident leaders sounded",
          "qa": "How the question session went", "drivers": "Good and bad news topics"}
SYMBOLS = {"USD": "$", "INR": "\u20b9", "": ""}


def money(value, currency, places=2):
    return f"{SYMBOLS.get(currency, currency + ' ')}{value:,.{places}f}"


def stance(theme):
    """How a theme reads on one call: the single rule used by the text, the grid and the bars."""
    if theme["net"] >= 0.2 and theme["good"]:
        return "good"
    # Companies sound positive by default, so even a mild negative lean counts as pressure.
    return "bad" if theme["net"] < 0.05 and theme["bad"] else "mid"


def tone(score):
    return "good" if score >= 57 else "bad" if score <= 43 else "mid"


def badge(verdict, score):
    t = tone(score)
    icon = {"good": "&#9650;", "bad": "&#9660;", "mid": "&#9679;"}[t]
    return f"<span class='badge {t}'><i>{icon}</i>{e(verdict)}</span>"


def delta(change):
    if change is None:
        return "<span class=delta>first call</span>"
    if abs(change) < 3:
        return f"<span class='delta mid'>&#9679; {change:+d}</span>"
    return f"<span class='delta {'good' if change > 0 else 'bad'}'>{'&#9650;' if change > 0 else '&#9660;'} {change:+d}</span>"


def ring(score):
    c = 2 * 3.14159265 * 52
    return (f"<svg class=ring viewBox='0 0 120 120' role=img aria-label='Score {score} out of 100'>"
            f"<circle cx=60 cy=60 r=52 class=track />"
            f"<circle cx=60 cy=60 r=52 class='arc {tone(score)}' stroke-dasharray='{c * score / 100:.1f} {c:.1f}' transform='rotate(-90 60 60)'/>"
            f"<text x=60 y=66 class=big>{score}</text><text x=60 y=86 class=small>out of 100</text></svg>")


def short_period(label):
    """'July to September 2026' -> 'Jul-Sep 26', so that four of them fit under a narrow chart."""
    words = label.split()
    return f"{words[0][:3]}\u2013{words[2][:3]} {words[3][2:]}" if len(words) == 4 and words[1] == "to" else label


def trend(points):
    """points: [(label, score)] oldest first."""
    w, h, left, right, top, bottom = 640, 250, 48, 24, 20, 34
    x = lambda i: left + 40 + i * (w - left - right - 80) / max(len(points) - 1, 1)
    y = lambda v: top + (100 - v) * (h - top - bottom) / 100
    grid = "".join(f"<line x1={left} x2={w - right} y1={y(v):.1f} y2={y(v):.1f} class={'base' if v == 50 else 'grid'} />"
                   f"<text x={left - 8} y={y(v) + 4:.1f} class=tick text-anchor=end>{v}</text>" for v in (0, 25, 50, 75, 100))
    line = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, (_, v) in enumerate(points))
    dots = "".join(
        f"<g tabindex=0 data-tip='{e(l)}: {v} out of 100'><circle cx={x(i):.1f} cy={y(v):.1f} r=16 fill=transparent />"
        f"<circle cx={x(i):.1f} cy={y(v):.1f} r=6 class='dot {tone(v)}'/>"
        f"<text x={x(i):.1f} y={y(v) - 13:.1f} class=value>{v}</text></g>"
        f"<text x={x(i):.1f} y={h - 10} class=tick text-anchor=middle>{e(short_period(l))}</text>" for i, (l, v) in enumerate(points))
    return (f"<svg class=chart viewBox='0 0 {w} {h}' role=img aria-label='Score by quarter'>{grid}"
            f"<text x={w - right} y={y(50) - 6:.1f} class=tick text-anchor=end>typical call = 50</text>"
            f"<polyline points='{line}' class=line />{dots}</svg>")


def price_chart(days, calls, currency):
    """days: [(iso date, close)] oldest first. calls: [(iso date, label)] oldest first, numbered 1, 2, ... on the chart."""
    w, h, left, right, top, bottom = 1100, 360, 74, 18, 40, 30
    dates, values = [d for d, _ in days], [v for _, v in days]
    low, high = min(values), max(values)
    rough = (high - low or high) / 4
    power = 10 ** math.floor(math.log10(rough))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= rough)
    low, high = math.floor(low / step) * step, math.ceil(high / step) * step
    slot = (w - left - right) / len(days)
    x = lambda i: left + (i + 0.5) * slot
    y = lambda v: top + (high - v) * (h - top - bottom) / (high - low)
    nice = lambda d: f"{dt.date.fromisoformat(d).day} {dt.date.fromisoformat(d):%b %Y}"
    places = 0 if step >= 1 else 2

    out = []
    for k in range(round((high - low) / step) + 1):
        v = low + k * step
        out.append(f"<line x1={left} x2={w - right} y1={y(v):.1f} y2={y(v):.1f} class=grid />"
                   f"<text x={left - 8} y={y(v) + 4:.1f} class=tick text-anchor=end>{money(v, currency, places)}</text>")
    months = [i for i in range(1, len(days)) if dates[i][:7] != dates[i - 1][:7]]
    for i in (m for m in months[::max(1, math.ceil(len(months) / 9))] if x(m) < w - right - 26):
        out.append(f"<text x={x(i):.1f} y={h - 8} class=tick text-anchor=middle>{dt.date.fromisoformat(dates[i]):%b %Y}</text>")
    out.append(f"<polyline points='{' '.join(f'{x(i):.1f},{y(v):.1f}' for i, v in enumerate(values))}' class=line />")
    held = {}
    for n, (date, label) in enumerate(calls, 1):
        if date < dates[0]:
            continue
        i = min(bisect.bisect_left(dates, date), len(days) - 1)  # a weekend call sits on the next trading day
        held[i] = f" \u00b7 call {n} ({label})"
        out.append(f"<line x1={x(i):.1f} x2={x(i):.1f} y1={top - 12} y2={h - bottom} class=call />"
                   f"<circle cx={x(i):.1f} cy={top - 20} r=10 class=pin /><text x={x(i):.1f} y={top - 16} class=pin-text>{n}</text>"
                   f"<circle cx={x(i):.1f} cy={y(values[i]):.1f} r=5 class='dot mid'/>")
    # one invisible strip per day on top: hovering shows that day's price
    out += [f"<rect x={left + i * slot:.2f} y={top} width={slot:.2f} height={h - top - bottom} class=hit "
            f"data-tip='{nice(d)}: {money(v, currency)}{e(held.get(i, ''))}'/>" for i, (d, v) in enumerate(days)]
    summary = (f"Daily share price from {nice(dates[0])} to {nice(dates[-1])}: started at {money(values[0], currency)}, "
               f"ended at {money(values[-1], currency)}. The table below lists the price at each call.")
    return f"<div class=scroll><svg class='chart price' viewBox='0 0 {w} {h}' role=img aria-label='{e(summary)}'>{''.join(out)}</svg></div>"


def spark(scores):
    if len(scores) < 2:
        return ""
    pts = [(4 + i * 112 / (len(scores) - 1), 4 + (100 - v) * 32 / 100) for i, v in enumerate(scores)]
    return (f"<svg class=spark viewBox='0 0 120 40' role=img aria-label='Recent scores: {', '.join(map(str, scores))}'>"
            f"<polyline points='{' '.join(f'{a:.1f},{b:.1f}' for a, b in pts)}' class=line />"
            f"<circle cx={pts[-1][0]:.1f} cy={pts[-1][1]:.1f} r=4 class='dot {tone(scores[-1])}'/></svg>")


def pillar_bars(now, before=None):
    rows = []
    for key, label in LABELS.items():
        if key not in now:
            continue
        v, old = now[key], (before or {}).get(key)
        mark = f"<s style='left:{old}%'></s>" if old is not None else ""
        tip = f"{label}: {v}" + (f" (previous {old})" if old is not None else "")
        rows.append(f"<div class=row tabindex=0 data-tip='{e(tip)}'><span>{label}</span>"
                    f"<div class=track><em class={tone(v)} style='width:{max(v, 1)}%'></em>{mark}</div><b>{v}</b></div>")
    key = "<p class=legend><s></s> previous call</p>" if before else ""
    return f"<div class=bars>{''.join(rows)}</div>{key}"


def diverging(items):
    """items: [(label, value from -1 to 1, tooltip, link or None)], bars grow right (good) or left (bad) from the middle."""
    rows = []
    for label, v, tip, link, shown, kind in items:
        width = min(abs(v), 1) * 50
        side = f"left:50%;width:{width:.1f}%" if v >= 0 else f"right:50%;width:{width:.1f}%"
        tag, href = ("a", f" href='{e(link)}'") if link else ("div", " tabindex=0")
        rows.append(f"<{tag} class=row{href} data-tip='{e(tip)}'><span>{e(label)}</span><div class='track split'>"
                    f"<em class='{kind} {'right' if v >= 0 else 'left'}' style='{side}'></em></div><b>{e(shown)}</b></{tag}>")
    return f"<div class=bars>{''.join(rows)}</div>"


def tone_mix(mix):
    parts = (("good", "Positive", mix["positive"]), ("mid", "Neutral", mix["neutral"]), ("bad", "Cautious", mix["cautious"]))
    bar = "".join(f"<em class={c} style='flex:{v}' tabindex=0 data-tip='{n}: {v}% of sentences'></em>" for c, n, v in parts if v)
    legend = "".join(f"<span><i class={c}></i>{n} <b>{v}%</b></span>" for c, n, v in parts)
    return f"<div class=stack>{bar}</div><div class=legend>{legend}</div>"


def heatmap(columns, rows):
    """columns: labels; rows: [(theme name, [theme measurement or None per column])]."""
    head = "".join(f"<th>{e(c)}</th>" for c in columns)
    body = []
    for theme, values in rows:
        cells = []
        for column, measured in zip(columns, values):
            if measured is None:
                cells.append("<td><div class='cell none' title='Hardly discussed'>&ndash; Quiet</div></td>")
                continue
            v, kind = measured["net"], stance(measured)
            symbol, word = {"good": ("&#9650;", "support"), "bad": ("&#9660;", "pressure"), "mid": ("&#9679;", "mixed")}[kind]
            strength = 0.45 + 0.55 * min(abs(v - 0.1) / 0.6, 1)
            cells.append(f"<td><div class='cell {kind}' style='--s:{strength:.2f}' tabindex=0 "
                         f"data-tip='{e(theme)}, {e(column)}: {word} ({v:+.2f})'><span>{symbol} {word.replace('support', 'good').replace('pressure', 'worry').capitalize()}</span></div></td>")
        body.append(f"<tr><th scope=row>{e(theme)}</th>{''.join(cells)}</tr>")
    return (f"<div class=scroll><table class=heat><tr><th></th>{head}</tr>{''.join(body)}</table></div>"
            "<div class=legend><span><i class=good></i>&#9650; good news</span><span><i class=mid></i>&#9679; mixed</span>"
            "<span><i class=bad></i>&#9660; worry</span><span>&ndash; hardly discussed</span></div>")


def area(values, label):
    """A filled line with no axes, for the index banner."""
    w, h = 600, 64
    low, high = min(values), max(values)
    pts = " ".join(f"{i * w / max(len(values) - 1, 1):.1f},{4 + (high - v) * (h - 8) / ((high - low) or 1):.1f}" for i, v in enumerate(values))
    return (f"<svg class=chart viewBox='0 0 {w} {h}' preserveAspectRatio=none role=img aria-label='{e(label)}: from {values[0]:,.0f} to {values[-1]:,.0f}'>"
            "<defs><linearGradient id=fade x1=0 y1=0 x2=0 y2=1><stop offset=0 class=fade-top /><stop offset=1 class=fade-end /></linearGradient></defs>"
            f"<polygon points='0,{h} {pts} {w},{h}' class=under /><polyline points='{pts}' class=line vector-effect=non-scaling-stroke /></svg>")


def spark_prices(values):
    """A tiny price line, green if it ends higher than it starts."""
    if len(values) < 2:
        return "<span></span>"
    low, high = min(values), max(values)
    pts = " ".join(f"{2 + i * 106 / (len(values) - 1):.1f},{3 + (high - v) * 28 / ((high - low) or 1):.1f}" for i, v in enumerate(values))
    kind = "good" if values[-1] >= values[0] else "bad"
    return (f"<svg class=spark viewBox='0 0 110 34' role=img aria-label='Share price over three months: {(values[-1] / values[0] - 1) * 100:+.1f}%'>"
            f"<polyline points='{pts}' class={kind} /></svg>")


def pill(change, suffix=""):
    """A rise or fall as a coloured label. change is a fraction (0.05 = 5%)."""
    if change is None:
        return "<span class=muted>&ndash;</span>"
    if abs(change) < 0.0005:
        return f"<span class='pill mid'>&#9679; 0.0%{suffix}</span>"
    kind, arrow = ("good", "&#9650;") if change > 0 else ("bad", "&#9660;")
    return f"<span class='pill {kind}'>{arrow} {abs(change) * 100:.1f}%{suffix}</span>"


def compact(value, currency):
    """Large sums in words: $3.99 trillion."""
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(value) >= size:
            return f"{money(value / size, currency, 2 if abs(value / size) < 10 else 0)} {word}"
    return money(value, currency, 0)


def metric_bars(items, middle=None, middle_shown="", full=0):
    """items: [(label, number, shown, kind, is_focal, tooltip)]. Negative numbers grow left of the zero line.
    middle: the group's middle value, drawn as a marker on every row. full: the value a full-width bar stands for."""
    values = [v for _, v, _, _, _, _ in items] + ([middle] if middle is not None else [])
    low, high = min(0, *values), max(full, 0, *values)
    span = (high - low) or 1
    place = lambda v: (v - low) / span * 100
    rows = []
    for label, v, shown, kind, focal, tip in items:
        mark = f"<s style='left:{place(middle):.1f}%'></s>" if middle is not None else ""
        zero = f"<span class=zero style='left:{place(0):.1f}%'></span>" if low < 0 else ""
        rows.append(f"<div class='row{' focal' if focal else ''}' tabindex=0 data-tip='{e(tip)}'><span>{e(label)}</span><div class=track>"
                    f"<em class={kind} style='left:{place(min(v, 0)):.1f}%;width:{max(abs(v) / span * 100, 0.6):.1f}%'></em>{zero}{mark}</div>"
                    f"<b>{e(shown)}</b></div>")
    key = f"<p class=legend><s style='background:#c5a3ff'></s> middle of the group: {e(middle_shown)}</p>" if middle is not None else ""
    return f"<div class='bars metric'>{''.join(rows)}</div>{key}"


def nice_ticks(low, high, count=4):
    rough = (high - low or abs(high) or 1) / count
    power = 10 ** math.floor(math.log10(rough))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= rough)
    first, last = math.floor(low / step), math.ceil(high / step)
    return [k * step for k in range(first, last + 1)]


def day(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


def race(series, focal, names, back):
    """Percent change of several share prices from one shared start, `back` days ago.
    series: {symbol: [(date, close)]}. The focal company is drawn on top in white."""
    last = series[focal][-1][0]
    start = str(dt.date.fromisoformat(last) - dt.timedelta(days=back))
    dates = [d for d, _ in series[focal] if d >= start]
    lines = {}
    for symbol, days in series.items():
        own = [d for d, _ in days]
        values = []
        for date in dates:  # the latest close on or before each date, so holidays leave no gaps
            i = bisect.bisect_right(own, date) - 1
            values.append(days[i][1] if i >= 0 else None)
        if values and values[0]:
            lines[symbol] = [(v / values[0] - 1) * 100 for v in values]
    if focal not in lines or len(dates) < 2:
        return ""
    w, h, left, right, top, bottom = 1100, 400, 56, 130, 16, 30
    ticks = nice_ticks(min(map(min, lines.values())), max(map(max, lines.values())))
    low, high = ticks[0], ticks[-1]
    slot = (w - left - right) / len(dates)
    x = lambda i: left + (i + 0.5) * slot
    y = lambda v: top + (high - v) * (h - top - bottom) / ((high - low) or 1)
    out = [f"<line x1={left} x2={w - right} y1={y(t):.1f} y2={y(t):.1f} class={'base' if t == 0 else 'grid'} />"
           f"<text x={left - 8} y={y(t) + 4:.1f} class=tick text-anchor=end>{t:+.0f}%</text>" for t in ticks]
    months = [i for i in range(1, len(dates)) if dates[i][:7] != dates[i - 1][:7]]
    for i in months[::max(1, math.ceil(len(months) / 8))]:
        out.append(f"<text x={x(i):.1f} y={h - 8} class=tick text-anchor=middle>{dt.date.fromisoformat(dates[i]):%b %Y}</text>")
    # hover strips sit under the lines' labels but above the grid
    for i, date in enumerate(dates):
        ranked = sorted(lines, key=lambda s: -lines[s][i])
        text = "\n".join([day(date)] + [f"{names[s]}: {lines[s][i]:+.1f}%" for s in ranked])
        out.append(f"<rect x={left + i * slot:.2f} y={top} width={slot:.2f} height={h - top - bottom} class=hit data-tip='{e(text)}'/>")
    for symbol in sorted(lines, key=lambda s: s == focal):  # focal drawn last, so it is on top
        points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(lines[symbol]))
        out.append(f"<polyline points='{points}' data-s='{e(symbol)}' pointer-events=none{' class=focal' if symbol == focal else ''} />")
    taken = -99
    ends = sorted((y(v[-1]), s) for s, v in lines.items())
    spare = h - bottom - 15 * (len(ends) - 1)  # keeps the lowest labels inside the chart
    for n, (wanted, symbol) in enumerate(ends):
        taken = min(max(wanted, taken + 15), spare + 15 * n)
        out.append(f"<text x={w - right + 8} y={taken + 4:.1f} class='end{' focal' if symbol == focal else ''}' data-s='{e(symbol)}'>"
                   f"{e(symbol)} {lines[symbol][-1]:+.0f}%</text>")
    summary = f"Share price change since {day(dates[0])}: " + ", ".join(f"{names[s]} {v[-1]:+.0f}%" for s, v in lines.items())
    return f"<div class=scroll><svg class='chart race' viewBox='0 0 {w} {h}' role=img aria-label='{e(summary)}'>{''.join(out)}</svg></div>"


def scatter(points):
    """points: [(symbol, name, score 0-100, change in percent, link)]: call score across, share price change up."""
    if not points:
        return "<p class=muted>No share prices available yet.</p>"
    w, h, left, right, top, bottom = 1100, 420, 62, 70, 20, 46
    ticks = nice_ticks(min(0, *(p[3] for p in points)), max(0, *(p[3] for p in points)))
    low, high = ticks[0], ticks[-1]
    x = lambda v: left + v * (w - left - right) / 100
    y = lambda v: top + (high - v) * (h - top - bottom) / ((high - low) or 1)
    out = [f"<line x1={left} x2={w - right} y1={y(t):.1f} y2={y(t):.1f} class={'base' if t == 0 else 'grid'} />"
           f"<text x={left - 8} y={y(t) + 4:.1f} class=tick text-anchor=end>{t:+.0f}%</text>" for t in ticks]
    out += [f"<line x1={x(v):.1f} x2={x(v):.1f} y1={top} y2={h - bottom} class={'base' if v == 50 else 'grid'} />"
            f"<text x={x(v):.1f} y={h - bottom + 18} class=tick text-anchor=middle>{v}</text>" for v in (0, 25, 50, 75, 100)]
    out.append(f"<text x={(left + w - right) / 2:.0f} y={h - 8} class=tick text-anchor=middle>Latest call score (50 = typical)</text>")
    placed = []
    for symbol, name, score, change, link in sorted(points, key=lambda p: p[2]):
        px, py = x(score), y(change)
        label_y = py + 4
        while any(abs(px - a) < 62 and abs(label_y - b) < 12 for a, b in placed):  # nudge labels that would collide
            label_y += 12
        placed.append((px, label_y))
        out.append(f"<g data-symbol='{e(symbol)}'><a href='{e(link)}' data-tip='{e(name)}\nCall score: {score}\nShare price since that call: {change:+.1f}%'>"
                   f"<circle cx={px:.1f} cy={py:.1f} r=14 fill=transparent /><circle cx={px:.1f} cy={py:.1f} r=7 class='point {tone(score)}'/>"
                   f"<text x={px + 11:.1f} y={label_y:.1f} class=name>{e(symbol)}</text></a></g>")
    return f"<div class=scroll><svg class='chart scatter' viewBox='0 0 {w} {h}' role=group aria-label='Call score against share price change'>{''.join(out)}</svg></div>"


def strip(population, value, form, lower_is_better=False):
    """Where one value falls among the reference calls; better is always to the right."""
    low, high = min(*population, value), max(*population, value)
    span = (high - low) or 1
    at = lambda v: 8 + ((high - v) if lower_is_better else (v - low)) / span * 584
    dots = "".join(f"<circle cx={at(v):.1f} cy={10 + (i % 4) * 5} r=3.5 />" for i, v in enumerate(population))
    return (f"<svg class=strip viewBox='0 0 600 34' preserveAspectRatio=none role=img aria-label='This call: {e(form.format(value))}; "
            f"reference calls range from {e(form.format(low))} to {e(form.format(high))}'><line x1=0 x2=600 y1=17 y2=17 />{dots}"
            f"<rect x={at(value) - 3:.1f} y=1 width=6 height=32 rx=2 /></svg>")
