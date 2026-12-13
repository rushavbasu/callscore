"""Each company against others in its industry: share price, size, sales growth, profit and valuation."""
import bisect, datetime as dt, statistics

import nifty
import prices

# industry -> {"members": companies outside the Nifty 100 to compare with, "note": a caution}
OUTSIDE = {"Insurance": {"ICICIPRULI": "ICICI Prudential Life", "LICI": "Life Insurance Corporation"},
           "Telecom": {"INDUSTOWER": "Indus Towers"},
           "Cement and materials": {"SHREECEM": "Shree Cement"}, "Hospitals": {"FORTIS": "Fortis Healthcare"}}
NOTES = {"Oil, gas and coal": "Reliance also runs mobile networks and shops, so it is only partly an energy company.",
         "Metals and mining": "Adani Enterprises runs many businesses besides mining."}


def _groups():
    groups = {}
    for symbol, (name, industry, _, _) in nifty.COMPANIES.items():
        groups.setdefault(industry, {})[symbol] = name
    return {industry: {"market": "India", "note": NOTES.get(industry, ""), "members": {**members, **OUTSIDE.get(industry, {})}}
            for industry, members in sorted(groups.items())}


GROUPS = _groups()

# key -> (short title, plain explanation, "higher" if a bigger number is generally better, else None)
METRICS = {
    "score": ("Latest call score", "This scorecard's rating of the latest earnings call, out of 100.", "higher"),
    "year": ("Share price, 1 year", "How much the share price changed over the last 12 months.", "higher"),
    "month": ("Share price, 1 month", "How much the share price changed over the last 30 days.", "higher"),
    "growth": ("Sales growth", "How much sales grew in the last full financial year compared with the year before.", "higher"),
    "margin": ("Profit from each sale", "Profit left from every 100 of sales over the last 12 months, after all costs and tax.", "higher"),
    "pe": ("Price versus profit", "The share price divided by a year of profit per share (P/E). High means investors expect more growth, "
           "or the shares are expensive. It is neither good nor bad by itself.", None),
    "value": ("Company size", "What all the company's shares are worth together (market value).", None),
}
PERCENT = {"year", "month", "growth", "margin"}


def group_of(symbol):
    return next((name for name, g in GROUPS.items() if symbol in g["members"]), None)


def tickers():
    return [prices.ticker(s, g["market"]) for g in GROUPS.values() for s in g["members"]]


def price_change(days, back):
    """Change from the last close on or before `back` days ago to the latest close; None if history is too short."""
    start = str(dt.date.fromisoformat(days[-1][0]) - dt.timedelta(days=back))
    i = bisect.bisect_right([d for d, _ in days], start) - 1
    return days[-1][1] / days[i][1] - 1 if i >= 0 else None


def latest(series, asof, max_age):
    """Newest [date, value, currency] of a fundamentals series, if recent enough."""
    if not series:
        return None
    age = dt.date.fromisoformat(asof) - dt.date.fromisoformat(series[-1][0])
    return series[-1] if age.days <= max_age else None


def metrics(symbol, market, saved, fundamentals):
    """{metric: number or None} plus the currency of the company size."""
    name = prices.ticker(symbol, market)
    stock, f = saved.get(name), fundamentals.get(name, {})
    m = dict.fromkeys(["year", "month", "growth", "margin", "pe", "value"])
    if not stock:
        return {**m, "currency": None}
    days, today = stock["days"], stock["days"][-1][0]
    m["year"], m["month"], m["currency"] = price_change(days, 365), price_change(days, 30), stock["currency"]

    sales = f.get("annualTotalRevenue", [])
    if len(sales) >= 2 and latest(sales, today, 550) and sales[-2][1] > 0:
        m["growth"] = sales[-1][1] / sales[-2][1] - 1
    revenue = latest(f.get("trailingTotalRevenue"), today, 400)
    profit = latest(f.get("trailingNetIncome"), today, 400)
    if revenue and profit and revenue[1] > 0 and revenue[0] == profit[0]:
        m["margin"] = profit[1] / revenue[1]

    quoted = latest(f.get("trailingMarketCap"), today, 90)
    shares = latest(f.get("quarterlyOrdinarySharesNumber"), today, 400) or latest(f.get("annualOrdinarySharesNumber"), today, 550)
    if quoted:
        m["value"] = quoted[1]
    elif shares:  # not published for Indian listings, so shares x latest price
        m["value"] = shares[1] * days[-1][1]

    ratio = latest(f.get("trailingPeRatio"), today, 90)
    if profit and profit[1] <= 0:
        m["pe"] = None  # no meaningful ratio for a loss
    elif ratio:
        m["pe"] = ratio[1]
    elif m["value"] and profit:
        earned = profit[1]
        if profit[2] == "USD" and stock["currency"] == "INR":
            rate = saved.get(prices.FX)
            earned = earned * rate["days"][-1][1] if rate else None
        elif profit[2] != stock["currency"]:
            earned = None
        m["pe"] = m["value"] / earned if earned else None
    return {**m, "loss": bool(profit and profit[1] <= 0)}


def compare(symbol, saved, fundamentals, scores):
    """Everything the industry section of one company page needs, or None. scores: {symbol: latest call score}."""
    group = group_of(symbol)
    if not group:
        return None
    info = GROUPS[group]
    rows = [{"symbol": s, "name": name, **metrics(s, info["market"], saved, fundamentals), "score": scores.get(s)}
            for s, name in info["members"].items()]
    series = {s: saved[prices.ticker(s, info["market"])]["days"] for s in info["members"]
              if prices.ticker(s, info["market"]) in saved}
    return {"group": group, "note": info.get("note", ""), "market": info["market"], "symbol": symbol, "rows": rows, "series": series}


def standing(rows, symbol, key):
    """(position, how many have a value, middle value of the group) for one metric; position 1 is the highest."""
    values = sorted((r[key] for r in rows if r[key] is not None), reverse=True)
    mine = next(r[key] for r in rows if r["symbol"] == symbol)
    if mine is None or len(values) < 2:
        return None
    return values.index(mine) + 1, len(values), statistics.median(values)
