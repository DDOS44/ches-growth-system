"""Send a message held by `run --hold-send` (the operator reviews it first), then mark its leads sent and save state. One writer: takes the radar lock.
  python -m tradar.send_held [--date YYYY-MM-DD]"""
import argparse
import datetime as dt
import json
import os
import sys

from . import config as C, notify, run
from . import facts
from . import state as S


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    held = os.path.join(C.DATA, "outbox", f"held-{a.date}.json")
    if not os.path.exists(held):
        print(f"no held message at {held}")
        return 1
    if not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        h = json.load(open(held))
        if h.get("stale"):                           # round 5 (25 Nov): a held message marked stale is never sent
            print(f"REFUSED: {held} is marked stale ({h['stale']}). Build a fresh message instead.")
            return 3
        bad = [w for w in facts.retired_text() if any(w in m for m in h["msgs"] + h.get("msgs_full", []))]
        if bad:                                      # 20 Nov: a stale fact almost went out; refuse loudly instead
            print(f"REFUSED: held message contains retired fact text {bad}. Run python -m tradar.reeval and python -m tradar.rerender_held --from-state first.")
            return 2
        st = S.load()
        for k in h["keys"]:
            st["sent"].setdefault(k, a.date)
        st["restore_alerts"] = [k for k in st.get("restore_alerts", []) if k not in h["keys"]]     # delivered corrections/restores leave the queue
        S.save(st)                                   # save before sending (C32)
        for m in h["msgs"]:
            notify.deliver(m, kind="msg")
        if h.get("pdf") and os.path.exists(h["pdf"]):          # round 6 (S4): the one-page report goes first, the long day file after it
            notify.send_document(h["pdf"], f"CHES radar {a.date}: one-page report")
        if h.get("attach"):
            notify.send_document(h["html"], f"Tender radar {a.date}: full detail")
        os.replace(held, held.replace(".json", ".sent.json"))
        print(f"sent {len(h['msgs'])} parts; {len(h['keys'])} leads marked sent")
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
