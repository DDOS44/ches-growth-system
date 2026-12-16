"""Health: decide whether a source really worked. HTTP 200 is not success. Baselines are each source's own recent history, not fixed numbers."""
import datetime as dt
import re
import statistics

from . import config as C
from . import retry_rule as RR
from . import state as S

BLOCK_PAT = re.compile(r"(?i)enter captcha|captcha|access denied|just a moment|attention required|are you a robot|request blocked|403 forbidden|temporarily unavailable|service unavailable|cloudflare")


DEAD_PAT = re.compile(r"(?i)suspendedpage\.cgi|account (has been )?suspended|this (account|website|site) (has been |is )?(temporarily )?suspended|domain (is )?(parked|for sale)|this domain may be for sale|hosting (account )?(is )?suspended")


def looks_dead(text):
    """20 Nov (G28): a hosting 'suspended' or parked-domain page. Reported as DEAD (retire the source), never as 'failing'."""
    return bool(DEAD_PAT.search(text or ""))


def looks_blocked(text):
    """A blocked or empty shell page still returns 200. Short text plus a block phrase = blocked."""
    t = text or ""
    if len(t) < 3000 and BLOCK_PAT.search(t):
        return True
    # round 2 (audit 35): a short page that says it has nothing ('No tenders at present') is a real, healthy page, not a block
    return len(t.strip()) < 200 and not EMPTY_LIST.search(t)


EMPTY_LIST = re.compile(r"(?i)\bno (tenders?|notices?|records?|data|results?|items?|openings?|vacanc\w*|rfps?|eois?)\b|not available|nothing to (show|display)|currently (no|there are no)")


def evaluate(entry, ok, metric, today=None, url=""):
    """entry = previous health record for one source. Returns (problem or None, new_entry).
    metric = size measure of this run (page chars, or cards parsed). A successful run whose metric falls below
    DROP_RATIO of the source's own median is flagged but still recorded.
    Round 7 item 7: failing is counted in DAYS (fail_since), not runs. Day 1-2: quiet but read again every run; day 3+: in the report; day 21+: GONE
    (the discovery plan then searches Google for the new address). A same-day second run is the same day."""
    today = today or dt.date.today().isoformat()
    td = dt.date.fromisoformat(today)
    e = dict(entry or {})
    e.setdefault("hist", [])
    e.setdefault("fails", 0)
    problem = None
    if url:
        e["url"] = url
    if not ok:
        e["fails"] += 1
        e["last_fail"] = today
        e.setdefault("fail_since", today)
        problem = RR.health_line("source", e, td, extra="") or None
        if problem:
            problem = problem.replace("source not read", "not read", 1).replace("GONE: source not read", "GONE: not read", 1)
        return problem, e
    base = [m for m in e["hist"] if m]
    if len(base) >= 3 and metric is not None:
        med = statistics.median(base[-C.BASELINE_RUNS:])
        if med >= 800 and metric < med * C.DROP_RATIO:
            problem = f"size fell to {metric} from a usual {int(med)} (layout change or partial load?)"
    e["fails"] = 0
    e["last_ok"] = today
    e.pop("fail_since", None)
    if metric is not None:
        e["hist"] = (e["hist"] + [metric])[-C.BASELINE_RUNS:]
    return problem, e


class Health:
    def __init__(self):
        self.h = S.read_json(C.HEALTH_FILE, {"sources": {}})
        self.problems = []
        self.ok_n = 0
        self.total_n = 0
        self.failed = []

    def record(self, key, name, ok, metric, reason="", url="", today=None):
        self.total_n += 1
        prob, new = evaluate(self.h["sources"].get(key), ok, metric, today, url)
        new["name"] = name
        self.h["sources"][key] = new
        if ok:
            self.ok_n += 1
        else:
            self.failed.append(f"{name}: {reason or 'failed'}")
        if prob:
            self.problems = [p for p in self.problems if not p.startswith(f"E-PROC {name}:")]
            self.problems.append(f"{name}: {prob}" + (f" - {str(reason)[:90]}" if (not ok and reason) else ""))

    def maintenance(self, key):
        """Round 7 item 1: a source under a published maintenance notice is neither a success nor a failure. Its failure streak is reset, nothing is counted."""
        e = self.h["sources"].setdefault(key, {})
        e["fails"] = 0
        e["maintenance_seen"] = dt.date.today().isoformat()

    def flag(self, text):
        """One line per source: 'E-PROC <name>: ...' is dropped when '<name>: failing N runs ...' already says it (round 7: each portal was listed twice)."""
        if text in self.problems:
            return
        if text.startswith("E-PROC "):
            name = text[len("E-PROC "):].split(":", 1)[0]
            if any(p.startswith(name + ":") for p in self.problems):
                return
        self.problems.append(text)

    def save(self):
        S.write_json(C.HEALTH_FILE, self.h)
