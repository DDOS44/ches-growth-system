"""Channel 2, S3 (round 6): weekly watch of the PUBLIC pages of the companies that fund CSR.

What it does, with 0 model calls:
  1. due once a week: the first radar run on Saturday or later that week; a missed weekend is caught up
     8 days after the last sweep; never swept = due now.
  2. reads every public watch URL of every company (plain HTTP, real Chrome only where the page needs it,
     PDFs through the notice reader). Login, registration and signup pages are never in the target list
     (csr_companies.watch_targets) and nothing is ever submitted.
  3. first run per company: VERIFY the seed. verified yes only when a verbatim line from a page read today
     supports the seed (the seed quote, or for an open route a sentence about applying). The quote and the
     page it came from are stored. Otherwise verified no with the reason. Nothing is guessed.
  4. later runs: diff each page against its last good copy. New lines that talk about an opportunity
     (apply, proposal, call, EoI, RFP, deadline, a new FY window) or a new form/proposal link raise an
     'opportunity changed' alert with the verbatim lines. Layout noise never alerts.
  5. health: a page failing in 2 sweeps in a row, a company with no public page at all, and a changed
     route state are named in the run's problems list. Never silent.

State lives in data/company_watch.json (one writer: the run that holds the radar lock). The seed in
config/csr_companies.json is never edited.
"""
import datetime as dt
import json
import os
import re
import tempfile

from . import config as C
from . import csr_companies as CC
from . import diff as D
from . import fetch_pages as FP
from . import retry_rule as RR
from . import state as S

WATCH_FILE = os.path.join(C.DATA, "company_watch.json")
PAGE_FAILS_ALERT = 2                       # (round 6, kept for old callers; round 7 uses retry_rule: shown from day 3, gone at day 21)
MAX_ALERT_LINES = 6
MAX_STORED_CHARS = 400_000                 # a long policy PDF is stored in full up to this size

OPP = re.compile(r"(?i)\bapply\b|applications? (are )?(now )?(open|invited)|invit\w+ (applications?|proposals?)|submit\w* (a |the |your )?(proposal|application)|"
                 r"proposals?\b|call for|expression of interest|\beoi\b|\brfp\b|request for proposal|last date|closing date|deadline|"
                 r"fy\s?20\d\d[-/ ]\d{2}|20\d\d[-–]\d{2,4}|window|now open|empanel|csr (form|portal|proposal)|apply online|register(ed)? ngo")
LINK_OPP = re.compile(r"(?i)form|proposal|apply|application|rfp|eoi|csr|grant|call")
URL_IN = re.compile(r"https?://[^\s\]\)]+")


# ------------------------------------------------------------------ state
def load(path=None):
    cw = S.read_json(path or WATCH_FILE, {})
    cw.setdefault("version", 1)
    cw.setdefault("last_sweep", "")
    cw.setdefault("companies", {})
    cw.setdefault("alerts_open", [])
    return cw


def save(cw, path=None):
    S.write_json(path or WATCH_FILE, cw)


def due(cw, today, force=False):
    """True when a sweep should run today. Saturday-or-later rule + 8-day catch-up (the Mac often sleeps at 07:00)."""
    last = cw.get("last_sweep") or ""
    if force or not last:
        return True
    try:
        ld = dt.date.fromisoformat(last)
    except ValueError:
        return True
    if (today - ld).days >= 8:
        return True
    return today.weekday() >= 5 and ld.isocalendar()[:2] != today.isocalendar()[:2]


# ------------------------------------------------------------------ sources
def pid_of(company_id, i):
    return f"co_{company_id}_{i}"


def sources(companies, only_ids=None):
    """Watch sources for fetch_pages: one per public URL. Returns (sources, no_public_page_ids)."""
    out, none = [], []
    for c in companies:
        if only_ids is not None and c["id"] not in only_ids:
            continue
        targets = CC.watch_targets(c)
        if not targets:
            if c.get("watch", {}).get("enabled", True):
                none.append(c["id"])
            continue
        for i, u in enumerate(targets):
            out.append(dict(pid=pid_of(c["id"], i), name=f"{c['name']} ({u['role']})", url=u["url"], kind=u["kind"],
                            company=c["id"], chrome=bool(u.get("chrome"))))
    return out, none


def why_failed(exc_or_text):
    """Plain reason for a failed download. A bad site certificate is named as such and is NEVER skipped."""
    t = f"{exc_or_text.__class__.__name__} {exc_or_text}" if isinstance(exc_or_text, BaseException) else str(exc_or_text)
    if re.search(r"(?i)ERR_CERT_DATE_INVALID|certificate has expired|cert(ificate)? (is )?expired", t):
        return "site certificate EXPIRED (verification stays on, not skipped; check by hand)"
    if re.search(r"(?i)ERR_CERT|certificate|SSL|CERTIFICATE_VERIFY", t):
        return "site certificate invalid even for a real browser (verification stays on, not skipped; check by hand)"
    if re.search(r"(?i)ERR_NAME_NOT_RESOLVED|nodename nor servname|could not resolve|name or service not known|DNSError", t):
        return "host name no longer resolves (site moved or gone)"
    if re.search(r"(?i)timed? ?out|timeout", t):
        return "timed out"
    return t[:90]


BROWSER_RETRY = re.compile(r"(?i)certificate|SSL|ERR_CERT|nodename nor servname|could not resolve|name or service not known|DNSError|timed? ?out|reset|URLError|empty")


def read_pdf(url, pdf_reader=None, browser=None):
    """Return dict(text, error, how). PDFs go through the notice reader (pdftotext, OCR fallback).
    Round 7 item 3: when the plain download fails on the certificate chain, DNS, a timeout or an empty answer, ONE retry goes through Scrapling's real browser with
    certificate verification ON (tradar.browser_get). The browser fetches a missing intermediate itself and still rejects an expired or untrusted certificate,
    so a truly bad certificate still fails (and is named). Nothing is ever skipped."""
    from . import notice_doc as ND
    from . import browser_get as BG
    if not ND.safe_url(url):
        return dict(text="", error="unsafe url refused", how="pdf")
    last = {}
    via = {"how": "pdf"}

    def getter(u, f):                                      # keeps the real exception so a bad certificate is named, not just 'URLError'
        try:
            return ND._download(u, f)
        except Exception as e:  # noqa: BLE001
            last["e"] = e
            if not BROWSER_RETRY.search(f"{e.__class__.__name__} {e}"):
                raise
        status, data, err = (browser or BG.fetch_bytes)(u)
        if err or not data or status not in (200, None):
            last["e"] = RuntimeError(err or (f"browser http {status}" if status not in (200, None) else "browser returned an empty file"))
            raise last["e"]
        with open(f, "wb") as fh:
            fh.write(data)
        via["how"] = "pdf via browser (certificate verified)"
        return data[:5]
    with tempfile.TemporaryDirectory() as d:
        t, how, err, sha, _ = (pdf_reader or (lambda u, d_: ND._read_one(u, d_, getter=getter)))(url, d)
    if err:
        return dict(text="", error=why_failed(last["e"] if last.get("e") else err), how=how or "pdf")
    if not (t or "").strip():
        return dict(text="", error="pdf gave no text (scanned? open by hand)", how=how or "pdf")
    return dict(text=ND._clean(t)[:MAX_STORED_CHARS], error="", how=(how or "pdf") + ("" if via["how"] == "pdf" else f" [{via['how']}]"))


def fetch(srcs, old_chars_of, log=print, fetch_all=None, pdf_reader=None, browser=None):
    """{pid: dict(status, text, how, error)}. HTML pages share fetch_pages.fetch_all (host-grouped, hard stage deadline).
    A URL without .pdf that answers with a PDF (magic bytes %PDF) is re-read as a PDF, never stored as raw bytes."""
    html = [s for s in srcs if s["kind"] != "pdf"]
    res = (fetch_all or FP.fetch_all)(html, old_chars_of, log=log, stage_timeout=C.COMPANY_WATCH_TIMEOUT) if html else {}
    again = [s for s in html if not (res.get(s["pid"]) or {}).get("text")]
    if again:                                              # one more try for pages that failed (a network blip must not become a 'failed sweep')
        res.update((fetch_all or FP.fetch_all)(again, old_chars_of, log=log, stage_timeout=C.COMPANY_WATCH_TIMEOUT))
    todo = [s for s in srcs if s["kind"] == "pdf" or (res.get(s["pid"]) or {}).get("text", "").startswith("%PDF")]
    for s in todo:
        r = read_pdf(s["url"], pdf_reader, browser)
        res[s["pid"]] = dict(pid=s["pid"], status=200 if r["text"] else None, text=r["text"], how=r["how"], error=r["error"])
    return res


# ------------------------------------------------------------------ verification
def _flex(clause):
    words = [re.escape(w) for w in re.split(r"\s+", clause.strip()) if w]
    return re.compile(r"\s+".join(words), re.I) if len(words) >= 4 else None


def _clauses(quote):
    """Pieces of the seed quote long enough to be checked verbatim."""
    parts = re.split(r"[\n\r.;]|\s\.\.\.\s|…", quote or "")
    return [p.strip(" \"'“”") for p in parts if len(p.strip()) >= 25]


ROUTE_SENT = re.compile(r"(?i)(apply|application|proposal|submit|form|portal|e-?mail)")
ROUTE_WHO = re.compile(r"(?i)\b(csr|ngo|non[- ]governmental|organi[sz]ation|trust|society|grant)")


MIN_RUN_WORDS = 7                              # a verbatim run this long is not chance
MIN_RUN_SHARE = 0.4                            # ... and it must be this share of the seed clause (or the whole clause)


def _longest_run(clause, flat):
    """Longest run of consecutive words of the seed clause that appears verbatim (case-insensitive, whitespace-flexible) on the page.
    Returns the verbatim page slice or ''. The seed quotes were collated by an earlier read and sometimes splice list items,
    so a clause may match only in pieces; a run of MIN_RUN_WORDS+ words that is also MIN_RUN_SHARE of the clause counts."""
    words = [w for w in re.split(r"\s+", clause.strip()) if w]
    n = len(words)
    need = max(MIN_RUN_WORDS, int(n * MIN_RUN_SHARE + 0.999)) if n > MIN_RUN_WORDS else n
    for size in range(n, need - 1, -1):
        for i in range(0, n - size + 1):
            rx = re.compile(r"\s+".join(re.escape(w) for w in words[i:i + size]), re.I)
            m = rx.search(flat)
            if m:
                return flat[m.start():m.end()]
    return ""


def _closest(quote, texts):
    """Best page sentence by share of one seed clause's content words (>= 50%), verbatim, or ''. Shown to the human on a NO; never makes a YES."""
    best, best_share = "", 0.0
    for cl in _clauses(quote):
        want = set(re.findall(r"[a-z]{4,}", cl.lower()))
        if len(want) < 5:
            continue
        for _, t in texts:
            for sent in re.split(r"(?<=[.!?])\s+|\n", t):
                sent = re.sub(r"\s+", " ", sent).strip()
                if not 40 <= len(sent) <= 500:
                    continue
                share = len(want & set(re.findall(r"[a-z]{4,}", sent.lower()))) / len(want)
                if share > best_share:
                    best, best_share = sent, share
    return best[:300] if best_share >= 0.5 else ""


def verify(company, texts, today, errors=None):
    """texts = [(url, text)] read today. Returns dict(state, quote, url, reason, date, match). Never says yes without a verbatim line."""
    iso = today.isoformat()
    if not texts:
        why = "; ".join(sorted(set(errors or []))) or "no public page"
        return dict(state="no", quote="", url="", reason="no public page was read: " + why, date=iso, match="")
    for url, t in texts:                                  # (a) the seed's own quote, whole clause or its longest verbatim run
        flat = re.sub(r"\s+", " ", t)
        for cl in _clauses(company.get("quote", "")):
            rx = _flex(cl)
            m = rx.search(flat) if rx else None
            if m:
                return dict(state="yes", quote=flat[max(0, m.start()):m.end()][:300], url=url, reason="seed quote found on the page", date=iso, match="whole")
            run = _longest_run(cl, flat)
            if run:
                return dict(state="yes", quote=run[:300], url=url, reason="part of the seed quote found verbatim on the page", date=iso, match="part")
    if company["route_state"] in ("open_form", "open_portal", "open_email", "call_with_deadline"):
        for url, t in texts:                              # (b) an open route: a real sentence about applying
            for sent in re.split(r"(?<=[.!?])\s+|\n", t):
                s = re.sub(r"\s+", " ", sent).strip()
                if 30 <= len(s) <= 400 and OPP.search(s) and ROUTE_SENT.search(s) and ROUTE_WHO.search(s):
                    return dict(state="yes", quote=s[:300], url=url, reason="page states how to apply", date=iso, match="apply")
    return dict(state="no", quote="", url=texts[0][0], reason="page read but neither the seed quote nor an apply sentence is on it", date=iso, match="",
                closest=_closest(company.get("quote", ""), texts))


# ------------------------------------------------------------------ change detection
def change_alert(company, src, old_text, new_text):
    """An 'opportunity changed' alert or None. Baseline (old_text None) never alerts."""
    if old_text is None:
        return None
    lines, info = D.new_lines(old_text, new_text)
    if info.get("baseline"):
        return None
    opp = [ln for ln in lines if OPP.search(ln)]
    old_urls = set(URL_IN.findall(old_text))
    new_links = []
    for ln in lines:
        for u in URL_IN.findall(ln):
            if u not in old_urls and LINK_OPP.search(u + " " + ln) and u not in new_links:
                new_links.append(u)
    if not opp and not new_links:
        return None
    kind = "form_link_new" if new_links and not opp else "opportunity_changed"
    return dict(company=company["id"], name=company["name"], url=src["url"], kind=kind,
                lines=[ln[:300] for ln in (opp or lines)[:MAX_ALERT_LINES]],
                new_links=new_links[:4], restructured=bool(info.get("restructured")),
                route_state=company["route_state"], ches_state=company["ches_state"])


# ------------------------------------------------------------------ the sweep
def sweep(today, companies=None, cw=None, log=print, fetch_all=None, pdf_reader=None, force_verify=False, only_ids=None,
          load_old=FP.load_old, save_page=FP.save_page, browser=None, weekly=True):
    """Read every public watch page once. Returns (report, cw). The caller saves cw (one writer).
    weekly=False is a daily RETRY sweep of the companies that have a failing page (round 7 item 7): it never moves last_sweep, so the weekly rule is untouched."""
    companies = companies if companies is not None else CC.load()
    cw = cw if cw is not None else load()
    srcs, no_public = sources(companies, only_ids)
    rec = cw["companies"]
    old_chars = {s["pid"]: len(load_old(s["pid"]) or "") for s in srcs}
    results = fetch(srcs, lambda pid: old_chars.get(pid, 0), log=log, fetch_all=fetch_all, pdf_reader=pdf_reader, browser=browser)
    by_id = {c["id"]: c for c in companies}
    alerts, verified_now, health, failed, texts_of, errs_of = [], [], [], [], {}, {}
    for s in srcs:
        c = by_id[s["company"]]
        cr = rec.setdefault(c["id"], dict(pages={}, verified=None, route_state=c["route_state"]))
        pg = cr["pages"].setdefault(s["pid"], dict(url=s["url"], fails=0, last_ok="", chars=0, sha=""))
        r = results.get(s["pid"]) or dict(text="", error="no result", status=None)
        if r.get("text"):
            old = load_old(s["pid"])
            a = change_alert(c, s, old, r["text"])
            if a:
                a["first_seen"] = today.isoformat()
                alerts.append(a)
            save_page(s["pid"], r["text"], today.isoformat())
            import hashlib
            RR.mark_ok(pg, today)
            pg.update(chars=len(r["text"]), sha=hashlib.sha256(r["text"].encode("utf-8")).hexdigest()[:16], how=r.get("how", ""), last_error="",
                      old_title=_title_of(r["text"]))
            texts_of.setdefault(c["id"], []).append((s["url"], r["text"]))
        else:
            RR.mark_fail(pg, today)                           # round 7 item 7: one failure = retried every day; shown from day 3; gone at day 21
            pg["last_error"] = why_failed(r.get("error", "") or "no text")
            failed.append(f"{c['name']}: {pg['last_error']}")
            errs_of.setdefault(c["id"], []).append(pg["last_error"])
            line = RR.health_line(f"CSR route page {c['name']} {s['url'][:80]}", pg, today, extra=f" - {pg['last_error']}")
            if line:
                health.append(line)
    for c in companies:                                   # verification: seed 'no' companies, or all when forced
        if only_ids is not None and c["id"] not in only_ids:
            continue
        cr = rec.setdefault(c["id"], dict(pages={}, verified=None, route_state=c["route_state"]))
        cur = (cr.get("verified") or {}).get("state") or c["verified"]["state"]
        if cur == "yes" and not force_verify:
            continue
        v = verify(c, texts_of.get(c["id"], []), today, errs_of.get(c["id"]))
        if c["id"] in no_public:
            v["reason"] = "no public page (login-only portal): hand-list"
        cr["verified"] = v
        verified_now.append(dict(id=c["id"], name=c["name"], **v))
    hand = [by_id[i]["name"] for i in no_public]
    if weekly:
        cw["last_sweep"] = today.isoformat()
    for a in alerts:
        cw["alerts_open"].append(a)
    cw["alerts_open"] = cw["alerts_open"][-200:]
    report = dict(date=today.isoformat(), pages=len(srcs), pages_ok=len(srcs) - len(failed), failed=failed, alerts=alerts,
                  verified_now=verified_now, hand_list=hand, health=health)
    return report, cw


def _title_of(text):
    """The page's old title for the 'gone' search: the first real line of the stored text (<title> text comes first), cut to 100 characters."""
    for ln in (text or "").splitlines():
        ln = re.sub(r"\s+", " ", re.sub(r"\[https?://[^\]]*\]", "", ln)).strip(" |")
        if len(ln) >= 8:
            return ln[:100]
    return ""


def failing_company_ids(cw, today=None):
    """Companies with at least one page in a failing streak (read again on every daily run)."""
    today = today or dt.date.today()
    return sorted(cid for cid, cr in cw.get("companies", {}).items() if any(RR.retry_due(p, today) for p in cr.get("pages", {}).values()))


def gone_pages(cw, companies, today):
    """Pages failing for 21+ days: dict(company, name, url, title, query). The weekly discovery plan searches Google for their new address."""
    by_id = {c["id"]: c for c in companies}
    out = []
    for cid, cr in cw.get("companies", {}).items():
        for pid, p in cr.get("pages", {}).items():
            if RR.state(p, today) == "gone" and cid in by_id:
                out.append(dict(company=cid, name=by_id[cid]["name"], url=p.get("url", ""), title=p.get("old_title") or by_id[cid]["name"],
                                query=RR.gone_query(p.get("url", ""), p.get("old_title") or by_id[cid]["name"])))
    return out


def effective_verified(company, cw):
    v = (cw.get("companies", {}).get(company["id"], {}) or {}).get("verified")
    return v if v and v.get("state") in ("yes", "no") else company["verified"]


def write_day_file(today, report):
    d = os.path.join(C.DATA, "runs", today.isoformat())
    os.makedirs(d, exist_ok=True)
    S.write_json(os.path.join(d, "company_watch.json"), report)


def summary_line(report):
    a = len(report["alerts"])
    s = f"company routes {report['pages_ok']}/{report['pages']} pages ok, {a} changed"
    nv = report["verified_now"]
    if nv:
        s += f", verified {sum(1 for v in nv if v['state'] == 'yes')}/{len(nv)}"
    return s


def run_stage(st, today, log=print, force=False, **kw):
    """Called by run.py. Returns (report or None, health_notes). Own file, own atomic save.
    Weekly rule -> full sweep. Otherwise (round 7 item 7) a page that failed is read again TODAY: a retry sweep of those companies only (last_sweep untouched)."""
    cw = load()
    weekly = due(cw, today, force)
    if weekly:
        report, cw = sweep(today, cw=cw, log=log, **kw)
    else:
        ids = set(failing_company_ids(cw, today))
        if not ids:
            return None, []
        report, cw = sweep(today, cw=cw, log=log, only_ids=ids, weekly=False, **kw)
        log(f"[company-watch] daily retry of {len(ids)} company page(s) that failed")
    save(cw)
    write_day_file(today, report)
    notes = list(report["health"])
    if report["hand_list"] and weekly:
        notes.append("CSR routes with no public page, check by hand: " + ", ".join(report["hand_list"][:6]))
    log(f"[company-watch] {summary_line(report)}")
    return report, notes


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Run the company CSR route watch once (reads public pages only).")
    ap.add_argument("--force", action="store_true", help="ignore the weekly rule")
    ap.add_argument("--only", default="", help="comma list of company ids")
    a = ap.parse_args()
    cw0 = load()
    if not (due(cw0, dt.date.today(), a.force)):
        print("not due (weekly rule); use --force")
        raise SystemExit(0)
    only = set(x for x in a.only.split(",") if x) or None
    from . import run as R                                   # take the radar lock: one writer, never beside a live run
    if not R.acquire_lock():
        print("skip: the radar holds the lock right now; try again later")
        raise SystemExit(0)
    try:
        cw0 = load()                                         # read AFTER the lock
        rep, cw1 = sweep(dt.date.today(), cw=cw0, only_ids=only)
        save(cw1)
        write_day_file(dt.date.today(), rep)
    finally:
        R.release_lock()
    print(json.dumps({k: (v if k in ("pages", "pages_ok", "date") else len(v)) for k, v in rep.items()}, indent=1))
