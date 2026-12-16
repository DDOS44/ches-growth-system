"""The one launcher the scheduler calls (cron, launchd, systemd, Task Scheduler): `python tools/run_radar.py [radar args]`.
It loads ~/.radar.env (plain NAME=value lines: RADAR_LLM, CHES_FACTS_FILE, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, RADAR_WA_JID ...), sets Indian time so
"after 7:00 AM" means 7 AM in India, then runs `python -m tradar.run`. The radar decides by itself whether to run now (time of day, one run a day, retries)."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env(path):
    try:
        for line in open(os.path.expanduser(path), encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.replace("export ", "").strip()
            os.environ.setdefault(k, v.strip().strip("'\""))
    except OSError:
        pass


def main():
    load_env("~/.radar.env")
    os.environ.setdefault("TZ", "Asia/Kolkata")
    if hasattr(time, "tzset"):
        time.tzset()
    os.environ["PATH"] = os.pathsep.join([os.path.dirname(sys.executable), os.environ.get("PATH", ""), "/usr/local/bin", "/opt/homebrew/bin"])
    rc = subprocess.call([sys.executable, "-m", "tradar.run"] + sys.argv[1:], cwd=ROOT)
    sys.exit(rc)


if __name__ == "__main__":
    main()
