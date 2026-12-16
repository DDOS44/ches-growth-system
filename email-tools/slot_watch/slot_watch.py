#!/usr/bin/env python3
"""CHES training campaign: Instantly slot watcher. Read-only on Instantly. WhatsApps the alert chat (CHES_ALERT_JID).
Written 24 Nov 2026 at the operator's request ("message me whenever the leads are done / we need to switch leads").

Alerts (each at most once per 24h, only between 10:00 and 20:00 IST):
  1. SWITCH: finished, never-replied leads in the CHES campaigns have grown by >= 100 since the baseline
     (baseline is reset each time you tell me the switch was done: --rebase). Means: time for archive + preflight + delete.
  2. SLOTS: free contact slots >= 150 AND the training wave is armed and not fully loaded (data/ches-training-wave-state.json).
It never loads, deletes or edits anything. State: data/ches-training-slotwatch-state.json
Usage: slot_watch.py [--dry-run] [--rebase] [--force]
"""
import sys, json, os, datetime as dt, fcntl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c

B = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/data/"
STATE, WAVE = B + "ches-training-slotwatch-state.json", B + "ches-training-wave-state.json"
CAP = 1000
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DRY, REBASE, FORCE = "--dry-run" in sys.argv, "--rebase" in sys.argv, "--force" in sys.argv


def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def live():
    out = []
    for x in c.inst("GET", "/campaigns?limit=100")["items"]:
        if not x["name"].startswith("CHES"):
            continue
        after = None
        while True:
            b = {"campaign": x["id"], "limit": 100}
            if after:
                b["starting_after"] = after
            r = c.inst("POST", "/leads/list", b)
            its = r.get("items", [])
            out += its
            after = r.get("next_starting_after")
            if not after or not its:
                break
    return out


def main():
    lock = open("/tmp/ches_training_slotwatch.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    now = dt.datetime.now(IST)
    leads = live()
    total = len(leads)
    finished = sum(1 for l in leads if l.get("status") in (3, -1) and (l.get("email_reply_count") or 0) == 0
                   and l.get("lt_interest_status") in (None, 0) and not l.get("timestamp_last_reply"))
    active = sum(1 for l in leads if l.get("status") == 1)
    free = CAP - total
    s = load(STATE, {})
    if REBASE or "baseline" not in s:
        s["baseline"] = finished
        s.setdefault("last", {})
    w = load(WAVE, {"armed": False, "loaded": 0, "total": 845})
    msgs = []
    last = s.setdefault("last", {})

    def due(k):
        t = last.get(k)
        return FORCE or not t or (now - dt.datetime.fromisoformat(t)).total_seconds() > 86400

    if finished - s["baseline"] >= 100 and due("switch"):
        msgs.append(("switch", f"*CHES leads: time to switch*\n{finished - s['baseline']} more finished, never-replied leads since the last switch "
                     f"(now {total} of {CAP} contacts, {active} still in a sequence). Say the word and I run the backup, preflight and delete, then load the next training wave."))
    if w.get("armed") and w["loaded"] < w["total"] and free >= 150 and due("slots"):
        msgs.append(("slots", f"*CHES leads: slots free*\n{free} free contact slots ({total} of {CAP} used, {active} in a sequence). "
                     f"Training leads loaded {w['loaded']} of {w['total']}. Next wave can go in."))
    print(f"{now:%F %T} total {total} free {free} active {active} finished {finished} baseline {s['baseline']} armed {w.get('armed')} -> {[k for k, _ in msgs]}", flush=True)
    if DRY:
        for _, m in msgs:
            print(m)
        return
    for k, m in msgs:
        if not (FORCE or 10 <= now.hour < 20):
            break
        r = c.wa(m)
        if r.get("ok"):
            last[k] = now.isoformat()
        else:
            print("WhatsApp not ok, will retry:", str(r)[:120], flush=True)
    json.dump(s, open(STATE, "w"), indent=1)


main()
