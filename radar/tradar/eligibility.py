"""Eligibility against CHES facts, in Python only. Round 2 (the operator, 20 Nov night): SHOOT THE SHOT, only OBVIOUS kills.
evaluate(text, path=None, title="") -> dict(status, reasons, quotes, gaps, checks, criteria, met, total, shoot, near_miss_only, facility_only,
                                         empanelment_required, kill)
  status: FAIL      an OBVIOUS NO (the only eligibility kills), each with the quoted clause:
                      - required turnover >= KILL_TURNOVER_MULTIPLE (5) x CHES's BEST audited year (computed from the facts file);
                      - a bidder type CHES can never be: CA firm, CAG-empanelled auditor, manufacturer / OEM, registered works contractor, architecture firm,
                        or an organisation registered in another country;
                      - KILL_STATE_YEARS+ (5) years in a named state where CHES has no documented work AND CHES has never done that scope anywhere
                        (if CHES did the same scope elsewhere it is shoot-the-shot, with the matching record shown).
          SHORT     some parsed criteria are not met (turnover near-miss = 'knock-out clause', empanelment CHES lacks, GST/GeM/FCRA/MSME, ...): kept.
          PASS      every parsed criterion is met.
          UNKNOWN   text read, nothing decisive parsed.   not_evaluated: no notice text.
criteria = [{kind, label, met True/False/None, knockout, near_miss, quote}] -> 'criteria met X of Y' (None = could not tell, not counted).
A FAIL lead is recorded and shown in 'OBVIOUS NO', never deleted. The critic (Gemini) can never override this result.
notice_facts(text) -> dict(query_deadline, submit_email, reserves_right)."""
import datetime as dt
import re

from . import config as C
from . import facts, money

MANDATORY = re.compile(r"(?i)\b(must|shall|should have|minimum|at least|not less than|required|requirement|eligib\w*|mandatory|qualif\w*|only)\b")
SOFT = re.compile(r"(?i)\b(preferred|preferable|desirable|advantage|weightage|marks?|score|bonus|added benefit)\b")
# round 2 (audit 16): units include L / k / thousand (money.UNIT_RE), so 'Rs 50 L' is Rs 50 lakh, never Rs 50
AMOUNT = re.compile(r"(?i)((?:rs\.?|inr|₹|usd|us\$|\$|eur|€)\s*[\d,]+(?:\.\d+)?\s*(?:" + money.UNIT_RE + r")?|[\d,]+(?:\.\d+)?\s*(?:crores?|cr\.?|lakhs?|lacs?|millions?|mn)\b)")
TURNOVER = re.compile(r"(?i)\bturn\s?-?over\b")
EACH = re.compile(r"(?i)\b(in )?each (of the )?((last|past|preceding) )?((two|three|four|five|\d) )?(financial |fiscal )?years?\b|\bevery (financial )?year\b|\beach year\b")
AVERAGE = re.compile(r"(?i)\baverage\b|\bavg\.?\b")                       # round 2 (audit 15): 'last three years' alone is NOT an average clause
ANY_ONE = re.compile(r"(?i)\bany (one|1) (of the )?((last|past|preceding) )?((two|three|four|five|\d) )?(financial |fiscal )?years?\b|\bin any (financial )?year\b")
N_WORD = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
COUNTRY = re.compile(r"(?i)\b(?:only|exclusively|restricted|limited|open)\b[^.]{0,60}?\b(?:based|registered|incorporated|located|headquartered)\s+in\s+(?:the\s+)?"
                     r"(united states|usa|u\.s\.a?|us|united kingdom|uk|canada|australia|european union|eu|europe|kenya|nigeria|south africa|germany|france|netherlands)\b|501\s*\(c\)\s*\(3\)")
# round 2 (audit 14): a bidder type only when the clause is about WHO may bid ('audited by a CA firm' is a certifier, never a bidder class)
BIDDER_CTX = r"(?:bidders?|applicants?|tenderers?|agenc(?:y|ies)|participants?|only|exclusively|open to|restricted to|limited to|eligible (?:bidders?|firms?|entities))"
ENTITY = re.compile(r"(?i)\b" + BIDDER_CTX + r"\b[^.]{0,50}?\b(chartered accountants?\s+firms?|ca firms?|cag[- ]empanelled\s+(?:auditors?|firms?)|empanelled with (?:the )?(?:c&ag|cag)|"
                    r"(?:registered|licensed|approved)\s+(?:civil |works? |electrical )?contractors?|manufacturers?|oems?|original equipment manufacturers?|architect(?:ure|ural)? firms?)\b")
# round 4 (23 Nov, IEC SBM / Raebareli GeM bid): GeM prints the same MSE / Make-in-India / OEM boilerplate in every bid. None of it says WHO MAY BID:
#   'Under MSE category, only manufacturers for goods and Service Providers for Services are eligible for exemption from EMD'   (an EMD exemption rule)
#   'the Bidder or its OEM {themselves or through reseller(s)} should have supplied ...' / 'CERTIFICATES TO BE SUBMITTED BY THE BIDDER OR ITS OEM'  (the OEM is an ALTERNATIVE)
# A sentence about exemption / relaxation / preference / Make in India / local supplier class never fires the bidder-type rule, and 'X or its OEM', 'OEM or reseller',
# 'OEM authorisation / turnover / certificate' wording is removed before the rule looks (the bidder may be the other half of the pair).
NOT_WHO_MAY_BID = re.compile(r"(?i)exempt(?:ion|ed|s)?\b|relaxation|purchase preference|\bavail\b|make in india|local content|local suppliers?|left in contention|reverse auction|class[- ]?i{1,2}\b|\bmii\b|\bmses?\b|start-?ups?\b")
OEM_ALTERNATIVE = re.compile(r"(?i)(?:\bor\b|\band/or\b|/)\s*(?:(?:its|their|the|his)\s+)?(?:authori[sz]ed\s+)?(?:oems?|original equipment manufacturers?|manufacturers?)\b"
                             r"|\b(?:oems?|manufacturers?)\s*(?:or|and/or|/)\s*(?:its\s+|their\s+)?(?:authori[sz]ed\s+)?(?:dealers?|resellers?|re-sellers?|distributors?|bidders?|sellers?|agents?|suppliers?)\b"
                             r"|\boems?\s+(?:authori[sz]ation|authori[sz]ed|average|annual|turn\s?-?over|certificate)|\bof the oem\b")


# round 11 (3 Dec 2026, Buhana street plays: "Tenders are invited from registered contractors by Municipal Board Buhana"): a contractor-registration clause (PWD, municipal, department) is NOT a PASS and
# NOT an automatic no: some bodies accept any registered entity. The lead goes to "Check the notice first" with this note. (An explicit "bidders limited to registered contractors" is still the ENTITY kill.)
CONTRACTOR_NOTE = "Asks for a registered contractor; confirm NGOs can bid or what registration is needed."
CONTRACTOR = re.compile(r"(?i)\b(?:registered|enlisted|approved|licensed|empanell?ed)\s+(?:(?:civil|works?|electrical|pwd|cpwd|municipal|department(?:al)?|government|state|class\s*-?\s*\w{1,3})\s+){0,3}contractors?\b"
                        r"|\bcontractors?\s+(?:registered|enlisted|empanell?ed)\s+(?:with|in|under)\b|\b(?:pwd|cpwd)\s+(?:registered\s+)?contractors?\b"
                        r"|\bregistered\s+(?:with|in|under)\s+[^.;\n]{0,60}?\bas\s+(?:an?\s+)?(?:[\w-]+\s+){0,3}contractors?\b|\bcontractor\s+registration\b")


def who_may_bid_hit(s):
    """The ENTITY match for a sentence that really limits who may bid, else None (round 4: boilerplate and 'X or its OEM' pairs never count)."""
    if NOT_WHO_MAY_BID.search(s):
        return None
    return ENTITY.search(OEM_ALTERNATIVE.sub(" ", s))


# round 2 (audit 13 + the operator): 'only partners already empanelled with X' = TAG 'requires empanelment with X', never a kill; a registration under a law is not an empanelment
EMPANELLED_ONLY = re.compile(r"(?i)\bonly\b[^.]{0,80}?\b(?:empane?l+ed|enlisted|existing|current)\b[^.]{0,30}?\b(?:with|under|by)\s+(?:the\s+)?((?-i:[A-Z][A-Za-z&.\-]*(?:\s+[A-Z][A-Za-z&.\-]*){0,5}))")
CERTIFIER = re.compile(r"(?i)\b(audited|certified|certif\w*|issued|signed|attested|verified|countersigned)\b[^.]{0,25}$")
NOT_A_PANEL = re.compile(r"(?i)\b(act|registrar|darpan|niti|12\s?a|80\s?g|fcra|pan|gst|income tax|societies|companies|trust act|ministry of corporate)\b")
EXISTING_PARTNERS = re.compile(r"(?i)\b(?:only|restricted to|limited to)\b[^.]{0,40}\b(existing|current)\s+(?:implementing\s+)?(partners|grantees|vendors)\b")
# round 10 (3 Dec 2026, found reading the real RPL Punjab notice): "PSDM proposes to engage agency(ies) out of its empaneled training partners in the State of Punjab" limits the bid to the funder's own
# panel; it has no word 'only', so EMPANELLED_ONLY and EXISTING_PARTNERS missed it and the lead read PASS.
OUT_OF_PANEL = re.compile(r"(?i)\b(?:engage|select|invite|appoint|shortlist|choose|award)\w*\s+(?:the\s+)?(?:agenc\w+(?:\(ies\))?|training\s+(?:partners|providers|agenc\w+)|partners?|providers?)\s+(?:out\s+of|from\s+among|from)\s+(?:its|the)\s+(?:already\s+|existing\s+)?(?:empane?l+ed|enlisted|existing)\s+(?:training\s+)?(?:partners|providers|agenc\w+)")
FACILITY = re.compile(r"(?i)\bempane?l+ment\s+of\s+(?:non[- ]cghs\s+empane?l+ed\s+)?((?:hospitals?|diagnostic\s+cent(?:re|er)s?|blood\s+banks?|nursing\s+homes?|pathology\s+lab\w*|imaging\s+cent(?:re|er)s?)(?:\s*(?:,|and|&|/)?\s*(?:hospitals?|diagnostic\s+cent(?:re|er)s?|blood\s+banks?|nursing\s+homes?|pathology\s+lab\w*|healthcare\s+organi[sz]ations?))*)")
NGO_NAMED = re.compile(r"(?i)\b(ngos?|non[- ]governmental|societ(y|ies)|trusts?|voluntary organi[sz]ations?|cbos?)\b")
EXPERIENCE = re.compile(r"(?i)\bexperience\b|\bworked\b|\bworking\b|\bpresence\b|\bimplemented\b")
YEARS = re.compile(r"(?i)\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s*\+?\s*(?:\(\w+\)\s*)?years?\b")
GAPS = [("GST", re.compile(r"(?i)\bgst\b|goods and services tax"), "gst"), ("GeM", re.compile(r"(?i)\bgem\b|government e-?marketplace"), "gem_seller"),
        ("FCRA", re.compile(r"(?i)\bfcra\b"), "fcra"), ("MSME/Udyam", re.compile(r"(?i)\budyam\b|\bmsme\b"), "msme"),
        ("EPF", re.compile(r"(?i)\bepf\b|\bprovident fund\b"), "epf"), ("ESIC", re.compile(r"(?i)\besic?\b|employees'? state insurance"), "esic")]   # round 3 (Firozabad ATC)
LOCAL_OFFICE = re.compile(r"(?i)\b(?:functional|local|coordination|field|branch|registered)?\s*(?:office|coordinator|presence)\b[^.]{0,80}?\b(?:within|located in|based in)\s+(?:the\s+)?(?:municipal limits of\s+)?(?:nagar nigam\s+|nagar palika\s+|district\s+|city of\s+)?([A-Z][a-z]+)")
HELD_DOCS = [("12A registration", re.compile(r"(?i)\b12\s?-?a\b|\b12aa\b"), "reg_12a"), ("80G registration", re.compile(r"(?i)\b80\s?-?g\b"), "reg_80g"),
             ("PAN", re.compile(r"(?i)\bpan\b(?!\s*india)"), "pan"), ("CSR-1 registration", re.compile(r"(?i)\bcsr[- ]?1\b|csr registration"), "csr1"),
             ("NGO Darpan ID", re.compile(r"(?i)\bdarpan\b"), "darpan_id"), ("registration certificate", re.compile(r"(?i)registration certificate|registered under the societies"), "registration_no"),
             ("audited accounts / CA certificate", re.compile(r"(?i)audited (accounts|balance sheet|financial statements?)|ca certificate|certified by a (chartered accountant|ca)"), "audited_years")]


def normalise(text):
    """Round 2 (audit 1): 'Rs. 5 Crore' must not split a sentence. Abbreviations before a digit lose their dot; a label line with no figure
    ('Annual Turnover' / 'Minimum turnover of last three years:') is joined to the next line that has one."""
    t = re.sub(r"(?i)\b(Rs|No|Nos|Sr|Dr|Mr|Mrs|Ms|St|Cr|Approx)\.\s*(?=[\d₹])", r"\1 ", text or "")
    raw = t.split("\n")
    lines = []
    for ln in raw:                                 # round 3: join a wrapped line ('...three financial' / 'years, supported by') to the one before it
        prev = lines[-1] if lines else ""
        if prev.strip() and ln.strip() and not re.search(r"[.:;!?|]\s*$", prev) and len(prev) < 300 and (re.match(r"\s*[a-z(]", ln) or len(prev.strip()) >= 45):
            lines[-1] = lines[-1].rstrip() + " " + ln.strip()
        else:
            lines.append(ln)
    for k, ln in enumerate(lines):                 # round 3 (Firozabad ATC): a figure line under a 'Turnover' table heading is a turnover clause
        if AMOUNT.search(ln) and re.search(r"(?i)financial years?|\bfy\b", ln) and not TURNOVER.search(ln) and any(TURNOVER.search(x) for x in lines[max(0, k - 15):k]):
            lines[k] = "Turnover requirement - " + ln
    out = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if i + 1 < len(lines) and (TURNOVER.search(ln) or ln.rstrip().endswith(":")) and not AMOUNT.search(ln) and AMOUNT.search(lines[i + 1]):
            out.append(ln.rstrip(" |:") + ": " + lines[i + 1].strip(" |"))
            i += 2
            continue
        out.append(ln)
        i += 1
    return "\n".join(out)


def sentences(text):
    parts = re.split(r"(?<=[.;])\s+(?=[A-Z(])|(?<=:)\s+(?=[A-Z(])(?!(?:Rs|INR|USD|Rupees|Indian Rupees)\b)|\n+", normalise(text))
    return [re.sub(r"\s+", " ", p).strip() for p in parts if len(p.strip()) > 15]


def _window(s):
    m = re.search(r"(?i)\b(last|past|preceding) (two|three|four|five|\d)\b", s)
    if not m:
        return 3
    w = m.group(2).lower()
    return int(w) if w.isdigit() else N_WORD.get(w, 3)


def _turnover_amount(s):
    """Round 2 (audit 16): the amount nearest AFTER the word 'turnover' (an EMD earlier in the sentence is not the threshold); else the nearest before."""
    tm = TURNOVER.search(s)
    after = [m for m in AMOUNT.finditer(s) if m.start() >= tm.start()]
    if after:
        return after[0]
    before = list(AMOUNT.finditer(s))
    return before[-1] if before else None


def _n(word):
    w = word.lower()
    return int(w) if w.isdigit() else N_WORD.get(w, 0)


def _crit(out, kind, label, met, quote="", knockout=False, near_miss=False):
    if any(c["label"] == label for c in out):          # round 3: one criterion counts once (GeM table + bid wording state the same turnover)
        return
    out.append(dict(kind=kind, label=label, met=met, knockout=knockout, near_miss=near_miss, quote=quote[:300]))


def evaluate(text, path=None, title=""):
    if not text or len(text.strip()) < 100:
        return dict(status="not_evaluated", reasons=[], quotes=[], gaps=[], checks=[], criteria=[], met=0, total=0, shoot=False, near_miss_only=False,
                    facility_only=False, empanelment_required=[], kill=[], confirm=[], confirm_quotes=[])
    kills, quotes, gaps, checks, crit, emp_req, notes, confirm, quotes_c = [], [], [], [], [], [], [], [], []
    latest, lfy = facts.latest_turnover(path)
    best, bfy = facts.best_turnover(path)
    avg = facts.get("turnover_three_year_average", path=path)
    years = facts.turnover_years(path)
    kill_at = (best or 0) * C.KILL_TURNOVER_MULTIPLE
    work_states = set(facts.get("work_states_documented", path=path) or [])
    from .rules import states_in                                   # lazy: rules imports eligibility helpers too
    seen_kinds = set()
    for s in sentences(text):
        mand = bool(MANDATORY.search(s)) and not SOFT.search(s)
        # ---- turnover ----
        if TURNOVER.search(s):
            m = _turnover_amount(s)
            if m:                                                   # round 2 (audit 17): a turnover sentence without an amount no longer skips the other checks
                mo = money.parse(m.group(1))
                checks.append(dict(kind="turnover", quote=s[:300], mandatory=mand, parsed=mo.kind, rupees=mo.rupees))
                if mand and mo.kind == "foreign":
                    _crit(crit, "turnover", f"turnover clause in {mo.currency} (not converted)", None, s)
                elif mand and mo.kind == "amount" and latest is not None:
                    if mo.rupees >= kill_at:
                        kills.append(f"needs turnover {money.fmt(mo.rupees)}: {C.KILL_TURNOVER_MULTIPLE}x or more of CHES's best audited year ({bfy} {facts.lakh(best)})")
                        quotes.append(s[:300])
                        _crit(crit, "turnover", f"turnover {money.fmt(mo.rupees)} (obvious no: {C.KILL_TURNOVER_MULTIPLE}x+ CHES's best year)", False, s, knockout=True)
                    else:
                        if EACH.search(s):
                            win = years[-_window(s):]
                            cfy, ches = min(win, key=lambda x: x[1])
                            basis = f"lowest year in the window, {cfy} {facts.lakh(ches)}"
                        elif ANY_ONE.search(s):
                            ches, cfy = best, bfy
                            basis = f"best year {bfy} {facts.lakh(best)}"
                        elif AVERAGE.search(s) and isinstance(avg, (int, float)):
                            ches, basis = avg, f"three-year average Rs {avg / 1e5:.2f} lakh"
                        else:
                            ches, basis = latest, f"latest year {lfy} {facts.lakh(latest)}"
                        ok = mo.rupees <= ches
                        near = (not ok) and mo.rupees <= C.NEAR_MISS_MULTIPLE * ches       # round 3: near-miss = within 2x of CHES's figure (50 vs 42 L, 10 vs 9.1 L)
                        _crit(crit, "turnover", f"turnover {money.fmt(mo.rupees)} vs CHES {basis}" + ("" if ok else " (knock-out clause; near-miss, shoot the shot)" if near
                              else f" (knock-out clause; CHES is {mo.rupees / ches:.1f}x short)"), ok, s, knockout=not ok, near_miss=near)
                        if not ok:
                            gaps.append(f"turnover: {basis} below {money.fmt(mo.rupees)} (knock-out clause)")
        # ---- bidder class / country (obvious kills) ----
        em = who_may_bid_hit(s)
        if em and (CERTIFIER.search(s[:em.start(1)][-40:]) or re.search(r"(?i)purchase preference|\bavail\b|make in india|local content", s)):
            em = None                                               # round 3: 'to avail purchase preference the bidder must be the manufacturer' is not a who-may-bid rule                                               # audit 14: 'audited / certified by a CA firm' names a certifier, not who may bid
        if em:
            checks.append(dict(kind="entity", quote=s[:300], mandatory=True))
            kills.append(f"bidders limited to {em.group(1).lower()}; CHES is a registered society")
            quotes.append(s[:300])
            _crit(crit, "bidder_type", f"bidder type: {em.group(1).lower()} (CHES can never be one)", False, s, knockout=True)
        if not em and CONTRACTOR.search(s) and not NOT_WHO_MAY_BID.search(s):
            confirm.append(CONTRACTOR_NOTE)
            checks.append(dict(kind="contractor", quote=s[:300], mandatory=False))
            quotes_c.append(s[:300])
        cm = COUNTRY.search(s)
        if cm and not re.search(r"(?i)\bindia\b", s):
            checks.append(dict(kind="country", quote=s[:300], mandatory=True))
            kills.append(f"open only to organisations in {cm.group(1) or 'the US (501(c)(3))'}; CHES is registered in India")
            quotes.append(s[:300])
            _crit(crit, "country", "registered in another country", False, s, knockout=True)
        # ---- empanelment CHES lacks (tag, never a kill) ----
        eo = EMPANELLED_ONLY.search(s)
        if eo and not NOT_A_PANEL.search(eo.group(1)):
            body = eo.group(1).strip()
            held_with = [e.lower() for e in (facts.get("empanelments", path=path) or [])]
            held = any(h in body.lower() or body.lower() in h for h in held_with)
            checks.append(dict(kind="empanelment", quote=s[:300], mandatory=True))
            if not held:
                emp_req.append(body)
            _crit(crit, "empanelment", f"requires empanelment with {body}" + ("" if held else " (CHES not on file)"), held, s)
        oop = OUT_OF_PANEL.search(s)
        if oop and not EXISTING_PARTNERS.search(s):
            checks.append(dict(kind="existing_partners", quote=s[:300], mandatory=True))
            emp_req.append("the funder's own empanelled partners")
            _crit(crit, "empanelment", "limited to the funder's own empanelled partners (CHES is not one on file)", False, s)
        ep = EXISTING_PARTNERS.search(s)
        if ep:
            checks.append(dict(kind="existing_partners", quote=s[:300], mandatory=True))
            emp_req.append(f"the funder's {ep.group(1).lower()} {ep.group(2).lower()}")
            _crit(crit, "empanelment", f"limited to the funder's {ep.group(1).lower()} {ep.group(2).lower()} (CHES is not one on file)", False, s)
        # ---- state experience ----
        ym = YEARS.search(s)
        if ym and EXPERIENCE.search(s) and mand:
            n = _n(ym.group(1))
            named = [st for st in dict.fromkeys(states_in(s))]
            foreign_states = [st for st in named if st not in work_states]
            if n >= C.KILL_STATE_YEARS and named and foreign_states and len(foreign_states) == len(named):
                match = facts.scope_matches(s + " " + (title or ""), path)
                where = ", ".join(x.title() for x in foreign_states)
                if match:
                    _crit(crit, "state_experience", f"asks {n} years in {where}; CHES has done the same scope in Delhi ({match[0]}): shoot the shot", False, s, near_miss=True)
                else:
                    kills.append(f"needs {n}+ years of work in {where}; CHES has no documented work there and has never done this scope")
                    quotes.append(s[:300])
                    _crit(crit, "state_experience", f"{n}+ years in {where}, scope CHES has never done (obvious no)", False, s, knockout=True)
        # ---- local office / coordinator ----
        lo = LOCAL_OFFICE.search(s)
        if lo and "local_office" not in seen_kinds:      # specific wording: counts without 'must' (ATC eligibility tables carry the 'must' in their heading)
            place = lo.group(1)
            offices = [o.lower() for o in (facts.get("office_locations", path=path) or [])]
            if place.lower() not in offices and place.lower() not in ("india", "the", "this", "its", "their"):
                seen_kinds.add("local_office")
                _crit(crit, "local_office", f"needs a functional office or full-time coordinator in {place} (CHES office: Delhi)", False, s)
        # ---- registrations and documents ----
        if mand:
            for name, rx, key in GAPS:
                if rx.search(s) and name not in seen_kinds:
                    seen_kinds.add(name)
                    has = facts.held(key, path)
                    if name == "GST":                           # round 9 (the operator): GST alone is a note for the issuer, never a gap, never counted, never a downgrade
                        notes.append(facts.GST_NOTE)
                        _crit(crit, "note", facts.GST_NOTE, None, s)
                        continue
                    if not has:
                        gaps.append(name)
                    _crit(crit, "registration", f"{name}: " + ("held" if has else "not held"), has, s)
            for name, rx, key in HELD_DOCS:
                if rx.search(s) and name not in seen_kinds:
                    seen_kinds.add(name)
                    _crit(crit, "document", f"{name}: held", facts.held(key, path), s)
    fm = FACILITY.search(text[:1500])                          # the call names its bidders (subject line / first paragraph)
    facility_only = False
    if fm and not facts.get("facilities_run", path=path):
        ctx = text[max(0, fm.start() - 200): fm.end() + 200]
        if not NGO_NAMED.search(ctx):
            facility_only = True                               # round 2 (the operator: 'we do other shit too'): C with a tag, never a kill
            _crit(crit, "facility", f"bidders are {fm.group(1).strip().lower()}: needs a hospital / diagnostic facility; CHES runs camps", False,
                  text[max(0, fm.start() - 20): fm.end() + 80].replace("\n", " "))
    counted = [c for c in crit if c["met"] is not None]
    met = sum(1 for c in counted if c["met"])
    total = len(counted)
    unmet = [c for c in counted if not c["met"]]
    near_only = bool(unmet) and all(c.get("near_miss") for c in unmet)
    if kills:
        status, reasons = "FAIL", kills
    elif unmet:
        status, reasons = "SHORT", [c["label"] for c in unmet]
    elif total:
        status, reasons = "PASS", [c["label"] for c in counted][:4]
    else:
        status, reasons = "UNKNOWN", ["no mandatory turnover, bidder-type, state-experience or registration clause could be parsed"]
    shoot = bool(not kills and unmet and (met / total >= C.SHOOT_RATIO or near_only))
    return dict(status=status, reasons=reasons[:4], quotes=quotes[:4], gaps=gaps, checks=checks[:12], criteria=crit[:20], met=met, total=total,
                shoot=shoot, near_miss_only=near_only, facility_only=facility_only, empanelment_required=emp_req, kill=kills, notes=sorted(set(notes)), confirm=sorted(set(confirm)), confirm_quotes=quotes_c[:2])


# Round 2 (audit 20): a month is a whole word ('20 Marks', '10 marketing', '5 separate' are not dates); ISO, dd.mm.yy and 2-digit years parse;
# a yearless date takes the year that lands on or before the closing date ('28 Dec' with closing 15 Jan 2027 = 28 Dec 2026).
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?![a-z])"
DATE_PATTERNS = [
    (re.compile(r"(?i)\b(\d{1,2})\s*(?:st|nd|rd|th)?[\s\-./,]*" + MON + r"(?:[\s\-.,/']*(\d{4}|\d{2}(?!\d)))?"), "dmy_name"),
    (re.compile(r"(?i)\b" + MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"), "mdy_name"),
    (re.compile(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b"), "iso"),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d\d|\d\d)(?!\d|\.\d)"), "dmy_num"),
]
QUERY = re.compile(r"(?i)\b(pre[- ]?bid|quer(y|ies)|clarifications?|questions?)\b")
SUBMIT_LINE = re.compile(r"(?i)submission|bid due|closing date|last date (for|of) (receipt|submission)|opening of|due date (for|of) (submission|receipt)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
RESERVES = re.compile(r"(?i)reserves? the right to (change|modify|amend|relax|alter|revise)[^.]{0,80}")


def _yy(y):
    y = int(y)
    return y + 2000 if y < 100 else y


def parse_dates(s, year_hint=None, closing=None):
    """Dates in a line, in the order they appear. A yearless date ('26 th November', vivo) takes the year that puts it on or before `closing`
    (an ISO date) when given, else year_hint, else the next such day from today. Indian numeric dates are day/month/year; an impossible
    day/month (11/25/2026) is read month/day."""
    found = []
    cl = None
    try:
        cl = dt.date.fromisoformat(closing) if closing else None
    except ValueError:
        cl = None
    for rx, kind in DATE_PATTERNS:
        for m in rx.finditer(s or ""):
            try:
                if kind == "dmy_name":
                    day, mon, y = m.group(1), m.group(2)[:3].title(), m.group(3)
                    if y:
                        d = dt.datetime.strptime(f"{day} {mon} {_yy(y)}", "%d %b %Y").date()
                    elif cl:
                        d = dt.datetime.strptime(f"{day} {mon} {cl.year}", "%d %b %Y").date()
                        if d > cl:
                            d = d.replace(year=cl.year - 1)
                    else:
                        today = dt.date.today()
                        y = year_hint or today.year
                        d = dt.datetime.strptime(f"{day} {mon} {y}", "%d %b %Y").date()
                        if not year_hint and d < today - dt.timedelta(days=60):
                            d = d.replace(year=d.year + 1)
                elif kind == "mdy_name":
                    d = dt.datetime.strptime(f"{m.group(2)} {m.group(1)[:3].title()} {m.group(3)}", "%d %b %Y").date()
                elif kind == "iso":
                    d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                else:
                    a, b, y = int(m.group(1)), int(m.group(2)), _yy(m.group(3))
                    d = dt.date(y, b, a) if b <= 12 else dt.date(y, a, b)     # Indian day/month/year; 11/25/2026 can only be month/day
                found.append((m.start(), d.isoformat()))
            except ValueError:
                continue
    out = []
    for _, iso in sorted(found):
        if iso not in out:
            out.append(iso)
    return out


QUERY_DATE_LABEL = re.compile(r"(?i)(last date|deadline|due date|by|before|till|until|on or before|date)[^\n]{0,60}\b(pre[- ]?bid|quer(y|ies)|clarifications?|questions?)|\b(pre[- ]?bid|quer(y|ies)|clarifications?|questions?)\b[^\n]{0,60}(last date|deadline|due|by|before|date)")


def notice_facts(text, closing=None):
    """query_deadline: a date on a line that labels a query / pre-bid / clarification deadline, or within the next 4 lines (docx tables split label and value)."""
    year_hint = int(closing[:4]) if closing and closing[:4].isdigit() else None
    lines = [l for l in (text or "").split("\n") if l.strip() and l.strip() != "|"]
    q = []
    for i, l in enumerate(lines):
        if QUERY_DATE_LABEL.search(l):
            # round 2 (audit 21): the date on the label line, else the next 2 lines only if they are not the bid submission/closing line
            for j, nxt in enumerate(lines[i: i + 3]):
                if j and SUBMIT_LINE.search(nxt) and not QUERY.search(nxt):
                    break
                ds = parse_dates(nxt, year_hint, closing)
                if ds:
                    q += ds[:1]
                    break
    em = None
    for m in EMAIL.finditer(text or ""):
        ctx = (text or "")[max(0, m.start() - 120): m.start()]
        if re.search(r"(?i)submi|send|email|e-mail|apply", ctx):
            em = m.group(0).rstrip(".")
            break
    r = RESERVES.search(text or "")
    return dict(query_deadline=min(q) if q else "", submit_email=em or "", reserves_right=r.group(0)[:160] if r else "")


def drop_gst(el):
    """Round 9 (the operator, 2 Dec): rewrite an evaluation made under the old rule. The GST criterion becomes a note (met None, not counted), 'GST' leaves the gaps,
    and status / met / total / shoot are recomputed exactly as `evaluate` does. Returns a NEW dict; the input is untouched. A FAIL from a kill clause stays a FAIL."""
    from copy import deepcopy
    e = deepcopy(el or {})
    crit, changed = [], False
    for c in e.get("criteria") or []:
        if c.get("kind") == "registration" and str(c.get("label", "")).startswith("GST"):
            c = dict(c, kind="note", label=facts.GST_NOTE, met=None)
            changed = True
        crit.append(c)
    if "GST" in (e.get("gaps") or []):
        e["gaps"] = [g for g in e["gaps"] if g != "GST"]
        changed = True
    if not changed:
        return e
    e["criteria"] = crit
    e["notes"] = sorted(set((e.get("notes") or []) + [facts.GST_NOTE]))
    counted = [c for c in crit if c.get("met") is not None]
    met, total = sum(1 for c in counted if c["met"]), len(counted)
    unmet = [c for c in counted if not c["met"]]
    near_only = bool(unmet) and all(c.get("near_miss") for c in unmet)
    kills = e.get("kill") or []
    if kills:
        status, reasons = "FAIL", kills
    elif unmet:
        status, reasons = "SHORT", [c["label"] for c in unmet]
    elif total:
        status, reasons = "PASS", [c["label"] for c in counted][:4]
    else:
        status, reasons = "UNKNOWN", ["no mandatory turnover, bidder-type, state-experience or registration clause could be parsed"]
    e.update(status=status, reasons=reasons[:4], met=met, total=total, near_miss_only=near_only,
             shoot=bool(not kills and unmet and (met / total >= C.SHOOT_RATIO or near_only)))
    return e
