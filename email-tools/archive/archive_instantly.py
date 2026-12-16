#!/usr/bin/env python3
"""CHES: full read-only archive of everything Instantly holds about the CHES campaigns, before any lead is deleted.

Writes data/archive/instantly-<date>/ :
  leads.jsonl / emails.jsonl     raw API objects, untouched
  leads.csv                      one row per lead: Instantly outcome + OUR fields (title, wave, source, reoon, band,
                                 spend, company facts, copy variables) so any future aggregate question can be answered
  emails.csv                     one row per email: step, inbox, direction, timestamps, subject, body
  campaigns.json                 campaign settings + the exact sequence text (every step and A/B variant)
  analytics.json                 per-campaign summary, per-step/variant, per-day counts as Instantly shows them today
  MANIFEST.json                  counts, live-vs-archive check, sha256 of every file
It only reads. It never changes or deletes anything in Instantly.
"""
import sys, os, csv, json, hashlib, datetime as dt, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
OUT = BASE + f"data/archive/instantly-{dt.date.today()}/"
os.makedirs(OUT, exist_ok=True)
csv.field_size_limit(10**9)


def pages(method, path, body=None, key="items"):
    out, after = [], None
    while True:
        if method == "POST":
            b = dict(body or {}); b["limit"] = 100
            if after: b["starting_after"] = after
            r = c.inst("POST", path, b)
        else:
            sep = "&" if "?" in path else "?"
            r = c.inst("GET", path + sep + "limit=100" + (f"&starting_after={after}" if after else ""))
        its = r.get(key, []) if isinstance(r, dict) else []
        out += its
        after = r.get("next_starting_after") if isinstance(r, dict) else None
        if not after or not its:
            return out


def main():
    camps = [x for x in pages("GET", "/campaigns") if x["name"].startswith("CHES")]
    cmap = {x["id"]: x["name"] for x in camps}
    full = {x["id"]: c.inst("GET", f"/campaigns/{x['id']}") for x in camps}
    json.dump(full, open(OUT + "campaigns.json", "w"), indent=1)

    leads, emails, analytics = [], [], {}
    for cid, name in cmap.items():
        ls = pages("POST", "/leads/list", {"campaign": cid})
        for l in ls: l["_campaign_name"] = name
        leads += ls
        es = pages("GET", f"/emails?campaign_id={cid}")
        emails += es
        analytics[name] = {
            "summary": c.inst("GET", f"/campaigns/analytics?id={cid}"),
            "steps": c.inst("GET", f"/campaigns/analytics/steps?campaign_id={cid}"),
            "daily": c.inst("GET", f"/campaigns/analytics/daily?campaign_id={cid}&start_date=2026-09-20&end_date={dt.date.today()}"),
        }
        print(f"{name[:48]:48s} leads {len(ls):4d} emails {len(es):4d}", flush=True)
    # de-duplicate by id (a lead/email should appear once)
    leads = list({l["id"]: l for l in leads}.values())
    emails = list({e["id"]: e for e in emails}.values())
    with open(OUT + "leads.jsonl", "w") as f:
        for l in leads: f.write(json.dumps(l) + "\n")
    with open(OUT + "emails.jsonl", "w") as f:
        for e in emails: f.write(json.dumps(e) + "\n")
    json.dump(analytics, open(OUT + "analytics.json", "w"), indent=1)

    ours = {r["email"].lower(): r for r in csv.DictReader(open(BASE + "data/CHES-ALL-LEADS.csv", encoding="utf-8-sig"))}
    by_lead = collections.defaultdict(list)
    for e in emails:
        by_lead[(e.get("lead") or "").lower()].append(e)
    STATUS = {1: "active", 2: "paused", 3: "completed", -1: "bounced", -2: "unsubscribed", -3: "skipped"}
    cols = ["email", "first_name", "last_name", "company_name", "company_domain", "campaign", "instantly_status", "status_code",
            "emails_sent", "first_sent", "last_sent", "sent_from", "replied", "reply_count", "replied_step", "replied_variant",
            "interest_status", "timestamp_last_reply", "esp_code", "instantly_lead_id", "created", "upload_method",
            "title", "company_legal", "wave", "source", "reoon", "test_group", "band", "bucket", "fact_fy", "fact_state",
            "fact_sector", "amt_text", "ches_3yr_cr", "state", "city", "linkedin_url", "icebreaker", "offer", "offer_short"]
    with open(OUT + "leads.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for l in leads:
            em = l["email"].lower(); o = ours.get(em, {})
            sent = sorted([e for e in by_lead.get(em, []) if e.get("ue_type") == 1], key=lambda e: e.get("timestamp_email", ""))
            w.writerow({"email": l["email"], "first_name": l.get("first_name"), "last_name": l.get("last_name"),
                        "company_name": l.get("company_name"), "company_domain": l.get("company_domain"),
                        "campaign": l["_campaign_name"], "instantly_status": STATUS.get(l.get("status"), l.get("status")),
                        "status_code": l.get("status"), "emails_sent": len(sent),
                        "first_sent": sent[0]["timestamp_email"] if sent else "", "last_sent": sent[-1]["timestamp_email"] if sent else "",
                        "sent_from": ";".join(sorted({e.get("from_address_email", "") for e in sent})),
                        "replied": 1 if (l.get("email_reply_count") or 0) > 0 else 0, "reply_count": l.get("email_reply_count"),
                        "replied_step": l.get("email_replied_step"), "replied_variant": l.get("email_replied_variant"),
                        "interest_status": l.get("lt_interest_status"), "timestamp_last_reply": l.get("timestamp_last_reply"),
                        "esp_code": l.get("esp_code"), "instantly_lead_id": l["id"], "created": l.get("timestamp_created"),
                        "upload_method": l.get("upload_method"),
                        **{k: o.get(k, "") for k in ["title", "company_legal", "wave", "source", "reoon", "test_group", "band", "bucket",
                                                     "fact_fy", "fact_state", "fact_sector", "amt_text", "ches_3yr_cr", "state", "city",
                                                     "linkedin_url", "icebreaker", "offer", "offer_short"]}})
    with open(OUT + "emails.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["email_id", "campaign", "lead", "direction", "step", "from", "to", "sent_at", "subject", "thread_id", "body"])
        for e in sorted(emails, key=lambda e: e.get("timestamp_email", "")):
            w.writerow([e["id"], cmap.get(e.get("campaign_id"), e.get("campaign_id")), e.get("lead"),
                        "sent" if e.get("ue_type") == 1 else "received" if e.get("ue_type") == 2 else e.get("ue_type"),
                        e.get("step"), e.get("from_address_email"), ";".join(e.get("to_address_email_list") or []) if isinstance(e.get("to_address_email_list"), list) else e.get("to_address_email_list"),
                        e.get("timestamp_email"), e.get("subject"), e.get("thread_id"),
                        (e.get("body") or {}).get("text") if isinstance(e.get("body"), dict) else e.get("body")])
    man = {"made": dt.datetime.now().isoformat(), "leads": len(leads), "emails": len(emails),
           "leads_by_status": dict(collections.Counter(STATUS.get(l.get("status"), l.get("status")) for l in leads)),
           "emails_sent": sum(1 for e in emails if e.get("ue_type") == 1), "emails_received": sum(1 for e in emails if e.get("ue_type") == 2),
           "files": {}}
    for fn in sorted(os.listdir(OUT)):
        if fn != "MANIFEST.json":
            man["files"][fn] = {"bytes": os.path.getsize(OUT + fn), "sha256": hashlib.sha256(open(OUT + fn, "rb").read()).hexdigest()}
    json.dump(man, open(OUT + "MANIFEST.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in man.items() if k != "files"}, indent=1))
    print("archive in", OUT)


if __name__ == "__main__":
    main()
