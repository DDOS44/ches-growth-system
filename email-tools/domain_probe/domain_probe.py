#!/usr/bin/env python3
"""CHES domain probe: emails ONE person per new domain first, releases the colleagues only if the probe lands.

Why (16 Oct 2026): CHES bounces cluster by domain (hdbfs.com 5/5, idfcfirstbank.com 5/5, capgemini.com 4/4 ...).
CSR people reply best (1.4%) but bounced 15%. Mailing five CSR people at one company on day one means a
domain that rejects us costs five bounces. The probe costs one.

Flow
  python3 domain_probe.py --stage leads.csv [--dry-run]
      leads.csv uses the CHES-ALL-LEADS.csv columns (email, first_name, last_name, company, company_legal, campaign,
      wave, icebreaker, offer, offer_short, programme_singular, programme_plural, state, ... ches_3yr_cr).
      Skips emails already in Instantly, domains in data/bad-domains.json and the void list. Per domain the best lead
      (CSR_OWNERS first, then biggest spend) is uploaded now as the probe; the rest are parked in data/probe-hold.json.
  python3 domain_probe.py --tick [--dry-run]       (run hourly by bounce_guard.py)
      A domain's parked leads are released when its probe was contacted >=48h ago and did not bounce and the domain is
      not bad. Release is staggered: at most ONE parked lead per company per 24h, so five colleagues never land together.
      If the probe bounced or the domain turned bad, the parked leads are dropped (data/probe-dropped.json), not sent.

It only uploads leads (the same call build_all_leads.py --upload makes) and never deletes anything.
State: data/probe-hold.json  data/probe-dropped.json   Log lines are printed (launchd writes ~/.ches-bounce-guard.log)
"""
import sys, os, re, csv, json, time, datetime as dt, collections

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
HOLD = BASE + "data/probe-hold.json"
DROPPED = BASE + "data/probe-dropped.json"
BAD = BASE + "data/bad-domains.json"
VOID = BASE + "data/void-companies.json"
CAMP = {"CSR_OWNERS": "<CSR_OWNERS_CAMPAIGN_ID>",
        "COMPLIANCE": "<COMPLIANCE_CAMPAIGN_ID>",
        "ROUTERS": "<ROUTERS_CAMPAIGN_ID>"}
try:  # R2 campaigns (21 Oct 2026): rows with campaign COMPANY_SECRETARIES / EXECUTIVES load into them
    CAMP.update({nm.upper().replace(" ", "_"): cid for nm, cid in json.load(open(BASE + "data/r2-campaign-ids.json")).items()})
except Exception:
    pass
VARS = ["icebreaker", "offer", "offer_short", "programme_singular", "programme_plural", "state",
        "fact_fy", "fact_state", "fact_sector", "amt_text", "ches_3yr_cr", "band", "bucket", "test_group", "wave"]
PROBE_WAIT_H = 48
STAGGER_H = 24
DRY = "--dry-run" in sys.argv
csv.field_size_limit(10**9)


def jload(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def upload(o):
    body = {"campaign": CAMP.get((o.get("campaign") or "CSR_OWNERS").upper(), CAMP["CSR_OWNERS"]), "email": o["email"],
            "first_name": o.get("first_name", ""), "last_name": o.get("last_name", ""),
            "company_name": o.get("company", ""), "skip_if_in_workspace": True,
            "custom_variables": {k: o.get(k, "") for k in VARS}}
    if DRY:
        print("  [dry] would upload", o["email"])
        return True
    res = c.inst("POST", "/leads", body)
    if isinstance(res, dict) and "ERR" in res:
        print("  upload error", o["email"], res)
        return False
    return True


def find_lead(email):
    r = c.inst("POST", "/leads/list", {"search": email, "limit": 5})
    for it in (r.get("items", []) if isinstance(r, dict) else []):
        if it.get("email", "").lower() == email.lower():
            return it
    return None


def stage(path):
    bad = set(jload(BAD, {}).get("domains", {}))
    void_dom = {d.lower() for v in jload(VOID, {}).get("companies", []) for d in v.get("domains", [])}
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    hold = jload(HOLD, {})
    import glob
    archived = set()   # everyone ever archived out of Instantly: never re-upload them by accident
    for p in glob.glob(BASE + "data/archive/instantly-*/leads.csv"):
        archived |= {r["email"].lower() for r in csv.DictReader(open(p, encoding="utf-8-sig"))}
    by = collections.defaultdict(list)
    skipped = collections.Counter()
    for o in rows:
        em = o["email"].strip().lower()
        d = em.split("@")[1]
        if d in bad:
            skipped["bad domain"] += 1; continue
        if d in void_dom:
            skipped["void"] += 1; continue
        if d in hold:
            skipped["domain already staged"] += 1; continue
        if em in archived:
            skipped["already emailed (in archive)"] += 1; continue
        if not DRY and find_lead(em):
            skipped["already in Instantly"] += 1; continue
        by[d].append(o)
    probes = 0
    for d, os_ in by.items():
        os_.sort(key=lambda o: (0 if (o.get("campaign") or "").upper() == "CSR_OWNERS" else 1,
                                -float(o.get("ches_3yr_cr") or 0)))
        probe, rest = os_[0], os_[1:]
        if upload(probe):
            probes += 1
            hold[d] = {"probe": probe["email"].lower(), "staged_at": time.time(), "held": rest, "last_release": 0}
    if not DRY:
        json.dump(hold, open(HOLD, "w"), indent=1)
    print(f"staged {probes} probes across {len(by)} domains, parked {sum(len(v['held']) for v in hold.values())} colleagues; skipped {dict(skipped)}")


def tick():
    hold = jload(HOLD, {})
    if not hold:
        return
    bad = set(jload(BAD, {}).get("domains", {}))
    dropped = jload(DROPPED, [])
    now = time.time()
    released = dropped_n = 0
    for d in list(hold):
        h = hold[d]
        if not h["held"]:
            hold.pop(d); continue
        lead = find_lead(h["probe"])
        if d in bad or (lead and lead.get("status") == -1):
            dropped += [{"domain": d, "email": o["email"], "reason": "probe bounced or domain bad", "at": now} for o in h["held"]]
            dropped_n += len(h["held"]); hold.pop(d)
            continue
        lc = (lead or {}).get("timestamp_last_contact")
        if not lc:
            continue
        age_h = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(lc.replace("Z", "+00:00"))).total_seconds() / 3600
        if age_h < PROBE_WAIT_H or (now - h.get("last_release", 0)) < STAGGER_H * 3600:
            continue
        # one lead per company per release: pick the first parked lead whose company has not just been released
        nxt = h["held"][0]
        if upload(nxt):
            h["held"].pop(0); h["last_release"] = now; released += 1
    if not DRY:
        json.dump(hold, open(HOLD, "w"), indent=1)
        json.dump(dropped, open(DROPPED, "w"), indent=1)
    if released or dropped_n:
        print(f"domain probe: released {released} colleague(s), dropped {dropped_n} (probe bounced / domain bad)")


if __name__ == "__main__":
    if "--stage" in sys.argv:
        stage(sys.argv[sys.argv.index("--stage") + 1])
    elif "--tick" in sys.argv:
        tick()
    else:
        print(__doc__)
