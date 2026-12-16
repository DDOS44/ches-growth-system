"""Round 6 (S4): the new daily report. A WhatsApp text of at most 8 short lines + a ONE-page A4 PDF.

The old long message (build_messages) is unchanged and is kept next to the new one (held file key
'msgs_full', day file today.html), so nothing is lost: it is only no longer what WhatsApp carries.

Channels (lines and PDF blocks appear only when they have something to say):
  tenders        A/B/shoot/get-on-list/C counts, what closes soonest
  company routes channel 2: changed pages, verified x of y, routes to check by hand
  discovery      channel 3 / web discovery: new found this week (filled by later stages)
  schemes        channel 3: schemes and foundation calls (filled by later stages)
  problems       health, top lines; the rest is in the day file

PDF: HTML -> Playwright (the deck-to-pdf method; tools/html2pdf.mjs). The fit loop renders at
decreasing item caps until pdfinfo says 1 page. If even the smallest does not fit, the PDF is kept and a
problem line says how many pages it is. Never silently truncated: every list says '+N more'.
"""
import html
import os
import re
import subprocess

from . import config as C
from . import render as R

E = html.escape
MAX_LINES = 8
LINE_CHARS = 150
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H2P = os.path.join(HERE, "tools", "html2pdf.mjs")
CAPS = [dict(t=7, c=5, p=5, d=4, s=4, close=5, font=9.2),      # fit levels, roomiest first
        dict(t=5, c=4, p=4, d=3, s=3, close=4, font=8.8),
        dict(t=4, c=3, p=3, d=3, s=3, close=3, font=8.4),
        dict(t=3, c=2, p=2, d=2, s=2, close=2, font=8.0)]


def _cut(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _next_closing(x):
    """Soonest closing open A/B lead (the 'closing in 3 days' list is already sorted soonest first)."""
    today = x["date"]
    cl = [L for L in (x.get("closing") or []) if L.get("closing")]
    cl.sort(key=lambda L: L["closing"])
    return cl[0] if cl else None


def short_text(x):
    """At most 8 lines, each at most LINE_CHARS. Lines with nothing to say are left out."""
    today = x["date"]
    probs = x.get("problems") or []
    head = f"CHES RADAR · {today.strftime('%a %-d %b')} · " + (f"⚠️ {len(probs)} problem(s)" if probs else "healthy")
    lines = [head]
    closing = x.get("closing") or []
    if closing:
        n = _next_closing(x)
        lines.append(_cut(f"Act today: {len(closing)} A/B closing in 3 days or less" + (f" · first: {n['what'][:55]} ({R.when(n, today)})" if n else ""), LINE_CHARS))
    counts = [("A", len(x.get("A") or [])), ("B", len(x.get("B") or [])), ("Shoot", len(x.get("shoot") or [])),
              ("Get-on-list", len(x.get("get_on_list") or [])), ("C", len(x.get("C") or []))]
    if any(n for _, n in counts):
        lines.append("Tenders new: " + " · ".join(f"{k} {n}" for k, n in counts if n))
    else:
        lines.append("Tenders new: none today")
    ch = x.get("company_changes") or []
    cs = x.get("company_stats") or {}
    if ch or cs:
        bits = []
        if ch:
            bits.append(f"{len(ch)} route changed: " + ", ".join(_cut(a["name"].split(" (")[0], 24) for a in ch[:2]))
        if cs.get("total"):
            bits.append(f"verified {cs.get('verified', 0)}/{cs['total']}")
        if cs.get("hand"):
            bits.append(f"{cs['hand']} to check by hand")
        if bits:
            lines.append(_cut("Companies: " + " · ".join(bits), LINE_CHARS))
    d = x.get("discovery") or {}
    if d.get("new") or d.get("line"):
        lines.append(_cut(f"Discovery: {len(d.get('new') or [])} new this week" + (f" · {d['line']}" if d.get("line") else ""), LINE_CHARS))
    elif d.get("status"):
        lines.append(_cut("Discovery: " + d["status"], LINE_CHARS))
    sc = x.get("schemes") or {}
    if sc.get("new") or sc.get("next_window"):
        lines.append(_cut("Schemes: " + (f"{len(sc.get('new') or [])} changed" if sc.get("new") else "none changed") + (f" · next window: {sc['next_window']}" if sc.get("next_window") else ""), LINE_CHARS))
    if x.get("eproc_note"):
        lines.append(_cut(x["eproc_note"], LINE_CHARS))          # round 7 item 1: ONE line for the NIC maintenance, never one per portal
    if probs:
        lines.append(_cut("Problem: " + str(probs[0]) + (f" (+{len(probs) - 1} more in the PDF)" if len(probs) > 1 else ""), LINE_CHARS))
    lines.append("One-page PDF attached; long detail: day file")
    if len(lines) > MAX_LINES:                                   # never more than 8: drop the least important middle lines, keep head and tail
        lines = lines[:1] + lines[1:MAX_LINES - 1] + lines[-1:]
    return "\n".join(lines)


# ------------------------------------------------------------------ PDF
CSS = """
@page{size:A4;margin:9mm 10mm}
*{box-sizing:border-box}
body{font:%(font)spt/1.28 -apple-system,"Helvetica Neue",Arial,sans-serif;color:#1a1d21;margin:0}
h1{font-size:13pt;margin:0 0 1mm}
.sub{color:#555;font-size:%(font)spt;margin-bottom:2.2mm}
.bar{display:flex;gap:2mm;margin-bottom:2.4mm}
.chip{border:0.3mm solid #cfd4da;border-radius:1.2mm;padding:0.8mm 2mm;font-weight:600}
.chip.warn{border-color:#c0392b;color:#c0392b}
h2{font-size:%(h2)spt;margin:2.6mm 0 1mm;padding-bottom:0.5mm;border-bottom:0.35mm solid #1f7a5a;color:#1f7a5a;text-transform:uppercase;letter-spacing:.04em}
.it{margin:0 0 1.1mm;padding-left:2.2mm;border-left:0.6mm solid #dde1e6;page-break-inside:avoid}
.it b{font-weight:650}
.m{color:#555}
.q{color:#333;font-style:italic}
a{color:#1b5fa8;text-decoration:none}
.more{color:#777;font-size:%(small)spt}
.prob{margin:0 0 0.7mm}
.foot{margin-top:2.4mm;color:#777;font-size:%(small)spt}
"""


def _tender_items(x, cap):
    today = x["date"]
    out = []
    for key, tag in (("shoot", "SHOOT"), ("get_on_list", "LIST"), ("A", "A"), ("B", "B")):
        for L in x.get(key) or []:
            out.append((tag, L))
    shown = out[:cap]
    rows = []
    for tag, L in shown:
        rows.append(f'<div class=it><b>[{E(tag)}]</b> {E(_cut(L.get("what"), 95))}<br><span class=m>{E(R.where(L)[:40])} · {E(R.when(L, today))}'
                    f' · {E(str(L.get("ngo", "?")))}</span> · <a href="{E(R.link(L))}">open</a></div>')
    more = f'<div class=more>+{len(out) - len(shown)} more in the day file</div>' if len(out) > len(shown) else ""
    return rows, more, len(out)


def pdf_html(x, level=0):
    cap = CAPS[min(level, len(CAPS) - 1)]
    today = x["date"]
    probs = x.get("problems") or []
    css = CSS % dict(font=cap["font"], h2=cap["font"] + 0.6, small=cap["font"] - 1)
    t_rows, t_more, t_n = _tender_items(x, cap["t"])
    nA, nB = len(x.get("A") or []), len(x.get("B") or [])
    chips = (f'<span class="chip{" warn" if probs else ""}">{"⚠ " + str(len(probs)) + " problem(s)" if probs else "healthy"}</span>'
             f'<span class=chip>Tenders: A {nA} · B {nB} · Shoot {len(x.get("shoot") or [])} · List {len(x.get("get_on_list") or [])} · C {len(x.get("C") or [])}</span>'
             f'<span class=chip>Closing soon: {len(x.get("closing") or [])}</span>')
    h = [f"<!doctype html><meta charset=utf-8><title>CHES radar {today}</title><style>{css}</style>",
         f"<h1>CHES opportunity radar · {today.strftime('%A %-d %B %Y')}</h1>",
         f'<div class=sub>{E(_cut(" · ".join(x.get("summary") or []), 300))}</div>', f'<div class=bar>{chips}</div>']
    closing = (x.get("closing") or [])[:cap["close"]]
    if closing:
        h.append("<h2>Act today: closing in 3 days or less</h2>")
        h += [f'<div class=it><b>[{E(str(L.get("prio", "")))}]</b> {E(_cut(L.get("what"), 90))}<br><span class=m>{E(R.when(L, today))}</span> · <a href="{E(R.link(L))}">open</a></div>' for L in closing]
        if len(x.get("closing") or []) > len(closing):
            h.append(f'<div class=more>+{len(x["closing"]) - len(closing)} more in the day file</div>')
    h.append(f"<h2>Tenders: new today ({t_n})</h2>")
    h += t_rows or ["<div class=m>No new A, B, shoot or list leads today.</div>"]
    if t_more:
        h.append(t_more)
    ch = x.get("company_changes") or []
    cs = x.get("company_stats") or {}
    if ch or cs:
        h.append("<h2>Company CSR routes</h2>")
        for a in ch[:cap["c"]]:
            h.append(f'<div class=it><b>{E(_cut(a["name"], 60))}</b>' + (" · <b>ALREADY APPLIED</b>" if a.get("ches_state") == "applied" else "")
                     + "<br><span class=q>" + E(_cut(" | ".join(a["lines"][:2]), 230)) + f'</span> · <a href="{E(a["url"])}">page</a></div>')
        if len(ch) > cap["c"]:
            h.append(f'<div class=more>+{len(ch) - cap["c"]} more changed pages in the day file</div>')
        if not ch:
            h.append("<div class=m>No company page changed this week.</div>")
        if cs.get("total"):
            h.append(f'<div class=m>Verified {cs.get("verified", 0)} of {cs["total"]} routes' + (f' · {cs["hand"]} need a check by hand (login-only portals)' if cs.get("hand") else "") + "</div>")
    d = x.get("discovery") or {}
    if d.get("status") and not d.get("new"):
        h.append(f'<h2>New found this week (web discovery)</h2><div class=m>Discovery: {E(d["status"])}</div>')
    if d.get("new"):
        h.append("<h2>New found this week (web discovery)</h2>")
        for it in d["new"][:cap["d"]]:
            h.append(f'<div class=it><b>{E(_cut(it.get("title") or it.get("name"), 80))}</b><br><span class=q>{E(_cut(it.get("quote", ""), 200))}</span> · <a href="{E(it.get("url", ""))}">source</a></div>')
        if len(d["new"]) > cap["d"]:
            h.append(f'<div class=more>+{len(d["new"]) - cap["d"]} more in the day file</div>')
        if d.get("line"):
            h.append(f'<div class=m>{E(_cut(d["line"], 200))}</div>')
    sc = x.get("schemes") or {}
    if sc.get("new") or sc.get("next_window"):
        h.append("<h2>Schemes and programmes (changed this week)</h2>")
        for it in (sc.get("new") or [])[:cap["s"]]:
            h.append(f'<div class=it><b>{E(_cut(it.get("title") or it.get("name"), 80))}</b><br><span class=m>{E(_cut(it.get("window", ""), 80))}</span> · <a href="{E(it.get("url", ""))}">source</a></div>')
        if sc.get("next_window"):
            h.append(f'<div class=m>Next window: {E(_cut(sc["next_window"], 160))}</div>')
    if probs:
        h.append("<h2>Problems</h2>")
        h += [f'<div class=prob>• {E(_cut(p, 200))}</div>' for p in probs[:cap["p"]]]
        if len(probs) > cap["p"]:
            h.append(f'<div class=more>+{len(probs) - cap["p"]} more in the day file</div>')
    h.append(f'<div class=foot>Ran {x["now"].strftime("%H:%M")}. A means ready on paper only; Raghav Bhaiya confirms registrations and past-experience facts before we apply. Full detail: today.html in the day file.</div>')
    return "\n".join(h)


def pdf_pages(pdf):
    try:
        out = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, timeout=30).stdout
        return int(re.search(r"Pages:\s+(\d+)", out).group(1))
    except Exception:  # noqa: BLE001
        return None


def render_pdf(html_path, pdf_path, runner=None, timeout=120):
    """HTML -> PDF with Playwright through tools/html2pdf.mjs. Returns (ok, error). Needs a Chromium launch (no sandbox)."""
    if runner:
        return runner(html_path, pdf_path)
    try:
        r = subprocess.run(["node", H2P, html_path, pdf_path], capture_output=True, text=True, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        return False, f"{e.__class__.__name__}: {str(e)[:100]}"
    return (r.returncode == 0 and os.path.exists(pdf_path)), (r.stderr or r.stdout)[-200:]


def build_pdf(x, day_dir, runner=None, pages_of=pdf_pages):
    """Return (pdf_path or None, problem or None, level_used). One page or a named problem; never a silent cut."""
    html_path = os.path.join(day_dir, "report.html")
    pdf_path = os.path.join(day_dir, "report.pdf")
    last_pages = None
    for lvl in range(len(CAPS)):
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(pdf_html(x, lvl))
        ok, err = render_pdf(html_path, pdf_path, runner)
        if not ok:
            return None, f"report PDF could not be made ({err.strip()[:120]}); WhatsApp text and day file are fine", lvl
        last_pages = pages_of(pdf_path)
        if last_pages == 1:
            return pdf_path, None, lvl
        if last_pages is None:
            return pdf_path, "report PDF page count unknown (pdfinfo missing?)", lvl
    return pdf_path, f"report PDF is {last_pages} pages at the smallest size (lists are capped; the rest is in the day file)", len(CAPS) - 1
