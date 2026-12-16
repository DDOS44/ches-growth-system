#!/usr/bin/env python3
"""CHES: FREE search of the never-touched MCA pool (18 Oct 2026). 0 Apollo credits, nothing revealed.

Pool : MCA companies with CSR spend in our 5 states (FY22-23..24-25) >= Rs 25 lakh, Non-PSU, never searched before,
       never emailed, not void. Ordered by spend in our states, biggest first.
Step 1: domain via Clearbit autocomplete (free, no key). Accepted only if the returned company name matches the legal name.
Step 2: Apollo api_search on that domain (free): CSR-type titles first; only if none, company secretary / top exec.
Apollo limit read from headers 18 Oct: 200/min, 6,000/h, 50,000/day -> paced at ~120/min.
Output: data/mca-pool-2026-10-18.jsonl (one line per company, resumable). Stop: touch data/mca-pool-STOP
"""
import re, os, csv, json, time, glob, urllib.request, urllib.parse, urllib.error, collections

B = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
D = B + "data/"
OUT = D + "mca-pool-2026-10-18.jsonl"
STOP = D + "mca-pool-STOP"
MCA = os.environ.get("CHES_MCA_CSV", "data/mca/CSR_Report.csv")
KEY = re.search(r"^(?:export\s+)?CHES_APOLLO_API=[\"']?([^\"'\n]+)", open(B + ".env").read(), re.M).group(1).strip()
ST = {"Delhi", "Haryana", "Punjab", "Uttar Pradesh", "Rajasthan"}
FY = {"FY 2024-25", "FY 2023-24", "FY 2022-23"}
MIN_CR = 0.25
CSR_T = ["CSR", "Corporate Social Responsibility", "Head CSR", "CSR Head", "CSR Manager", "CSR Lead", "CSR Officer",
         "Sustainability", "ESG", "Social Impact", "Foundation", "Community Development", "Corporate Affairs"]
TOP_T = ["Company Secretary", "Managing Director", "Chief Executive Officer", "CEO", "Whole Time Director",
         "Chief Financial Officer", "Executive Director", "Director"]
STOPW = {"private", "pvt", "limited", "ltd", "llp", "the", "india", "group", "co", "company", "corporation", "corp",
         "industries", "inc", "and", "of", "services", "solutions", "technologies", "international", "global"}
GENERIC = {"hindustan", "bharat", "indian", "national", "rajasthan", "punjab", "haryana", "delhi", "super", "united",
           "shree", "shri", "sri", "star", "royal", "modern", "standard", "general", "central", "eastern", "western",
           "northern", "southern", "capital", "prime", "supreme", "golden", "silver", "diamond", "crystal", "power"}
JUNK = re.compile(r"(zaubacorp|tofler|linkedin|facebook|wikipedia|justdial|indiamart|crunchbase|glassdoor)", re.I)
csv.field_size_limit(10**9)


def key(s):
    return " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split() if w not in STOPW)


def casual(legal):
    s = re.sub(r"\b(private|pvt|limited|ltd)\b\.?", "", legal, flags=re.I)
    return re.sub(r"\s+", " ", s).strip(" .,-")


def name_ok(cb_name, legal):
    a, b = set(key(cb_name).split()), set(key(legal).split())
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= 0.5 or a <= b and len(a) >= 1 and len("".join(a)) >= 5


def cb_query(q):
    req = urllib.request.Request("https://autocomplete.clearbit.com/v1/companies/suggest?query=" + urllib.parse.quote(q),
                                 headers={"User-Agent": "Mozilla/5.0"})
    for _ in range(3):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=20).read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(60); continue
            return []
        except Exception:
            time.sleep(5)
    return []


def clearbit(legal):
    """Clearbit is prefix autocomplete: 'Maruti Suzuki' works, 'Maruti Suzuki India' returns nothing.
    Try full casual name without 'India', then first 2 words, then first word. Accept only a result whose
    name words are all inside the legal name (so 'Hindustan Times' never matches Hindustan Unilever)."""
    words = [w for w in re.sub(r"\(.*?\)", " ", casual(legal)).split() if w.lower() not in ("india", "(india)")]
    tries = [" ".join(words), " ".join(words[:2]), words[0] if words and len(words[0]) >= 5 else None]
    legal_t = set(key(legal).split())
    last = None
    for q in dict.fromkeys(t for t in tries if t):
        res = cb_query(q)
        best = None
        for c in res:
            cn = set(key(c.get("name", "")).split())
            dom = (c.get("domain") or "").lower()
            if not dom or JUNK.search(dom) or not cn or not cn <= legal_t:
                continue
            tld = dom.rsplit(".", 1)[-1]
            if len(tld) == 2 and tld != "in":   # daikin.com.sg etc: a foreign site, not the Indian entity
                continue
            score = len(cn & legal_t) / len(cn | legal_t)
            lk = key(legal).split()
            single_ok = (len(cn) == 1 and len(lk) <= 2 and lk[0] in cn and len(lk[0]) >= 6 and lk[0] not in GENERIC)
            if score > 0.5 or single_ok:
                if not best or score > best[0]:
                    best = (score, dom, c.get("name"))
        if best:
            return best[1], best[2]
        last = res[0].get("name") if res else last
        time.sleep(0.3)
    return None, last


LAST = [0.0]


def apollo(domain, titles):
    gap = 0.5 - (time.time() - LAST[0])
    if gap > 0:
        time.sleep(gap)
    LAST[0] = time.time()
    body = {"q_organization_domains_list": [domain], "person_titles": titles, "person_locations": ["India"], "per_page": 100}
    req = urllib.request.Request("https://api.apollo.io/api/v1/mixed_people/api_search", data=json.dumps(body).encode(), method="POST",
                                 headers={"x-api-key": KEY, "Content-Type": "application/json", "Cache-Control": "no-cache"})
    for _ in range(3):
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=60).read())
            return r.get("total_entries", 0), [{"id": p.get("id"), "first": p.get("first_name"), "last_obf": p.get("last_name_obfuscated"),
                                                 "title": p.get("title"), "has_email": p.get("has_email"),
                                                 "org": (p.get("organization") or {}).get("name"),
                                                 "refreshed": p.get("last_refreshed_at")} for p in r.get("people", [])]
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print("apollo 429, sleep 2 min", flush=True); time.sleep(120); continue
            raise
        except (TimeoutError, OSError) as e:   # 18 Oct: a read timeout at company 2,829 killed the whole run
            print(f"apollo {type(e).__name__}, retry in 20s", flush=True); time.sleep(20); continue
    return 0, []


def build_pool():
    ours, psu, legal = collections.defaultdict(float), set(), {}
    for r in csv.DictReader(open(MCA, encoding="utf-8-sig")):
        k = key(r["Company Name"])
        if r["PSU/Non-PSU"].strip().upper() == "PSU":
            psu.add(k)
        if r["Financial Year"] in FY and r["CSR State"] in ST:
            try:
                ours[k] += float(r["Project Amount Spent (In INR Cr.)"] or 0)
            except ValueError:
                pass
            legal[k] = r["Company Name"]
    seen = set()   # searched before or already emailed
    for fn in ["csr-india-search.jsonl", "csr-india-name-search.jsonl", "csr-domain-search-388.jsonl"]:
        for l in open(D + fn):
            j = json.loads(l); seen.add(key(j.get("company") or ""))
    for p in [D + "ches-companies-sweetspot-FULL.csv", D + "ches-contacts-sweetspot-FULL.csv", D + "CHES-ALL-LEADS.csv"] + glob.glob(D + "archive/instantly-*/leads.csv"):
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            seen.add(key(r.get("company_legal") or "")); seen.add(key(r.get("company") or r.get("company_name") or ""))
    void = {key(v["company_legal"]) for v in json.load(open(D + "void-companies.json"))["companies"]}
    pool = [(legal[k], round(v, 2)) for k, v in ours.items() if v >= MIN_CR and k not in psu and k not in seen and k not in void and k]
    pool.sort(key=lambda x: -x[1])
    return pool


def main():
    pool = build_pool()
    done = set()
    if os.path.exists(OUT):
        done = {json.loads(l)["company"] for l in open(OUT)}
    todo = [p for p in pool if p[0] not in done]
    print(f"pool {len(pool)} companies, {len(todo)} to go", flush=True)
    bad = set(json.load(open(D + "bad-domains.json")).get("domains", {}))
    stats = collections.Counter()
    for i, (co, sp) in enumerate(todo, 1):
        if os.path.exists(STOP):
            print("STOP file", flush=True); break
        dom, cbname = clearbit(co)
        rec = {"company": co, "our_cr": sp, "domain": dom, "clearbit_name": cbname, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
        if dom and dom not in bad:
            tot, ppl = apollo(dom, CSR_T)
            rec["csr_total"], rec["csr_people"] = tot, ppl
            if not any(p["has_email"] for p in ppl):
                tot2, ppl2 = apollo(dom, TOP_T)
                rec["top_total"], rec["top_people"] = tot2, ppl2
            stats["resolved"] += 1
        else:
            stats["bad domain" if dom else "no domain"] += 1
        open(OUT, "a").write(json.dumps(rec) + "\n")
        time.sleep(0.6)
        if i % 50 == 0:
            print(f"[{i}/{len(todo)}] {dict(stats)} last: {co[:40]} -> {dom}", flush=True)
    open(D + "search-log.jsonl", "a").write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "platform": "clearbit + apollo api_search (free)",
                                                        "query": "mca-pool >=25L our states non-PSU untouched", "companies": len(todo), "stats": dict(stats)}) + "\n")
    print("DONE", dict(stats), flush=True)


if __name__ == "__main__":
    main()
