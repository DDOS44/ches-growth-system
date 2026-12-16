"""Round 7 item 6 (2 Dec 2026): open each hand-list site in Scrapling's real browser with certificate verification ON, choose the LEAST permissive cookie option,
wait for the network to go quiet, and record what the page really shows plus the JSON/XHR calls it makes (a tender feed shows up there).
Read-only. Never solves a captcha, never logs in, never submits. One session, 6-12 s between sites.
  python tools/handlist_probe.py <out.json> [name-substring ...]"""
import json
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import fetch_pages as FP  # noqa: E402

REJECT = ["reject all", "reject", "decline", "only necessary", "necessary only", "essential only", "deny", "no thanks", "refuse", "customi[sz]e"]
CAPTCHA = re.compile(r"(?i)captcha|enter the (code|text)|verify you are human|unusual traffic|access denied|just a moment")
TENDERISH = re.compile(r"(?i)tender|nit\b|rfp|eoi|expression of interest|bid|notice|quotation|empanel")


def probe(session, name, url):
    xhr, state = [], {"rejected": ""}

    def setup(page):
        page.on("response", lambda r: xhr.append((r.url, r.status, (r.headers or {}).get("content-type", ""))))

    def action(page):
        import re as _re
        for label in REJECT:
            try:
                b = page.get_by_role("button", name=_re.compile(label, _re.I)).first
                if b.is_visible(timeout=800):
                    b.click(timeout=1500)
                    state["rejected"] = label
                    break
            except Exception:  # noqa: BLE001
                continue
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:  # noqa: BLE001
            pass
        page.wait_for_timeout(2500)

    row = dict(name=name, url=url)
    t0 = time.time()
    try:
        p = session.fetch(url, page_setup=setup, page_action=action)
        body = p.body.decode("utf-8", errors="ignore") if isinstance(p.body, (bytes, bytearray)) else str(p.body)
        txt = FP.to_text(body, url)
        links = re.findall(r'href="([^"]+)"', body)
        row.update(status=p.status, final_url=str(p.url), chars=len(txt), captcha=bool(CAPTCHA.search(txt[:4000])), tenderish=len(TENDERISH.findall(txt)),
                   pdf_links=sum(1 for l in links if ".pdf" in l.lower()), dates=len(re.findall(r"\b\d{1,2}[./-]\d{1,2}[./-]20\d{2}\b|\b\d{1,2} [A-Z][a-z]{2,8},? 20\d{2}\b", txt)),
                   cookie_choice=state["rejected"], sample=re.sub(r"\s+", " ", txt)[:260], error="")
        feeds = [(u, s, c) for u, s, c in xhr if re.search(r"(?i)json|xml", c or "") or re.search(r"(?i)/api/|\.json|ajax|getdata|tender|notice|list", u)]
        row["xhr_feeds"] = [dict(url=u[:200], status=s, ctype=c[:40]) for u, s, c in feeds if not re.search(r"(?i)google|gstatic|facebook|analytics|doubleclick|cloudflare|fonts|\.css|\.js(\?|$)|\.png|\.jpg|\.svg", u)][:12]
    except Exception as e:  # noqa: BLE001
        row.update(status=None, error=f"{e.__class__.__name__}: {str(e)[:200]}", chars=0, xhr_feeds=[])
    row["secs"] = round(time.time() - t0, 1)
    return row


def main():
    out = sys.argv[1]
    only = [a.lower() for a in sys.argv[2:]]
    h = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "handlist.json")))
    sites = [(x["name"], x["url"]) for k in ("not_loaded", "other") for x in h[k]]
    if only:
        sites = [s for s in sites if any(o in s[0].lower() for o in only)]
    from scrapling.fetchers import StealthySession
    rows = []
    with StealthySession(headless=True, real_chrome=True, network_idle=False, timeout=90000, additional_args={"ignore_https_errors": False}) as s:
        for name, url in sites:
            r = probe(s, name, url)
            rows.append(r)
            print(f"[probe] {name[:50]:50} {r.get('status')} chars {r.get('chars')} tenderish {r.get('tenderish')} captcha {r.get('captcha')} xhr {len(r.get('xhr_feeds', []))} {r.get('error', '')[:60]}", flush=True)
            json.dump(rows, open(out, "w"), indent=1, ensure_ascii=False)
            time.sleep(random.uniform(6, 12))


if __name__ == "__main__":
    main()
