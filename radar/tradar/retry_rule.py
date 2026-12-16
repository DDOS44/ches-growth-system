"""Round 7 item 7 (the operator, 2 Dec 2026): a failing site must not go dark for weeks.

  * after ONE failure the page is retried DAILY (browser fallback included) until it works again;
  * the report shows it from day 3 of failing;
  * 'gone' means 21 days of daily failures; only then the radar looks for the new address through Google
    (`site:<domain>` plus the page's old title).

One small state record per page: fail_since (first day of the current failing streak), fails (= days failing), last_try, last_ok.
Used by company pages, scheme pages and (through Health) the watched notice-board pages. A same-day re-run is the same day, never a second failure.
"""
import datetime as dt
import urllib.parse

SHOW_FROM_DAY = 3
GONE_AFTER_DAYS = 21


def days_failing(rec, today):
    s = (rec or {}).get("fail_since")
    if not s:
        return 0
    try:
        return (today - dt.date.fromisoformat(s)).days + 1
    except ValueError:
        return 1


def mark_fail(rec, today):
    """Record one failed read today. Returns the number of days the page has been failing."""
    iso = today.isoformat()
    rec.setdefault("fail_since", iso)
    rec["fails"] = days_failing(rec, today)
    rec["last_try"] = iso
    return rec["fails"]


def mark_ok(rec, today):
    rec.pop("fail_since", None)
    rec["fails"] = 0
    rec["last_try"] = today.isoformat()
    rec["last_ok"] = today.isoformat()
    rec.pop("gone_since", None)


def state(rec, today):
    """'ok' | 'retrying' (days 1-2: retried daily, not yet in the report) | 'reported' (day 3+) | 'gone' (day 21+)."""
    n = days_failing(rec, today)
    if n == 0:
        return "ok"
    if n >= GONE_AFTER_DAYS:
        return "gone"
    return "reported" if n >= SHOW_FROM_DAY else "retrying"


def retry_due(rec, today):
    """A failing page is read again on every daily run (once per day)."""
    return bool((rec or {}).get("fail_since")) and (rec or {}).get("last_try") != today.isoformat()


def health_line(label, rec, today, last_good_label="last good", extra=""):
    """The one report line for a failing page, or '' while it is still inside days 1-2."""
    n = days_failing(rec, today)
    st = state(rec, today)
    if st in ("ok", "retrying"):
        return ""
    since = rec.get("fail_since", "")
    if st == "gone":
        return f"GONE: {label} not read for {n} days (since {since}, retried daily; {last_good_label}: {rec.get('last_ok') or 'never'}); the radar is searching Google for its new address{extra}"
    return f"{label} not read for {n} days (since {since}, retried daily; {last_good_label}: {rec.get('last_ok') or 'never'}){extra}"


def gone_query(url, old_title):
    """The Google query that looks for a page's new address: site:<domain> plus the old title (first words, quotes removed)."""
    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    t = " ".join(str(old_title or "").replace('"', " ").split()[:10])
    return f"site:{host} {t}".strip()
