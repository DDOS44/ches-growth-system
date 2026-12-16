"""Round 6 (S7): the DPE common-theme memo of 3 Aug 2026, VERIFIED from the source PDF before anything is encoded from it.
Pure Python, 0 model calls. The PDF is a scan (OCR), so numbering is unreliable; every claim is a verbatim line found in the text.
Result: data/dpe_memo.json (source url, sha, read method, date, supersedes, years, applies_to, each theme with its verbatim line)."""
import datetime as dt
import hashlib
import os
import re

from . import config as C
from . import company_watch as CW
from . import state as S

URL = "https://gailebank.gail.co.in/CSR_NGO/formats/dpe%20csr%20thematic%20om%202026-27-28.pdf"
OUT = os.path.join(C.DATA, "dpe_memo.json")

# claimed themes -> a pattern that must match a line in the CURRENT memo block (OCR tolerant)
THEMES = {
    "Health: PM TB Mukt Bharat Abhiyaan": r"PM\s+TB\s+Mukt\s+Bharat\s+Abhiyaan",
    "Nutrition: Anganwadi infrastructure": r"Nutrition:?\s+Anganwadi\s+infrastructure",
    "Sporting activities": r"Sporting\s+Activities",
    "Innovative Livelihood Enhancement (ITIs, PMDDKY districts)": r"Innovative\s+Livelihood\s+Enhancement",
    "Water Conservation": r"Water\s+Conservation",
    "PM Internship Scheme": r"PM\s+Internship\s+Scheme",
}


def _line_with(text, pattern):
    for ln in text.split("\n"):
        if re.search(pattern, ln, re.I):
            return re.sub(r"\s+", " ", ln).strip()
    return ""


def current_block(text):
    """The first memo in the file (the one dated 3 Aug 2026). The scan also carries the older 18 Jun 2026 memo it supersedes."""
    m = list(re.finditer(r"(?i)OFFICE MEMORANDUM", text))
    return text[:m[1].start()] if len(m) >= 2 else text


def verify(text):
    cur = current_block(text)
    out = dict(memo_date=_line_with(cur, r"Dated\s+\d"), supersedes=_line_with(cur, r"supersession"), years=_line_with(cur, r"FY\s*2026-27\s+and\s+2027-28|FY\s+2026-27"),
               applies_to=_line_with(cur, r"Central Public Enterprises|CPSEs"), themes=[], sha=hashlib.sha256(text.encode("utf-8")).hexdigest()[:16])
    m = re.search(r"Dated\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})", cur)
    out["memo_date_iso"] = dt.datetime.strptime(f"{m.group(1)} {m.group(2)[:3]} {m.group(3)}", "%d %b %Y").date().isoformat() if m else ""
    for name, pat in THEMES.items():
        ln = _line_with(cur, pat)
        out["themes"].append(dict(theme=name, found=bool(ln), quote=ln))
    older = text[len(cur):]
    out["older_memo_themes"] = [t for t, p in THEMES.items() if re.search(p, older, re.I)]
    out["all_claims_found"] = all(t["found"] for t in out["themes"]) and bool(out["memo_date_iso"])
    out["caution"] = "Source is a scanned PDF read by OCR: theme numbering is lost, wording is verbatim from the OCR text. The memo is addressed to Central Public Enterprises (CPSEs), not to private companies."
    return out


def run(reader=None, path=None):
    r = (reader or CW.read_pdf)(URL)
    if not r.get("text"):
        return dict(ok=False, error=r.get("error") or "no text", source=URL)
    v = verify(r["text"])
    v.update(ok=True, source=URL, read_how=r.get("how", ""), read_on=dt.date.today().isoformat())
    S.write_json(path or OUT, v)
    return v


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=1, ensure_ascii=False))
