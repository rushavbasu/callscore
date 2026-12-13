"""Reshapes the transcript layouts different publishers use into 'Name: what they said' lines."""
import re
from collections import Counter

NAME = r"(?:(?:[A-Z]\.)+|[A-Z][\w'\-]+)(?: (?:(?:[A-Z]\.)+|[A-Z][\w'\-]+)){0,3}"
ASK = "Operator: Next question from {0}.\n{0}: "  # announces an analyst so the Q&A reader can tell who is who
FIRST = "Operator: We will now take the first question."


def tidy(text):
    """Drop blank lines and put each speaker marker on the same line as their first words."""
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    return re.sub(r"(?m)^([^:\n]{2,60}:)\n", r"\1 ", text)


def between(text, start=None, end=None):
    """The part after the first `start` line and before the first `end` line, where those exist."""
    if start and (m := re.search(start, text, re.M)):
        text = text[m.end():]
    if end and (m := re.search(end, text, re.M)):
        text = text[:m.start()]
    return text


def motley_fool(text):
    text = between(text, r"^\s*Full Conference Call Transcript\s*$", r"^\s*(?:All earnings call transcripts|More \w+ analysis|Read next)\s*$")
    return tidy(re.sub(rf"(?m)^({NAME}):[ \t]*$", r"\1: ", tidy(text)))


def motley_fool_older(text):
    text = between(text, r"^\s*Prepared Remarks:\s*$",
                   r"^\s*(?:Duration:.*|Call [Pp]articipants:|More \w+ analysis|All earnings call transcripts)\s*$")
    text = tidy(text)
    text = re.sub(r"(?m)^Questions (?:&|and) Answers:$", "", text)
    text = re.sub(r"(?m)^([^\n:]{3,40})\n--\n([^\n]+)$",
                  lambda m: (ASK if "Analyst" in m[2] else "{0}: ").format(m[1]), text)
    return tidy(re.sub(r"(?m)^Operator$", "Operator: ", text))


def factset(text):
    """Dotted rules separate speakers: name, then job title (ending Q for analysts, A for answers)."""
    text = between(text, r"^\s*MANAGEMENT DISCUSSION SECTION\s*$", r"^\s*Disclaimer\s*$")
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    seen = Counter(lines)
    furniture = re.compile(r"1-877-FACTSET.*|Copyright .*|Corrected Transcript|\d{1,2}-[A-Z][a-z]{2}-\d{4}|.*\([A-Z]{1,5}\)|"
                           r"Q\d \d{4} Earnings Call|.*FINANCIAL RESULTS|EARNINGS CALL TRANSCRIPT|FEBRUARY 20\d\d|"
                           r"(?:QUESTION AND ANSWER|MANAGEMENT DISCUSSION) SECTION|\d{1,3}")
    kept = "\n".join(x for x in lines if not (furniture.fullmatch(x) and (seen[x] >= 3 or x.isdigit() or "SECTION" in x)))
    out = []
    for chunk in re.split(r"(?m)^\.{20,}$", kept):
        rows = chunk.strip().splitlines()
        if len(rows) < 2 or ":" in rows[0] or not re.fullmatch(NAME + r"(?: [A-Z][\w'\-]+)?", rows[0]):
            out += rows
            continue
        marked = next((i for i in (1, 2) if i < len(rows) and re.search(r" [QA]$", rows[i])), None)
        asking = marked is not None and rows[marked].endswith(" Q")
        out.append((ASK if asking else "{0}: ").format(rows[0]) + " ".join(rows[(marked or 1) + 1:]))
    return "\n".join(out)


def streetevents(text):
    """LSEG layout: 'Name - Company - Title' on its own line."""
    text = between(text, r"^\s*PRESENTATION\s*$", r"^\s*DISCLAIMER\s*$")
    text = re.sub(r"(?m)^\s*(?:LSEG STREETEVENTS.*|©.*|consent of LSEG.*|[A-Z]+ \d{1,2}, 20\d\d / .*)$", "", text)
    text = tidy(text)
    if (opening := re.search(r"(?m)^Operator$", text)):  # some files lose the section headings
        text = text[opening.start():]
    text = re.sub(r"(?m)^QUESTIONS AND ANSWERS$", FIRST, text)
    text = re.sub(r"(?m)^Operator$", "Operator: ", text)
    text = re.sub(rf"(?m)^({NAME}) - [^\n]*? - ([^\n]*)$", lambda m: (ASK if "Analyst" in m[2] else "{0}: ").format(m[1]), text)
    if FIRST not in text:
        text = text.replace("Operator: Next question from", FIRST + "\nOperator: Next question from", 1)
    return tidy(text.replace("Operator: \n", "Operator: "))


def bracketed(text):
    """'[SPEAKER NAME]' on its own line."""
    text = between(tidy(text), None)
    text = text[text.index("[OPERATOR]"):]
    return tidy(re.sub(r"(?m)^\[([A-Z][A-Z .'\-]+)\]$", lambda m: f"{m[1].title()}: ", text))


def capitals(text):
    """'SPEAKER NAME:' or 'SPEAKER NAME, Firm:'."""
    marker = r"(?m)^([A-Z][A-Z.'\-]+(?: [A-Z][A-Z.'\-]+){0,3})(?:, [^:\n]{2,60})?:[ \t]*"
    text = tidy(text)
    text = text[re.search(marker, text).start():]
    announced = set()

    def replace(m):
        name, said = m[1].title(), m[0]
        if "," in said and name not in announced:  # "NAME, Firm:" marks an analyst's first question
            announced.add(name)
            return ASK.format(name)
        return f"{name}: "
    text = re.sub(marker, replace, text)
    return tidy(text.replace("Operator: Next question from", FIRST + "\nOperator: Next question from", 1))


def prepared_only(text):
    """Intel: dated headings naming each executive, with no question session."""
    lines = "\n".join(x.strip() for x in between(text, None, r"^\s*About Intel\s*$").splitlines() if x.strip())
    marker = rf"(?m)^[^\n]*?({NAME}),\s+(?:chief|interim)[^\n]*:$"
    lines = lines[re.search(marker, lines).start():]
    lines = re.sub(r"(?m)^([^:,\n]{2,40}):(?= )", r"\1 -", lines)  # "DCAI: ..." is a section heading, not a speaker
    return tidy(re.sub(marker, r"\1: ", lines))


def exchange_filing(text):
    """Layouts seen in Indian exchange filings (and a plain pass-through for ordinary transcripts)."""
    text = re.sub(r"(?m)^[ \t]*(?:Page \d+ of \d+|\d{1,3}|External Document ©.*|\d+ © .*)[ \t]*$", "", text)
    lines = [line.strip() for line in text.splitlines()]
    seen = Counter(lines)
    header = re.compile(r".*\bLimited|(?:January|April|May|July|August|October|November) \d{1,2}, 20\d\d")
    text = "\n".join(x for x in lines if x and not (seen[x] >= 5 and header.fullmatch(x)))

    if re.search(r"(?m)^Questioner \(", text):  # "Questioner (Name, Firm)" / "Company Speaker (Name)"
        start = re.search(r"(?m)^PRESENTATION$", text)
        text = text[start.end():] if start else text
        text = re.sub(r"(?mi)^Q&A Session.*$", "Operator: We will now take the first question.", text)
        text = re.sub(r"(?m)^Sh ([^\d\n]+?) +\d\d:\d\d:\d\d.*$", r"\1: ", text)
        text = re.sub(r"(?m)^Company Speaker \((?:Sh )?([^)\n]+?)\s*\).*$", r"\1: ", text)
        text = re.sub(r"(?m)^Questioner \(([^,)\n–]+?)\s*(?:(?:,|–| - )[^)\n]*)?\).*$",
                      r"Operator: Next question from \1.\n\1: ", text)
        return text.replace(": \n", ": ")

    opening = re.search(r"(?m)^Moderator\n(?=(?:.*\n){0,3}?.*welcome)", text)
    if opening:  # speaker name alone on its own line; anything before is a press conference or cover letter
        body = text[opening.start():].splitlines()
        counts = Counter(body)
        announced = set(re.findall(rf"line of ({NAME}) from", "\n".join(body)))

        def is_speaker(x):
            return x == "Moderator" or bool(re.fullmatch(NAME, x)) and " " in x and (counts[x] >= 2 or x in announced)
        return "\n".join(f"{x}: " if is_speaker(x) else x for x in body).replace(": \n", ": ")

    first = re.search(r"(?m)^Moderator ?:", text)
    if first and re.search(r"Scrip|Sub ?:|Regulation 30", text[:first.start()]):  # drop the filing's cover letter
        text = re.sub(r"(?m)^Note ?:", "Note -", text[first.start():])  # a footnote, not a speaker
    return text


# a speaker's name at the start of its own line, maybe with a title: "Mr. Jane Boss - CEO, Acme:" or "Jane Boss, Bank"
HEADER = re.compile(rf"^[^\w\n]{{0,3}}(?:(?:Mr|Ms|Mrs|Dr|Shri|Smt|Sri|CA)\.? ?)?(?P<name>{NAME}|Moderator|Operator)"
                    r"(?P<rest> ?(?:[-\u2013\u2014,(]| :)[^\n]{0,90}?)?(?P<colon> ?:(?: ?(?:CEO|CFO|MD|ED)\b[^\n]{0,80})?)?$")
NOT_A_NAME = re.compile(r"\b(?:Limited|Ltd|Bank|Earnings|Conference|Quarter|Public|Session|Company|Results|Presentation|Call|India|Thank|Yes|So)\b")
ANNOUNCED = rf"(?:line of|question(?:s)? (?:is |comes |will be )?(?:from|with)|we(?:'ll| will) (?:go|move) to)\s+(?:the line of )?(?:(?:Mr|Ms)\.? )?({NAME})"


def headed(text):
    """Layouts where each speaker's name heads its own line and the words follow underneath."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    announced = set(re.findall(ANNOUNCED, " ".join(lines)))
    found = []
    for line in lines:
        m = HEADER.match(line) if len(line) < 130 else None
        name = m and m["name"]
        if name and (name in ("Moderator", "Operator") or " " in name and not NOT_A_NAME.search(name)):
            found.append(m)
        else:
            found.append(None)
    counts = Counter(m["name"] for m in found if m)
    out = []
    for line, m in zip(lines, found):
        if m and (m["name"] in ("Moderator", "Operator") or m["colon"] or counts[m["name"]] >= 2 or m["name"] in announced):
            role = "Moderator" if m["rest"] and "Moderator" in m["rest"] else m["name"]
            out.append(f"\n{role}: ")
        else:
            out.append(line)
    return " ".join(out).replace(" \n", "\n").strip()


def speakers(text):
    return len(re.findall(rf"(?m)^{NAME} ?: |^(?:Moderator|Operator) ?: ", text))


def normalise(text):
    text = re.sub(r"(?m)^[ \t]*\w+ \dQ\d\d Earnings Call[ \t]+\d+[ \t]*$", "", text)  # running page header
    if re.search(r"(?m)^\s*Full Conference Call Transcript\s*$", text):
        return motley_fool(text)
    if re.search(r"(?m)^\s*Prepared Remarks:\s*$", text) and re.search(r"(?m)^\s*--\s*$", text):
        return motley_fool_older(text)
    if "STREETEVENTS" in text:
        return streetevents(text)
    if re.search(r"(?m)^\s*\.{20,}\s*$", text) and "SECTION" in text:
        return factset(text)
    if re.search(r"(?m)^\s*\[OPERATOR\]\s*$", text):
        return bracketed(text)
    if len(re.findall(r"(?m)^\s*[A-Z]{2,} [A-Z]{2,}(?:, [^:\n]{2,60})?:", text)) >= 3:
        return capitals(text)
    if "prepared remarks provided on Intel" in " ".join(text.split()):
        return prepared_only(text)
    usual = exchange_filing(text)
    if speakers(usual) >= 15:
        return usual
    other = headed(text)
    return other if speakers(other) > speakers(usual) else usual
