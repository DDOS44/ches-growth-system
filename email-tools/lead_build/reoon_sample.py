#!/usr/bin/env python3
"""Re-verify a 150-address sample of the 449 held (catch_all / unknown) contacts on Reoon."""
import os
import csv, json, random, re, time, urllib.parse, urllib.request, collections

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
KEY = re.search(r"^CHES_REOON=(.+)$", open(BASE + ".env").read(), re.M).group(1).strip()
csv.field_size_limit(10**8)

rows = list(csv.DictReader(open(BASE + "data/CHES-MASTER-contacts-FULLDATA.csv", encoding="utf-8", errors="ignore")))
held = [r for r in rows if r.get("reoon_status") in ("catch_all", "unknown") and r.get("email")]
random.seed(23)
sample = random.sample(held, 150)


def verify(email):
    url = ("https://emailverifier.reoon.com/api/v1/verify?"
           + urllib.parse.urlencode({"email": email, "key": KEY, "mode": "power"}))
    for _ in range(3):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=60).read())
        except Exception:
            time.sleep(2)
    return {"status": "error"}


out, new = [], collections.Counter()
for i, r in enumerate(sample, 1):
    res = verify(r["email"])
    st = res.get("status", "error")
    new[f"{r['reoon_status']} -> {st}"] += 1
    out.append({"email": r["email"], "company": r.get("company"), "role": r.get("role"),
                "old_status": r["reoon_status"], "new_status": st,
                "is_safe": res.get("is_safe_to_send"), "deliverable": res.get("is_deliverable")})
    if i % 30 == 0:
        print(f"  {i}/150 checked")
    time.sleep(0.15)

with open(BASE + "data/reoon-recheck-sample150.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)

safe = [o for o in out if o["new_status"] == "safe"]
print("\n=== REOON RE-CHECK, 150 of 449 ===")
for k, v in new.most_common():
    print(f"   {k:<28} {v}")
print(f"\nRECOVERED as safe: {len(safe)} of 150  ({len(safe)*100//150}%)")
print(f"extrapolated to all 449: about {round(len(safe)/150*449)} usable addresses")
byold = collections.Counter(o["old_status"] for o in safe)
print("   of the recovered:", dict(byold))
