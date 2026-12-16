"""On demand (20 Nov migration, clash C11): read the notice of every OPEN notice-board lead (its own detail page + attached PDF/DOCX, plain HTTP,
hard timeouts), run eligibility, notice facts and the post-read tier. A lead that is now FAIL moves to NOT ELIGIBLE: its sent key is cleared
and it is queued for ONE 'CORRECTION' line in the next message. Duplicate records of one RFP (same title, one undated) are merged first.
  python -m tradar.reread_boards --dry-run | python -m tradar.reread_boards
Writes data/runs/<today>/reread_boards.json. Backs up state first. Nothing is deleted (merged duplicates go to st['removed'])."""
import argparse
import datetime as dt
import json
import os
import shutil
import sys

from . import config as C, rules, run
from . import state as S

LISTING_HINTS = ("listing", "rfp-list", "/rfp-tender", "openings/rfps", "standard_jobs", "rfp_assignments", "tenders.html", "/tender$")


def best_url(r):
    """A detail link, never a bare listing page. NGOBOX full_rfp_eoi pages expose the csrbox.org docx.
    Round 3: the lead's OWN url comes first when it is a detail page (the 20 Nov re-read read the TITAN page for four NGOBOX grants)."""
    own = r.get("url") or ""
    if own and not any(h.rstrip("$") in own for h in LISTING_HINTS):
        return own
    urls = [u for u in (r.get("urls") or []) + [r.get("url") or ""] if u]
    detail = [u for u in urls if not any(h.rstrip("$") in u for h in LISTING_HINTS) or "full_rfp_eoi" in u or "rfp-tender-description" in u]
    pref = sorted(detail, key=lambda u: (0 if "full_rfp_eoi" in u else 1 if "rfp-tender-description" in u else 2))
    return pref[0] if pref else ""


def merge_dups(st, keys, log):
    """Same title (first 50 chars of the key) where one copy is undated: keep the dated record, merge urls, move the other to removed."""
    by = {}
    for k in keys:
        by.setdefault(k.split("|")[0], []).append(k)
    merged = []
    for base, ks in by.items():
        if len(ks) < 2:
            continue
        ks.sort(key=lambda k: (not k.split("|")[1], k))        # dated first
        keep = ks[0]
        for other in ks[1:]:
            o = st["leads"].pop(other)
            st["leads"][keep]["urls"] = list(dict.fromkeys(st["leads"][keep].get("urls", []) + o.get("urls", [])))
            st["removed"][other] = dict(o, removed_reason=f"merged into {keep} (same RFP) on {dt.date.today()}")
            if other in st["sent"] and keep not in st["sent"]:
                st["sent"][keep] = st["sent"][other]
            merged.append((other, keep))
            log(f"  merged duplicate {other[:60]} -> {keep}")
    return merged


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    today = dt.date.today()
    if not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if not args.dry_run:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-reread-boards.json"))
        open_keys = [k for k, r in st["leads"].items() if r.get("kind") == "notice-board" and ((r.get("closing") or "9999") >= today.isoformat())]
        merged = merge_dups(st, open_keys, print) if not args.dry_run else []
        report = []
        for k in [k for k in open_keys if k in st["leads"]]:
            r = st["leads"][k]
            u = best_url(r)
            if not u:
                report.append(dict(key=k, title=r.get("title", "")[:100], result="no detail link (listing page only)"))
                continue
            L = dict(r)
            run.attach_notice(L, page_url=u)
            row = dict(key=k, title=r.get("title", "")[:100], url=u, notice=L.get("notice_how") or "not read: " + L.get("notice_error", ""),
                       eligibility=L.get("eligibility"), reasons=(L.get("elig") or {}).get("reasons", [])[:2], query=L.get("query_deadline"), old=r.get("prio"))
            if L.get("tier", 0) == 0 and L.get("notice_text"):
                L["tier"] = rules.tier_from_text(L["notice_text"]) or 0
            for f in ("notice_text", "notice_how", "notice_error", "notice_path", "eligibility", "elig", "query_deadline", "submit_email", "reserves_right", "tier"):
                r[f] = L.get(f)
            if L.get("eligibility") == "FAIL" and r.get("prio") != "FAIL":
                rec = rules.fail_record(r, today)
                rec["restored"] = f"correction: moved to NOT ELIGIBLE after reading the RFP on {today}"
                st["leads"][k] = rec
                st["sent"].pop(k, None)
                st.setdefault("restore_alerts", []).append(k)
                row["new"] = "FAIL"
            else:
                row["new"] = r.get("prio")
            report.append(row)
            print(f"  {row['old']}->{row['new']} {row['eligibility']} | {row['notice'][:22]} | {row['title'][:70]}")
        os.makedirs(os.path.join(C.DATA, "runs", today.isoformat()), exist_ok=True)
        json.dump(dict(merged=merged, rows=report), open(os.path.join(C.DATA, "runs", today.isoformat(), "reread_boards.json"), "w"), indent=1)
        if not args.dry_run:
            S.save(st)
        print(f"done: {len(report)} board leads, {sum(1 for x in report if x.get('new') == 'FAIL' and x.get('old') != 'FAIL')} moved to NOT ELIGIBLE, "
              f"{len(merged)} duplicates merged" + (" (dry run, nothing saved)" if args.dry_run else ""))
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
