#!/usr/bin/env python3
"""Read-only, rate-limited (Instantly allows 20 requests/min) pull of every sent + received CHES email since 30 Sep 2026."""
import os
import sys, json, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c
OUT = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/data/analysis/raw/"
KEYS = ("id", "timestamp_created", "from_address_email", "to_address_email_list", "lead", "campaign_id", "eaccount", "step", "subject", "ue_type", "is_auto_reply", "i_status", "thread_id", "content_preview")
for kind in ("received", "sent"):
    out, after, page = [], None, 0
    while True:
        q = f"/emails?email_type={kind}&mode=emode_all&limit=100&min_timestamp_created=2026-09-30T00:00:00.000Z" + (f"&starting_after={after}" if after else "")
        for attempt in range(8):
            r = c.inst("GET", q)
            if isinstance(r, dict) and r.get("ERR") == 429:
                time.sleep(20); continue
            break
        if isinstance(r, dict) and "ERR" in r:
            print("FAILED", kind, page, r); sys.exit(1)
        its = r.get("items", []); out += its; page += 1
        after = r.get("next_starting_after")
        if page % 10 == 0: print(kind, page, len(out), flush=True)
        if not after or not its: break
        time.sleep(3.3)
    json.dump([{k: e.get(k) for k in KEYS} for e in out], open(OUT + f"emails_{kind}.json", "w"))
    print("SAVED", kind, len(out), flush=True)
print("DONE")
