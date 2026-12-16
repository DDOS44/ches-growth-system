"""One-off / on-demand: re-read every OPEN tracked lead from its own aggregator page + the issuer's notice (PDF, OCR if scanned), re-run the critic, re-grade.
16 Nov 2026: seed leads still carried grades and fit text from the 9 Nov Gemini-era run (e.g. 'exceeds its Rs 1.5 crore limit', a rule removed 12 Nov), and two
aggregator leads were graded fit from boilerplate / a single keyword. Usage: python -m tradar.regrade [--dry-run]
Takes the radar lock. Writes data/runs/<today>/regrade.json (old grade -> new grade, why). EMD-payable leads move to state['removed'] (the operator's 12 Nov rule)."""
import argparse
import datetime as dt
import json
import os
import sys
import time

from . import config as C, fetch_agg, judge, rules, run
from . import state as S


def card_from(r, url):
    return dict(source="TenderDetail" if "tenderdetail.com" in url else "BidAssist", id=r.get("id") or url.rsplit("/", 2)[-2], url=url, title=r.get("title") or "",
                closes=r.get("closing") or "", state=r.get("state_hint") or r.get("location") or "", department=r.get("authority") or "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    today = dt.date.today()
    day_dir = os.path.join(C.DATA, "runs", today.isoformat())
    os.makedirs(day_dir, exist_ok=True)
    log = run.log_to(os.path.join(day_dir, "regrade.log"))
    if not run.acquire_lock():
        print("skip: a radar run holds the lock; try again after it finishes")
        return 1
    try:
        st = S.load()
        if not args.dry_run:
            S.backup()
        todo = []
        for k, r in st["leads"].items():
            if r.get("kind") not in ("seed", "aggregator") or (r.get("closing") or "") < today.isoformat():
                continue
            url = next((u for u in (r.get("urls") or []) + [r.get("url") or ""] if "tenderdetail.com" in u or "bidassist.com" in u), None)
            if url:
                todo.append((k, r, url))
        log(f"[regrade] open seed/aggregator leads with a source page: {len(todo)}")
        report, batch = [], []
        for k, r, url in todo:
            time.sleep(C.FETCH_PAUSE)
            c = card_from(r, url)
            d = fetch_agg.fetch_detail(c)
            label = dict(type=r.get("g_type") or "service_rfp_eoi", ngo_can_bid=r.get("g_ngo") or "maybe", ches_fit=r.get("g_fit"), needs_fcra=r.get("g_fcra"), reason=r.get("g_reason") or "")
            L = rules.make_lead(c, d, label, today)
            if not d:
                L["closing"] = r.get("closing")
            run.attach_notice(L, d)
            L["kind"], L["first_seen"] = r.get("kind"), r.get("first_seen") or r.get("first_alert") or L["first_seen"]
            L["days_left"] = rules.days_left(L.get("closing"), today)
            batch.append((k, r, L))
            log(f"[regrade] read {r.get('title', '')[:70]} | notice: {L.get('notice_how') or 'NOT READ ' + L.get('notice_error', '')}")
        verdicts, q = judge.critic_pass([L for _, _, L in batch], log=log)
        if q:
            log("[regrade] Gemini quota hit: leads without a verdict keep their old grade")
        for k, r, L in batch:
            v = verdicts.get(str(L["id"]))
            row = dict(key=k, title=(r.get("title") or "")[:140], url=L["url"], old=r.get("prio"), notice=L.get("notice_how") or "not read: " + L.get("notice_error", ""),
                       emd=L.get("emd"), closing=L.get("closing"))
            if v is None:
                row.update(new=r.get("prio"), why="no critic verdict (kept old grade)")
                report.append(row)
                continue
            if rules.emd_blocks(L):
                row.update(new="removed", why=f"EMD payable ({L.get('emd')})")
                if not args.dry_run:
                    st.setdefault("removed", {})[k] = dict(st["leads"].pop(k), removed_reason=f"EMD payable ({L.get('emd')}); found on regrade {today}")
                report.append(row)
                continue
            rec = rules.grade(L, v, today)
            if rec is None:
                row.update(new="removed", why=f"critic: ches_can_apply={v['ches_can_apply']}, work_kind={v['work_kind']}: {v.get('verdict_reason', '')}")
                if not args.dry_run:
                    st.setdefault("removed", {})[k] = dict(st["leads"].pop(k), removed_reason="regrade " + row["why"])
            else:
                row.update(new=rec["prio"], why=rec.get("fit", ""), main_purpose=v.get("main_purpose"), risks=rec.get("risks", [])[:4])
                if not args.dry_run:
                    keep = {x: r[x] for x in ("first_alert", "sent_on", "closing_history") if x in r}
                    rec["urls"] = list(dict.fromkeys((r.get("urls") or []) + rec.get("urls", [])))
                    rec["regraded"] = dict(on=today.isoformat(), old=r.get("prio"))
                    st["leads"][k] = dict(rec, **keep)
            report.append(row)
        json.dump(report, open(os.path.join(day_dir, "regrade.json"), "w"), indent=1)
        if not args.dry_run:
            S.save(st)
        moved = [x for x in report if x["old"] != x["new"]]
        log(f"[regrade] done: {len(report)} leads, {len(moved)} changed grade" + (" (dry run, nothing saved)" if args.dry_run else ""))
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
