#!/usr/bin/env python3
"""Read-only pull of everything Instantly holds for the CHES campaigns (19 Nov 2026) into data/analysis-2026-11-19/raw/.
Only GET / read-style POST /leads/list calls. Changes nothing in Instantly."""
import sys, json, time, os, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c
OUT = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/data/analysis/raw/"
os.makedirs(OUT, exist_ok=True)

camps = [x for x in c.inst("GET", "/campaigns?limit=100")["items"] if x["name"].startswith("CHES")]
json.dump(camps, open(OUT + "campaigns.json", "w"))
print("campaigns:", len(camps), flush=True)

an = c.inst("GET", "/campaigns/analytics?" + "&".join("ids=" + x["id"] for x in camps))
json.dump(an, open(OUT + "analytics.json", "w"))
steps = {}
for x in camps:
    r = c.inst("GET", f"/campaigns/analytics/steps?campaign_id={x['id']}")
    steps[x["id"]] = r
json.dump(steps, open(OUT + "steps.json", "w"))
print("analytics + steps ok", flush=True)

def pages(path_fn, key="items", maxp=400):
    out, after = [], None
    for _ in range(maxp):
        r = c.inst("GET", path_fn(after)) if callable(path_fn) else None
        if "ERR" in r: print("ERR", r); break
        its = r.get(key, []); out += its
        after = r.get("next_starting_after")
        if not after or not its: break
    return out

for kind in ("sent", "received"):
    q = lambda after, kind=kind: f"/emails?email_type={kind}&mode=emode_all&limit=100&min_timestamp_created=2026-09-30T00:00:00.000Z" + (f"&starting_after={after}" if after else "")
    its = pages(q)
    slim = [{k: e.get(k) for k in ("id", "timestamp_created", "from_address_email", "to_address_email_list", "lead", "campaign_id", "eaccount", "step", "subject", "ue_type", "is_auto_reply", "i_status", "thread_id", "content_preview")} for e in its]
    json.dump(slim, open(OUT + f"emails_{kind}.json", "w"))
    print(kind, len(its), flush=True)

leads = []
for x in camps:
    after = None
    while True:
        b = {"campaign": x["id"], "limit": 100}
        if after: b["starting_after"] = after
        r = c.inst("POST", "/leads/list", b); its = r.get("items", [])
        for l in its: l["_campaign_name"] = x["name"]
        leads += its; after = r.get("next_starting_after")
        if not after or not its: break
json.dump(leads, open(OUT + "leads_live.json", "w"))
print("live leads", len(leads), flush=True)
print("DONE")
