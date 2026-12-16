"""Round 6 (S6): discovery steps 8 to 11.

  8.  deep read      open a found page (HTML or PDF, scans through OCR with the garbled check) and follow ONE hop to the
                     documents it points at (the call, the form, the guidelines). Text is stored under data/discovery_pages.
  9.  judge          Hydrogen MEDIUM reads the text and fills a fixed record. Python then checks every quote: a claim whose
                     quote is not verbatim in the text becomes NOT VERIFIED; 'opportunity: yes' needs a verified quote.
  10. store + route  data/opportunities.json. open calls -> 'calls_open' (or 'calls_closed' when the stated date has passed),
                     CSR route / policy of a funder we do not watch -> 'new_company_candidate' (data/company_candidates.json,
                     the seed is never edited), schemes -> 'scheme_candidate' (S7), news -> 'news'.
  11. add_link       `python -m tradar.add_link <url>` and data/inbox_links.txt: a link the operator forwards is read and judged now.

Nothing here logs in, registers, submits or sends. Model calls share the weekly budget with the triage (discovery.run_week)."""
import datetime as dt
import hashlib
import os
import re
import urllib.parse

from . import config as C
from . import csr_companies as CC
from . import discovery as D
from . import gemini
from . import company_watch as CW
from . import state as S

OPP_FILE = os.path.join(C.DATA, "opportunities.json")
CAND_FILE = os.path.join(C.DATA, "company_candidates.json")
INBOX_FILE = os.path.join(C.DATA, "inbox_links.txt")
INBOX_DONE = os.path.join(C.DATA, "inbox_done.txt")
PAGES_DIR = os.path.join(C.DATA, "discovery_pages")

MAX_PAGE_CHARS = 60_000                 # stored per page
JUDGE_CHARS = 14_000                    # shown to the judge per candidate
JUDGE_PER_CALL = 3                      # candidates per judge call
HOP_MAX = 3
HOP_WORDS = re.compile(r"(?i)proposal|application|apply|form|guideline|rfp|eoi|expression|call|csr|policy|scheme|format|faq|how to")
HOP_SKIP = re.compile(r"(?i)login|log-in|signin|sign-in|register|signup|facebook|twitter|linkedin|instagram|youtube|whatsapp|mailto:|javascript:|sitemap|contact|privacy|\.(jpg|png|gif|zip)$")
KINDS = ("open_call", "csr_route", "scheme", "policy", "news", "other")
OPPORTUNITY = ("yes", "no", "unclear")
WHO = ("ngo_allowed", "ngo_not_allowed", "not_stated")
CYCLE = ("open_now", "rolling", "annual", "closed", "not_stated")
QUOTE_FIELDS = ("opportunity", "who_may_apply", "deadline", "how_to_apply")      # "dated" (round 9) is verified separately: it only matters for an undated page


# ------------------------------------------------------------------ the 2026 rule (round 9 item 5, the operator 2 Dec 2026)
# A web find is kept only if the page or document is dated 2026 or later, OR shows a closing / last date after today.
# Dated and older (and no future closing date) = dropped as old. No date at all = goes to the judge, which must quote a 2026+ date or a future deadline, else dropped "old or undated".
# Applies only to web finds: tender sites and portals already drop closed tenders.
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_DATE_PATTERNS = [
    (re.compile(r"(?i)\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]+" + _MON + r"[a-z]*\.?[\s\-/.,']*(\d{4}|\d{2})\b"), "dmy"),
    (re.compile(r"(?i)\b" + _MON + r"[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b"), "mdy"),
    (re.compile(r"(?i)\b" + _MON + r"[a-z]*\.?,?\s+(\d{4})\b"), "my"),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b"), "num"),
    (re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b"), "iso"),
]
_FY = re.compile(r"\b(?:FY|F\.Y\.|financial year|session)?\s*(20\d{2})\s*[-\u2013/]\s*(?:20)?(\d{2})\b", re.I)
_DEADLINE_CTX = re.compile(r"(?i)last\s+date|closing\s+date|date\s+of\s+closing|closes?\b|deadline|due\s+date|submi\w*\s+(?:by|before|on|up\s?to)|on\s+or\s+before|apply\s+(?:by|before)|not\s+later\s+than|till\b|until\b|bid\s+end|end\s+date")


def _yr(y):
    y = int(y)
    return 2000 + y if y < 100 else y


def date_mentions(text):
    """-> [(position, year, month|None, day|None)] for every date written in the text (several layouts), plus financial years as (year, None, None)."""
    out = []
    for rx, kind in _DATE_PATTERNS:
        for m in rx.finditer(text or ""):
            g = m.groups()
            try:
                if kind == "dmy":
                    d, mo, y = int(g[0]), _MONTHS[g[1][:3].lower()], _yr(g[2])
                elif kind == "mdy":
                    mo, d, y = _MONTHS[g[0][:3].lower()], int(g[1]), _yr(g[2])
                elif kind == "my":
                    mo, d, y = _MONTHS[g[0][:3].lower()], None, _yr(g[1])
                elif kind == "num":
                    d, mo, y = int(g[0]), int(g[1]), _yr(g[2])
                    if not (1 <= d <= 31 and 1 <= mo <= 12):
                        continue
                else:
                    y, mo, d = int(g[0]), int(g[1]), int(g[2])
                if 1990 <= y <= 2040:
                    out.append((m.start(), y, mo, d))
            except (KeyError, ValueError):
                continue
    for m in _FY.finditer(text or ""):
        a, b = int(m.group(1)), int(m.group(2))
        if a < 2100 and (a + 1) % 100 == b:            # a real financial year: 2026-27, 2026/27, 2026-2027
            out.append((m.start(), a, None, None))
    return out


def date_status(text, today):
    """-> dict(status keep | undated | drop, why). keep: a date in 2026 or later is written in the text, or a closing date after today. drop: dates are written and the newest is before 2026 with no future closing date. undated: no date at all."""
    t = text or ""
    ms = date_mentions(t)
    if not ms:
        return dict(status="undated", why="no date anywhere in the page or its documents")
    future = None
    for pos, y, mo, d in ms:
        if mo and d and _DEADLINE_CTX.search(t[max(0, pos - 90): pos + 10]):
            try:
                dd = dt.date(y, mo, d)
            except ValueError:
                continue
            if dd > today and (future is None or dd < future):
                future = dd
    if future:
        return dict(status="keep", why=f"closing date {future.isoformat()} is after today")
    newest = max(ms, key=lambda x: (x[1], x[2] or 0, x[3] or 0))
    if newest[1] >= 2026:
        return dict(status="keep", why=f"dated {newest[1]}")
    return dict(status="drop", why=f"old: the newest date in the text is {newest[1]}, no closing date after today")


def dated_ok(rec, text, today):
    """The judge's answer for an UNDATED page: it must quote (verbatim, verified by check_quotes) a phrase showing 2026 or later, or a future deadline. Else False."""
    q = rec.get("dated_quote") or ""
    if not q or not rec.get("dated_verified"):
        return False
    return any(y >= 2026 for _, y, _, _ in date_mentions(q)) or bool(re.search(r"\b20(2[6-9]|3\d)\b", q))


# ------------------------------------------------------------------ 8. deep read
def page_file(canon):
    return os.path.join(PAGES_DIR, hashlib.sha1(canon.encode()).hexdigest()[:14] + ".txt")


def hop_links(text, base_url, limit=HOP_MAX):
    """Up to `limit` links worth one hop: same site or a PDF, with a call / form / guideline word, never login or social. Best first."""
    base_host = D.host_of(base_url)
    seen, cands = {D.canonical(base_url)}, []
    for m in re.finditer(r"([^\n\[\]]{0,80})\[(https?://[^\s\]]+)\]", text):
        label, url = m.group(1).strip(), m.group(2)
        cu = D.canonical(url)
        if not cu or cu in seen or HOP_SKIP.search(url) or HOP_SKIP.search(label):
            continue
        seen.add(cu)
        is_pdf = url.lower().split("?")[0].endswith(".pdf")
        same = D.host_of(url) == base_host
        if not (is_pdf or same) or not HOP_WORDS.search(label + " " + url):
            continue
        cands.append(((2 if is_pdf else 0) + (1 if same else 0) + (1 if HOP_WORDS.search(label) else 0), url))
    cands.sort(key=lambda x: -x[0])
    return [u for _, u in cands[:limit]]


def read_one(url, fetch_all=None, pdf_reader=None):
    """Return dict(text, how, error, garbled). HTML through the notice-board reader (plain, then real Chrome only if needed); PDFs through pdftotext/OCR."""
    is_pdf = urllib.parse.urlparse(url).path.lower().endswith(".pdf")
    src = dict(pid="dr_" + hashlib.sha1(url.encode()).hexdigest()[:10], name=url, url=url, kind="pdf" if is_pdf else "page", company="discovery", chrome=False)
    res = CW.fetch([src], lambda pid: 0, log=lambda *a: None, fetch_all=fetch_all, pdf_reader=pdf_reader)[src["pid"]]
    how = res.get("how", "")
    return dict(text=(res.get("text") or "")[:MAX_PAGE_CHARS], how=how, error=res.get("error", ""), garbled="GARBLED" in how.upper())


def deep_read(entry, fetch_all=None, pdf_reader=None, hops=True):
    """Read the found page and one hop. Returns dict(text, sources [(url, how)], error, garbled). The text carries '=== SOURCE: url ===' headers."""
    first = read_one(entry["url"], fetch_all, pdf_reader)
    parts, srcs = [], []
    garbled = first["garbled"]
    if first["garbled"]:                                   # junk text is never judged: the model would 'read' noise
        return dict(text="", sources=[], error="scanned PDF read as garbage (OCR garbled): open it by hand", garbled=True)
    if first["text"]:
        parts.append(f"=== SOURCE: {entry['url']} ===\n{first['text']}")
        srcs.append((entry["url"], first["how"]))
        if hops and not first["garbled"]:
            for u in hop_links(first["text"], entry["url"]):
                r = read_one(u, fetch_all, pdf_reader)
                if r["garbled"]:
                    garbled = True
                if r["text"] and not r["garbled"]:
                    parts.append(f"=== SOURCE: {u} (one hop from the found page) ===\n{r['text']}")
                    srcs.append((u, r["how"]))
    text = "\n\n".join(parts)
    err = "" if text else (first["error"] or "no text")
    if garbled and not text:
        err = "scanned PDF read as garbage (OCR garbled): open it by hand"
    return dict(text=text, sources=srcs, error=err, garbled=garbled)


def excerpt(text, limit=JUDGE_CHARS):
    """The judge never sees more than `limit` characters: the start of each source plus windows around apply / date / eligibility words."""
    if len(text) <= limit:
        return text
    head = text[: limit // 2]
    wins, used = [], len(head)
    for m in re.finditer(r"(?i)last date|deadline|closing date|apply|eligib|who can|submit|proposal format|invit", text[limit // 2:]):
        s = limit // 2 + max(0, m.start() - 300)
        e = s + 900
        if wins and s < wins[-1][1]:
            continue
        if used + (e - s) > limit:
            break
        wins.append((s, e))
        used += e - s
    return head + "\n[...]\n" + "\n[...]\n".join(text[s:e] for s, e in wins)


# ------------------------------------------------------------------ 9. judge
JUDGE_TAIL = """
YOUR JOB (discovery judge): you see the TEXT of pages found on the web (and documents they link to). For EACH one fill the record below. You decide nothing about whether CHES wins or is eligible:
a later human step does that. You only report what the text says.
FIELDS (exactly as listed)
 opportunity: yes = the text offers NGOs a way to get CSR funding, a grant, an empanelment or a scheme window that is open or recurring | no | unclear
 kind: open_call (call, RFP, EOI, application window) | csr_route (how NGOs apply to a company, PSU or foundation) | scheme (government scheme, mission, grant programme) | policy (CSR policy or guideline) | news | other
 funder: the organisation that gives or runs it, as named in the text, or ""
 what_funded: at most 25 words, from the text
 who_may_apply: ngo_allowed (the text says NGOs, societies, trusts or voluntary organisations may apply) | ngo_not_allowed | not_stated
 geography: states, districts or "pan India" exactly as the text says, or ""
 deadline_text: the closing or last date copied EXACTLY as written in the text, or ""
 cycle: open_now (a window is open now) | rolling (no closing date, always open) | annual (a yearly window) | closed (the text says it is over) | not_stated
 how_to_apply: at most 30 words (form, portal, email, post), from the text
 fit_note: at most 25 words on how CHES's work (health camps, screening, first aid, fire safety training, school health, disability, awareness, skills) could fit, or "none"
 quotes: an object with keys opportunity, who_may_apply, deadline, how_to_apply, dated. Each value is ONE sentence or phrase COPIED CHARACTER FOR CHARACTER from the text (at most 200 characters), or "" when the text does not say it.
   "dated" = the phrase that shows the page or document is from 2026 or later (a date, year or financial year such as 2026-27) or that its closing date is still in the future; "" if the text shows none. Never infer a date.
RULES: every claim needs its quote. A quote you cannot copy exactly means you write "" and the field becomes NOT VERIFIED; never paraphrase inside quotes. Never invent a date, an amount, an
eligibility rule or a contact. If the text is not about funding NGOs, opportunity is "no". If you are unsure, say "unclear".
OUTPUT: ONE JSON object, no markdown fences, exactly one entry per id given, same ids. Example:
{"results":[{"id":"p1","opportunity":"yes","kind":"open_call","funder":"SBI Foundation","what_funded":"integrated rural development projects by NGOs","who_may_apply":"ngo_allowed","geography":"pan India",
 "deadline_text":"23rd October 2026","cycle":"closed","how_to_apply":"email technical and financial proposal to the scheme address","fit_note":"health and education components fit",
 "quotes":{"opportunity":"invite potential grantees with a proven track record","who_may_apply":"registered NGOs","deadline":"23rd October 2026","how_to_apply":"submit via email before the closing deadline","dated":"23rd October 2026"}}]}
You have NO tools: do not try to read, write or run anything. Reply with the JSON object as plain text only.
"""


def judge_brief():
    from . import facts
    return facts.prompt_block() + JUDGE_TAIL


def _norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def check_quotes(rec, text):
    """Python check of the model's quotes against the page text. Returns the record with every unverifiable claim set to NOT VERIFIED."""
    flat = _norm(text)
    q = rec.get("quotes") if isinstance(rec.get("quotes"), dict) else {}
    ok = {}
    for k in QUOTE_FIELDS:
        quote = str(q.get(k) or "").strip()
        ok[k] = bool(quote) and _norm(quote) in flat
    rec["quotes"] = {k: (str(q.get(k)).strip() if ok[k] else "") for k in QUOTE_FIELDS}
    dq = str(q.get("dated") or "").strip()
    rec["dated_verified"] = bool(dq) and _norm(dq) in flat                 # round 9: the quote that shows a 2026+ date or a future deadline must be verbatim in the text
    rec["dated_quote"] = dq if rec["dated_verified"] else ""
    rec["verified"] = ok
    if rec.get("who_may_apply") != "not_stated" and not ok["who_may_apply"]:
        rec["who_may_apply"] = "NOT VERIFIED"
    if rec.get("deadline_text") and not (ok["deadline"] and _norm(rec["deadline_text"]) in flat):
        rec["deadline_text"] = "NOT VERIFIED"
    if rec.get("how_to_apply") and not ok["how_to_apply"]:
        rec["how_to_apply"] = "NOT VERIFIED"
    if rec.get("opportunity") == "yes" and not ok["opportunity"]:
        rec["opportunity"] = "unclear"
        rec["downgraded"] = "opportunity quote not found verbatim in the text"
    return rec


def judge_batch(items, call=None, log=print):
    """items = [dict(id, url, text)]. Returns {id: record} for items the model answered validly. Absent = stays unjudged (not dropped)."""
    call = call or gemini.call
    body = "\n".join(f"=== id: {i['id']} | {i['url']} ===\n{excerpt(i['text'])}\n=== END {i['id']} ===" for i in items)
    res = call(judge_brief() + "\n" + body + "\n", "results", log=log, **({"level": "discovery_judge"} if call is gemini.call else {}))
    by = {i["id"]: i for i in items}
    out = {}
    for x in res or []:
        if not isinstance(x, dict) or str(x.get("id")) not in by:
            continue
        if x.get("opportunity") not in OPPORTUNITY or x.get("kind") not in KINDS:
            continue
        x["who_may_apply"] = x.get("who_may_apply") if x.get("who_may_apply") in WHO else "not_stated"
        x["cycle"] = x.get("cycle") if x.get("cycle") in CYCLE else "not_stated"
        out[str(x["id"])] = check_quotes(x, by[str(x["id"])]["text"])
    return out


# ------------------------------------------------------------------ 10. store + route
def deadline_date(deadline_text):
    return CC.first_deadline({"deadline": deadline_text}) if deadline_text and deadline_text != "NOT VERIFIED" else None


def is_closed(rec, today):
    d = deadline_date(rec.get("deadline_text"))
    return rec.get("cycle") == "closed" or (d is not None and d < today)


def known_company_for(url, funder, companies):
    h = D.host_of(url)
    for c in companies:
        if any(D.host_of(u["url"]) == h for u in c["urls"]):
            return c["id"]
    f = _norm(funder)
    if f and len(f) >= 4:
        for c in companies:
            if f in _norm(c["name"]) or _norm(c["name"].split(" (")[0]) in f:
                return c["id"]
    return ""


def route(rec, url, companies, today):
    """Where a judged page goes. The company seed is never edited: a new funder becomes a candidate for a human to add."""
    if rec.get("opportunity") == "no":
        return "not_an_opportunity"
    if rec.get("opportunity") != "yes":
        return "unclear_check"                               # the model was unsure or its quote did not verify: a human looks, it is not "new found"
    kind = rec.get("kind")
    if kind == "open_call":
        return "calls_closed" if is_closed(rec, today) else "calls_open"
    if kind in ("csr_route", "policy"):
        return "known_company_page" if known_company_for(url, rec.get("funder", ""), companies) else "new_company_candidate"
    if kind == "scheme":
        return "scheme_candidate"
    if kind == "news":
        return "news"
    return "other"


def load_opps(path=None):
    d = S.read_json(path or OPP_FILE, {})
    d.setdefault("items", {})
    return d


def process(registry, today, budget, companies=None, fetch_all=None, pdf_reader=None, call=None, only=None, log=print, opps=None, save_pages=True):
    """Steps 8 to 10 for registry entries with status 'to_read' (or the `only` canon list). Uses at most `budget` model calls.
    Returns (report, opps). Unread or unjudged entries keep their status and are listed; nothing is dropped silently."""
    companies = companies if companies is not None else CC.load()
    opps = opps if opps is not None else load_opps()
    todo = [(k, e) for k, e in registry["urls"].items() if (e.get("status") == "to_read" and (only is None or k in only)) or (only is not None and k in only)]
    todo.sort(key=lambda kv: (0 if kv[1].get("source") == "inbox" else 1, -(kv[1].get("score") or 0), kv[0]))
    read, unread, judged_n, calls, cut, dropped_old = [], [], 0, 0, [], []
    ready = []
    for k, e in todo:
        r = deep_read(e, fetch_all, pdf_reader)
        if not r["text"]:
            e["status"] = "read_failed"
            e["read_error"] = r["error"]
            unread.append(dict(url=e["url"], title=e.get("title", ""), reason=r["error"]))
            continue
        if save_pages:
            os.makedirs(PAGES_DIR, exist_ok=True)
            S.write_text(page_file(k), r["text"])
        e["read_sources"] = r["sources"]
        ds = date_status(r["text"], today) if e.get("source") != "inbox" else dict(status="keep", why="a link the operator forwarded is never dropped by the date rule")
        if ds["status"] == "drop":                                # 2026 rule: dated and old, no future closing date: dropped before it costs a judge call
            e["status"], e["routed"], e["dropped_why"] = "judged", "old_or_undated", ds["why"]
            dropped_old.append(dict(url=e["url"], title=e.get("title", ""), reason=ds["why"]))
            continue
        ready.append(dict(canon=k, id=f"p{len(ready) + 1}", url=e["url"], text=r["text"], undated=(ds["status"] == "undated"), date_why=ds["why"]))
    routed = {}
    for i in range(0, len(ready), JUDGE_PER_CALL):
        chunk = ready[i:i + JUDGE_PER_CALL]
        if calls >= budget:
            cut += [dict(url=c["url"], reason="weekly model-call budget used") for c in chunk]
            continue
        try:
            got = judge_batch(chunk, call=call, log=log)
        except gemini.QuotaExhausted as ex:
            log(f"[discovery read] {ex}")
            cut += [dict(url=c["url"], reason="Hydrogen quota reached") for c in ready[i:]]
            break
        calls += 1
        for c in chunk:
            rec = got.get(c["id"])
            if not rec:
                continue                                         # unanswered: stays to_read, tried again next run
            where = route(rec, c["url"], companies, today)
            if c.get("undated") and not dated_ok(rec, c["text"], today):      # 2026 rule: an undated page must show a 2026+ date or a future deadline in its text
                where = "old_or_undated"
                dropped_old.append(dict(url=c["url"], title=registry["urls"][c["canon"]].get("title", ""), reason="old or undated: the judge found no 2026+ date or future deadline in the text"))
            item = dict(rec, url=c["url"], canon=c["canon"], routed=where, judged_on=today.isoformat(), sources=registry["urls"][c["canon"]].get("read_sources", []),
                        closed=bool(is_closed(rec, today)) if rec.get("kind") == "open_call" else None)
            opps["items"][c["canon"]] = item
            registry["urls"][c["canon"]].update(status="judged", routed=where)
            routed.setdefault(where, []).append(item)
            judged_n += 1
    report = dict(read=len(ready), unread=unread, dropped_old=dropped_old, judged=judged_n, model_calls=calls, cut=cut, routed={k: len(v) for k, v in routed.items()},
                  new_found=[dict(url=i["url"], title=registry["urls"][i["canon"]].get("title", ""), funder=i.get("funder", ""), kind=i["kind"], what=i.get("what_funded", ""),
                                  deadline=i.get("deadline_text", ""), quote=i["quotes"].get("opportunity", ""), routed=i["routed"])
                             for w in ("calls_open", "new_company_candidate", "scheme_candidate") for i in routed.get(w, [])])
    for it in routed.get("new_company_candidate", []):
        cands = S.read_json(CAND_FILE, {"items": {}})
        cands["items"].setdefault(it["canon"], dict(url=it["url"], funder=it.get("funder", ""), how_to_apply=it.get("how_to_apply", ""), quote=it["quotes"].get("opportunity", ""),
                                                    first_seen=today.isoformat()))
        S.write_json(CAND_FILE, cands)
    return report, opps


def save_opps(opps, path=None):
    S.write_json(path or OPP_FILE, opps)
