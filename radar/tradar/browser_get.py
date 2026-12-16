"""Round 7 item 3: download one file through Scrapling's real browser WITH certificate verification ON, in its own process (hard kill on timeout).

Why: some CSR sites send the wrong intermediate certificate. A real browser fetches the missing intermediate from the certificate's own AIA link and still
verifies the whole chain; Python's urllib does not, so it reports 'unable to verify the first certificate'. A truly bad certificate (expired, wrong host,
untrusted root) is still REJECTED here.

IMPORTANT (found 2 Dec 2026): Scrapling's StealthyFetcher/StealthySession set ignore_https_errors=True by DEFAULT. Every call in this project passes
additional_args={"ignore_https_errors": False} unless a source is explicitly marked cert:true. Without that, a 'browser fallback' would silently skip the check.

The file is fetched with fetch() INSIDE a page of the same origin, so the browser's own network stack (and its TLS verification) does the download and the
PDF viewer never wraps it. Usage: python -m tradar.browser_get <url>  ->  one JSON line {status, ctype, b64|error}"""
import base64
import json
import subprocess
import sys
import urllib.parse

from . import config as C

JS = """async (u) => { const r = await fetch(u, {credentials:'omit'}); const b = new Uint8Array(await r.arrayBuffer()); let s=''; const n=0x8000;
  for (let i=0;i<b.length;i+=n){ s += String.fromCharCode.apply(null, b.subarray(i,i+n)); } return {status:r.status, ctype:r.headers.get('content-type'), b64: btoa(s)}; }"""
MAX_BYTES = 15 * 1024 * 1024


def child_main(url):
    out = {}

    def act(page):
        try:
            out.update(page.evaluate(JS, url))
        except Exception as e:  # noqa: BLE001
            out["error"] = f"{e.__class__.__name__}: {str(e)[:200]}"
    try:
        from scrapling.fetchers import StealthyFetcher
        p0 = urllib.parse.urlparse(url)
        StealthyFetcher.fetch(f"{p0.scheme}://{p0.netloc}/", headless=True, real_chrome=True, network_idle=False, timeout=90000, page_action=act,
                              additional_args={"ignore_https_errors": False})
    except Exception as e:  # noqa: BLE001
        out["error"] = out.get("error") or f"{e.__class__.__name__}: {str(e)[:200]}"
    return out


def fetch_bytes(url, timeout=None, runner=None):
    """(status, bytes or None, error). Certificate verification is ON; an invalid certificate comes back as an error naming it."""
    if runner:
        d = runner(url)
    else:
        from .fetch_pages import kill_group
        proc = subprocess.Popen([sys.executable, "-m", "tradar.browser_get", url], cwd=C.ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=timeout or C.CHROME_CALL_TIMEOUT)
        except subprocess.TimeoutExpired:
            kill_group(proc)
            return None, None, "timeout"
        try:
            d = json.loads(out.strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            return None, None, "browser child gave no JSON"
    if d.get("error"):
        return None, None, d["error"]
    data = base64.b64decode(d.get("b64") or "")
    if len(data) > MAX_BYTES:
        return d.get("status"), None, "file over 15 MB"
    return d.get("status"), data, ""


if __name__ == "__main__":
    sys.stdout.write(json.dumps(child_main(sys.argv[1])))
    sys.stdout.flush()
