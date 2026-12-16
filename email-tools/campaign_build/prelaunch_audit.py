#!/usr/bin/env python3
"""Pre-launch audit of the CHES Instantly workspace. Read-only except deleting the labelled TEST campaigns."""
import os
import json, re, sys, urllib.request, urllib.error, collections

B = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
tok = re.search(r"^CHES_INSTANTLY=(.+)$", open(B + ".env").read(), re.M).group(1).strip()
H = {"Authorization": "Bearer " + tok, "Content-Type": "application/json",
     "User-Agent": "Mozilla/5.0 (Macintosh) Chrome/129"}


def call(m, p, b=None):
    r = urllib.request.Request("https://api.instantly.ai/api/v2" + p, method=m,
                               data=json.dumps(b).encode() if b is not None else None, headers=H)
    try:
        body = urllib.request.urlopen(r, timeout=90).read()
        return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        return {"ERR": e.code, "body": e.read().decode()[:200]}


CUSTOM = ("icebreaker", "offer", "offer_short", "state")
problems = []

# ---- 0. remove my labelled test campaigns ----
camps = call("GET", "/campaigns?limit=50")["items"]
tests = [c for c in camps if c["name"].startswith("CHES TEST")]
for c in tests:
    r = call("DELETE", "/campaigns/" + c["id"])
    print(f"deleted test campaign: {c['name']}  {'ERR ' + str(r['ERR']) if 'ERR' in r else 'ok'}")
real = [c for c in call("GET", "/campaigns?limit=50")["items"] if not c["name"].startswith("CHES TEST")]
print(f"\ncampaigns remaining: {len(real)}  ->  {[c['name'] for c in real]}")

# ---- 1. campaign settings + copy ----
print("\n=== CAMPAIGNS ===")
for c in real:
    f = call("GET", "/campaigns/" + c["id"])
    steps = f["sequences"][0]["steps"]
    sch = f["campaign_schedule"]["schedules"][0]
    days = [d for d, on in sch["days"].items() if on]
    print(f"\n{f['name']}  | status {f['status']} (0 = not running)")
    print(f"  schedule   {sch['timing']['from']}-{sch['timing']['to']} {sch['timezone']}  days {days} (1=Mon…5=Fri)")
    print(f"  inboxes    {len(f.get('email_list') or [])}  | campaign daily cap {f.get('daily_limit')}")
    print(f"  settings   stop_on_reply={f.get('stop_on_reply')} stop_for_company={f.get('stop_for_company')} "
          f"text_only={f.get('text_only')} open_tracking={f.get('open_tracking')} link_tracking={f.get('link_tracking')} "
          f"unsubscribe_header={f.get('insert_unsubscribe_header')} gap={f.get('email_gap')}+{f.get('random_wait_max')}min")
    for i, s in enumerate(steps, 1):
        for j, v in enumerate(s["variants"]):
            body = v.get("body") or ""
            vars_used = sorted(set(re.findall(r"\{\{(\w+)\}\}", body + v.get("subject", ""))))
            plain = re.sub(r"<[^>]+>", " ", body)
            flags = []
            if len(body) < 200: flags.append("BODY TOO SHORT/EMPTY")
            if "one-page" in plain.lower(): flags.append("OLD 'one-page' WORDING")
            if flags: problems.append(f"{f['name']} step{i} var{j}: {flags}")
            print(f"  step {i} (delay {s.get('delay')}d) variant {'AB'[j]}: body {len(body)} chars | "
                  f"subject '{v.get('subject') or '(same thread)'}' | vars {vars_used} {flags or '✅'}")
    if f["status"] != 0: problems.append(f"{f['name']} is not status 0")
    if f.get("stop_for_company") is not False: problems.append(f"{f['name']} stop_for_company not off")
    if not f.get("stop_on_reply"): problems.append(f"{f['name']} stop_on_reply off")
    if len(steps) != 2: problems.append(f"{f['name']} has {len(steps)} steps, expected 2")

# ---- 2. leads ----
print("\n=== LEADS ===")
total = 0
for c in real:
    leads, after = [], None
    while True:
        body = {"campaign": c["id"], "limit": 100}
        if after: body["starting_after"] = after
        r = call("POST", "/leads/list", body)
        leads += r.get("items", [])
        after = r.get("next_starting_after")
        if not after or not r.get("items"): break
    miss = collections.Counter()
    for l in leads:
        p = l.get("payload") or {}
        for k in CUSTOM:
            if not str(p.get(k) or "").strip(): miss[k] += 1
        if not (l.get("first_name") or "").strip(): miss["first_name"] += 1
        if not (l.get("company_name") or "").strip(): miss["company_name"] += 1
    emails = [l["email"].lower() for l in leads]
    dup = len(emails) - len(set(emails))
    status = collections.Counter(l.get("status") for l in leads)
    total += len(leads)
    print(f"{c['name']:<24} leads {len(leads):>3} | missing merge fields {dict(miss) or 'none ✅'} | "
          f"duplicate emails {dup} | lead status {dict(status)}")
    if miss: problems.append(f"{c['name']}: missing fields {dict(miss)}")
    if dup: problems.append(f"{c['name']}: {dup} duplicate emails")
print(f"total leads loaded: {total}")

# ---- 3. inboxes ----
print("\n=== INBOXES ===")
accts = call("GET", "/accounts?limit=50")["items"]
for a in accts:
    print(f"  {a['email']:<38} name='{a.get('first_name')} {a.get('last_name')}' status={a.get('status')} "
          f"warmup={a.get('warmup_status')} score={a.get('stat_warmup_score')} daily={a.get('daily_limit')}")
    if a.get("daily_limit") != 25: problems.append(f"{a['email']} daily_limit {a.get('daily_limit')}")
    if a.get("status") != 1: problems.append(f"{a['email']} not active")
print(f"daily sending capacity: {sum(a.get('daily_limit') or 0 for a in accts)} emails/day across {len(accts)} inboxes")

print("\n=== PROBLEMS ===")
print("\n".join(problems) if problems else "none — ready to activate")
