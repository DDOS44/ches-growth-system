"""Round 10 item 2 (3 Dec 2026): a lead whose notice failed to read is tried again every day while it is open and sits in Apply or Check.

Before this, a lead whose read failed on 20 Nov carried that error for ever ("InvalidURL" from spaces in a file name, "neither PDF nor DOCX" for an .html summary, a .zip taken for a DOCX).
Each day (once per lead): re-fetch its document links (own page, the same bid on the other aggregator, SPPP, the issuer's site, the DevNetJobs RFP page: tradar/read_routes.py),
re-read whatever is there with the all-file-types reader, and re-grade on the new text. 5 days of the SAME failure and the lead is left alone (marked gave_up, named in health.txt).
The retry count is kept on the lead (`read_retry`). No login, no captcha, no certificate check turned off, no model call (the AI image reader is a separate, capped pass).
Usage: python -m tradar.read_retry [--dry-run] [--only <words in title>]   (takes the radar lock, backs up state)"""
import argparse
import datetime as dt
import os
import re
import shutil
import sys

from . import config as C, eligibility, notice_doc, read_routes, report_v3, rules
from . import state as S

MAX_SAME_FAILURES = 5
FIXABLE = re.compile(r"(?i)neither PDF nor DOCX|not a PDF|docx unreadable|InvalidURL|download failed|no document linked")
KEEP_KEYS = ("not_ches_work", "dismissed", "merged_from", "procuring_entity", "ubn", "open_how", "first_seen", "first_alert", "vision", "read_retry", "read_note", "read_route", "critic", "urls", "url")


def sig(err):
    """The failure with its numbers blanked, so 'page http 503' on two days is the same failure."""
    return re.sub(r"[0-9]+", "#", str(err or "").lower())[:160]


def failed_read(L):
    """True when the issuer's notice is not (properly) read: no text, only the portal summary / a price sheet, or never tried. A lead the AI image reader read, a lead with real text from
    any part, and a lead whose only problem is a garbled scan (the image reader's job) are NOT retried."""
    if (L.get("vision") or {}).get("status") in ("read", "read_no_eligibility"):
        return False
    how = str(L.get("notice_how") or "")
    if L.get("notice_wrapper_only"):
        return True
    return not how


def old_reader(L):
    """Read by an older reader (before zip / html / mixed-pdf handling): worth one more read while the lead is in Apply / Check, whatever that read said."""
    return bool(L.get("notice_how")) and (L.get("notice_reader") or 0) < notice_doc.READER_VERSION and (L.get("vision") or {}).get("status") not in ("read", "read_no_eligibility") \
        and "SPPP" not in str(L.get("source")) and "sppp" not in str(L.get("notice_how"))


def candidates(st, today):
    """Open leads in Apply / Check / Closing today (soonest closing first) whose read failed, then every other open lead with a real theme (g_fit 1+) whose notice was never read. -> (list, sections)."""
    op = [r for r in st["leads"].values() if not r.get("dismissed") and not r.get("foreign") and rules.days_left(r.get("closing"), today) is not None and rules.days_left(r.get("closing"), today) >= 0]
    sec = report_v3.sections(dict(date=today, open_leads=op, now=dt.datetime.now()))
    first = [L for L in sec["check"] + sec["apply"] + sec["today"] if (failed_read(L) or old_reader(L)) and not L.get("not_ches_work")]
    shown = {rules.lead_key(L) for L in first}
    # then every other open A/B/C lead whose notice was never read and whose theme is not weak (3 Dec: Dumka's zip was graded C only because its notice read failed; a B lead 9+ days out is ready by the time it enters Apply / Check): closest closing date first, inside the same per-run cap
    more = [L for L in op if rules.lead_key(L) not in shown and L.get("prio") in ("A", "B", "C") and failed_read(L) and not L.get("not_ches_work") and (L.get("g_fit") or 0) >= 1
            and L.get("tier") in (0, 1, 2) and (rules.days_left(L.get("closing"), today) or 0) >= 2]
    more.sort(key=lambda L: (0 if FIXABLE.search(str(L.get("notice_error") or "")) else 1, L.get("closing") or "9999"))      # first the failures the all-file-types reader fixes (zip, html, xls, spaces in a file name)
    return first + more, sec


def section_name(L, sec):
    k = rules.lead_key(L)
    for name, label in (("apply", "Apply this week"), ("check", "Check the notice first"), ("today", "Closing today"), ("new", "New, worth a look"), ("stretch", "Stretch")):
        if any(rules.lead_key(x) == k for x in sec.get(name, [])):
            return label
    return "not in the report"


def sources(L, st, today, getters=None):
    """-> dict(urls, page_url, route, notes). First route that gives documents (or an own page to read) wins; `notes` carries why the others did not."""
    g = getters or {}
    notes = []
    url = L.get("url") or ""
    # (1) DevNetJobs: the board lead's own RFP page and its attachments
    if "devnetjobsindia.org" in url and "jobdescription.aspx" not in url:
        d = read_routes.devnet_route(L, g.get("get"))
        if d["page_url"]:
            return dict(urls=[], page_url=d["page_url"], route="DevNetJobs RFP page (job id from the board row)", notes=notes)
        if d["note"]:
            notes.append(d["note"])
    # (2) SPPP bids: the saved detail page + NIB PDFs
    from . import run as runmod
    if "SPPP" in (str(L.get("source")) + str(L.get("source_name"))) or L.get("ubn"):
        d = (g.get("sppp_detail") or runmod.sppp_detail)(dict(tender_id=L.get("ubn") or L.get("id"), closes=L.get("closing") or ""))
        if d and d.get("doc_urls"):
            return dict(urls=d["doc_urls"], page_url="", route="SPPP saved bid documents", notes=notes)
    # (3) the lead's own aggregator page, then (4) the same bid's page on the other aggregator (the dedupe keeps every copy's URL)
    from . import fetch_agg, regrade
    fd = g.get("fetch_detail") or fetch_agg.fetch_detail
    own = [u for u in dict.fromkeys([url] + list(L.get("urls") or [])) if "tenderdetail.com" in u or "bidassist.com" in u]
    twins = [u for u in read_routes.twin_urls(L, st["leads"]) if u not in own]
    for i, u in enumerate(own + twins):
        try:
            d = fd(regrade.card_from(L, u))
        except Exception:  # noqa: BLE001
            d = None
        if d and d.get("doc_urls"):
            return dict(urls=d["doc_urls"], page_url="", route="own aggregator page" if u in own and i == 0 else ("the same bid's other aggregator page" if i else "aggregator page"), notes=notes)
    if own or twins:
        host = "BidAssist" if any("bidassist.com" in u for u in own + twins) else "TenderDetail"
        notes.append(f"{host} lists no document for this bid" + (" (BidAssist keeps documents behind its login)" if host == "BidAssist" else ""))
    # (5) Rajasthan: the bid on SPPP by NIB code / UBN, or issuer + title + closing date
    if "rajasthan" in f"{L.get('state_hint')} {url} {L.get('location')}".lower():
        d = read_routes.sppp_route(L, rows=g.get("sppp_rows"), fetch_docs=g.get("fetch_docs"), detail=g.get("sppp_detail"))
        if d["urls"]:
            return dict(urls=d["urls"], page_url="", route=f"SPPP lookup (UBN {d['ubn']})", notes=notes + ([d["note"]] if d["note"] else []))
        if d["note"]:
            notes.append(d["note"])
        elif not d["ubn"]:
            notes.append("SPPP: no bid with this issuer, title and closing date on the latest SPPP list")
    # (6) the issuer's own public pages
    d = read_routes.issuer_route(L, sites=g.get("sites"), getter=g.get("get"))
    if d["urls"]:
        return dict(urls=d["urls"], page_url="", route="the issuer's own site", notes=notes)
    if d["note"]:
        notes.append(d["note"])
    # (7) NIC e-proc
    if "eproc" in str(L.get("source")).lower():
        notes.append("NIC e-procurement portal: its detail pages are session-bound and the portal is under maintenance; read when it is back")
    return dict(urls=[], page_url="", route="", notes=notes)


def apply_notice(st, k, L, r, route, urls, today):
    """Put a read into the lead: notice fields, fresh Python eligibility, fresh grade (old critic). Returns the new record."""
    full = r.get("full") or ""
    el = eligibility.evaluate(full, title=L.get("title") or "")
    new = dict(L, notice_text=r.get("text", ""), notice_how=r.get("how", ""), notice_error=r.get("error", ""), notice_path=r.get("path", ""), notice_scans_unread=r.get("scans_unread", 0), notice_reader=notice_doc.READER_VERSION,
               notice_wrapper_only=bool(r.get("wrapper_only")), notice_skipped=r.get("skipped", []), doc_urls=list(urls)[:8], elig=el, eligibility=el["status"],
               notice_closing=(r.get("gem") or {}).get("bid_end_iso", "") or L.get("notice_closing", ""))
    nf = eligibility.notice_facts(full, L.get("closing"))
    new["query_deadline"], new["submit_email"], new["reserves_right"] = nf["query_deadline"], nf["submit_email"], nf["reserves_right"]
    if new.get("tier") == 0 and full:
        t2 = rules.tier_from_text(full)
        if t2:
            new["tier"], new["tier_source"] = t2, "notice"
    rec = (rules.grade_page(new, today) if L.get("kind") == "notice-board" else rules.grade(new, L.get("critic"), today)) or new
    rec.update({kk: L[kk] for kk in KEEP_KEYS if kk in L and kk not in rec})
    for kk in ("vision", "read_retry", "ubn", "open_how", "first_seen", "first_alert", "not_ches_work", "dismissed", "merged_from", "procuring_entity"):
        if kk in L:
            rec[kk] = L[kk]
    if rec.get("notice_how") and not rec.get("notice_wrapper_only"):
        rec["read_route"] = route
        rec.pop("read_note", None)
    link_same_bid(st, k, rec, full)
    st["leads"][k] = rec
    return rec


def _same_state(a, b):
    sa, sb = str(a.get("state_hint") or "").lower(), str(b.get("state_hint") or "").lower()
    return (sa and sa == sb) or bool(sa and sa in str(b.get("source") or "").lower()) or bool(sb and sb in str(a.get("source") or "").lower())


def link_same_bid(st, k, rec, full):
    """Round 10 item 5: a bid is the SAME as an already-tracked catering / tent / stage bid only on EVIDENCE in its own read notice (it names food / tent / stage supply, or the horticulture
    office) AND the same closing date and state. A similar title alone never merges (Tehri vs Garhwal, 3 Dec). The effect is the Garhwal verdict: not CHES work."""
    if rec.get("not_ches_work") or not read_routes.same_bid_evidence(full):
        return
    for kk, o in st["leads"].items():
        if kk != k and str(o.get("not_ches_work") or "").startswith("catering") and o.get("closing") == rec.get("closing") and _same_state(o, rec):
            rec["not_ches_work"] = o["not_ches_work"] + " (same bid as the tracked lead: " + str(o.get("title") or "")[:60] + ")"
            rec["same_bid_as"] = kk
            return


def run(st, today, log=print, sources_fn=None, reader=None, dry=False, only=None, cap=None, budget_seconds=None, clock=None, again=False):
    """-> (rows, summary). rows: dict(title, old, new, route, status, why, count). Mutates st (unless dry)."""
    sources_fn = sources_fn or sources
    reader = reader or (lambda u, page, lid: notice_doc.read_page_notice(page, lid) if page else notice_doc.read_notice(u, lid))
    cands, sec_old = candidates(st, today)
    rows, tried, fixed, gave_up = [], 0, 0, []
    cap = C.READ_RETRY_CAP if cap is None else cap
    import time as _t
    clock = clock or _t.time
    started, budget = clock(), (C.READ_RETRY_SECONDS if budget_seconds is None else budget_seconds)
    for L in cands:
        title = (L.get("what") or L.get("title") or "")[:90]
        if only and not any(w.lower() in title.lower() for w in only):
            continue
        k = next((kk for kk, v in st["leads"].items() if rules.lead_key(v) == rules.lead_key(L)), None)
        if k is None:
            continue
        rr = dict(L.get("read_retry") or {})
        if rr.get("gave_up"):
            gave_up.append(title)
            continue
        if rr.get("last") == today.isoformat() and rr.get("reader") == notice_doc.READER_VERSION and not again:           # `again` = a manual rerun of one lead (CLI --again), not the daily rule
            continue
        if tried >= cap or clock() - started > budget:
            why = f"over the cap of {cap} retries a run" if tried >= cap else f"over the {int(budget // 60)} minute time budget of this stage (tried tomorrow)"
            rows.append(dict(title=title, old=section_name(L, sec_old), new=section_name(L, sec_old), route="", status="not tried (cap)", why=why, count=rr.get("count", 0)))
            continue
        tried += 1
        src = sources_fn(L, st, today)
        old_sec = section_name(L, sec_old)
        r = None
        if src["urls"] or src["page_url"]:
            try:
                r = reader(src["urls"], src["page_url"], L.get("id"))
            except Exception as e:  # noqa: BLE001
                r = dict(text="", full="", how="", error=f"read crashed ({e.__class__.__name__})", path="")
        good = bool(r and r.get("full") and not r.get("wrapper_only"))
        err = "" if good else ((r or {}).get("error") or "; ".join(src["notes"]) or "no document found on any route")
        rr = dict(count=rr.get("count", 0) + 1, last=today.isoformat(), first=rr.get("first") or today.isoformat(),
                  same=(rr.get("same", 0) + 1) if (rr.get("sig") == sig(err) and not good) else 1, sig=sig(err), result="read" if good else "failed", error=err[:300], reader=notice_doc.READER_VERSION)
        if good:
            rr.update(fixed_on=today.isoformat(), route=src["route"])
        elif rr["same"] >= MAX_SAME_FAILURES:
            rr["gave_up"] = True
            gave_up.append(title)
        if dry:
            rows.append(dict(title=title, old=old_sec, new="(dry run)", route=src["route"], status="read" if good else "failed", why=err[:160], count=rr["count"], how=(r or {}).get("how", ""),
                             kinds=(r or {}).get("kinds", []), skipped=(r or {}).get("skipped", []), scans_unread=(r or {}).get("scans_unread", 0)))
            continue
        if r and r.get("full"):
            rec = apply_notice(st, k, dict(L, read_retry=rr), r, src["route"], src["urls"] or r.get("doc_urls") or [], today)
        elif L.get("notice_how") and not L.get("notice_wrapper_only"):          # an older read that was fine: keep it, only log the try
            rec = dict(L, read_retry=rr)
            st["leads"][k] = rec
        else:
            rec = dict(L, read_retry=rr, read_note="; ".join(src["notes"])[:400] or err[:200])
            if r:
                rec.update(notice_error=r.get("error", ""), notice_scans_unread=r.get("scans_unread", 0), notice_skipped=r.get("skipped", []), doc_urls=list(src["urls"])[:8])
            st["leads"][k] = rec
        if good:
            fixed += 1
        rows.append(dict(title=title, old=old_sec, route=src["route"], status="read" if good else "failed", why="" if good else err[:200], count=rr["count"], key=k,
                         how=(r or {}).get("how", ""), kinds=(r or {}).get("kinds", []), skipped=(r or {}).get("skipped", []), scans_unread=(r or {}).get("scans_unread", 0)))
    if not dry:
        _, sec_new = candidates(st, today)
        op = [x for x in st["leads"].values() if not x.get("dismissed") and not x.get("foreign") and rules.days_left(x.get("closing"), today) is not None and rules.days_left(x.get("closing"), today) >= 0]
        sec_all = report_v3.sections(dict(date=today, open_leads=op, now=dt.datetime.now()))
        for r in rows:
            if "new" not in r:
                lead = st["leads"].get(r.get("key")) if r.get("key") else None
                r["new"] = section_name(lead, sec_all) if lead else "?"
    return rows, dict(tried=tried, fixed=fixed, gave_up=gave_up)


def summary_line(s):
    return f"retried {s['tried']}, notice read on {s['fixed']}" + (f"; gave up after {MAX_SAME_FAILURES} days: {len(s['gave_up'])}" if s["gave_up"] else "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*", help="words that must appear in the lead title")
    ap.add_argument("--again", action="store_true", help="retry leads already tried today (manual rerun; the daily rule is for scheduled runs)")
    a = ap.parse_args(argv)
    from . import run as runmod
    today = dt.date.today()
    if not runmod.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if not a.dry_run:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-round10-retry.json"))
        rows, s = run(st, today, dry=a.dry_run, only=a.only, again=a.again)
        for r in rows:
            print(f"[{r['status']}] {r['title']}\n   {r['old']} -> {r['new']} | route: {r['route'] or '-'} | try #{r['count']} | {r.get('how') or r['why']}")
            if r.get("skipped"):
                print("     skipped files: " + "; ".join(r["skipped"])[:200])
        print(summary_line(s))
        if not a.dry_run:
            S.save(st)
    finally:
        runmod.release_lock()
    return 0


if __name__ == "__main__":
    sys.exit(main())
