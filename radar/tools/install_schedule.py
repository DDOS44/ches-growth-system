"""Schedule the radar to be tried every 30 minutes.   python tools/install_schedule.py [--apply]
Without --apply it only PRINTS what it would do. The radar itself decides when a run is due (after 7 AM IST, once a day, a few retries), so a
frequent trigger is safe: most triggers do nothing.
macOS: a launchd job. Linux: a crontab line (a systemd timer is printed as the alternative). Windows: a Task Scheduler task."""
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIN = os.name == "nt"
PY = os.path.join(ROOT, ".venv", "Scripts" if WIN else "bin", "python.exe" if WIN else "python")
LAUNCH = os.path.join(ROOT, "tools", "run_radar.py")
LOG = os.path.join(ROOT, "data", "radar.log")
APPLY = "--apply" in sys.argv
LABEL = "org.ches.tender-radar"


def mac():
    path = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{LABEL}</string>
<key>ProgramArguments</key><array><string>{PY}</string><string>{LAUNCH}</string></array>
<key>WorkingDirectory</key><string>{ROOT}</string>
<key>StartInterval</key><integer>1800</integer>
<key>StandardOutPath</key><string>{LOG}</string><key>StandardErrorPath</key><string>{LOG}</string>
</dict></plist>
"""
    print(f"macOS launchd job -> {path}\n{plist}")
    print("A Mac only runs the radar while it is awake. For a daily job that never misses, use a small Linux server (see ../docs/06-costs-and-hosting.md).")
    if APPLY:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").write(plist)
        subprocess.call(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], stderr=subprocess.DEVNULL)
        print("loaded" if subprocess.call(["launchctl", "bootstrap", f"gui/{os.getuid()}", path]) == 0 else "launchctl bootstrap failed")


def linux():
    line = f"*/30 * * * * cd {ROOT} && {PY} {LAUNCH} >> {LOG} 2>&1   # ches-tender-radar"
    print("Linux crontab line:\n  " + line)
    print(f"""\nAlternative, a systemd user timer (~/.config/systemd/user/ches-radar.service and ches-radar.timer):
  [Service]  ExecStart={PY} {LAUNCH}   WorkingDirectory={ROOT}
  [Timer]    OnCalendar=*:0/30   Persistent=true""")
    if APPLY:
        cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout if shutil.which("crontab") else ""
        if "# ches-tender-radar" in cur:
            print("already in crontab")
        else:
            subprocess.run(["crontab", "-"], input=(cur.rstrip("\n") + "\n" if cur.strip() else "") + line + "\n", text=True)
            print("added to crontab")


def windows():
    cmd = f'schtasks /Create /F /SC MINUTE /MO 30 /TN "CHES Tender Radar" /TR "\\"{PY}\\" \\"{LAUNCH}\\""'
    print("Windows Task Scheduler:\n  " + cmd + "\nThe PC's clock must be on Indian time and the PC must be awake. NOT TESTED on Windows: a Linux server or WSL is the tested route.")
    if APPLY:
        subprocess.call(cmd, shell=True)


if __name__ == "__main__":
    {"Darwin": mac, "Linux": linux, "Windows": windows}.get(platform.system(), linux)()
    if not APPLY:
        print("\n(nothing was changed; add --apply to install it)")
