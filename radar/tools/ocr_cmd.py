"""Read the text of one scanned page image. Usage: python tools/ocr_cmd.py page.png  -> text on stdout.
macOS: Apple Vision (tools/vision_ocr.swift, compiled once with swiftc into tools/vision_ocr).
Any OS: tesseract (apt install tesseract-ocr tesseract-ocr-hin; brew install tesseract; Windows installer) if it is on the PATH.
Neither available: prints nothing and exits 0. The radar then treats the page as unread and the AI image reader (tradar/vision_pass.py) takes over."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def mac(png):
    exe = os.path.join(HERE, "vision_ocr")
    src = os.path.join(HERE, "vision_ocr.swift")
    if not os.path.exists(exe) and os.path.exists(src) and shutil.which("swiftc"):
        subprocess.run(["swiftc", "-O", src, "-o", exe], capture_output=True, timeout=300)
    if os.path.exists(exe):
        return subprocess.run([exe, png], capture_output=True, text=True, timeout=90).stdout
    return ""


def tess(png):
    langs = "eng"
    try:
        have = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=20).stdout
        langs = "+".join(l for l in ("eng", "hin", "mar") if l in have.split()) or "eng"
    except Exception:  # noqa: BLE001
        pass
    return subprocess.run(["tesseract", png, "stdout", "-l", langs], capture_output=True, text=True, timeout=120).stdout


def main():
    if len(sys.argv) < 2 or not os.path.exists(sys.argv[1]):
        return
    png = sys.argv[1]
    out = ""
    try:
        if sys.platform == "darwin":
            out = mac(png)
        if not out.strip() and shutil.which("tesseract"):
            out = tess(png)
    except Exception:  # noqa: BLE001
        out = ""
    sys.stdout.write(out)


if __name__ == "__main__":
    main()
