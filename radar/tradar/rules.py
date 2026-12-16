"""Hard rules in code (no Gemini): geography from the STATED place, value, dates, FCRA tags, A/B/C grade, duplicates. Ported from final_leads.py / build_agg_leads*.py."""
import datetime as dt
import re

from . import config as C
from . import kinds
from . import money

INTL_BUYER = re.compile(r"(?i)conservation, food|\bpath\b|handicap international|terre des hommes|aga khan|project concern|adventist|\badra\b|room to read|humana people|\bgiz\b|deutsche|care international|suraksha yatra")
UN_AGENCY = re.compile(r"(?i)unfpa|undp|unicef|united nations|unaids|unops|world health organi")  # s.2(1)(j)(ii) FCRA 2010: UN agencies are not a foreign source (CA to confirm)
CARE_SUPPORT = re.compile(r"(?i)\bhiv\b.{0,80}\bcare\s*(and|&)\s*support\b|\bcare\s*(and|&)\s*support\s*cent(re|er)s?\b.{0,80}\bhiv\b|\bcsc\b.{0,40}\bhiv\b")   # round 2 (audit 23): HIV CSC only
STOP = {"tender", "services", "service", "request", "proposal", "selection", "agency", "invited", "bids", "under", "overview"}
BAD_KINDS = kinds.BAD_WORK_KINDS
PEOPLE_KINDS = kinds.PEOPLE_KINDS


def _full(L):
    from .notice_doc import full_text
    return full_text(L)


def rupees(s):
    """20 Nov: delegates to money.py (percent, foreign currency and 'Ref. Documents' are None, never a fake small number)."""
    return money.rupees(s)


def _tier_of_state():
    """Round 2: canonical state -> tier, from the facts file (geography_tiers: home 1, hindi_belt 2, outside 3)."""
    from . import facts
    g = facts.get("geography_tiers")
    out = {}
    for name, tier in (("home", 1), ("hindi_belt", 2), ("outside", 3)):
        for s in g.get(name, []):
            out[s] = tier
    return out


STATE_TIER = _tier_of_state()
# whole-word patterns (audit 11: 'goal' / 'goat' never mean Goa); longest variant first so 'west bengal' wins over a shorter word
_PLACE = sorted([(v, st) for st, vs in C.STATE_ALIASES.items() for v in vs] + [(c, st) for st, cs in C.CITY_STATE.items() for c in cs], key=lambda x: -len(x[0]))
PLACE_RE = [(re.compile(r"(?<![a-z])" + re.escape(v) + r"(?![a-z])"), st) for v, st in _PLACE]
ABBREV_RE = [(re.compile(rx), st) for rx, st in C.STATE_ABBREV.items()]
CITY_RE = [(re.compile(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])"), STATE_TIER.get(st, 0)) for st, cs in C.CITY_STATE.items() for c in cs]   # kept for callers


def states_in(text):
    """Canonical states named in a text (state names, variants, case-sensitive 'UP'/'U.P.', cities), each counted once per mention."""
    raw = text or ""
    t = raw.lower()
    hits = []
    taken = []
    for rx, st in PLACE_RE:
        for m in rx.finditer(t):
            if any(a <= m.start() < b for a, b in taken):
                continue                                     # 'new delhi' already counted, do not count 'delhi' inside it again
            taken.append((m.start(), m.end()))
            hits.append(st)
    for rx, st in ABBREV_RE:
        hits += [st] * len(rx.findall(raw))
    return hits


def _state_tier(state):
    """Tier of the best state named in `state` (1 beats 2 beats 3; audit 12: 'Delhi, Odisha' is a home lead with an outside mention, not outside)."""
    tiers = [STATE_TIER.get(s, 0) for s in states_in(state)]
    tiers = [x for x in tiers if x]
    return min(tiers) if tiers else 0


def stated_tier(location, state_hint="", extra=""):
    """1 home, 2 Hindi belt (farther), 3 outside footprint, 0 unknown/pan-India. Uses the place the work is stated to be, never words inside an authority name.
    20 Nov: a city/district resolves to its state. Round 2: tiers from facts.geography_tiers, whole-word match, best tier wins inside one field."""
    m = re.search(r"→\s*([A-Za-z &.]+)$", location or "")
    for t in ([m.group(1)] if m else []) + [state_hint or "", location or "", extra or ""]:
        tier = _state_tier(t)
        if tier:
            return tier
    return 0


LOC_LABEL = re.compile(r"(?im)^\W*(?:proposed |project |programme |program |implementation |intervention )?(?:location|geography|place of (?:work|implementation)|area of (?:work|operation|intervention)|target (?:district|state|area)s?)\s*[:\-|]+\s*(.{3,120})$")


def tier_from_text(text):
    """Tier from the issuer's notice when the listing gave no place (C19/G22).
    1) A labelled line ('Proposed location: Gurugram, Haryana') wins. 2) Otherwise count state and city mentions per tier; answer only when one tier
    clearly leads (>= 2 mentions and more than any other), so one stray address line does not move a lead. Returns 0 when unsure."""
    for m in LOC_LABEL.finditer(text or ""):
        lt = stated_tier(m.group(1))
        if lt:
            return lt
    hits = {1: 0, 2: 0, 3: 0}
    for st in states_in(text):
        tr = STATE_TIER.get(st, 0)
        if tr:
            hits[tr] += 1
    best = max(hits, key=hits.get)
    others = max(v for k, v in hits.items() if k != best)
    return best if hits[best] >= 2 and hits[best] > others else 0


def days_left(closing, today=None):
    today = today or dt.date.today()
    try:
        return (dt.date.fromisoformat(closing) - today).days
    except (TypeError, ValueError):
        return None


def make_lead(card, detail, label, today=None):
    d = detail or {}
    desc = d.get("work_description") or card["title"]
    closing = d.get("closing") or card.get("closes", "")
    loc = d.get("location") or card.get("state", "")
    value_text = d.get("value") or card.get("value", "")
    L = dict(kind="aggregator", source=card["source"], id=card["id"], url=card["url"], urls=[card["url"]], title=card["title"], description=desc,
             authority=d.get("authority_name") or card.get("department", ""), tender_no=d.get("tender_no", ""), location=loc, state_hint=card.get("state", ""),
             closing=closing, card_closing=card.get("closes", ""), closing_mismatch=bool(d.get("closing") and card.get("closes") and d["closing"] != card["closes"]),
             value_text=value_text, value_rs=rupees(value_text), emd=d.get("emd", ""), doc_fee=d.get("doc_fee", ""), mode=d.get("mode", ""), issuer_type=d.get("issuer_type", ""),
             detail_fetched=bool(detail), g_type=label.get("type"), g_ngo=label.get("ngo_can_bid"), g_fit=label.get("ches_fit"), g_fcra=label.get("needs_fcra"), g_reason=label.get("reason", ""), g_fit_basis=label.get("fit_basis", ""),
             first_seen=(today or dt.date.today()).isoformat())
    L["tier"] = stated_tier(loc, card.get("state", ""))
    return L


SHORT_STOP = {"of", "for", "the", "and", "in", "to", "an", "at", "by", "on", "with", "from", "its", "is", "be", "or", "as"}


def toks(t):
    """Round 2 (audit 9): numbers and 2-3 letter words count ('HIV' vs 'TB', 'Lot 1' vs 'Lot 2' are different tenders)."""
    return {w for w in re.findall(r"[a-z0-9]{2,}", (t or "").lower())} - STOP - SHORT_STOP


def lead_key(L):
    return re.sub(r"\W+", "", (L.get("description") or L.get("title") or "").lower())[:50] + "|" + (L.get("closing") or "")


def find_duplicate(L, ledger):
    """Same tender seen under another id or on the other aggregator: same closing date, >= 50% shared words, and NOT two distinct services.
    Round 2 (audit 9): the same-key shortcut also checks distinct_services (NHM Delhi vs NHM Haryana share the first 50 characters)."""
    k = lead_key(L)
    a = toks(L.get("description") or L.get("title"))
    if k in ledger:
        b = toks(ledger[k].get("description") or ledger[k].get("title"))
        if not distinct_services(a, b):
            return k
    for key, o in ledger.items():
        if o.get("closing") == L.get("closing") and a:
            b = toks(o.get("description") or o.get("title"))
            if b and len(a & b) / len(a | b) >= 0.5 and not distinct_services(a, b):
                return key
            if b and cross_aggregator_same(L, o, a, b):
                return key
    for key, o in ledger.items():                              # round 4: same issuer + same (or missing) closing + strong cleaned-title overlap, no EMD needed
        if same_rfp_no_emd(L, o)[0]:
            return key
    for key, o in ledger.items():                              # round 8: the same bid under another site, spelling or language (SPPP vs TenderDetail / BidAssist)
        if same_bid_variants(L, o)[0]:
            return key
    return None


# ---- round 8 item 2 (2 Dec 2026): one bid, several sites, several spellings ----
# 'Telhan' and 'Tilhan' Aatm Nirbharta training camp (one bid, two spellings), the Nagaur door-to-door waste tender four times (two sites, 'segregation' vs 'separation',
# Hindi title with an English 'what'), the integrated MSW tender twice ('MSW Mangement' vs 'Municipal Solid Waste Management'). Same issuer, same (or one missing) closing
# date, strong overlap of the words AFTER spelling variants, acronyms and synonyms are folded together, and never two different services (ward 01-20 vs ward 21-40).
ACRONYMS = {"msw": "municipal solid waste", "ulb": "urban local body", "ulbs": "urban local bodies", "iec": "iec", "bcc": "bcc"}
SYNONYMS = {"separation": "segregation", "separating": "segregation", "segregating": "segregation", "centre": "center", "programme": "program", "programmes": "programs",
            "collecting": "collection", "transporting": "transportation", "transport": "transportation", "centres": "centers", "organising": "organizing", "organisation": "organization"}


def _lev1(a, b):
    """True when two words differ by at most one edit (substitution, insertion or deletion)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    a, b = (a, b) if len(a) < len(b) else (b, a)
    return any(a == b[:i] + b[i + 1:] for i in range(len(b)))


def _skeleton(w):
    return re.sub(r"[aeiou]", "", w)


def word_variants(x, y):
    """Two different spellings of one word: 'telhan'/'tilhan', 'mangement'/'management'. Letters only, at least 5 long (digits and short codes never fold: lot1/lot2, hiv/tb)."""
    return x != y and x.isalpha() and y.isalpha() and min(len(x), len(y)) >= 5 and (_lev1(x, y) or (len(x) == len(y) and _skeleton(x) == _skeleton(y) and len(_skeleton(x)) >= 4))


def bid_words(L):
    """Distinct words of a bid (title and the English 'what'), acronyms expanded, synonyms folded, boilerplate and stop words removed."""
    text = f"{L.get('title') or ''} {L.get('what') or ''}"
    text = re.sub(r"(?i)\b(" + "|".join(ACRONYMS) + r")\b", lambda m: ACRONYMS[m.group(1).lower()], text)
    out = {f"{m.group(1).lower()}{int(m.group(2))}" for m in re.finditer(r"(?i)\b(cluster|lot|package|phase|zone|batch|block|part|group)[\s-]*(\d+)\b", text)}     # 'Cluster 3' is not 'Cluster 1'
    for w in toks(text):
        w = SYNONYMS.get(w, w)
        out.add(w)
    return {w for w in out if w not in RFP_STOP and w not in ("work", "works", "including", "area", "duration", "year", "years", "aatm")}


def _align(a, b):
    """b with every word that is only a spelling variant of a word in a rewritten to a's spelling."""
    out = set()
    for w in b:
        out.add(next((x for x in a if word_variants(x, w)), w) if w not in a else w)
    return out


def authority_match(L, o):
    def norm(t):
        return {w for w in re.findall(r"[a-z]+", (t or "").lower()) if w not in ("of", "the", "and", "dept", "department")}
    def initials(t):
        return "".join(w[0] for w in re.findall(r"[a-z]+", (t or "").lower()) if w not in ("of", "the", "and"))
    ax, ay = (L.get("authority") or "").strip(), (o.get("authority") or "").strip()
    if ax and ay and len(ax) >= 3 and len(ay) >= 3 and (re.sub(r"\W", "", ax).lower() == initials(ay) or re.sub(r"\W", "", ay).lower() == initials(ax)):
        return True                                           # 'DLB' = 'Directorate Local Bodies'
    x, y = norm(ax), norm(ay)
    return bool(x and y) and len(x & y) / len(x | y) >= 0.8


def same_bid_variants(L, o):
    """(merge?, why). Same issuer (or the same authority name), same or missing closing date, words overlap after folding variants, NOT two distinct services."""
    ca, cb = L.get("closing") or "", o.get("closing") or ""
    if ca and cb and ca != cb:
        return False, "different closing dates"
    a = bid_words(L)
    b = _align(a, bid_words(o))
    a = _align(b, a)
    if len(a & b) < 4:
        return False, "titles share too little"
    if distinct_services(a, b):
        return False, "distinct services"
    if not (same_issuer(L, o) or authority_match(L, o)):
        return False, "issuer not proved"
    jac = len(a & b) / len(a | b)
    cont = len(a & b) / min(len(a), len(b))
    if jac >= 0.6 or (cont >= 0.8 and len(a & b) >= 5):
        return True, f"same issuer, closing {ca or cb or 'missing'}, overlap {jac:.2f} / containment {cont:.2f} after spelling variants"
    return False, f"overlap {jac:.2f} below 0.6"


ISSUER_TYPES = re.compile(r"(?i)\b(nagar panchayat|nagar palika|nagar nigam|municipal corporation|municipal council|zila parishad|zilla parishad|gram panchayat|"
                          r"state aids control society|district health society|health department|social welfare|women and child)\b")


def cross_aggregator_same(L, o, a, b):
    """Round 3 (Bhadohi case: TenderDetail 58612166 vs BidAssist 86b35645, same Khamaria notice 388): the two aggregators word one tender very
    differently (Jaccard 0.25), so words alone can't merge them. A TenderDetail record and a BidAssist record are the same tender when they agree on
    closing date, the exact non-zero EMD, the state and the issuer type, and share some words. Same-aggregator pairs never use this rule
    (Sports Nutrition vs Physiotherapy: same issuer, same closing, two real tenders)."""
    srcs = {L.get("source"), o.get("source")}
    if srcs != {"TenderDetail", "BidAssist"} or not L.get("closing"):
        return False
    ea, eb = money.rupees(str(L.get("emd") or "")), money.rupees(str(o.get("emd") or ""))
    if not ea or ea != eb:
        return False
    sa = stated_tier(L.get("location", ""), L.get("state_hint", "")) and states_in(f"{L.get('location', '')} {L.get('state_hint', '')}")
    sb = stated_tier(o.get("location", ""), o.get("state_hint", "")) and states_in(f"{o.get('location', '')} {o.get('state_hint', '')}")
    if sa and sb and not (set(sa) & set(sb)):
        return False
    ia = {m.lower() for m in ISSUER_TYPES.findall(f"{L.get('authority', '')} {L.get('title', '')} {L.get('description', '')}")}
    ib = {m.lower() for m in ISSUER_TYPES.findall(f"{o.get('authority', '')} {o.get('title', '')} {o.get('description', '')}")}
    return bool(ia & ib) and len(a & b) >= 3


# ---- round 4 (23 Nov): same RFP listed on several sites WITHOUT an EMD (NGO / foundation RFPs: Centre for Catalyzing Change community radio RFP) ----
# The EMD-based rule above cannot see these. Merge two records only when ALL hold: same issuer (proved from either record's own text: authority, title
# prefix, source URL slug, notice text; 'C3' / 'samsstc' tags never block), same closing date or one side missing, strong overlap of the cleaned titles, and
# NOT two distinct services. Both sides undated needs a stricter title overlap than one side undated, which needs more than both dated.
TITLE_BOILER = [re.compile(p) for p in (
    r"(?i)^.*?\bTender\s*\|\s*(?:Description:\s*)?",                                        # 'Centre For Catalyzing Change - Rajasthan Tender | Description: '
    r"(?i)\brequest\s+for\s+(?:proposals?|quotations?|expressions?\s+of\s+interest|information)\s*\(\s*(?:rfp|rfq|eoi|rfi)\s*\)",
    r"(?i)^\s*(?:rfp|rfq|eoi|rfi|tender\s+for|bids?\s+(?:are\s+)?invited\s+for|category|\[\w\])\s*[-:\u2013]?\s*",
)]
RFP_STOP = {"rfp", "rfq", "eoi", "rfi", "category", "invited", "bids", "bid", "tender", "tenders"}
ISSUER_GENERIC = {"government", "govt", "of", "the", "and", "department", "dept", "directorate", "state", "ministry", "municipal", "corporation", "nagar", "panchayat",
                  "palika", "parishad", "health", "family", "welfare", "education", "urban", "local", "bodies", "development", "rural", "district", "society", "authority",
                  "board", "office", "commissioner", "public", "administrative", "services", "service", "limited", "ltd", "pvt", "private", "india", "tender", "overview",
                  "uttar", "pradesh", "madhya", "himachal", "jammu", "kashmir", "delhi", "haryana", "rajasthan", "punjab", "bihar", "jharkhand", "uttarakhand", "chandigarh"}


def clean_title(t):
    """(tokens, truncated?) of a title with site boilerplate removed ('Rajasthan Tender |', 'Request For Proposal (Rfp)', 'RFP -'). A title cut with '...' loses its last, partial word."""
    t = t or ""
    trunc = bool(re.search(r"(\.\.\.|\u2026)\s*$", t.strip()))
    t = re.sub(r"(\S*\.\.\.|\S*\u2026)\s*$", "", t.strip())
    for rx in TITLE_BOILER:
        t = rx.sub("", t, count=1)
    return {w for w in toks(t) if w not in RFP_STOP}, trunc


def issuer_names(L):
    """Candidate issuer names of a record, normalised (lower case words). From the authority field and the title prefix before '- <State> Tender |'."""
    out = []
    for raw in (L.get("authority") or "", re.split(r"\s+-\s+[A-Z][A-Za-z ]+\s+Tender\s*\|", L.get("title") or "")[0] if re.search(r"\sTender\s*\|", L.get("title") or "") else ""):
        raw = re.split(r"\s/\s|\bOverview\b|\bTender\b|\.\.\.|\bMore\b", raw)[0]
        words = re.findall(r"[a-z0-9]+", raw.lower())
        words = [w for w in words if w not in ("centre", "center", "for", "the")] if "catalyz" in raw.lower() else [w for w in words if w != "the"]
        if len(words) >= 1 and any(w not in ISSUER_GENERIC for w in words) and len(" ".join(words)) >= 8:
            out.append(" ".join(words))
    return out


def issuer_blob(L):
    parts = [L.get("authority") or "", L.get("title") or "", L.get("description") or "", L.get("source_name") or "", (L.get("notice_text") or "")[:3000]]
    parts += [re.sub(r"[-_/]+", " ", u or "") for u in (L.get("urls") or []) + [L.get("url") or ""]]
    return " " + " ".join(re.findall(r"[a-z0-9]+", " ".join(parts).lower())) + " "


def same_issuer(a, b):
    """True when a distinctive issuer name of one record appears in the other record's own text. Generic words alone ('Urban Development Department') never prove it."""
    for x, y in ((a, b), (b, a)):
        blob = issuer_blob(y)
        if any(f" {n} " in blob for n in issuer_names(x)):
            return True
    return False


def same_rfp_no_emd(L, o):
    """(merge?, why). See the round 4 note above. Never merges two records the strict distinct-services test separates."""
    ca, cb = L.get("closing") or "", o.get("closing") or ""
    if ca and cb and ca != cb:
        return False, "different closing dates"
    a, ta = clean_title(L.get("title") or L.get("description"))
    b, tb = clean_title(o.get("title") or o.get("description"))
    if len(a) < 3 or len(b) < 3 or len(a & b) < 3:
        return False, "titles share too little"
    if distinct_services(a, b):
        return False, "distinct services"
    if not same_issuer(L, o):
        return False, "issuer not proved"
    sim = len(a & b) / min(len(a), len(b)) if (ta or tb) else len(a & b) / len(a | b)
    need = 0.6 if (ca and cb) else 0.7 if (ca or cb) else 0.8
    if sim < need:
        return False, f"title overlap {sim:.2f} below {need}"
    return True, f"same issuer, closing {ca or cb or 'missing on both'}, cleaned-title overlap {sim:.2f}"


def distinct_services(a, b):
    """Round 2 (audit 9, replaces the 20 Nov '2+ words each side' rule): two titles are different tenders when EACH has a word the other lacks
    (Sports Nutrition vs Physiotherapy; HIV vs TB; Lot 1 Delhi vs Lot 2 Haryana). A word that is a prefix of a word on the other side is a truncation,
    not a difference. A true duplicate is one title plus or minus an issuer prefix ('Tender for ...') or a truncated tail.
    Cost accepted: a reworded duplicate may be shown twice; merging two real tenders would lose one (data loss beats a duplicate line)."""
    def uniq(x, y):
        return {w for w in x - y if not any(o.startswith(w) or w.startswith(o) for o in y - x)}
    return bool(uniq(a, b)) and bool(uniq(b, a))


def fcra_tag(L):
    who = f"{L.get('authority', '')} {L.get('description', '')} {L.get('source_name', '')}"
    if UN_AGENCY.search(who):
        return "UN agency: not a foreign source under FCRA s.2(1)(j)(ii), so FCRA should not be needed (CA to confirm)", False
    if INTL_BUYER.search(who):
        return "INGO / foreign-funded buyer: FCRA likely needed", True
    if L.get("g_fcra") == "yes":
        return "flagged foreign-funded by first pass: FCRA likely needed", True
    return "", False


STALE_DAYS = 183


def stale_reason(L, today=None):
    """20 Nov (Lucknow de-addiction case): a lead whose notice carries only dates more than 6 months old is an old notice, never 'open'.
    Returns 'stale: notice dated <date>' or ''. A lead with a valid future closing date is never stale."""
    from .eligibility import parse_dates
    today = today or dt.date.today()
    if (L.get("closing") or "") >= today.isoformat():
        return ""
    ds = parse_dates(_full(L) + " " + str(L.get("title") or ""))
    if not ds:
        return ""
    newest = max(ds)
    return f"stale: notice dated {newest}" if newest < (today - dt.timedelta(days=STALE_DAYS)).isoformat() else ""


def fail_record(L, today=None):
    """20 Nov (C10): a hard eligibility FAIL. Recorded and shown in one line ('NOT ELIGIBLE AS WRITTEN'), never dropped, never graded A/B/C,
    so a question to the issuer can still go in by the query date. Nothing (critic included) overrides it."""
    dl = days_left(L.get("closing"), today)
    el = L.get("elig") or {}
    tag, foreign = fcra_tag(L)
    rec = dict(L, prio="FAIL", risks=list(el.get("reasons") or [])[:3], fcra_tag=tag, foreign=False, late=(dl is not None and dl < 0))
    rec["fail_reason"] = "; ".join((el.get("reasons") or ["eligibility not met"])[:2])
    rec["what"] = (L.get("title") or L.get("description") or "")[:160]
    rec["fit"] = L.get("g_reason", "")
    rec["ngo"] = "n/a (not eligible as written)"
    return rec


OPEN_PANEL = re.compile(r"(?i)\b(empane?l+ment of|for empane?l+ment|empane?l+ment for|empane?l+ing|panel of (ngos|agencies|organi[sz]ations|partners|consultants)|"
                        r"applications? (are )?invited (for|to) (be )?empane?l|enlistment of)")


# ---- round 4 (23 Nov): which empanelment calls go in GET ON THE LIST ----
# (a) the call names NGOs / societies / trusts / voluntary organisations / training, implementing, resource or project partners, or
# (b) the work is a service CHES does. Every other panel (clinics, diagnostics, catering, advertising, printing, vehicles, IT, goods) is 'empanelment, not CHES work'.
EMPANEL_NGO_STRONG = re.compile(r"(?i)\b(ngos?|non[- ]?governmental|civil society|voluntary (?:organi[sz]ations?|agenc\w+)|cbos?|community[- ]based organi[sz]ations?)\b")
EMPANEL_NGO_WEAK = re.compile(r"(?i)\b(societ(?:y|ies)|trusts?|training (?:partners?|agenc\w+|institutes?|providers?)|implementing (?:agenc\w+|partners?)|resource (?:agenc\w+|organi[sz]ations?)|"
                              r"project (?:implementing )?(?:agenc\w+|partners?)|programme partners?|program partners?|partner (?:organi[sz]ations?|agenc\w+)|knowledge partners?)\b")
EMPANEL_SERVICE_STRONG = re.compile(r"(?i)\b(health (?:camps?|check[- ]?ups?|screening)|screening|awareness|iec\b|bcc\b|behaviou?r(?:al)? change|first[- ]aid|fire safety|skill(?:s| development)?|"
                                    r"disabilit\w+|divyang\w*|mobili[sz]ation|hiv\b|aids\b|tuberculosis|\btb\b|care and support|baseline|surveys?|counsel+ing|capacity building|sensiti[sz]ation|outreach)\b")
EMPANEL_SERVICE_WEAK = re.compile(r"(?i)\b(training|education|educational|schools?|livelihood|nutrition)\b")
EMPANEL_NOT_CHES = re.compile(r"(?i)\b(ultrasound|sonograph\w*|diagnostic|clinics?|laborator\w+|pathology|radiolog\w+|imaging|catering|caterers?|mess\b|canteen|food|advertis\w+|publication|printing|"
                              r"hoardings?|vehicles?|taxi|cabs?|travel|software|website|hardware|chemists?|medicines?|pharmac\w+|vendors?)\b")


def empanelment_scope(L):
    """'ngo' | 'service' | '' (not CHES work). Reads the title + description (+ strong NGO words in the first part of the notice). A weak service word
    (training, education, school) is cancelled by a non-CHES subject in the title (catering for a training programme); a strong one is not."""
    title = re.sub(r"(?i)^.*?\bTender\s*\|\s*(?:Description:\s*)?", "", L.get("title", ""))        # the BidAssist prefix is the issuer's name ('... Livelihood Promotion Society - Tender |'), not the call
    head = f"{title} {L.get('description', '')}"
    notice = (L.get("notice_text") or "")[:3000]
    if EMPANEL_NGO_STRONG.search(head) or EMPANEL_NGO_STRONG.search(notice) or EMPANEL_NGO_WEAK.search(head):
        return "ngo"
    if EMPANEL_SERVICE_STRONG.search(head):
        return "service"
    if EMPANEL_SERVICE_WEAK.search(head) and not EMPANEL_NOT_CHES.search(head):
        return "service"
    return ""


# ---- round 5 (25 Nov): non-CHES work never becomes a C ----
# C means CHES work that is hard to win, not 'anything that passed the first filter'. The first pass only drops goods / works / IT / manpower by TYPE; a title
# with 'survey', 'audit' or 'testing' was labelled a service and went straight to C (24 Nov: drone + DGPS survey, forest boundary pillars, CA-firm audit panel,
# construction-material testing lab, building structural audit). Python checks the actual service. A match sends the lead to the day file ('not CHES work').
NOT_CHES_WORK = [
    ("engineering / land survey", re.compile(r"(?i)\b(drone|dgps|gps survey|topograph\w*|contour|total station|lidar|geo[- ]?referenc\w*|geo[- ]?tagging of (?:assets|land)|digital mapping|ground marking|boundary pillars?|"
                                          r"soil (?:investigation|testing)|land survey|cadastral|bathymetric|hydrographic|geotechnical)\b")),
    ("audit / accounting / legal", re.compile(r"(?i)\b(internal audit|statutory audit|financial audit|stock audit|concurrent audit|chartered accountants?|\bca firms?|income tax matters?|standing counsels?|"
                                             r"legal (?:retainer|counsel)|tax consultan\w+)\b")),
    ("construction / structural / architecture", re.compile(r"(?i)\b(structur\w+ (?:audit|health|consultan\w+|engineer\w*)|building consultancy|health assessment of|architects?\b|architectural|"
                                                          r"project management consultancy|\bpmc\b|detailed project report|\bdpr\b|site supervision|construction supervision|civil works?|quantity surveyor)\b")),
    ("testing laboratory", re.compile(r"(?i)\b(testing of (?:construction )?materials?|material testing|construction materials?|testing laborator\w+)\b")),
    ("IT / software", re.compile(r"(?i)\b(software|web ?site|web portal|mobile app\w*|erp\b|cloud hosting|cyber ?security|cert-in|data cent(?:re|er)|network(?:ing)? equipment)\b")),
    ("goods supply / hiring", re.compile(r"(?i)\b(supply of|procurement of|purchase of|hiring of (?:[a-z0-9-]+ ){0,3}(?:vehicles?|cars?|taxis?|cabs?|buses|bus|jeeps?|trucks?|tractors?|machinery|equipment)|"
                                        r"vehicles? (?:on )?(?:hire|rent)\b|transport providers?|tent house|local chemist|generic medicines?|catering|furniture)\b")),
    # round 7 item 4 (2 Dec 2026): these four passed on 2 Dec because no pattern named them
    ("civil / water-body works", re.compile(r"(?i)\b(?:rejuvenation|restoration|renovation|desilting|de-?silting|revival|beautification|rejuvenating|restoring|deepening|cleaning|"
                                           r"development|conservation) of (?:[a-z0-9-]+ ){0,3}(?:ponds?|lakes?|water ?bod(?:y|ies)|tanks?|talabs?|johads?|canals?|rivers?|ghats?|wetlands?|drains?)\b")),
    ("manpower / disposal / housekeeping", re.compile(r"(?i)\b(manpower (?:outsourc\w+|supply|services)|outsourcing of (?:manpower|services)|security (?:guards?|manpower|services)|housekeeping|facility management|"
                                                    r"disposal of (?:obsolete|unserviceable|surplus|scrap|old)|e-?waste items?|auction of|sale of (?:scrap|old))\b")),
    # round 8 item 2 (2 Dec 2026): five more junk families seen in the first SPPP list. NO_EXEMPT labels are not rescued by an awareness / training word.
    ("municipal solid waste / waste collection", re.compile(r"(?i)\b(?:waste (?:collection|segregation|separation|processing|transportation)|solid waste management system|integrated (?:municipal solid waste|msw)|\bmsw\b|door[- ]to[- ]door[^.]{0,60}waste|processing plant)\b|अपशिष्ट (?:संग्रहण|प्रबंधन|पृथक्करण)|कचरा (?:संग्रहण|संग्रह|प्रबंधन)")),
    ("education tour logistics", re.compile(r"(?i)\b(?:education(?:al)?|study|school) tours?\b|\bexcursions?\b|शैक्षणिक भ्रमण")),
    ("manpower outsourcing empanelment", re.compile(r"(?i)\bmanpower outsourcing agenc\w+|empanel\w* of manpower")),
    ("science lab / equipment set-up", re.compile(r"(?i)\bsetting up (?:\w+ ){0,2}(?:science|stem|robotics|tinkering|computer) labs?\b|\bmera stem kendra\b|\b(?:mini )?(?:science|stem) labs?\b")),
    ("diagnostic / laboratory services", re.compile(r"(?i)\b(?:laboratory|lab) (?:diagnostic|services?|tests?|arrangements?)|diagnostic (?:services?|arrangements?|tests?)|(?:blood tests?|pathology|radiology) (?:services?|tests?)|\bblood tests?, urine\b")),
    ("fellowship / academic programme", re.compile(r"(?i)\b(?:fellow(?:s|ship)? (?:training|programme|program)|training (?:of|for|to) (?:the )?fellows?|rfps? invited for fellow)\b")),
    ("trade / industry / infrastructure scheme", re.compile(r"(?i)\b(?:export[- ]?(?:oriented|promotion|infrastructure)|exportoriented|industrial (?:area|park|estate|corridor|infrastructure)|"
                                                          r"infrastructure development scheme|special economic zone|\bsez\b|logistics park|common facility cent(?:re|er))\b")),
]
SOCIAL_SURVEY = re.compile(r"(?i)\b(baseline|endline|household|beneficiar\w+|socio[- ]?economic|needs assessment|community|health survey|kap\b|perception|prevalence|sero|nutrition|people|persons|women|children|adolescent|farmers?|school)\b")


NO_EXEMPT = {"municipal solid waste / waste collection", "education tour logistics", "manpower outsourcing empanelment", "science lab / equipment set-up"}
NOTICE_GOODS = re.compile(r"(?i)\b(?:e-?tenders?|tenders?|quotations?|bids?)\s+(?:is\s+|are\s+)?(?:invited\s+)?for\s+(?:the\s+)?(?:supply|purchase|procurement|installation)\s+of\b")


NOTICE_LOGISTICS = re.compile(r"(?i)\b(?:e-?tenders?|tenders?|quotations?|bids?)[\W_]{0,3}\s*(?:is\s+|are\s+)?(?:invited\s+)?for\s+(?:the\s+)?(?:supply\s*/\s*arrangement|supply|arrangement|providing|hiring)\s+of\s+(?:food|catering|tents?|stage|pandals?|lunch|snacks|refreshments|meals)\b")


def not_ches_work(L):
    """'' when the work could be CHES's; otherwise the reason ('engineering / land survey', ...). Reads title + description only. A social, health or baseline survey of PEOPLE
    is never matched by the survey / audit patterns (a 'baseline study' or a 'health assessment of women' stays in)."""
    title = re.sub(r"(?i)^.*?\bTender\s*\|\s*(?:Description:\s*)?", "", L.get("title", ""))
    head = f"{L.get('title', '')} {L.get('description', '')}"
    what = str(L.get("what") or "")[:240]                            # round 7: the work as read from the notice ('Supply of 99 medical equipment ...' for a board title 'Bids Are invited for Cancer Care')
    for label, rx in NOT_CHES_WORK:
        if label in ("goods supply / hiring", "IT / software"):
            hay = title if label.startswith("IT") else f"{title} {what}"          # a boilerplate description must not turn a training call into a goods call
            if label.startswith("goods") and (EMPANEL_SERVICE_STRONG.search(hay) or re.search(r"(?i)\b(training|capacity building|awareness|education|screening|camps?)\b", hay)) \
                    and not re.search(r"(?i)\b(catering|tent house|local chemist|transport providers?|furniture|supply of lunch)\b", hay):
                continue                                             # 'procurement of training and capacity building services' is a service
        else:
            hay = head
        if rx.search(hay):
            if label in NO_EXEMPT:
                if label == "municipal solid waste / waste collection" and re.search(r"(?i)awareness|\biec\b", head) and not re.search(r"(?i)collection|transport|processing|plant|o\s*&\s*m|bin management|door|अपशिष्ट संग्रहण", head):
                    continue                                       # 'sanitation awareness and IEC under the Solid Waste Management mission' is awareness work
                return label
            head_ex = re.sub(r"(?i)\bskill(?:s| development)?\b", "", head)            # 'skill development' listed among a trade scheme's objectives is not CHES work
            if label in ("civil / water-body works", "trade / industry / infrastructure scheme", "manpower / disposal / housekeeping") and (EMPANEL_SERVICE_STRONG.search(head_ex) or re.search(r"(?i)\b(training|workshops?|camps?|ngos?)\b", head_ex)):
                continue                                             # 'awareness campaign on desilting of drains' is awareness work, not desilting
            if label in ("engineering / land survey", "audit / accounting / legal") and SOCIAL_SURVEY.search(head) and not re.search(r"(?i)\b(drone|dgps|topograph|boundary pillar|soil)\b", head):
                continue
            if label == "construction / structural / architecture" and re.search(r"(?i)\bhealth assessment of\b", head) and SOCIAL_SURVEY.search(head) and not re.search(r"(?i)\b(structur|building)\b", head):
                continue
            return label
    if NOTICE_LOGISTICS.search(str(L.get("notice_text") or "")[:900]):
        return "catering / tent / event logistics"                   # round 9: 'e-Tender for supply/arrangement of food, tent and stage' for a training is a caterer's job, whatever the title says
    if NOTICE_GOODS.search(str(L.get("notice_text") or "")[:900]) and not re.search(r"(?i)\b(training|awareness|camps?|screening|workshops?|ngos?)\b", title):
        return "goods supply / hiring"                               # round 8: a bare board title ('short tem E-tender Notice no. PGIDS/...') whose notice opens 'E-Tender for supply of Dental Equipments'
    return ""


def own_notice_url(L, listing_url):
    """Round 5: the notice's own link when the lead only carries the board's listing URL: the first http(s) URL inside the stored quote, else ''."""
    if (L.get("url") or "") not in ("", listing_url):
        return L["url"]
    m = re.search(r"https?://[^\s\]\)\"'<>]+", L.get("quote") or "")
    return m.group(0) if m and m.group(0) != listing_url else ""


def apply_elig_flags(rec, L):
    """Round 2: flags from the Python eligibility read. shoot (~70%+ criteria met, or only near-misses), open_empanelment (GET ON THE LIST),
    facility_only (C with a tag), empanelment_required (tag). Never removes a lead."""
    el = L.get("elig") or {}
    text = f"{L.get('title', '')} {L.get('description', '')}"
    rec["shoot"] = bool(el.get("shoot"))
    rec["facility_only"] = bool(el.get("facility_only"))
    from .fetch_eproc import GOODS_WORKS, HARD_GOODS, SERVICE_STRONG
    tt = L.get("title") or ""
    goods_panel = bool(HARD_GOODS.search(tt) or (GOODS_WORKS.search(tt) and not SERVICE_STRONG.search(tt)))   # 21 Nov: 'empanelment of venue / lunch supply' is not a panel for CHES
    panel = bool((L.get("g_type") == "empanelment" or OPEN_PANEL.search(text)) and not el.get("empanelment_required")
                 and not el.get("facility_only") and not goods_panel)
    scope = empanelment_scope(L) if panel else ""
    rec["open_empanelment"] = bool(panel and scope)                 # round 4 (23 Nov): GET ON THE LIST only for panels that name NGO-type bidders or a service CHES does
    rec["empanelment_scope"] = scope
    rec["empanelment_not_ches"] = bool(panel and not scope)         # day file only: 'empanelment, not CHES work'
    rec["not_ches_work"] = not_ches_work(L) if rec.get("prio") in ("A", "B", "C") else ""
    if rec["facility_only"] and rec.get("prio") in ("A", "B"):
        rec["prio"] = "C"
    if el.get("status") == "SHORT" and not el.get("shoot") and rec.get("prio") in ("A", "B"):     # round 3 (Firozabad): most criteria unmet = C, never 'worth a shot'
        rec["prio"] = "C"
        rec.setdefault("risks", []).append(f"criteria met {el.get('met', 0)} of {el.get('total', 0)}: below the {int(C.SHOOT_RATIO * 100)}% shoot-the-shot line, graded C")
    risks = rec.setdefault("risks", [])
    if el.get("total"):
        from .render import criteria_line
        risks.insert(1 if risks else 0, criteria_line(rec))
    if rec["facility_only"]:
        risks.append("needs a hospital / diagnostic facility; CHES runs camps (graded C, kept: check if a camp-based or partner bid fits)")
    for body in el.get("empanelment_required") or []:
        risks.append(f"requires empanelment with {body} (CHES not on file)")
    return rec


GST_NOTE = "Asks for GST; CHES applies under 12A, confirm with the issuer."      # same text as facts.GST_NOTE
GST_ONLY = re.compile(r"(?i)^\W*(?:valid\s+|registered\s+)?(?:gst|goods and services tax)(?:\s*(?:registration|number|no\.?|certificate|in\w*|return\w*))*\W*$")


def notice_tags(L):
    """Tags from the notice (never filters): gaps CHES lacks, query deadline, 'reserves the right to change criteria'."""
    from . import facts
    out = []
    el = L.get("elig") or {}
    gaps = [g for g in (el.get("gaps") or []) if g != "GST"]
    if gaps:
        out.append("gap (not a fail): notice asks for " + ", ".join(gaps))
    for n in el.get("notes") or []:
        out.append(n)
    if L.get("query_deadline"):
        out.append(f"ask by {L['query_deadline']} (query / pre-bid date in the notice)")
    if L.get("reserves_right"):
        out.append("issuer reserves the right to change criteria: a near-miss can be raised by the query date")
    return out


VERDICT_DEFAULTS = dict(what_it_is="", work_kind="other", ngo_eligibility="not_stated", requirements=[], needs_we_lack=[], strongest_objection="",
                        ches_can_apply="maybe", main_purpose="unknown", confidence="low", verdict_reason="", negative_quote="")


def normalise_verdict(v):
    """Round 2 (audit 26): a critic verdict with missing or wrongly typed keys is filled with safe defaults, never a KeyError that fails the day."""
    if not isinstance(v, dict):
        return None
    out = dict(VERDICT_DEFAULTS)
    out.update({k: x for k, x in v.items() if x is not None})
    for k in ("requirements", "needs_we_lack"):
        out[k] = [str(q) for q in out[k]] if isinstance(out[k], list) else ([str(out[k])] if out[k] else [])
    for k in ("strongest_objection", "verdict_reason", "what_it_is", "negative_quote"):
        out[k] = str(out[k] or "")
    return out


FARM_DAIRY = re.compile(r"(?i)\b(farmers?|kisan|agricultur\w+|oilseeds?|telhan|tilhan|dalhan|dairy|npdd|animal husbandry|livestock|fisher(?:y|ies)|horticulture|krishi|cattle|poultry)\b|किसान|कृषि|दुग्ध|पशुपालन")


def farm_dairy_theme(L):
    """Round 8 item 2: farmer, agriculture and dairy training is training, but it is not a CHES theme and CHES has no record in it. The authority name is NOT searched
    ('Commissioner Agriculture Department' running a health camp is still a health camp): only the work (title, what, description)."""
    hay = f"{L.get('title') or ''} {L.get('what') or ''} {L.get('description') or ''}"
    return bool(FARM_DAIRY.search(hay)) and bool(re.search(r"(?i)\b(training|camps?|capacity building|workshops?|programmes?|programs?)\b|प्रशिक्षण|शिविर", hay)) \
        and not re.search(r"(?i)\b(health|nutrition|anaemia|women|adolescent|screening|sanitation)\b", hay)


def grade(L, critic, today=None):
    """Return a record for the ledger, or None if the second pass kills it. critic may be None (unreviewed): then A is not allowed."""
    if L.get("eligibility") == "FAIL":
        return fail_record(L, today)                 # 20 Nov: Python FAIL beats any critic opinion (G27)
    dl = days_left(L.get("closing"), today)
    critic = normalise_verdict(critic)
    # Round 2 (the operator): the sceptic NEVER deletes a lead. 'can't apply' or a goods/works/IT/manpower work kind grades C with the sceptic's reason shown.
    sceptic_no = bool(critic and (critic["ches_can_apply"] == "no" or critic["work_kind"] in BAD_KINDS))
    from .notice_doc import is_boilerplate
    garbled = "GARBLED" in str(L.get("notice_how") or "")
    notice_read = bool(L.get("notice_text")) and not garbled          # round 2 (step F): a garbled scan is not a read notice
    non_social = bool(critic and critic.get("main_purpose") == "non_social")
    boiler_only = (not notice_read) and is_boilerplate(L.get("description") or L.get("title"))
    big = bool(C.VALUE_CAP_RS) and (L.get("value_rs") or 0) > C.VALUE_CAP_RS
    home = L.get("tier") == 1
    people = (critic["work_kind"] in PEOPLE_KINDS) if critic else (L.get("g_type") in ("service_rfp_eoi", "empanelment"))
    allowed = bool(critic and critic["ngo_eligibility"] == "allowed")
    farm = farm_dairy_theme(L)
    theme_weak = L.get("g_fit") == 0 or farm
    if sceptic_no or non_social or boiler_only or theme_weak:
        prio = "C"                                   # 16 Nov: a keyword matched but the work is not social-sector, or only procurement boilerplate is visible
    elif dl is not None and home and allowed and people and dl >= C.MIN_DAYS_FOR_A and not big and (notice_read or L.get("kind") != "aggregator"):
        prio = "A"
    elif home and people and not big:
        prio = "B"
    else:
        prio = "C"
    risks = []
    if sceptic_no:
        q = critic.get("negative_quote") or ""
        risks.append(f"sceptic says CHES can't apply ({critic['work_kind']}, confidence {critic.get('confidence') or '?'}): {critic.get('verdict_reason') or 'no reason given'}"
                     + (f" | notice: \"{q[:160]}\"" if q else " | no quote from the notice given") + "; kept as C, you decide")
    elif critic:
        risks.append(critic["strongest_objection"] or "no objection stated by the sceptic")
    else:
        risks.append("second (sceptical) review has not run yet: treat as unreviewed")
    if farm:
        risks.append("farmer / agriculture / dairy training: training, but not a CHES theme and CHES has no record in it; graded C, never dropped")
    elif theme_weak:
        risks.append(f"theme looks weak for CHES ({L.get('g_fit_basis') or L.get('g_reason') or 'rubric fit 0'}): shown as C, never dropped on theme")
    if non_social:
        risks.append("main purpose is not social-sector (a keyword like IEC/awareness matched, the work is industrial/infra/finance): graded C")
    if boiler_only:
        risks.append("title is procurement boilerplate ('has received funds ... intends to apply'): real scope unknown, open the notice; graded C")
    if garbled:
        risks.append("notice is a garbled scan (Hindi/Marathi OCR could not read it): open the original; grade is from the listing")
    elif L.get("kind") == "aggregator" and not notice_read:
        risks.append(f"issuer's notice not read by the radar ({L.get('notice_error') or 'no document'}): grade is from the aggregator summary only")
    risks += notice_tags(L)
    needs = [n for n in ((critic or {}).get("needs_we_lack") or []) if not GST_ONLY.search(str(n))]     # round 9: a GST need is a note (notice_tags), not something CHES lacks
    if any(GST_ONLY.search(str(n)) for n in ((critic or {}).get("needs_we_lack") or [])) and GST_NOTE not in risks:
        risks.append(GST_NOTE)
    if needs:
        risks.append("Asks for something CHES may not have (shoot the shot, Raghav Bhaiya decides): " + "; ".join(needs[:4]))
    if L.get("closing_mismatch"):
        risks.append(f"closing date differs between the aggregator list ({L.get('card_closing')}) and its detail page ({L.get('closing')}): verify on the original")
    if (L.get("mode") or "").lower() == "gem" or str(L.get("tender_no", "")).upper().startswith("GEM/"):
        risks.append("GeM bid: needs a GeM seller account (CHES has none)")
    tag, foreign = fcra_tag(L)
    rec = dict(L, prio=prio, critic=critic, risks=risks, fcra_tag=tag, foreign=foreign, late=(dl is not None and dl < C.MIN_DAYS_FOR_LEAD))
    rec["sceptic_no"] = sceptic_no
    rec["needs"] = needs
    rec["requirements"] = list((critic or {}).get("requirements") or [])
    rec["fit"] = (critic or {}).get("verdict_reason") or L.get("g_reason", "")
    rec["what"] = (critic or {}).get("what_it_is") or (L.get("description") or L.get("title"))[:160]
    rec["ngo"] = (critic or {}).get("ngo_eligibility", "not reviewed")
    ea = emd_assess(L)
    rec["emd_tag"], rec["emd_amount"], rec["emd_source"] = ea["tag"], ea["rupees"], ea["source"]
    return apply_elig_flags(rec, L)


ID_TITLE = re.compile(r"(?i)^\s*(?:tender|bid|rfp|eoi|notice|reference|ref)\.?\s*(?:id|no\.?|number)\s*[:\-]")
TITLE_LINK = re.compile(r"^\s*(.{12,300}?)\s*\[(https?://[^\]\s]+)\]\s*$")


def repair_id_title(n, page_text):
    """Round 7 item 4: some boards (dosje.gov.in) list 'Title: <name> [link] | Tender ID: <id> | ...'. The page pass sometimes keeps the 'Tender ID: ...' line as
    the title, which hides what the work is and leaves the lead with no detail link (so the notice is never read and the closing date stays 'not found').
    When the title is such an ID line, take the nearest earlier titled link line from the stored page text. Anything else is returned untouched."""
    t = (n.get("title") or "").strip()
    if not ID_TITLE.match(t) or not page_text:
        return n
    lines = page_text.splitlines()
    idx = next((i for i, ln in enumerate(lines) if t in ln), None)
    if idx is None:
        return n
    for j in range(idx - 1, max(-1, idx - 9), -1):
        if re.match(r"(?i)^\s*(published|type|organi[sz]ation|tender id|last date|closing)", lines[j]):
            continue
        m = TITLE_LINK.match(lines[j])
        if m:
            return dict(n, title=m.group(1).strip(), url=m.group(2), tender_no=t.split(":", 1)[1].strip(), title_repaired_from=t)
    return n


CLOSE_LABEL = re.compile(r"(?i)\b(last date(?: and time)?(?: of| for)?(?: submission| bid submission| receipt)?|closing date|due date|bid (?:submission )?end date|bid end date|"
                         r"submission deadline|deadline for submission|last date of submission)\b[^0-9\n]{0,60}(\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}[ ,]+\d{4})")


def closing_from_notice(text):
    """ISO closing date from a labelled line in the issuer's own notice ('Last date of submission: 30.11.2026'), else ''. Only labelled dates count."""
    from .eligibility import parse_dates
    for m in CLOSE_LABEL.finditer((text or "")[:20000]):
        ds = parse_dates(m.group(2))
        if ds:
            return ds[0]
    return ""


def make_page_lead(src, notice, today=None):
    """A notice found on a watched board. The document itself has not been opened, so the best grade is B."""
    title = notice["title"]
    region = src.get("region") if src.get("region") not in ("India", "National", "Central", "", None) else ""
    tier = stated_tier(region, "", title)
    import hashlib
    norm_title = re.sub(r"\W+", "", title.lower())
    L = dict(kind="notice-board", source=src["name"], source_name=src["name"], id=f"{src['pid']}:{hashlib.sha1(norm_title.encode()).hexdigest()[:12]}",   # round 2 (audit 10): full-title hash, no 40-char collision
             url=notice.get("url") or src["url"], urls=[u for u in (notice.get("url"), src["url"]) if u], title=title, description=title, authority=src["name"],
             location=src.get("region", ""), closing=notice.get("date_iso", ""), deadline_shown=notice.get("deadline_shown", ""), tier=tier, value_text="", value_rs=None,
             g_type=notice.get("type"), g_ngo=notice.get("ngo_can_bid"), g_reason=notice.get("why", ""), quote=notice.get("quote", ""),
             first_seen=(today or dt.date.today()).isoformat())
    return L


CUTOFF = re.compile(r"(?i)(?:after|since|from|between|no earlier than|not earlier than|on or after)\s+((?:\d{1,2}\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}|\d{4})")


def grade_award(L, today=None):
    """20 Nov (C08/C09): an award for work already done. Own grade 'AW', never competes for A/B. Eligibility is tri-state:
    eligible (proof bank has a project after the cut-off) / unknown_needs_proof (alerted, shoot the shot) / ineligible (held, never alerted).
    The proof bank (facts.recent_projects) is empty today, so every award is unknown_needs_proof until Raghav Bhaiya fills it."""
    from . import facts
    text = " ".join(str(L.get(k) or "") for k in ("title", "quote")) + " " + _full(L)
    m = CUTOFF.search(text)
    cutoff = m.group(1) if m else "the cut-off date in the call"
    projects = facts.get("recent_projects") or []
    status = "eligible" if projects else "unknown_needs_proof"
    partial = [m for m in facts.scope_matches(text) if m.startswith("audited activity")]      # round 2: spend heads are PARTIAL proof only
    if L.get("eligibility") == "FAIL":
        status = "ineligible"
    dl = days_left(L.get("closing"), today)
    tag, foreign = fcra_tag(L)
    rec = dict(L, prio="AW", kind_type="award", award_status=status, critic=None, fcra_tag=tag, foreign=False, late=(dl is not None and dl < 0),
               risks=[f"needs proof: a CHES project after {cutoff}, with numbers (people reached, dates, place)"]
               + ([f"partial proof on file: CA-audited spend on {', '.join(p.split(': ', 1)[1] for p in partial[:3])} (no places or headcounts)"] if partial else [])
               + ([f"FCRA: {tag}"] if foreign else []))
    rec["award_tag"] = rec["risks"][0]
    rec["fit"] = L.get("g_reason", "")
    rec["what"] = (L.get("title") or "")[:160]
    rec["ngo"] = {"yes": "the call names NGOs", "maybe": "unclear"}.get(L.get("g_ngo"), "unclear")
    return None if status == "ineligible" else rec


def grade_page(L, today=None):
    if L.get("eligibility") == "FAIL" and not kinds.is_bad_type(L.get("g_type")):
        return fail_record(L, today)
    if kinds.is_award(L.get("g_type")):
        return grade_award(L, today)
    if L["tier"] == 3:
        return None
    if kinds.is_bad_type(L["g_type"]):
        return None
    dl = days_left(L.get("closing"), today)
    prio = "B" if L["tier"] in (0, 1) and L["g_type"] in ("service_rfp_eoi", "empanelment", "grant_or_csr_call") and not farm_dairy_theme(L) else "C"
    tag, foreign = fcra_tag(L)
    risks = (["notice page read by the radar (" + L["notice_how"] + ")"] if L.get("notice_how") else
             ["notice document not opened by the radar: eligibility and deadline come from the board listing only"]) + notice_tags(L)
    if dl is None:
        risks.append("no deadline found in the listing: open the notice")
    if L.get("job_check"):
        risks.append(L["job_check"])
    rec = dict(L, prio=prio, critic=None, risks=risks, fcra_tag=tag, foreign=foreign, late=(dl is not None and dl < C.MIN_DAYS_FOR_LEAD))
    rec["fit"] = L.get("g_reason", "")
    rec["what"] = L["title"][:160]
    rec["ngo"] = {"yes": "board says NGOs can bid", "maybe": "unclear"}.get(L.get("g_ngo"), "unclear")
    if CARE_SUPPORT.search(L["title"]) and L["tier"] == 1:
        rec["dup_of_manual"] = True
    return apply_elig_flags(rec, L)


DOC_EMD = re.compile(r"(?i)(?:\bEMD\b|earnest\s+money(?:\s+deposit)?)[^.\n]{0,40}?((?:rs\.?|inr|\u20b9)\s*[\d,]+(?:\.\d+)?\s*(?:crores?|cr|lakhs?|lacs?|thousand)?|[\d,]+(?:\.\d+)?\s*(?:crores?|cr|lakhs?|lacs?)|\d+(?:\.\d+)?\s*%)")
RISK_EMD = re.compile(r"(?i)\bemd\b[^.\d\u20b9]{0,25}((?:rs\.?|inr|\u20b9)?\s*[\d.,]+\s*(?:crore|cr|lakhs?|l|k|thousand)?)")


def emd_assess(L, max_rs=None):
    """20 Nov EMD rule (the operator). Returns dict(kind, rupees, source, exemption, blocks, tag).
    Only a LISTING-stated rupee amount above EMD_MAX_RS blocks (drops). Percent / unknown keep. An EMD read from the notice, or scraped from old risk notes, only tags.
    An exemption sets the effective EMD to 0 only if it names NGOs/societies/trusts; 'exempt for MSME' does not apply to CHES."""
    max_rs = C.EMD_MAX_RS if max_rs is None else max_rs
    listing = str(L.get("emd") or "")
    m, source = money.parse(listing), "listing"
    if m.kind == "unknown":
        rm = RISK_EMD.search(" ".join(str(x) for x in (L.get("risks") or [])))       # old seed leads carried the EMD only in a risk note
        if rm:
            m, source = money.parse(rm.group(1)), "risk-text"
    full = _full(L)                                     # round 2 (audit 31): the whole notice, not the 5,000-character preview
    if m.kind == "unknown" and full:
        dm = DOC_EMD.search(full)
        if dm:
            m, source = money.parse(dm.group(1)), "notice"
    ex = money.exemption(listing) or (money.exemption(full) if source == "notice" else None)
    effective = 0.0 if ex == "ngo" else m.rupees
    blocks = bool(m.kind == "amount" and source in ("listing", "risk-text") and effective and effective > max_rs)
    if m.kind == "amount":
        tag = f"EMD {money.fmt(m.rupees)}" + (" (from notice)" if source == "notice" else "") + ("" if blocks else f" (under {money.fmt(max_rs)})" if m.rupees <= max_rs else "")
    elif m.kind == "percent":
        tag = f"EMD {listing.strip() or m.raw.strip()} (amount not stated)"
    elif m.kind == "none":
        tag = "No EMD"
    elif m.kind == "foreign":
        tag = f"EMD in {m.currency} (not converted)"
    else:
        tag = "EMD not stated"
    if ex == "ngo":
        tag += "; exempt for NGOs"
    elif ex == "msme":
        tag += "; exemption is for MSMEs only, not CHES"
    elif ex == "unspecified":
        tag += "; exemption stated (for whom not clear)"
    return dict(kind=m.kind, rupees=m.rupees, source=source, exemption=ex, blocks=blocks, tag=tag)


def emd_blocks(L, max_rs=None):
    """True only when a listing-stated EMD amount is above EMD_MAX_RS (after an NGO exemption). Used by run.py and regrade.py."""
    return emd_assess(L, max_rs)["blocks"]


def open_and_dated(L, today=None):
    """An aggregator tender with no closing date cannot be shown to be open (old listings look like this): never push it.
    20 Nov: an award call is the one legitimate undated kind (kept unless a date shows it closed)."""
    c = L.get("closing")
    if not c and kinds.is_award(L.get("g_type")):
        return True
    return bool(c) and c >= (today or dt.date.today()).isoformat()


CORR = re.compile(r"(?i)^\s*(corrigendum|addendum|amendment)\s*[:\-]?\s*")


def is_corrigendum(title):
    return bool(CORR.match(title or ""))


def match_ledger(title, ledger, min_j=0.5):
    """A corrigendum card repeats the title of the tender it amends. Return the ledger key of the lead it belongs to, or None."""
    a = toks(CORR.sub("", title or ""))
    if len(a) < 3:
        return None
    best, bk = 0.0, None
    for k, o in ledger.items():
        b = toks(o.get("description") or o.get("title"))
        if b:
            j = len(a & b) / len(a | b)
            if j > best:
                best, bk = j, k
    return bk if best >= min_j else None


def apply_closing_update(rec, new_closing, today=None):
    """Move a lead's closing date if the source now shows a different valid date. Returns the old date, or None if nothing changed."""
    today = (today or dt.date.today()).isoformat()
    old = rec.get("closing") or ""
    if not new_closing or new_closing == old or new_closing < today:
        return None
    rec.setdefault("closing_history", []).append(old)
    rec["closing"] = new_closing
    rec["updated_on"] = today
    return old


def match_lead_key_for(card, ledger, recheck):
    """If this corrigendum card belongs to a lead we already track, remember that lead for a deadline re-read and return True."""
    k = match_ledger(card.get("title"), ledger)
    if k:
        recheck.add(k)
        return True
    return False
