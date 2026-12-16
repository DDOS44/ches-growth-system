"""Build config/csr_companies.json (round 6, S2) from the Nov 2026 CSR company scan.

Sources (read only, never edited):
  Claude OS/context/csr-company-scan/all.jsonl                 46 company rows, each with a quote
  Claude OS/context/csr-company-scan/deep-read-open-routes.md  15 open-route sections + verdict table
  Claude OS/context/csr-company-scan/deep-read-closed-routes.md 25 sections, "Verdict:" line each
  Claude OS/context/igl-csr/                                   IGL (applied)

Run:  python tools/build_csr_companies.py        (rewrites config/csr_companies.json)
The loader (tradar/csr_companies.py) validates the file; tests pin the golden entries.
"""
import json
import os, os, re, sys

SCAN = os.environ.get("RADAR_CSR_SCAN", "private/csr-company-scan") .rstrip("/") + "/"   # the raw company-scan folder from the private data pack
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "config", "csr_companies.json")

# sections of the deep reads, in file order, mapped to the all.jsonl company name
OPEN_ORDER = ["NBCC (India)", "ONGC", "GAIL (India) Limited", "Bharat Petroleum (BPCL)", "DLF Foundation",
              "HDFC Bank Parivartan", "Mahindra (K.C. Mahindra Education Trust / Mahindra Rise CSR)", "Infosys Foundation",
              "Tata Trusts", "REC Limited", "IREDA", "BHEL", "Coal India Limited", "Wipro Foundation",
              "HCL Foundation"]
CLOSED_ORDER = ["Indian Oil Corporation (IOCL)", "NTPC Limited", "Hindustan Petroleum (HPCL)",
                "Oil India Limited", "Power Grid Corporation of India", "NHPC Limited",
                "SAIL (Steel Authority of India)", "Bharat Electronics (BEL)", "HAL (Hindustan Aeronautics)",
                "Delhi Metro Rail Corporation", "Mahanagar Gas (MGL)", "Gujarat Gas", "Petronet LNG",
                "Container Corporation of India (CONCOR)", "Maruti Suzuki", "Dabur India",
                "Jubilant Bhartia Foundation", "Bharti Foundation (Airtel)", "ITC Limited",
                "Bajaj Finserv / Bajaj Group CSR", "ICICI Foundation", "Axis Bank Foundation",
                "Larsen & Toubro (L&T CSR)", "Adani Foundation", "Apollo Tyres Foundation"]

# companies whose route page itself was read field by field (form/portal text, not just a policy PDF).
# Everything else starts "verified: no" and is checked by the S3 first run (one page read, yes/no + quote).
VERIFIED_YES = {"NBCC (India)": "form page read field by field, 2026-11 deep read",
                "ONGC": "portal and PDF read, 2026-11 deep read",
                "GAIL (India) Limited": "portal, format PDF and DPE OM read, 2026-11 deep read",
                "Bharat Petroleum (BPCL)": "contact page and proposal form read, 2026-11 deep read",
                "SBI Foundation": "RFP page and document read (Gram Seva, closed 23 Oct 2026)"}

# portals that need a login or registration: the radar watches only the public landing page.
LOGIN_HOSTS = ("parivartan360.powerappsportals.com", "tatatrusts.fluxx.io", "infosys-foundation-grant.s2platform.co",
               "mahindra.mgrant.in", "hclfoundation.org/user", "wiprofoundation.org/access-to-education")

GROUP = {"Mahindra (K.C. Mahindra Education Trust / Mahindra Rise CSR)": "foundation", "HCL Foundation": "foundation", "Hero MotoCorp (Hero We Care)": "private", "Maruti Suzuki": "private",
         "Dabur India": "private", "Jubilant Bhartia Foundation": "foundation", "DLF Foundation": "foundation",
         "Bharti Foundation (Airtel)": "foundation", "Tata Trusts": "foundation", "Infosys Foundation": "foundation",
         "Wipro Foundation": "foundation", "Mahindra (K.C. Mahindra Education Trust / Mahindra Rise CSR)": "foundation",
         "ITC Limited": "private", "Bajaj Finserv / Bajaj Group CSR": "private", "HDFC Bank Parivartan": "bank",
         "SBI Foundation": "bank", "ICICI Foundation": "bank", "Axis Bank Foundation": "bank",
         "Larsen & Toubro (L&T CSR)": "private", "Adani Foundation": "foundation",
         "Reliance Foundation": "foundation", "Apollo Tyres Foundation": "foundation"}

STATE = {"OPEN_FORM": "open_form", "OPEN_PORTAL": "open_portal", "OPEN_EMAIL": "open_email",
         "CALL_WITH_DEADLINE": "call_with_deadline", "NO_ROUTE_FOUND": "no_route"}


def tidy_verdict(text):
    text = re.sub(r"[-\u2014]+\s*$", "", text.strip()).strip()
    m = re.match(r"(LONG SHOT \(leans NO\)|LONG SHOT \(worth one email\)|LONG SHOT|REALISTIC|NO \(for funding\)|NO)\b\s*(.*)", text)
    if not m:
        return text[:160]
    tag, rest = m.group(1), m.group(2).strip(" .-")
    return (tag + ((": " + rest) if rest else ""))[:160]


def slug(name):
    s = re.sub(r"\(.*?\)", "", name).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s


def sections(path):
    t = open(path, encoding="utf-8").read()
    return re.split(r"\n(?=## \d+\. )", t)[1:]


def is_public(url):
    return not any(h in url for h in LOGIN_HOSTS)


def urls_for(r):
    out, seen = [], set()
    for role, u in (("route_page", r["url"]), ("form", r["form_or_doc_url"])):
        u = (u or "").strip()
        if not u.startswith("http") or u in seen:
            continue
        seen.add(u)
        kind = "pdf" if u.lower().split("?")[0].endswith(".pdf") else "page"
        out.append({"url": u, "role": role, "kind": kind, "public": is_public(u)})
    return out


def main():
    rows = [json.loads(l) for l in open(SCAN + "all.jsonl", encoding="utf-8") if l.strip()]
    by = {r["company"]: r for r in rows}
    verdict, src = {}, {}
    for name, sec in zip(OPEN_ORDER, sections(SCAN + "deep-read-open-routes.md")):
        src[name] = "deep-read-open-routes.md: " + sec.split("\n")[0].lstrip("# ").strip()
    tbl = open(SCAN + "deep-read-open-routes.md", encoding="utf-8").read()
    for line in tbl.split("\n"):
        m = re.match(r"\|\s*([^|]+?)\s*\|\s*([A-Z][^|]*?)\s*\|", line)
        if m and m.group(1) not in ("Company", "---"):
            verdict[m.group(1)] = m.group(2)
    open_verdict_by_company = {
        "NBCC (India)": "NBCC", "ONGC": "ONGC", "GAIL (India) Limited": "GAIL",
        "Bharat Petroleum (BPCL)": "BPCL", "DLF Foundation": "DLF Foundation",
        "HDFC Bank Parivartan": "HDFC Parivartan", "Mahindra (K.C. Mahindra Education Trust / Mahindra Rise CSR)": "Mahindra mGrant",
        "Infosys Foundation": "Infosys Foundation", "Tata Trusts": "Tata Trusts", "REC Limited": "REC Foundation",
        "IREDA": "IREDA", "BHEL": "BHEL", "Coal India Limited": "Coal India + subs",
        "Wipro Foundation": "Wipro Foundation", "HCL Foundation": "HCL Foundation"}
    for name, sec in zip(CLOSED_ORDER, sections(SCAN + "deep-read-closed-routes.md")):
        src[name] = "deep-read-closed-routes.md: " + sec.split("\n")[0].lstrip("# ").strip()
        m = re.search(r"\*\*Verdict:?\s*([^*]+?)\.?\*\*\s*(.*)", sec)
        if m:
            verdict[name] = tidy_verdict(m.group(1) + " " + m.group(2))
    for name, key in open_verdict_by_company.items():
        if key in verdict:
            verdict[name] = verdict[key]

    companies = []
    for r in rows:
        n = r["company"]
        state = STATE[r["status"]]
        ver = n in VERIFIED_YES
        companies.append({
            "id": slug(n), "name": n, "group": GROUP.get(n, "psu"),
            "route_state": state,
            "how_to_apply": r["how_to_apply"], "deadline": r["deadline"],
            "focus_areas": r["focus_areas"], "geography": r["geography"], "eligibility": r["eligibility"],
            "notes": r["notes"], "quote": r["quote"],
            "urls": urls_for(r),
            "ches_verdict": verdict.get(n, ""),
            "ches_state": "none",
            "verified": {"state": "yes" if ver else "no", "how": VERIFIED_YES.get(n, "seed only, not yet re-read"),
                         "date": "2026-11" if ver else ""},
            "source": src.get(n, "all.jsonl (scan row; no deep-read section)"),
            "watch": {"enabled": True, "cadence_days": 7},
        })

    # IGL: not in the scan. Applied. Facts from context/igl-csr and the 19 Nov memory.
    companies.append({
        "id": "igl", "name": "Indraprastha Gas Limited (IGL)", "group": "psu", "route_state": "open_form",
        "how_to_apply": "Email csr@igl.co.in the filled CSR application form (FY 2026-27 PDF) with 18 documents; hard copy (signed, sealed, every page stamped) within 10 days of the email.",
        "deadline": "none stated (rolling)",
        "focus_areas": "Schedule VII; mainly health, education, environment, women and underprivileged; CNG drivers",
        "geography": "Around IGL operating areas (Delhi-NCR and its licensed cities)",
        "eligibility": "Registered NGO with 12A and 80G; documents per the form checklist",
        "notes": "IGL's own notice (CSR_alert.jpg) warns of fraudsters using its name; genuine routes only via direct engagement. Online form at iglonline.net/csr still shows older cost years.",
        "quote": "CSR Application Form 26-27: cost years 2026-27 to 2028-29, 18 documents (context/igl-csr/00 IGL document checklist.md)",
        "urls": [{"url": "https://www.iglonline.net/csr", "role": "route_page", "kind": "page", "public": True},
                 {"url": "https://iglonline.net/uploads/files/CSR_Application_Form_26_27.pdf", "role": "form",
                  "kind": "pdf", "public": True}],
        "ches_verdict": "APPLIED", "ches_state": "applied",
        "verified": {"state": "yes", "how": "form PDF and page read 19 Nov 2026 (context/igl-csr)", "date": "2026-11"},
        "source": "context/igl-csr/00 IGL document checklist.md",
        "watch": {"enabled": True, "cadence_days": 7},
    })

    # SBI Foundation Gram Seva RFP is closed: keep it as a watched route, tagged closed.
    for c in companies:
        if c["id"] == "sbi_foundation":
            c["cycle"] = "annual_rfp"
        if c["route_state"] in ("open_form", "open_portal", "open_email"):
            c.setdefault("cycle", "rolling")
        c.setdefault("cycle", "none")

    ids = [c["id"] for c in companies]
    assert len(ids) == len(set(ids)), "duplicate id"
    doc = {"version": 1, "built_from": "csr-company-scan (Nov 2026) + context/igl-csr",
           "rules": ["Watch public pages only. Never log in, register or submit.",
                     "verified.state starts 'no' except for the routes read field by field; the S3 first run sets yes/no with a quote.",
                     "Every fact keeps its source and quote; nothing here is a guess."],
           "companies": companies}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    nv = sum(1 for c in companies if c["verified"]["state"] != "yes")
    print(f"wrote {OUT}: {len(companies)} companies, {nv} not verified")


if __name__ == "__main__":
    sys.exit(main())
