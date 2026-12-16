#!/usr/bin/env python3
"""Late-reply watch: catches replies from leads that were DELETED from Instantly (archived first).

Why: the reply desk only drafts replies whose email carries a CHES campaign_id. Once a lead is deleted, a late reply
might arrive without one and be skipped silently. This scans every received email in the CHES inboxes, and if the
sender is in an archive (data/archive/instantly-*/leads.csv) and the reply desk has not seen that email, it WhatsApps
the alert chat with sender, company and the first lines. Read-only. Called hourly from bounce_guard.py.
State: data/late-reply-state.json
"""
import os
import sys, glob, csv, json, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
STATE = BASE + "data/late-reply-state.json"
csv.field_size_limit(10**9)


def run(dry=False):
    arch = {}
    for p in glob.glob(BASE + "data/archive/instantly-*/leads.csv"):
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            arch[r["email"].lower()] = r
    if not arch:
        return
    try:
        s = json.load(open(STATE))
    except Exception:
        s = {"seen": []}
    desk = set(json.load(open(c.STATE)).get("seen", []))
    items, after = [], None
    for _ in range(10):
        q = "/emails?email_type=received&mode=emode_all&limit=50&min_timestamp_created=2026-10-17T00:00:00.000Z"
        if after: q += f"&starting_after={after}"
        r = c.inst("GET", q)
        items += r.get("items", []) if isinstance(r, dict) else []
        after = r.get("next_starting_after") if isinstance(r, dict) else None
        if not after: break
    for e in items:
        frm = (e.get("from_address_email") or "").lower()
        if e["id"] in s["seen"] or e["id"] in desk or frm not in arch:
            continue
        a = arch[frm]
        body = c.strip_quoted(c.plain((e.get("body") or {}).get("html") or (e.get("body") or {}).get("text") or ""))[:400]
        msg = (f"📬 Late reply from an ARCHIVED (deleted) lead, not drafted by the reply desk:\n"
               f"{a.get('first_name','')} {a.get('last_name','')} · {a.get('company_name','')} · {frm}\n"
               f"Inbox: {e.get('eaccount')} · Subject: {e.get('subject')}\n\n{body}")
        print(msg, flush=True)
        if not dry:
            c.wa(msg); s["seen"].append(e["id"])
    if not dry:
        s["seen"] = s["seen"][-2000:]
        json.dump(s, open(STATE, "w"))


if __name__ == "__main__":
    run(dry="--dry-run" in sys.argv)
