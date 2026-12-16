"""OpenRouter credit alert for the CHES reply desk.

ches_replies.py runs every 2 minutes and calls run() each time, but run() only
does real work every CHECK_EVERY seconds. When the remaining OpenRouter credit
drops under LOW (or EMPTY) it sends ONE WhatsApp message to the alert chat, so the
reply drafting never stops silently. (Found 28 Oct 2026: $0.72 left, no alert.)

Rules:
- Alerts at most once per 24h per tier; going from "low" to "empty" alerts at once.
- If the WhatsApp bridge is down the alert is NOT marked as sent, so it retries
  at the next check instead of being lost.
- If the credits endpoint fails, nothing is sent and the retry comes in ~15 min.
- env/http/wa/log are injected by ches_replies.py so this uses the exact same
  key loading and bridge as production, and tests need no network.
"""
import json
import os
import time

CHECK_EVERY = 3 * 3600
RETRY_AFTER_ERROR = 15 * 60
REALERT_EVERY = 24 * 3600
LOW = 0.30
EMPTY = 0.05
TOPUP_URL = "https://openrouter.ai/settings/credits"
CREDITS_URL = "https://openrouter.ai/api/v1/credits"


def remaining(env, http):
    r = http("GET", CREDITS_URL, None,
             {"Authorization": "Bearer " + env("OPENROUTER_API_KEY")}, 20)
    d = (r or {}).get("data")
    if not d:
        raise RuntimeError(f"credits endpoint gave no data: {str(r)[:120]}")
    return round(float(d["total_credits"]) - float(d["total_usage"]), 4)


def tier(rem):
    if rem <= EMPTY:
        return "empty"
    if rem < LOW:
        return "low"
    return ""


def message(t, rem):
    if t == "empty":
        return (f"OpenRouter credit is ${max(rem, 0):.2f}. CHES reply drafting is DOWN until you top up: "
                f"{TOPUP_URL}")
    return (f"OpenRouter credit is down to ${rem:.2f}. CHES reply drafts stop when it hits $0. "
            f"Top up: {TOPUP_URL}")


def _load(path):
    try:
        with open(path) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, st):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(st, fh)
    os.replace(tmp, path)


def run(env, http, wa, base, log=print, now=None):
    now = time.time() if now is None else now
    path = base + "data/credit-watch-state.json"
    st = _load(path)
    last = st.get("last_check")
    if last is not None and now - last < CHECK_EVERY:
        return "skipped"
    try:
        rem = remaining(env, http)
    except Exception:
        st["last_check"] = now - CHECK_EVERY + RETRY_AFTER_ERROR
        _save(path, st)
        raise
    t = tier(rem)
    st["last_check"] = now
    st["last_remaining"] = rem
    result = "ok"
    if not t:
        st["last_tier"] = ""
    elif t != st.get("last_tier") or now - st.get("last_alert", -REALERT_EVERY) >= REALERT_EVERY:
        r = wa(message(t, rem))
        if (r or {}).get("ok"):
            st["last_tier"] = t
            st["last_alert"] = now
            result = "alerted"
            log(f"credit_watch: ${rem:.2f} left ({t}); WhatsApp alert sent")
        else:
            log(f"credit_watch: ${rem:.2f} left ({t}); WhatsApp alert NOT sent ({str(r)[:100]}), will retry")
    _save(path, st)
    return result
