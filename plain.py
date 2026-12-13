"""Everyday wording. Sentences are built from what was measured or said, and describe only what has happened:
no predictions and no "could" or "might"."""
import datetime as dt
import json
import pathlib
import re
from html import escape as e

SUMMARIES = pathlib.Path(__file__).parent / "data" / "summaries"

VERDICT = {"Strong": "most signs on the call were clearly better than usual", "Positive": "there were more good signs than bad ones",
           "Mixed": "good and bad signs were roughly even", "Cautious": "there were more worrying signs than reassuring ones",
           "Weak": "most signs on the call were clearly worse than usual"}

PILLARS = {  # key: what it measures
    "results": "Whether the figures leaders reported, such as sales and profit, mostly went up or down.",
    "outlook": "How positive and how exact leaders were about the months ahead, including any change to their forecast.",
    "sentiment": "How often leaders used confident words compared with worried or careful ones.",
    "qa": "How worried the analysts' questions sounded, and how often leaders avoided a direct answer.",
    "drivers": "Whether topics such as customer demand, prices and costs were talked about as good news or bad news.",
}

GUIDANCE = {  # value: (short name, what happened)
    "raised": ("Forecast raised", "The company raised its own forecast: it now expects to do better than it said before."),
    "reaffirmed": ("Forecast kept", "The company kept its earlier forecast."),
    "provided": ("Forecast given", "The company gave figures for what it expects."),
    "not provided": ("No forecast figures", "The call had no clear forecast with figures."),
    "lowered": ("Forecast cut", "The company cut its own forecast: it now expects to do worse than it said before."),
    "withdrawn": ("Forecast withdrawn", "The company took back its forecast."),
}

TOPICS = {
    "Demand": "how much customers are buying", "Pricing and margins": "prices charged and profit kept on each sale",
    "Competition": "rival companies", "Tariffs and trade": "import taxes and trade limits",
    "Supply chain": "getting materials and stock where they are needed", "Regulation and legal": "government rules and court cases",
    "Costs and workforce": "spending, staff numbers and rising prices",
    "Investment and technology": "money spent on equipment, research and technology",
    "Shareholder returns": "cash paid to the people who own shares", "Economy": "the wider economy, interest rates and currencies",
}

GLOSSARY = [  # (pattern, term, meaning)
    (r"forecast|guidance", "Forecast (guidance)", "the company's own statement of how it expects to do"),
    (r"revenues?", "Revenue", "all the money taken in from sales, before any costs"),
    (r"net profit|net income|PAT|profit after tax", "Profit after tax (net profit, PAT)", "what is left after all costs and tax"),
    (r"operating profit|operating income", "Operating profit", "profit from running the business, before interest and tax"),
    (r"earnings per share|EPS", "Earnings per share (EPS)", "profit divided by the number of shares"),
    (r"EBITDA", "EBITDA", "profit before interest, tax and the accounting cost of wear and tear on equipment"),
    (r"lending margin|operating margins?|profit margins?|margins?", "Margin", "the share of each sale (or loan) kept as profit"),
    (r"basis points|bps", "Basis points", "hundredths of a percent: 50 basis points is 0.5%"),
    (r"year[- ]over[- ]year|year[- ]on[- ]year|YoY", "Year on year", "compared with the same period one year earlier"),
    (r"sequential(?:ly)?|quarter[- ]on[- ]quarter|QoQ", "Quarter on quarter", "compared with the quarter just before"),
    (r"net interest income|NII", "Net interest income", "interest a bank earns minus the interest it pays"),
    (r"bad loans|NPA", "Bad loans (NPA)", "loans on which borrowers have stopped paying"),
    (r"order book", "Order book", "orders received but not yet delivered"),
    (r"order intake|new orders|bookings|contracts? worth", "New orders", "the value of orders or contracts signed in the period"),
    (r"capex|capital spending", "Capital spending", "money spent on long-lasting things such as factories and equipment"),
    (r"free cash(?: flow)?", "Free cash", "cash left after running the business and paying for equipment"),
    (r"dividends?", "Dividend", "a cash payment to shareholders"),
    (r"inventory|inventories", "Inventory", "goods the company holds but has not sold yet"),
    (r"crores?", "Crore", "10 million. ₹1 crore is ₹1,00,00,000"),
    (r"lakhs?", "Lakh", "1,00,000 (one hundred thousand)"),
    (r"gigawatts?", "Gigawatt", "a measure of power station size: one billion watts"),
    (r"financial year", "Financial year", "in India, April to March"),
]
_TERMS = re.compile("|".join(rf"(?P<t{i}>\b(?:{p})\b)" for i, (p, _, _) in enumerate(GLOSSARY)), re.I)


def summaries():
    """{symbol: written summary of one call}. Each carries the date of the call it describes."""
    found = {}
    for path in sorted(SUMMARIES.glob("*.json")):
        found.update(json.loads(path.read_text(encoding="utf-8")))
    return found


def gloss(escaped):
    """Underline finance words in already-escaped text and explain them on hover (first use of each only)."""
    seen = set()

    def mark(m):
        i = int(m.lastgroup[1:])
        if i in seen:
            return m[0]
        seen.add(i)
        _, term, meaning = GLOSSARY[i]
        return f"<span class=term tabindex=0 data-tip='{e(term)}: {e(meaning)}'>{m[0]}</span>"
    return _TERMS.sub(mark, escaped)


def glossary(page_html):
    """The words that actually appear on a page, as a list."""
    found = {int(m.lastgroup[1:]) for m in _TERMS.finditer(re.sub(r"<[^>]+>", " ", page_html))}
    return "".join(f"<div><dt>{e(GLOSSARY[i][1])}</dt><dd>{e(GLOSSARY[i][2])}.</dd></div>"
                   for i in sorted(found, key=lambda i: GLOSSARY[i][1].lower()))


def level(value):
    for floor, words in ((75, "far better than usual"), (57, "better than usual"), (44, "about usual"), (31, "weaker than usual")):
        if value >= floor:
            return words
    return "far weaker than usual"


def date(iso):
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b %Y}"


def period(row):
    """'FY2027 Q2' as the months it covers: Indian financial years run April to March."""
    m = re.match(r"FY(\d{4}) Q([1-4])", row.get("label", ""))
    if not m:
        return row.get("label", "")
    year, quarter = int(m[1]), int(m[2])
    months = ("April to June", "July to September", "October to December", "January to March")[quarter - 1]
    return f"{months} {year - 1 if quarter < 4 else year}"


def percent(change):
    return f"{change * 100:+.1f}%"


def moved(change):
    if abs(change) < 0.005:
        return "stayed about the same"
    return f"{'rose' if change > 0 else 'fell'} {abs(change) * 100:.1f}%"


def listing(items):
    items = [f"“{i}”" for i in items]  # topic names contain "and", so each one is quoted
    return " and ".join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)


def count(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def facts(r, good, bad):
    """Short sentences on what was said on one call, for calls without a written summary."""
    out = []
    up, down = r["results_up"], r["results_down"]
    if "results" in r["pillars"]:
        out.append(f"Leaders gave {count(up, 'figure')} that went up and {down} that went down.")
    out.append(GUIDANCE[r["guidance"]][1])
    mix = r["tone_mix"]
    out.append(f"Of every 100 sentences from the company, about {mix['positive']} sounded upbeat and {mix['cautious']} sounded careful or worried.")
    if good:
        out.append(f"Good news centred on {listing(good[:3])}.")
    if bad:
        out.append(f"Worries centred on {listing(bad[:3])}.")
    return " ".join(out)


def price(s, market, name, market_name, call_date):
    """What the share price has done since a call. s and market come from prices.since()."""
    gap = (s["change"] - market["change"]) * 100
    compared = ("about the same as the market" if abs(gap) < 1 else
                f"{abs(gap):.1f} points {'better' if gap > 0 else 'worse'} than the market")
    text = (f"Since just before the call on {date(call_date)}, the share price of {name} {moved(s['change'])}. Over the same days the "
            f"{market_name} index {moved(market['change'])}, so the shares did {compared}.")
    if s["week"] is not None:
        text += f" In the first week after the call, the shares {moved(s['week'])}."
    return text
