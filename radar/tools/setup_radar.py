"""One-command setup for the tender radar on macOS, Linux or Windows.   python tools/setup_radar.py [--check] [--with-deps]
1. creates .venv and installs requirements.txt   2. installs the browser the radar needs   3. installs the PDF-card tool (node)
4. checks every program the radar calls and tells you, per OS, how to install what is missing.   --check only runs step 4.
Linux servers: run once as root with --with-deps so Chromium gets its system libraries."""
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIN = os.name == "nt"
VPY = os.path.join(ROOT, ".venv", "Scripts" if WIN else "bin", "python.exe" if WIN else "python")
OS = {"Darwin": "mac", "Linux": "linux", "Windows": "windows"}.get(platform.system(), "linux")
HINT = {
    "pdftotext": {"mac": "brew install poppler", "linux": "sudo apt install poppler-utils", "windows": "winget install poppler (or scoop install poppler)"},
    "node": {"mac": "brew install node", "linux": "sudo apt install nodejs npm", "windows": "winget install OpenJS.NodeJS"},
    "claude": {"mac": "install Claude Code (claude.com/claude-code), then run `claude` once and sign in", "linux": "install Claude Code, then run `claude` once and sign in (or set ANTHROPIC_API_KEY)", "windows": "install Claude Code, then run `claude` once and sign in"},
    "tesseract": {"mac": "optional: brew install tesseract tesseract-lang", "linux": "optional: sudo apt install tesseract-ocr tesseract-ocr-hin tesseract-ocr-mar", "windows": "optional: UB-Mannheim tesseract installer"},
}


def run(cmd, **kw):
    print("   $", " ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT, **kw)


def check():
    ok = True
    print("\nChecks (", OS, ")")
    major, minor = sys.version_info[:2]
    good = (major, minor) >= (3, 11)
    print(("  OK      " if good else "  MISSING ") + f"python {major}.{minor} (needs 3.11 or newer)")
    ok &= good
    for tool, required in (("pdftotext", True), ("pdftoppm", True), ("node", True), ("claude", True), ("tesseract", False)):
        found = shutil.which(tool) is not None
        print(("  OK      " if found else ("  MISSING " if required else "  optional ")) + tool + ("" if found else "   -> " + HINT.get(tool, HINT.get("pdftotext"))[OS]))
        ok &= found or not required
    if shutil.which("node"):                                     # the PDF-card tool uses Playwright, which needs Node 20 or newer
        try:
            nv = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10).stdout.strip().lstrip("v")
            n_ok = int(nv.split(".")[0]) >= 20
            print(("  OK      " if n_ok else "  MISSING ") + f"node {nv} (needs 20 or newer)" + ("" if n_ok else "   -> Ubuntu's apt node is too old. Install Node 20+: https://github.com/nodesource/distributions  (or `nvm install 20`)"))
            ok &= n_ok
        except Exception:  # noqa: BLE001
            pass
    facts = os.environ.get("CHES_FACTS_FILE") or os.path.join(ROOT, "config", "ches_facts.json")
    f_ok = os.path.exists(os.path.expanduser(facts))
    print(("  OK      " if f_ok else "  MISSING ") + "CHES facts file: " + facts + ("" if f_ok else "   -> get ches_facts.json from the private data pack (see ../ONBOARDING.md)"))
    ok &= f_ok
    notify = any(os.environ.get(k) for k in ("TELEGRAM_BOT_TOKEN", "RADAR_WA_JID")) or os.path.exists(os.path.expanduser("~/.radar.env"))
    print(("  OK      " if notify else "  optional ") + "a message channel (Telegram or WhatsApp bridge) in ~/.radar.env. Without one, the daily message is only saved in data/outbox/")
    return ok


def main():
    if "--check" in sys.argv:
        sys.exit(0 if check() else 1)
    print("1. Python environment")
    if not os.path.exists(VPY):
        run([sys.executable, "-m", "venv", os.path.join(ROOT, ".venv")])
    run([VPY, "-m", "pip", "install", "-q", "--upgrade", "pip"])
    if run([VPY, "-m", "pip", "install", "-q", "-r", os.path.join(ROOT, "requirements.txt")]):
        sys.exit("pip install failed")
    print("2. Browser for web pages (Chromium)")
    run([VPY, "-m", "playwright", "install"] + (["--with-deps"] if "--with-deps" in sys.argv else []) + ["chromium"])
    print("3. PDF-card tool (node)")
    if shutil.which("npm"):
        run(["npm", "install", "--silent"])
        run(["npx", "playwright", "install", "chromium"])
    else:
        print("   npm not found: the one-page PDF card will be skipped until node is installed")
    sys.exit(0 if check() else 1)


if __name__ == "__main__":
    main()
