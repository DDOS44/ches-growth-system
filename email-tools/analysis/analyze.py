#!/usr/bin/env python3
"""CHES campaign analysis, 19 Nov 2026. Read-only: uses raw/ pulled from Instantly plus the 16 Oct + 21 Oct archives and the reply log.
Prints tables and writes results.json. Unit of analysis = PEOPLE (distinct recipients), not sends."""
import os
import json, csv, glob, collections, math, datetime as dt, re, random, sys
csv.field_size_limit(10**9)
B = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
R = B + "data/analysis-2026-11-19/raw/"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ts = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))

sent = json.load(open(R + "emails_sent.json"))
recv = json.load(open(R + "emails_received.json"))
live = json.load(open(R + "leads_live.json"))
camps = {x["id"]: x["name"] for x in json.load(open(R + "campaigns.json"))}
an = {x["campaign_id"]: x for x in json.load(open(R + "analytics.json"))}
short = lambda n: ("Resurface" if "Resurface" in n else n.replace("CHES ", "").replace("R1 - ", "R1 ").replace("R2 - ", "R2 "))
cname = lambda cid: short(camps.get(cid, "?"))

# ---------- lead attributes: archives (16 Oct, 21 Oct) then live payload ----------
attrs = {}
for p in sorted(glob.glob(B + "data/archive/instantly-*/leads.csv")):
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        attrs[r["email"].lower()] = r
live_by = {}
for l in live:
    em = l["email"].lower(); live_by[em] = l
    a = attrs.setdefault(em, {"email": em})
    for k, v in (l.get("payload") or {}).items():
        if k in ("bucket", "ches_3yr_cr", "fact_state", "fact_sector", "wave", "test_group", "fact_fy") and not a.get(k):
            a[k] = v
    a.setdefault("campaign", l.get("_campaign_name"))
# 19 Nov (later): backfill empty fields from every older CHES lead file on disk (master, send lists, load snapshots,
# lead registry). The archives alone left title/source/reoon empty for ~46%; these files cover 1,788 of 1,791.
FILL = {"title": ("title", "job title", "job_title", "designation"), "source": ("source",), "reoon": ("reoon", "reoon_status"),
        "test_group": ("test_group",), "wave": ("wave",), "ches_3yr_cr": ("ches_3yr_cr",), "state": ("state",),
        "company_legal": ("company_legal",), "bucket": ("bucket",)}
for p in sorted(glob.glob(B + "data/**/*.csv", recursive=True)):
    if "analysis-2026-11-19" in p:
        continue
    try:
        rd = csv.DictReader(open(p, encoding="utf-8-sig", errors="replace"))
        cols = {c.lower(): c for c in (rd.fieldnames or [])}
        ek = next((cols[c] for c in ("email", "email address", "work email") if c in cols), None)
        if not ek:
            continue
        for r in rd:
            em = (r.get(ek) or "").lower().strip()
            if not em:
                continue
            a = attrs.setdefault(em, {"email": em})
            for k, names in FILL.items():
                if not (a.get(k) or "").strip():
                    v = next(((r.get(cols[n]) or "").strip() for n in names if n in cols and (r.get(cols[n]) or "").strip()), "")
                    if v:
                        a[k] = v
    except Exception:
        pass

# ---------- people contacted ----------
by_lead = collections.defaultdict(list)
for e in sent:
    em = (e.get("lead") or (e.get("to_address_email_list") or "").split(",")[0]).lower()
    if em: by_lead[em].append(e)
for v in by_lead.values(): v.sort(key=lambda x: x["timestamp_created"])
people = {}
for em, es in by_lead.items():
    f = es[0]
    var = (f.get("step") or "0_0_0").split("_")
    people[em] = dict(email=em, n_sent=len(es), first_ts=ts(f["timestamp_created"]), camp=cname(f.get("campaign_id")), cid=f.get("campaign_id"),
                      mailbox=f.get("eaccount"), variant=var[2] if len(var) > 2 else "0", dom=em.split("@")[-1])
print("sends:", len(sent), "| people contacted:", len(people), "| companies (domains):", len({p["dom"] for p in people.values()}))

# ---------- bounces: live status -1 + archives status_code -1 ----------
bounced = {em for em, l in live_by.items() if l.get("status") == -1}
for p in glob.glob(B + "data/archive/instantly-*/leads.csv"):
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        if str(r.get("status_code")) == "-1": bounced.add(r["email"].lower())
bounced &= set(people)
print("bounced people matched to sends:", len(bounced), "| Instantly analytics bounced total:", sum(x["bounced_count"] for x in an.values()))

# ---------- replies: received emails tied to a lead, minus noise ----------
NOISE = re.compile(r"mailer-daemon|postmaster|noreply|no-reply|google\.com$")
log = list(csv.DictReader(open(B + "data/replies-log.csv", encoding="utf-8-sig")))
cat_by_from, cat_by_dom = {}, {}
for r in log:
    if r["event"] in ("drafted", "logged"):
        f = (r["lead_email"] or "").lower()
        c_ = r["category"] if r["event"] == "drafted" else "OOO"
        cat_by_from.setdefault(f, c_); cat_by_dom.setdefault(f.split("@")[-1], c_)
resp = {}
for e in sorted(recv, key=lambda x: x["timestamp_created"]):
    f = (e["from_address_email"] or "").lower(); lead = (e.get("lead") or "").lower()
    if not lead or NOISE.search(f) or lead not in people: continue
    d = resp.setdefault(lead, dict(lead=lead, first=ts(e["timestamp_created"]), n=0, from_=f, step=e.get("step")))
    d["n"] += 1
for lead, d in resp.items():
    d["cat"] = cat_by_from.get(d["from_"]) or cat_by_dom.get(lead.split("@")[-1]) or "UNLOGGED"
    p = people[lead]
    d["at_email"] = sum(1 for x in by_lead[lead] if ts(x["timestamp_created"]) < d["first"])
    d["days"] = (d["first"] - p["first_ts"]).total_seconds() / 86400
print("people who replied (any kind, desk-logged or not):", len(resp), "| Instantly reply_count_unique total:", sum(x["reply_count_unique"] for x in an.values()))
print("reply categories:", dict(collections.Counter(d["cat"] for d in resp.values())))
HUMAN = {"POSITIVE", "QUESTION", "REFERRAL", "NOT_NOW", "OTHER", "UNLOGGED"}   # OOO excluded
human = {k: d for k, d in resp.items() if d["cat"] in HUMAN}
ENGAGED = {"POSITIVE", "QUESTION"}

# ---------- stats helpers ----------
def wilson(k, n, z=1.96):
    if n == 0: return (0, 0)
    p = k / n; d = 1 + z * z / n
    c_ = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c_ - h), min(1, c_ + h))
def pct(k, n): return f"{(100 * k / n):.1f}%" if n else "-"
def ci(k, n): lo, hi = wilson(k, n); return f"{100*lo:.1f}-{100*hi:.1f}%"
random.seed(7)
def p_b_better(ka, na, kb, nb, N=100000):
    return sum(random.betavariate(1 + kb, 1 + nb - kb) > random.betavariate(1 + ka, 1 + na - ka) for _ in range(N)) / N

def table(title, keyfn, minn=1):
    g = collections.defaultdict(lambda: [0, 0, 0, 0, 0])   # contacted, bounced, delivered, human replies, engaged
    for em, p in people.items():
        k = keyfn(em, p)
        if k is None: continue
        r = g[k]; r[0] += 1; b = em in bounced; r[1] += b; r[2] += (not b)
        if em in human: r[3] += 1; r[4] += human[em]["cat"] in ENGAGED
    print(f"\n== {title} ==")
    print(f"{'segment':34} {'ppl':>5} {'bnc':>4} {'bnc%':>6} {'deliv':>5} {'human':>5} {'reply%/deliv':>12} {'95% CI':>11} {'engaged':>7}")
    out = {}
    for k, r in sorted(g.items(), key=lambda kv: -kv[1][0]):
        if r[0] < minn: continue
        print(f"{str(k)[:34]:34} {r[0]:>5} {r[1]:>4} {pct(r[1], r[0]):>6} {r[2]:>5} {r[3]:>5} {pct(r[3], r[2]):>12} {ci(r[3], r[2]):>11} {r[4]:>7}")
        out[str(k)] = r
    return out

res = {}
res["campaign"] = table("BY CAMPAIGN", lambda em, p: p["camp"])
res["mailbox"] = table("BY SENDING MAILBOX (first email)", lambda em, p: (p["mailbox"] or "?").split("@")[0] + "@" + (p["mailbox"] or "?").split("@")[-1][:14])
wk = lambda em, p: (p["first_ts"].astimezone(IST).date() - dt.timedelta(days=p["first_ts"].astimezone(IST).weekday())).isoformat()
res["cohort"] = table("BY FIRST-SEND WEEK (Monday)", wk)
A = lambda em, k: (attrs.get(em) or {}).get(k) or "unknown"
res["bucket"] = table("BY CSR THEME BUCKET (what they funded)", lambda em, p: A(em, "bucket"), 5)
res["state"] = table("BY STATE OF THEIR CSR FILING", lambda em, p: A(em, "fact_state"), 15)
res["source"] = table("BY LEAD SOURCE", lambda em, p: A(em, "source"), 5)
res["reoon"] = table("BY REOON VERDICT", lambda em, p: A(em, "reoon"), 5)
res["wave"] = table("BY WAVE", lambda em, p: A(em, "wave"), 5)
def spend(em, p):
    try: v = float(A(em, "ches_3yr_cr"))
    except Exception: return "unknown"
    return "<0.5 cr" if v < 0.5 else "0.5-2 cr" if v < 2 else "2-10 cr" if v < 10 else "10+ cr"
res["spend"] = table("BY THEIR 3-YEAR CSR SPEND (ches_3yr_cr, crore)", spend, 5)
def title_tier(em, p):
    t = (A(em, "title") or "").lower()
    if any(w in t for w in ("csr", "sustainab", "esg", "foundation", "social")): return "CSR/ESG/Foundation role"
    if any(w in t for w in ("managing director", "chairman", "ceo", "founder", "president", "director", "owner", "md")): return "MD/Director/Founder"
    if any(w in t for w in ("secretary", "compliance", "legal")): return "Company secretary/compliance"
    if t == "unknown": return "unknown"
    return "other"
res["title"] = table("BY TITLE TIER", title_tier, 5)
# company-level
dom_contacted = collections.defaultdict(set)
for em, p in people.items(): dom_contacted[p["dom"]].add(em)
dom_resp = {p["dom"] for em, p in people.items() if em in human}
dom_eng = {p["dom"] for em, p in people.items() if em in human and human[em]["cat"] in ENGAGED}
print(f"\n== COMPANY LEVEL == companies contacted {len(dom_contacted)} | with a human reply {len(dom_resp)} ({pct(len(dom_resp), len(dom_contacted))}) | with an engaged reply {len(dom_eng)} ({pct(len(dom_eng), len(dom_contacted))}) | contacts per company avg {len(people)/len(dom_contacted):.2f}")
multi = [d for d, s in dom_contacted.items() if len(s) >= 2]
print("companies with 2+ contacts:", len(multi), "| replied:", sum(1 for d in multi if d in dom_resp))

# ---------- steps ----------
print("\n== SENDS AND REPLIES BY STEP ==")
steps = collections.Counter((e.get("step") or "0_0_0").split("_")[1] for e in sent)
rep_step = collections.Counter(str(d["at_email"]) for d in human.values())
for s in sorted(steps):
    n = steps[s]; k = rep_step.get(str(int(s) + 1), 0)
    print(f"email {int(s)+1}: sends {n:>5} | first human replies landed here {k:>3} | per 1,000 sends {1000*k/n:.1f}")
print("total human repliers:", len(human), "| share that replied to email 1:", pct(rep_step.get('1', 0), len(human)), "| Instantly benchmark says 58% on email 1")
# ---------- A/B variant (step-1 copy) ----------
print("\n== A/B STEP-1 VARIANT (v0 long personalised vs v1 short) ==")
for cp in ("R1 CSR Owners", "R2 Executives", "R2 Company Secretaries", "R1 Compliance"):
    pc = [(em, p) for em, p in people.items() if p["camp"] == cp]
    arm = collections.defaultdict(lambda: [0, 0, 0])
    for em, p in pc:
        if em in bounced: continue
        a = arm[p["variant"]]; a[0] += 1; a[1] += em in human; a[2] += (em in human and human[em]["cat"] in ENGAGED)
    if len(arm) < 2: print(cp, "-> single variant", dict(arm)); continue
    a0, a1 = arm["0"], arm["1"]
    print(f"{cp:26} v0 {a0[1]}/{a0[0]} ({pct(a0[1], a0[0])}) | v1 {a1[1]}/{a1[0]} ({pct(a1[1], a1[0])}) | P(v1 better)={p_b_better(a0[1], a0[0], a1[1], a1[0]):.2f} | engaged v0 {a0[2]} v1 {a1[2]}")
# ---------- reply timing ----------
print("\n== WHEN PEOPLE REPLY ==")
days = sorted(d["days"] for d in human.values())
print("days from first send to first reply: median %.1f | within 1 day %s | within 3 days %s | after 7 days %s" % (days[len(days)//2] if days else 0, pct(sum(d <= 1 for d in days), len(days)), pct(sum(d <= 3 for d in days), len(days)), pct(sum(d > 7 for d in days), len(days))))
wd = collections.Counter(d["first"].astimezone(IST).strftime("%a") for d in human.values())
print("reply weekday (IST):", dict(wd))
sent_wd = collections.Counter(ts(e["timestamp_created"]).astimezone(IST).strftime("%a") for e in sent if (e.get("step") or "0_0_0").split("_")[1] == "0")
print("email-1 sends by weekday (IST):", dict(sent_wd))
# ---------- bounce deep dive ----------
print("\n== BOUNCE DEEP DIVE ==")
doms = collections.Counter(people[e]["dom"] for e in bounced)
print("top bounced domains:", doms.most_common(8))
print("bounced after email 1 only (n_sent==1):", sum(people[e]["n_sent"] == 1 for e in bounced), "of", len(bounced))
# ---------- ramp ----------
print("\n== DAILY SENDING (IST) ==")
perday = collections.Counter(ts(e["timestamp_created"]).astimezone(IST).date().isoformat() for e in sent)
days_sorted = sorted(perday)
print("first send", days_sorted[0], "| last", days_sorted[-1], "| active days", len(days_sorted), "| avg/day", round(len(sent) / len(days_sorted)), "| max/day", max(perday.values()))
json.dump({"people": len(people), "sends": len(sent), "bounced": len(bounced), "human": len(human), "categories": dict(collections.Counter(d["cat"] for d in resp.values())),
           "human_list": [{"lead": k, "cat": v["cat"], "campaign": people[k]["camp"], "at_email": v["at_email"], "days": round(v["days"], 1)} for k, v in human.items()]},
          open(B + "data/analysis-2026-11-19/results.json", "w"), indent=1, default=str)
