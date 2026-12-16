"""Round 9 item 3 (2 Dec 2026, the operator said yes): AI image reading for notices the normal read could not read, tightly scoped.

ONLY when the normal text + OCR read failed the garbled check (scanned pages, legacy Hindi fonts such as Kruti Dev). Round 10 item 3: also any lead with a document the text tools could not read (a PDF with no text layer, a legacy-font text layer, a photographed page, a scan inside a zip), whatever the aggregator error said.
ONLY for leads that would land in "Apply this week" or "Check the notice first" (never the C list, never the day file).
Caps: C.VISION_DAILY_CAP notices a day (default 10), C.VISION_PAGE_CAP pages per notice (default 8, eligibility pages first), ONE model call per notice
(level `vision` = Hydrogen medium, all pages in one call). Over the cap the lead stays in "Check the notice first" and the health file says how many were skipped.
EVERY figure the model takes from an image (turnover, years, EMD, closing date, bidder type) carries a quoted line; Python checks that the quoted line appears in
the model's OWN transcription of that page (the original script or its English). One unverifiable figure and the lead stays in "Check the notice first".
The model never grades and never decides eligibility: Python re-runs `eligibility.evaluate` on the verified English text.

Usage: python -m tradar.vision_pass [--dry-run] [--only <words in title>]   (takes the radar lock, backs up state, prints old -> new section per lead)"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata

from . import config as C, eligibility, notice_doc, report_v3, rules
from . import state as S

ELIG_PAGE = re.compile(r"(?i)eligib|qualif|turnover|experience|who (?:can|may) apply|criteria|bidder shall|पात्रता|योग्यता|अनुभव|टर्नओवर|आवेदन")
RANK_PAGES = 30                                    # pages rendered at low resolution just to rank them (local OCR, no model)
FIELDS = ("turnover", "experience_years", "emd", "closing_date", "bidder_type", "other")

BRIEF = """You read scanned Indian government tender notice pages (images in this folder). They are often in Hindi, sometimes in an old non-Unicode font (Kruti Dev style) that text tools cannot read.
For EACH page image give: "page" (file name), "original" (the visible text word for word in its original script; write [illegible] where you cannot read it; never summarise, never invent),
"english" (a faithful English translation of that page), and "figures": every eligibility figure on THAT page, each as {"field": one of turnover | experience_years | emd | closing_date | bidder_type | other,
"value": the figure as written, "quote": ONE line copied character for character from YOUR OWN "original" or "english" text of that page that contains the value}.
bidder_type means who may bid (NGO, society, firm, company, OEM only ...). A figure that is not on the pages is NOT listed; never guess a figure.
Return ONLY JSON, no markdown: {"results":[{"page":"p-1.png","original":"...","english":"...","figures":[{"field":"turnover","value":"Rs 5 lakh","quote":"..."}]}]}
Images: """


# ------------------------------------------------------------------ pure helpers (tested)
def norm(t):
    """For comparing a quote with a transcription: NFC, no zero-width marks, quotes and dashes unified, whitespace collapsed, case folded."""
    t = unicodedata.normalize("NFC", str(t or ""))
    t = re.sub(r"[​-‏⁠﻿]", "", t)
    t = t.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'").replace("–", "-").replace("—", "-").replace(" ", " ")
    t = re.sub(r"[\s|*_`]+", " ", t)
    return t.strip(" .:;,\"'-").casefold()


def digits(t):
    return re.sub(r"\D", "", str(t or ""))


def verify_figures(results):
    """-> (verified list, unverified list). A figure is verified when its quote (4+ characters) is found, normalised, in the original or English text of the page it names
    (or, when the page name is missing, of any page) AND the quote contains the value (or all its digits). Each entry keeps its quote."""
    pages = {}
    for r in results or []:
        if isinstance(r, dict):
            pages[str(r.get("page") or "")] = norm(r.get("original")) + " \n " + norm(r.get("english"))
    everything = " \n ".join(pages.values())
    ok, bad = [], []
    for r in results or []:
        if not isinstance(r, dict):
            continue
        for f in r.get("figures") or []:
            if not isinstance(f, dict):
                continue
            q, v = norm(f.get("quote")), str(f.get("value") or "").strip()
            hay = pages.get(str(f.get("page") or r.get("page") or ""), everything if not (f.get("page") or r.get("page")) else "")      # a figure that names a page must be quoted from THAT page
            inq = bool(v) and (norm(v) in q or (digits(v) and digits(v) in digits(q)))
            item = dict(field=str(f.get("field") or "other") if f.get("field") in FIELDS else "other", value=v, quote=str(f.get("quote") or "").strip()[:300], page=str(r.get("page") or ""))
            (ok if (len(q) >= 4 and q in hay and inq) else bad).append(item)
    return ok, bad


def readable_english(text):
    """The model's English must be real prose: 150+ characters, 25+ dictionary words, no Cyrillic/Greek stray letters."""
    t = text or ""
    if len(t.strip()) < 150 or re.search(r"[Ͱ-ϿЀ-ӿ]{3,}", t):
        return False
    toks = [x.lower() for x in re.findall(r"[A-Za-z]{4,}", t)]
    w = notice_doc._words()
    return (sum(1 for x in toks if x in w) if w else len(toks)) >= 25


def is_garbled(L):
    """The normal read failed the garbled check (and no other part of the notice was readable)."""
    how, err = str(L.get("notice_how") or ""), str(L.get("notice_error") or "")
    return ("GARBLED" in how and "garbled part" not in how) or ("GARBLED" in err and not how)


def pick_pages(page_texts, cap):
    """page_texts = [(page_number, ocr_text)] -> at most `cap` page numbers: pages that mention eligibility / qualification / turnover / पात्रता first, then page 1 and 2, then the rest in order."""
    nums = [n for n, _ in page_texts]
    hits = [n for n, t in page_texts if ELIG_PAGE.search(t or "")]
    order = []
    for n in hits[: max(1, cap - 2)] + nums[:2] + hits + nums:
        if n not in order:
            order.append(n)
    return sorted(order[:cap])


# ------------------------------------------------------------------ counter
def count_path(today):
    return os.path.join(C.DATA, "runs", today.isoformat(), "vision_count.json")


def load_count(today):
    return S.read_json(count_path(today), dict(read=0, skipped=[], not_applicable=0, tried=[]))


def save_count(today, c):
    os.makedirs(os.path.dirname(count_path(today)), exist_ok=True)
    S.write_json(count_path(today), c)


# ------------------------------------------------------------------ rendering the scanned pages
_COLLECTED = {}


def collected(urls, tmp, getter=None):
    """Round 10 item 3: download each linked document once and list every real file in it ([(path, kind, name)]); a zip is opened (same caps as the reader), a name never decides the kind."""
    key = (tmp, tuple(urls))
    if key in _COLLECTED:
        return _COLLECTED[key]
    out = []
    state = dict(files=0, bytes=0)
    for i, u in enumerate(urls[: notice_doc.MAX_DOCS]):
        f = os.path.join(tmp, f"d{i}.bin")
        try:
            (getter or notice_doc._download)(u, f)
        except Exception:  # noqa: BLE001
            continue
        name = os.path.basename(u.split("?")[0])
        out += notice_doc.flatten_files(f, tmp, name, 0, state)
    _COLLECTED.clear()
    _COLLECTED[key] = out
    return out


def scanned_pdfs(urls, tmp, getter=None):
    """[(pdf_path, n_pages)] for the PDFs the text tools cannot read: no text layer (a scan), or a legacy-font text layer (mis-mapped symbols). A readable text PDF is not an image to read."""
    out = []
    for f, kind, _ in collected(urls, tmp, getter):
        if kind != "pdf":
            continue
        txt = notice_doc._run(["pdftotext", "-l", "3", "-layout", f, "-"], 60)
        if len(re.sub(r"\s+", "", txt)) >= 200 and not notice_doc.legacy_font_text(txt) and not (notice_doc.blank_pages(notice_doc._run(["pdftotext", "-l", str(notice_doc.MAX_PAGES), "-layout", f, "-"], 60))):
            continue                                    # a normal text pdf; a MIXED one (scanned body, text annexures) is a scan too (round 10)
        info = notice_doc._run(["pdfinfo", f], 30)
        m = re.search(r"Pages:\s+(\d+)", info)
        out.append((f, int(m.group(1)) if m else 1))
    return out


def scanned_images(urls, tmp, getter=None):
    """[image_path] for photographed pages (JPEG / PNG / TIFF / GIF / BMP) linked as notice files: each is one page for the AI reader."""
    return [f for f, kind, _ in collected(urls, tmp, getter) if kind in notice_doc.IMAGE_KINDS]


def render_image(path, folder, k):
    """macOS sips (built in) converts a photographed page to PNG for the reader. -> (png path, 1) or None."""
    dest = os.path.join(folder, f"p-{k}.png")
    if shutil.which("sips"):
        notice_doc._run(["sips", "-s", "format", "png", path, "--out", dest], 60)
    else:                                                  # Linux / Windows: Pillow
        try:
            from PIL import Image
            Image.open(path).convert("RGB").save(dest, "PNG")
        except Exception:  # noqa: BLE001
            return None
    return (dest, 1) if os.path.exists(dest) and os.path.getsize(dest) > 0 else None


def render_selected(pdf, n_pages, folder, start_index, cap, ocr=None):
    """Rank pages by a local OCR pass, render at most `cap` of them (150 dpi) into `folder` as p-<k>.png. Returns [(png, source page)]."""
    ocr = ocr or (lambda png: notice_doc._run([notice_doc.OCR_BIN, png], 60) if os.path.exists(notice_doc.OCR_BIN) else "")
    rank_dir = tempfile.mkdtemp(dir=os.path.dirname(pdf))
    notice_doc._run(["pdftoppm", "-r", "90", "-png", "-f", "1", "-l", str(min(n_pages, RANK_PAGES)), pdf, os.path.join(rank_dir, "r")], 180)
    texts = []
    for fn in sorted(os.listdir(rank_dir)):
        m = re.search(r"-(\d+)\.png$", fn)
        if m:
            texts.append((int(m.group(1)), ocr(os.path.join(rank_dir, fn))))
    chosen = pick_pages(texts, cap) if texts else list(range(1, min(n_pages, cap) + 1))
    out = []
    for k, pg in enumerate(chosen, start_index):
        base = os.path.join(folder, f"p{k}")
        notice_doc._run(["pdftoppm", "-r", "150", "-png", "-f", str(pg), "-l", str(pg), "-singlefile", pdf, base], 120)
        if os.path.exists(base + ".png"):
            os.replace(base + ".png", os.path.join(folder, f"p-{k}.png"))
            out.append((os.path.join(folder, f"p-{k}.png"), pg))
    return out


# ------------------------------------------------------------------ the pass
def doc_urls_for(L):
    """The notice's document links: the ones the last read stored on the lead (round 10: they may come from a second route), else SPPP from its saved folder, else an aggregator lead's own detail page. [] when none."""
    if L.get("doc_urls"):
        return list(L["doc_urls"])
    from . import fetch_agg, regrade, run
    if "SPPP" in (str(L.get("source")) + str(L.get("source_name"))):
        d = run.sppp_detail(dict(tender_id=L.get("ubn") or L.get("id"), closes=L.get("closing") or ""))
        return (d or {}).get("doc_urls") or []
    url = L.get("url") or ""
    if "tenderdetail.com" in url or "bidassist.com" in url:
        d = fetch_agg.fetch_detail(regrade.card_from(L, url))
        return (d or {}).get("doc_urls") or []
    return []


def read_lead(L, today, urls, call=None, log=print, getter=None, ocr=None):
    """One lead -> dict(status, reason, text, figures, unverified, pages, total_pages). status: read | failed | none (no scanned document)."""
    from . import gemini
    with tempfile.TemporaryDirectory() as tmp:
        pdfs = scanned_pdfs(urls, tmp, getter)
        imgs = scanned_images(urls, tmp, getter)
        if not pdfs and not imgs:
            return dict(status="none", reason="no scanned PDF or photographed page linked (nothing to read as an image)", figures=[], unverified=[], pages=0, total_pages=0)
        folder = os.path.join(tmp, "pages")
        os.makedirs(folder)
        picked, total = [], sum(n for _, n in pdfs) + len(imgs)
        share = len(pdfs) + (1 if imgs else 0)
        per = max(1, C.VISION_PAGE_CAP // share)
        for pdf, n in pdfs:
            if len(picked) >= C.VISION_PAGE_CAP:
                break
            picked += render_selected(pdf, n, folder, len(picked) + 1, min(per if share > 1 else C.VISION_PAGE_CAP, C.VISION_PAGE_CAP - len(picked)), ocr)
        for im in imgs[: max(0, C.VISION_PAGE_CAP - len(picked))]:
            r = render_image(im, folder, len(picked) + 1)
            if r:
                picked.append(r)
        if not picked:
            return dict(status="failed", reason="the scanned pages could not be rendered", figures=[], unverified=[], pages=0, total_pages=total)
        prompt = BRIEF + ", ".join(os.path.basename(p) for p, _ in picked)
        try:
            res = (call or gemini.call_with_dir)(prompt, "results", folder, log=log) if call is None else call(prompt, "results", folder)
        except Exception as e:  # noqa: BLE001
            return dict(status="failed", reason=f"model call failed ({e.__class__.__name__})", figures=[], unverified=[], pages=len(picked), total_pages=total)
    if not res:
        return dict(status="failed", reason="the model returned no usable JSON", figures=[], unverified=[], pages=len(picked), total_pages=total)
    ok, bad = verify_figures(res)
    english = "\n\n".join(f"[{r.get('page', '')}]\n{r.get('english', '')}" for r in res if isinstance(r, dict))
    original = "\n\n".join(f"[{r.get('page', '')}]\n{r.get('original', '')}" for r in res if isinstance(r, dict))
    base = dict(figures=ok, unverified=bad, pages=len(picked), total_pages=total, text=english, original=original)
    if not readable_english(english):
        return dict(base, status="failed", reason="the model's English was too short or not readable")
    if bad:
        return dict(base, status="failed", reason=f"{len(bad)} figure(s) without a verifiable quote: " + "; ".join(f"{b['field']} {b['value']}" for b in bad[:3]))
    return dict(base, status="read", reason="")


def apply_read(st, k, L, rd, today):
    """Put a verified read into the lead: notice text, how, a fresh Python eligibility, a fresh grade (old critic, new evaluation). Returns the new record."""
    how0 = str(L.get("notice_how") or "")
    prior = notice_doc.full_text(L) if (how0 and ("GARBLED" not in how0 or "garbled part" in how0) and not L.get("notice_wrapper_only")) else ""      # round 10: text another part already gave is kept, the image read is added to it
    full = (prior + "\n\n=== AI IMAGE READ ===\n" if prior else "") + rd["text"] + ("\n\n=== ORIGINAL TRANSCRIPTION ===\n" + rd["original"] if rd.get("original") else "")
    el = eligibility.evaluate((prior + "\n" if prior else "") + rd["text"], title=L.get("title") or "")
    new = dict(L, notice_text=full[:notice_doc.KEEP_CHARS], notice_how="gemini-vision (OCR was garbled; AI image read, %d of %d pages, figures quote-checked)" % (rd["pages"], rd["total_pages"]),
               notice_error="", notice_path=notice_doc.store_full(L.get("id"), full), elig=el, eligibility=el["status"], notice_scans_unread=0, notice_wrapper_only=False)
    nf = eligibility.notice_facts(rd["text"], L.get("closing"))
    new["query_deadline"], new["submit_email"], new["reserves_right"] = nf["query_deadline"], nf["submit_email"], nf["reserves_right"]
    rec = rules.grade(new, L.get("critic"), today) or new
    rec.update({kk: L[kk] for kk in ("not_ches_work", "dismissed", "merged_from", "procuring_entity", "ubn", "open_how", "first_seen", "first_alert") if kk in L})
    has_terms = bool(el.get("total")) or any(f["field"] in ("turnover", "experience_years", "bidder_type") for f in rd["figures"])
    rec["vision"] = dict(status="read" if has_terms else "read_no_eligibility", on=today.isoformat(), pages=rd["pages"], total_pages=rd["total_pages"], figures=rd["figures"])
    st["leads"][k] = rec
    return rec


def regrade_read(st, today):
    """No model call: re-grade the leads already read by image under the CURRENT rules (stored notice text, stored verified figures). Returns [(title, old prio, new prio, old not_ches, new not_ches)]."""
    out = []
    for k, L in list(st["leads"].items()):
        v = L.get("vision") or {}
        if v.get("status") not in ("read", "read_no_eligibility"):
            continue
        rec = rules.grade(dict(L), L.get("critic"), today) or dict(L)
        rec.update({kk: L[kk] for kk in ("dismissed", "merged_from", "procuring_entity", "ubn", "open_how", "first_seen", "first_alert") if kk in L})
        el = rec.get("elig") or {}
        has_terms = bool(el.get("total")) or any(f.get("field") in ("turnover", "experience_years", "bidder_type") for f in v.get("figures") or [])
        rec["vision"] = dict(v, status="read" if has_terms else "read_no_eligibility")
        out.append(((L.get("what") or L.get("title") or "")[:80], L.get("prio"), rec.get("prio"), L.get("not_ches_work") or "", rec.get("not_ches_work") or ""))
        st["leads"][k] = rec
    return out


def candidates(st, today):
    """Open leads that would sit in Check the notice first (or Apply) AND whose normal read was garbled, soonest closing first."""
    op = [r for r in st["leads"].values() if not r.get("dismissed") and not r.get("foreign") and (rules.days_left(r.get("closing"), today) is not None) and rules.days_left(r.get("closing"), today) >= 0]
    sec = report_v3.sections(dict(date=today, open_leads=op, now=dt.datetime.now()))
    return [L for L in sec["check"] + sec["apply"] if (L.get("vision") or {}).get("status") not in ("read", "read_no_eligibility") and (is_garbled(L) or (L.get("notice_scans_unread") or 0) > 0) and not L.get("not_ches_work")], sec      # round 10 item 3: any scan the text tools could not read


def section_of(L, sec):
    k = rules.lead_key(L)
    for name in ("apply", "check", "today", "new", "stretch"):
        if any(rules.lead_key(x) == k for x in sec.get(name, [])):
            return {"apply": "Apply this week", "check": "Check the notice first", "today": "Closing today", "new": "New, worth a look", "stretch": "Stretch"}[name]
    return "not in the report"


def run(st, today, log=print, call=None, getter=None, doc_urls=None, dry=False, only=None, ocr=None):
    """-> list of result dicts (one per candidate): title, old_section, new_section, status, reason, figures, pages. Mutates st when not dry."""
    cands, sec_old = candidates(st, today)
    cnt = load_count(today)
    rows = []
    for L in cands:
        title = (L.get("what") or L.get("title") or "")[:90]
        if only and not any(w.lower() in title.lower() for w in only):
            continue
        k = next((kk for kk, v in st["leads"].items() if rules.lead_key(v) == rules.lead_key(L)), None)
        if k is None:
            continue
        prev = L.get("vision") or {}
        if prev.get("status") in ("failed", "none") and (today - dt.date.fromisoformat(prev.get("on", "2000-01-01"))).days < 3:
            rows.append(dict(title=title, old=section_of(L, sec_old), new=section_of(L, sec_old), status="not retried", reason=f"tried {prev.get('on')}: {prev.get('reason', '')}", figures=[], pages=0))
            continue
        if cnt["read"] >= C.VISION_DAILY_CAP:
            cnt["skipped"].append(title)
            rows.append(dict(title=title, old=section_of(L, sec_old), new=section_of(L, sec_old), status="skipped (daily cap)", reason=f"over the cap of {C.VISION_DAILY_CAP} notices a day", figures=[], pages=0))
            continue
        urls = (doc_urls or doc_urls_for)(L) if callable(doc_urls) or doc_urls is None else doc_urls
        if dry:
            rows.append(dict(title=title, old=section_of(L, sec_old), new="(dry run)", status="dry", reason=f"{len(urls)} document link(s)", figures=[], pages=0))
            continue
        rd = read_lead(L, today, urls, call=call, log=log, getter=getter, ocr=ocr)
        if rd["status"] == "none":
            cnt["not_applicable"] += 1
        else:
            cnt["read"] += 1                                       # a failed read still spent the call
        if rd["status"] == "read":
            rec = apply_read(st, k, L, rd, today)
            if rec["vision"]["status"] == "read_no_eligibility":
                rd = dict(rd, status="read, no eligibility terms", reason="the scan is only an advertisement; no eligibility clause or figure to check")
        else:
            st["leads"][k] = dict(L, vision=dict(status=rd["status"], on=today.isoformat(), reason=rd["reason"], pages=rd["pages"], total_pages=rd["total_pages"]))
        rows.append(dict(title=title, old=section_of(L, sec_old), status=rd["status"], reason=rd["reason"], figures=rd["figures"], pages=rd["pages"], total_pages=rd["total_pages"], unverified=rd.get("unverified", [])))
    if not dry:
        save_count(today, cnt)
        _, sec_new = candidates(st, today)
        for r in rows:
            if "new" not in r:
                lead = next((v for v in st["leads"].values() if (v.get("what") or v.get("title") or "")[:90] == r["title"]), None)
                r["new"] = section_of(lead, sec_new) if lead else "?"
    return rows, cnt


def summary_for_health(cnt):
    return dict(read=cnt.get("read", 0), cap=C.VISION_DAILY_CAP, skipped=cnt.get("skipped", []), not_applicable=cnt.get("not_applicable", 0))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*", help="words that must appear in the lead title")
    a = ap.parse_args(argv)
    from . import run as runmod
    today = dt.date.today()
    if not runmod.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if not a.dry_run:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-round9-vision.json"))
        rows, cnt = run(st, today, dry=a.dry_run, only=a.only)
        for r in rows:
            print(f"[{r['status']}] {r['title']}\n   {r['old']} -> {r['new']}  | pages {r.get('pages', 0)} of {r.get('total_pages', 0)}  | {r['reason']}")
            for f in r.get("figures") or []:
                print(f"     figure {f['field']}: {f['value']}  | quoted: “{f['quote'][:200]}”")
        if not a.dry_run:
            S.save(st)
        print(f"read {cnt['read']} of cap {C.VISION_DAILY_CAP}; skipped over cap {len(cnt['skipped'])}; no scanned document {cnt['not_applicable']}")
    finally:
        runmod.release_lock()
    return 0


if __name__ == "__main__":
    sys.exit(main())
