"""Round 3 (23 Nov 2026): never let a sleeping Mac or a dead network cost the day.

Diagnosis of the 23 Nov 07:30 failure (pmset log + ~/.ches-tender-radar.log): the Mac was on battery in 'Maintenance Sleep'. launchd started the
radar during a 21-second DarkWake (07:30:21 -> sleep 07:30:42); the next wake came ~900 s later, so EVERY request died with curl 'timed out after
~902000 ms' whether its timeout was 40 or 90 s (same on 13 Nov). curl honoured the timeouts; the process was frozen between wakes. Python's
monotonic clock (stage deadlines, as_completed) stops during sleep on macOS, so only the wall-clock watchdog fired, at 183 min.

So: (1) don't start in a DarkWake (pmset: 'Graphics' is missing from the system capabilities); (2) don't start without network (DNS + one small
page, hard limits); (3) watch WALL-clock jumps during the run: a jump means the Mac slept; (4) classify failures for the alert text."""
import datetime as dt
import socket
import subprocess
import sys
import threading
import time

from . import config as C


def awake(systemstate=None):
    """True when the Mac is fully awake. In a DarkWake / maintenance wake the capabilities line has no 'Graphics'.
    If pmset can't be read, assume awake (never block a run on a broken check)."""
    if systemstate is None:
        if sys.platform != "darwin":                    # DarkWake is a macOS thing: a Linux server is always awake
            return True
        try:
            systemstate = subprocess.run(["pmset", "-g", "systemstate"], capture_output=True, text=True, timeout=10).stdout
        except Exception:  # noqa: BLE001
            return True
    line = next((l for l in (systemstate or "").splitlines() if "Capabilities" in l), "")
    return (not line) or ("Graphics" in line)


def _resolve(host, timeout):
    out = {}

    def go():
        try:
            out["ip"] = socket.getaddrinfo(host, 443)[0][4][0]
        except Exception as e:  # noqa: BLE001
            out["err"] = e.__class__.__name__
    t = threading.Thread(target=go, daemon=True)
    t.start()
    t.join(timeout)
    return out.get("ip"), out.get("err") or ("DNS timed out" if t.is_alive() else "")


def network_ok(host=None, url=None, getter=None, resolver=None):
    """(ok, reason). DNS for `host` within C.NET_DNS_TIMEOUT, then one small page within C.NET_CHECK_TIMEOUT."""
    host = host or C.NET_CHECK_HOST
    url = url or C.NET_CHECK_URL
    ip, err = (resolver or _resolve)(host, C.NET_DNS_TIMEOUT)
    if not ip:
        return False, f"DNS for {host} failed ({err})"
    if getter is None:
        from .fetch_agg import get as getter
    t0 = time.time()
    st, _ = getter(url, C.NET_CHECK_TIMEOUT)
    if st is None or st >= 500:
        return False, f"{url} gave {st} after {time.time() - t0:.0f} s"
    return True, "ok"


class SleepWatch:
    """Background thread: every `tick` seconds compare wall-clock time with the expected tick. A gap above `gap` seconds means the Mac slept
    (or the process was frozen). `slept` stays True for the rest of the run; `events` lists (when, seconds lost)."""

    def __init__(self, tick=10, gap=None, clock=time.time, sleeper=time.sleep):
        self.tick, self.gap, self.clock, self.sleeper = tick, gap or C.SLEEP_GAP_SECONDS, clock, sleeper
        self.slept, self.events, self._stop = False, [], threading.Event()

    def check(self, before, after):
        lost = after - before - self.tick
        if lost > self.gap:
            self.slept = True
            self.events.append((dt.datetime.fromtimestamp(after).strftime("%H:%M"), int(lost)))
        return lost

    def _loop(self):
        while not self._stop.is_set():
            b = self.clock()
            self.sleeper(self.tick)
            self.check(b, self.clock())

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()
        return self

    def stop(self):
        self._stop.set()


WATCH = [None]          # the run's SleepWatch (run.main sets it)

NETWORK_MARKERS = ("timed out", "timeout", "resolving", "could not resolve", "connection refused", "network is unreachable", "failed to perform, curl",
                   "name or service not known", "temporary failure in name resolution", "no network", "mac slept", "asleep", "wall clock", "ssl", "connection reset")


def classify(exc_text, slept=False):
    """'network' (no internet, sites timed out, the Mac slept) or 'crash' (an error in our code)."""
    t = (exc_text or "").lower()
    if slept or any(m in t for m in NETWORK_MARKERS):
        return "network"
    return "crash"


def alert_text(kind, attempt, max_attempts, exc_line, retry_at=None, slept_events=None):
    """Plain alert wording (the operator 23 Nov). Network: 'no internet / sites timed out, will retry at HH:MM'. Crash: 'radar crashed: <error>'."""
    head = f"{C.MSG_PREFIX} FAILED (attempt {attempt}/{max_attempts})"
    if kind == "network":
        why = "no internet / sites timed out" + (f" (the Mac slept: {', '.join(f'{w} lost {s // 60} min' for w, s in slept_events[:3])})" if slept_events else "")
        tail = f", will retry at {retry_at.strftime('%H:%M')}" if retry_at else ", no attempts left today"
        return f"{head}\n{why}{tail}"
    return f"{head}\nradar crashed: {exc_line[:300]}"


def should_alert(kind, attempt, max_attempts):
    """Network trouble alerts only on the last attempt of the day (a later attempt can still succeed). A real crash alerts on the first and the last."""
    if kind == "network":
        return attempt >= max_attempts
    return attempt in (1, max_attempts)
