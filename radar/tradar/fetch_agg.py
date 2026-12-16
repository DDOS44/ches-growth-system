"""Aggregator channels: TenderDetail and BidAssist keyword sweeps by plain URL (public, no login, no captcha), plus the detail page of a tender.
Parsers are ported unchanged from the research scripts (agg_tenderdetail.py, agg_bidassist.py, fetch_agg_details.py)."""
import datetime as dt
import html
import json
import random
import re
import time
import urllib.parse

from . import config as C

strip = lambda s: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()  # noqa: E731

TD_CARD = re.compile(r'<div class="tc tender-card">(.*?)(?=<div class="tc tender-card">|<!-- PAGINATION|</section|$)', re.S)
BA_LD = re.compile(r'<script type="application/ld\+json">(\{"@context":"https://schema.org","@type":"ItemList".*?)</script>', re.S)


SLEPT = "slept"          # status returned when a request came back long after its limit (wall clock): the Mac slept during it


def get(url, timeout=None):
    """One page, hard limit `timeout` seconds (default C.AGG_REQUEST_TIMEOUT). Verified 23 Nov: curl honours it (5 s against a black-hole
    address = 5.0 s). If the call returns more than C.SLEPT_REQUEST_MARGIN s AFTER its limit by the WALL clock, the Mac slept during it:
    return (SLEPT, reason) so the caller stops the stage instead of hammering a frozen network."""
    from scrapling.fetchers import Fetcher
    timeout = timeout or C.AGG_REQUEST_TIMEOUT
    t0 = time.time()
    try:
        r = Fetcher.get(url, timeout=timeout, retries=1)
        return r.status, (r.body.decode("utf-8", errors="ignore") if isinstance(r.body, (bytes, bytearray)) else str(r.body))
    except Exception as e:  # noqa: BLE001
        took = time.time() - t0
        if took > timeout + C.SLEPT_REQUEST_MARGIN:
            return SLEPT, f"{e.__class__.__name__} after {took:.0f} s wall clock (limit {timeout} s): the Mac slept"
        return None, e.__class__.__name__


def parse_td(b):
    out = []
    for m in TD_CARD.finditer(b):
        c = m.group(1)
        link = re.search(r'<a class="tc-title" href="([^"]+)">(.*?)</a>', c, re.S)
        if not link:
            continue
        tid = re.search(r"TenderNotice/(\d+)/", link.group(1))
        tags = [strip(x) for x in re.findall(r'<small class="tc-m badge[^>]*>(.*?)</small>', c, re.S)]
        txt = strip(c)
        closes = re.search(r"Closes\s+([A-Za-z]{3,9}\.?\s+\d{1,2},?\s+20\d\d)", txt)      # round 2 (audit 34): 'Sept' / 'September' too
        val = re.search(r"₹\s*([\d.,]+\s*(?:Lakh|Crore|Thousand)?)", txt)
        state = re.search(r"(?:Tender Document|Corrigendum)\s+(?:Corrigendum\s+)?([A-Z][A-Za-z &]+?)\s*(?:View Notice|$)", txt)
        try:
            from .eligibility import parse_dates
            cl = (parse_dates(closes.group(1)) or [""])[0] if closes else ""
        except ValueError:
            cl = ""
        out.append(dict(id=tid.group(1) if tid else "", title=strip(link.group(2)), url="https://www.tenderdetail.com" + link.group(1), tags=tags,
                        closes=cl, value=val.group(1).strip() if val else "", state=state.group(1).strip() if state else "", raw=txt[-160:], source="TenderDetail"))
    return [c for c in out if c["id"]]


def parse_ba(b):
    m = BA_LD.search(b)
    if not m:
        return []
    try:
        items = json.loads(m.group(1))["itemListElement"]
    except Exception:  # noqa: BLE001
        return []
    out = []
    for it in items:
        o = it.get("item", {})
        u = o.get("url", "")
        mm = re.search(r"/detail-([0-9a-f-]+)$", u)
        try:
            from .eligibility import parse_dates
            closes = (parse_dates(str(o.get("validThrough", ""))) or [""])[0]       # round 2 (audit 34): any date format, not only '%d %b %Y'
        except ValueError:
            closes = ""
        price = o.get("price")
        out.append(dict(id=mm.group(1) if mm else u, department=strip(o.get("name", "")),
                        title=(strip(o.get("name", "")).replace(" Tender", "", 1) + " | " + strip(o.get("description", "")))[:420],
                        url=u, closes=closes, value=(f"Rs {price:,}" if isinstance(price, (int, float)) else ""), state=o.get("areaServed", ""),
                        category=o.get("category", ""), source="BidAssist"))
    return out


def stated_total(b, which):
    if which == "TenderDetail":
        m = re.search(r"of\s*<span[^>]*>\s*([\d,]+)\s*</span>\s*tenders", b)
    else:
        m = re.search(r"Active\s*\(?([\d,]+)\)?", re.sub(r"<[^>]+>", " ", b))
    return int(m.group(1).replace(",", "")) if m else None


def sweep(which, getter=get, sleep=time.sleep, log=print, budget_s=None, clock=time.time):
    """Run one aggregator sweep. Returns dict(cards, requests, ok_pages, bad_pages, layout_suspects, canary_n, stopped).
    Stops at the first HTTP 429. Keyword order is shuffled so a partial run is not always missing the same keywords."""
    td = which == "TenderDetail"
    parse, per_page, maxp = (parse_td, 50, C.TD_PAGES) if td else (parse_ba, 10, C.BA_PAGES)
    kws = C.KEYWORDS[:]
    random.shuffle(kws)
    cards, requests, ok_pages, bad_pages, suspects, stopped = {}, 0, 0, 0, [], ""
    canary_kw, _ = C.CANARY[which]
    canary_n = None
    deadline = clock() + (budget_s or C.AGG_STAGE_TIMEOUT)      # round 3: WALL-clock budget (monotonic time stops while the Mac sleeps)
    done_kw = 0
    for kw in kws:
        if clock() > deadline:
            stopped = f"stage budget {(budget_s or C.AGG_STAGE_TIMEOUT) // 60} min hit; {len(kws) - done_kw} of {len(kws)} keywords skipped"
            break
        done_kw += 1
        seen_kw = set()
        for pg in range(1, maxp + 1):
            if td:
                u = f"https://www.tenderdetail.com/Indian-tender/{re.sub(r'[^a-z0-9]+', '-', kw.lower()).strip('-')}-tenders" + (f"?page={pg}" if pg > 1 else "")
            else:
                u = f"https://bidassist.com/all-tenders/active?filter=KEYWORD:{urllib.parse.quote(kw)}&sort=RELEVANCE:DESC" + (f"&page={pg}" if pg > 1 else "")
            st, b = getter(u)
            requests += 1
            if st == SLEPT:
                stopped = f"the Mac slept during '{kw}' ({b}); {len(kws) - done_kw} keywords skipped"
                break
            if st == 429:
                stopped = f"HTTP 429 on '{kw}' page {pg}"
                break
            got = parse(b) if st == 200 else []
            if st == 200:
                ok_pages += 1
                tot = stated_total(b, which)
                if not got and tot and (pg - 1) * per_page < tot:      # 'tot' is the keyword's total; a page past the end is legitimately empty
                    suspects.append(f"{kw} p{pg}: page says {tot} tenders, parsed 0")
            else:
                bad_pages += 1
            if kw == canary_kw and pg == 1:
                canary_n = len(got)
            new = [g for g in got if g["id"] not in seen_kw]
            for g in got:
                seen_kw.add(g["id"])
                c = cards.setdefault(g["id"], dict(g, keywords=[]))
                if kw not in c["keywords"]:
                    c["keywords"].append(kw)
            sleep(C.FETCH_PAUSE)
            if len(got) < per_page or not new:
                break
        if stopped:
            break
    log(f"[{which}] {len(cards)} cards, {requests} requests, {bad_pages} bad pages" + (f", STOPPED: {stopped}" if stopped else ""))
    return dict(cards=list(cards.values()), requests=requests, ok_pages=ok_pages, bad_pages=bad_pages, layout_suspects=suspects, canary_n=canary_n, stopped=stopped)


# ---------------- detail pages ----------------
def _clean(b):
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>", "", b, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    return [re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines() if ln.strip()]


def _after(L, label, n=1, start=0):
    for i in range(start, len(L)):
        if L[i].lower() == label.lower():
            return " ".join(L[i + 1:i + 1 + n])
    return ""


def _pdate(s):
    for f in ("%d-%m-%Y", "%d %b %Y", "%b %d, %Y", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s.strip(), f).date().isoformat()
        except ValueError:
            pass
    return ""


def parse_detail(b, source):
    L = _clean(b)
    if source == "TenderDetail":
        k = next((i for i, ln in enumerate(L) if ln.startswith("Tender #")), 0)
        w = L[k:k + 140]
        return dict(issuer_type=" ".join(w[1:3]), authority_name=_after(w, "Authority Name"), tender_no=_after(w, "Tender No"), work_description=_after(w, "Work Description"),
                    location=_after(w, "Location / State") or (_after(w, "City") + ", " + _after(w, "State")), value=_after(w, "Tender Value"), emd=_after(w, "EMD"),
                    doc_fee=_after(w, "Document Fee"), closing=_pdate(_after(w, "Bid Submission")), mode=_after(w, "Tender Type"))
    k = next((i for i, ln in enumerate(L) if ln == "Opening Date"), 0)
    w = L[max(0, k - 12):k + 60]
    op = _after(w, "Opening Date")
    return dict(issuer_type=" ".join(w[:6])[:160], authority_name=_after(w, "Tender Authority"), tender_no=_after(w, "Tender No"), work_description=_after(w, "Description"),
                location=" ".join(x for x in w[:12] if x != ",")[:160], value=_after(w, "Tender Amount"), emd=_after(w, "EMD"), doc_fee=_after(w, "Document Cost"),
                closing=_pdate(next((x for x in w if re.match(r"\d{1,2} [A-Z][a-z]{2} 20\d\d$", x) and x != op), "")))


def fetch_detail(card, getter=get):
    st, b = getter(card["url"], 45)
    if st != 200:
        return None
    d = parse_detail(b, card["source"])
    if d is not None:
        # 16 Nov: the issuer's own notice is a public PDF linked in the page script. The aggregator title is often just its first sentence (boilerplate).
        d["doc_urls"] = re.findall(r"files\.push\('(https?://[^']+)'\)", b or "")[:6]
    return d
