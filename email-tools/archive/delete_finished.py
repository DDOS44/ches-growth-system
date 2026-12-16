#!/usr/bin/env python3
"""Delete FINISHED never-replied CHES leads from Instantly to free contact slots (cap 1,000), after a preflight that aborts on any doubt.
21 Oct 2026 version of delete_completed.py (that one has a 550-700 candidate window for the 16 Oct run). Same rules, new archive + sheet.

Deletable = status completed(3) with no reply/interest/last-reply, OR bounced(-1). NEVER: replied, interest-tagged, skipped/paused(-3) colleagues,
company with any reply, void company, anyone the reply desk touched, anyone not in the verified archive + Google Sheet.
Usage: delete_finished.py --preflight | --go
"""
import os
import sys, csv, json, time, glob, collections, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reply_desk"))
import ches_replies as c

B = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
A = B + "data/archive/instantly-2026-10-21/"
LOG = A + "deleted-leads.jsonl"
SHEET = os.environ.get("CHES_ARCHIVE_SHEET", "")
csv.field_size_limit(10**9)
GO = "--go" in sys.argv


def pages(body):
    out, after = [], None
    while True:
        b = dict(body); b["limit"] = 100
        if after: b["starting_after"] = after
        r = c.inst("POST", "/leads/list", b); its = r.get("items", [])
        out += its; after = r.get("next_starting_after")
        if not after or not its: return out


fail = []
camps = [x for x in c.inst("GET", "/campaigns?limit=100")["items"] if x["name"].startswith("CHES")]
live = []
for x in camps:
    for l in pages({"campaign": x["id"]}): l["_c"] = x["name"]; live.append(l)
print("live leads in CHES campaigns:", len(live))

arch = {r["email"].lower(): r for r in csv.DictReader(open(A + "leads.csv", encoding="utf-8-sig"))}
# sent emails across ALL archives (16 Oct + 21 Oct): the 21 Oct export does not re-attribute older emails of leads already backed up on 16 Oct
_seen, sent = set(), collections.Counter()
for _p in sorted(glob.glob(B + "data/archive/instantly-*/emails.csv")):
    for r in csv.DictReader(open(_p, encoding="utf-8-sig")):
        if r["direction"] == "sent" and r["email_id"] not in _seen:
            _seen.add(r["email_id"]); sent[r["lead"].lower()] += 1
r = subprocess.run([(os.environ.get("GWS_BIN") or "gws"), "sheets", "spreadsheets", "values", "get", "--params",
                    json.dumps({"spreadsheetId": SHEET, "range": "'Leads'!A2:A3000"})], capture_output=True, text=True)
sheet = {v[0].lower() for v in json.loads(r.stdout[r.stdout.find("{"):]).get("values", []) if v}
print("archive rows:", len(arch), "| sheet rows:", len(sheet))
if len(sheet) < 990 or len(arch) < 990: fail.append("sheet/archive unreadable or short")

touched = set()
for row in csv.DictReader(open(B + "data/replies-log.csv", encoding="utf-8-sig")):
    touched.add((row.get("lead_email") or "").lower())
st = json.load(open(B + "data/replies-state.json"))
for p in st.get("pending", {}).values(): touched.add((p.get("lead") or "").lower())
void_dom = {d for v in json.load(open(B + "data/void-companies.json"))["companies"] for d in v["domains"]}
replied_cos = {l.get("company_name") for l in live if (l.get("email_reply_count") or 0) > 0}
replied_doms = {l["email"].split("@")[1].lower() for l in live if (l.get("email_reply_count") or 0) > 0}
hold = json.load(open(B + "data/probe-hold.json"))   # a parked colleague's probe must stay until it has been judged

cand, why = [], collections.Counter()
for l in live:
    em = l["email"].lower(); dom = em.split("@")[1]
    s = l.get("status")
    if s not in (3, -1): why["not finished/bounced"] += 1; continue
    if (l.get("email_reply_count") or 0) > 0 or l.get("lt_interest_status") not in (None, 0) or l.get("timestamp_last_reply"):
        why["reply/interest"] += 1; continue
    if em in touched: why["in reply desk"] += 1; continue
    if dom in void_dom: why["void (keep for record)"] += 1; continue
    if l.get("company_name") in replied_cos or dom in replied_doms: why["company/domain has a reply"] += 1; continue
    if dom in hold and any(h["probe"].lower() == em for h in [hold[dom]]): why["probe with parked colleagues"] += 1; continue
    if em not in arch: why["NOT IN ARCHIVE"] += 1; continue
    if em not in sheet: why["NOT IN SHEET"] += 1; continue
    if s == 3 and sent[em] < 2: why["completed but <2 emails archived"] += 1; continue
    cand.append(l)
print("excluded:", dict(why))
print("candidates:", len(cand), "| by status/campaign:", dict(collections.Counter((("bounced" if l["status"] == -1 else "completed"), l["_c"][-22:]) for l in cand)))
print("contacts after delete would be about:", len(live) - len(cand))
if why["NOT IN ARCHIVE"] or why["NOT IN SHEET"]: fail.append("some finished leads are missing from archive/sheet")
if not (90 <= len(cand) <= 130): fail.append(f"candidate count {len(cand)} outside expected 90-130")
if fail:
    print("PREFLIGHT FAIL:", fail); sys.exit(1)
print("PREFLIGHT PASS")
if not GO: sys.exit(0)

hdr = {k: v for k, v in c.IH.items() if k.lower() != "content-type"}
done = 0
for i in range(0, len(cand), 50):
    for l in cand[i:i + 50]:
        res = c.http("DELETE", f"https://api.instantly.ai/api/v2/leads/{l['id']}", None, hdr, 60)
        ok = isinstance(res, dict) and "ERR" not in res
        open(LOG, "a").write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "email": l["email"], "id": l["id"], "campaign": l["_c"], "ok": ok, "res": str(res)[:120]}) + "\n")
        done += ok
        if not ok: print("delete failed", l["email"], res); sys.exit(1)
        time.sleep(0.15)
    time.sleep(5)
    print(f"batch {i // 50 + 1}: deleted {done} so far", flush=True)
print("DONE deleted", done)
