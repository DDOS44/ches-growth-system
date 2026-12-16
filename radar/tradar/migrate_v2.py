"""One-off state migration v1 -> v2 for the 20 Nov EMD rule change (clash C05, C06, C31). Not part of the daily path.
  python -m tradar.migrate_v2 --dry-run   # prints what would change, writes nothing
  python -m tradar.migrate_v2             # takes the lock, backs up state, migrates, bumps version to 2
(a) Leads in st['removed'] whose EMD is at or below EMD_MAX_RS and still open: moved back to st['leads'], sent key cleared, queued for ONE 'restored' alert.
    The 16 Nov regrade stored the amount only in removed_reason ("EMD payable (22000)"), so the amount is read from there when the record says 'Ref. Documents'.
(b) Aggregator cards dropped by the old EMD gate (runs/*/funnel.json) whose amount is now allowed and which are still open: rebuilt from that day's
    agg_cards.json, removed from seen_cards (kept in st['dropped'] with the reason) and pushed into pending_cards with restored=... so they are judged again.
    Duplicates of a lead restored in (a), or of each other, are not queued (same closing date and >= 60% shared words).
Nothing is deleted. Every move is printed and written to data/runs/<today>/migrate_v2.json."""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys

from . import config as C, rules, run
from . import state as S

REASON = "EMD rule changed 20 Nov (small EMD up to Rs {:,} is now shown)"


def amount_of(rec):
    """Effective EMD assessment of a removed record: its own emd field, else the amount in removed_reason."""
    a = rules.emd_assess(rec)
    if a["kind"] == "unknown":
        m = re.search(r"EMD payable \(([^)]+)\)", rec.get("removed_reason") or "")
        if m:
            a = rules.emd_assess(dict(rec, emd=m.group(1)))
    return a


def similar(a, b, min_j=0.6):            # 0.6: creche (0.71) and fisheries (0.6) merge; distinct sports empanelments (0.5) do not
    x, y = rules.toks(a), rules.toks(b)
    return bool(x and y) and len(x & y) / len(x | y) >= min_j


def plan(st, today):
    t = today.isoformat()
    restore = []
    for k, r in st.get("removed", {}).items():
        if "EMD" not in (r.get("removed_reason") or ""):
            continue                                            # removed for another reason (e.g. critic said CA-firm audit): stays removed
        a = amount_of(r)
        if not a["blocks"] and a["kind"] in ("amount", "none") and (r.get("closing") or "") >= t:
            restore.append((k, r, a))
    cards, seen_ids = [], set()
    kept_titles = [(r.get("closing") or "", r.get("title") or "") for _, r, _ in restore]
    for f in sorted(glob.glob(os.path.join(C.DATA, "runs", "*", "funnel.json"))):
        day = os.path.basename(os.path.dirname(f))
        try:
            agg = json.load(open(os.path.join(os.path.dirname(f), "agg_cards.json")))
        except (OSError, ValueError):
            agg = {}
        by_id = {str(c["id"]): c for cs in agg.values() for c in cs}
        for row in json.load(open(f)):
            if not str(row.get("outcome", "")).startswith("dropped: EMD"):
                continue
            a = rules.emd_assess({"emd": row.get("emd")})
            cid = str(row["id"])
            if a["blocks"] or (row.get("closing") or "") < t or cid in seen_ids:
                continue
            seen_ids.add(cid)
            c = by_id.get(cid)
            if not c:
                print(f"  ! card {cid} ({day}) not in that day's agg_cards.json: cannot rebuild, skipped")
                continue
            dup = next((ttl for cl, ttl in kept_titles if cl == row.get("closing") and similar(ttl, row["title"])), None)
            if dup:
                print(f"  = card {cid} is the same tender as '{dup[:60]}' (restored lead or card already queued): not queued")
                continue
            kept_titles.append((row.get("closing") or "", row["title"]))
            cards.append((day, dict(c, restored=REASON.format(C.EMD_MAX_RS)), a))
    return restore, cards


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    today = dt.date.today()
    if not args.dry_run and not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if st.get("version", 1) >= 2 and not args.dry_run:
            print("state is already version 2: nothing to do")
            return 0
        restore, cards = plan(st, today)
        print(f"(a) removed leads to restore: {len(restore)}")
        for k, r, a in restore:
            print(f"   {a['tag'][:34]:34} closes {r.get('closing')} | {(r.get('title') or '')[:80]}")
        print(f"(b) dropped cards to judge again: {len(cards)}")
        for day, c, a in cards:
            print(f"   {day} {a['tag'][:34]:34} closes {c.get('closes')} | {c['title'][:80]}")
        if args.dry_run:
            print("dry run: nothing written")
            return 0
        dst = os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-migrate-v2.json")
        S.save(st) if not os.path.exists(C.STATE_FILE) else None
        import shutil
        shutil.copy2(C.STATE_FILE, dst)
        alerts = st.setdefault("restore_alerts", [])
        for k, r, a in restore:
            rec = st["removed"].pop(k)
            rec.update(restored_on=today.isoformat(), restore_reason=REASON.format(C.EMD_MAX_RS), restored=REASON.format(C.EMD_MAX_RS),
                       emd_tag=a["tag"], emd_amount=a["rupees"], emd_source="removed_reason" if rules.emd_assess(rec)["kind"] == "unknown" else a["source"])
            st["leads"][k] = rec
            st["sent"].pop(k, None)
            alerts.append(k)
        for day, c, a in cards:
            cid = str(c["id"])
            st.setdefault("dropped", {})[cid] = dict(reason="EMD payable (old rule)", amount=c.get("emd") or a["rupees"], closing=c.get("closes", ""), first_seen=day,
                                                     title=c["title"][:200], url=c.get("url", ""), source=c.get("source", ""), requeued_on=today.isoformat())
            st["seen_cards"].pop(cid, None)
            st["pending_cards"].insert(0, c)
        st["version"] = 2
        S.save(st)
        log = dict(on=today.isoformat(), backup=dst, restored=[k for k, _, _ in restore], requeued=[str(c["id"]) for _, c, _ in cards])
        os.makedirs(os.path.join(C.DATA, "runs", today.isoformat()), exist_ok=True)
        json.dump(log, open(os.path.join(C.DATA, "runs", today.isoformat(), "migrate_v2.json"), "w"), indent=1)
        print(f"done: restored {len(restore)}, requeued {len(cards)}, version 2, backup {dst}")
        return 0
    finally:
        if not args.dry_run:
            run.release_lock()


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
