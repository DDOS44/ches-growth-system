#!/usr/bin/env python3
"""
Sweetspot (1,657 companies, Rs1-10Cr band) — resolve + discover.

Avoids the Apollo UI import entirely: CHES's workspace already holds ~45k accounts,
so /accounts/search?q_organization_name resolves many of the 1,657 to a real
organization_id for free. Then the same per-company discovery as the top-300.

STRICTLY FREE + READ-ONLY.
  uses : POST /accounts/search        (0 credits)
         POST /mixed_people/api_search (0 credits)
  never: /accounts create, /accounts DELETE, /people/match, /people/bulk_match,
         organization search, any reveal or waterfall flag.

Resumable: writes progress to a checkpoint file after every company.
"""
import json, urllib.request, time, csv, re, os, collections, sys

ENV = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/.env"
VAULT = os.environ.get("CHES_VAULT", "")   # the folder that holds the CHES proof matrix and credentials index (private data pack)
OUTDIR = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/data/"
CKPT = OUTDIR + "sweetspot-resolve.checkpoint.json"
OUT_CONTACTS = OUTDIR + "ches-contacts-sweetspot.csv"
OUT_COMPANIES = OUTDIR + "ches-companies-sweetspot.csv"

env = {}
for line in open(ENV):
    line = line.strip()
    if line.startswith("#") or "=" not in line: continue
    k, v = line.split("=", 1); env[k.strip()] = v.strip().strip('"').strip("'")
H = {"x-api-key": env["CHES_APOLLO_API"], "Content-Type": "application/json",
     "Cache-Control": "no-cache", "accept": "application/json"}

ALLOWED = ("/accounts/search", "/mixed_people/api_search")
CALLS = 0
def post(path, body, tries=5):
    assert path in ALLOWED, f"BLOCKED non-free endpoint: {path}"
    global CALLS
    for t in range(tries):
        req = urllib.request.Request("https://api.apollo.io/api/v1" + path,
                                     data=json.dumps(body).encode(), method="POST", headers=H)
        try:
            CALLS += 1
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (429, 503):
                time.sleep(25 + t * 15); continue
            return {}
        except Exception:
            time.sleep(5); continue
    return {}

def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
STOP = re.compile(r"\b(private|limited|ltd|pvt|company|corporation|corp|the|and)\b", re.I)
def core(s): return re.sub(r"[^a-z0-9]", "", STOP.sub(" ", (s or "").lower()))

sweet = [r["company_name"] for r in csv.DictReader(open(VAULT + "APOLLO-IMPORT-sweetspot-1to10cr.csv"))]
tier1 = {}
for r in csv.DictReader(open(VAULT + "MCA-tier1-companies.csv")):
    tier1[norm(r["company_name"])] = r
def mca(n):
    return tier1.get(norm(n)) or next((v for k, v in tier1.items()
                                       if core(n) and (core(n) in k or k in core(n))
                                       and abs(len(core(n)) - len(k)) < 8), {})

# ---------- STAGE 1: resolve names -> organization_id (free) --------------------
resolved = {}
if os.path.exists(CKPT):
    resolved = json.load(open(CKPT))
    print(f"resumed checkpoint: {len(resolved)} already resolved", flush=True)

todo = [n for n in sweet if n not in resolved]
print(f"stage 1 — resolving {len(todo)} of {len(sweet)} company names", flush=True)
for i, name in enumerate(todo, 1):
    r = post("/accounts/search", {"q_organization_name": name, "page": 1, "per_page": 5})
    best = None
    for a in r.get("accounts", []):
        if not a.get("organization_id"): continue
        if core(a.get("name")) == core(name) or core(name) in core(a.get("name")) \
           or core(a.get("name")) in core(name):
            best = a; break
    resolved[name] = ({"organization_id": best["organization_id"],
                       "apollo_name": best.get("name"),
                       "domain": best.get("domain") or best.get("primary_domain")}
                      if best else None)
    if i % 25 == 0:
        json.dump(resolved, open(CKPT, "w"))
        hit = sum(1 for v in resolved.values() if v)
        print(f"  {i}/{len(todo)}  resolved={hit}  calls={CALLS}", flush=True)
    time.sleep(1.25)          # stay well under the 50/min floor
json.dump(resolved, open(CKPT, "w"))
hits = {k: v for k, v in resolved.items() if v}
print(f"\nSTAGE 1 DONE — {len(hits)}/{len(sweet)} resolved to an organization_id", flush=True)

# ---------- STAGE 2: per-company discovery (free) ------------------------------
WIDE = ["csr","corporate social responsibility","sustainability","esg","social impact","foundation",
        "community","company secretary","hr","human resources","chro","ehs","health safety",
        "environment health","corporate affairs","corporate communications"]
RX = [("CSR", re.compile(r"corporate social responsib|(^|[^a-z])csr([^a-z]|$)|social impact", re.I)),
      ("SUSTAIN", re.compile(r"sustainab|(^|[^a-z])esg([^a-z]|$)", re.I)),
      ("COSEC", re.compile(r"company secretary", re.I)),
      ("EHS", re.compile(r"(^|[^a-z])ehs([^a-z]|$)|environment.{0,6}health|health.{0,3}safety|safety officer|safety manager", re.I)),
      ("HR", re.compile(r"human resource|(^|[^a-z])hr([^a-z]|$)|chro|people officer|personnel", re.I)),
      ("COMMS", re.compile(r"corporate affairs|corporate communicat", re.I))]
JUNIOR = re.compile(r"\b(intern|trainee|apprentice|recruiter|executive|officer|associate|assistant|"
                    r"analyst|specialist|generalist|coordinator|cordinator|consultant|student|fresher)\b", re.I)
SENIOR = re.compile(r"\b(chief|chro|head|director|vice president|\bvp\b|president|general manager|"
                    r"\bgm\b|\bagm\b|\bdgm\b|senior manager|sr\.? manager|lead|partner|owner|founder|manager)\b", re.I)
def role_of(t):
    for n, rx in RX:
        if rx.search(t or ""): return n
    return None
def rank(t, role):
    t = (t or "").lower(); s = 0
    if re.search(r"\bchief|chro\b", t): s += 60
    if "head" in t: s += 50
    if "director" in t: s += 45
    if re.search(r"vice president|\bvp\b", t): s += 40
    if re.search(r"general manager|\bgm\b", t): s += 30
    if re.search(r"senior manager|sr\.? manager", t): s += 28
    if re.search(r"\bagm\b|\bdgm\b|deputy manager", t): s += 20
    if "manager" in t: s += 18
    if JUNIOR.search(t): s -= 25
    if "assistant company secretary" in t: s -= 30
    if role == "COSEC" and re.fullmatch(r"\s*company secretary\s*", t): s += 35
    if role == "COSEC" and "compliance" in t: s += 15
    if role in ("CSR", "SUSTAIN"): s += 12
    if re.search(r"\bplant\b|\bunit\b|\bworks\b|\bfactory\b", t): s += 14
    return s
def eligible(t, role):
    t = (t or "").lower()
    if re.search(r"\b(intern|trainee|apprentice|student|fresher)\b", t): return False
    if role in ("HR", "EHS", "COMMS"):
        return bool(SENIOR.search(t)) and not re.search(r"\bassistant manager\b", t)
    if role == "COSEC": return "intern" not in t
    return True

FIELDS = ["company","apollo_name","organization_id","domain","psu_flag","ches_fit_spend_cr","states",
          "state_count","mca_rank","icebreaker","campaign","role","title","first_name",
          "last_name_obfuscated","apollo_person_id","has_email","seniority_score","selected"]
rows, comp = [], []
items = list(hits.items())
print(f"stage 2 — discovery across {len(items)} companies", flush=True)
for i, (cname, info) in enumerate(items, 1):
    m = mca(cname); psu = (m.get("psu_flag") or "").strip()
    people = []
    for pg in (1, 2, 3):
        r = post("/mixed_people/api_search",
                 {"organization_ids": [info["organization_id"]], "person_titles": WIDE,
                  "page": pg, "per_page": 100})
        c = r.get("people", []); people += c
        if len(c) < 100: break
        time.sleep(0.5)
    cands = []
    for p in people:
        t = p.get("title") or ""; role = role_of(t)
        if not role or not eligible(t, role): continue
        cands.append({"role": role, "title": t, "fn": p.get("first_name") or "",
                      "ln": p.get("last_name_obfuscated") or "", "pid": p.get("id") or "",
                      "mail": bool(p.get("has_email")), "score": rank(t, role)})
    best = {}
    for c in sorted(cands, key=lambda x: (x["mail"], x["score"]), reverse=True):
        best.setdefault(c["role"], c)
    ORDER = ["CSR","SUSTAIN","COSEC","EHS","HR","COMMS"]
    picked = set([r for r in ORDER if r in best][:3])
    for role, c in best.items():
        rows.append({"company": cname, "apollo_name": info.get("apollo_name") or "",
                     "organization_id": info["organization_id"], "domain": info.get("domain") or "",
                     "psu_flag": psu, "ches_fit_spend_cr": m.get("ches_fit_spend_cr",""),
                     "states": m.get("states",""), "state_count": m.get("state_count",""),
                     "mca_rank": m.get("rank",""),
                     "icebreaker": (m.get("example_projects_for_icebreaker") or "")[:300],
                     "campaign": ("EXCLUDE_PSU" if psu == "PSU"
                                  else "1_implementing_partner" if role in ("CSR","SUSTAIN","COSEC")
                                  else "2_local_community"),
                     "role": role, "title": c["title"], "first_name": c["fn"],
                     "last_name_obfuscated": c["ln"], "apollo_person_id": c["pid"],
                     "has_email": c["mail"], "seniority_score": c["score"],
                     "selected": role in picked})
    comp.append({"company": cname, "organization_id": info["organization_id"],
                 "domain": info.get("domain") or "", "psu_flag": psu,
                 "ches_fit_spend_cr": m.get("ches_fit_spend_cr",""),
                 "people_in_net": len(people), "qualified_roles": len(best),
                 "selected_with_email": sum(1 for r_ in picked if best[r_]["mail"]),
                 "roles_found": "|".join(sorted(best))})
    if i % 50 == 0:
        with open(OUT_CONTACTS, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
        print(f"  {i}/{len(items)}  rows={len(rows)}  calls={CALLS}", flush=True)
    time.sleep(0.5)

with open(OUT_CONTACTS, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
with open(OUT_COMPANIES, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(comp[0].keys())); w.writeheader(); w.writerows(comp)

sel = [r for r in rows if r["selected"] and r["psu_flag"] != "PSU"]
selm = [r for r in sel if r["has_email"]]
print("\n" + "=" * 58)
print(f"companies in sweetspot list   {len(sweet)}")
print(f"resolved to organization_id   {len(hits)}")
print(f"candidate rows                {len(rows)}")
print(f"selected non-PSU              {len(sel)}")
print(f"  CONTACTABLE                 {len(selm)}  across {len({r['company'] for r in selm})} companies")
print("by campaign:", dict(collections.Counter(r["campaign"] for r in selm)))
print("by role    :", dict(collections.Counter(r["role"] for r in selm)))
print(f"\nAPI calls {CALLS} — credits spent 0")
