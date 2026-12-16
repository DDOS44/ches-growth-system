"""One money parser for EMD, value and eligibility thresholds (clash C01, C02, C03).
parse(text) -> Money(kind, rupees, currency, raw)
  kind: amount  (a rupee figure was stated; rupees is a float)
        percent (e.g. "2% of estimated value": the amount is NOT stated; rupees None)
        none    (nil / zero / not applicable: rupees 0.0)
        foreign (a non-rupee currency: USD, EUR, GBP, $; rupees None, never guessed)
        unknown ("Ref. Documents", "as per NIT", blank, unparseable: rupees None)
exemption(text) -> None | "ngo" | "msme" | "unspecified". Only "ngo" (names NGOs, societies, trusts, charitable or non-profit bodies) ever applies to CHES.
Nothing here guesses: when in doubt the answer is unknown, and callers treat unknown as "keep, a human checks"."""
import re
from collections import namedtuple

Money = namedtuple("Money", "kind rupees currency raw")

UNITS = [  # longest first; value multiplier
    (r"crores?|cr\.?", 1e7),
    (r"lakhs?|lacs?|lakh|l\b", 1e5),
    (r"millions?|mn\b", 1e6),
    (r"billions?|bn\b", 1e9),
    (r"thousands?|k\b", 1e3),
]
UNIT_RE = "|".join(u for u, _ in UNITS)
FOREIGN = re.compile(r"(?i)(\busd\b|\bus\s*\$|\$|\beur\b|\beuros?\b|€|\bgbp\b|£|\bpounds? sterling\b|\baud\b|\bcad\b|\bsgd\b|\baed\b|\bchf\b|\byen\b|¥)")   # round 2 (audit 18): word boundaries ('Audit', 'Neurology')
RUPEE = re.compile(r"(?i)(₹|\brs\b\.?|\binr\b|rupees?)")
UNKNOWN = re.compile(r"(?i)(ref\.?\s*doc|refer\b|as per|see (the )?(nit|document|tender)|mentioned in|given in|not (stated|mentioned|given)|to be (decided|confirmed))")
NONE = re.compile(r"(?i)^\s*(nil|none|na|n/a|not applicable|no emd|zero|0+(\.0+)?)\s*[/\-.]*\s*$")
PERCENT = re.compile(r"(?i)\d+(\.\d+)?\s*(%|per\s*cent|percent)")
NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(" + UNIT_RE + r")?", re.I)
DOT_GROUPS = re.compile(r"\b(\d{1,3})((?:\.\d{2}){1,3}\.\d{3}|\.\d{3})\b(?!\.\d)")      # '1.20.000' (dots used as Indian thousands separators)
NGO_WORDS = re.compile(r"(?i)\b(ngos?|non[- ]?governmental|societ(y|ies)|trusts?|charitable|non[- ]?profit|voluntary organi[sz]ations?|section 8)\b")
EXEMPT_NGO = re.compile(r"(?i)exempt\w*[^.;\n]{0,30}\b(ngos?|non[- ]?governmental|societ(y|ies)|trusts?|charitable|non[- ]?profit|voluntary organi[sz]ations?|section 8)\b|"
                        r"\b(ngos?|non[- ]?governmental|societ(y|ies)|trusts?|charitable|non[- ]?profit|voluntary organi[sz]ations?|section 8)\b[^.;\n]{0,30}exempt")
MSME_WORDS = re.compile(r"(?i)\b(msmes?|micro|small (and|&) medium|start[- ]?ups?|nsic|udyam|mse)\b")


def _unit_mult(u):
    u = (u or "").lower().strip(". ")
    for pat, mult in UNITS:
        if re.fullmatch(pat, u, re.I):
            return mult
    return 1.0


def parse(text):
    """Round 2 (audit 18): the amount is parsed FIRST; 'unknown' only when no number is stated ('Rs 3,00,000 as per GFR' is Rs 3 lakh).
    A percent figure is removed before the number search ('2% of value or Rs 50,000 whichever is less' is Rs 50,000, never Rs 2)."""
    raw = "" if text is None else str(text)
    t = raw.strip()
    if not t:
        return Money("unknown", None, "", raw)
    if NONE.match(t):
        return Money("none", 0.0, "INR", raw)
    body = re.sub(r"(?i)\(?\s*exempt\w*[^)]*\)?", " ", t)          # exemption text is handled by exemption(), never by the amount
    body = DOT_GROUPS.sub(lambda m: m.group(1) + m.group(2).replace(".", ""), body)
    if PERCENT.search(body) and not RUPEE.search(body):
        return Money("percent", None, "", raw)
    if FOREIGN.search(body) and not RUPEE.search(body):
        return Money("foreign", None, FOREIGN.search(body).group(1).upper(), raw)
    s = PERCENT.sub(" ", body)
    s = RUPEE.sub(" ", s).replace("/-", " ")
    if not RUPEE.search(body) and UNKNOWN.search(t):
        s = re.sub(r"\b(19|20)\d\d\b", " ", s)            # 'as per GFR 2017' / 'refer NIT 2026' is not an amount
    m = NUM.search(s)
    if not m:
        return Money("unknown", None, "", raw)
    digits = m.group(1).replace(",", "")
    try:
        v = float(digits)
    except ValueError:
        return Money("unknown", None, "", raw)
    v *= _unit_mult(m.group(2))
    if v == 0:
        return Money("none", 0.0, "INR", raw)
    return Money("amount", v, "INR", raw)


def rupees(text):
    """Rupee amount or None. Percent, foreign and unknown are None (never a fake small number)."""
    m = parse(text)
    return m.rupees if m.kind in ("amount", "none") else None


def exemption(text):
    t = str(text or "")
    if not re.search(r"(?i)exempt", t):
        return None
    if EXEMPT_NGO.search(t):                    # round 2 (audit 19): the NGO word must sit within 30 chars of 'exempt' (not the payee 'AIDS Control Society')
        return "ngo"
    if MSME_WORDS.search(t):
        return "msme"
    return "unspecified"


def fmt(rs):
    """Rs 22,000 / Rs 3.5 lakh / Rs 1.2 crore."""
    if rs is None:
        return "?"
    short = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")  # noqa: E731
    if rs >= 1e7:
        return f"Rs {short(rs / 1e7)} crore"
    if rs >= 1e5:
        return f"Rs {short(rs / 1e5)} lakh"
    s = f"{int(round(rs)):d}"
    if len(s) > 3:                                  # Indian grouping: 12,34,567
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    return f"Rs {s}"
