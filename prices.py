"""Market data from Yahoo's public chart and fundamentals services (unofficial; personal use).
The app refreshes it every hour; `python prices.py` does one refresh by hand.
"""
import bisect, concurrent.futures, datetime as dt, json, pathlib, time

ROOT = pathlib.Path(__file__).parent / "data"
FILE = ROOT / "prices.json"
FUNDAMENTALS = ROOT / "fundamentals.json"
MARKETS = {"India": ("^NSEI", "Nifty 50", "50 large Indian companies")}
FX = "INR=X"  # rupees per US dollar, for Indian companies that report profit in dollars
FIELDS = ("trailingMarketCap", "trailingPeRatio", "annualTotalRevenue", "trailingTotalRevenue", "trailingNetIncome",
          "quarterlyOrdinarySharesNumber", "annualOrdinarySharesNumber")
HOST = "https://query1.finance.yahoo.com"


def ticker(symbol, market="India"):
    return symbol + ".NS"  # Yahoo's name for a share traded on India's National Stock Exchange


def get(url, **params):
    import requests, truststore
    truststore.inject_into_ssl()
    r = requests.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    return r.json()


def fetch(name):
    res = get(f"{HOST}/v8/finance/chart/{name}", range="5y", interval="1d")["chart"]["result"][0]
    offset = res["meta"]["gmtoffset"]  # seconds from UTC, so each price gets the exchange's own date
    days = {}
    for t, close in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
        if close is not None:
            days[dt.datetime.fromtimestamp(t + offset, dt.timezone.utc).date().isoformat()] = round(close, 2)
    if not days:
        raise ValueError("no prices returned")
    return {"currency": res["meta"]["currency"], "days": sorted(map(list, days.items()))}


def fetch_fundamentals(name):
    """{field: [[date, value, currency], ...]} newest last."""
    data = get(f"{HOST}/ws/fundamentals-timeseries/v1/finance/timeseries/{name}", type=",".join(FIELDS),
               period1=int(time.time()) - 4 * 365 * 86400, period2=int(time.time()))
    out = {}
    for item in data["timeseries"]["result"]:
        field = item["meta"]["type"][0]
        values = [[x["asOfDate"], x["reportedValue"]["raw"], x.get("currencyCode")] for x in item.get(field, []) if x]
        if values:
            out[field] = values[-2:]
    if not out:
        raise ValueError("no company figures returned")
    return out


def _refresh(names, old, one, path):
    """Fetch every name, keeping the older copy of any that fails. Returns (data, failed names)."""
    data, failed = dict(old), []
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        jobs = {pool.submit(one, name): name for name in dict.fromkeys(names)}
        for job in concurrent.futures.as_completed(jobs):
            try:
                data[jobs[job]] = job.result()
            except Exception:
                failed.append(jobs[job])
    if len(failed) < len(jobs):  # nothing new means nothing worth writing
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(path)  # so a stopped run never leaves half a file
    return data, sorted(failed)


def refresh(names, old):
    return _refresh(names, old, fetch, FILE)


def refresh_fundamentals(names, old):
    return _refresh(names, old, fetch_fundamentals, FUNDAMENTALS)


def since(days, call_date):
    """Price movement measured from the last close before the call date (the same start the backtest uses).
    days: [(date, close)] oldest first. None when the saved prices don't cover the call."""
    i = bisect.bisect_left([d for d, _ in days], call_date)
    if i == 0 or i >= len(days):
        return None
    base = days[i - 1][1]
    return {"base": base, "base_date": days[i - 1][0], "now": days[-1][1], "change": days[-1][1] / base - 1,
            "week": days[i + 5][1] / base - 1 if i + 5 < len(days) else None}


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def load():
    return _load(FILE)


def load_fundamentals():
    return _load(FUNDAMENTALS)


def for_company(saved, symbol, market="India"):
    """What one company page needs, or None if its prices were never fetched."""
    index, index_name, index_about = MARKETS[market]
    stock, whole = saved.get(ticker(symbol, market)), saved.get(index)
    if not stock or not whole:
        return None
    return {**stock, "market_days": whole["days"], "market_name": index_name, "market_about": index_about}


if __name__ == "__main__":
    import live
    live.fetch_market(force_fundamentals=True)
    print(live.state["note"])
