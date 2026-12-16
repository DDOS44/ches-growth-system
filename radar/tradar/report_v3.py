"""Round 7 item 5 (2 Dec 2026): the reader's report, for the person who APPLIES (the operator rejected the maintainer-style v2).

WhatsApp (fixed shape every day, WhatsApp bold, a blank line between sections, every section always present):
    *CHES Radar · Wed 2 Dec*
    *Apply this week (N)*          max 3 lines: short title · place · closes <date>   (real CHES work, 1 to 7 days left)
    *Closing today (too late unless ready)* N      counted only
    *New, worth a look (N)*        max 3 lines, or 'None today'
    *Companies and schemes*        max 3 lines, or 'No new funding window this week'
    *Radar:* ONE health line       full detail goes to data/runs/<date>/health.txt (for the maintainer), never to the reader
    Full report in the PDF below
No internal counts, no A/B/C, no 'Shoot'/'List', no cut-off words.

PDF (one A4 page, same section order): a CARD for every Apply / Worth-a-look item (full title, issuer, place, closing date and days left, EMD, why it fits CHES,
what is missing quoted from the notice, link); stretch tenders as a compact table; companies and schemes only changes and upcoming windows; one footer line of health.
The v2 report (report_short) is untouched and stays the default until the operator approves a sample (C.REPORT_V3)."""
import html
import os
import re

from . import config as C
from . import render as R
from . import report_short as RS
from . import rules

E = html.escape
MAX_ITEMS = 3
TITLE_CHARS = 80
LEAD_IN = re.compile(r"(?i)^\s*(?:tender\s*(?:no\.?|id)?\s*[:\-]?\s*\S*\s*[-–:]\s*|tender\s+for\s+|rfp\s*[-–:]\s*|eoi\s*[-–:]\s*|request\s+for\s+proposals?\s*(?:\(rfp\))?\s*(?:for|[-–:])\s*|"
                     r"expression\s+of\s+interest\s*(?:\(eoi\))?\s*(?:for|[-–:])\s*|(?:selection|engagement|appointment|hiring|empanelment)\s+of\s+(?:an?\s+|the\s+)?(?:agency|agencies|ngo|ngos|firm|consultant)\s+(?:for\s+)?)+")


DANGLING = {"on", "of", "the", "to", "and", "for", "in", "a", "an", "at", "by", "with", "under", "from", "or", "as", "through", "into", "public"}


def short_title(L, n=TITLE_CHARS, titles=None):
    """The model's plain title for this lead when it passed the fact check (`titles` = {lead_key: title}); otherwise plain code: the clause before the first strong
    break, cut only at a word boundary. Leading procurement boilerplate is dropped."""
    if titles:
        t = titles.get(rules.lead_key(L))
        if t:
            return t
    t = re.sub(r"\s+", " ", str(L.get("what") or L.get("title") or "")).strip()
    t = LEAD_IN.sub("", t).strip(" -–:,.") or t
    t = t[:1].upper() + t[1:]
    if len(t) <= n:
        return t
    for rx in (r"\s+[-\u2013:;]\s+", r",\s+(?=\S)", r"\s+(?:under|in|for|at|across|by|with|including|of)\s+"):          # prefer ending at a clause break before the limit
        m = [x for x in re.finditer(rx, t[:n + 1]) if x.start() >= 28]
        if m:
            return t[:m[-1].start()].rstrip(" ,;:-\u2013(")
    cut = t[:n + 1]
    cut = cut[:cut.rfind(" ")] if " " in cut[:n + 1] and cut[n] != " " else cut[:n]
    cut = cut.rstrip(" ,;:-–(")
    while True:                                                    # never end on a dangling word ("... schemes on public…")
        w = re.sub(r"^.*\s", "", cut)
        if len(cut) > 28 and w.lower() in DANGLING:
            cut = cut[:len(cut) - len(w)].rstrip(" ,;:-–(")
        else:
            break
    return cut + "…"


_JUNK_PLACE = re.compile(r"(?i)\b(?:tender|overview|more|bidder|click|details?|notice|department|corporation|limited|portal|e-?tender)\b")
_DIST = re.compile(r"(?i:\b(?:in|at|of|for|under)\s+(?:the\s+)?(?:district|dist\.?|block|tehsil|city)\s+(?:of\s+)?)([A-Z][A-Za-z]{2,}(?:\s+[A-Z][A-Za-z]{2,})?)")
_DIST_STOP = {"works", "work", "hospital", "tender", "for", "and", "the", "under", "department", "rajasthan", "scheme", "project", "program", "programme"}
_NOTICE_LOC = re.compile(r"(?im)^[ \t>*-]*(?:locations?|place of work|place of execution|work location)\s*[:\u2013-]\s*([^\n|]{3,90})")


def _clean_parts(loc, take=2):
    parts, seen = [], set()
    for p in (x.strip(" .;:-\u2013") for x in str(loc or "").replace("\u2192", ",").split(",")):
        if p and p.lower() not in seen and p.lower() not in ("none", "india", "national", "central"):
            seen.add(p.lower()); parts.append(p)
    return parts


def _fit(parts, take=2):
    out = ", ".join(x if not x.islower() else x.title() for x in parts[:take])
    return out if out and len(out) <= 45 and "/" not in out and not _JUNK_PLACE.search(out) else ""


def _district(L):
    for fld in ("description", "title", "what"):
        m = _DIST.search(str(L.get(fld) or ""))
        if m:
            words = m.group(1).split()
            if len(words) == 2 and words[1].lower() in _DIST_STOP:
                words = words[:1]
            if words[0].lower() not in _DIST_STOP:
                return " ".join(words)
    return ""


def _notice_place(L):
    m = _NOTICE_LOC.search(str(L.get("notice_text") or ""))
    if not m:
        return ""
    raw = re.sub(r"\s+(?:Reference|Tender|Deadline|Closing|Budget|Issued|Published|Category|Apply by|Relevant)\b.*$", "", m.group(1))
    parts = _clean_parts(raw)
    if not parts and re.search(r"(?i)\bindia\b|nationwide|pan[- ]india", raw):
        return "All India"                                                   # the notice itself says the work is not tied to one place
    return _fit(parts, 3) or _fit(parts[:1] + parts[-1:], 2)


def place(L):
    """Where the work is. Order (round 11 item 3, 3 Dec 2026): the lead's own location; the notice's own 'Location:' line; the district named in the description + the state hint;
    the state hint alone. 'place not stated' only when none of them says anything (the Deeg printing tender and the Cluster Library RFP both said it, in their own text)."""
    out = _fit(_clean_parts(L.get("location")))
    if out:
        return out
    out = _notice_place(L)
    if out:
        return out
    sh = _clean_parts(L.get("state_hint"))
    dist = _district(L)
    if dist:
        state = sh[-1] if sh else ""
        if state and state.lower() != dist.lower():
            return f"{dist}, {state}"[:45]
        return dist
    return _fit(sh) or "place not stated"


def dl(L, today):
    return rules.days_left(L.get("closing"), today)


def closes(L, today):
    d = dl(L, today)
    if d is None:
        return "closes date not found"
    return "closes " + R.fdate(L["closing"])


def readable(L):
    """A title the reader can act on: not an ID, not a one-letter stub, not 'Tender Notice at X'."""
    t = re.sub(r"\s+", " ", str(L.get("what") or L.get("title") or "")).strip()
    if len(t) < 14 or len(t.split()) < 3 or rules.ID_TITLE.match(t) or re.match(r"(?i)^tender (?:notice|id)\b", t) and len(t) < 40:
        return False
    return True


def is_real(L):
    """Real CHES work: graded A or B (shoot-the-shot and get-on-list leads are A/B/C with a flag), not engineering/goods/IT work, not foreign, not dismissed, not a plain FAIL."""
    return (L.get("prio") in ("A", "B") or bool(L.get("shoot")) or bool(L.get("open_empanelment"))) and L.get("prio") in ("A", "B", "C") \
        and not L.get("not_ches_work") and not rules.not_ches_work(L) and not L.get("foreign") and not L.get("dismissed") and not L.get("empanelment_not_ches")


def notice_read(L):
    """True only when the issuer's own notice was read (not a garbled scan) AND eligibility was actually checked against it. Round 8: only such a lead may be 'Apply this week'."""
    how = str(L.get("notice_how") or "")
    if not how or ("GARBLED" in how and "garbled part" not in how):
        return False
    if (L.get("elig") or {}).get("confirm"):                                 # round 11: a registered-contractor clause: Check the notice first, never Apply on a guess
        return False
    if L.get("notice_wrapper_only"):                                         # round 10: only the portal's summary page / a price sheet could be read; no notice document gave text
        return False
    if (L.get("vision") or {}).get("status") == "read_no_eligibility":      # round 9: the scan was read but it is only an advertisement; the terms are in documents the radar could not see
        return False
    return (L.get("elig") or {}).get("status", L.get("eligibility")) not in (None, "", "not_evaluated")


def sections(x):
    """dict(apply, today_n, today, new, stretch). `open_leads` = every open lead in the ledger (run.py); A/B/shoot/get_on_list are today's NEW leads."""
    today = x["date"]
    seen, apply, check, todays = set(), [], [], []
    for L in x.get("open_leads") or []:
        k = rules.lead_key(L)
        if k in seen or not is_real(L):
            continue
        d = dl(L, today)
        if d is None:
            continue
        seen.add(k)
        if d == 0:
            todays.append(L)
        elif 1 <= d <= 7:
            (apply if notice_read(L) else check).append(L)
    for lst in (apply, check):
        lst.sort(key=lambda L: (L.get("closing") or "9999", 0 if L.get("prio") == "A" else 1))
    new, in_apply = [], {rules.lead_key(L) for L in apply} | {rules.lead_key(L) for L in check} | {rules.lead_key(L) for L in todays}
    for key in ("A", "B", "shoot", "get_on_list"):
        for L in x.get(key) or []:
            k = rules.lead_key(L)
            if k in in_apply or k in {rules.lead_key(n) for n in new} or not is_real(L):
                continue
            d = dl(L, today)
            if d is not None and d < 1:
                continue
            new.append(L)
    new.sort(key=lambda L: (L.get("closing") or "9999"))
    stretch = [L for L in (x.get("C") or []) if readable(L) and not L.get("not_ches_work") and not rules.not_ches_work(L) and not L.get("foreign") and (dl(L, today) is None or dl(L, today) >= 1)]
    stretch.sort(key=lambda L: (L.get("closing") or "9999"))
    return dict(apply=apply, check=check, today=todays, today_n=len(todays), new=new, stretch=stretch)


def funding_lines(x):
    """Company routes changed + scheme windows: only changes and upcoming windows. Empty list = nothing new."""
    out = []
    for a in x.get("company_changes") or []:
        out.append(f"{str(a['name']).split(' (')[0][:34]}: CSR page changed" + (" (we already applied)" if a.get("ches_state") == "applied" else ""))
    sc = x.get("schemes") or {}
    for it in sc.get("new") or []:
        out.append(f"{str(it.get('title') or it.get('name'))[:36]}: scheme changed" + (f" · window {str(it.get('window'))[:30]}" if it.get("window") else ""))
    if sc.get("next_window"):
        out.append("Next window: " + str(sc["next_window"])[:70])
    for it in (x.get("discovery") or {}).get("new") or []:
        out.append(f"New found: {str(it.get('title') or it.get('name'))[:60]}")
    return out


def radar_line(x):
    """ONE line, no counts. 'working' + what the reader needs to know. The detail is in health.txt."""
    bits = []
    note = x.get("eproc_note") or ""
    from . import portals
    pl = portals.lines(x.get("portals"))                                     # round 11: NIC down (maintenance OR timeouts) and SPPP unreachable
    if note and not any("e-proc" in b for b in pl):
        bits.append("govt e-proc portals down across India (not our fault)" if "all India" in note else "some govt e-proc portals down (not our fault)")
    bits += pl
    probs = [p for p in (x.get("problems") or []) if "e-proc" not in p.lower() and "eproc" not in p.lower()]
    if probs:
        bits.append("some sites could not be read (the maintainer has the list)")
    return "working" + "".join(f" · {b}" for b in bits)


def short_text(x):
    today = x["date"]
    s = sections(x)
    ti = x.get("short_titles")
    line = lambda i, r: f"{i}. {short_title(r, titles=ti)} · {place(r)} · {closes(r, today)}"
    L = [f"*CHES Radar · {today.strftime('%a %-d %b')}*", ""]
    L.append(f"*Apply this week ({len(s['apply'])})*")
    L += [line(i, r) for i, r in enumerate(s["apply"][:MAX_ITEMS], 1)] or ["None this week"]
    if len(s["apply"]) > MAX_ITEMS:
        L.append(f"+{len(s['apply']) - MAX_ITEMS} more in the PDF")
    L += ["", f"*Check the notice first ({len(s['check'])})*"]
    L += [line(i, r) for i, r in enumerate(s["check"][:MAX_ITEMS], 1)] or ["None this week"]
    if len(s["check"]) > MAX_ITEMS:
        L.append(f"+{len(s['check']) - MAX_ITEMS} more in the PDF")
    L += ["", f"*Closing today (too late unless ready)* {s['today_n']}", "", f"*New, worth a look ({len(s['new'])})*"]
    L += [line(i, r) for i, r in enumerate(s["new"][:MAX_ITEMS], 1)] or ["None today"]
    if len(s["new"]) > MAX_ITEMS:
        L.append(f"+{len(s['new']) - MAX_ITEMS} more in the PDF")
    f = funding_lines(x)
    L += ["", "*Companies and schemes*"]
    L += [f"{i}. {t}" for i, t in enumerate(f[:MAX_ITEMS], 1)] or ["No new funding window this week"]
    L += ["", f"*Radar:* {radar_line(x)}", "", "Full report in the PDF below"]
    return "\n".join(L)


# ------------------------------------------------------------------ plain titles (one Hydrogen-low call per run)
TITLE_BRIEF = """You rewrite tender titles for a busy NGO founder reading WhatsApp. For each item give a SHORT PLAIN TITLE of at most 7 words that says what the work is and for whom or which scheme, like
"IEC campaign, SBM-G" or "RPL skill training, construction workers" or "Health screening camps, schools". Rules: do NOT put the place in the title (it is printed next to it); use only facts in the item (names, numbers, schemes);
never add, guess or change a fact; never cut a sentence in the middle; no tender numbers, no 'tender for', no 'selection of agency'.
Return ONLY JSON: {"results": [{"id": "<id>", "title": "<short plain title>"}]}. Items:
"""


def title_ok(title, src):
    """The model's title is used only if it is short, whole, and adds no fact: every number and every capitalised word in it also appears in the source text."""
    t = (title or "").strip()
    if not (8 <= len(t) <= 70) or t.endswith(("…", "...", ",", "-", "–", ":", "(")) or t.count("(") != t.count(")"):
        return False
    low = (src or "").lower()
    for n in re.findall(r"\d+", t):
        if n not in low:
            return False
    for w in re.findall(r"\b[A-Z][a-zA-Z]{3,}\b", t[1:]):
        if w.lower() not in low and w.lower() not in ("india",):
            return False
    return True


def plain_titles(leads, call=None, log=print):
    """{lead_key: plain title}. ONE model call for all leads; any title that fails `title_ok` (or a failed call) falls back to plain code at render time. Never raises."""
    out, items = {}, []
    for L in leads:
        k = rules.lead_key(L)
        if k in out or any(i[0] == k for i in items):
            continue
        items.append((k, f"{L.get('what') or L.get('title') or ''} | place: {place(L)} | issuer: {L.get('authority') or ''}"))
    if not items or call is None:
        return out
    ids = {str(i): it for i, it in enumerate(items)}
    body = "\n".join(f"id: {i} | {txt[:300]}" for i, (k, txt) in ids.items())
    try:
        res = call(TITLE_BRIEF + body + "\n=== END ===\n", "results", log=log, level="low")
    except Exception as e:  # noqa: BLE001
        log(f"[report] plain titles: model call failed ({e.__class__.__name__}); plain-code titles used")
        return out
    for r in res or []:
        if isinstance(r, dict) and str(r.get("id")) in ids:
            k, txt = ids[str(r["id"])]
            if title_ok(str(r.get("title") or ""), txt):
                out[k] = str(r["title"]).strip()
    log(f"[report] plain titles: {len(out)} of {len(items)} accepted by the fact check")
    return out


# ------------------------------------------------------------------ the maintainer file
def health_txt(x):
    """Everything the reader must not see: every problem line, the summary lines, e-proc and company-route numbers, undelivered files. For the maintainer."""
    out = [f"CHES radar maintainer file · {x['date']} · run {x['now'].strftime('%H:%M') if x.get('now') else ''}", ""]
    out += ["PROBLEMS (%d)" % len(x.get("problems") or [])] + [f" - {p}" for p in (x.get("problems") or [])] or []
    out += ["", "RUN SUMMARY"] + [f" - {p}" for p in (x.get("summary") or [])]
    if x.get("eproc_note"):
        out += ["", "E-PROC", f" - {x['eproc_note']}"]
    from . import portals
    pd = portals.detail(x.get("portals"))
    if pd:
        out += ["", "PORTALS (round 11)"] + [f" - {t}" for t in pd]
    cs = x.get("company_stats") or {}
    if cs:
        out += ["", "COMPANY ROUTES", f" - verified {cs.get('verified', 0)} of {cs.get('total', 0)}; settled with no public route {cs.get('settled', 0)}; check by hand {cs.get('hand', 0)}; last weekly sweep {cs.get('last_sweep', '')}"]
    d = x.get("discovery") or {}
    out += ["", "DISCOVERY", f" - {d.get('status') or d.get('line') or 'n/a'}"] + [f" - {h}" for h in d.get("health") or []]
    from . import gemini
    out += ["", "AI CALLS (data/runs/<date>/calls.jsonl)", f" - {gemini.totals_line()}"]
    if x.get("retry"):
        rt = x["retry"]
        out += ["", "NOTICE READ RETRIES (failed reads tried again daily, max 5 days of the same failure)", f" - tried {rt.get('tried', 0)}, notice read on {rt.get('fixed', 0)}, gave up (5 days same failure) {len(rt.get('gave_up') or [])}"]
        out += [f" - gave up: {t}" for t in (rt.get("gave_up") or [])[:10]]
    if x.get("vision"):
        v = x["vision"]
        out += ["", "IMAGE READING (scanned notices)", f" - read {v.get('read', 0)} (cap {v.get('cap', 0)} a day), skipped over the cap {len(v.get('skipped') or [])}, not garbled / no document {v.get('not_applicable', 0)}"]
        out += [f" - skipped: {t}" for t in (v.get("skipped") or [])[:10]]
    cnt = {k: len(x.get(k) or []) for k in ("A", "B", "C", "shoot", "get_on_list", "closing", "late", "not_ches_work", "awards", "not_eligible")}
    out += ["", "COUNTS (internal)", " - " + " · ".join(f"{k} {v}" for k, v in cnt.items())]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ the PDF
CSS = """
@page{size:A4;margin:8mm 9mm}
*{box-sizing:border-box}
body{font:%(font)spt/1.27 -apple-system,"Helvetica Neue",Arial,sans-serif;color:#1a1d21;margin:0}
h1{font-size:13.5pt;margin:0 0 2mm}
h2{font-size:%(h2)spt;margin:2.8mm 0 1.2mm;padding-bottom:0.5mm;border-bottom:0.35mm solid #1f7a5a;color:#1f7a5a}
.card{border:0.3mm solid #cfd4da;border-left:1.2mm solid #1f7a5a;border-radius:1mm;padding:1.5mm 2.4mm;margin:0 0 1.6mm;page-break-inside:avoid}
.card .t{font-weight:700;font-size:%(font)spt}
.card .m{color:#444;margin:0.3mm 0}
.card .l{margin:0.2mm 0}
.card .miss{color:#8a3b12}
a{color:#1b5fa8;text-decoration:none;word-break:break-all}
table{border-collapse:collapse;width:100%%;font-size:%(small)spt}
td,th{border-bottom:0.25mm solid #dde1e6;padding:0.6mm 1.2mm;text-align:left;vertical-align:top}
th{color:#555;font-weight:600}
.n{color:#555}
.foot{margin-top:2.6mm;color:#666;font-size:%(small)spt;border-top:0.25mm solid #cfd4da;padding-top:1mm}
"""
LEVELS = [dict(font=8.8, cards=3, check=2, more=10, stretch=6, funding=3), dict(font=8.4, cards=3, check=2, more=8, stretch=5, funding=3), dict(font=8.0, cards=2, check=2, more=7, stretch=5, funding=2),
          dict(font=7.6, cards=2, check=1, more=5, stretch=4, funding=2), dict(font=7.2, cards=1, check=1, more=4, stretch=3, funding=2)]


def why_fits(L):
    t = re.sub(r"\s+", " ", str(L.get("fit") or L.get("g_reason") or "")).strip()
    return t if len(t) <= 200 else t[:200].rsplit(" ", 1)[0] + "…"


def missing(L):
    """The eligibility gap, quoted from the notice. Honest when the notice was not read."""
    el = L.get("elig") or {}
    bits = []
    gaps = list(el.get("gaps") or [])
    reasons = list(el.get("reasons") or [])
    quotes = [q for q in (el.get("quotes") or []) if q]
    gaps = [g for g in gaps if g != "GST"]
    reasons = [g for g in reasons if not g.startswith("Asks for GST")]
    if el.get("confirm"):                                                    # round 11: the clause itself, with its quote
        q = (el.get("confirm_quotes") or [""])[0]
        return "; ".join(el["confirm"]) + (f' — “{re.sub(chr(10), " ", str(q))[:160]}”' if q else "")
    if el.get("status") in ("PASS", "UNKNOWN"):                           # round 9: PASS lists criteria that are MET; UNKNOWN's reason is "nothing parsed": neither is "missing"
        reasons, gaps = [], []
    for i, g in enumerate((reasons or gaps)[:2]):
        q = quotes[i] if i < len(quotes) else ""
        bits.append(f"{g}" + (f' — “{re.sub(chr(10), " ", str(q))[:160]}”' if q else ""))
    for n in [n for n in (L.get("needs") or []) if not rules.GST_ONLY.search(str(n))][:2]:     # round 9: GST is a note, never "missing"
        bits.append(str(n)[:160])
    if bits:
        return "; ".join(bits)
    if (L.get("vision") or {}).get("status") == "read_no_eligibility":
        return "The scanned notice is only an advertisement and states no eligibility terms; the terms are in the bid documents: open them before applying."
    if notice_read(L):                                                   # round 9: a lead listed under "Apply this week" never says its notice was unread (a stray download error of one attachment is not that)
        return "No gap found in the notice."
    if L.get("read_note"):                                                  # round 10 item 4: why no second route worked, in plain words
        return "The notice could not be read: " + re.sub(r"\s+", " ", str(L["read_note"])).strip()[:300] + ". Open it before applying."
    if L.get("notice_wrapper_only"):
        return "Only the portal's summary page could be read, not the notice documents themselves: open them before applying."
    if L.get("notice_error") or not (L.get("notice_how") or L.get("notice_text")):
        return "The radar could not read the notice, so eligibility is unchecked: open the notice before applying."
    return "No gap found in the notice."


def gst_note(L):
    """Round 9: the GST line shown as a note under the card, never under 'What is missing'."""
    from . import facts
    el = L.get("elig") or {}
    if facts.GST_NOTE in (el.get("notes") or []) or facts.GST_NOTE in (L.get("risks") or []):
        return facts.GST_NOTE
    return ""


def card(L, today):
    d = dl(L, today)
    left = "date not found" if d is None else ("closes today" if d == 0 else f"{d} day{'s' if d != 1 else ''} left")
    date = R.fdate(L.get("closing")) + (f" {L['closing'][:4]}" if L.get("closing") else "")
    emd = str(L.get("emd_tag") or "").strip() or "EMD not stated"
    issuer = str(L.get("authority") or L.get("source_name") or L.get("source") or "issuer not stated")
    return (f'<div class=card><div class=t>{E(re.sub(chr(10), " ", str(L.get("what") or L.get("title") or "")).strip())}</div>'
            f'<div class=m>{E(issuer[:90])} · {E(place(L))} · closes {E(date)} ({E(left)}) · {E(emd[:70])}</div>'
            f'<div class=l><b>Why it fits CHES:</b> {E(why_fits(L))}</div>'
            f'<div class="l miss"><b>What is missing:</b> {E(missing(L))}</div>'
            + (f'<div class=l><b>Note:</b> {E(gst_note(L))}</div>' if gst_note(L) else '')
            + (f'<div class=l><b>Note:</b> the notice was read through {E(L["read_route"])} (the aggregator page had no document).</div>' if L.get("read_route") and L["read_route"] not in ("own aggregator page", "aggregator page") else '')
            + ('<div class=l><b>Note:</b> read from the scanned notice by AI image reading; every figure was quote-checked against the model\'s own transcription.</div>' if (L.get("vision") or {}).get("status") in ("read", "read_no_eligibility") else '')
            + (f'<div class=l><b>Where:</b> {E(L["open_how"])} (<a href="{E(R.link(L))}">{E(R.link(L)[:60])}</a>)</div></div>' if L.get("open_how") else
               f'<div class=l><a href="{E(R.link(L))}">{E(R.link(L)[:110])}</a></div></div>'))


def more_table(rows, today, cap, label, titles=None):
    """The items past the cards: one compact table (title, place, closes). Every one the WhatsApp text counted as '+N more in the PDF' is here."""
    if not rows:
        return ""
    body = "".join(f"<tr><td>{E(short_title(L, 74, titles))}</td><td>{E(place(L))}</td><td>{E(closes(L, today).replace('closes ', ''))}</td></tr>" for L in rows[:cap])
    tail = f"<div class=n>+{len(rows) - cap} more in the day file.</div>" if len(rows) > cap else ""
    return f"<div class=n style='margin:1mm 0 0.5mm'>{E(label)}</div><table><tr><th>Work</th><th>Place</th><th>Closes</th></tr>{body}</table>{tail}"


def pdf_html(x, level=0):
    lv = LEVELS[min(level, len(LEVELS) - 1)]
    today = x["date"]
    s = sections(x)
    css = CSS % dict(font=lv["font"], h2=lv["font"] + 1.2, small=lv["font"] - 0.8)
    h = [f"<!doctype html><meta charset=utf-8><title>CHES radar {today}</title><style>{css}</style>", f"<h1>CHES Radar · {today.strftime('%A %-d %B %Y')}</h1>"]
    h.append(f"<h2>Apply this week ({len(s['apply'])})</h2>")
    h += [card(L, today) for L in s["apply"][:lv["cards"]]] or ["<div class=n>None this week.</div>"]
    h.append(more_table(s["apply"][lv["cards"]:], today, lv["more"], "Also closing this week:", x.get("short_titles")))
    h.append(f"<h2>Check the notice first ({len(s['check'])})</h2>")
    h.append("<div class=n>The radar could not read these notices (or could not check eligibility against them). Open the notice before you decide.</div>")
    h += [card(L, today) for L in s["check"][:lv["check"]]] or ["<div class=n>None this week.</div>"]
    h.append(more_table(s["check"][lv["check"]:], today, lv["more"], "Also to check:", x.get("short_titles")))
    h.append(f"<h2>Closing today (too late unless ready): {s['today_n']}</h2>")
    h.append("<div class=n>" + (E("; ".join(short_title(L, 48, x.get("short_titles")) for L in s["today"][:5])) if s["today"] else "None.") + "</div>")
    h.append(f"<h2>New, worth a look ({len(s['new'])})</h2>")
    h += [card(L, today) for L in s["new"][:lv["cards"]]] or ["<div class=n>None today.</div>"]
    h.append(more_table(s["new"][lv["cards"]:], today, lv["more"], "Also new:", x.get("short_titles")))
    h.append(f"<h2>Stretch: harder to win, still CHES work ({len(s['stretch'])})</h2>")
    if s["stretch"]:
        rows = "".join(f"<tr><td>{E(short_title(L, 70, x.get("short_titles")))}</td><td>{E(place(L))}</td><td>{E(closes(L, today).replace('closes ', ''))}</td></tr>" for L in s["stretch"][:lv["stretch"]])
        h.append(f"<table><tr><th>Work</th><th>Place</th><th>Closes</th></tr>{rows}</table>")
        if len(s["stretch"]) > lv["stretch"]:
            h.append(f"<div class=n>+{len(s['stretch']) - lv['stretch']} more in the day file.</div>")
    else:
        h.append("<div class=n>None today.</div>")
    f = funding_lines(x)
    h.append("<h2>Companies and schemes</h2>")
    h += [f"<div class=l>{E(t)}</div>" for t in f[:lv["funding"]]] or ["<div class=n>No new funding window this week.</div>"]
    h.append(f"<div class=foot>Radar: {E(radar_line(x))} · prepared {x['now'].strftime('%H:%M') if x.get('now') else ''}. “Fits CHES” is the radar's reading; Raghav Bhaiya confirms registrations and past-experience facts before we apply.</div>")
    return "\n".join(h)


def build_pdf(x, day_dir, runner=None, pages_of=RS.pdf_pages, name="report"):
    html_path = os.path.join(day_dir, f"{name}.html")
    pdf_path = os.path.join(day_dir, f"{name}.pdf")
    last = None
    for lvl in range(len(LEVELS)):
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(pdf_html(x, lvl))
        ok, err = RS.render_pdf(html_path, pdf_path, runner)
        if not ok:
            return None, f"report PDF could not be made ({err.strip()[:120]}); WhatsApp text and day file are fine", lvl
        last = pages_of(pdf_path)
        if last == 1:
            return pdf_path, None, lvl
        if last is None:
            return pdf_path, "report PDF page count unknown (pdfinfo missing?)", lvl
    return pdf_path, f"report PDF is {last} pages at the smallest size (lists are capped; the rest is in the day file)", len(LEVELS) - 1
