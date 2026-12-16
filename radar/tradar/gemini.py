"""Gemini 4 Hydrogen through the Antigravity CLI (`agy`). One call = one JSON object back. Quota aware, never sleeps for hours, never invents a result.
The model LEVEL (low / medium / high / xhigh) is chosen per call: pass a level or a job name from `C.MODEL_LEVELS` (round 6, 29 Nov 2026)."""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

from . import config as C


class QuotaExhausted(Exception):
    """Quota reset is further away than we are willing to wait inside one run: leave the items pending."""


def quota_wait(out):
    m = re.search(r"quota reached.*?Resets in ([0-9dhms ]+)", out or "", flags=re.S | re.I)
    if not m:
        return None
    u = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return sum(int(n) * u[x] for n, x in re.findall(r"(\d+)\s*([dhms])", m.group(1))) + 45


def parse(out):
    """Return (dict, "") or (None, reason). The envelope is JSON; the model's reply inside it must be one JSON object."""
    try:
        env = json.loads(out[out.index("{"):])
    except Exception:  # noqa: BLE001
        return None, "envelope not JSON"
    if env.get("status") not in (None, "SUCCESS"):
        return None, f"status {env.get('status')}"
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (env.get("response") or "").strip())
    try:
        return json.loads(t[t.index("{"): t.rindex("}") + 1]), ""
    except Exception as e:  # noqa: BLE001
        try:                                            # Claude sometimes adds a sentence after the JSON: read the FIRST complete object and ignore the rest
            obj, _ = json.JSONDecoder().raw_decode(t[t.index("{"):])
            if isinstance(obj, dict):
                return obj, ""
        except Exception:  # noqa: BLE001
            pass
        return None, f"reply not JSON: {e.__class__.__name__}"


LEVELS = ("low", "medium", "high", "xhigh")


def model_name(level=None):
    """'gemini-4-hydrogen-<level>'. `level` is low / medium / high / xhigh or a job name in C.MODEL_LEVELS; None = the default level. Anything else raises (a typo must not silently run on the wrong model)."""
    lv = C.MODEL_LEVELS.get(level, level) if level else C.MODEL_LEVELS["default"]
    if lv not in LEVELS:
        raise ValueError(f"unknown model level {level!r}")
    if C.LLM_BACKEND == "claude":
        return C.CLAUDE_MODELS[lv]
    return f"{C.MODEL_FAMILY}-{lv}"


# ---------------------------------------------------------------- the call counter (round 9 item 4, 2 Dec 2026)
def calls_log_path(day=None):
    """data/runs/<date>/calls.jsonl (C.CALLS_LOG overrides it for tests)."""
    return getattr(C, "CALLS_LOG", None) or os.path.join(C.DATA, "runs", (day or dt.date.today()).isoformat(), "calls.jsonl")


def _stage(skip=("call", "call_with_dir", "_stage")):
    """The name of the function that asked for the model call: the first caller outside this file that is not a lambda."""
    f = sys._getframe(1)
    while f:
        if f.f_code.co_filename != __file__ and f.f_code.co_name != "<lambda>":
            return f.f_code.co_name
        f = f.f_back
    return "unknown"


def log_call(stage, level, images, seconds, ok=True, path=None):
    """One line per real agy call (a retry is a call too: it costs quota). Never raises."""
    if path is None and "unittest" in sys.modules and not getattr(C, "CALLS_LOG", None):
        return                                          # a test run never writes into the real data/runs/<date>/calls.jsonl (tests pass `path` or set C.CALLS_LOG)
    try:
        p = path or calls_log_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(t=dt.datetime.now().isoformat(timespec="seconds"), stage=stage, level=level or "default", images=int(images or 0), seconds=round(seconds, 1), ok=bool(ok))) + "\n")
    except OSError:
        pass


def call_totals(day=None, path=None):
    """dict(total, seconds, by_stage {stage: {calls, images, seconds}}, image_calls, image_seconds, image_share (of calls)). Missing file = zeros."""
    p = path or calls_log_path(day)
    by, total, secs, ic, isec = {}, 0, 0.0, 0, 0.0
    try:
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            d = by.setdefault(r.get("stage", "unknown"), dict(calls=0, images=0, seconds=0.0))
            d["calls"] += 1
            d["images"] += int(r.get("images") or 0)
            d["seconds"] = round(d["seconds"] + float(r.get("seconds") or 0), 1)
            total += 1
            secs += float(r.get("seconds") or 0)
            if r.get("images"):
                ic += 1
                isec += float(r.get("seconds") or 0)
    except OSError:
        pass
    return dict(total=total, seconds=round(secs, 1), by_stage=by, image_calls=ic, image_seconds=round(isec, 1), image_share=(round(ic / total, 2) if total else 0.0))


def totals_line(day=None, path=None):
    """One plain line for the health file and the day file."""
    t = call_totals(day, path)
    if not t["total"]:
        return "AI calls today: 0"
    parts = ", ".join(f"{k} {v['calls']}" + (f" ({v['images']} images)" if v["images"] else "") for k, v in sorted(t["by_stage"].items(), key=lambda kv: -kv[1]["calls"]))
    return (f"AI calls today: {t['total']} ({t['seconds']:.0f} s): {parts}. Image reading: {t['image_calls']} call(s), {t['image_seconds']:.0f} s "
            f"= {int(round(100 * t['image_share']))}% of the calls.")


def call(prompt, want_key, log=print, attempts=3, runner=None, max_waits=2, level=None, images=0, stage=None):
    """Ask Gemini. want_key = a list field the reply must contain. Returns the list, or None if every attempt failed.
    Raises QuotaExhausted if the quota reset is too far away. `runner` lets tests inject a fake agy.
    Round 2 (audit 38): a short quota wait does NOT use up an attempt (at most `max_waits` waits per call)."""
    model = model_name(level)
    run = runner or (lambda p: _run_model(p, model=model))
    n = waits = 0
    stage = stage or (_stage() if runner is None else "")
    while n < attempts:
        t0 = time.time()
        out = run(prompt)
        if runner is None:                              # round 9: only real agy calls are counted (a test's fake runner never writes to data/)
            log_call(stage, level, images, time.time() - t0, ok=bool(out) and quota_wait(out) is None)
        w = quota_wait(out)
        if w is not None:
            if w > C.MAX_QUOTA_WAIT or waits >= max_waits:
                raise QuotaExhausted(f"Gemini quota resets in {w // 60} min")
            waits += 1
            log(f"[gemini] quota, waiting {w}s (wait {waits}/{max_waits}, not counted as an attempt)")
            time.sleep(w)
            continue
        n += 1
        data, why = parse(out)
        if data and isinstance(data.get(want_key), list):
            return data[want_key]
        denied = ""
        try:
            denied = str(json.loads(out[out.index("{"):]).get("denied_actions", ""))[:200]
        except Exception:  # noqa: BLE001
            pass
        log(f"[gemini] attempt {n} failed: {why or 'missing ' + want_key} | denied_actions: {denied or 'none'} | reply starts: {(out or '')[:120]!r}")
    return None


def call_with_dir(prompt, want_key, folder, log=print, level="vision"):
    """Round 2 (step F): one call where agy may READ files in `folder` (scan page images). Tested 21 Nov on 5 Hindi/Marathi scans: 4 read cleanly, 1 failed (agy denied read_file, empty reply)."""
    model = model_name(level)
    n_img = sum(1 for x in os.listdir(folder) if x.lower().endswith((".png", ".jpg", ".jpeg"))) if os.path.isdir(folder) else 0
    stage = _stage()
    return _call_dir(prompt, want_key, folder, log, level, model, n_img, stage)


def _call_dir(prompt, want_key, folder, log, level, model, n_img, stage):
    """The runner is a closure (so `call` sees runner != None); the log line is written here so image reads are counted with their image number."""
    def runner(p):
        t0 = time.time()
        out = _run_model(p, add_dir=folder, model=model)
        log_call(stage, level, n_img, time.time() - t0, ok=bool(out) and quota_wait(out) is None)
        return out
    return call(prompt, want_key, log=log, attempts=2, runner=runner, level=level)   # 21 Nov test: a refused read_file repeats; 2 tries, not 3


GRANTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "agy_grants.json")


def saved_grants(path=None):
    """Permission entries saved for this project (config/agy_grants.json). Missing or broken file = no grants (never an error)."""
    try:
        return [x["entry"] for x in json.load(open(path or GRANTS_FILE))["allow"] if isinstance(x, dict) and x.get("entry")]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _run_model(prompt, add_dir=None, model=None):
    """The one seam between the radar and the AI. Returns the same envelope text whichever backend runs (parse() reads it)."""
    if C.LLM_BACKEND == "claude":
        return _run_claude(prompt, add_dir=add_dir, model=model)
    return _run_agy(prompt, add_dir=add_dir, model=model)


def _kill_tree(p):
    """Kill a child and its children (POSIX process group; plain kill on Windows)."""
    import signal
    for sig in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        try:
            if hasattr(os, "killpg"):
                os.killpg(p.pid, sig)
            else:
                p.kill()
        except (ProcessLookupError, PermissionError, OSError):
            break
        try:
            p.wait(timeout=5)
            break
        except subprocess.TimeoutExpired:
            continue


def claude_envelope(out):
    """Turn `claude -p --output-format json` output into the envelope parse() expects: {"status": ..., "response": text}.
    A usage-limit error becomes the text 'quota reached. Resets in 5h', so QuotaExhausted fires and the items stay pending for the next run."""
    try:
        env = json.loads(out[out.index("{"): out.rindex("}") + 1])
    except Exception:  # noqa: BLE001
        return out or ""
    text = env.get("result") or ""
    if env.get("is_error") or (env.get("subtype") not in (None, "success")):
        if re.search(r"limit|quota|usage|rate|overloaded|credit", text, re.I):
            return "quota reached. Resets in 5h"
        return json.dumps({"status": "ERROR", "response": text[:400]})
    return json.dumps({"status": "SUCCESS", "response": text})


JSON_ONLY = "\n\nReply with ONE JSON object only: no code fence, no commentary before or after it."


def _run_claude(prompt, add_dir=None, model=None):
    """Claude Code, headless, in its own process group with a hard wall-clock limit. No shell, no edits, no web: text in, text out.
    With add_dir (scan page images) it may also READ files in that one folder. Needs `claude` signed in (or ANTHROPIC_API_KEY)."""
    cmd = [C.CLAUDE_BIN, "-p", prompt + JSON_ONLY, "--model", model or C.CLAUDE_MODELS["medium"], "--output-format", "json", "--no-session-persistence",
           "--disallowedTools", "Bash,Edit,Write,WebFetch,WebSearch"] + list(C.CLAUDE_EXTRA_FLAGS)
    if add_dir:
        cmd += ["--add-dir", add_dir, "--allowedTools", "Read"]
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=C.AGY_CWD, start_new_session=hasattr(os, "killpg"))
    except (FileNotFoundError, OSError):
        return ""
    try:
        out, err = p.communicate(timeout=C.AGY_CALL_TIMEOUT)
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        return ""
    if p.returncode not in (0, None) and not (out or "").strip():
        return f"claude exited {p.returncode}: {(err or '')[:600]}"
    return claude_envelope(out or "")


def _run_agy(prompt, add_dir=None, model=None):
    """agy in its own process group with a hard wall-clock limit; on timeout the whole tree is killed (round 2, audit 38). Non-zero exit is logged."""
    import os
    import signal
    try:
        cmd = [C.AGY, "-p", prompt, "--model", model or C.MODEL, "--mode", "plan", "--output-format", "json", "--print-timeout", "0"] + (["--add-dir", add_dir] if add_dir else [])
        grants = saved_grants()
        if grants:                                     # round 5 (25 Nov): this project's saved safe grants (config/agy_grants.json) go in as session-only settings, same mechanism as research/markets
            cmd += ["--settings", json.dumps({"permissions": {"allow": grants}})]
        p = subprocess.Popen(cmd,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=C.AGY_CWD, start_new_session=True)
    except (FileNotFoundError, OSError):
        return ""
    try:
        out, err = p.communicate(timeout=C.AGY_CALL_TIMEOUT)
    except subprocess.TimeoutExpired:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
            except (ProcessLookupError, PermissionError):
                break
            try:
                p.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                continue
        return ""
    if p.returncode not in (0, None) and not (out or "").strip():
        return f"agy exited {p.returncode}: {(err or '')[:600]}"
    return out or ""
