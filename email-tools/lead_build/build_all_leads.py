#!/usr/bin/env python3
"""One master lead sheet for CHES round 1: every sendable lead, deduped, verified, personalised.

Sources
  round 1 (396)            data/CHES-ROUND1-merged.csv        already built; wave 1 is live in Instantly
  expansion                data/expand-ENRICHED.csv           Reoon result in data/reoon-529.checkpoint.json
  recovered unknowns (43)  data/reoon-recovered.csv           Reoon re-check said safe
  catch-all test (50)      data/CHES-MASTER-contacts-FULLDATA.csv, reoon_status == catch_all
Company facts come from round 1 where the company is already there, else from the raw MCA report
with the same rules round 1 used (CHES states, fit sectors, newest FY, 2023-24 or newer only).

Rules
  - a Reoon "safe" is final; never re-verified. unknown / invalid / role / disposable never load.
  - catch-alls load ONLY as the tagged 50-address test (test_group = catchall50).
  - one email = one lead; also one person (first + last + company) = one lead.
  - max 5 people per company; waves = one person per company per wave, CSR owners first.
Outputs
  data/CHES-ALL-LEADS.csv, data/catchall-test-50.csv
  --upload  pushes every lead not yet in Instantly, in wave order.
"""
import os
import csv, collections, json, random, re, sys, time, urllib.request, urllib.error

csv.field_size_limit(10**8)
BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
D = BASE + "data/"
MCA = os.environ.get("CHES_MCA_CSV", "data/mca/CSR_Report.csv")

# ---------- copy rules, identical to build_and_upload_leads.py / build_send_list_v2.py ----------
BUCKET = [(r"rural development|slum", "VILLAGE"), (r"women|gender", "WOMEN"),
          (r"vocational|skills|livelihood", "SKILLS"), (r"education", "EDUCATION")]
P = {
 "HEALTH": dict(ice="We run health camps there too.",
    offer="Each camp is fully managed by us: screening, medicines and follow-up visits. {co} funds it, we run it, and you get a full report with photos{fil}.",
    short="We run fully managed health camps in {st}. {co} funds it, we run it, you get a full report with photos.",
    sing="a health camp", plur="health camps"),
 "EDUCATION": dict(ice="We run school programmes there too.",
    offer="Each programme is fully managed by us, in government schools: health check-ups, dropout re-enrolment for 6-14 year olds, and awareness sessions on hygiene and drug use. {co} funds it, we run it, and you get a full report with photos and the number of children reached{fil}.",
    short="We run fully managed school programmes in {st}: check-ups, dropout re-enrolment and awareness sessions.",
    sing="a school programme", plur="school programmes"),
 "VILLAGE": dict(ice="We run village health camps there too.",
    offer="Each camp is fully managed by us and run in the village itself: screening, medicines and follow-up visits. {co} funds it, we run it, and you get a full report with photos{fil}.",
    short="We run fully managed village health camps in {st}. {co} funds it, we run it, you get a full report with photos.",
    sing="a village health camp", plur="village health camps"),
 "WOMEN": dict(ice="We run women's programmes there too.",
    offer="Each programme is fully managed by us: Stree Shakti sessions, maternal and child health screening, and follow-up visits. {co} funds it, we run it, and you get a full report with photos and the number of women reached{fil}.",
    short="We run fully managed women's programmes in {st}: Stree Shakti sessions and health screening.",
    sing="a women's programme", plur="women's programmes"),
 "SKILLS": dict(ice="We run first aid and fire safety training there too.",
    offer="Each programme is fully managed by us: certified first aid and fire safety training for students, staff or plant workers, including drills. {co} funds it, we run it, and you get a full report with photos and the number of people trained{fil}.",
    short="We run fully managed first aid and fire safety training in {st}, for staff or plant workers.",
    sing="a training programme", plur="training programmes"),
}
CHES_STATES = {"Delhi", "Haryana", "Punjab", "Uttar Pradesh", "Rajasthan"}
FIT = re.compile(r"health|education|gender|women|hunger|poverty|malnutrition|sanitation|"
                 r"drinking|livelihood|elder|senior|differently|slum|vocational|rural development", re.I)
SECTOR_WORDS = [(r"health", "health"), (r"special education|differently", "special education"),
    (r"education", "education"), (r"women|gender", "women's empowerment"),
    (r"hunger|poverty|malnutrition", "nutrition"), (r"sanitation|drinking", "water and sanitation"),
    (r"vocational", "skills training"), (r"livelihood", "livelihoods"),
    (r"rural development", "rural development"), (r"elder|senior", "elder care")]
SUF = r"(private|pvt|limited|ltd|llp|india|the|company|co|corporation|corp|inc)"
CFO = re.compile(r"\bcfo\b|chief financial|finance head|head.{0,4}finance|vp.{0,4}finance", re.I)
CSRW = re.compile(r"\bcsr\b|corporate social|social responsib|community|foundation|social impact", re.I)
PRIO = {"CSR_OWNERS": 0, "COMPLIANCE": 1, "ROUTERS": 2}
CAMP = {"CSR_OWNERS": "<CSR_OWNERS_CAMPAIGN_ID>",
        "COMPLIANCE": "<COMPLIANCE_CAMPAIGN_ID>",
        "ROUTERS":    "<ROUTERS_CAMPAIGN_ID>"}
VARS = ["icebreaker", "offer", "offer_short", "programme_singular", "programme_plural", "state",
        "band", "bucket", "test_group"]


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return "".join(t for t in s.split() if not re.fullmatch(SUF, t))


def plain_sector(s):
    for pat, word in SECTOR_WORDS:
        if re.search(pat, s, re.I):
            return word
    return s.lower()


def bucket(sector):
    for pat, name in BUCKET:
        if re.search(pat, sector, re.I):
            return name
    return "HEALTH"


def amt_text(cr):
    return (f"₹{cr:.2f}".rstrip("0").rstrip(".") + " crore") if cr >= 1 else f"₹{round(cr * 100)} lakh"


KEEP_UPPER = {"hcl", "itc", "ntpc", "dlf", "jsw", "abb", "acc", "hdfc", "icici", "idfc", "ongc", "gail",
              "bhel", "sbi", "lic", "nhpc", "sjvn", "rec", "pfc", "hpcl", "bpcl", "iocl", "upl", "srf",
              "mrf", "ntt", "tvs", "jk", "dcm", "pnb", "idbi", "irctc", "ifci", "sail", "nmdc", "l&t",
              "ib", "apl", "hfcl", "ptc", "gmr", "hpl", "kec", "rpg", "ceat", "ril", "mmtc", "bsl", "au"}


def casual(legal):
    s = re.sub(r"\b(private|pvt\.?|limited|ltd\.?|llp)\b\.?", "", legal, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" ,.-")
    words = []
    for w in s.split():
        lw = w.lower()
        words.append(w.upper() if lw in KEEP_UPPER else (w if (w.isupper() and len(w) <= 4 and w.isalpha() and lw in KEEP_UPPER) else w[:1].upper() + w[1:].lower()))
    return " ".join(words)


NAME_FIX = {  # hand-checked email names for companies new in this build (legal suffix / India subsidiary tails dropped)
    "Adobe Systems India": "Adobe", "Air Liquide North India": "Air Liquide", "Amazon Web Services India": "Amazon Web Services",
    "Avery Dennison (india)": "Avery Dennison", "Bain & Company India": "Bain & Company",
    "Bharat Serums And Vaccines": "Bharat Serums and Vaccines", "Cargill Business Services India": "Cargill Business Services",
    "Citicorp Services India": "Citicorp Services", "Cogent E-services": "Cogent E-Services",
    "Concentrix Daksh Services India": "Concentrix Daksh Services", "Crowdstrike India": "CrowdStrike", "Cvent India": "Cvent",
    "Fare Portal India": "Fare Portal", "Geodis India": "Geodis", "Haleon India": "Haleon", "Ibm India": "IBM",
    "Iffco-tokio General Insurance Company": "IFFCO-Tokio General Insurance", "Infosys Bpm": "Infosys BPM",
    "Jubilant Agri And Consumer Products": "Jubilant Agri and Consumer Products",
    "Keysight Technologies India": "Keysight Technologies", "Larsen And Toubro": "Larsen & Toubro",
    "Mckinsey Global Capabilities & Services": "McKinsey", "Mott Macdonald": "Mott MacDonald",
    "Natwest Digital Services India": "NatWest Digital Services", "Pvr Inox": "PVR INOX",
    "SBI General Insurance Company": "SBI General Insurance",
    "Shubham Housing Development Finance Company": "Shubham Housing Finance",
    "Sita Information Networking Computing (india)": "SITA", "The Great Eastern Shipping Company": "Great Eastern Shipping",
    "The Supreme Industries": "Supreme Industries", "Twe Obt": "TWE OBT",
    "Ubs Business Solutions (india)": "UBS Business Solutions", "Vmware Software India": "VMware", "Yokohama India": "Yokohama",
}


def compose(r):
    """Fill every merge field from the company facts, exactly like round 1."""
    b = bucket(r["fact_sector"])
    p = P[b]
    fil = " for your CSR filing" if r["campaign"] == "COMPLIANCE" else ""
    co, st = r["company"], r["fact_state"]
    r.update(bucket=b,
             icebreaker=f"Saw your {r['fact_fy']} filing: {r['amt_text']} into {r['fact_sector']} in {st}. {p['ice']}",
             offer=p["offer"].format(co=co, fil=fil), offer_short=p["short"].format(co=co, st=st),
             programme_singular=p["sing"], programme_plural=p["plur"], state=st)
    return r


# ---------- 1. round 1 + its company facts ----------
r1 = list(csv.DictReader(open(D + "CHES-ROUND1-merged.csv", encoding="utf-8-sig")))
FACT_KEYS = ["company", "fact_fy", "fact_state", "fact_sector", "amt_text", "ches_3yr_cr", "band"]
facts = {}
for r in r1:
    facts.setdefault(norm(r["company_legal"]), {k: r[k] for k in FACT_KEYS})
for r in r1:
    r.update(source="round1", reoon="safe", test_group="")

# ---------- 2. new candidates ----------
cand = []
reoon = json.load(open(D + "reoon-529.checkpoint.json"))
FAM = {"CSR": "CSR_OWNERS", "Company Secretary": "COMPLIANCE", "CFO": "COMPLIANCE"}
drop = collections.Counter()
dropped = []
for r in csv.DictReader(open(D + "expand-ENRICHED.csv", encoding="utf-8-sig")):
    st = reoon.get(r["email"].lower(), "not checked")
    if st != "safe":
        drop[f"expansion reoon={st}"] += 1
        dropped.append(dict(email=r["email"], first_name=r["first_name"], last_name=r["last_name"], title=r["title"],
                            company_legal=r["company_legal"], source="expansion", reason=f"Reoon: {st}")); continue
    camp = FAM.get(r["family"], "ROUTERS")
    if camp == "ROUTERS" and CFO.search(r["title"]): camp = "COMPLIANCE"
    cand.append(dict(email=r["email"], first_name=r["first_name"], last_name=r["last_name"], title=r["title"],
                     company_legal=r["company_legal"], campaign=camp, city=r["city"],
                     linkedin_url=r["linkedin_url"], source="expansion", reoon="safe", test_group=""))

ROLE = {"COSEC": "COMPLIANCE", "CSR": "CSR_OWNERS"}
for r in csv.DictReader(open(D + "reoon-recovered.csv", encoding="utf-8-sig")):
    camp = ROLE.get(r["role"], "ROUTERS")
    if CFO.search(r["title"]): camp = "COMPLIANCE"
    cand.append(dict(email=r["email"], first_name=r["first_name"], last_name="", title=r["title"],
                     company_legal=r["company"], campaign=camp, city="", linkedin_url="",
                     source="recovered", reoon="safe (re-check)", test_group=""))

master = list(csv.DictReader(open(D + "CHES-MASTER-contacts-FULLDATA.csv", encoding="utf-8", errors="ignore")))
catch_pool = []
for r in master:
    if r.get("reoon_status") != "catch_all" or not r.get("email"): continue
    if (r.get("psu_flag") or "").strip().lower() in ("1", "true", "yes"): continue
    camp = ROLE.get(r["role"], "ROUTERS")
    if CFO.search(r["title"]): camp = "COMPLIANCE"
    catch_pool.append(dict(email=r["email"], first_name=r["first_name"],
                           last_name="", title=r["title"], company_legal=r["company"], campaign=camp,
                           city=r.get("person_city", ""), linkedin_url=r.get("linkedin_url", ""),
                           source="catch-all test", reoon="catch_all", test_group="catchall50"))

# ---------- 3. MCA facts for companies round 1 doesn't cover ----------
need = {norm(c["company_legal"]): c["company_legal"] for c in cand + catch_pool
        if norm(c["company_legal"]) not in facts}
rows = collections.defaultdict(list)
with open(MCA, encoding="utf-8", errors="ignore") as fh:
    for rec in csv.DictReader(fh):
        k = norm(rec["Company Name"])
        if k not in need: continue
        try: amt = float(rec["Project Amount Spent (In INR Cr.)"] or 0)
        except ValueError: amt = 0.0
        rows[k].append({"fy": rec["Financial Year"].replace("FY ", "").strip(), "state": rec["CSR State"].strip(),
                        "sector": rec["CSR Development Sector"].strip(), "amt": amt})
no_fact = set()
for k, legal in need.items():
    ches = [r for r in rows.get(k, []) if r["state"] in CHES_STATES]
    fit = [r for r in ches if FIT.search(r["sector"])] or ches
    if not fit:
        no_fact.add(k); continue
    newest = max(r["fy"] for r in fit)
    if newest not in ("2024-25", "2023-24"):
        no_fact.add(k); continue
    agg = collections.defaultdict(float)
    for r in fit:
        if r["fy"] == newest: agg[(r["state"], plain_sector(r["sector"]))] += r["amt"]
    (state, sector), amt = max(agg.items(), key=lambda kv: kv[1])
    if amt <= 0:
        no_fact.add(k); continue
    c3 = sum(r["amt"] for r in ches if r["fy"] >= "2022-23")
    cz = casual(legal)
    facts[k] = {"company": NAME_FIX.get(cz, cz),"fact_fy": newest, "fact_state": state, "fact_sector": sector,
                "amt_text": amt_text(amt), "ches_3yr_cr": f"{c3:.2f}",
                "band": "A_1cr+" if c3 >= 1 else ("B_25L-1cr" if c3 >= 0.25 else "C_under25L"), "new_company": True}

# ---------- 4. dedupe + attach facts ----------
seen_email = {r["email"].lower() for r in r1}
seen_person = {(r["first_name"].strip().lower(), (r["last_name"] or "").strip().lower(), norm(r["company_legal"])) for r in r1}


def attach(c):
    e = c["email"].lower()
    if e in seen_email: return "duplicate email"
    pk = (c["first_name"].strip().lower(), (c["last_name"] or "").strip().lower(), norm(c["company_legal"]))
    if c["last_name"] and pk in seen_person: return "duplicate person"
    f = facts.get(norm(c["company_legal"]))
    if not f: return "no usable MCA fact (no CHES-state spend in 2023-25)"
    c.update({k: v for k, v in f.items() if k != "new_company"})
    c["first_name"] = c["first_name"].strip().title()
    seen_email.add(e); seen_person.add(pk)
    return None


new = []
for c in cand:
    why = attach(c)
    if why:
        drop[f"{c['source']}: {why}"] += 1; dropped.append(dict(c, reason=why))
    else: new.append(c)

# ---------- 5. company cap + waves (existing round-1 waves stay as they are) ----------
by_co = collections.defaultdict(list)
for r in r1: by_co[norm(r["company_legal"])].append(r)
random.seed(21)
final_new = []
groups = collections.defaultdict(list)
for c in new: groups[norm(c["company_legal"])].append(c)
for k, ppl in groups.items():
    random.shuffle(ppl); ppl.sort(key=lambda r: PRIO[r["campaign"]])
    have = len(by_co[k])
    for c in ppl:
        if have >= 5:
            drop[f"{c['source']}: over 5-per-company cap"] += 1
            dropped.append(dict(c, reason="over 5-per-company cap")); continue
        have += 1; c["wave"] = str(have); by_co[k].append(c); final_new.append(c)

# ---------- 6. catch-all test: 50, one per company, companies with room under the cap ----------
random.shuffle(catch_pool)
catch50, used_co = [], set()
for c in sorted(catch_pool, key=lambda r: PRIO[r["campaign"]]):
    if len(catch50) == 50: break
    k = norm(c["company_legal"])
    if k in used_co or len(by_co[k]) >= 5: continue
    if attach(c): continue
    used_co.add(k); c["wave"] = str(len(by_co[k]) + 1); by_co[k].append(c); catch50.append(c)

for c in final_new + catch50: compose(c)

# ---------- 7. write the master sheet ----------
loaded_now = {r["email"].lower() for r in r1 if r["wave"] == "1"}
allrows = r1 + final_new + catch50
for r in allrows:
    r["in_instantly"] = "yes (live)" if r["email"].lower() in loaded_now else "no"
COLS = ["email", "first_name", "last_name", "title", "company", "company_legal", "campaign", "wave", "source",
        "reoon", "test_group", "in_instantly", "fact_fy", "fact_state", "fact_sector", "amt_text", "ches_3yr_cr",
        "band", "bucket", "icebreaker", "offer", "offer_short", "programme_singular", "programme_plural", "state",
        "city", "linkedin_url"]
with open(D + "CHES-ALL-LEADS.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore"); w.writeheader(); w.writerows(allrows)
with open(D + "catchall-test-50.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore"); w.writeheader(); w.writerows(catch50)

DCOLS = ["email", "first_name", "last_name", "title", "company_legal", "campaign", "source", "reason"]
with open(D + "CHES-DROPPED-LEADS.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=DCOLS, extrasaction="ignore"); w.writeheader(); w.writerows(dropped)

# ---------- 8. checks ----------
emails = [r["email"].lower() for r in allrows]
assert len(emails) == len(set(emails)), "duplicate email in master"
for r in allrows:
    assert r["reoon"] in ("safe", "safe (re-check)", "catch_all"), r["email"]
    for k in ("first_name", "company", "icebreaker", "offer", "offer_short", "state"):
        assert (r.get(k) or "").strip(), (r["email"], k)
    assert "{" not in r["icebreaker"] + r["offer"] + r["offer_short"], r["email"]
cap = collections.Counter(norm(r["company_legal"]) for r in allrows)
assert max(cap.values()) <= 5, "company over cap"

print(f"MASTER: {len(allrows)} leads | unique emails {len(set(emails))} | companies {len(cap)} | max per company {max(cap.values())}")
print("by source:", dict(collections.Counter(r["source"] for r in allrows)))
print("by campaign:", dict(collections.Counter(r["campaign"] for r in allrows)))
print("already live:", len(loaded_now), "| to upload:", len(allrows) - len(loaded_now))
print("to upload by campaign:", dict(collections.Counter(r["campaign"] for r in allrows if r["email"].lower() not in loaded_now)))
print("wave sizes (all):", dict(sorted(collections.Counter(int(r["wave"]) for r in allrows).items())))
print("new MCA companies:", sum(1 for f in facts.values() if f.get("new_company")), "| no usable fact:", len(no_fact))
print("dropped:", dict(drop))
newco = sorted({(c["company_legal"], c["company"]) for c in final_new + catch50 if facts[norm(c["company_legal"])].get("new_company")})
print("\nNEW COMPANY NAMES (legal -> used in email):")
for l, cz in newco: print(f"   {l}  ->  {cz}")
print("\nSAMPLES:")
for c in (final_new[:1] + [x for x in final_new if x["source"] == "recovered"][:1] + catch50[:1]):
    print(f"  [{c['source']}/{c['campaign']}] {c['first_name']} @ {c['company']}: {c['icebreaker']}")

if "--upload" not in sys.argv:
    sys.exit()

# ---------- 9. upload, wave order ----------
tok = re.search(r"^CHES_INSTANTLY=(.+)$", open(BASE + ".env").read(), re.M).group(1).strip()
H = {"Authorization": "Bearer " + tok, "Content-Type": "application/json",
     "User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/129 Safari/537.36"}


def post(body):
    req = urllib.request.Request("https://api.instantly.ai/api/v2/leads", method="POST",
                                 data=json.dumps(body).encode(), headers=H)
    try:
        return json.loads(urllib.request.urlopen(req, timeout=60).read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"ERR": e.code, "body": e.read().decode()[:160]}


todo = sorted([r for r in allrows if r["email"].lower() not in loaded_now],
              key=lambda r: (int(r["wave"]), r["test_group"] != "", -float(r["ches_3yr_cr"] or 0)))
ok, errs = collections.Counter(), []
for i, o in enumerate(todo, 1):
    res = post({"campaign": CAMP[o["campaign"]], "email": o["email"], "first_name": o["first_name"],
                "last_name": o["last_name"], "company_name": o["company"],
                "skip_if_in_workspace": True, "custom_variables": {k: o.get(k, "") for k in VARS}})
    if "ERR" in res:
        ok["error"] += 1; errs.append((o["email"], res))
    else:
        ok["ok"] += 1
    if i % 100 == 0: print(f"  {i}/{len(todo)}")
    time.sleep(0.08)
print("UPLOAD:", dict(ok))
for e in errs[:5]: print("  ", e)
