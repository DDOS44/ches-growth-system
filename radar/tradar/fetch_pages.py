"""Notice-board channel: fetch each watched page (plain HTTP first, real Chrome only where needed), keep the text, diff against the last good copy."""
import datetime as dt
import json
import os
import re
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeout
from html import unescape
from urllib.parse import urljoin, urlparse

from . import config as C
from . import health as H


def to_text(html, base):
    h = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    h = re.sub(r"<!--.*?-->", " ", h, flags=re.S)

    def anchor(m):
        href = m.group(1).strip()
        txt = re.sub(r"<[^>]+>", " ", m.group(2)).strip() or "(link)"
        if href.startswith(("javascript:", "#", "mailto:")):
            return f" {txt} "
        return f" {txt} [{urljoin(base, unescape(href))}] "
    h = re.sub(r'<a\b[^>]*?href\s*=\s*["\']([^"\']*)["\'][^>]*>(.*?)</a>', anchor, h, flags=re.S | re.I)
    h = re.sub(r"<(br|/p|/div|/tr|/li|/h[1-6]|/table|/ul|/section)[^>]*>", "\n", h, flags=re.I)
    h = re.sub(r"</t[dh]>", " | ", h, flags=re.I)
    t = unescape(re.sub(r"<[^>]+>", " ", h))
    t = re.sub(r"[ \t\xa0]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return t.strip()


def _plain(url, cert):
    from scrapling.fetchers import Fetcher
    try:
        r = Fetcher.get(url, timeout=30, verify=not cert, retries=1)
        return r.status, (r.body.decode("utf-8", errors="ignore") if isinstance(r.body, (bytes, bytearray)) else str(r.body))
    except Exception as e:  # noqa: BLE001
        return None, e.__class__.__name__


def kill_group(proc):
    """Kill a child started with start_new_session=True and everything under it (node driver, Chrome, renderers)."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            proc.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            continue


def _chrome(url, cert, timeout=None):
    """Real Chrome in a child process with a hard wall-clock limit. A hang (16 Nov: 26 h) becomes ('timeout') and the browser tree is killed."""
    timeout = timeout or C.CHROME_CALL_TIMEOUT
    proc = subprocess.Popen([sys.executable, "-m", "tradar.chrome_fetch", url, "1" if cert else "0"], cwd=C.ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        return None, "timeout"
    try:
        d = json.loads(out)
        return d.get("status"), d.get("body") or ""
    except Exception:  # noqa: BLE001
        return None, "chrome child gave no JSON"


def fetch_one(src, old_chars, plain=_plain, chrome=_chrome):
    """Return dict(pid, status, text, how, error). A page counts as failed if blocked/captcha/empty or far smaller than before."""
    url, cert = src["url"], src.get("cert", False)
    st, body, how = None, "", ""
    if not src.get("chrome"):
        st, body = plain(url, cert)
        how = "plain"
    txt = to_text(body, url) if st == 200 and body else ""
    need_chrome = st != 200 or H.looks_blocked(txt) or (old_chars and len(txt) < 0.5 * old_chars)
    if src.get("chrome") or need_chrome:
        st2, body2 = chrome(url, cert)
        txt2 = to_text(body2, url) if st2 == 200 and body2 else ""
        if st2 == 200 and not H.looks_blocked(txt2) and len(txt2) >= len(txt):
            st, txt, how = st2, txt2, "chrome"
    if H.looks_dead(body if isinstance(body, str) else "") or H.looks_dead(txt):
        return dict(pid=src["pid"], status=st, text="", how=how, error="DEAD: hosting suspended or parked page (retire this source)")
    if st == 200 and txt and not H.looks_blocked(txt):
        return dict(pid=src["pid"], status=st, text=txt, how=how, error="")
    why = f"http {st}" if st != 200 else ("blocked/captcha/empty page" if txt else "no text")
    return dict(pid=src["pid"], status=st, text="", how=how, error=why)


def fetch_all(sources, old_chars_of, workers=6, log=print, plain=_plain, chrome=_chrome, stage_timeout=None):
    """Group by host (1 s apart within a host), hosts in parallel. Returns {pid: result}."""
    by = {}
    for s in sources:
        by.setdefault(urlparse(s["url"]).netloc, []).append(s)

    def grp(items):
        res = []
        for s in items:
            try:                                      # round 2 (audit 27): one bad page is an error record, never the end of the run
                res.append(fetch_one(s, old_chars_of(s["pid"]), plain, chrome))
            except Exception as e:  # noqa: BLE001
                res.append(dict(pid=s.get("pid", "?"), status=None, text="", how="", error=f"reader crashed ({e.__class__.__name__}: {str(e)[:80]})"))
            time.sleep(C.FETCH_PAUSE)
        return res
    out = {}
    ex = ThreadPoolExecutor(workers)
    futs = {ex.submit(grp, items): items for items in by.values()}
    deadline = time.monotonic() + (stage_timeout or C.PAGES_STAGE_TIMEOUT)
    try:
        for f in as_completed(futs, timeout=max(1, deadline - time.monotonic())):
            for r in f.result():
                out[r["pid"]] = r
    except FuturesTimeout:
        pass
    finally:
        ex.shutdown(wait=False, cancel_futures=True)    # never wait on a stuck worker
    late = [s for items in futs.values() for s in items if s["pid"] not in out]
    for s in late:
        out[s["pid"]] = dict(pid=s["pid"], status=None, text="", how="", error="timeout (notice-board stage deadline)")
    if late:
        log(f"[pages] stage deadline hit: {len(late)} page(s) marked failed: " + ", ".join(s.get("name", s["pid"]) for s in late[:5]))
    log(f"[pages] {sum(1 for r in out.values() if r['text'])}/{len(out)} pages ok")
    return out


def page_path(pid):
    return os.path.join(C.DATA, "pages", f"{pid}.txt")


def load_old(pid):
    p = page_path(pid)
    return open(p, encoding="utf-8").read() if os.path.exists(p) else None


def save_page(pid, text, date=None):
    from .state import write_text
    write_text(page_path(pid), text)                  # round 2 (audit 29): atomic; a kill mid-write never leaves a truncated baseline
    d = os.path.join(C.DATA, "runs", date or dt.date.today().isoformat(), "pages")
    os.makedirs(d, exist_ok=True)
    write_text(os.path.join(d, f"{pid}.txt"), text)
