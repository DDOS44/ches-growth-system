"""Round 9 item 2 (2 Dec 2026, the operator): GST alone is a note, never a gap or a downgrade. Re-grades every OPEN lead whose evaluation or critic carried a GST need.
Usage: python -m tradar.reeval_round9 [--dry-run]. Backs up state first. Prints every lead whose grade or card changes, old -> new. Takes the radar lock."""
import argparse
import datetime as dt
import json
import os
import shutil
import sys

from . import config as C, eligibility, rules, run
from .rules import GST_NOTE
from . import state as S


def touches_gst(r):
    el = r.get("elig") or {}
    return ("GST" in (el.get("gaps") or []) or any(str(c.get("label", "")).startswith("GST") for c in el.get("criteria") or [])
            or any(rules.GST_ONLY.search(str(n)) for n in (r.get("needs") or [])) or any(rules.GST_ONLY.search(str(n)) for n in ((r.get("critic") or {}).get("needs_we_lack") or [])))


def card_line(r):
    from . import report_v3
    return report_v3.missing(r)


def legacy_missing(r):
    """The 'What is missing' text as the card showed it BEFORE round 9 (GST counted as missing)."""
    el = r.get("elig") or {}
    reasons, gaps = list(el.get("reasons") or []), list(el.get("gaps") or [])
    quotes = [q for q in (el.get("quotes") or []) if q]
    bits = []
    for i, g in enumerate((reasons or gaps)[:2]):
        bits.append(g + (f' — “{str(quotes[i]).replace(chr(10), " ")[:160]}”' if i < len(quotes) else ""))
    bits += [str(n)[:160] for n in (r.get("needs") or [])[:2]]
    return "; ".join(bits) or "No gap found in the notice."


def regrade(st, today, dry=False):
    """-> list of (title, old_prio, new_prio, old_missing, new_missing, old_status, new_status).
    A lead whose Python evaluation changes (GST was a counted criterion) is re-graded in full; a lead where only the critic listed GST in `needs` gets a light
    patch (GST need removed, note added) so no unrelated stale rule can move its grade."""
    out = []
    for k, r in st["leads"].items():
        d = rules.days_left(r.get("closing"), today)
        if d is None or d < 0 or not touches_gst(r):
            continue
        old_prio, old_status, old_missing = r.get("prio"), (r.get("elig") or {}).get("status"), legacy_missing(r)
        new_el = eligibility.drop_gst(r.get("elig") or {})
        if new_el != (r.get("elig") or {}) and old_prio != "FAIL" and old_status != "FAIL":
            new = dict(r, elig=new_el)
            rec = rules.grade(new, r.get("critic"), today)
            if rec is None:
                rec = dict(r, elig=new_el)
            rec.update({kk: r[kk] for kk in ("not_ches_work", "dismissed", "merged_from", "procuring_entity", "ubn", "open_how", "first_seen", "first_alert") if kk in r})
            if rec.get("prio") != old_prio and (rec.get("prio") == "C" and old_prio in ("A", "B")) and not new_el.get("status") in ("SHORT",):
                pass
        else:
            rec = dict(r, elig=new_el, needs=[n for n in (r.get("needs") or []) if not rules.GST_ONLY.search(str(n))],
                       risks=[x for x in (r.get("risks") or []) if not str(x).startswith("GST:")])
            if GST_NOTE not in rec["risks"]:
                rec["risks"].append(GST_NOTE)
        out.append(((r.get("what") or r.get("title") or "")[:70], old_prio, rec.get("prio"), old_missing, card_line(rec), old_status, (rec.get("elig") or {}).get("status")))
        if not dry:
            st["leads"][k] = rec
    return out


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
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-round9-gst.json"))
        rows = regrade(st, today, a.dry_run)
        for t, op, np_, om, nm, os_, ns in rows:
            tag = "GRADE CHANGED" if op != np_ else ("card changed" if om != nm or os_ != ns else "no change")
            print(f"[{tag}] {t}\n   grade {op} -> {np_} | status {os_} -> {ns}\n   missing: {om[:140]}\n        ->  {nm[:140]}")
        if not a.dry_run:
            S.save(st)
        print(f"{len(rows)} open leads touched by GST; {sum(1 for r in rows if r[1] != r[2])} grade changes; dry={a.dry_run}")
    finally:
        run.release_lock()
    return 0


if __name__ == "__main__":
    sys.exit(main())
