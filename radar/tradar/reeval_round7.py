"""Round 7 item 4 (2 Dec 2026): repair open notice-board leads whose title is only a 'Tender ID: ...' line (dosje.gov.in), read their notice with the round 4 board-notice
read, fill the closing date from a labelled line, and re-check 'not CHES work'. Backs up state first. Nothing is deleted.
  python -m tradar.reeval_round7 --dry-run | python -m tradar.reeval_round7"""
import argparse
import datetime as dt
import os
import shutil

from . import config as C, notice_doc, rules, run
from . import state as S


def repair(r, page_text):
    n = rules.repair_id_title(dict(title=r.get("title", "")), page_text)
    return n if n.get("title") != r.get("title") else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    today = dt.date.today()
    if not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if not a.dry_run:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-round7-idtitles.json"))
        rows = []
        for k, r in st["leads"].items():
            if r.get("kind") != "notice-board" or not rules.ID_TITLE.match(r.get("title") or ""):
                continue
            pid = (r.get("id") or "").split(":")[0]
            pp = os.path.join(C.DATA, "pages", f"{pid}.txt")
            page_text = open(pp, encoding="utf-8").read() if os.path.exists(pp) else ""
            fixed = repair(r, page_text)
            if not fixed:
                rows.append((k, r.get("title", "")[:60], "no titled link found in the stored page", "", ""))
                continue
            L = dict(r, title=fixed["title"], description=fixed["title"], what=fixed["title"], url=fixed["url"], urls=[fixed["url"]] + [u for u in (r.get("urls") or []) if u != fixed["url"]],
                     tender_no=fixed["tender_no"])
            run.attach_notice(L, page_url=fixed["url"])                                  # the round 4 board-notice read
            closing = L.get("notice_closing") or rules.closing_from_notice(notice_doc.full_text(L)) or r.get("closing") or ""
            nc = rules.not_ches_work(L)
            rows.append((k, fixed["title"][:90], f"notice: {L.get('notice_how') or 'not read: ' + str(L.get('notice_error'))}", closing or "closing not found", nc or "-"))
            if not a.dry_run:
                for f in ("title", "description", "what", "url", "urls", "tender_no", "notice_text", "notice_how", "notice_error", "notice_path", "eligibility", "elig",
                          "query_deadline", "submit_email", "reserves_right"):
                    r[f] = L.get(f)
                r["closing"] = closing
                r["not_ches_work"] = nc
        for k, t, n, c, nc in rows:
            print(f"  {t} | {n} | closes {c} | not CHES work: {nc}")
        if not a.dry_run:
            S.save(st)
        print(f"done: {len(rows)} lead(s)" + (" (dry run)" if a.dry_run else ""))
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    raise SystemExit(main())
