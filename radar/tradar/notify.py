"""Delivery. Nothing is ever dropped silently.

Default (RADAR_NOTIFY unset): WhatsApp bridge first, Telegram second, outbox + desktop notification last.
Chosen channels (RADAR_NOTIFY=email, or telegram,email, or whatsapp,telegram,email ...): every message and document goes to
EVERY listed channel that is set up; if none of them works the message is written to data/outbox/ and a desktop notice is shown.
"""
import datetime as dt
import glob
import json
import mimetypes
import os
import re
import shutil
import smtplib
import ssl
import subprocess
import sys
import urllib.parse
import urllib.request
import uuid
from email.message import EmailMessage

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


CHANNEL_NAMES = ("whatsapp", "telegram", "email")


def channels():
    """The operator's chosen delivery channels (RADAR_NOTIFY, comma separated), or None for the default order."""
    raw = (os.environ.get("RADAR_NOTIFY") or _secret("RADAR_NOTIFY")).strip().lower()
    chosen = [c for c in re.split(r"[,\s]+", raw) if c in CHANNEL_NAMES]
    return chosen or None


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


def _wa_document(path, caption=""):
    try:
        return _post(C.WA_DOC, {"jid": C.JID, "path": path, "caption": caption}, timeout=90)
    except Exception:  # noqa: BLE001
        return False


def send_document(path, caption=""):
    """Send a file. Default: WhatsApp bridge. With RADAR_NOTIFY: every chosen channel; True if at least one took it."""
    ch = channels()
    if ch is None:
        return _wa_document(path, caption)
    ok = []
    if "whatsapp" in ch:
        ok.append(_wa_document(path, caption))
    if "telegram" in ch:
        ok.append(send_telegram_document(path, caption))
    if "email" in ch:
        ok.append(send_email(caption or "Tender radar report", subject=caption or "Tender radar report", attach=path))
    return any(ok)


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


def send_email(text, subject="Tender radar", attach=None):
    """Plain SMTP with TLS (certificate checked). Settings: RADAR_SMTP_USER, RADAR_SMTP_PASS (an app password), RADAR_MAIL_TO;
    optional RADAR_SMTP_HOST (default smtp.gmail.com) and RADAR_SMTP_PORT (default 587; 465 uses SSL from the start)."""
    user, pw = _secret("RADAR_SMTP_USER"), _secret("RADAR_SMTP_PASS")
    to = _secret("RADAR_MAIL_TO") or user
    if not (user and pw and to):
        return False
    host = _secret("RADAR_SMTP_HOST") or "smtp.gmail.com"
    try:
        port = int(_secret("RADAR_SMTP_PORT") or 587)
    except ValueError:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, to, " ".join(subject.split())[:150]
    msg.set_content(text)
    try:
        if attach:
            ctype = mimetypes.guess_type(attach)[0] or "application/octet-stream"
            main, sub = ctype.split("/", 1)
            with open(attach, "rb") as f:
                msg.add_attachment(f.read(), maintype=main, subtype=sub, filename=os.path.basename(attach))
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=30, context=ctx) as srv:
                srv.login(user, pw)
                srv.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=30) as srv:
                srv.starttls(context=ctx)
                srv.login(user, pw)
                srv.send_message(msg)
        return True
    except Exception:  # noqa: BLE001
        return False


def send_telegram_document(path, caption=""):
    token, chat = _secret("TELEGRAM_BOT_TOKEN"), _secret("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    try:
        boundary = uuid.uuid4().hex
        body = b""
        for k, v in (("chat_id", chat), ("caption", caption[:1000])):
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        with open(path, "rb") as f:
            data = f.read()
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{os.path.basename(path)}"\r\n'
                 f'Content-Type: application/octet-stream\r\n\r\n').encode() + data + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendDocument", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=90) as r:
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


def _send_chosen(text, ch, subject):
    """Try every chosen channel once. Returns (delivered_to, failed)."""
    where, failed = [], []
    if "whatsapp" in ch:
        (where if (wa_ok() and send_whatsapp(text)) else failed).append("whatsapp")
    if "telegram" in ch:
        (where if send_telegram(text) else failed).append("telegram")
    if "email" in ch:
        (where if send_email(text, subject=subject) else failed).append("email")
    return where, failed


def _flush_chosen(log, ch):
    """Resend messages that earlier found no working channel (oldest first). Stops at the first one that still cannot go."""
    sent = 0
    for p in sorted(glob.glob(os.path.join(C.DATA, "outbox", "*.txt"))):
        text = open(p, encoding="utf-8").read()
        where, _ = _send_chosen(text, ch, "Tender radar (resent): " + (text.strip().splitlines() or [""])[0])
        if not where:
            break
        os.remove(p)
        sent += 1
    if sent:
        log(f"[notify] resent {sent} queued message(s)")
    return sent


def _deliver_chosen(text, kind, log, ch):
    _flush_chosen(log, ch)
    first = (text.strip().splitlines() or ["Tender radar"])[0]
    where, failed = _send_chosen(text, ch, f"Tender radar ALERT: {first}" if kind == "alert" else f"Tender radar: {first}")
    if not where:
        _queue(text, kind)
        mac_notify(text)
        where.append("outbox")
    if failed:
        log(f"[notify] chosen channel(s) did not take it: {', '.join(failed)}")
    log(f"[notify] {kind} -> {', '.join(where)}")
    return ", ".join(where)


def deliver(text, kind="msg", log=print):
    """Return a short string saying where it went. kind='alert' also goes to Telegram so a dead bridge cannot hide a failure."""
    ch = channels()
    if ch is not None:
        return _deliver_chosen(text, kind, log, ch)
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
