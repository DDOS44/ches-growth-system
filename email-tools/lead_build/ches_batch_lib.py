#!/usr/bin/env python3
"""CHES batch library (19 Oct 2026): MCA-fact copy builder + render checks for revealed leads.
Used by ches_reveal_run.py (after reveal+Reoon) and by --dry-render (no emails, no credits).
Copy rules = the CSR Owners template: subject '{{companyName}} CSR filing'; icebreaker 'Saw your FY filing: <amt> into <sector> in <state>. <closing>'.
Improvements over ches_build_load_115.py: (1) amount must be >= Rs 10 lakh or we use the state's 3-year total, (2) parentheticals like
'(PART IX)' are stripped from the display name, (3) first names are cleaned, (4) every row is render-checked, bad rows are REJECTED not shipped.
"""
import os
import csv, re, json, collections

csv.field_size_limit(10**9)
B = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
D = B + "data/"
MCA = os.environ.get("CHES_MCA_CSV", "data/mca/CSR_Report.csv")
ST = {"Delhi", "Haryana", "Punjab", "Uttar Pradesh", "Rajasthan"}
FY = ["FY 2024-25", "FY 2023-24", "FY 2022-23"]
MIN_ICE_CR = 0.10      # never quote an amount below Rs 10 lakh in an icebreaker
STOPW = {"private", "pvt", "limited", "ltd", "llp", "the", "india", "group", "co", "company", "corporation", "corp",
         "industries", "inc", "and", "of", "services", "solutions", "technologies", "international", "global"}
PLAIN = {"VILLAGE": "rural development", "WOMEN": "women's empowerment", "SKILLS": "skills training", "EDUCATION": "education", "HEALTH": "health"}


def key(s):
    return " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split() if w not in STOPW)


def bucket(sec):
    s = sec.lower()
    if re.search(r"rural development|slum", s): return "VILLAGE"
    if re.search(r"women|gender", s): return "WOMEN"
    if re.search(r"vocational|skill|livelihood", s): return "SKILLS"
    if re.search(r"education", s): return "EDUCATION"
    if re.search(r"health|hunger|sanitation|water|poverty|malnutrition", s): return "HEALTH"
    return None


def amt(cr):
    return f"₹{cr:.2f} crore".replace(".00 crore", " crore") if cr >= 1 else f"₹{round(cr * 100)} lakh"


def display_name(legal):
    s = re.sub(r"\(.*?\)", " ", legal)                                   # '(PART IX)', '(INDIA)'
    s = re.sub(r"\b(private|pvt|limited|ltd|llp)\b\.?", "", s, flags=re.I)
    s = re.sub(r"\bindia\b(?=\s*$)", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" .,-&")
    ACR = {"ITC", "IDFC", "HDFC", "ICICI", "SBI", "NTT", "IBM", "SAP", "HCL", "TCS", "DLF", "JSW", "UPL", "GAIL", "BASF", "ABB", "AXA", "KPMG", "EY", "PNB", "LIC", "HUL", "NTPC", "BHEL", "HPCL", "BPCL", "IOCL", "ONGC", "L&T", "TVS", "MRF", "GMR", "GVK", "IFFCO", "AU", "CNH", "SMFG", "MSPL", "USV", "IPE", "NTPC", "UCO", "RBL", "YES", "IIFL", "LTIMINDTREE"}
    return " ".join(w if (w in ACR or (len(w) <= 4 and w.isupper() and not w.isalpha()) or re.fullmatch(r"[A-Z]\.([A-Z]\.?)+", w)) else w.capitalize() if w.isupper() else w for w in s.split())


def pick_display(legal, apollo_org=None):
    """Use Apollo's brand name ('LinkedIn', 'Honeywell International') when it is clean and contained in the legal name."""
    base = display_name(legal)
    o = re.sub(r"\s+", " ", re.sub(r"\b(private|pvt|limited|ltd|llp)\b\.?", "", (apollo_org or ""), flags=re.I)).strip(" .,-")
    if o and len(o.split()) <= 4 and not re.search(r"foundation|trust|group|\||,|\(|csr|ngo", o, re.I):
        if set(key(o).split()) and set(key(o).split()) <= set(key(legal).split()) and len(key(o)) >= 3:
            return o
    return base


def clean_first(f):
    f = re.sub(r"^(dr|mr|mrs|ms|prof|ca|cs|er|shri|smt)\.?\s+", "", (f or "").strip(), flags=re.I)
    f = f.strip(" .")
    if f.isupper() and len(f) > 3 or f.islower():
        f = f.capitalize()
    return f


class Facts:
    def __init__(self):
        self.rows = collections.defaultdict(lambda: collections.defaultdict(float))   # key -> (fy,state,sector) -> cr
        for r in csv.DictReader(open(MCA, encoding="utf-8-sig")):
            if r["Financial Year"] in FY and r["CSR State"] in ST:
                try:
                    a = float(r["Project Amount Spent (In INR Cr.)"] or 0)
                except ValueError:
                    a = 0
                self.rows[key(r["Company Name"])][(r["Financial Year"], r["CSR State"], r["CSR Development Sector"])] += a
        al = list(csv.DictReader(open(D + "CHES-ALL-LEADS.csv", encoding="utf-8-sig")))
        self.hdr = list(al[0].keys())
        self.tpl = {}
        for r in al:
            b = r["bucket"]
            if b in PLAIN and b not in self.tpl:
                self.tpl[b] = r

    def build(self, legal, first, last, email, title, campaign="CSR_OWNERS", source="", city="", linkedin="", reoon="safe", apollo_org=None):
        f = self.rows.get(key(legal))
        if not f:
            return None, "no MCA facts"
        total = sum(f.values())
        fit = [(k, a) for k, a in f.items() if bucket(k[2]) and a >= MIN_ICE_CR]
        co = pick_display(legal, apollo_org)
        if fit:
            latest = max(k[0] for k, _ in fit)
            (fy, st, sec), a = max(((k, a) for k, a in fit if k[0] == latest), key=lambda x: x[1])
            b = bucket(sec)
            ice = f"Saw your {fy[3:]} filing: {amt(a)} into {PLAIN[b]} in {st}. {self.tpl[b]['icebreaker'].split('. ', 1)[1]}"
            fsec = PLAIN[b]
        else:
            by_state = collections.defaultdict(float)
            for k, a in f.items():
                by_state[k[1]] += a
            st, a = max(by_state.items(), key=lambda x: x[1])
            if a < MIN_ICE_CR:
                return None, "state total under Rs 10 lakh"
            b, fy, fsec = "HEALTH", "FY 2022-25", "CSR"
            ice = f"Saw your 2022-25 filings: {amt(a)} of CSR in {st}. We run health camps there too."
        t = self.tpl[b]
        tco = t["company"]
        offer = t["offer"].replace(tco, co)
        short = re.sub(r"in (Delhi|Haryana|Punjab|Uttar Pradesh|Rajasthan)", f"in {st}", t["offer_short"].replace(tco, co))
        row = {"email": email, "first_name": clean_first(first), "last_name": (last or "").strip(), "title": title, "company": co,
               "company_legal": legal, "campaign": campaign, "wave": "1", "source": source, "reoon": reoon, "test_group": "",
               "in_instantly": "", "fact_fy": fy[3:] if fy.startswith("FY ") else fy, "fact_state": st, "fact_sector": fsec,
               "amt_text": amt(a), "ches_3yr_cr": f"{total:.2f}", "band": "A_1cr+" if total >= 1 else "B", "bucket": b,
               "icebreaker": ice, "offer": offer, "offer_short": short, "programme_singular": t["programme_singular"],
               "programme_plural": t["programme_plural"], "state": st, "city": city, "linkedin_url": linkedin}
        bad = render_check(row)
        return (None, bad) if bad else (row, None)


def render_check(r):
    """Return a reason string if the row must NOT ship."""
    need = ["email", "first_name", "company", "icebreaker", "offer", "offer_short", "state", "programme_singular"]
    for k in need:
        if not (r.get(k) or "").strip():
            return f"empty {k}"
    blob = " ".join(str(v) for v in r.values())
    if re.search(r"\{\{|\}\}|\bnan\b|\bNone\b|\bnull\b|undefined", blob):
        return "placeholder/None in text"
    if r["first_name"].isupper() and len(r["first_name"]) <= 3:
        return "initials-only first name"
    if not re.fullmatch(r"[A-Za-z][A-Za-z.'\- ]{1,24}", r["first_name"]) or len(r["first_name"].strip(".")) < 2:
        return "bad first name"
    if r["first_name"].lower() in {w.lower() for w in re.split(r"\W+", r["company"] + " " + r["company_legal"])} and len(r["first_name"]) > 3:
        return "first name is a company word"
    if re.search(r"[0-9]|\(|\)", r["company"]) or len(r["company"]) < 3 or len(r["company"]) > 48:
        return "odd company display name"
    if r["company"].lower() in r["offer"].lower() is False:
        return "company missing from offer"
    return None


def render(r, sender_first="Sanjeev", sender_full="Sanjeev Arora"):
    return (f"Subject: {r['company']} CSR filing\n\nHi {r['first_name']},\n\n{r['icebreaker']}\n\n"
            f"I'm {sender_first} from Chhavi Health & Educational Society, a registered CSR implementing agency. In 39 years we've reached "
            f"2,00,000+ people, working with Delhi's Directorate of Health Services and the Delhi State AIDS Control Society.\n\n{r['offer']}\n\n"
            f"Would it help if I sent a short overview of what we'd run for {r['company']}? A yes or no is enough.\n\nRegards,\n{sender_full}")
