"""Build the public website into _site/ from data/calls.json and today's share prices (run by GitHub Actions)."""
import functools
import json
import pathlib
import sys
import time

import live
import nifty
import prices
import report
import scorecard as sc

ROOT = pathlib.Path(__file__).parent


def main():
    saved = json.loads((ROOT / "data" / "calls.json").read_text(encoding="utf-8"))
    sc.scored_companies = lambda: saved["companies"]  # scores were worked out before publishing
    sc.reference = functools.cache(lambda: saved["reference"])
    report.STATIC = True

    live.fetch_market(force_fundamentals=True)
    stored = prices.load()
    have = sum(prices.ticker(s) in stored for s in nifty.COMPANIES)
    if have < 0.9 * len(nifty.COMPANIES):  # failing here keeps the last good site online
        sys.exit(f"Only {have} of {len(nifty.COMPANIES)} share prices could be fetched; not publishing.")

    stamp = int(time.time())
    out = ROOT / "_site"
    out.mkdir(exist_ok=True)
    pages = live.build(stamp)
    for name, html in pages.items():
        (out / name).write_text(html, encoding="utf-8")
    (out / "version.json").write_text(json.dumps({"online": True, "version": stamp}), encoding="utf-8")
    assert "index.html" in pages and "href='upload'" not in pages["index.html"]
    print(f"built {len(pages)} pages from {have} price series")


if __name__ == "__main__":
    main()
