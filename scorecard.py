"""Rule-based earnings call scorecard (see SCORING_CRITERIA.md). No API key, runs in seconds.

    python scorecard.py                          print every company's scores (the dashboard is app.py)
    python scorecard.py call.txt [previous.txt]  score your own transcript (.txt or .pdf)
"""
import functools, hashlib, io, json, pathlib, re, sys, zipfile
from collections import Counter
from xml.etree import ElementTree

from layouts import NAME as _NAME, normalise

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data" / "nifty_transcripts.jsonl"  # Nifty 100 calls: what is shown, and the yardstick
CACHE = ROOT / "data" / "measures.json"  # measurements saved so restarts are quick
REPORTS = ROOT / "reports"
WEIGHTS = {"results": 25, "outlook": 25, "sentiment": 20, "qa": 15, "drivers": 15}
BANDS = [(70, "Strong"), (57, "Positive"), (44, "Mixed"), (31, "Cautious"), (0, "Weak")]
GUIDANCE_POINTS = {"raised": 25, "reaffirmed": 5, "provided": 0, "not provided": -10, "lowered": -25, "withdrawn": -35}


def rx(pattern):
    return re.compile(r"\b(?:" + pattern + r")\b", re.I)


POSITIVE = rx(r"strong(?:er|est|ly)?|strength|record|growth|grew|growing|improv(?:e|ed|es|ing|ement|ements)|exceed(?:ed|s|ing)?|"
              r"outperform(?:ed|ing|ance)?|accelerat(?:e|ed|es|ing|ion)|momentum|robust|solid|healthy|confiden(?:t|ce)|optimistic|"
              r"excited|pleased|proud|great|excellent|outstanding|opportunit(?:y|ies)|gain(?:s|ed|ing)?|expand(?:ed|ing|s)?|expansion|"
              r"success(?:ful|fully)?|win(?:s|ning)?|benefit(?:s|ed|ing)?|favorabl[ey]|resilien(?:t|ce)|leading|leadership|profitab(?:le|ility)|"
              r"efficien(?:t|cy|cies)|tailwinds?|upside|rebound|recover(?:y|ed|ing)|surge[ds]?|beat")
NEGATIVE = rx(r"declin(?:e|ed|es|ing)|decreas(?:e|ed|es|ing)|weak(?:er|ness|ened)?|soft(?:er|ness)?|headwinds?|challeng(?:e|es|ed|ing)|"
              r"pressur(?:e|es|ed|ing)|difficult(?:y|ies)?|loss(?:es)?|impairment|restructuring|layoffs?|shortfall|disappoint(?:ed|ing|ment)?|"
              r"slow(?:er|ed|ing|down)|constrain(?:ts?|ed|ing)|disrupt(?:ion|ions|ed|ive)?|adverse(?:ly)?|unfavorabl[ey]|concern(?:s|ed|ing)?|"
              r"risk(?:s|y)?|volatil(?:e|ity)|deteriorat(?:e|ed|ing|ion)|miss(?:ed)?|delay(?:s|ed)?|downturn|recession(?:ary)?|"
              r"negative(?:ly)?|fell|drop(?:s|ped|ping)?|worse|worsen(?:ed|ing)?|unfortunately|underperform(?:ed|ing|ance)?|erosion|deficit")
HEDGES = rx(r"challenging|headwinds?|softness|uncertaint(?:y|ies)|uncertain|cautious(?:ly)?|normaliz(?:e|ed|ing|ation)|elongated|mixed|"
            r"choppy|choppiness|transitory|volatility|unpredictable|dynamic environment|wait[- ]and[- ]see|too early")
NEGATORS = {"not", "no", "never", "without", "less", "isn't", "wasn't", "aren't", "weren't", "don't", "didn't", "hardly"}

METRIC = rx(r"revenues?|sales|net income|operating income|earnings|EPS|margins?|cash flow|profits?|orders|backlog|bookings|"
            r"comps|comparable|deliveries|volumes?|production|NII|net interest income|ARR|membership|traffic|"
            r"EBITDA|PAT|NIM|TCV|deposits|advances|loans")
NUMBER = re.compile(r"\d[\d,.]*\s?(?:%|percent|billion|million|basis points|points|bps)|\$\s?\d|double[- ]digit|single[- ]digit|mid[- ]teens|"
                    r"(?:Rs\.?|INR|₹)\s?\d|\d[\d,.]*\s?(?:crores?|lakhs?|bn|mn)\b", re.I)
UP = rx(r"up|grew|grow(?:th|ing|s)?|increas(?:e|ed|es|ing)|rose|record|improv(?:ed|ing|ement)|expand(?:ed|ing)|exceed(?:ed|ing)|"
        r"accelerat(?:ed|ing)|higher|gain(?:ed)?|above")
DOWN = rx(r"down|declin(?:e|ed|es|ing)|decreas(?:e|ed|es|ing)|fell|lower|contract(?:ed|ion)|drop(?:ped)?|below|loss|negative|deleverage")
EXPENSE = rx(r"expenses?|costs?|SG&A|OpEx|tax rate|charge[- ]?offs?")
FORWARD = rx(r"expect(?:s|ed|ing|ation|ations)?|anticipat(?:e|ed|es|ing)|forecast(?:ed|ing)?|guidance|outlook|going forward|looking ahead|"
             r"we will|we'll|we plan|next quarter|next year|on track to|remainder of the year|second half")

_GUIDE = r"(?:guidance|outlook|full[- ]year (?:forecast|expectations?|range))"
GUIDANCE = [  # first match wins, in this order
    ("withdrawn", rf"(?:withdr[ae]w\w*|suspend\w*)\b[^.]{{0,60}}\b{_GUIDE}|{_GUIDE}\b[^.]{{0,40}}\b(?:withdrawn|suspended)|(?:not|no longer) (?:be )?(?:providing|issuing)\b[^.]{{0,40}}\b{_GUIDE}"),
    ("lowered", rf"^(?=.*\brevis\w+\b)(?=.*\b{_GUIDE})(?=.*\b(?:softer|weaker|downward|lower[- ]than)\b)|"
                rf"(?:lower(?:ed|ing)|reduc(?:ed|ing)|cutting|revis(?:ed|ing) down(?:ward)?)\b (?:our |the )?(?:[\w'-]+ ){{0,5}}?{_GUIDE}|{_GUIDE}\b[^.]{{0,30}}\b(?:has been |have been |is being |was )(?:lowered|reduced|revised down)"),
    ("raised", rf"^(?=.*\brevis\w+\b)(?=.*\b{_GUIDE})(?=.*\bupwards?\b)|"
               rf"(?:rais(?:e|ed|ing)|increas(?:ed|ing)|lift(?:ed|ing))\b (?:our |the )?(?:[\w'-]+ ){{0,5}}?{_GUIDE}|{_GUIDE}\b[^.]{{0,30}}\b(?:has |have |is |was )(?:been )?(?:raised|increased)"),
    ("reaffirmed", rf"(?:reaffirm(?:ed|ing)?|reiterat(?:e|ed|ing)|maintain(?:ed|ing)?)\b (?:our |the )?(?:[\w'-]+ ){{0,5}}?{_GUIDE}|{_GUIDE}\b[^.]{{0,40}}\b(?:unchanged|reaffirmed|continues to be|remains unchanged)"),
]

DEFLECT = re.compile(
    r"not (?:going to|gonna) (?:comment|get into|guide|provide|speculate|give|talk about)|(?:won't|wouldn't|can't|cannot) "
    r"(?:comment|get into|speculate|guide|give you|predict|speak to)|(?:we )?(?:don't|do not) (?:guide|provide|break (?:that |it )?out|disclose|"
    r"give (?:guidance|that)|comment)|too early to (?:say|tell|call|know)|not (?:in a position|prepared|ready) to|"
    r"(?:hard|difficult|impossible) to (?:say|predict|know|tell|forecast|call)|we'll (?:have to see|update you|share more)|stay tuned|"
    r"nothing (?:new )?to (?:announce|share|add)|remains to be seen|not providing", re.I)

THEMES = {
    "Demand": r"demand|orders|bookings|backlog|traffic|customer growth|sell[- ]through|consumption",
    "Pricing and margins": r"pric(?:e|es|ing)|margins?|discount(?:s|ing)?|promotion(?:s|al)?|markdowns?",
    "Competition": r"competit(?:ion|ive|or|ors)|market share",
    "Tariffs and trade": r"tariffs?|trade (?:policy|war|restrictions?)|export controls?|duties",
    "Supply chain": r"supply|supplier(?:s)?|inventor(?:y|ies)|capacity|logistics|shipping",
    "Regulation and legal": r"regulat(?:ion|ions|ory|or|ors)|litigation|lawsuits?|antitrust|legislation|legal|FDA",
    "Costs and workforce": r"costs?|expenses?|headcount|layoffs?|wages?|inflation|restructuring",
    "Investment and technology": r"invest(?:ment|ments|ing)?|capex|capital expenditures?|AI|artificial intelligence|R&D|innovation|data centers?",
    "Shareholder returns": r"dividends?|buybacks?|repurchas(?:e|es|ed|ing)|return(?:ed)? to shareholders",
    "Economy": r"macro(?:economic)?|consumers?|recession|interest rates?|economy|economic|currency|foreign exchange|geopolitical",
}
THEMES = {name: rx(p) for name, p in THEMES.items()}

# ---------- parsing ----------
def read_transcript(data: bytes):
    """Text from a .txt, .pdf or .docx file."""
    if data[:4] == b"PK\x03\x04":  # a .docx is a zip holding one XML document
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if z.getinfo("word/document.xml").file_size > 20_000_000:  # guards against zip bombs
                    raise ValueError("That Word file is too large.")
                xml = z.read("word/document.xml")
            if b"<!DOCTYPE" in xml:
                raise ValueError("That Word file is not a normal document.")
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            parts = {ns + "t": None, ns + "br": "\n", ns + "tab": " "}
            return "\n".join("".join(el.text or "" if parts[el.tag] is None else parts[el.tag]
                                     for el in paragraph.iter() if el.tag in parts)
                             for paragraph in ElementTree.fromstring(xml).iter(ns + "p"))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            raise ValueError("Could not read that Word file. Upload a .docx, .pdf or .txt transcript.")
    if data[:5] == b"%PDF-":
        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
        words = text.split()
        if sum(len(w) > 20 for w in words) > len(words) / 100:  # the file stores no spaces; PyMuPDF rebuilds them
            import pymupdf
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                text = "\n".join(page.get_text() for page in doc)
        return text
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    raise ValueError("Could not read this file. Upload a .txt, .pdf or .docx transcript.")


SPEAKER = re.compile(r"^([A-Z][\w.'\-]*(?: [A-Z(][\w.'\-)]*){0,4}):\s+(.*)$")


# Some sources run speakers together mid-line: "go ahead. Jane Doe : Thanks" or "[Operator instructions] Jane Doe, Bank: Thanks"
EMBEDDED = ((re.compile(rf"(?<=[.?!,\]\-])\s+({_NAME}) : "), r"\n\1: "),
            (re.compile(rf"\[Operator [Ii]nstructions\]\s+({_NAME}), [A-Z][\w&.' ]+?: "),
             r"\nOperator: Next question from \1.\n\1: "))
# how a moderator announces the next analyst; a surname follows within a few words
INTRO = r"(?:line of|question\b.{0,40}?\b(?:from|with)\b|we(?:'ll| will) go to).{0,40}?\b"


def parse_turns(text):
    text = normalise(text)
    for pattern, replacement in EMBEDDED:
        text = pattern.sub(replacement, text)
    turns = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = SPEAKER.match(line)
        if m:
            turns.append([m[1], m[2]])
        elif turns:
            turns[-1][1] += " " + line
        else:
            turns.append(["Unknown", line])
    return turns


def split_qa(turns):
    """(prepared remarks, Q&A turns). Q&A starts at the first hand-over to a first question."""
    start_rx = re.compile(r"first question|(?:begin|start|open)\w* (?:the |our |up )?(?:the )?(?:Q&A|question)|"
                          r"(?:move|turn|transition)\w* (?:now )?(?:over )?to (?:the |our )?Q&A|question-and-answer session will be conducted|"
                          r"will now (?:be happy to )?take (?:your |the )?questions", re.I)
    handover = re.compile(r"first question (?:comes |is )?from", re.I)  # the very first line may already be one
    for i, (speaker, text) in enumerate(turns):
        if start_rx.search(text) and (i >= 1 or handover.search(text)):
            return turns[:i], turns[i:]
    return turns, []


def label_qa(prepared, qa):
    """[(role, speaker, text)] with role 'analyst' or 'management'."""
    execs = {s for s, _ in prepared}
    asks, handovers = {}, {}
    for s, t in qa:
        asks.setdefault(s, []).append("?" in t)
        # a short turn that passes the floor to the next question marks a moderator (operator or investor relations)
        handovers.setdefault(s, []).append(len(t.split()) < 60 and bool(
            re.search(r"(?:next|first|last|final) question|question,? please|follow[- ]up(?: question)?\?", t, re.I)))
    operators = {s for s, h in handovers.items() if s.lower() in MODERATORS or sum(h) / len(h) >= 0.5}
    intros = " ".join(t for s, t in qa if s in operators)
    announced = {s for s in asks if re.search(INTRO + re.escape(s.split()[-1]) + r"\b", intros, re.I)}  # surname: "Bob" vs "Robert"
    replied_to, last = {}, None  # an executive answers many different announced analysts
    for s, _ in qa:
        if s in announced:
            last = s
        elif last:
            replied_to.setdefault(s, set()).add(last)
    out = []
    for s, t in qa:
        if s in operators:
            continue
        asking = sum(asks[s]) / len(asks[s]) > 0.5 and len(replied_to.get(s, ())) < 3
        # some transcripts name questioners only as "Participant" or "Analyst"
        analyst = s in ("Participant", "Analyst") or s not in execs and (s in announced or asking)
        out.append(("analyst" if analyst else "management", s, t))
    return out


MODERATORS = ("operator", "moderator")
BOILERPLATE = rx(r"forward[- ]looking|non-GAAP|unless otherwise|reconciliations?|safe harbor|risks and uncertainties")


def sentences(turns):
    return [(s, x.strip()) for s, t in turns for x in re.split(r"(?<=[.?!])\s+", t)
            if len(x.split()) >= 4 and not BOILERPLATE.search(x)]


def polarity(sentence):
    """(positive hits, negative hits); a negated positive counts as negative."""
    pos = neg = 0
    for regex, is_pos in ((POSITIVE, True), (NEGATIVE, False)):
        for m in regex.finditer(sentence):
            negated = bool(NEGATORS & set(sentence[:m.start()].lower().split()[-3:]))
            if is_pos:
                pos, neg = pos + (not negated), neg + negated
            elif not negated:
                neg += 1
    return pos, neg


def net(pos, neg, k=3):
    return (pos - neg) / (pos + neg + k)


def quote(speaker, text):
    words = text.split()
    return {"speaker": speaker, "text": " ".join(words[:90]) + (" ..." if len(words) > 90 else "")}


def top(items, n=3):
    """Highest-ranked distinct sentences of readable length from [(rank, speaker, sentence)]."""
    seen, out = set(), []
    for _, s, x in sorted(items, key=lambda i: -i[0]):
        if x not in seen and 8 <= len(x.split()) <= 60:
            seen.add(x)
            out.append(quote(s, x))
        if len(out) == n:
            break
    return out


def add_context(found, turns, analysts):
    """Give every quote the sentence before and after it, and the speaker's side, so a reader can follow it."""
    around = {}
    for speaker, turn in turns:
        parts = [x.strip() for x in re.split(r"(?<=[.?!])\s+", turn) if x.strip()]
        for i, x in enumerate(parts):
            around.setdefault((speaker, quote(speaker, x)["text"]),
                              (parts[i - 1] if i else "", parts[i + 1] if i + 1 < len(parts) else ""))

    def walk(value):
        if isinstance(value, dict) and value.keys() >= {"speaker", "text"}:
            before, after = (x.split() for x in around.get((value["speaker"], value["text"]), ("", "")))
            value["before"] = ("... " if len(before) > 40 else "") + " ".join(before[-40:])
            value["after"] = " ".join(after[:40]) + (" ..." if len(after) > 40 else "")
            value["role"] = "analyst" if value["speaker"] in analysts else "company"
        elif isinstance(value, (dict, list)):
            for x in value.values() if isinstance(value, dict) else value:
                walk(x)
    walk(found)


# ---------- raw measurements ----------
def _rules():
    """Changes whenever the measuring code changes, which retires saved measurements."""
    return hashlib.sha1(b"".join((ROOT / name).read_bytes() for name in ("scorecard.py", "layouts.py"))).hexdigest()


def _key(text):
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()


@functools.cache
def _saved():
    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))
        return data["calls"] if data["rules"] == _rules() else {}
    except (OSError, ValueError, KeyError):
        return {}


@functools.lru_cache(maxsize=512)
def measure(text):
    """Cached, because every call is also part of the yardstick. Callers must not change the result."""
    return _saved().get(_key(text)) or _measure(text)


def _measure(text):
    turns = parse_turns(text)
    words = sum(len(t.split()) for _, t in turns)
    if words < 400:
        raise ValueError(f"Only {words} words found. Upload the full call transcript as text (a picture of a page holds no text).")
    prepared, qa_raw = split_qa(turns)
    qa = label_qa(prepared, qa_raw)
    analysts = {s for role, s, _ in qa if role == "analyst"}
    mgmt_turns = [(s, t) for s, t in prepared if s.lower() not in MODERATORS] + [(s, t) for r, s, t in qa if r == "management"]
    mgmt = sentences(mgmt_turns)
    mgmt_words = sum(len(t.split()) for _, t in mgmt_turns) or 1
    m = {"words": words, "warnings": [], "raw": {}}

    # 1 reported results
    ups, downs = [], []
    for s, x in mgmt:
        if not (METRIC.search(x) and NUMBER.search(x)) or FORWARD.search(x):
            continue
        if EXPENSE.search(x) and not re.search(r"revenue|sales|income|margin|earnings|EPS", x, re.I):
            continue
        u, d = UP.search(x), DOWN.search(x)
        # the first direction word is the headline: "margins declined ... due to higher markdowns" is a fall
        if u and (not d or u.start() < d.start()):
            ups.append((len(UP.findall(x)) + len(NUMBER.findall(x)), s, x))
        elif d:
            downs.append((len(DOWN.findall(x)) + len(NUMBER.findall(x)), s, x))
    if len(ups) + len(downs) >= 3:
        m["raw"]["results"] = net(len(ups), len(downs))
    else:
        m["warnings"].append("Too few numeric results statements to score reported results.")
    m["results_up"], m["results_down"] = len(ups), len(downs)
    m["good_numbers"], m["bad_numbers"] = top(ups), top(downs)

    # 2 outlook
    fwd = [(s, x) for s, x in mgmt if FORWARD.search(x)]
    action, evidence = None, []
    for label, pattern in GUIDANCE:
        hits = [(s, x) for s, x in mgmt if re.search(pattern, x, re.I)
                and not re.search(r"(?:\bnot|n't)(?: \w+){0,3} (?:rais|lower|chang|withdr|suspend)|strategic outlook", x, re.I)
                and not re.search(r"\bhad (?:\w+ )?(?:reduced|lowered|raised|increased)\b|\b(?:earlier|last (?:quarter|year)) (?:we )?(?:reduced|lowered|raised)|\blast \w+ years\b|\byears prior\b", x, re.I)
                # "we/our" keeps out statements about a subsidiary or about other companies' guidance
                and (label in ("raised", "lowered") or re.search(r"\b(?:we|our)\b", x, re.I))]
        if hits:
            action, evidence = label, hits
            break
    numeric = [(s, x) for s, x in fwd if NUMBER.search(x)]
    if action is None:
        action, evidence = ("provided", numeric) if len(numeric) >= 3 else ("not provided", [])
    m["guidance"] = action
    m["guidance_quotes"] = [quote(s, x) for s, x in evidence[:2]]
    m["outlook_quotes"] = top([(bool(re.search(r"expect|guidance|outlook", x, re.I)) + len(NUMBER.findall(x)), s, x) for s, x in numeric], 4)
    if fwd:
        p, n = map(sum, zip(*(polarity(x) for _, x in fwd)))
        m["raw"]["fwd_tone"] = net(p, n)
        m["raw"]["fwd_numbers"] = len(numeric) / len(fwd)
    m["specificity"] = "gives numbers" if len(numeric) >= 3 else "talks in general terms" if fwd else "says nothing about the future"

    # 3 sentiment
    scored = [(polarity(x), s, x) for s, x in mgmt]
    pos, neg = sum(p for (p, _), _, _ in scored), sum(n for (_, n), _, _ in scored)
    hedges = sum(len(HEDGES.findall(x)) for _, x in mgmt)
    m["raw"]["tone"] = net(pos, neg)
    m["raw"]["hedging"] = 1e4 * hedges / mgmt_words
    total = len(scored) or 1
    cautious = sum(1 for (p, n), _, x in scored if n > p or HEDGES.search(x))
    positive = sum(1 for (p, n), _, x in scored if p > n and not HEDGES.search(x))
    m["tone_mix"] = {"positive": round(100 * positive / total), "cautious": round(100 * cautious / total)}
    m["tone_mix"]["neutral"] = 100 - sum(m["tone_mix"].values())
    m["hedges_per_10k"] = round(m["raw"]["hedging"], 1)
    m["cautious_quotes"] = top([(2 * len(HEDGES.findall(x)) + n - p, s, x) for (p, n), s, x in scored if n > p or HEDGES.search(x)])
    m["confident_quotes"] = top([(p - 2 * n, s, x) for (p, n), s, x in scored if p > n])

    # 4 analyst Q&A: one exchange = an analyst turn plus the management answers that follow it
    exchanges = []
    for role, s, t in qa:
        if role == "analyst" and len(t.split()) >= 15:  # skips "thank you" turns
            exchanges.append({"analyst": s, "question": t, "answers": []})
        elif role == "management" and exchanges:
            exchanges[-1]["answers"].append((s, t))
    exchanges = [e for e in exchanges if e["answers"]]
    if len(exchanges) >= 3:
        for e in exchanges:
            e["deflected"] = [(s, x) for s, x in sentences(e["answers"]) if DEFLECT.search(x)]
            qwords = len(e["question"].split())
            e["concern"] = 100 * (len(NEGATIVE.findall(e["question"])) + len(HEDGES.findall(e["question"]))) / qwords
        m["raw"]["deflect"] = sum(bool(e["deflected"]) for e in exchanges) / len(exchanges)
        m["raw"]["concern"] = sum(e["concern"] for e in exchanges) / len(exchanges)
        m["deflections"] = [quote(s, x) for e in exchanges for s, x in e["deflected"][:1]][:3]
        worried = sorted(exchanges, key=lambda e: -e["concern"])[:3]
        m["worries"] = [quote(e["analyst"], max((x for _, x in sentences([("", e["question"])])), key=lambda x: sum(polarity(x)[1:]) + len(HEDGES.findall(x)), default=e["question"]))
                        for e in worried if e["concern"] > 0]
    else:
        m["deflections"], m["worries"] = [], []
        m["warnings"].append("Fewer than 3 analyst questions could be identified (lines need the form 'Name: text'), so analyst Q&A is not scored.")
    m["questions"], m["analysts"] = len(exchanges), len(analysts)

    # 5 themes
    everyone = mgmt + sentences([(s, t) for r, s, t in qa if r == "analyst"])
    m["themes"] = {}
    for name, regex in THEMES.items():
        hits = [(polarity(x), s, x) for s, x in everyone if regex.search(x)]
        if len(hits) < 3:
            continue
        good = [(p - n, s, x) for (p, n), s, x in hits if p > n]
        bad = [(n - p, s, x) for (p, n), s, x in hits if n > p]
        m["themes"][name] = {"mentions": len(hits), "per_10k": 1e4 * len(hits) / words, "net": net(len(good), len(bad)),
                             "n_good": len(good), "n_bad": len(bad),
                             "good": top(good), "bad": top(bad)}
    if m["themes"]:
        total = sum(t["mentions"] for t in m["themes"].values())
        m["raw"]["themes"] = sum(t["net"] * t["mentions"] for t in m["themes"].values()) / total
    add_context(m, mgmt_turns + [(s, t) for r, s, t in qa if r == "analyst"], analysts)
    return m


# ---------- scoring ----------
@functools.cache
def reference():
    """Raw measures of the reference calls: the yardstick that makes 50 mean 'typical'."""
    if not DATA.exists():
        raise ValueError("Reference calls missing. Run: python find_nifty.py, then python ingest_nifty.py")
    with DATA.open(encoding="utf-8") as lines:
        texts = [json.loads(line)["content"] for line in lines]
    dist = {}
    for text in texts:
        for k, v in measure(text)["raw"].items():
            dist.setdefault(k, []).append(v)
    if any(_key(t) not in _saved() for t in texts):
        temp = CACHE.with_suffix(".tmp")
        temp.write_text(json.dumps({"rules": _rules(), "calls": {_key(t): measure(t) for t in texts}}), encoding="utf-8")
        temp.replace(CACHE)
        _saved.cache_clear()
    return dist


def percentile(value, population):
    return 100 * (sum(p < value for p in population) + 0.5 * sum(p == value for p in population)) / len(population)


def verdict(score):
    return next(name for floor, name in BANDS if score >= floor)


def score_measures(m):
    ref, raw = reference(), m["raw"]
    pct = {k: percentile(v, ref[k]) for k, v in raw.items()}
    for k in ("hedging", "deflect", "concern"):  # lower is better
        if k in pct:
            pct[k] = 100 - pct[k]
    p = {}
    if "results" in pct:
        p["results"] = pct["results"]
    if "fwd_tone" in pct:
        p["outlook"] = 0.8 * pct["fwd_tone"] + 0.2 * pct["fwd_numbers"] + GUIDANCE_POINTS[m["guidance"]]
    p["sentiment"] = 0.7 * pct["tone"] + 0.3 * pct["hedging"]
    if "deflect" in pct:
        p["qa"] = 0.5 * pct["deflect"] + 0.5 * pct["concern"]
    if "themes" in pct:
        p["drivers"] = pct["themes"]
    p = {k: round(min(100, max(0, v))) for k, v in p.items()}
    total = round(sum(WEIGHTS[k] * v for k, v in p.items()) / sum(WEIGHTS[k] for k in p))
    return {**m, "pillars": p, "score": total, "verdict": verdict(total)}


def score_text(text, prior_text=None):
    result = score_measures(measure(text))
    if prior_text:
        result["prior"] = score_measures(measure(prior_text))
    return result


# ---------- command line ----------
SHOWN = 4  # latest call plus the three before it


def label(row):
    return f"FY{row['year']} Q{row['quarter']}"


def load_calls():
    """{symbol: [rows oldest first]} for every company that has transcripts."""
    calls = {}
    if DATA.exists():
        for line in DATA.open(encoding="utf-8"):
            row = json.loads(line)
            calls.setdefault(row["symbol"], []).append(row)
    return calls


def scored_companies():
    """[{symbol, history}] with each company's latest calls scored, oldest first."""
    companies = []
    for symbol, rows in load_calls().items():
        history = [{**score_measures(measure(r["content"])), "label": label(r), "date": r["date"][:10], "url": r.get("url", "")}
                   for r in rows[-SHOWN:]]
        companies.append({"symbol": symbol, "history": history})
    return companies


def main(argv):
    if argv:
        import report
        REPORTS.mkdir(exist_ok=True)
        paths = [pathlib.Path(a) for a in argv[:2]]
        history = [{**score_text(read_transcript(p.read_bytes())), "label": p.stem} for p in reversed(paths)]
        name = paths[0].stem
        out = REPORTS / f"{name}.html"
        out.write_text(report.page(name, report.company(name, history)), encoding="utf-8")
        print(f"{name}: {history[-1]['score']}/100 {history[-1]['verdict']}\nReport: {out}")
        return
    for c in scored_companies():
        s = c["history"][-1]
        print(f"{c['symbol']:<11} {s['label']} {s['date']}  {s['score']:>3} {s['verdict']:<9} trail {[h['score'] for h in c['history']]}  "
              f"guidance={s['guidance']} pillars={s['pillars']}")
    print("\nFor the live dashboard run: python app.py")


if __name__ == "__main__":
    main(sys.argv[1:])
