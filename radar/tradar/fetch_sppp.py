"""Round 7 item 6 (2 Dec 2026): Rajasthan State Public Procurement Portal (sppp.rajasthan.gov.in), read through the portal's OWN public list.

The Bid Search form needs a captcha; the 'Latest Active Bid' list (bidlist.php) does NOT. It is a server-side DataTable of every active bid (about 2,900). The browser loads
the list page, the page's own DataTable is searched with each CHES keyword (English and Hindi) and the visible rows are read: no captcha is solved or bypassed, nothing is
logged into, and the certificate is verified (ignore_https_errors False). Each keyword search is one request of the portal's own script; there is a pause between them.
The rows come back in the same shape the GePNIC reader gives (title, tender_id, closes_raw, org), so the e-proc filters and cards apply unchanged.

Child process: python -m tradar.fetch_sppp  ->  one JSON line {rows, tender_count, errors, partial}."""
import json
import os
import re
import sys
import time

from . import config as C

LIST_URL = "https://sppp.rajasthan.gov.in/bidlist.php"
START_URL = "https://sppp.rajasthan.gov.in/bidsearch.php"          # the list page redirects to the home page unless the portal has set its session cookie first
KEYWORDS = ["awareness", "IEC", "camp", "training", "screening", "survey", "NGO", "health", "nutrition", "school", "sanitation", "disability", "women",
            "जागरूकता", "शिविर", "प्रशिक्षण", "स्वास्थ्य", "सर्वे", "एनजीओ", "पोषण"]
UBN = re.compile(r"\b([A-Z]{2,6}\d{4}[A-Z]{2,6}\d{3,7})\b")
NIB = re.compile(r"NIB Code:\s*(\S+)")
JS = """async (kws) => {
  const dt = jQuery('#examplesearch').DataTable(); const out = {}; const errs = [];
  for (const kw of kws) {
    try {
      await new Promise((res, rej) => { const t = setTimeout(() => rej(new Error('draw timeout')), 20000); dt.one('draw', () => { clearTimeout(t); setTimeout(res, 400); }); dt.page.len(100).search(kw).draw(); });
      const info = dt.page.info();
      out[kw] = {total: info.recordsDisplay, rows: [...document.querySelectorAll('#examplesearch tbody tr')].map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))};
    } catch (e) { errs.push(kw + ': ' + e.message); }
    await new Promise(r => setTimeout(r, 1200));
  }
  return {out, errs, total: dt.page.info().recordsTotal};
}"""


def parse_rows(cells_list):
    """DataTable cells -> e-proc rows. Columns: S NO | Publish | Bid submission end | Bid opening | Bid title (+UBN, NIB code) | Department | Corrigendum/Appeal | Details."""
    rows = []
    for c in cells_list:
        if len(c) < 6 or not c[0].strip().isdigit():
            continue
        cell = c[4]
        ubn = UBN.search(cell)
        title = NIB.sub("", UBN.sub("", cell)).strip(" -|")
        rows.append(dict(published=c[1], closes_raw=c[2], opening=c[3], title=title or cell, ref=(NIB.search(cell).group(1) if NIB.search(cell) else ""),
                         tender_id=ubn.group(1) if ubn else "", org=c[5]))
    return rows


def read_sppp(portal=None, runner=None, pause=0.0):
    """dict(rows, tender_count, orgs, pages, errors, partial). `runner()` -> {out, errs, total} (tests inject a fake)."""
    res = dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[], partial=False)
    d = runner() if runner else _browser()
    if d.get("error"):
        res["errors"].append(d["error"])
        res["partial"] = True
        return res
    seen = set()
    for kw, v in (d.get("out") or {}).items():
        for r in parse_rows(v.get("rows") or []):
            k = r["tender_id"] or (r["title"] + r["closes_raw"])
            if k in seen:
                continue
            seen.add(k)
            res["rows"].append(r)
        if (v.get("total") or 0) > 100:
            res["errors"].append(f"keyword '{kw}' matched {v['total']} bids, first 100 read")          # said, not hidden; the next daily read sees the newest first
    res["pages"] = len(d.get("out") or {})
    if d.get("errs"):
        res["errors"] += d["errs"][:3]
        res["partial"] = True
    return res


def _browser():
    out = {}

    def act(page):
        try:
            if "bidlist" not in page.url:                       # the portal's own link, clicked like a visitor would (a direct jump to bidlist.php is redirected home)
                page.wait_for_timeout(3000)
                with page.expect_navigation(timeout=40000):
                    page.get_by_text("Latest Active Bid").first.click()
            page.wait_for_selector("#examplesearch tbody tr", timeout=45000)
            out.update(page.evaluate(JS, KEYWORDS, isolated_context=False))          # the page's own jQuery lives in the main world
        except Exception as e:  # noqa: BLE001
            out["error"] = f"{e.__class__.__name__}: {str(e)[:200]}"
    try:
        from scrapling.fetchers import StealthyFetcher
        StealthyFetcher.fetch(START_URL, headless=True, real_chrome=True, network_idle=False, timeout=240000, page_action=act, additional_args={"ignore_https_errors": False})
    except Exception as e:  # noqa: BLE001
        out["error"] = out.get("error") or f"{e.__class__.__name__}: {str(e)[:200]}"
    return out


# ------------------------------------------------------------------ round 8 item 1: each bid's own detail page and its NIB / bid PDFs
DOCS_DIR = os.path.join(C.DATA, "sppp_docs")
CAPTCHA_WORDS = re.compile(r"(?i)captcha|enter the (?:code|text) shown|security code")
SEARCH_JS = """async (ubn) => {
  const dt = jQuery('#examplesearch').DataTable();
  await new Promise((res, rej) => { const t = setTimeout(() => rej(new Error('draw timeout')), 20000); dt.one('draw', () => { clearTimeout(t); setTimeout(res, 300); }); dt.page.len(10).search(ubn).draw(); });
  const a = [...document.querySelectorAll('#examplesearch tbody tr')].map(r => r.querySelector('a.detailsanchor')).find(x => x && x.closest('tr').innerText.includes(ubn));
  if (!a) return {found: false};
  document.cform.bid.value = a.dataset.id; document.cform.target = '_self'; document.cform.action = 'https://sppp.rajasthan.gov.in/biddetail_public.php';
  setTimeout(() => { try { procesSafePost('cform', ['bid', 'cmkdk']); } catch (e) { document.cform.submit(); } }, 200);
  return {found: true};
}"""
DETAIL_JS = """() => ({text: document.body.innerText, links: [...document.querySelectorAll('a')].map(a => [a.innerText.trim().slice(0, 60), a.href]).filter(x => /getPDFFile/.test(x[1])),
  captcha: !!document.querySelector('img[src*=aptcha],input[name*=aptcha]')})"""
PDF_JS = """async (u) => { const r = await fetch(u, {credentials: 'include'}); const b = new Uint8Array(await r.arrayBuffer()); let s = ''; const n = 0x8000;
  for (let i = 0; i < b.length; i += n) { s += String.fromCharCode.apply(null, b.subarray(i, i + n)); } return {status: r.status, ctype: r.headers.get('content-type'), b64: btoa(s)}; }"""
MAX_PDF = 15 * 1024 * 1024


def doc_dir(ubn, root=None):
    return os.path.join(root or DOCS_DIR, re.sub(r"[^A-Za-z0-9_-]+", "_", ubn))


def read_manifest(ubn, root=None):
    try:
        with open(os.path.join(doc_dir(ubn, root), "manifest.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_docs(ubn, res, root=None):
    """Write one bid's detail text and PDFs under data/sppp_docs/<UBN>/ and a manifest. `res` = dict(text, pdfs=[(label, bytes)], captcha, error)."""
    d = doc_dir(ubn, root)
    os.makedirs(d, exist_ok=True)
    files = []
    if res.get("text"):
        p = os.path.join(d, "detail.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("SPPP-DETAIL\n" + res["text"])
        files.append(p)
    for i, (label, data) in enumerate(res.get("pdfs") or []):
        if data[:4] != b"%PDF" or len(data) > MAX_PDF:
            continue
        p = os.path.join(d, f"doc{i + 1}.pdf")
        with open(p, "wb") as f:
            f.write(data)
        files.append(p)
    m = dict(ubn=ubn, files=files, captcha=bool(res.get("captcha")), error=res.get("error", ""), saved=dt_now())
    with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1)
    return m


def dt_now():
    import datetime
    return datetime.datetime.now().isoformat(timespec="seconds")


def detail_fields(text):
    """The structured part of the bid detail page as plain facts: entity, NIB code/reference, bid type and amount, critical dates."""
    out = {}
    for label, key in (("Procuring Entity Name", "entity"), ("NIB Code", "nib"), ("NIB Reference no", "nib_ref"), ("Bid Type", "bid_type"), ("Bid Amount", "bid_amount"),
                       ("Bid Submission End Date", "closes"), ("Bid Open Date", "opens"), ("Office Address", "address")):
        m = re.search(re.escape(label) + r":?\t([^\n]+)", text or "")
        if m:
            out[key] = m.group(1).strip()
    return out


def _reopen_list(page, force_start=False):
    """Back to the active-bid list after a detail page (go_back does not re-draw the DataTable). With the portal's session cookie set, a direct load of bidlist.php works."""
    if not force_start:
        try:
            page.goto(LIST_URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_selector("#examplesearch tbody tr", timeout=30000)
            return
        except Exception:  # noqa: BLE001
            pass
    page.goto(START_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)
    with page.expect_navigation(timeout=40000):
        page.get_by_text("Latest Active Bid").first.click()
    page.wait_for_selector("#examplesearch tbody tr", timeout=45000)


def child_docs(ubns):
    """In ONE browser session: for each UBN search the list, post the portal's own details form, read the page, fetch each PDF in-page. Returns {ubn: {text, pdfs b64, captcha, error}}."""
    import base64
    out = {}

    def act(page):
        try:
            if "bidlist" not in page.url:
                page.wait_for_timeout(3000)
                with page.expect_navigation(timeout=40000):
                    page.get_by_text("Latest Active Bid").first.click()
            page.wait_for_selector("#examplesearch tbody tr", timeout=45000)
        except Exception as e:  # noqa: BLE001
            for u in ubns:
                out[u] = dict(error=f"list never loaded: {e.__class__.__name__}")
            return
        for u in ubns:
            r = dict(text="", pdfs=[], captcha=False, error="")
            try:
                f = page.evaluate(SEARCH_JS, u, isolated_context=False)
                if not f.get("found"):
                    r["error"] = "bid not in the active list any more"
                else:
                    page.wait_for_url("**/biddetail_public.php", timeout=30000)
                    page.wait_for_load_state("domcontentloaded")
                    d = page.evaluate(DETAIL_JS, isolated_context=False)
                    r["text"], r["captcha"] = d["text"], bool(d["captcha"] or CAPTCHA_WORDS.search(d["text"][:3000]))
                    seen = set()
                    for label, href in d["links"]:
                        if href in seen or r["captcha"]:
                            continue
                        seen.add(href)
                        v = page.evaluate(PDF_JS, href, isolated_context=False)
                        if v.get("status") == 200 and v.get("b64"):
                            r["pdfs"].append([label, v["b64"]])
                        else:
                            r["error"] = (r["error"] + f" pdf http {v.get('status')};").strip()
                    _reopen_list(page)
            except Exception as e:  # noqa: BLE001
                r["error"] = f"{e.__class__.__name__}: {str(e)[:160]}"
                try:                                             # recover to the list for the next bid
                    _reopen_list(page, force_start=True)
                except Exception:  # noqa: BLE001
                    out[u] = r
                    for rest in ubns[ubns.index(u) + 1:]:
                        out[rest] = dict(error="list could not be reopened")
                    return
            out[u] = r
            page.wait_for_timeout(1500)
    try:
        from scrapling.fetchers import StealthyFetcher
        StealthyFetcher.fetch(START_URL, headless=True, real_chrome=True, network_idle=False, timeout=60000 + 45000 * max(1, len(ubns)), page_action=act, additional_args={"ignore_https_errors": False})
    except Exception as e:  # noqa: BLE001
        for u in ubns:
            out.setdefault(u, dict(error=f"{e.__class__.__name__}: {str(e)[:160]}"))
    return {u: dict(v, pdfs=v.get("pdfs") or []) for u, v in out.items()}


def fetch_docs(ubns, root=None, runner=None, timeout=None):
    """Download the detail page + PDFs of the given bids into data/sppp_docs/ (skips a bid that already has a manifest without error). Returns {ubn: manifest}."""
    import base64
    todo = [u for u in ubns if not (read_manifest(u, root) or {}).get("files")]
    got = {u: read_manifest(u, root) for u in ubns if u not in todo}
    if todo:
        raw = runner(todo) if runner else _run_docs_child(todo, timeout)
        for u in todo:
            r = raw.get(u) or dict(error="no result")
            pdfs = []
            for label, b64 in r.get("pdfs") or []:
                try:
                    pdfs.append((label, base64.b64decode(b64)))
                except ValueError:
                    pass
            got[u] = save_docs(u, dict(r, pdfs=pdfs), root)
    return got


def _run_docs_child(ubns, timeout=None):
    import subprocess
    from .fetch_pages import kill_group
    timeout = timeout or (120 + 60 * len(ubns))
    proc = subprocess.Popen([sys.executable, "-m", "tradar.fetch_sppp", "--docs", json.dumps(ubns)], cwd=C.ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        return {u: dict(error="timeout") for u in ubns}
    try:
        return json.loads(out.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return {u: dict(error="browser child gave no JSON") for u in ubns}


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--docs":
        sys.stdout.write(json.dumps(child_docs(json.loads(sys.argv[2])), ensure_ascii=False))
        sys.stdout.flush()
        os._exit(0)
    try:
        r = read_sppp()
    except Exception as e:  # noqa: BLE001
        r = dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[f"reader crashed: {e.__class__.__name__}: {str(e)[:120]}"], partial=True)
    sys.stdout.write(json.dumps(r, ensure_ascii=False))
    sys.stdout.flush()
