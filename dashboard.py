"""The dashboard: the Nifty 50 index, a 3D globe of India with every company on it, then the companies as a list."""
import functools
import json
import pathlib
from html import escape as e

import charts as ch
import nifty
import peers
import plain
import prices
from report import guidance_chip

HERE = pathlib.Path(__file__).parent
MAP = HERE / "data" / "map"
GLOBE_SCRIPT = "(() => {" + (HERE / "globe.js").read_text(encoding="utf-8") + "})();"
NO_CALL = "No call loaded"


# ---------- map shapes ----------
def rings(path):
    """Outer rings and holes of every polygon in a GeoJSON file, as lists of (lon, lat)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    shapes = [f["geometry"] for f in data["features"]] if "features" in data else [data.get("geometry", data)]
    for g in shapes:
        polygons = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for polygon in polygons:
            yield [[(p[0], p[1]) for p in ring] for ring in polygon]


def india_polygon(border, land):
    """India as one closed ring. The file holds the official land border (Gujarat round to Bengal); the coast that
    closes it comes from the world land shapes."""
    far = lambda a, b: (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
    nearest = lambda ring, point: min(range(len(ring)), key=lambda i: far(ring[i], point))
    tip = (77.5, 8.1)  # Kanyakumari, the southern end of the mainland
    ring = min((p[0][:-1] for p in land), key=lambda r: far(r[nearest(r, tip)], tip))
    i, j = nearest(ring, border[-1]), nearest(ring, border[0])
    forward = [ring[(i + k) % len(ring)] for k in range((j - i) % len(ring) + 1)]
    backward = [ring[(i - k) % len(ring)] for k in range((i - j) % len(ring) + 1)]
    coast = min((path for path in (forward, backward) if min(y for _, y in path) < 12), key=len)
    return border + coast[1:-1]


def inside(lon, lat, polygon):
    """Even-odd rule across a polygon's rings, so holes count as outside."""
    hit = False
    for ring in polygon:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                hit = not hit
    return hit


def dots(polygons, step, bounds=(-180, -60, 180, 84)):
    """Evenly spaced points that fall on land, as a flat [lon, lat, lon, lat, ...] list."""
    boxed = [(min(x for x, _ in p[0]), min(y for _, y in p[0]), max(x for x, _ in p[0]), max(y for _, y in p[0]), p) for p in polygons]
    west, south, east, north = bounds
    out, lat = [], south + step / 2
    while lat < north:
        across = step / max(ch.math.cos(ch.math.radians(lat)), 0.2)  # same spacing on the ground at every latitude
        lon = west + across / 2
        while lon < east:
            if any(a <= lon <= c and b <= lat <= d and inside(lon, lat, p) for a, b, c, d, p in boxed):
                out += [round(lon, 2), round(lat, 2)]
            lon += across
        lat += step
    return out


@functools.cache
def map_data():
    """Dots for the world and India, and India's outline. None until ingest_nifty.py has fetched the map files."""
    if not (MAP / "india.geojson").exists() or not (MAP / "land.geojson").exists():
        return None
    land = list(rings(MAP / "land.geojson"))
    line = json.loads((MAP / "india.geojson").read_text(encoding="utf-8"))["features"][0]["geometry"]["coordinates"]
    india = india_polygon([(p[0], p[1]) for p in line], land)
    outline = [[v for x, y in india for v in (round(x, 2), round(y, 2))]]
    return {"world": dots(land, 1.7), "india": dots([[india]], 0.55, (66, 5, 99, 38)), "outline": outline}


# ---------- reading the results ----------
def facts(c):
    """What the dashboard shows about one company; unknown values are None."""
    r = c["history"][-1] if c["history"] else None
    market = c.get("prices")
    f = dict.fromkeys(["price", "asof", "today", "since", "year"])
    f.update(r=r, change=r["score"] - c["history"][-2]["score"] if r and len(c["history"]) > 1 else None,
             tone=ch.tone(r["score"]) if r else "none", verdict=r["verdict"] if r else NO_CALL)
    if market:
        days = market["days"]
        f.update(price=ch.money(days[-1][1], market["currency"]), asof=days[-1][0], year=peers.price_change(days, 365),
                 spark=[v for _, v in days[-66:]])
        if len(days) > 1:
            f["today"] = days[-1][1] / days[-2][1] - 1
        moved = r and r.get("date") and prices.since(days, r["date"])
        f["since"] = moved["change"] if moved else None
    return f


def score_badge(f):
    return ch.badge(f["verdict"], f["r"]["score"]) if f["r"] else f"<span class=chip>{NO_CALL}</span>"


def tooltip(c, f):
    lines = [c["name"], f"Score {f['r']['score']}: {f['verdict']}" if f["r"] else NO_CALL]
    if f["price"]:
        lines.append(f"{f['price']}" + (f" ({plain.percent(f['today'])} on the day)" if f["today"] is not None else ""))
    return "\n".join(lines)


# ---------- parts of the page ----------
def index_banner(index):
    """The Nifty 50 index across the top. index: (label, series) or None."""
    if not index:
        return ""
    label, series = index
    days = series["days"]
    today = days[-1][1] / days[-2][1] - 1 if len(days) > 1 else None
    stats = "".join(f"<div class=stat><small>{name}</small>{ch.pill(v) if v is not None else '&ndash;'}</div>" for name, v in
                    (("Today", today), ("1 month", peers.price_change(days, 30)), ("1 year", peers.price_change(days, 365))))
    year = [v for _, v in days[-250:]]
    return (f"<section class='card banner' data-tip='The {e(label)} is one number that follows 50 large Indian companies.'>"
            f"<div><small>{e(label)} &middot; {plain.date(days[-1][0])}</small><b>{days[-1][1]:,.2f}</b></div>{stats}"
            f"<div class=wave>{ch.area(year, f'{label} over the past year')}</div></section>")


def globe(items):
    """The map in the middle, with every company pinned to its head office city. items: [(company, facts)]."""
    shapes = map_data()
    if not shapes:
        return "<p class=warn>The map files are missing. Run python ingest_nifty.py.</p>"
    by_city = {}
    for c, f in items:
        if c.get("city") in nifty.CITIES:
            by_city.setdefault(c["city"], []).append((c, f))
    order = sorted(by_city, key=lambda city: -len(by_city[city]))
    pins, lists = [], []
    for city in order:
        members = sorted(by_city[city], key=lambda x: x[0]["name"])
        for n, (c, f) in enumerate(members):
            pins.append(f"<a class='spot {f['tone']}' href='{e(c['symbol'])}.html' data-city='{e(city)}' data-n={n} data-symbol='{e(c['symbol'])}' "
                        f"data-tip='{e(tooltip(c, f))}' aria-label='{e(c['name'])}, {e(city)}'></a>")
        rows = "".join(f"<a data-symbol='{e(c['symbol'])}' href='{e(c['symbol'])}.html'><span>{e(c['name'])}</span>"
                       f"<b class='score {f['tone']}'>{f['r']['score'] if f['r'] else '&ndash;'}</b></a>" for c, f in members)
        lists.append(f"<details name=city data-city='{e(city)}'><summary>{e(city)} <span>{len(members)}</span></summary>{rows}</details>")
    cities = [{"name": city, "lat": nifty.CITIES[city][0], "lon": nifty.CITIES[city][1], "n": len(by_city[city])} for city in order]
    data = json.dumps({**shapes, "cities": cities}, separators=(",", ":")).replace("<", "\\u003c")
    labels = "".join(f"<button type=button class=city data-city='{e(c['name'])}'>{e(c['name'])} <b>{c['n']}</b></button>" for c in cities)

    counts = "".join(f"<button type=button class='count {tone}' data-set=verdict data-value={tone}><b>{sum(f['tone'] == tone for _, f in items)}</b>"
                     f"<span>{text}</span></button>" for tone, text in (("good", "Positive or strong"), ("mid", "Mixed"), ("bad", "Cautious or weak")))
    ranked = sorted((x for x in items if x[1]["r"]), key=lambda x: -x[1]["r"]["score"])

    def short(rows, title):
        return f"<h3>{title}</h3>" + "".join(
            f"<a data-symbol='{e(c['symbol'])}' href='{e(c['symbol'])}.html'><span>{e(c['name'])}</span><b class='score {f['tone']}'>{f['r']['score']}</b></a>"
            for c, f in rows)
    return f"""<section class=stage>
<aside class='card side'><h3>Latest calls</h3><div class=counts>{counts}</div>{short(ranked[:5], 'Highest scores')}{short(ranked[::-1][:5], 'Lowest scores')}</aside>
<div class='card world'><div class=globe id=globe><canvas role=img aria-label='3D globe centred on India. Each dot is a Nifty 100 company at its head office city.'></canvas>
{''.join(pins)}{labels}</div>
<div class=world-tools><span class=legend><span><i class=good></i>score 57 or more</span><span><i class=mid></i>44 to 56</span><span><i class=bad></i>43 or less</span><span><i class=none></i>no call</span></span>
<span><button type=button id=zoom>Zoom on India</button> <button type=button id=recentre>Reset view</button></span></div>
<p class='muted small'>Drag to turn the globe. Point at a dot for details; click it to open the company. Dots sit around each head office city.</p></div>
<aside class='card side cities'><details class=offices open><summary><h3>Head offices</h3></summary>{''.join(lists)}</details></aside></section>
<script type='application/json' id=globe-data>{data}</script><script>{GLOBE_SCRIPT}</script>"""


def company_list(items):
    rows = []
    for c, f in items:
        r = f["r"]
        numbers = " ".join(f"data-{k}='{'' if v is None else v}'" for k, v in
                           (("score", r["score"] if r else None), ("change", f["change"]), ("today", f["today"]),
                            ("since", f["since"]), ("year", f["year"])))
        search = f"{c['name']} {c['symbol']} {c['industry']} {c.get('city', '')}".lower()
        today = (f"<b class='move {'good' if f['today'] >= 0 else 'bad'}'>{plain.percent(f['today'])} {'&#8599;' if f['today'] >= 0 else '&#8600;'}</b>"
                 if f["today"] is not None else "<b class=move></b>")
        when = f"Call of {plain.date(r['date'])}" if r and r.get("date") else ""
        rows.append(f"""<article class='company' data-symbol='{e(c['symbol'])}' data-name='{e(c['name'])}' data-industry='{e(c['industry'])}'
data-tone='{f['tone']}' data-search='{e(search)}' {numbers}><a class=row-link href='{e(c['symbol'])}.html'>
<span class=who><b>{e(c['name'])}</b><small>{e(c['industry'])}</small></span>{today}<span class=cost>{f['price'] or ''}</span>
{ch.spark_prices(f.get('spark', []))}<span class=verdict><span class=num>{r['score'] if r else '&ndash;'}</span>{score_badge(f)}<small>{when}</small></span><span class=go aria-hidden=true>&rsaquo;</span></a>
{f"<button type=button class=pick data-pick='{e(c['symbol'])}'>+ Compare</button>" if r else "<span></span>"}</article>""")
    return "".join(rows)


def table(items):
    heads = (("Company", "Click a heading to sort."), ("Call score", "Out of 100. 50 is a usual call."),
             ("Change", "Points compared with the call before."), ("Forecast", "What happened to the company's own forecast."),
             ("Share price", "Latest saved price."), ("Today", "Move on the latest trading day."),
             ("Since call", "Share price change since the latest call."), ("1 year", "Share price change over 12 months."))
    head = "".join(f"<th data-tip='{e(tip)}'><button>{title}</button></th>" for title, tip in heads)
    rows = []
    for c, f in items:
        r = f["r"]
        cell = lambda v: f"<td data-v='{'' if v is None else v}'>{ch.pill(v) if v is not None else '&ndash;'}</td>"
        score = (f"<td data-v='{r['score']}'><b>{r['score']}</b> {ch.badge(r['verdict'], r['score'])}<i class='meter {f['tone']}' style='width:{r['score']}%'></i></td>"
                 if r else f"<td data-v=''><span class=muted>{NO_CALL}</span></td>")
        rows.append(f"<tr data-symbol='{e(c['symbol'])}'><th scope=row data-v='{e(c['name'])}'><a href='{e(c['symbol'])}.html'>{e(c['name'])}</a>"
                    f"<br><span class='muted small'>{e(c['industry'])}</span></th>{score}"
                    f"<td data-v='{'' if f['change'] is None else f['change']}'>{ch.delta(f['change']) if f['change'] is not None else '&ndash;'}</td>"
                    f"<td>{guidance_chip(r['guidance']) if r else '&ndash;'}</td><td>{f['price'] or '&ndash;'}</td>"
                    f"{cell(f['today'])}{cell(f['since'])}{cell(f['year'])}</tr>")
    return f"<div class=scroll><table class='data sortable compact'><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"


def compare_panel(items):
    columns = []
    for c, f in items:
        r = f["r"]
        if not r:
            continue
        rows = [("Verdict", ch.badge(r["verdict"], r["score"])), ("Change from call before", ch.delta(f["change"])),
                ("Forecast", guidance_chip(r["guidance"]))]
        if f["since"] is not None:
            rows.append(("Price since call", ch.pill(f["since"])))
        if f["year"] is not None:
            rows.append(("Price, 1 year", ch.pill(f["year"])))
        growth, margin = c.get("figures", {}).get("growth"), c.get("figures", {}).get("margin")
        if growth is not None:
            rows.append(("Sales growth", ch.pill(growth)))
        if margin is not None:
            rows.append(("Profit from each sale", f"{margin * 100:.1f}%"))
        columns.append(f"<div data-compare='{e(c['symbol'])}' hidden><div class='line-flex between'><h3>{e(c['name'])}</h3>"
                       f"<span class=num>{r['score']}</span></div>{ch.pillar_bars(r.get('pillars', {}))}"
                       f"<dl>{''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in rows)}</dl></div>")
    return (f"<section class=card id=compare hidden><div class='line-flex between'><h2>Side by side</h2>"
            f"<button type=button data-clear>Clear</button></div><p id=compare-hint class='muted small'>Tick &ldquo;Compare&rdquo; on at least one more company "
            f"(up to four).</p><div class=compare-grid>{''.join(columns)}</div></section>")


def ranking(items):
    """One bar list per measure; the buttons above switch between them."""
    measures = (("score", "Call score", lambda f: f["r"]["score"] if f["r"] else None, str),
                ("change", "Change from call before", lambda f: f["change"], lambda v: f"{v:+d}"),
                ("today", "Today", lambda f: f["today"], plain.percent),
                ("since", "Price since call", lambda f: f["since"], plain.percent),
                ("year", "Price, 1 year", lambda f: f["year"], plain.percent))
    buttons, panels = [], []
    for key, title, get, show in measures:
        have = sorted(((c, get(f)) for c, f in items if get(f) is not None), key=lambda x: -x[1])
        if not have:
            continue
        widest = max(abs(v - 50) if key == "score" else abs(v) for _, v in have) or 1
        rows = []
        for c, v in have:
            kind = ch.tone(v) if key == "score" else "good" if v >= 0 else "bad"
            offset = (v - 50) if key == "score" else v
            bar = (c["name"], offset / widest, f"{c['name']}: {show(v)}", f"{c['symbol']}.html", show(v), kind)
            rows.append(f"<div data-symbol='{e(c['symbol'])}'>{ch.diverging([bar])}</div>")
        note = "Bars start at 50, a usual call: right is better, left is worse." if key == "score" else "Right of the line is up, left is down."
        buttons.append(f"<button type=button data-set=metric data-value={key}>{title}</button>")
        panels.append(f"<div data-metric={key} hidden><p class='muted small'>{note}</p>{''.join(rows)}</div>")
    return f"<section class=card><h2>Ranking</h2><div class=filters>{''.join(buttons)}</div><div class=tall>{''.join(panels)}</div></section>"


def render(companies, index=None):
    """companies: [{symbol, name, industry, city, history, and optionally prices, figures}]. index: (label, price series)."""
    items = sorted(((c, facts(c)) for c in companies), key=lambda x: (-(x[1]["r"]["score"] if x[1]["r"] else -1), x[0]["name"]))
    options = lambda pairs: "".join(f"<option value='{e(v)}'>{e(t)}</option>" for v, t in pairs)
    industries = sorted({c["industry"] for c, _ in items})
    points = [(c["symbol"], c["name"], f["r"]["score"], f["since"] * 100, f"{c['symbol']}.html") for c, f in items if f["since"] is not None]
    dates = sorted(f["r"]["date"] for _, f in items if f["r"] and f["r"].get("date"))
    span = f" The latest calls shown were held between {plain.date(dates[0])} and {plain.date(dates[-1])}." if dates else ""
    return f"""<header class=title><h1>Nifty 100 earnings calls</h1>
<p class=sub>What each company said on its latest earnings call, scored from 0 to 100, next to its share price.
<a href='method.html'>How scoring works</a>.</p></header>{index_banner(index)}{globe(items)}
<h2 class=part id=companies>All companies</h2>
<div class=toolbar><input type=search data-filter=search placeholder='Search company, industry or city' aria-label='Search companies'>
<select data-filter=industry aria-label=Industry>{options([('All', 'All industries')] + [(i, i) for i in industries])}</select>
<select data-filter=verdict aria-label=Verdict>{options((('All', 'All verdicts'), ('good', 'Positive or strong'), ('mid', 'Mixed'), ('bad', 'Cautious or weak'), ('none', NO_CALL)))}</select>
<select data-filter=sort aria-label='Sort by'>{options((('score', 'Sort: call score'), ('change', 'Sort: change from call before'), ('today', 'Sort: today'), ('since', 'Sort: price since call'), ('year', 'Sort: price, 1 year'), ('name', 'Sort: name')))}</select>
<div class=filters role=group aria-label=View><button type=button data-set=view data-value=list>List</button><button type=button data-set=view data-value=table>Table</button></div></div>
<p class='muted small'><span id=count aria-live=polite></span> &middot; <button type=button data-reset class=pick>Reset filters</button></p>
<p id=empty class=warn hidden>No company matches these filters.</p>{compare_panel(items)}
<div id=view-list class=list>{company_list(items)}</div><div id=view-table hidden>{table(items)}</div>
{ranking(items)}
<section class=card><h2>Call score and share price</h2><p class='muted small'>Each dot is a company. Further right means a better-scored call;
higher up means a bigger rise in share price since that call. Calls were held on different dates, and many things move prices.</p>{ch.scatter(points)}</section>
<p class=foot>Every call is compared with other Nifty 100 calls.{span} This is not investment advice. Map: DataMeet (CC BY 2.5 IN) and Natural Earth.</p>"""
