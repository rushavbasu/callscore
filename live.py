"""The live dashboard: market data refreshed every hour, pages rebuilt from it, nothing shown without a connection.
Call transcripts change only when a company holds a call; they are re-scored when the files in data/ change."""
import functools, threading, time

import dashboard
import industry
import method
import nifty
import peers
import plain
import prices
import report
import scorecard as sc

INTERVAL = 3600      # seconds between market data refreshes
RETRY = 300          # wait after an attempt before trying again
FUNDAMENTALS_EVERY = 86400  # company figures change quarterly, so once a day is plenty
state = {"pages": {}, "key": None, "tried": 0.0, "failed": [], "note": ""}
_lock = threading.Lock()
_net = {"checked": 0.0, "ok": False}


def online(max_age=20):
    """True if the market data service answers at all. Checked at most every `max_age` seconds."""
    if time.time() - _net["checked"] >= max_age:
        import requests, truststore
        truststore.inject_into_ssl()
        try:
            requests.head(prices.HOST, timeout=6)
            ok = True
        except requests.RequestException:
            ok = False
        _net.update(checked=time.time(), ok=ok)
    return _net["ok"]


def modified(path):
    return path.stat().st_mtime if path.exists() else 0.0


def updated():
    """When market data was last fetched successfully (the file is only rewritten when something new arrived)."""
    return modified(prices.FILE)


def tickers():
    tracked = [prices.ticker(s) for s in nifty.COMPANIES]
    return list(dict.fromkeys(tracked + peers.tickers() + [m[0] for m in prices.MARKETS.values()] + [prices.FX]))


def fetch_market(force_fundamentals=False):
    names = tickers()
    _, failed = prices.refresh(names, prices.load())
    figures_failed = []
    if len(failed) < len(names) and (force_fundamentals or time.time() - modified(prices.FUNDAMENTALS) >= FUNDAMENTALS_EVERY):
        _, figures_failed = prices.refresh_fundamentals(peers.tickers(), prices.load_fundamentals())
    state["failed"] = failed + [f"{n} (company figures)" for n in figures_failed]
    state["note"] = (f"Fetched {len(names) - len(failed)} of {len(names)} price series."
                     + (f" Not refreshed: {', '.join(state['failed'])}." if state["failed"] else ""))
    print(time.strftime("%H:%M:%S"), state["note"], flush=True)


def _calls_stamp():
    return (modified(sc.DATA), *(modified(p) for p in sorted(plain.SUMMARIES.glob("*.json"))))


@functools.lru_cache(maxsize=1)
def _scored(stamp):
    sc.reference.cache_clear()
    return sc.scored_companies()


def build(stamp):
    """{file name: html} for the dashboard, every company page and the scoring guide."""
    scored = {c["symbol"]: c["history"] for c in _scored(_calls_stamp())}
    saved, figures, summaries = prices.load(), prices.load_fundamentals(), plain.summaries()
    scores = {symbol: history[-1]["score"] for symbol, history in scored.items()}
    pages, rows = {}, []
    for symbol, (name, industry_name, city, about) in nifty.COMPANIES.items():
        history = scored.get(symbol, [])
        market = prices.for_company(saved, symbol)
        compared = peers.compare(symbol, saved, figures, scores)
        subtitle = f"{symbol} \u00b7 {industry_name} \u00b7 head office: {city}"
        body = report.company(name, history, subtitle, about, market, industry.section(compared) if compared else "", summaries.get(symbol))
        pages[f"{symbol}.html"] = report.page(name, body, "company", stamp)
        rows.append({"symbol": symbol, "name": name, "industry": industry_name, "city": city, "history": history, "prices": market,
                     "figures": next((r for r in compared["rows"] if r["symbol"] == symbol), {}) if compared else {}})
    index_symbol, index_name, _ = prices.MARKETS["India"]
    index = (index_name, saved[index_symbol]) if index_symbol in saved else None
    pages["index.html"] = report.page("Nifty 100 earnings calls", dashboard.render(rows, index), "dash", stamp)
    pages["method.html"] = report.page("How scoring works", method.body(_scored(_calls_stamp())), "method", stamp)
    return pages


def ensure_fresh():
    """Pages built from data no more than an hour old (older only if fetching is failing)."""
    # while another thread is refreshing, readers get the pages already built instead of waiting
    if not _lock.acquire(blocking=not state["pages"]):
        return state["pages"]
    try:
        now = time.time()
        if now - updated() >= INTERVAL and now - state["tried"] >= RETRY:
            state["tried"] = now
            fetch_market()
        key = (updated(), _calls_stamp())
        if key != state["key"]:
            state["pages"], state["key"] = build(key[0]), key
        return state["pages"]
    finally:
        _lock.release()


def status():
    at = updated()
    return {"online": online(), "version": int(at), "stale": time.time() - at > 2 * INTERVAL, "failed": len(state["failed"])}


def keep_updating():
    while True:
        try:
            if online():
                ensure_fresh()
        except Exception as error:  # one bad refresh must not stop later ones
            print("refresh failed:", repr(error), flush=True)
        time.sleep(30)
