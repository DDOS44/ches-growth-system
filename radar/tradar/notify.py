"""Delivery: WhatsApp bridge first, Telegram second, outbox + macOS notification last. Nothing is ever dropped silently."""
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

from . import config as C


def _secret(name):
    v = os.environ.get(name, "")
    if v:
        return v
    for rc in ("~/.radar.env", "~/.zprofile"):                 # ~/.radar.env: plain NAME=value lines (any OS); ~/.zprofile: `export NAME=value`
        try:
            with open(os.path.expanduser(rc), "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    m = re.match(rf"\s*(?:export\s+)?{name}=(.+)", line)
                    if m:
                        return m.group(1).strip().strip("'\"")
        except OSError:
            pass
    return ""


def wa_ok():
    try:
        with urllib.request.urlopen(C.WA_HEALTH, timeout=8) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def _post(url, payload, timeout=40):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return 200 <= r.status < 300


def send_whatsapp(text):
    try:
        return _post(C.WA_SEND, {"jid": C.JID, "text": text})
    except Exception:  # noqa: BLE001
        return False


def send_document(path, caption=""):
    try:
        return _post(C.WA_DOC, {"jid": C.JID, "path": path, "caption": caption}, timeout=90)
    except Exception:  # noqa: BLE001
        return False


def send_telegram(text):
    token, chat = _secret("TELEGRAM_BOT_TOKEN"), _secret("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data), timeout=15) as r:
            return json.loads(r.read().decode()).get("ok") is True
    except Exception:  # noqa: BLE001
        return False


def mac_notify(text):
    """A desktop pop-up where the machine has one (macOS, or Linux with notify-send). A server just keeps the outbox file."""
    try:
        if sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display notification {json.dumps(text[:180])} with title "Tender radar"'], timeout=10)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", "Tender radar", text[:180]], timeout=10)
    except Exception:  # noqa: BLE001
        pass


def _queue(text, kind):
    p = os.path.join(C.DATA, "outbox", dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f") + f"-{kind}.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def flush_outbox(log=print):
    """Resend queued messages once the bridge is healthy. Oldest first."""
    sent = 0
    for p in sorted(glob.glob(os.path.join(C.DATA, "outbox", "*.txt"))):
        if not wa_ok():
            break
        text = open(p, encoding="utf-8").read()
        if send_whatsapp(text):
            os.remove(p)
            sent += 1
        else:
            break
    if sent:
        log(f"[notify] resent {sent} queued message(s)")
    return sent


def deliver(text, kind="msg", log=print):
    """Return a short string saying where it went. kind='alert' also goes to Telegram so a dead bridge cannot hide a failure."""
    where = []
    flush_outbox(log)
    if wa_ok() and send_whatsapp(text):
        where.append("whatsapp")
    else:
        _queue(text, kind)
        where.append("outbox")
    if kind == "alert" or "outbox" in where:
        if send_telegram(text):
            where.append("telegram")
        elif "whatsapp" not in where:
            mac_notify(text)
            where.append("mac")
    log(f"[notify] {kind} -> {', '.join(where)}")
    return ", ".join(where)


def split_parts(blocks, limit=C.MSG_PART_CHARS):
    """Pack text blocks into messages of at most `limit` characters without cutting a block in half."""
    parts, cur = [], ""
    for b in blocks:
        if cur and len(cur) + len(b) + 2 > limit:
            parts.append(cur.rstrip())
            cur = ""
        cur += b + "\n\n"
    if cur.strip():
        parts.append(cur.rstrip())
    return parts
