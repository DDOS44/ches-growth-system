#!/usr/bin/env python3
"""
CHES — resolve the 502 Apollo-unresolved companies to their official website via Bing.

Zero risk to any account: this is Scrapling's stealth browser hitting Bing, not
LinkedIn, not logged into anything. Bing is used because Google and DuckDuckGo
captcha under parallel/bulk load (noted in references/recruitment-leadgen-pipeline.md).

Output: ches-UNRESOLVED-with-domains.csv  (adds domain + confidence + source_url)
Checkpoints every company so it can resume.

Run:  python ches_bing_resolve.py [limit]
"""
import csv, json, os, re, sys, time, random, urllib.parse, base64
from scrapling.fetchers import StealthyFetcher

DATA = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/data/"
SRC = DATA + "ches-UNRESOLVED-companies.csv"
CKPT = DATA + "bing-domains.checkpoint.json"
OUT = DATA + "ches-UNRESOLVED-with-domains.csv"

# hosts that are directories/aggregators, never the company's own site
JUNK = re.compile(r"(zaubacorp|tofler|indiafilings|thecompanycheck|instafinancials|"
                  r"linkedin\.com|facebook\.com|twitter\.com|x\.com|youtube\.com|"
                  r"justdial|indiamart|tradeindia|exportersindia|bing\.com|google\.|"
                  r"wikipedia|glassdoor|ambitionbox|naukri|indeed|crunchbase|"
                  r"bloomberg|reuters|moneycontrol|economictimes|business-standard|"
                  r"screener\.in|tradingview|nseindia|bseindia|mca\.gov|zoominfo|"
                  r"rocketreach|apollo\.io|lusha|signalhire|leadiq|dnb\.com|"
                  r"yellowpages|sulekha|quikr|olx|amazon\.|flipkart)", re.I)

def host_of(u):
    try:
        h = urllib.parse.urlparse(u).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""

def tokens(name):
    n = re.sub(r"\b(private|limited|ltd|pvt|company|corporation|corp|india|the|and|"
               r"industries|enterprises|group|holdings|projects|infrastructure)\b", " ", name.lower())
    return [t for t in re.split(r"[^a-z0-9]+", n) if len(t) > 2]

def score(host, name):
    """how confidently does this host belong to this company"""
    if not host or JUNK.search(host): return 0
    stem = host.split(".")[0]
    toks = tokens(name)
    if not toks: return 0
    joined = "".join(toks)
    if stem == joined: return 100
    if joined.startswith(stem) and len(stem) >= 5: return 90
    if stem in joined or joined in stem: return 80
    # acronym: APCPL == Aravali Power Company Private Limited
    words = [w for w in re.split(r"[^a-z0-9]+", name.lower()) if w]
    acro_full = "".join(w[0] for w in words)
    acro_core = "".join(t[0] for t in toks)
    if stem and stem in (acro_full, acro_core) and len(stem) >= 3: return 85
    hits = sum(1 for t in toks if t in stem)
    if hits >= 2: return 70
    if hits == 1 and len(toks) == 1: return 65
    if hits == 1: return 40
    return 10

def bing(company, tries=3):
    q = f'"{company}" official website'
    url = "https://www.bing.com/search?q=" + urllib.parse.quote(q)
    for t in range(tries):
        try:
            page = StealthyFetcher.fetch(url, headless=True, network_idle=True, timeout=60000)
            if page.status != 200:
                time.sleep(20); continue
            out = []
            for b in page.css(".b_algo"):
                real = ""
                links = b.css("h2 a")
                if links:
                    href = links[0].attrib.get("href", "")
                    # Bing wraps results in /ck/a?...&u=a1<base64url>
                    m = re.search(r"[?&]u=a1([A-Za-z0-9_\-]+)", href)
                    if m:
                        s2 = m.group(1) + "=" * (-len(m.group(1)) % 4)
                        try: real = base64.urlsafe_b64decode(s2).decode("utf8", "ignore")
                        except Exception: real = ""
                    elif href.startswith("http") and "bing.com" not in href:
                        real = href
                if not real:                       # fallback: visible cite text
                    c = b.css("cite")
                    if c:
                        t = c[0].text.strip().split(" ")[0]
                        if t.startswith("http"): real = t
                if real: out.append(real)
            return out
        except Exception as e:
            print(f"    retry {t+1}: {type(e).__name__}", flush=True)
            time.sleep(15 + t * 15)
    return []

rows = list(csv.DictReader(open(SRC)))
limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(rows)
done = json.load(open(CKPT)) if os.path.exists(CKPT) else {}
print(f"{len(rows)} companies | {len(done)} already done | processing up to {limit}", flush=True)

n = 0
for r in rows:
    name = r["company_name"]
    if name in done: continue
    if n >= limit: break
    n += 1
    hrefs = bing(name)
    best, best_s, best_url = "", 0, ""
    for h in hrefs:
        ho = host_of(h); s = score(ho, name)
        if s > best_s:
            best, best_s, best_url = ho, s, h
    done[name] = {"domain": best if best_s >= 65 else "",
                  "confidence": best_s,
                  "source_url": best_url if best_s >= 65 else "",
                  "candidates": [host_of(h) for h in hrefs[:5]]}
    mark = "OK " if best_s >= 65 else "   "
    print(f"[{n:>4}] {mark}{name[:44]:46s} -> {best or '-':28s} ({best_s})", flush=True)
    json.dump(done, open(CKPT, "w"))
    time.sleep(random.uniform(2.5, 5.5))          # polite, human-ish pacing

# write output
out_rows = []
for r in rows:
    d = done.get(r["company_name"])
    if not d: continue
    out_rows.append(dict(r, domain=d["domain"], domain_confidence=d["confidence"],
                         source_url=d["source_url"]))
if out_rows:
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader(); w.writerows(out_rows)

got = sum(1 for v in done.values() if v["domain"])
print("\n" + "=" * 56)
print(f"processed        {len(done)}")
print(f"domain resolved  {got}  ({100*got/max(len(done),1):.0f}%)")
print(f"wrote            {OUT}")
