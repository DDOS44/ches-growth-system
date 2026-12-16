"""Round 4 (23 Nov 2026): scan the whole ledger for the same tender saved under several records (community radio RFP: BidAssist + TenderDetail + DevNet board)
using rules.same_rfp_no_emd and the older EMD / word rules. Lists EVERY pair before anything is applied.
  python -m tradar.merge_scan                    (list only, writes data/runs/<today>/merge_scan.json, saves nothing)
  python -m tradar.merge_scan --apply KEY1,KEY2  (apply only the listed 'other' keys; backs up state first; nothing is deleted: the other record moves to st['removed'])"""
import argparse
import datetime as dt
import json
import os
import shutil

from . import config as C, rules, run
from . import state as S


def richness(L):
    """Which record to keep: dated beats undated, aggregator beats board, then a read notice, then the longer url list."""
    return (bool(L.get("closing")), L.get("kind") == "aggregator", bool(L.get("notice_text")), len(L.get("urls") or []))


def scan(st, today):
    keys = [k for k, L in st["leads"].items() if not L.get("dismissed")]
    pairs = []
    for i, ka in enumerate(keys):
        for kb in keys[i + 1:]:
            A, B = st["leads"][ka], st["leads"][kb]
            ok, why = rules.same_rfp_no_emd(A, B)
            if not ok:
                a, b = rules.toks(A.get("description") or A.get("title")), rules.toks(B.get("description") or B.get("title"))
                if A.get("closing") == B.get("closing") and a and b:
                    if rules.cross_aggregator_same(A, B, a, b):
                        ok, why = True, "cross-aggregator: same closing, EMD, state, issuer type (round 3 rule)"
                    elif len(a & b) / len(a | b) >= 0.5 and not rules.distinct_services(a, b):
                        ok, why = True, "same closing and >= 50% shared words (older rule)"
            if ok:
                keep, other = (ka, kb) if richness(A) >= richness(B) else (kb, ka)
                openish = (st["leads"][keep].get("closing") or "9999") >= today.isoformat() or not st["leads"][keep].get("closing")
                pairs.append(dict(keep=keep, other=other, why=why, open=openish, keep_title=(st["leads"][keep].get("title") or "")[:90], other_title=(st["leads"][other].get("title") or "")[:90],
                                  keep_src=st["leads"][keep].get("source"), other_src=st["leads"][other].get("source"),
                                  keep_closing=st["leads"][keep].get("closing"), other_closing=st["leads"][other].get("closing")))
    return pairs


def apply_merge(st, keep, other, today):
    o = st["leads"].pop(other)
    K = st["leads"][keep]
    K["urls"] = list(dict.fromkeys((K.get("urls") or [K.get("url")]) + (o.get("urls") or [o.get("url")])))
    if not K.get("closing") and o.get("closing"):
        K["closing"] = o["closing"]
    st["removed"][other] = dict(o, removed_reason=f"merged into {keep} (same RFP, round 4 merge scan) on {today}")
    if other in st["sent"] and keep not in st["sent"]:
        st["sent"][keep] = st["sent"][other]
    st["sent"].pop(other, None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", default="")
    a = ap.parse_args(argv)
    today = dt.date.today()
    if not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        pairs = scan(st, today)
        run.write_day_json(today, "merge_scan.json", pairs)
        for p in pairs:
            print(f"{'OPEN ' if p['open'] else 'closed'} keep [{p['keep_src']} {p['keep_closing']}] {p['keep_title']}\n       other [{p['other_src']} {p['other_closing']}] {p['other_title']}\n       why: {p['why']}\n       other key: {p['other']}")
        print(f"{len(pairs)} pair(s)")
        if a.apply:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-merge-scan.json"))
            todo = {x.strip() for x in a.apply.split(",") if x.strip()}
            n = 0
            for p in pairs:
                if p["other"] in todo and p["other"] in st["leads"] and p["keep"] in st["leads"]:
                    apply_merge(st, p["keep"], p["other"], today)
                    n += 1
            S.save(st)
            print(f"applied {n} merge(s)")
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    raise SystemExit(main())
