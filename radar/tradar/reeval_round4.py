"""Round 4 (23 Nov 2026): re-apply the GET ON THE LIST scope rule to every stored lead that carries open_empanelment (rules.empanelment_scope).
A panel that names NGO-type bidders or is a service CHES does stays; every other panel gets empanelment_not_ches (day file only).
  python -m tradar.reeval_round4 --dry-run     (lists old -> new, saves nothing)
  python -m tradar.reeval_round4               (backs up state, applies). Nothing is deleted or regraded; only the two flags change."""
import argparse
import datetime as dt
import os
import shutil

from . import config as C, rules, run
from . import state as S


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
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-empanelment-scope.json"))
        from . import render
        keep, out, moves = [], [], []
        for k, L in st["leads"].items():
            if L.get("prio") in ("A", "B", "C") and not L.get("dismissed") and (L.get("closing") or "9999") >= today.isoformat():     # round 5: non-CHES work, old -> new bucket
                old_sec = next((n for n, xs in render.partition([dict(L, late=False)])[0].items() if xs), "?")
                reason = rules.not_ches_work(L)
                if bool(reason) != bool(L.get("not_ches_work")) and not a.dry_run:
                    L["not_ches_work"] = reason
                if reason:
                    moves.append((L.get("prio"), old_sec, "not_ches_work", reason, (L.get("title") or "")[:95]))
            if not (L.get("open_empanelment") or L.get("empanelment_not_ches")):
                continue
            scope = rules.empanelment_scope(L)
            old = "GET ON THE LIST" if L.get("open_empanelment") else "day file (not CHES)"
            (keep if scope else out).append((old, scope, (L.get("title") or "")[:100], (L.get("closing") or "")))
            if not a.dry_run:
                L["open_empanelment"], L["empanelment_scope"], L["empanelment_not_ches"] = bool(scope), scope, not scope
        for lab, rows in (("STAYS in GET ON THE LIST", keep), ("MOVES to day file: empanelment, not CHES work", out)):
            print(f"== {lab} ({len(rows)})")
            for old, scope, t, c in rows:
                print(f"  [{scope or '-':7}] was {old:20} closes {c or '?':10} {t}")
        print(f"== NOT CHES WORK (round 5): {len(moves)} open A/B/C leads move to the day file")
        for pr, old, new, why, t in moves:
            print(f"  {pr} {old:14} -> {new} ({why}) | {t}")
        if not a.dry_run:
            S.save(st)
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    raise SystemExit(main())
