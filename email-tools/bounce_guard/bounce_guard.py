#!/usr/bin/env python3
"""CHES bounce guard: protects the sending reputation of the CHES campaigns. Runs hourly from launchd.

Why it exists (16 Oct 2026): CSR Owners was auto-paused twice by Instantly's bounce protection. The bounces
were clustered by DOMAIN (hdbfs.com 5/5, idfcfirstbank.com 5/5, capgemini.com 4/4 ...), not random bad
addresses, so one bounce at a domain is a signal about everyone else at that domain.

Rules
  1. DOMAIN RULE: a domain with >=2 bounced leads and >=50% of its contacted leads bounced is "bad".
     Every lead still waiting at a bad domain is block-listed (individual emails, reversible: delete the
     block-list entry; ids are logged in data/bad-domain-blocks.jsonl). Bad domains are written to
     data/bad-domains.json so any new lead build can exclude them.
  2. RATE ALERT: if bounces in the last 72h exceed 4% of the emails sent in the last 72h (min 60 sends),
     WhatsApp the alert chat (once per 12h).
  3. PAUSE ALERT: if a main campaign is not Active (status 1) or Completed (3), WhatsApp once per change.
     -2 = Instantly bounce protection, 2 = paused, -1 = accounts unhealthy.

It never deletes a lead, never sends an email, never un-pauses a campaign. --dry-run prints and changes nothing.
State: data/bounce-guard-state.json   Run log: ~/.ches-bounce-guard.log
"""
import sys, os, json, fcntl, time, datetime as dt, collections

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c   # reuses its Instantly + WhatsApp helpers; importing does not run the reply desk

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
STATE = BASE + "data/bounce-guard-state.json"
BAD = BASE + "data/bad-domains.json"
BLOCKLOG = BASE + "data/bad-domain-blocks.jsonl"
MAIN = {"<CSR_OWNERS_CAMPAIGN_ID>": "CSR Owners",
        "<COMPLIANCE_CAMPAIGN_ID>": "Compliance",
        "<ROUTERS_CAMPAIGN_ID>": "Routers"}
try:  # R2 campaigns (21 Oct 2026): watched exactly like the main three
    import json as _j
    _r2 = _j.load(open(BASE + "data/r2-campaign-ids.json"))
    MAIN.update({cid: nm for nm, cid in _r2.items()})
    R2_IDS = set(_r2.values())
except Exception:
    R2_IDS = set()
STATUS = {1: "Active", 2: "Paused", 3: "Completed", -1: "Accounts unhealthy", -2: "Bounce protection pause", -99: "Account suspended"}
DRY = "--dry-run" in sys.argv


def say(msg):
    print(msg, flush=True)
    if not DRY:
        c.wa(msg)


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"blocked": [], "campaign_status": {}, "last_rate_alert": 0}


def all_leads(cid):
    out, after = [], None
    while True:
        body = {"campaign": cid, "limit": 100}
        if after:
            body["starting_after"] = after
        r = c.inst("POST", "/leads/list", body)
        its = r.get("items", []) if isinstance(r, dict) else []
        out += its
        after = r.get("next_starting_after") if isinstance(r, dict) else None
        if not after or not its:
            return out


def main():
    lock = open("/tmp/ches_bounce_guard.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    s = load_state()
    now = dt.datetime.now(dt.timezone.utc)

    # ---- 3. pause alert
    camps = {x["id"]: x for x in c.inst("GET", "/campaigns?limit=100").get("items", [])}
    for cid, name in MAIN.items():
        st = camps.get(cid, {}).get("status")
        if st is None:
            continue
        if s["campaign_status"].get(cid) != st:
            if st not in (1, 3) and not (st == 0 and cid in R2_IDS):   # an R2 draft (not launched yet) is not an incident
                say(f"⚠️ Campaign {name} is not sending: {STATUS.get(st, st)} (status {st}). Check Instantly.")
            elif s["campaign_status"].get(cid) not in (None, 1, 3):
                say(f"✅ Campaign {name} is back to {STATUS.get(st, st)}.")
            if not DRY:
                s["campaign_status"][cid] = st

    # ---- 1. domain rule
    dom = collections.defaultdict(lambda: [0, 0])
    waiting, bounced_recent = [], 0
    seen_live = set()
    for cid, name in MAIN.items():
        for it in all_leads(cid):
            seen_live.add(it["email"].lower())
            d = it["email"].split("@")[1].lower()
            if it.get("timestamp_last_contact"):
                dom[d][0] += 1
                if it.get("status") == -1:
                    dom[d][1] += 1
                    ts = dt.datetime.fromisoformat(it["timestamp_updated"].replace("Z", "+00:00"))
                    if now - ts <= dt.timedelta(hours=72):
                        bounced_recent += 1
            if it.get("status") == 1:
                waiting.append((name, it["email"].lower(), d))
    # leads deleted from Instantly (to free contact slots) still count: add them back from the archive(s),
    # otherwise a domain with 2 bounces and 3 delivered-then-deleted leads would look like 2/2 = 100% bounced.
    import glob, csv as _csv
    live = set()
    for path in sorted(glob.glob(BASE + "data/archive/instantly-*/leads.csv")):
        for r in _csv.DictReader(open(path, encoding="utf-8-sig")):
            em = r["email"].lower()
            if em in seen_live or em in live:
                continue
            live.add(em)
            d = em.split("@")[1]
            if int(r.get("emails_sent") or 0) > 0:
                dom[d][0] += 1
                if str(r.get("status_code")) == "-1":
                    dom[d][1] += 1
    bad = {d: v for d, v in dom.items() if v[1] >= 2 and v[1] / v[0] >= 0.5}
    new_blocks = [w for w in waiting if w[2] in bad and w[1] not in s["blocked"]]
    if new_blocks:
        res = c.inst("POST", "/block-lists-entries/bulk-create", {"bl_values": [w[1] for w in new_blocks]}) if not DRY else {}
        if not DRY:
            with open(BLOCKLOG, "a") as f:
                f.write(json.dumps({"at": now.isoformat(), "emails": [w[1] for w in new_blocks], "res": res}) + "\n")
            s["blocked"] += [w[1] for w in new_blocks]
        say("🛡 Bounce guard blocked %d waiting lead(s) at bouncing domains: %s" %
            (len(new_blocks), ", ".join(sorted({w[2] for w in new_blocks}))))
    if not DRY:
        json.dump({"updated": now.isoformat(),
                   "rule": ">=2 bounces and >=50% of contacted leads bounced",
                   "domains": {d: {"contacted": v[0], "bounced": v[1]} for d, v in sorted(bad.items())}},
                  open(BAD, "w"), indent=1)

    # ---- 2. rate alert (last 72h)
    end = dt.date.today(); start = end - dt.timedelta(days=3)
    daily = c.inst("GET", f"/campaigns/analytics/daily?start_date={start}&end_date={end}")
    rows = daily if isinstance(daily, list) else daily.get("items", [])
    sent = sum(r.get("sent", 0) for r in rows)
    rate = bounced_recent / sent if sent else 0
    print(f"{now:%Y-%m-%d %H:%M} bad domains {len(bad)}, waiting {len(waiting)}, new blocks {len(new_blocks)}, "
          f"72h bounces {bounced_recent} / sent {sent} = {rate:.1%}", flush=True)
    if sent >= 60 and rate > 0.04 and time.time() - s.get("last_rate_alert", 0) > 12 * 3600:
        say(f"⚠️ CHES bounce rate is {rate:.1%} over the last 72h ({bounced_recent} bounces / {sent} sent). "
            f"Safe level is under 3%. Instantly may auto-pause a campaign.")
        if not DRY:
            s["last_rate_alert"] = time.time()
    if not DRY:
        json.dump(s, open(STATE, "w"), indent=1)

    # ---- 4. domain probe: release parked colleagues whose domain's probe landed (see ches_domain_probe)
    try:
        sys.path.insert(0, BASE + "tools/ches_domain_probe")
        import domain_probe
        domain_probe.tick()
    except Exception as e:
        print("domain probe tick failed:", e, flush=True)

    # ---- 5. late replies from leads deleted out of Instantly (see late_reply_watch.py)
    try:
        sys.path.insert(0, BASE + "tools/ches_bounce_guard")
        import late_reply_watch
        late_reply_watch.run(dry=DRY)
    except Exception as e:
        print("late reply watch failed:", e, flush=True)


if __name__ == "__main__":
    main()
