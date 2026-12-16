"""ONE vocabulary for tender types (first pass + page pass) and work kinds (critic). Every prompt and every rule imports from here (clash C33).
Adding a type: add it to TYPES (with the words Gemini sees), decide whether it is in BAD_TYPES, add a RULES.md line and a golden test."""
import re

# type -> description shown to Gemini. Order = order in the prompt.
TYPES = {
    "service_rfp_eoi": "consultancy, awareness, training, health camps, evaluation, communication, implementation partner",
    "empanelment": "",
    "grant_or_csr_call": "",
    "goods": "buying or supplying physical items",
    "works": "construction, repair, civil work",
    "it_software": "",
    "manpower_recruitment": "supplying contract staff, or recruiting staff",
    "result_or_corrigendum": "winners or results announced; or an amendment only",
    "award": "a prize, award or challenge that invites organisations to apply or be nominated for work they have ALREADY done (not a contract to do new work)",
    "job": "a job vacancy for one person (salary, qualifications, key responsibilities, post number)",
    "other": "auctions, leases, licences, concessions, insurance, commercial deals",
}
SERVICE_TYPES = {"service_rfp_eoi", "empanelment", "grant_or_csr_call"}
BAD_TYPES = {"goods", "works", "it_software", "manpower_recruitment", "result_or_corrigendum", "job"}     # dropped on KIND (what is bought), never on theme
RESULT_TYPE, AWARD_TYPE, JOB_TYPE = "result_or_corrigendum", "award", "job"
AWARD_TYPES = {AWARD_TYPE}                       # 20 Nov: award for existing work is its own kind (Erase Indifference); never competes for A/B

# critic work_kind vocabulary and its map to types
WORK_KINDS = {"services_people_facing", "services_study", "ngo_selection_or_empanelment", "event_or_media", "goods", "works", "it", "manpower", "other"}
BAD_WORK_KINDS = {"goods", "works", "it", "manpower"}
PEOPLE_KINDS = {"services_people_facing", "ngo_selection_or_empanelment"}
TYPE_TO_WORK_KIND = {"goods": "goods", "works": "works", "it_software": "it", "manpower_recruitment": "manpower"}

assert BAD_TYPES <= set(TYPES) and SERVICE_TYPES <= set(TYPES)
assert BAD_WORK_KINDS <= WORK_KINDS and PEOPLE_KINDS <= WORK_KINDS
assert {TYPE_TO_WORK_KIND[t] for t in TYPE_TO_WORK_KIND} <= BAD_WORK_KINDS


def type_line():
    """The 'type:' line used by FIRST_BRIEF and PAGE_BRIEF."""
    return " | ".join(f"{t} ({d})" if d else t for t, d in TYPES.items())


def type_names():
    return " | ".join(TYPES)


def is_bad_type(t):
    return t in BAD_TYPES


def is_award(t):
    return t in AWARD_TYPES


# ---- Python kind pre-classifier (precedence 4): cheap, deterministic, KIND only, never theme ----
# Round 2 (audit 22 + the operator): job markers are grouped by CONCEPT (one idea counts once). STRONG = only a job ad has it (a salary, one named post / vacancy,
# 'apply with CV'). WEAK = real tenders have it too ('key responsibilities', 'years of experience', 'qualifications', 'reporting to'): never decide alone.
JOB_STRONG = {
    "salary": re.compile(r"(?i)\bsalary\b|\bremuneration\b|\bper month\b|\bCTC\b|\bpay scale\b|\bstipend\b"),
    "single_post": re.compile(r"(?i)\bpost[- ]?(no\.?\s*)?\d|\bvacanc(y|ies)\b|\bposition of\b|\bnumber of posts?\b|\bjob (title|code|id)\b"),
    "cv": re.compile(r"(?i)\b(cv|resume|curriculum vitae|bio[- ]?data)\b"),
}
JOB_WEAK = {
    "responsibilities": re.compile(r"(?i)key responsibilit|job description|roles? and responsibilit"),
    "experience": re.compile(r"(?i)years? of (relevant |professional |work )?experience"),
    "qualifications": re.compile(r"(?i)qualifications?\s*(required|and experience|:)|educational qualification"),
    "reporting": re.compile(r"(?i)\breporting to\b|\breports to\b"),
}
CALL_TITLE = re.compile(r"(?i)\b(tender|rfp|rfq|rfi|eoi|expression of interest|proposals?|bids?|empane?l\w*|request for|quotation|call for)\b")
RESULT_RE = re.compile(r"(?i)\b(winners?|awardees|selected (candidates|organi[sz]ations|ngos))\b|\b(results?)\s+(are\s+)?(announced|declared|out)\b|\bannounc\w*\s+(the\s+)?(winners|results)")
AWARD_RE = re.compile(r"(?i)\b(awards?|prizes?|challenge|competition|nominations?|nominate|recognition)\b")


def job_markers(text):
    """{'strong': [concepts], 'weak': [concepts]} found in a detail page."""
    return dict(strong=[k for k, rx in JOB_STRONG.items() if rx.search(text or "")], weak=[k for k, rx in JOB_WEAK.items() if rx.search(text or "")])


def py_kind(title, text=""):
    """'result' | 'job' (= SUSPECTED job: Gemini must confirm with quotes before anything drops) | 'award' | None.
    Suspected job: a strong marker AND 2+ concepts in all, and the title is not a call (tender/RFP/EOI/proposal/bid/empanelment)."""
    if RESULT_RE.search(title or ""):
        return "result"
    jm = job_markers(text)
    if jm["strong"] and len(jm["strong"]) + len(jm["weak"]) >= 2 and not CALL_TITLE.search(title or ""):
        return "job"
    if AWARD_RE.search(title or "") and not CALL_TITLE.search(title or ""):
        return "award"
    return None
