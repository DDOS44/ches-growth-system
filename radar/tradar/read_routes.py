"""Round 10 item 4 (3 Dec 2026): second routes to a notice when the aggregator page gives none (or the document cannot be reached).

Every route is READ-ONLY: no login, no captcha, no account, certificate checks stay ON. A route that needs any of those stops and says so on the card.
Order used by `read_retry.sources`: (1) the lead's own aggregator page, (2) the same bid on the OTHER aggregator, (3) SPPP (Rajasthan bids), (4) the issuer's own site,
(5) the DevNetJobs RFP's own page, (6) NIC e-proc: portal down = 'read when back'.
Nothing here guesses: a match needs the same closing date AND shared issuer words AND shared title words, and two equally good matches mean NO match."""
import datetime as dt
import glob
import json
import os
import re
import urllib.parse

from . import config as C, rules
from . import state as S

STOP = set("and the of for in to at on a an by with under from department office dept govt government services service tender notice bid work works".split())


def words(t, n=3):
    t = re.sub(r"\b(i)\.(e)\.(c)\.?", r"\1\2\3", str(t or "").lower())      # 'I.E.C.' -> 'iec'
    t = re.sub(r"[^a-z0-9ऀ-ॿ ]+", " ", t.replace("&amp", " ").replace("/", " "))
    return {w for w in t.split() if len(w) >= n and w not in STOP}


def norm_title(t):
    return re.sub(r"[^a-z0-9ऀ-ॿ]+", " ", str(t or "").lower()).strip()


# ---------------------------------------------------------------------------------------------------------------- DevNetJobs board -> the RFP's own page
def devnet_rows(board_html):
    """[(job_id or '', board title)] one per grid row. The board shows each title as a javascript postback (no URL), but the row's logo file is joblogos/<job_id>.png and
    jobdescription.aspx?job_id=<id> is a public page (checked 3 Dec 2026 on job 308727)."""
    out = []
    for chunk in re.split(r'<tr class="gridRow">', board_html or "")[1:]:
        t = re.search(r'lblJobTitle_\d+">([^<]+)<', chunk)
        j = re.search(r'joblogos/(\d+)\.\w+', chunk)
        if t:
            out.append((j.group(1) if j else "", re.sub(r"\s+", " ", t.group(1)).strip()))
    return out


def devnet_detail_url(title, board_html, base="https://devnetjobsindia.org/"):
    """The RFP's own detail URL for a board lead, or '' when no row matches the title (board titles are cut with '...'), the row has no id, or two rows match."""
    want = norm_title(title)
    hits = []
    for jid, row in devnet_rows(board_html):
        r = norm_title(row.rstrip(".… "))
        n = min(len(want), len(r))
        if jid and n >= 30 and want[:n] == r[:n]:                 # either side may be the cut-off one
            hits.append(jid)
    hits = list(dict.fromkeys(hits))
    return urllib.parse.urljoin(base, f"jobdescription.aspx?job_id={hits[0]}") if len(hits) == 1 else ""


def devnet_route(L, getter=None):
    """-> dict(page_url, note). Reads the board page, finds the row, checks the detail page's own title agrees before trusting the id."""
    if getter is None:
        from .fetch_agg import get as getter
    board = L.get("url") or ""
    if "devnetjobsindia.org" not in board or "jobdescription.aspx" in board:
        return dict(page_url="", note="")
    try:
        st, html = getter(board, 30)
    except Exception as e:  # noqa: BLE001
        return dict(page_url="", note=f"DevNetJobs board not read ({e.__class__.__name__})")
    if st != 200 or not html:
        return dict(page_url="", note=f"DevNetJobs board http {st}")
    url = devnet_detail_url(L.get("title") or L.get("what") or "", html, board)
    if not url:
        return dict(page_url="", note="DevNetJobs: the board row for this RFP was not found (title may have changed)")
    try:
        st2, page = getter(url, 30)
    except Exception as e:  # noqa: BLE001
        return dict(page_url="", note=f"DevNetJobs RFP page not read ({e.__class__.__name__})")
    head = norm_title(re.sub(r"<[^>]+>", " ", str(page))) if st2 == 200 else ""
    if not head or norm_title(str(L.get("title") or "")[:40]) not in head:
        return dict(page_url="", note="DevNetJobs: the RFP page found does not carry this title (not used)")
    return dict(page_url=url, note="")


# ---------------------------------------------------------------------------------------------------------------- Rajasthan SPPP
def sppp_rows(root=None):
    """The newest day's SPPP rows that has any (data/eproc/<date>.jsonl, written by every run): [dict(title, ref (NIB code), tender_id (UBN), org, closes)].
    A day on which SPPP could not be reached writes a file with no SPPP rows (3 Dec 2026): that file is skipped, the last good list is used."""
    files = sorted(glob.glob(os.path.join(root or os.path.join(C.DATA, "eproc"), "20??-??-??.jsonl")), reverse=True)
    for fn in files[:10]:
        out = []
        try:
            with open(fn, encoding="utf-8") as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if "SPPP" in str(r.get("portal") or r.get("source") or ""):
                        out.append(r)
        except OSError:
            continue
        if out:
            return out
    return []


def sppp_match(L, rows):
    """The SPPP row for a Rajasthan lead the aggregator hides. Needs the same closing date and EITHER the NIB code / UBN, OR shared issuer words and >= 60% of the shorter title's words.
    Two rows scoring alike = ambiguous = None (never merged on a guess)."""
    if not (L.get("closing") or ""):
        return None
    code = {str(x).strip().upper() for x in (L.get("tender_no"), L.get("ubn"), L.get("nib")) if x and "*" not in str(x)}
    iss = words(f"{L.get('authority') or ''}", 4)
    tw = words(f"{L.get('description') or L.get('title') or ''}")
    scored = []
    for r in rows:
        if r.get("closes") != L["closing"]:
            continue
        if code & {str(r.get("ref") or "").upper(), str(r.get("tender_id") or "").upper()}:
            scored.append((3.0, r))
            continue
        rw, ow = words(r.get("title")), words(r.get("org"), 4)
        if not (rw and tw and iss and ow and (iss & ow)):
            continue
        ov = len(rw & tw) / max(1, min(len(rw), len(tw)))
        if ov >= 0.6 and len(rw & tw) >= 2:
            scored.append((ov + 0.1 * len(iss & ow), r))
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.15 and scored[0][1].get("tender_id") != scored[1][1].get("tender_id"):
        return None
    return scored[0][1]


SPPP_HOME = "https://sppp.rajasthan.gov.in/"
_SPPP_UP = {}


def sppp_reachable(probe=None):
    """One cheap probe per process (10 s, certificate checks ON). SPPP was unreachable on the morning of 3 Dec 2026 and every lead then cost a 3-minute browser timeout; now the first failure
    stops the route for the rest of the run and the card says the portal could not be reached."""
    if "up" not in _SPPP_UP:
        try:
            if probe:
                _SPPP_UP["up"] = bool(probe())
            else:
                import urllib.request
                urllib.request.urlopen(urllib.request.Request(SPPP_HOME, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).close()
                _SPPP_UP["up"] = True
        except Exception:  # noqa: BLE001
            _SPPP_UP["up"] = False
    return _SPPP_UP["up"]


def sppp_route(L, rows=None, fetch_docs=None, detail=None, probe=None):
    """-> dict(urls, note, ubn). Finds the bid on SPPP, saves its detail page + NIB PDFs if not saved yet (fetch_sppp: no captcha solving, a captcha is recorded), returns the saved files."""
    if (L.get("state_hint") or "") not in ("Rajasthan", "") and "rajasthan" not in f"{L.get('url')} {L.get('location')}".lower():
        return dict(urls=[], note="", ubn="")
    row = sppp_match(L, rows if rows is not None else sppp_rows())
    if not row:
        return dict(urls=[], note="", ubn="")
    ubn = row["tender_id"]
    from . import fetch_sppp
    from . import run as runmod
    detail = detail or runmod.sppp_detail
    d = detail(dict(tender_id=ubn, closes=row.get("closes") or ""))
    if not d or not d.get("doc_urls"):
        if not sppp_reachable(probe):
            return dict(urls=[], note=f"found on SPPP as {ubn}, but the SPPP portal could not be reached today: open it by UBN {ubn}", ubn=ubn)
        try:
            (fetch_docs or fetch_sppp.fetch_docs)([ubn])
        except Exception as e:  # noqa: BLE001
            return dict(urls=[], note=f"found on SPPP as {ubn}, but its documents could not be saved ({e.__class__.__name__})", ubn=ubn)
        d = detail(dict(tender_id=ubn, closes=row.get("closes") or ""))
    if d and d.get("captcha"):
        return dict(urls=d.get("doc_urls") or [], note=f"SPPP asks a captcha for this bid (never solved): open it by UBN {ubn}", ubn=ubn)
    if d and d.get("doc_urls"):
        return dict(urls=d["doc_urls"], note="", ubn=ubn)
    return dict(urls=[], note=f"found on SPPP as {ubn}, but no document could be saved: open it by UBN {ubn}", ubn=ubn)


# ---------------------------------------------------------------------------------------------------------------- the other aggregator's copy
def twin_leads(L, ledger):
    """Other tracked leads that are the SAME bid (the dedupe's own rule: same closing, shared words, not two services), excluding L itself."""
    rest = {kk: v for kk, v in (ledger or {}).items() if v is not L and not (v.get("id") == L.get("id") and v.get("source") == L.get("source") and v.get("url") == L.get("url"))}
    out = []
    for kk, v in rest.items():
        one = rules.find_duplicate(L, {kk: v})
        if one:
            out.append(v)
    return out


def twin_urls(L, ledger, getter=None):
    """Aggregator pages of the same bid: this lead's merged `urls` (the dedupe keeps every copy's URL) plus twin leads' urls. -> [url] other than the lead's own."""
    seen, out = {L.get("url")}, []
    for u in list(L.get("urls") or []) + [x for t in twin_leads(L, ledger) for x in ([t.get("url")] + list(t.get("urls") or []))]:
        if u and u not in seen and ("tenderdetail.com" in u or "bidassist.com" in u):
            seen.add(u)
            out.append(u)
    return out


def twin_docs(L, ledger, fetch_detail=None):
    """-> dict(urls, note, via). The first twin page that has documents wins."""
    from . import fetch_agg, regrade
    fd = fetch_detail or fetch_agg.fetch_detail
    for u in twin_urls(L, ledger):
        try:
            d = fd(regrade.card_from(L, u))
        except Exception:  # noqa: BLE001
            d = None
        if d and d.get("doc_urls"):
            return dict(urls=d["doc_urls"], note="", via=u)
    return dict(urls=[], note="", via="")


# ---------------------------------------------------------------------------------------------------------------- the issuer's own site
def issuer_sites():
    return S.read_json(os.path.join(C.ROOT, "config", "issuer_sites.json"), {"sites": []}).get("sites", [])


def issuer_for(L, sites=None):
    text = f"{L.get('title') or ''} {L.get('description') or ''} {L.get('authority') or ''}".lower()
    for s in sites if sites is not None else issuer_sites():
        if re.search(s["match"], text):
            return s
    return None


def find_notice_link(page_text, title, closing):
    """Anchors on an issuer page look like 'link text [https://.../file.pdf]' (fetch_pages.to_text). A link qualifies when its line shares >= 4 title words (60% of the shorter side) and
    the closing date (any common format) is on the line, OR 8+ title words match and the line carries no OTHER date. -> url or ''."""
    tw = words(title)
    dates = set()
    if closing:
        try:
            d = dt.date.fromisoformat(closing)
            dates = {d.strftime("%d.%m.%Y"), d.strftime("%d/%m/%Y"), d.strftime("%d-%m-%Y"), d.strftime("%-d %B %Y").lower(), d.strftime("%d %b %Y").lower(), d.strftime("%-d %b %Y").lower()}
        except ValueError:
            pass
    best, best_n = "", 0
    for ln in str(page_text or "").splitlines():
        m = re.search(r"\[(https?://[^\]\s]+\.(?:pdf|docx?|zip))\]", ln, re.I)
        if not m:
            continue
        lw = words(ln)
        n = len(lw & tw)
        dated = any(x in ln.lower() for x in dates)
        other_date = bool(re.search(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{4}\b|\b\d{1,2} [A-Za-z]{3,9},? \d{4}\b", ln)) and not dated        # a line dated another day is another cycle's notice
        if n >= 4 and n / max(1, min(len(lw), len(tw))) >= 0.6 and (dated or (n >= 8 and not other_date)) and n > best_n:
            best, best_n = m.group(1), n
    return best


def issuer_route(L, sites=None, getter=None):
    """-> dict(urls, note). Plain fetch of the issuer's listed tender / CSR pages (certificate checks ON; a page that fails is named in the note, never retried insecurely)."""
    s = issuer_for(L, sites)
    if not s:
        return dict(urls=[], note="")
    if getter is None:
        from .fetch_agg import get as getter
    from .fetch_pages import to_text
    tried = []
    for page in s.get("pages") or []:
        try:
            st, html = getter(page, 40)
        except Exception as e:  # noqa: BLE001
            tried.append(f"{urllib.parse.urlparse(page).netloc} ({e.__class__.__name__})")
            continue
        if st != 200 or not html:
            tried.append(f"{urllib.parse.urlparse(page).netloc} (http {st})")
            continue
        link = find_notice_link(to_text(html, page), L.get("description") or L.get("title") or "", L.get("closing") or "")
        if link:
            return dict(urls=[link], note="")
        tried.append(f"{urllib.parse.urlparse(page).netloc}{urllib.parse.urlparse(page).path} (read, notice not listed)")
    return dict(urls=[], note=f"issuer {s['name']}: notice not found on its own pages ({'; '.join(tried)[:200]}); search the issuer's site by hand")


# ---------------------------------------------------------------------------------------------------------------- Tehri vs Garhwal (item 5)
LOGISTICS = re.compile(r"(?i)\b(food|tent|stage|catering)\b.{0,60}\b(food|tent|stage|catering)\b|arrangement of (?:food|tent|stage)|supply of (?:food|tent|stage)")
HORT = re.compile(r"(?i)horticulture|उद्यान")


def same_bid_evidence(notice_text):
    """True only when a read notice names food / tent / stage (two of the three) or the horticulture office. A bare similarity in title is NOT evidence."""
    t = str(notice_text or "")
    return bool(LOGISTICS.search(t) or HORT.search(t))
