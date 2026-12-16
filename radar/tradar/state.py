"""State: one JSON file, one writer (the runner holding the lock), atomic writes, daily backup. Never silently resets."""
import datetime as dt
import glob
import json
import os
import re
import shutil

from . import config as C

DAILY_BACKUP = re.compile(r"state-\d{4}-\d{2}-\d{2}\.json")

EMPTY = {
    "version": 1,
    "seen_cards": {},        # card id -> {"first_seen", "closes", "src"}
    "pending_cards": [],     # card dicts waiting for the first Gemini pass
    "pending_critic": [],    # lead dicts waiting for the second pass
    "leads": {},             # lead key -> ledger record
    "sent": {},              # lead key -> date first sent
    "pages": {},             # page id -> {"last_ok": iso, "chars": n, "sha": "..."}
    "runs": {},              # YYYY-MM-DD -> {"attempts": n, "last_attempt": iso, "ok": bool, "finished": iso}
    "last_success": "",      # iso datetime
    # 20 Nov batch (version 2): never lose a lead to a rule change
    "removed": {},           # lead key -> lead record moved out of the ledger (with removed_reason); never deleted
    "dropped": {},           # card/lead id -> {reason, amount, closing, first_seen, title, url, source}: every filter drop, replayable
    "eproc": {},             # e-procurement portal -> {"last_ok": iso, "rows": n}
    "facts_version": "",     # sha of config/ches_facts.json used by the last run
    "restore_alerts": [],    # ledger keys restored by a migration: alerted once in the next run, then cleared
    # round 2 (20 Nov night)
    "held": {},              # lead key -> {since, reason}: held leads are re-offered every run until released, closed or 14 days old
}


def load():
    if not os.path.exists(C.STATE_FILE):
        return json.loads(json.dumps(EMPTY))
    with open(C.STATE_FILE, "r", encoding="utf-8") as f:
        s = json.load(f)                      # a corrupt file raises: fail loudly, never start from empty by accident
    for k, v in EMPTY.items():
        s.setdefault(k, json.loads(json.dumps(v)))
    return s


def save(s):
    tmp = C.STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, C.STATE_FILE)


def backup(s=None):
    """One backup per calendar day (first call of the day), keep the newest 14."""
    if not os.path.exists(C.STATE_FILE):
        return None
    dst = os.path.join(C.DATA, "backup", f"state-{dt.date.today().isoformat()}.json")
    if not os.path.exists(dst):
        tmp = dst + ".tmp"                                  # round 2 (audit 29): copy to .tmp, prove it parses, then rename; a kill mid-copy never leaves a truncated "today's backup"
        shutil.copy2(C.STATE_FILE, tmp)
        with open(tmp, encoding="utf-8") as f:
            json.load(f)
        os.replace(tmp, dst)
    # round 2: rotate ONLY the automatic daily files (state-YYYY-MM-DD.json). Named safety backups (state-...-before-....json) are never auto-deleted.
    olds = sorted(p for p in glob.glob(os.path.join(C.DATA, "backup", "state-*.json")) if DAILY_BACKUP.fullmatch(os.path.basename(p)))
    for p in olds[:-14]:
        os.remove(p)
    return dst


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_text(path, text):
    """Round 2 (audit 29): atomic text write (page baselines). A kill mid-write leaves the old file, never a truncated one."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
