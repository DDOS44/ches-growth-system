"""Re-run eligibility on every OPEN stored lead that has notice text (full text from data/docs/ when stored), after a facts change.
Lists every status change old -> new. A lead that becomes FAIL moves to NOT ELIGIBLE; a FAIL that no longer fails is re-graded from its stored
critic verdict. Either way it is queued for ONE 'CORRECTION' line. Takes the lock, backs up state.  python -m tradar.reeval [--dry-run]"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys

from . import config as C, eligibility, facts, rules, run
from . import state as S


def full_text(r):
    p = r.get("notice_path")
    if p and os.path.exists(p):
        return open(p, encoding="utf-8").read()
    return r.get("notice_text") or ""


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
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-reeval-{facts.version()}.json"))
        rows = []
        for k, r in list(st["leads"].items()):
            if (r.get("closing") or "9999") < today.isoformat():
                continue
            t = full_text(r)
            if not t:
                continue
            el = eligibility.evaluate(t)
            old, new = r.get("eligibility") or "not_evaluated", el["status"]
            old_gaps, new_gaps = (r.get("elig") or {}).get("gaps", []), el["gaps"]
            old_reasons = (r.get("elig") or {}).get("reasons", [])
            if old == new and old_gaps == new_gaps and old_reasons == el["reasons"]:
                continue
            if old == new == "FAIL":                       # same verdict, new facts: refresh the reason text (it quotes CHES figures)
                r["elig"] = el
                r["fail_reason"] = "; ".join(el["reasons"][:2])
                r["risks"] = list(el["reasons"])[:3]
                rows.append(dict(key=k, title=(r.get("title") or "")[:90], old=old, new=new, old_prio=r.get("prio"), new_prio=r.get("prio"), reasons=el["reasons"][:2], gaps=new_gaps, note="reason refreshed"))
                print(f"  FAIL reason refreshed | {(r.get('title') or '')[:70]} | {r['fail_reason'][:120]}")
                continue
            row = dict(key=k, title=(r.get("title") or "")[:90], old=old, new=new, old_prio=r.get("prio"), reasons=el["reasons"][:2], gaps=new_gaps)
            r["eligibility"], r["elig"] = new, el
            if new == "FAIL" and r.get("prio") != "FAIL":
                rec = rules.fail_record(r, today)
                rec["restored"] = f"correction: moved to NOT ELIGIBLE after the 20 Nov turnover facts fix"
                st["leads"][k] = rec
                st["sent"].pop(k, None)
                st.setdefault("restore_alerts", []).append(k)
            elif old == "FAIL" and new != "FAIL":
                rec = rules.grade(dict(r, eligibility=new), r.get("critic"), today) if r.get("kind") != "notice-board" else rules.grade_page(dict(r, eligibility=new), today)
                if rec:
                    rec["restored"] = "correction: no longer NOT ELIGIBLE after the 20 Nov turnover facts fix"
                    st["leads"][k] = rec
                    st["sent"].pop(k, None)
                    st.setdefault("restore_alerts", []).append(k)
            row["new_prio"] = st["leads"][k].get("prio")
            rows.append(row)
            print(f"  {row['old']} -> {row['new']} (prio {row['old_prio']} -> {row['new_prio']}) | {row['title'][:70]} | {'; '.join(row['reasons'])[:120]}")
        os.makedirs(os.path.join(C.DATA, "runs", today.isoformat()), exist_ok=True)
        json.dump(rows, open(os.path.join(C.DATA, "runs", today.isoformat(), "reeval.json"), "w"), indent=1)
        if not a.dry_run:
            S.save(st)
        print(f"done: {len(rows)} eligibility changes" + (" (dry run)" if a.dry_run else ""))
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
