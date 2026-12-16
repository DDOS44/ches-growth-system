#!/usr/bin/env python3
"""Upload data/archive/instantly-<date>/ to ONE Google Sheet (tabs: Read me, Leads, Emails, Campaign stats, Sequences) with gws,
then read every tab back and compare it to the local files cell by cell. Prints PASS only if every row matches.
Creates a new spreadsheet each run; never edits or deletes anything else.   Usage: upload_to_sheet.py <archive dir>"""
import sys, os, csv, json, subprocess, datetime as dt, re

csv.field_size_limit(10**9)
A = sys.argv[1].rstrip("/") + "/"
GWS = (os.environ.get("GWS_BIN") or "gws")
NUM = {"emails_sent", "status_code", "replied", "reply_count", "ches_3yr_cr", "wave", "interest_status"}


def gws(args, body=None, params=None):
    cmd = [GWS] + args
    if params: cmd += ["--params", json.dumps(params)]
    if body is not None: cmd += ["--json", json.dumps(body)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    out = r.stdout
    i = out.find("{")
    try:
        return json.loads(out[i:])
    except Exception:
        raise SystemExit(f"gws failed: {' '.join(args)}\nstdout: {out[:400]}\nstderr: {r.stderr[:400]}")


def typed(header, row):
    out = []
    for h, v in zip(header, row):
        if h in NUM and v not in ("", None):
            try:
                out.append(float(v) if "." in v else int(v)); continue
            except ValueError:
                pass
        out.append(v)
    return out


def read_csv(p):
    rows = list(csv.reader(open(p, encoding="utf-8-sig")))
    return rows[0], [typed(rows[0], r) for r in rows[1:]]


leads_h, leads = read_csv(A + "leads.csv")
em_h, emails = read_csv(A + "emails.csv")
camps = json.load(open(A + "campaigns.json"))
ana = json.load(open(A + "analytics.json"))
man = json.load(open(A + "MANIFEST.json"))

# campaign stats rows: summary + per step/variant + per day
stats_h = ["campaign", "kind", "step", "variant", "date", "sent", "replies", "unique_replies", "new_leads_contacted", "extra"]
stats = []
for name, a in ana.items():
    s = a.get("summary")
    if isinstance(s, dict) and s:
        stats.append([name, "summary", "", "", "", s.get("emails_sent_count", ""), s.get("reply_count", ""), "", s.get("new_leads_contacted_count", ""),
                      json.dumps({k: s.get(k) for k in ("leads_count", "contacted_count", "bounced_count", "unsubscribed_count", "completed_count", "total_opportunities")})])
    for st in (a.get("steps") or []):
        stats.append([name, "step_variant", st.get("step"), st.get("variant"), "", st.get("sent"), st.get("replies"), st.get("unique_replies"), "", ""])
    d = a.get("daily")
    for r in (d if isinstance(d, list) else (d or {}).get("items", [])):
        stats.append([name, "daily", "", "", r.get("date"), r.get("sent"), r.get("replies"), r.get("unique_replies"), r.get("new_leads_contacted"), ""])
seq_h = ["campaign", "step", "variant", "delay_days_after", "subject", "body"]
seq = []
for cid, c in camps.items():
    for si, st in enumerate((c.get("sequences") or [{}])[0].get("steps", [])):
        for vi, v in enumerate(st.get("variants", [])):
            seq.append([c.get("name"), si, vi, st.get("delay"), v.get("subject"), v.get("body")])
readme = [["CHES Instantly archive", f"made {dt.datetime.now():%Y-%m-%d %H:%M} from {A}"],
          ["Purpose", "Full backup of every CHES lead and email in Instantly before any lead is deleted, so campaign performance can be analysed in aggregate later (by role, warmth band, A/B variant, inbox, wave, company spend)."],
          ["Leads tab", "One row per lead: Instantly outcome (status, replies, interest, bounce) plus our fields (title, wave, source, reoon, band, spend, company facts, copy variables)."],
          ["Emails tab", "One row per email: campaign, direction, step code (step_variant_x: 0_0_0 = step1 variant A, 0_0_1 = step1 variant B, 0_1_0 = step2), inbox, timestamps, subject, body."],
          ["Campaign stats tab", "Instantly's own summary, per step/variant and per-day counts as of the archive date."],
          ["Sequences tab", "Exact text of every step and A/B variant that was sent."],
          ["Counts at archive time", json.dumps({k: man[k] for k in ("leads", "emails", "leads_by_status", "emails_sent", "emails_received")})],
          ["Raw copies", "data/archive/instantly-2026-10-16/ on the operator's Mac (leads.jsonl, emails.jsonl = untouched API objects). sha256 in MANIFEST.json."]]

tabs = [("Read me", ["item", "detail"], readme), ("Leads", leads_h, leads), ("Emails", em_h, emails),
        ("Campaign stats", stats_h, stats), ("Sequences", seq_h, seq)]
props = []
for t, h, rows in tabs:
    props.append({"properties": {"title": t, "gridProperties": {"rowCount": max(len(rows) + 5, 20), "columnCount": max(len(h), 2) + 1, "frozenRowCount": 1}}})
VERIFY_ONLY = len(sys.argv) > 2 and sys.argv[2] == "--verify-only"
if VERIFY_ONLY:
    sid = sys.argv[3]
else:
    ss = gws(["sheets", "spreadsheets", "create"], body={"properties": {"title": f"CHES Instantly archive {dt.date.today()}"}, "sheets": props})
    sid = ss["spreadsheetId"]
    print("created", sid, ss.get("spreadsheetUrl"), flush=True)


def col(n):
    s = ""
    while n: n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s


for t, h, rows in ([] if VERIFY_ONLY else tabs):
    allrows = [h] + rows
    step = 60 if t in ("Leads", "Sequences") else 150
    for i in range(0, len(allrows), step):
        chunk = allrows[i:i + step]
        rng = f"'{t}'!A{i + 1}:{col(len(h))}{i + len(chunk)}"
        gws(["sheets", "spreadsheets", "values", "update"], params={"spreadsheetId": sid, "range": rng, "valueInputOption": "RAW"},
            body={"range": rng, "majorDimension": "ROWS", "values": chunk})
    print(f"wrote {t}: {len(rows)} rows", flush=True)

# ---- verify: read every tab back and compare to what we meant to write
ok = True
for t, h, rows in tabs:
    got = gws(["sheets", "spreadsheets", "values", "get"], params={"spreadsheetId": sid, "range": f"'{t}'!A1:{col(len(h))}{len(rows) + 1}",
                                                              "valueRenderOption": "UNFORMATTED_VALUE"}).get("values", [])
    want = [h] + rows
    bad = 0
    if len(got) != len(want):
        print(f"  {t}: ROW COUNT sheet {len(got)} vs local {len(want)}"); ok = False
    for g, w in zip(got, want):
        g = list(g) + [""] * (len(w) - len(g))
        for a, b in zip(g, w):
            bs = "" if b is None else str(b)
            if str(a).strip() != bs.strip() and not (isinstance(b, float) and abs(float(a) - b) < 1e-9):
                bad += 1
    print(f"  {t}: sheet rows {len(got)} | local rows {len(want)} | mismatched cells {bad}")
    ok = ok and bad == 0 and len(got) == len(want)
print("VERIFY:", "PASS" if ok else "FAIL", "| spreadsheet", sid)
if ok: open(A + "SHEET_ID.txt", "w").write(sid + "\n")
