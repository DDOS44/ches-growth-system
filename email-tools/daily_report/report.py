#!/usr/bin/env python3
"""CHES daily email-campaign report -> WhatsApp (the alert chat). Runs every 30 min from launchd.

Sends ONCE per day, after the 10:00-17:00 sending window: target 17:30 IST.
 - Machine off at 17:30 -> the next scheduler run sends it; the guard below prevents double sends.
 - Whole evening missed -> next morning (from 03:00) it sends YESTERDAY's report, then today's at 17:30.
 - WhatsApp down -> not marked as sent -> retried on the next run.
State: data/daily-report-state.json   Log: ~/.ches-daily-report.log
"""
import collections, csv, datetime as dt, fcntl, json, os, sys

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
sys.argv = sys.argv[:1] + [a for a in sys.argv[1:]]
sys.path.insert(0, BASE + "tools/ches_replies")
import ches_replies as c  # noqa: E402  (Instantly + WhatsApp helpers)

STATE = BASE + "data/daily-report-state.json"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SEND_AT = dt.time(17, 30)
CATCHUP_FROM = dt.time(3, 0)


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"sent": [], "bounced_snapshot": {}}


def utc_range(day):
    a = dt.datetime.combine(day, dt.time(0, 0), IST).astimezone(dt.timezone.utc)
    b = a + dt.timedelta(days=1)
    f = lambda x: x.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return f(a), f(b)


def emails(kind, day):
    lo, hi = utc_range(day)
    out, after = [], None
    for _ in range(20):
        q = f"/emails?email_type={kind}&mode=emode_all&limit=100&min_timestamp_created={lo}&max_timestamp_created={hi}"
        r = c.inst("GET", q + (f"&starting_after={after}" if after else ""))
        out += r.get("items", [])
        after = r.get("next_starting_after")
        if not after or not r.get("items"):
            break
    return out


def build(day, s):
    camps = [x for x in c.inst("GET", "/campaigns?limit=100").get("items", []) if x["name"].startswith("CHES")]
    if not camps:
        raise RuntimeError("Instantly returned no campaigns")
    name = {x["id"]: ("Resurface" if "Resurface" in x["name"] else x["name"].replace("CHES R1 - ", "").replace("CHES ", "")) for x in camps}
    an = c.inst("GET", "/campaigns/analytics?" + "&".join("ids=" + x["id"] for x in camps))
    tot = collections.Counter()
    for x in an:
        for k in ("leads_count", "contacted_count", "emails_sent_count", "reply_count_unique", "bounced_count", "unsubscribed_count"):
            tot[k] += x[k]
    sent = emails("sent", day)
    first = sum(1 for e in sent if e.get("step", "").startswith("0_0") and name.get(e.get("campaign_id")) not in ("Resurface", "Referrals"))
    follow = sum(1 for e in sent if e.get("step", "").startswith("0_1"))
    resurf = sum(1 for e in sent if name.get(e.get("campaign_id")) == "Resurface")
    refer = sum(1 for e in sent if name.get(e.get("campaign_id")) == "Referrals" and e.get("step", "").startswith("0_0"))
    leads = {r["email"].lower(): r for r in csv.DictReader(open(BASE + "data/CHES-ALL-LEADS.csv"))}
    recv = [e for e in emails("received", day) if (e.get("from_address_email") or "").lower() in leads]
    cats = collections.Counter()
    try:
        for r in csv.DictReader(open(BASE + "data/replies-log.csv")):
            if r["event"] == "drafted" and r["logged_at"].startswith(day.isoformat()):
                cats[r["category"]] += 1
    except Exception:
        pass
    prev = s["bounced_snapshot"].get("total")
    new_bounces = tot["bounced_count"] - prev if prev is not None else None
    pending = list(json.load(open(BASE + "data/replies-state.json")).get("pending", {}))
    br = (tot["bounced_count"] / tot["contacted_count"] * 100) if tot["contacted_count"] else 0
    rr = (tot["reply_count_unique"] / tot["contacted_count"] * 100) if tot["contacted_count"] else 0
    lines = [f"📊 *CHES email report — {day.strftime('%a %d %b')}*", "",
             f"*Sent that day:* {len(sent)}",
             f"• First emails: {first}", f"• Follow-ups: {follow}"]
    if resurf: lines.append(f"• Resurface (early-follow-up fix): {resurf}")
    if refer: lines.append(f"• Referral emails: {refer}")
    lines += ["", f"*Replies that day:* {len(recv)}" + (f" ({', '.join(f'{v} {k.lower()}' for k, v in cats.items())})" if cats else "")]
    if new_bounces is not None:
        lines.append(f"*New bounces:* {new_bounces}")
    lines += ["", "*Running totals*",
              f"• Contacted: {tot['contacted_count']} of {tot['leads_count']} leads",
              f"• Emails sent: {tot['emails_sent_count']}",
              f"• Replies: {tot['reply_count_unique']} ({rr:.1f}%)",
              f"• Bounces: {tot['bounced_count']} ({br:.1f}%)" + ("  ⚠️ above 3%" if br > 3 else ""),
              f"• Unsubscribes: {tot['unsubscribed_count']}"]
    lines.append("")
    lines.append(f"⏳ *Waiting for you:* {', '.join(pending)} (reply ok/edit/skip)" if pending else "✅ No replies waiting for approval")
    if day.weekday() == 5:
        lines.append("_Sunday is off; next sends Monday 10 AM._")
    return "\n".join(lines), tot["bounced_count"]


def main():
    lock = open("/tmp/ches_daily_report.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    now = dt.datetime.now(IST)
    today, yday = now.date(), now.date() - dt.timedelta(days=1)
    s = load()
    force = "--now" in sys.argv
    due = None
    if force or (now.time() >= SEND_AT and today.isoformat() not in s["sent"]):
        due = today
    elif now.time() >= CATCHUP_FROM and now.time() < SEND_AT and yday.isoformat() not in s["sent"] and s["sent"]:
        due = yday                                  # missed last evening entirely
    if not due:
        return
    msg, bounced = build(due, s)
    if due == yday:
        msg = msg.replace("*CHES email report", "*CHES email report (catch-up)")
    r = c.wa(msg)
    if not r.get("ok"):
        print(f"{now:%F %T} WhatsApp not ok -> will retry: {str(r)[:120]}", flush=True)
        return
    if not force:
        s["sent"] = (s["sent"] + [due.isoformat()])[-60:]
    s["bounced_snapshot"] = {"total": bounced, "at": now.isoformat()}
    json.dump(s, open(STATE, "w"), indent=1)
    print(f"{now:%F %T} sent report for {due}", flush=True)


if __name__ == "__main__":
    main()
