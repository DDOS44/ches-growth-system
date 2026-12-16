"""The ONLY reader of config/ches_facts.json (the operator, 20 Nov 2026). Every prompt, rule, message and doc builder gets CHES facts from here.
The loader refuses a fact that has no source (clash C12/G19). 'not_held' is a valid value and is shown as such, never as a number.
A grep test (tests/test_golden.Facts) fails if a literal fact appears anywhere else in tradar/."""
import hashlib
import json
import os

from . import config as C
from . import money

FACTS_FILE = os.environ.get("CHES_FACTS_FILE") or os.path.join(C.CONFIG, "ches_facts.json")   # the real file lives in the private data pack, never in the public repo
REQUIRED = ("value", "source_doc", "source_page_or_line", "verified_on", "verified_by")
NOT_HELD = "not_held"
YEAR_KEYS = {"FY2023-24": "turnover_fy2023_24", "FY2024-25": "turnover_fy2024_25", "FY2025-26": "turnover_fy2025_26"}   # oldest -> newest


class FactError(ValueError):
    pass


_cache = {}


def load(path=None):
    path = path or FACTS_FILE
    if path in _cache:
        return _cache[path]
    raw = open(path, encoding="utf-8").read()
    data = json.loads(raw)
    facts = data.get("facts") or {}
    for k, f in facts.items():
        missing = [r for r in REQUIRED if f.get(r) in (None, "")]
        if missing:
            raise FactError(f"CHES fact '{k}' has no {', '.join(missing)}: every fact needs a source ({FACTS_FILE})")
    if "turnover_two_year_average" in facts:
        raise FactError("turnover_two_year_average must not exist (the operator 20 Nov: never use a two-year average); use turnover_three_year_average")
    ys = [facts.get(k, {}).get("value") for k in YEAR_KEYS.values()]
    avg = facts.get("turnover_three_year_average", {}).get("value")
    if all(isinstance(y, (int, float)) for y in ys) and avg != int(sum(ys) // 3):
        raise FactError(f"turnover_three_year_average {avg} != {int(sum(ys))} // 3")
    for r in (facts.get("record", {}).get("value") or []):
        if isinstance(r, dict) and not (r.get("matrix_row") and r.get("strength")):
            raise FactError(f"record line '{str(r.get('text'))[:60]}' has no matrix_row / strength (round 2: every record line cites the proof matrix)")
    out = dict(facts=facts, sha=hashlib.sha256(raw.encode()).hexdigest()[:12], path=path)
    _cache[path] = out
    return out


def reset():
    _cache.clear()


def get(key, field="value", path=None):
    f = load(path)["facts"].get(key)
    if f is None:
        raise FactError(f"unknown CHES fact '{key}'")
    return f.get(field)


def held(key, path=None):
    return get(key, path=path) not in (NOT_HELD, None, "", [])


def version(path=None):
    return load(path)["sha"]


def lakh(rs):
    return f"Rs {rs / 1e5:.1f} lakh"


def turnover_lines(path=None):
    """[(fiscal year, 'Rs N lakh' or 'not held ...'), ...] in year order, from the facts only."""
    out = []
    for fy, key in YEAR_KEYS.items():
        v = get(key, path=path)
        out.append((fy, lakh(v) if isinstance(v, (int, float)) else "not held (no CA-certified statement)"))
    return out


def turnover_years(path=None):
    """[(fy, rupees)] oldest -> newest, CA-certified years only."""
    return [(fy, get(k, path=path)) for fy, k in YEAR_KEYS.items() if isinstance(get(k, path=path), (int, float))]


def latest_turnover(path=None):
    """(rupees, 'FY2025-26') of the most recent CA-certified year."""
    ys = turnover_years(path)
    return (ys[-1][1], ys[-1][0]) if ys else (None, "")


def registrations_line(path=None):
    """One plain line of what CHES holds and does not hold."""
    has = [f"registered society {get('registration_no', path=path)}", f"PAN {get('pan', path=path)}",
           f"12A {get('reg_12a', path=path)} (URN {get('reg_12a', 'urn', path=path)}, order {get('reg_12a', 'order_date', path=path)})",
           f"80G {get('reg_80g', path=path)}", f"CSR-1 {get('csr1', path=path)}", f"NGO Darpan ID {get('darpan_id', path=path)}"]
    lacks = [n for n, k in (("FCRA", "fcra"), ("GeM seller account", "gem_seller"), ("MSME registration", "msme")) if not held(k, path)]
    return has, lacks


def record_items(path=None):
    """[{text, matrix_row, strength, keywords}] re-sourced from the proof matrix (round 2)."""
    return [r for r in (get("record", path=path) or []) if isinstance(r, dict)]


def activities(path=None):
    """[{head, fy2023_24, fy2024_25, fy2025_26, keywords, source}] audited spend heads (round 2)."""
    return list(get("recent_activities", path=path) or [])


def activity_line(a):
    yrs = [(fy, a.get(k)) for fy, k in (("FY23-24", "fy2023_24"), ("FY24-25", "fy2024_25"), ("FY25-26", "fy2025_26")) if a.get(k)]
    return f"{a['head']} (" + ", ".join(f"{fy} {money.fmt(v)}" for fy, v in yrs) + ")"


def scope_matches(text, path=None):
    """Round 2: which CHES record lines or audited activity heads share a keyword with `text` (whole-word, lower case).
    Returns ['record: <text>' | 'audited activity: <head>', ...]. Used by the state-experience rule and the theme rubric."""
    import re
    t = (text or "").lower()
    out = []
    for r in record_items(path):
        if any(re.search(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", t) for k in r.get("keywords", [])):
            out.append("record: " + r["text"].split(" (")[0])
    for a in activities(path):
        if any(re.search(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", t) for k in a.get("keywords", [])):
            out.append("audited activity: " + a["head"])
    return out


def best_turnover(path=None):
    """(rupees, fy) of the HIGHEST audited year: the base of the 5x obvious-kill rule (round 2)."""
    ys = turnover_years(path)
    return max(((v, fy) for fy, v in ys), default=(None, ""))


GST_NOTE = "Asks for GST; CHES applies under 12A, confirm with the issuer."      # round 9 (the operator, 2 Dec): GST alone is a note, never a gap or a downgrade


def gst_tag(path=None):
    return GST_NOTE


def prompt_block(path=None):
    """The 'WHO WE ARE' text for every Gemini brief, generated from the facts (clash C14; round 2: record with proof strength, audited activities)."""
    has, lacks = registrations_line(path)
    tl = "; ".join(f"{fy} {v}" for fy, v in turnover_lines(path))
    scope = "\n".join(f"- {s}" for s in get("scope_moa", path=path))
    record = "\n".join(f"- {r['text']} [proof: {r['strength']}]" for r in record_items(path))
    acts = "; ".join(activity_line(a) for a in activities(path))
    no = ", ".join(get("does_not_do", path=path))
    g = get("geography_tiers", path=path)
    return f"""WHO WE ARE
CHES = {get('name', path=path)}, a {get('entity_type', path=path)}, registered {get('registered_year', path=path)}.
Holds: {'; '.join(has)}.
CA-certified turnover: {tl}. Three-year average {lakh(get('turnover_three_year_average', path=path))}. {get('ca_certificate_on_request', path=path)[:1].upper() + get('ca_certificate_on_request', path=path)[1:]}.
Does NOT hold: {', '.join(lacks)}. GST: not held. {gst_tag(path)}
IMPORTANT: missing registrations ({', '.join(lacks)}), tender size, a turnover near-miss or an empanelment CHES lacks are NOT reasons to say no. CHES applies whenever the work is something it can do and a registration can be arranged or a partner found.
Do NOT reject on theme. CHES's scope is wide (its MoA aims):
{scope}
Track record (with how strong the proof is):
{record}
Audited spend heads (CA-audited Receipt & Payment accounts; no places or headcounts on file): {acts}.
Geography for the radar: home states {', '.join(g['home'])}; farther Hindi-belt states {', '.join(g['hindi_belt'])}; outside {', '.join(g['outside'][:8])} and the rest of the south, east and north-east.
CHES does not do: {no}.
"""


def retired_text(path=None):
    """Strings from retired facts that must never go out (config/ches_facts.json 'retired_text')."""
    return list(json.load(open(path or FACTS_FILE, encoding="utf-8")).get("retired_text") or [])


def emd_policy():
    return f"an EMD up to {money.fmt(C.EMD_MAX_RS)} is acceptable to CHES"
