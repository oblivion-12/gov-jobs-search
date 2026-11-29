"""Text classification and field extraction for recruitment notices.

Everything here is pure functions over strings so it can be unit-tested
without network access.
"""
from __future__ import annotations

import re
from datetime import date

# ---------------------------------------------------------------- link type
RECRUIT_RE = re.compile(
    r"recruit|vacanc|advertisement|\badvt\b|\bad\.? ?no|engagement|appointment"
    r"|walk[- ]?in|post\s*s?\s+of|posts\b|apprentice|notification\s+for|apply\s+online"
    r"|bharti|भर्ती|रिक्ति|विज्ञापन|नियुक्ति|career",
    re.I,
)
TYPE_RULES = [
    ("result", re.compile(
        r"\bresult|final\s+select|merit\s+list|select(?:ed|ion)\s+list|selected\s+candidate|shortlist|short-listed"
        r"|provisionally\s+(?:selected|qualified|shortlisted)|qualified\s+candidates|interview\s+schedule"
        r"|schedule\s+(?:of|for)\s+interview|document\s+verification|\bdv\b|\bpeme\b|wait\s*-?\s*list|cut\s*-?\s*off"
        r"|marks\s+of|score\s*card|rejection\s+(?:notice|list)|rejected\s+candidates|परिणाम|चयन\s+सूची", re.I)),
    ("admit_card", re.compile(
        r"admit\s*card|e-?admit|call\s*letter|hall\s*ticket|mock\s*test|application\s+status|exam\s+city"
        r"|exam\s+date|personality\s+test\s+date|interview\s+date|correction\s*(?:/|window|form)|edit\s+form|प्रवेश\s*पत्र", re.I)),
    ("answer_key", re.compile(r"answer\s*key|उत्तर\s*कुंजी", re.I)),
    ("syllabus", re.compile(r"syllabus|exam\s+pattern|scheme\s+of\s+exam|पाठ्यक्रम", re.I)),
    ("calendar", re.compile(r"calendar|tentative\s+schedule|annual\s+plan|कैलेंडर", re.I)),
    ("corrigendum", re.compile(r"corrigendum|addendum|extension|extended|शुद्धि", re.I)),
    ("recruitment", RECRUIT_RE),
]
IGNORE_RE = re.compile(
    r"tender|\brti\b|auction|e-?procure|quotation|\beoi\b|expression\s+of\s+interest"
    r"|annual\s+report|press\s+release|circular\s+for\s+staff|pension|holiday|\bgem/\d|two-factor|सूचना\s+का\s+अधिकार",
    re.I,
)


def classify(text: str) -> str | None:
    """Return notice type or None if the link is not job-related."""
    if not text or IGNORE_RE.search(text):
        return None
    for kind, rx in TYPE_RULES:
        if rx.search(text):
            return kind
    return None


# ---------------------------------------------------------------- dates
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_D_NUM = r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})"
_D_TXT = r"(\d{1,2})(?:st|nd|rd|th)?[\s.-]*([A-Za-z]{3,9})[\s.,-]*(\d{4})"
_D_TXT_US = r"([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"
DATE_RE = re.compile(f"{_D_NUM}|{_D_TXT}|{_D_TXT_US}")


def _mk(y: int, m: int, d: int) -> date | None:
    if y < 100:
        y += 2000
    try:
        dt = date(y, m, d)
    except ValueError:
        return None
    return dt if 2000 <= dt.year <= 2035 else None


def parse_dates(text: str) -> list[tuple[int, date]]:
    """All dates in text with their character offsets (Indian DD-MM-YYYY order)."""
    out = []
    for m in DATE_RE.finditer(text):
        g = m.groups()
        dt = None
        if g[0]:
            dt = _mk(int(g[2]), int(g[1]), int(g[0]))
        elif g[3]:
            mon = MONTHS.get(g[4][:3].lower())
            dt = mon and _mk(int(g[5]), mon, int(g[3]))
        elif g[6]:
            mon = MONTHS.get(g[6][:3].lower())
            dt = mon and _mk(int(g[8]), mon, int(g[7]))
        if dt:
            out.append((m.start(), dt))
    return out


CLOSE_KW = re.compile(
    r"last\s+date|closing\s+date|closes?\s+on|close\s+date|end\s+date|up\s*to|upto|till|before"
    r"|deadline|(?<=\d{4})\s+(?:to|till)\b|अंतिम\s+तिथि|अन्तिम\s+तिथि", re.I)
OPEN_KW = re.compile(
    r"opening\s+date|start(?:ing)?\s+date|commence|starts?\s+(?:on|from)|open(?:s|ed)?\s+(?:on|from)"
    r"|from\s+date|online\s+application\s+from|registration\s+(?:from|starts?)|application\s+begins?"
    r"|begin(?:s|ning)?\s+(?:on|from|date)?|apply\s+(?:online\s+)?(?:start|from)|प्रारंभ", re.I)


def _date_after_keyword(text: str, kw: re.Pattern, window: int = 140) -> date | None:
    dates = parse_dates(text)
    for km in kw.finditer(text):
        for pos, dt in dates:
            if km.end() - 5 <= pos <= km.end() + window:
                return dt
    return None


def extract_dates(text: str) -> dict:
    return {
        "opens": _iso(_date_after_keyword(text, OPEN_KW)),
        "closes": _iso(_date_after_keyword(text, CLOSE_KW)),
    }


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


# ---------------------------------------------------------------- vacancies
CAT_ALIASES = {
    "UR": r"UR|GEN(?:ERAL)?|UNRESERVED",
    "SC": r"SC",
    "ST": r"ST",
    "OBC": r"OBC(?:\s*\(?NCL\)?)?|BC",
    "EWS": r"EWS",
    "PwBD": r"PwBD|PWD|PH|DIVYANG\w*",
    "ExSM": r"ESM|EXSM|EX-?SM|EX-?SERVICEM[AE]N",
}
_CAT_COUNT = {
    k: re.compile(rf"(?<![A-Za-z])(?:{v})(?![A-Za-z])\s*[-:=(]?\s*(\d{{1,5}})(?!\s*(?:%|years|yrs|\d))", re.I)
    for k, v in CAT_ALIASES.items()
}
TOTAL_RE = re.compile(
    r"(?:total\s*(?:no\.?\s*of\s*)?(?:posts?|vacanc\w+)\s*[-:=]?\s*(\d[\d,]{0,6}))"
    r"|(?:(\d[\d,]{0,6})\s*(?:\(?\s*tentative\s*\)?\s*)?(?:posts|vacancies|पद))",
    re.I,
)


def extract_vacancies(text: str) -> dict:
    """Best-effort category-wise counts.

    Only returned when the text has a clear "CAT n" pattern; the UI always
    labels these as auto-read and links the PDF for confirmation.
    """
    res: dict = {}
    totals = []
    for m in TOTAL_RE.finditer(text):
        n = int((m.group(1) or m.group(2)).replace(",", ""))
        if 0 < n < 200000:
            totals.append(n)
    if totals:
        res["total"] = max(totals)
    cats = {}
    for cat, rx in _CAT_COUNT.items():
        vals = [int(m.group(1)) for m in rx.finditer(text)]
        vals = [v for v in vals if v < 200000]
        if vals:
            cats[cat] = sum(vals) if len(vals) <= 40 else None
    cats = {k: v for k, v in cats.items() if v}
    # Need at least UR + two other categories to trust it as a reservation split.
    if "UR" in cats and len(cats) >= 3:
        res["categories"] = cats
    else:
        table = category_table(text)
        if table:
            res["categories"] = table
    return res


_CAT_TOKEN = re.compile(rf"^(?:{'|'.join(f'(?P<{k}>{v})' for k, v in CAT_ALIASES.items())}|(?P<Total>TOTAL))$", re.I)


def _cat_of(token: str) -> str | None:
    m = _CAT_TOKEN.match(token.strip(" .:-()|"))
    return m.lastgroup if m else None


def category_table(text: str) -> dict | None:
    """Read a header row of categories followed by a row of numbers, e.g.

        UR  EWS  OBC  SC  ST  Total
        184  45  119  68  34   450

    (one line each, as text from PDFs or flattened HTML tables). Sums all
    such tables in the text (one per post).
    """
    lines = [ln for ln in text.splitlines() if ln.strip()]
    found: dict = {}
    for i, ln in enumerate(lines[:-1]):
        toks = re.split(r"[\s|,]+", ln.strip())
        cats = [_cat_of(t) for t in toks if t]
        if len(cats) < 3 or None in cats or "UR" not in cats:
            continue
        for nxt in lines[i + 1:i + 3]:
            nums = re.findall(r"(?<![\d/.-])\d{1,6}(?![\d/.-])", nxt)
            if len(nums) == len(cats):
                for c, n in zip(cats, nums):
                    if c != "Total":
                        found[c] = found.get(c, 0) + int(n)
                break
    return found or None


RES_MENTION = re.compile(r"(?<![A-Za-z])(SC|ST|OBC|EWS|PwBD|PWD|ESM|Ex-?Servicem[ae]n)(?![A-Za-z])", re.I)


def categories_mentioned(text: str) -> list[str]:
    found = set()
    for m in RES_MENTION.finditer(text):
        t = m.group(1).upper()
        t = {"PWD": "PwBD", "PWBD": "PwBD", "ESM": "ExSM"}.get(t, t)
        if t.startswith("EX"):
            t = "ExSM"
        found.add(t)
    return sorted(found)


# ---------------------------------------------------------------- education
EDU_RULES = [
    ("8th", r"\b8th\b|middle\s+pass|class\s*viii"),
    ("10th", r"\b10th\b|matric|high\s*school|ssc\s+pass|class\s*x\b|secondary\s+school"),
    ("12th", r"\b12th\b|intermediate|10\s*\+\s*2|hsc\b|higher\s+secondary|class\s*xii"),
    ("ITI", r"\biti\b|ncvt|scvt|trade\s+certificate"),
    ("Diploma", r"\bdiploma\b"),
    ("Graduate", r"graduat|bachelor'?s?\s+degree|\bdegree\s+in\s+any|\bb\.?\s?a\b|\bb\.?\s?sc\b|\bb\.?\s?com\b"),
    ("B.Tech/BE", r"b\.?\s?tech|\bb\.?\s?e\.?\b|engineering\s+degree|\bgate\b"),
    ("MBBS/Medical", r"\bmbbs\b|\bmd\b|\bms\b|\bbds\b|medical\s+officer|specialist"),
    ("Nursing", r"nurs|gnm|anm\b"),
    ("Pharmacy", r"pharma|d\.?\s?pharm|b\.?\s?pharm"),
    ("B.Ed/Teaching", r"\bb\.?\s?ed\b|\bd\.?\s?el\.?\s?ed\b|\btet\b|ctet|teacher|tgt|pgt|prt|lecturer"),
    ("LLB/Law", r"\bllb\b|\bll\.b\b|law\s+graduate|advocate|judicial"),
    ("CA/CMA/CS", r"\bca\b|chartered\s+accountant|\bcma\b|\bicwa\b|company\s+secretary"),
    ("Post Graduate", r"post\s*-?\s*graduat|master'?s?\s+degree|\bm\.?\s?a\b|\bm\.?\s?sc\b|\bm\.?\s?com\b|\bmba\b|\bpgdm\b|\bm\.?\s?tech\b|\bmca\b"),
    ("PhD", r"ph\.?\s?d"),
]
_EDU = [(k, re.compile(v, re.I)) for k, v in EDU_RULES]


def extract_education(text: str) -> list[str]:
    return [k for k, rx in _EDU if rx.search(text)]


AGE_RE = re.compile(r"(\d{2})\s*(?:to|-|–)\s*(\d{2})\s*(?:years|yrs)", re.I)
AGE_MAX_RE = re.compile(r"(?:maximum|upper)\s+age[^0-9]{0,40}(\d{2})\s*(?:years|yrs)", re.I)


def extract_age(text: str) -> dict:
    m = AGE_RE.search(text)
    if m and 14 <= int(m.group(1)) < int(m.group(2)) <= 65:
        return {"min": int(m.group(1)), "max": int(m.group(2))}
    m = AGE_MAX_RE.search(text)
    if m and 18 <= int(m.group(1)) <= 65:
        return {"max": int(m.group(1))}
    return {}


ADVT_RE = re.compile(
    r"(?:advt\.?|advertisement|notification|ad\.?|vigyapan|विज्ञापन)\s*(?:no\.?|number|संख्या)\s*[:.\-]?\s*([A-Z0-9][A-Z0-9/\-\.() ]{1,40}?)(?=\s{2}|,|;|\s+dated|\s+dt|\n|$)",
    re.I,
)


def extract_advt_no(text: str) -> str | None:
    m = ADVT_RE.search(text)
    return m.group(1).strip(" .-") if m else None


def analyse(text: str) -> dict:
    """All extracted fields for a notice's text (title + PDF text)."""
    out = {
        **extract_dates(text),
        "education": extract_education(text),
        "categories_mentioned": categories_mentioned(text),
        "age": extract_age(text),
        "advt_no": extract_advt_no(text),
    }
    out.update(extract_vacancies(text))
    return out


YEAR_RE = re.compile(r"(?<!\d)(20[0-3]\d)(?!\d)")


def latest_date(text: str, today: date | None = None) -> str | None:
    """Most recent date (not in the future by > 1 year) found in title/context/url.

    Used as a rough "posted" date so old notices still listed on a page aren't
    shown as open. Falls back to 1 January of the latest year mentioned.
    """
    today = today or date.today()
    ds = [d for _, d in parse_dates(text) if d.year <= today.year + 1]
    if ds:
        return max(ds).isoformat()
    ys = [int(y) for y in YEAR_RE.findall(text) if int(y) <= today.year + 1]
    return date(max(ys), 1, 1).isoformat() if ys else None
