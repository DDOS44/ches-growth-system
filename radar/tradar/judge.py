"""The three Gemini passes. Gemini labels; Python checks (quotes exist, ids returned, values in the allowed set). Nothing here decides a grade."""
import re

from . import config as C
from . import gemini
from . import facts
from . import kinds
from . import rubric

CHES = facts.prompt_block()             # 20 Nov: generated from config/ches_facts.json, never typed here

SERVICE_TYPES = kinds.SERVICE_TYPES
ALL_TYPES = set(kinds.TYPES)

FIRST_TAIL = """
YOUR JOB (first pass): you see tender CARDS from public tender websites (title, tags, state, closing date, value). For EACH card give labels from the fixed lists.
You see only a title and tags, so you classify WHAT IS BEING BOUGHT. You never decide that CHES cannot apply: a later step reads the real notice.
LABELS (pick exactly one per field)
 type: """ + kinds.type_line() + """
   - goods = the main thing bought is physical items (supply, purchase, printing of material, equipment). works = construction, repair, civil work.
   - manpower_recruitment = supplying staff to sit in the buyer's office (data entry operators, security guards) or recruiting people. A counselling,
     outreach or training SERVICE delivered by an agency's team is service_rfp_eoi, NOT manpower.
   - mixed work (IEC campaign that includes printing; health camps that include medicines): label the MAIN deliverable; people-facing work wins a tie.
 ngo_can_bid: yes = the card itself names NGOs / societies / trusts / voluntary organisations | maybe = silent or unclear (the usual answer) |
   no = ONLY when the card itself says NGOs cannot bid, or it is plainly a commercial sale, lease or auction. Never 'no' for a service just because it sounds commercial.
""" + rubric.vocab_text() + """
 needs_fcra: yes = the buyer is a foreign or foreign-funded body (INGO, foreign government agency) | no | unclear
UNCERTAINTY: when unsure, choose the label that KEEPS the card (maybe, service_rfp_eoi) and say why in reason. Never invent facts that are not on the card.
OUTPUT: ONE JSON object, no markdown fences, exactly one entry per id given, same ids. Example with two cards:
{"results":[{"id":"58558181","type":"service_rfp_eoi","ngo_can_bid":"maybe","theme":"community_health_camp","activity":"camp_screening","needs_fcra":"unclear","reason":"RFI for community health programmes; bidder type not stated"},
 {"id":"58600001","type":"goods","ngo_can_bid":"maybe","theme":"non_social","activity":"other","needs_fcra":"no","reason":"supply of hospital beds"}]}
The theme and activity values in the example are only an illustration: always pick them from the lists above.
You have NO tools: do not try to read, write or run anything. Reply with the JSON object as plain text only.
"""
FIRST_BRIEF = CHES + FIRST_TAIL

CRITIC_TAIL = """
YOUR JOB (second pass, the sceptic): read each tender's FULL notice and extract checkable facts. You GRADE; you never delete. A 'no' only makes the lead a C
with your reason shown to the operator, and it is worth nothing unless you quote the notice.
READING RULES
 1. NOTICE TEXT, when given, is the issuer's own document. It overrides the title and description (an aggregator's summary, often just the first sentence).
 2. Procurement boilerplate is NOT the work ("X has received funds ... intends to apply a part of the proceeds"). If only boilerplate is visible:
    work_kind=other, confidence=low, ches_can_apply=maybe, verdict_reason "only boilerplate visible".
 3. One keyword is not a fit. Judge the buyer and the MAIN purpose: IEC or training as one item among industrial, infrastructure, financial or engineering work
    is main_purpose=non_social.
 4. Missing registrations (GST, FCRA, GeM, MSME), a turnover near-miss, an empanelment CHES lacks, tender size, or 'request for information' wording are
    NOT reasons for 'no'. List them in needs_we_lack instead.
LABELS
 what_it_is: one plain sentence (what work is wanted, where)
 work_kind: services_people_facing (awareness, camps, training, IEC, counselling, outreach) | services_study (survey, evaluation, consultancy, RFI or scoping) | ngo_selection_or_empanelment | event_or_media | goods | works | it | manpower | other
   - manpower = staff placed in the buyer's office under its control (data entry operators, guards, nurses on the buyer's roll).
     A counselling or outreach service run by the agency's own team is services_people_facing. Mixed work: the MAIN deliverable decides; people-facing wins a tie.
 ngo_eligibility: allowed (the text invites NGOs/societies/trusts, or any agency/firm for a service) | excluded (the text EXPLICITLY says NGOs/societies/trusts may not apply) | not_stated
 requirements: up to 8 eligibility conditions copied WORD FOR WORD from the text (turnover, experience, registrations, documents). Empty list if none. Never paraphrase.
 needs_we_lack: from those requirements, the ones CHES does not have (""" + ", ".join(facts.registrations_line()[1]) + """, a turnover or experience level beyond what CHES has, a physical office in a place). Short phrases.
 strongest_objection: the single biggest practical difficulty in max 20 words. Informational only. EMD policy: """ + facts.emd_policy() + """, so do not name a small EMD.
 ches_can_apply: yes | maybe | no. 'no' ONLY IF one of these is true AND you copy the proving sentence into negative_quote:
   (a) the work is plainly goods, works, IT or manpower supply; (b) the text explicitly excludes NGOs / societies / trusts;
   (c) the text limits bidders to a type CHES can never be (Chartered Accountant / CA firms, CAG-empanelled auditors, manufacturers / OEMs, registered works contractors, architects).
   Anything else, including doubt, is maybe.
 negative_quote: when ches_can_apply is no, the sentence from the NOTICE (word for word) that proves it; otherwise "".
 main_purpose: social | non_social
 confidence: high | medium | low (low whenever the notice was not available or is OCR-garbled)
 verdict_reason: max 25 words
OUTPUT: ONE JSON object, no markdown fences, exactly one entry per id given, same order. Example:
{"results":[{"id":"58558181","what_it_is":"Request for information from organisations running community health programmes, several states","work_kind":"services_study","ngo_eligibility":"not_stated","requirements":["Organisations currently implementing community health programs"],"needs_we_lack":[],"strongest_objection":"scoping request, the grant size is decided later","ches_can_apply":"maybe","negative_quote":"","main_purpose":"social","confidence":"medium","verdict_reason":"community health RFI that CHES can answer with its camps record"},
 {"id":"58600002","what_it_is":"Audit of a state society's accounts","work_kind":"services_study","ngo_eligibility":"not_stated","requirements":["Only Chartered Accountant firms empanelled with C&AG are eligible"],"needs_we_lack":["CA firm"],"strongest_objection":"bidders limited to CA firms","ches_can_apply":"no","negative_quote":"Only Chartered Accountant firms empanelled with C&AG are eligible","main_purpose":"non_social","confidence":"high","verdict_reason":"audit work limited to CA firms"}]}
You have NO tools: do not try to read, write or run anything. Reply with the JSON object as plain text only.
"""
WORK_KINDS = kinds.WORK_KINDS
CRITIC_BRIEF = CHES + CRITIC_TAIL

PAGE_TAIL = """
YOUR JOB (notice boards): each block below is a notice-board page of a government body, NGO platform or funder, and the lines on it that are NEW.
List every NOTICE on those lines that CHES could respond to. Use only the lines given; never invent, merge or translate.
WHAT IS A NOTICE: a call, invitation or request for applications, proposals, bids, quotations, expressions of interest, empanelment, or information
(RFP, RFQ, EOI, RFI, 'request for information', 'hiring of agency', 'selection of NGO'). An award, prize or challenge that invites NGOs to apply or be
nominated for work already done is a notice too: type award.
NOT NOTICES (skip): letters, circulars, orders, minutes, results, press notes, fund releases, instructions to officials, menus, calendar links.
LABELS
 type: """ + kinds.type_names() + """ (results / winners announced = result_or_corrigendum; a vacancy for one person = job)
 ngo_can_bid: yes = the line names NGOs/societies/trusts | maybe = silent or unclear (keep it). Only list notices that are yes or maybe.
 date_iso: the DEADLINE as YYYY-MM-DD, or "" if no deadline is shown. Indian dates are day-month-year. TODAY's date is given at the top of the pages:
   a deadline without a year is the next such date on or after today. Never use a publication or posting date as the deadline.
 deadline_shown: the deadline exactly as printed, or "".
 url: the [url] printed after the title, or "".
 quote: 8 to 25 words copied EXACTLY from the lines given, containing the title.
UNCERTAINTY: if unsure whether a line is a notice, LIST it with ngo_can_bid maybe and say why in 'why'; the radar checks it. Never drop a call silently.
OUTPUT: ONE JSON object, no markdown fences. An empty list is valid. Example:
{"results":[{"page_id":"993ba4df","title":"Request for Information (RFI) for Connect Community Health Programs","deadline_shown":"15 Dec. 2026","date_iso":"2026-12-15","url":"https://ngobox.org/full_rfp_eoi_Request-for-Information-(RFI)-for-Connect-Community-Health-Programs-Dimagi-Software-Innovations_19924","type":"service_rfp_eoi","ngo_can_bid":"maybe","why":"RFI for organisations running community health programmes","quote":"Request for Information (RFI) for Connect Community Health Programs"}]}
You have NO tools: do not try to read, write or run anything. Reply with the JSON object as plain text only.
"""
PAGE_BRIEF = CHES + PAGE_TAIL


AWARD_WORDS = re.compile(r"(?i)\b(award|prize|challenge|competition|nominat|grant)")
CALL_WORDS = re.compile(r"(?i)\b(invit|eoi|expression of interest|rfp|rfq|rfe|rfi|request for (information|proposals?|quotations?|applications?|expressions?)|tender|bids?|quotation|proposals?|"
                        r"applications?|empanel|apply|call for|hiring of|engagement of|selection of|consultan)")   # round 2: 'RFI' / 'Request for Information' (Dimagi, NGOBOX 19924, lost 13 Nov)


def today_line():
    import datetime as _dt
    return f"TODAY is {_dt.date.today().isoformat()} ({_dt.date.today().strftime('%A %d %B %Y')})."


def _norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def _lv(call, level):
    """Round 6: the model level goes to the real `gemini.call` only; injected test fakes keep their old signature."""
    return {"level": level} if call is gemini.call else {}


def first_pass(cards, log=print, call=None, batch=None):
    """Label cards in batches. Returns (labels {id: label}, quota_hit). Unlabelled cards are simply absent: the caller keeps them pending."""
    call = call or gemini.call
    labels, quota = {}, False
    size = batch or C.CARD_BATCH
    for i in range(0, len(cards), size):
        batch = cards[i:i + size]
        body = "\n".join(f"id: {c['id']}\n  title: {c['title'][:300]}\n  tags: {', '.join(c.get('tags', []))[:80]} | state: {c.get('state', '')} | closes: {c.get('closes', '')} | value: {c.get('value', '')}" for c in batch)
        try:
            res = call(FIRST_BRIEF + "\n" + today_line() + "\n=== CARDS ===\n" + body + "\n=== END ===\n", "results", log=log, **_lv(call, "first_pass"))
        except gemini.QuotaExhausted as e:
            log(f"[first pass] {e}")
            quota = True
            break
        if not res:
            continue
        ids = {str(c["id"]) for c in batch}
        for x in res:
            try:                                           # round 2 (audit 26): one malformed item stays pending, never fails the day
                if isinstance(x, dict) and str(x.get("id")) in ids and x.get("type") in ALL_TYPES and x.get("ngo_can_bid") in ("yes", "maybe", "no"):
                    if x.get("theme") in rubric.THEMES and x.get("activity") in rubric.ACTIVITIES:
                        x["ches_fit"] = rubric.fit(x["theme"], x["activity"])        # computed by Python from the table, never by Gemini
                        x["fit_basis"] = f"{x['theme']} + {x['activity']}"
                    else:                                  # round 2 (audit 33/36): a theme outside the vocabulary no longer leaves the card pending forever
                        x["ches_fit"] = 1
                        x["fit_basis"] = f"theme/activity outside the vocabulary ({str(x.get('theme'))[:30]} / {str(x.get('activity'))[:30]}): fit 1 by rule, never dropped"
                    labels[str(x["id"])] = x
            except Exception:  # noqa: BLE001
                continue
    return labels, quota


BAD_TYPES = kinds.BAD_TYPES


def is_candidate(label):
    """20 Nov (the operator): drops on KIND only. Any type not in kinds.BAD_TYPES, where NGOs are not excluded, is a candidate.
    Theme (ches_fit) never drops: fit 0 becomes a theme-weak C later (rules.grade)."""
    if label["type"] in BAD_TYPES:
        return False
    if label["type"] in SERVICE_TYPES or kinds.is_award(label["type"]):
        return True              # round 2 (audit 3/33): a title-only 'ngo no' never drops a service call (324 such cards were lost); the notice decides
    return label["ngo_can_bid"] in ("yes", "maybe")


def full_notice(L):
    """Round 2: the FULL stored notice (data/docs/<id>.txt), not the 5,000-character preview kept in state."""
    from .notice_doc import full_text
    return full_text(L)


def _block(L, today=None):
    import datetime as _dt
    from .rules import days_left
    full = full_notice(L)
    cap = C.CRITIC_NOTICE_MAX_CHARS
    note = "" if len(full) <= cap else f" [notice is {len(full):,} characters; the first {cap:,} are shown]"
    dl = days_left(L.get("closing"), today or _dt.date.today())     # round 2 (audit 32): days left computed here, never 'None days left'
    return (f"id: {L['id']}\n  title: {L.get('title') or ''}\n  authority: {L.get('authority') or 'not shown'} | issuer type: {L.get('issuer_type', '')}\n  location: {L.get('location', '')} | mode: {L.get('mode') or 'n/a'}\n"
            f"  value: {L.get('value_text') or 'n/a'} | EMD: {L.get('emd') or 'n/a'} | document fee: {L.get('doc_fee') or 'n/a'} | closes: {L.get('closing') or 'not stated'}"
            + (f" ({dl} days left)" if dl is not None else "") + f"\n  description: {L.get('description', '')}"
            + (f"\n  NOTICE TEXT (issuer's own document, read by {L.get('notice_how')}; OCR may have small errors){note}:\n{full[:cap]}" if full else
               f"\n  NOTICE TEXT: not available ({L.get('notice_error') or 'not read'}). Decide from the summary only and keep confidence low if it looks like boilerplate."))


def _critic_batches(leads):
    """Round 2: fewer tenders per call instead of cutting the notice. A batch closes at C.CRITIC_BATCH leads or C.CRITIC_BATCH_CHARS of prompt."""
    batch, size = [], 0
    for L in leads:
        n = min(len(full_notice(L)), C.CRITIC_NOTICE_MAX_CHARS) + 2000
        if batch and (len(batch) >= C.CRITIC_BATCH or size + n > C.CRITIC_BATCH_CHARS):
            yield batch
            batch, size = [], 0
        batch.append(L)
        size += n
    if batch:
        yield batch


def critic_level(batch):
    """medium normally; high when the batch's notice text is long (long RFPs, guideline documents): the operator 25 Nov, 'don't always use it on high'."""
    n = sum(min(len(full_notice(L)), C.CRITIC_NOTICE_MAX_CHARS) for L in batch)
    return "critic_long" if n > C.CRITIC_HIGH_CHARS else "critic"


def critic_pass(leads, log=print, call=None):
    """Second, sceptical pass. Returns (verdicts {id: verdict}, quota_hit). It reads the full notice; it grades, it never deletes (rules.grade)."""
    call = call or gemini.call
    out, quota = {}, False
    for batch in _critic_batches(leads):
        try:
            res = call(CRITIC_BRIEF + "\n" + today_line() + "\n=== TENDERS ===\n" + "\n".join(_block(L) for L in batch) + "\n=== END ===\n", "results", log=log,
                       **_lv(call, critic_level(batch)))
        except gemini.QuotaExhausted as e:
            log(f"[critic] {e}")
            quota = True
            break
        if not res:
            continue
        ids = {str(L["id"]) for L in batch}
        for x in res:
            try:                                           # round 2 (audit 26): a malformed item leaves that lead pending, never fails the day
                if not (isinstance(x, dict) and str(x.get("id")) in ids and x.get("work_kind") in WORK_KINDS and x.get("ches_can_apply") in ("yes", "maybe", "no")
                        and x.get("ngo_eligibility") in ("allowed", "excluded", "not_stated")):
                    continue
                L = next(L for L in batch if str(L["id"]) == str(x["id"]))
                hay = _norm(full_notice(L) + " " + (L.get("description") or "") + " " + (L.get("title") or ""))
                x["requirements"] = [q for q in (x.get("requirements") or []) if isinstance(q, str) and len(q) > 8 and _norm(q) in hay][:8]
                x["needs_we_lack"] = [q for q in (x.get("needs_we_lack") or []) if isinstance(q, str)][:5]
                nq = x.get("negative_quote") if isinstance(x.get("negative_quote"), str) else ""
                x["negative_quote"] = nq if nq and _norm(nq) in hay else ""          # a negative judgement must quote the notice word for word
                if x.get("main_purpose") not in ("social", "non_social"):
                    x["main_purpose"] = "unknown"
                if x.get("confidence") not in ("high", "medium", "low"):
                    x["confidence"] = "low"
                for k in ("strongest_objection", "verdict_reason", "what_it_is"):
                    x[k] = x.get(k) if isinstance(x.get(k), str) else ""
                out[str(x["id"])] = x
            except Exception:  # noqa: BLE001
                continue
    return out, quota


def _chunks(blocks, size):
    """Round 2 (audit 4): every new line is judged. A block with more than `size` lines becomes several sub-blocks (same page_id, part k of n)."""
    out = []
    for b in blocks:
        ls = b["lines"] or []
        n = max(1, -(-len(ls) // size))
        for k in range(n):
            out.append(dict(b, lines=ls[k * size:(k + 1) * size], part=f"{k + 1}/{n}"))
    return out


def _drop_reason(x, hay, q, t, call_ok):
    if hay is None:
        return "page_id not in this batch"
    if x.get("ngo_can_bid") not in ("yes", "maybe"):
        return f"ngo_can_bid={x.get('ngo_can_bid')!r}"
    if x.get("type") not in ALL_TYPES:
        return f"type {x.get('type')!r} not in vocabulary"
    if len(q) < 20:
        return "quote shorter than 20 characters"
    if q not in hay:
        return "quote not found word for word in the new lines"
    if t[:40] not in hay:
        return "title not found word for word in the new lines"
    if not call_ok:
        return "no call word (invite/EOI/RFP/RFI/tender/bid/proposal/apply/hiring/selection) in title or quote"
    return ""


def page_pass(blocks, log=print, call=None, per_call=6, chunk=None):
    """blocks = [{"page_id","name","url","lines":[...]}]. Returns (kept notices, dropped records, quota_hit, judged_page_ids).
    Round 2: dropped is a LIST of {page_id, title, quote, reason} (written to st['dropped'] by the caller, never silent).
    Every line is judged: blocks are cut into chunks of C.PAGE_CHUNK_LINES (no 60-line cap). A page is 'judged' only when Gemini answered
    for EVERY chunk of it (an empty answer counts); a page with an unanswered chunk keeps its old baseline and is re-diffed next run."""
    call = call or gemini.call
    size = chunk or C.PAGE_CHUNK_LINES
    kept, dropped, quota = [], [], False
    subs = _chunks(blocks, size)
    need = {}
    for s in subs:
        need[s["page_id"]] = need.get(s["page_id"], 0) + 1
    answered = {}
    for i in range(0, len(subs), per_call):
        batch = subs[i:i + per_call]
        body = "\n".join(f"### page_id: {b['page_id']} (part {b['part']})\nSOURCE: {b['name']}\nPAGE URL: {b['url']}\nNEW LINES:\n" + "\n".join(b["lines"]) for b in batch)
        try:
            res = call(PAGE_BRIEF + "\n" + today_line() + "\n=== PAGES ===\n" + body + "\n=== END ===\n", "results", log=log, **_lv(call, "page_pass"))
        except gemini.QuotaExhausted as e:
            log(f"[page pass] {e}")
            quota = True
            break
        if res is None:
            continue
        for b in batch:
            answered[b["page_id"]] = answered.get(b["page_id"], 0) + 1
        by, lines_of = {}, {}
        for b in batch:
            by[b["page_id"]] = (by.get(b["page_id"], "") + " " + _norm(" ".join(b["lines"]))).strip()
            lines_of.setdefault(b["page_id"], []).extend(b["lines"])
        for x in res:
            try:                                            # round 2 (audit 26): one malformed item is skipped and recorded, never fails the day
                if not isinstance(x, dict):
                    dropped.append(dict(page_id="", title=str(x)[:120], quote="", reason="malformed answer item (not an object)"))
                    continue
                x["title"] = x.get("title") if isinstance(x.get("title"), str) else ""
                x["quote"] = x.get("quote") if isinstance(x.get("quote"), str) else ""
                pid = str(x.get("page_id"))
                hay = by.get(pid)
                q, t = _norm(x.get("quote")), _norm(x.get("title"))
                pk = kinds.py_kind(x["title"])
                if pk == "result":
                    x["type"] = kinds.RESULT_TYPE                  # 20 Nov: 'winners announced' is never an award call
                elif pk == "award" and x.get("type") in kinds.SERVICE_TYPES | {"other"}:
                    x["type"] = kinds.AWARD_TYPE
                words = x["title"] + " " + x["quote"]
                call_ok = CALL_WORDS.search(words) or (kinds.is_award(x.get("type")) and AWARD_WORDS.search(words))
                why = _drop_reason(x, hay, q, t, call_ok)
                if why:
                    dropped.append(dict(page_id=pid, title=x["title"][:200], quote=x["quote"][:200], type=x.get("type"), reason=why))
                    continue
                realign(x, lines_of[pid])
                x["date_iso"] = valid_iso(x.get("date_iso"))
                kept.append(x)
            except Exception as e:  # noqa: BLE001
                dropped.append(dict(page_id=str((x or {}).get("page_id", "")) if isinstance(x, dict) else "", title="", quote="", reason=f"malformed answer item ({e.__class__.__name__})"))
    judged = {pid for pid, n in need.items() if answered.get(pid, 0) >= n}
    return kept, dropped, quota, judged


def valid_iso(s):
    """Round 2 (audit 8): a page-pass date must be a real YYYY-MM-DD, else it is blanked (the lead is kept with 'no deadline found')."""
    import datetime as _dt
    try:
        return _dt.date.fromisoformat(str(s or "").strip()).isoformat()
    except ValueError:
        return ""


URL_IN = re.compile(r"\[(https?://[^\]\s]+)\]")
DEADLINE_WORD = re.compile(r"(?i)last date|closing|deadline|\bdue\b|apply by|submi\w* by|on or before|\buntil\b|\btill\b")


def realign(x, lines, after=4):
    """20 Nov (C16/G12-G13): a url or deadline only belongs to a notice if it sits on the title line or the next `after` lines.
    Gemini once gave a DevNet EOI the url and date of the NEXT block (a job ad). Fix them from the title's own block, or blank them."""
    import datetime as _dt
    tt = _norm(x.get("title"))[:40]
    idx = next((i for i, l in enumerate(lines) if tt and tt in _norm(l)), None)
    if idx is None:
        return x
    block = "\n".join(lines[idx: idx + after + 1])
    urls = URL_IN.findall(block)
    if x.get("url") and x["url"] not in block:
        x["url_moved_from"], x["url"] = x["url"], (urls[0] if urls else "")
    elif not x.get("url") and urls:
        x["url"] = urls[0]
    from .eligibility import parse_dates
    blines = lines[idx: idx + after + 1]
    dl_lines = [l for l in blines if DEADLINE_WORD.search(l)]            # round 2 (audit 7): the deadline line wins over a publication date
    block_iso = ""
    for cand in dl_lines + blines:
        ds = parse_dates(cand)
        if ds:
            block_iso = ds[0]
            break
    if x.get("date_iso") and x["date_iso"] != block_iso and (x.get("deadline_shown") or "") not in block:
        x["date_moved_from"], x["date_iso"] = x["date_iso"], block_iso
    elif not x.get("date_iso") and block_iso:
        x["date_iso"] = block_iso
    return x


def build_briefs(path=None):
    """All three briefs rebuilt from a facts file (used by the facts-propagation test G18)."""
    head = facts.prompt_block(path)
    lacks = ", ".join(facts.registrations_line(path)[1])
    critic = CRITIC_TAIL.replace(", ".join(facts.registrations_line()[1]) + ", a turnover", lacks + ", a turnover")   # gap list rebuilt from this facts file
    return dict(first=head + FIRST_TAIL, critic=head + critic, page=head + PAGE_TAIL)


JOB_TAIL = """
YOUR JOB: decide whether ONE web page is a JOB ADVERTISEMENT for an individual (a vacancy one person applies to), or a call for ORGANISATIONS
(tender, RFP, EOI, empanelment, grant, partnership) that CHES, a registered society, could apply to.
LABELS
 is_job: yes = the page invites INDIVIDUALS to apply for a post | no = it invites organisations, or it is anything else | unsure = you cannot tell
PROOF RULE (strict)
 If is_job is yes you MUST copy 1 to 3 lines WORD FOR WORD from the page that prove it, such as: a salary or monthly pay for a person; one named post
 ('Position: Programme Officer', 'No. of posts: 1'); 'send your CV / resume'. 'Key responsibilities', 'qualifications' and 'years of experience'
 also appear in real tenders (team requirements), so they NEVER prove a job ad on their own. If you cannot quote such a line, answer unsure.
 Uncertainty means unsure (the page is kept), never yes.
OUTPUT: ONE JSON object, no markdown, exactly this shape:
{"results":[{"is_job":"yes","quotes":["Salary: Rs 15,000 per month","Apply with your updated CV to hr@ngo.org"],"reason":"one post for an individual, salary stated"}]}
Another valid example: {"results":[{"is_job":"no","quotes":[],"reason":"EOI inviting NGOs to act as district implementing agencies"}]}
You have NO tools. Reply with the JSON object as plain text only.
"""


def confirm_job(L, page_text, log=print, call=None):
    """Round 2 (the operator): a suspected DevNet job ad is dropped only when Gemini says yes AND quotes lines that exist on the page word for word.
    Returns {is_job: yes|no|unsure, quotes: [verified quotes], reason}. Any failure = unsure (kept)."""
    call = call or gemini.call
    body = f"TITLE: {L.get('title', '')}\nURL: {L.get('url', '')}\nPAGE TEXT:\n{page_text[:20000]}"
    try:
        res = call(JOB_TAIL + "\n=== PAGE ===\n" + body + "\n=== END ===\n", "results", log=log, **_lv(call, "job_confirm"))
    except gemini.QuotaExhausted:
        return dict(is_job="unsure", quotes=[], reason="quota")
    try:
        x = (res or [None])[0]
        if not isinstance(x, dict) or x.get("is_job") not in ("yes", "no", "unsure"):
            return dict(is_job="unsure", quotes=[], reason="no valid answer")
        hay = _norm(page_text)
        qs = [q for q in (x.get("quotes") or []) if isinstance(q, str) and len(q.strip()) >= 8 and _norm(q) in hay]
        if x["is_job"] == "yes" and not qs:
            return dict(is_job="unsure", quotes=[], reason="said yes but quoted nothing found on the page")
        return dict(is_job=x["is_job"], quotes=qs, reason=str(x.get("reason") or "")[:160])
    except Exception:  # noqa: BLE001
        return dict(is_job="unsure", quotes=[], reason="malformed answer")
