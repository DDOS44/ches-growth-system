"""Round 6 (S5): web search engines for the discovery channel. Round 7 (2 Dec 2026): Google, Bing and Brave through Scrapling's REAL browser
(`google_browser`, `bing_browser`, `brave_browser`); plain-HTTP Bing/DuckDuckGo stay in the file for tests only; a SearXNG adapter exists but is OFF.

Rules: read-only GET requests, paced by the caller. On the first sign of a captcha or a block the engine raises `Blocked`
and the caller stops that engine for the run and writes a health note. A captcha is never solved, never worked around.
Every result is dict(url, title, snippet, rank, engine)."""
import base64
import html as _html
import re
import urllib.parse

from bs4 import BeautifulSoup


class Blocked(Exception):
    """The engine asked for a captcha, a challenge, or refused us. Stop using it for this run; say so in the health note.
    `.page` keeps the first 1500 characters of the page text (round 7: the 2 Dec live test was blocked on query 2 and nobody could say what the page said)."""

    def __init__(self, msg="", page=""):
        super().__init__(msg)
        self.page = re.sub(r"\s+", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", " ", page or "", flags=re.S | re.I)).strip()[:1500]


BING_BLOCK = re.compile(r"(?i)captcha|unusual traffic|verify you are (a )?human|are you a robot|b_captcha|solve the challenge")
DDG_BLOCK = re.compile(r"(?i)anomaly|unusual traffic|are you (a )?human|bots use duckduckgo|challenge-form|select all squares")


def _bing_real_url(href):
    """Bing wraps results in /ck/a?...&u=a1<base64url>. Decode it; a plain link is returned as it is."""
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        u = (q.get("u") or [""])[0]
        if u.startswith("a1"):
            raw = u[2:]
            raw += "=" * (-len(raw) % 4)
            return base64.urlsafe_b64decode(raw).decode("utf-8", errors="ignore")
    except Exception:  # noqa: BLE001
        pass
    return href


def bing_query(q, max_words=9):
    """Round 8 (2 Dec 2026): Bing answered the quoted query '"call for proposals" NGO partner anaemia NGO 2027-28' with 10 phone-call apps, because it reads quotes plus several terms as a
    phone-call intent. A plain query (no quotes, no intitle:/inurl:/filetype: operators, at most 9 words) gives on-topic CSR and NGO pages. `site:` is kept (Bing supports it)."""
    t = re.sub(r"(?i)\b(?:intitle|inurl|filetype|intext):\s*", "", q or "")
    t = t.replace('"', " ").replace("\u201c", " ").replace("\u201d", " ")
    words, seen = [], set()
    for w in t.split():
        if w.lower() not in seen:
            seen.add(w.lower())
            words.append(w)
    if not any(w.lower().startswith(("csr", "ngo", "ngos")) for w in words):
        words.append("NGO")
    return " ".join(words[:max_words])


def brave_query(q):
    """Round 9 (2 Dec 2026): Brave ignores or mishandles operators (intitle:, inurl:, site:, filetype:, 0 results on several). Brave gets the operator-free version: each operator
    word is dropped and its value kept as a plain word (site:gov.in -> gov.in, filetype:pdf -> pdf). Quoted phrases stay. Google and Bing keep their own versions."""
    t = re.sub(r"(?i)\b(?:intitle|inurl|intext|site|filetype|ext):\s*", "", q or "")
    return re.sub(r"\s+", " ", t).strip()


def parse_bing(html):
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    for li in soup.select("li.b_algo"):
        a = li.select_one("h2 a")
        if not a or not a.get("href"):
            continue
        url = _bing_real_url(a["href"])
        if not url.startswith("http") or "bing.com" in urllib.parse.urlparse(url).netloc:
            continue
        sn = li.select_one(".b_caption p") or li.select_one("p")
        out.append(dict(url=url, title=a.get_text(" ", strip=True), snippet=sn.get_text(" ", strip=True) if sn else "", rank=len(out) + 1, engine="bing"))
    return out


def _ddg_real_url(href):
    h = href or ""
    if h.startswith("//"):
        h = "https:" + h
    try:
        p = urllib.parse.urlparse(h)
        if "duckduckgo.com" in p.netloc and p.path.startswith("/l/"):
            return urllib.parse.parse_qs(p.query).get("uddg", [""])[0]
    except Exception:  # noqa: BLE001
        pass
    return h


def parse_ddg(html):
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    for r in soup.select("div.result, div.web-result"):
        a = r.select_one("a.result__a")
        if not a or not a.get("href"):
            continue
        url = _ddg_real_url(a["href"])
        if not url.startswith("http"):
            continue
        sn = r.select_one(".result__snippet")
        out.append(dict(url=url, title=a.get_text(" ", strip=True), snippet=sn.get_text(" ", strip=True) if sn else "", rank=len(out) + 1, engine="ddg"))
    return out


def parse_searxng(text):
    import json
    try:
        d = json.loads(text)
    except Exception:  # noqa: BLE001
        raise Blocked("SearXNG did not return JSON (is it running with format=json enabled?)")
    out = []
    for r in d.get("results", []):
        if str(r.get("url", "")).startswith("http"):
            out.append(dict(url=r["url"], title=r.get("title", ""), snippet=r.get("content", ""), rank=len(out) + 1, engine="searxng"))
    return out


GOOGLE_BLOCK = re.compile(r"(?i)unusual traffic|/sorry/|recaptcha|captcha-form|our systems have detected|not a robot|before you continue to google")
BRAVE_BLOCK = re.compile(r"(?i)captcha|rate limit|too many requests|are you a robot|verify you are")


def parse_google(html):
    """Google result titles sit in <h3> inside the result link. Links are `/goto?url=...` redirects (resolve_goto). Snippet = div.VwiC3b, else the
    result block's text minus the title. Returns dict(url, goto, title, snippet, rank, engine)."""
    soup = BeautifulSoup(html or "", "html.parser")
    out, seen = [], set()
    for h in soup.find_all("h3"):
        a = h.find_parent("a")
        if not a or not a.get("href"):
            continue
        href = _html.unescape(a["href"])
        title = h.get_text(" ", strip=True)
        key = (title, href[:60])
        if key in seen or not title:
            continue
        seen.add(key)
        block = a
        for _ in range(8):
            block = block.parent
            if block is None or block.name == "body":
                break
            if block.select_one(".VwiC3b") or "tF2Cxc" in (block.get("class") or []) or "MjjYud" in (block.get("class") or []):
                break
        sn = ""
        if block is not None and block.name != "body":
            e = block.select_one(".VwiC3b")
            sn = e.get_text(" ", strip=True) if e else re.sub(r"\s+", " ", block.get_text(" ", strip=True).replace(title, "", 1))[:300]
        goto = href.startswith("/goto") or "google." in urllib.parse.urlparse(href).netloc
        if href.startswith("/"):
            href = "https://www.google.com" + href
        out.append(dict(url=href, goto=goto, title=title, snippet=sn[:400], rank=len(out) + 1, engine="google_browser"))
    return out


def resolve_goto(url, get=None):
    """Google's /goto redirect -> the real address, from the Location header of ONE request to Google (the target site is not opened). '' when it does not resolve."""
    if "google." not in urllib.parse.urlparse(url).netloc:
        return url
    try:
        if get:
            return get(url) or ""
        from curl_cffi import requests
        r = requests.get(url, impersonate="chrome", allow_redirects=False, timeout=30)
        loc = r.headers.get("location") or ""
        return loc if r.status_code in (301, 302, 303, 307, 308) and loc.startswith("http") and "google." not in urllib.parse.urlparse(loc).netloc else ""
    except Exception:  # noqa: BLE001
        return ""


def parse_brave(html):
    """Brave links are `/go/v1#...` redirects that only JavaScript can follow, so the real address is read from the breadcrumb text
    ('https:// host > path > ...'). A breadcrumb Brave shortened (an ellipsis) cannot be trusted, so that result is skipped."""
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    for x in soup.select("div.snippet"):
        if x.get("data-type") != "web":
            continue
        t = x.select_one(".title, .search-snippet-title, .snippet-title")
        crumb = x.select_one(".site-name-wrapper, .netloc, cite")
        if not t or not crumb:
            continue
        ctext = re.sub(r"\s+", " ", crumb.get_text(" ", strip=True))
        m = re.search(r"(https?://)\s*([A-Za-z0-9.-]+)((?:\s*[›»>]\s*[^\s›»>]+)*)", ctext)
        if not m or "…" in ctext or "..." in ctext:
            continue
        path = "/".join(p.strip() for p in re.split(r"[›»>]", m.group(3)) if p.strip())
        url = f"{m.group(1)}{m.group(2)}" + (f"/{path}" if path else "")
        d = x.select_one(".content, .snippet-description, .generic-snippet")
        out.append(dict(url=url, title=t.get_text(" ", strip=True), snippet=d.get_text(" ", strip=True) if d else "", rank=len(out) + 1, engine="brave_browser"))
    return out


class BrowserSession:
    """ONE Scrapling StealthySession (real Chromium, certificate checks ON) shared by every browser search of a run. `get(url)` -> (status, body);
    a Google /sorry/ redirect or a challenge page comes back as 429 so the engine layer stops that engine. Never solves anything."""

    def __init__(self, factory=None):
        self._factory = factory
        self._cm = None
        self.s = None

    def __enter__(self):
        if self._factory:
            self.s = self._factory()
            return self
        from scrapling.fetchers import StealthySession
        self._cm = StealthySession(headless=True, real_chrome=True, network_idle=True, timeout=90000,
                                   additional_args={"ignore_https_errors": False})            # Scrapling's default is True: switched off, certificate checks ON
        self.s = self._cm.__enter__()
        return self

    def __exit__(self, *exc):
        try:
            if self._cm:
                self._cm.__exit__(*exc)
        except Exception:  # noqa: BLE001
            pass
        self.s = None

    def get(self, url):
        try:
            p = self.s.fetch(url)
        except Exception as e:  # noqa: BLE001
            return None, f"{e.__class__.__name__}: {str(e)[:120]}"
        body = p.body.decode("utf-8", errors="ignore") if isinstance(p.body, (bytes, bytearray)) else str(p.body)
        if "/sorry/" in str(getattr(p, "url", "")):
            return 429, body
        return p.status, body


BROWSER = [None]          # discovery.run_week sets the run's BrowserSession here; the *_browser engines use it


def _browser_get(url):
    if BROWSER[0] is None:
        raise RuntimeError("no browser session is open for a *_browser engine")
    return BROWSER[0].get(url)


def _get(url, timeout=30):
    """(status, text) through Scrapling's plain fetcher with browser-like headers. Certificate checks stay ON."""
    from scrapling.fetchers import Fetcher
    try:
        r = Fetcher.get(url, timeout=timeout, retries=1, stealthy_headers=True)
        body = r.body.decode("utf-8", errors="ignore") if isinstance(r.body, (bytes, bytearray)) else str(r.body)
        return r.status, body
    except Exception as e:  # noqa: BLE001
        return None, f"{e.__class__.__name__}: {str(e)[:120]}"


def search(engine, query, count=20, getter=None, searxng_url="http://127.0.0.1:8888"):
    """Run one query on one engine. Returns a list of results. Raises Blocked on a captcha or challenge, RuntimeError on a plain failure."""
    get = getter or _get
    q = urllib.parse.quote_plus(query)
    if engine == "bing":
        status, body = get(f"https://www.bing.com/search?q={q}&count={count}&setlang=en&cc=IN")
        if status is None:
            raise RuntimeError(f"bing request failed: {body}")
        if status in (403, 429) or (BING_BLOCK.search(body[:6000]) and not parse_bing(body)):
            raise Blocked(f"bing blocked or asked for a captcha (http {status})")
        return parse_bing(body)
    if engine == "ddg":
        status, body = get(f"https://html.duckduckgo.com/html/?q={q}&kl=in-en")
        if status is None:
            raise RuntimeError(f"ddg request failed: {body}")
        if status in (202, 403, 429) or (DDG_BLOCK.search(body[:6000]) and not parse_ddg(body)):
            raise Blocked(f"duckduckgo asked for a challenge (http {status})")
        return parse_ddg(body)
    if engine == "google_browser":
        status, body = (getter or _browser_get)(f"https://www.google.com/search?q={q}&hl=en&gl=in")
        if status is None:
            raise RuntimeError(f"google request failed: {body}")
        res = parse_google(body)
        if status in (403, 429) or (not res and GOOGLE_BLOCK.search(body[:20000])):
            raise Blocked(f"google asked for a captcha or refused us (http {status})", body)
        return res
    if engine == "bing_browser":
        bq = urllib.parse.quote_plus(bing_query(query))
        status, body = (getter or _browser_get)(f"https://www.bing.com/search?q={bq}&cc=IN&setlang=en&count={count}")
        if status is None:
            raise RuntimeError(f"bing request failed: {body}")
        res = parse_bing(body)
        if status in (403, 429) or (not res and BING_BLOCK.search(body[:20000])):
            raise Blocked(f"bing asked for a captcha or refused us (http {status})", body)
        return res
    if engine == "brave_browser":
        bq = urllib.parse.quote_plus(brave_query(query))
        status, body = (getter or _browser_get)(f"https://search.brave.com/search?q={bq}&source=web")
        if status is None:
            raise RuntimeError(f"brave request failed: {body}")
        if status in (403, 429) or (BRAVE_BLOCK.search(body[:6000]) and not parse_brave(body)):
            raise Blocked(f"brave answered http {status} (rate limit or challenge)", body)
        return parse_brave(body)
    if engine == "searxng":
        status, body = get(f"{searxng_url.rstrip('/')}/search?q={q}&format=json")
        if status is None:
            raise RuntimeError(f"searxng request failed: {body}")
        return parse_searxng(body)
    raise ValueError(f"unknown engine {engine!r}")
