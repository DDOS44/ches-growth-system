"""One real-Chrome fetch in its own process, so the parent can hard-kill it (node driver, Chrome, renderers) if it hangs.
Usage: python -m tradar.chrome_fetch <url> <cert 0|1>   -> prints one JSON line {"status": int|null, "body": str|errorname}
16 Nov 2026: a Playwright call with no timeout hung inside the notice-board stage for 26 h and blocked every later run."""
import json
import sys


def _scroll(page):
    for _ in range(5):
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(1000)


def main():
    url, cert = sys.argv[1], sys.argv[2] == "1"
    try:
        from scrapling.fetchers import StealthyFetcher
        # Round 7 (2 Dec 2026): Scrapling's stealth browser sets ignore_https_errors=True BY DEFAULT, so passing None here silently skipped the certificate
        # check on every browser read. It is now always explicit: verification ON unless the source itself is marked cert:true.
        p = StealthyFetcher.fetch(url, headless=True, real_chrome=True, network_idle=True, wait=5000, timeout=90000, page_action=_scroll,
                                  additional_args={"ignore_https_errors": bool(cert)})
        body = p.body.decode("utf-8", errors="ignore") if isinstance(p.body, (bytes, bytearray)) else str(p.body)
        out = {"status": p.status, "body": body}
    except Exception as e:  # noqa: BLE001
        out = {"status": None, "body": e.__class__.__name__}
    sys.stdout.write(json.dumps(out))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
