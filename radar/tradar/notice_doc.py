"""Read the issuer's actual notice (the PDF attached on the aggregator page) before a lead is graded.
16 Nov 2026: two leads were graded 'fit' from the aggregator title alone. The J&K one was a CA-firm audit EOI whose first sentence (NACP funding boilerplate)
became the title; the Shimla one was an industrial-scheme empanelment where IEC is one item. Both PDFs were scanned newspaper ads, so pdftotext gets
nothing: fall back to macOS Vision OCR (tools/vision_ocr, built-in framework, no install).
Every step has a hard timeout. Returns dict(text, how, error); text is '' when the notice could not be read (the lead is then flagged, never trusted)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from html import unescape

from . import config as C

OCR_BIN = os.path.join(C.ROOT, "tools", "ocr_cmd.py")   # macOS Vision, or tesseract; prints nothing when neither exists (the AI image reader is the fallback)
MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 200                                   # round 2 (audit 31): pdftotext reads the whole document (was 4 pages)
OCR_PAGES = 12                                    # a scanned PDF is OCR-read up to this many pages (OCR is slow)
MAX_DOCS = 6                                      # every linked document up to this many is read and joined (was: first readable of 2)
KEEP_CHARS = 5000

BOILERPLATE = re.compile(r"(?i)(has received|have received|has applied for|intends to apply)[^.]{0,200}(funds?|financing|loan|credit|proceeds)"
                         r"|apply a part of the proceeds|invites? sealed bids from eligible")


def is_boilerplate(text):
    """True when the text is the generic procurement preamble ('X has received funds ... intends to apply a part of the proceeds'): it names a programme, not the work."""
    return bool(BOILERPLATE.search(text or ""))


def _run(cmd, timeout):
    if cmd and str(cmd[0]).endswith(".py"):               # tools/ocr_cmd.py runs on every OS through the same Python
        cmd = [sys.executable] + list(cmd)
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return ""


def safe_url(url):
    """Round 5 (25 Nov, UPSACS 'Pub-GeM-Bidding-4983406 (Training ICTC).pdf'): board links carry spaces and brackets; urllib raised InvalidURL and the notice was never read.
    Percent-encode only the characters a URL can't carry; an already-encoded %XX is left alone."""
    return urllib.parse.quote(url, safe=":/?&=%#@+,;~!$'*()[]")


LOCAL_SCHEME = "sppp-local:"


def _local_copy(url, path):
    """Round 8 item 1: a bid's detail page and PDFs were saved by fetch_sppp under data/sppp_docs/. Only files inside that folder are ever copied (no other local path)."""
    import shutil
    root = os.path.realpath(os.path.join(C.DATA, "sppp_docs"))
    src = os.path.realpath(url[len(LOCAL_SCHEME):])
    if not src.startswith(root + os.sep) or not os.path.isfile(src):
        raise ValueError("local document outside data/sppp_docs")
    shutil.copyfile(src, path)
    with open(path, "rb") as f:
        return f.read(11)


def _download(url, path, timeout=40):
    if url.startswith(LOCAL_SCHEME):
        return _local_copy(url, path)
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):          # round 2 (audit 37): never file:// or other local schemes
        raise ValueError("only http/https documents are read")
    req = urllib.request.Request(safe_url(url), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("file over 15 MB")
    with open(path, "wb") as f:
        f.write(data)
    return data[:5]


def legacy_font_text(t):
    """Round 10 item 3: '' when the text layer is real text; else why not. Two cases, measured on the stored notices (3 Dec 2026):
    (a) mostly Devanagari letters but with mis-mapped vowel signs (vocab_mine.is_legacy_hindi); (b) a long text with almost no real words and little Devanagari (a Kruti Dev layer reads as Latin junk).
    A bilingual notice whose ENGLISH is readable (the GeM bid: 16% Hindi labels with dropped vowel signs, 3,000 words) is never flagged: it has plenty of real words."""
    from .vocab_mine import DEV, is_legacy_hindi
    toks = [x for x in re.split(r"[\s,;:|()\[\]]+", t or "") if x]
    if len(toks) < 30:
        return ""
    dev_share = sum(1 for x in toks if DEV.search(x)) / len(toks)
    if dev_share >= 0.4:
        return "mis-mapped Devanagari vowel signs" if is_legacy_hindi(t) else ""
    q = ocr_quality(t)
    if len(t) >= 1500 and q["real"] < 15:
        return f"only {q['real']} real words in {len(t)} characters"
    return ""


READER_VERSION = 2                                # round 10: leads read by an older reader (no zip / html / mixed-pdf handling) are read once more while they sit in Apply / Check
MIXED_BLANK_SHARE = 0.25                          # a pdf whose text layer is missing on this share of its pages (or more) is a mixed scan


def blank_pages(t):
    """Page numbers (1-based) of a pdftotext result whose text layer is empty (under 30 characters), when that is a mixed scan: at least one blank page and MIXED_BLANK_SHARE of all pages.
    pdftotext puts a form feed after every page, so the pages are found without a second tool call. [] for a normal text pdf."""
    pages = (t or "").split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    blank = [i + 1 for i, p in enumerate(pages) if len(re.sub(r"\s+", "", p)) < 30]
    return blank if blank and len(blank) / max(1, len(pages)) >= MIXED_BLANK_SHARE else []


def _mixed_pdf(pdf, d, t, blank):
    """The text layer of a mixed pdf plus local OCR of its text-less pages (at most OCR_PAGES of them). Blank illustration pages read nothing and change nothing; garbled OCR is named
    'ocr garbled part' (the lead stays readable on its text layer and the AI image reader may take the scanned pages)."""
    out = []
    for pg in blank[:OCR_PAGES]:
        base = os.path.join(d, f"m{pg}")
        _run(["pdftoppm", "-r", "200", "-png", "-f", str(pg), "-l", str(pg), "-singlefile", pdf, base], 90)
        if os.path.exists(base + ".png"):
            out.append(_run([OCR_BIN, base + ".png"], 60))
    ocr = "\n".join(out)
    if len(re.sub(r"\s+", "", ocr)) < 100:
        return t, "pdftotext"
    q = ocr_quality(ocr, len(out))
    joined = t.replace("\f", "\n") + "\n\n=== SCANNED PAGES (OCR) ===\n" + ocr
    if q["garbage"]:
        return joined, f"pdftotext + ocr garbled part ({q['reason']}; vision fallback off): open the scan"
    return joined, f"pdftotext + ocr of {len(out)} scanned page{'s' if len(out) != 1 else ''}"


def _pdf_text(pdf, d):
    t = _run(["pdftotext", "-l", str(MAX_PAGES), "-layout", pdf, "-"], 60)
    if len(re.sub(r"\s+", "", t)) >= 200:
        why = legacy_font_text(t)
        if why:                                         # round 10 item 3: a legacy-font (Kruti Dev style) text layer reads as symbols: treat it as a garbled scan for the AI image reader
            return t, f"ocr GARBLED (legacy-font text layer: {why}; vision fallback off): open the scan"
        blank = blank_pages(t)
        if blank and os.path.exists(OCR_BIN):           # round 10: a MIXED pdf (RPL Punjab: 16 pages, the notice body is scanned, only the annexure tables have a text layer): OCR the pages with no text
            return _mixed_pdf(pdf, d, t, blank)
        return t, "pdftotext"
    if not os.path.exists(OCR_BIN):
        return "", "scanned PDF, OCR helper missing"
    _run(["pdftoppm", "-r", "200", "-png", "-f", "1", "-l", str(OCR_PAGES), pdf, os.path.join(d, "p")], 180)
    out = []
    for f in sorted(x for x in os.listdir(d) if x.startswith("p") and x.endswith(".png")):
        out.append(_run([OCR_BIN, os.path.join(d, f)], 60))
    t = "\n".join(out)
    q = ocr_quality(t, len(out))
    if q["garbage"]:                                    # round 2 (step F): Apple Vision turns Hindi / Marathi scans into Latin junk
        pngs = sorted(os.path.join(d, x) for x in os.listdir(d) if x.startswith("p") and x.endswith(".png"))
        vt = vision_read(pngs) if C.OCR_VISION_FALLBACK else ""
        if vt and not ocr_quality(vt, len(pngs))["garbage"]:
            return vt, "gemini-vision (OCR was garbled: " + q["reason"] + ")"
        return t, "ocr GARBLED (" + q["reason"] + "; " + ("vision read failed" if C.OCR_VISION_FALLBACK else "vision fallback off") + "): open the scan"
    return (t, "ocr") if len(re.sub(r"\s+", "", t)) >= 100 else ("", "scanned PDF, OCR read nothing")


_WORDS = None


def _words():
    global _WORDS
    if _WORDS is None:
        _WORDS = set()
        # The list shipped in config/ comes first so every operating system judges a scan the same way
        # (Linux has no /usr/share/dict/words unless the `wamerican` package is installed).
        for path in (os.path.join(C.CONFIG, "english_words.txt"), "/usr/share/dict/words"):
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    _WORDS = {w.strip().lower() for w in f if len(w.strip()) >= 4}
                break
            except OSError:
                continue
    return _WORDS


def ocr_quality(text, pages=1):
    """Round 2 (step F): is OCR text garbage? Measured on the 14 stored OCR notices (20 Nov): readable English scans have 40+ real words
    (4+ letters, in the system dictionary) and 45+ per 1,000 characters; Hindi/Marathi scans read by Apple Vision have under 30 real words and
    stray Cyrillic/Greek letters. garbage = real < 40*pages**0 (min 40) or 3+ Cyrillic/Greek letters or under 30 real words per 1,000 characters."""
    t = text or ""
    toks = [x.lower() for x in re.findall(r"[A-Za-z]{4,}", t)]
    real = sum(1 for x in toks if x in _words()) if _words() else len(toks)
    cyr = len(re.findall(r"[\u0370-\u03FF\u0400-\u04FF]", t))
    per1k = 1000 * real / max(1, len(t))
    why = []
    if real < 40:
        why.append(f"only {real} real words")
    if cyr >= 3 and per1k < 45:                       # round 3: stray Cyrillic in an otherwise readable scan (Firozabad ATC: 5 letters, readable) is not garbage
        why.append(f"{cyr} Cyrillic/Greek letters")
    if per1k < 30 and real >= 40:
        why.append(f"{per1k:.0f} real words per 1,000 characters")
    return dict(garbage=bool(why), reason=", ".join(why) or "readable", real=real, cyrillic=cyr, per1k=round(per1k, 1))


def vision_read(pngs, call=None):
    """Round 2 (step F): send scan page images to Gemini (agy, same free quota) to transcribe. NOT VERIFIED that agy reads images through
    --add-dir; switched off (C.OCR_VISION_FALLBACK) until the operator approves a live test. Returns '' on any failure (the lead is then tagged GARBLED)."""
    from . import gemini
    if not pngs:
        return ""
    d = os.path.dirname(pngs[0])
    prompt = ("Read the scanned notice page images in this folder: " + ", ".join(os.path.basename(p) for p in pngs[:12]) + ". They are Indian government "
              "tender notices, often in Hindi or Marathi. Transcribe ALL visible text word for word in the original script, then give a faithful English translation. "
              "Never summarise, never invent; write [illegible] for unreadable parts. "
              'OUTPUT: ONE JSON object, no markdown: {"results":[{"page":"p-1.png","original":"...full text...","english":"...full translation..."}]}')
    try:
        res = (call or gemini.call_with_dir)(prompt, "results", d)
    except Exception:  # noqa: BLE001
        return ""
    out = []
    for x in res or []:
        if isinstance(x, dict):
            out.append(f"[{x.get('page', '')}]\n{x.get('original', '')}\nENGLISH: {x.get('english', '')}")
    return "\n\n".join(out)


DOCS_DIR = os.path.join(C.DATA, "docs")
DOC_EXT = (".docx", ".pdf", ".doc", ".zip", ".rtf")      # round 10: a board RFP page may attach any of these (the reader decides by the first bytes)
SKIP_NAME = ("ads_plans", "display_ad_tariff", "privacy", "terms", "brochure_ngobox", "logo")


def _docx_text(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    xml = re.sub(r"</w:tc>", " | ", xml)
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", " ", xml)
    return unescape(re.sub(r"<[^>]+>", "", xml))


def _clean(t):
    t = re.sub(r"[ \t\xa0]+", " ", t or "")
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def store_full(lead_id, text):
    """20 Nov (C24): keep the FULL notice text per lead; the critic gets an excerpt, eligibility reads everything."""
    if not lead_id or not text:
        return ""
    os.makedirs(DOCS_DIR, exist_ok=True)
    p = os.path.join(DOCS_DIR, re.sub(r"[^A-Za-z0-9_.-]+", "_", str(lead_id))[:120] + ".txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


# ----------------------------------------------------------------------------------------------------------------------------------
# Round 10 item 1 (3 Dec 2026): read every file type, decided by the FIRST BYTES (never the file name, which aggregators get wrong).
# A tenderfiles.com bid carries an .html summary + an old .xls + two scanned PDFs; a Jharkhand bid is one .zip of two PDFs. The old code said
# "neither PDF nor DOCX" (html, xls) or "docx unreadable" (zip) and the lead was never read. Nothing is ever executed: only parsed or converted.
# ----------------------------------------------------------------------------------------------------------------------------------
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MAX_ZIP_FILES = 20                                # files read out of one archive
MAX_ZIP_BYTES = 40 * 1024 * 1024                  # uncompressed bytes read out of one archive
MAX_ZIP_DEPTH = 1                                 # a zip inside a zip is read; a zip inside that is skipped
SPREADSHEET_SKIP = "spreadsheet (bidder price sheet), not needed for eligibility"
WRAPPER_KINDS = ("html", "xlsx")                  # parts that never make a notice 'read' on their own (issuer/NIB/contacts, or price cells)
IMAGE_KINDS = ("jpeg", "png", "tiff", "gif", "bmp")
SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


def _u16(s):
    return s.encode("utf-16-le")


def sniff(path, name=""):
    """-> kind: sppp | pdf | docx | xlsx | pptx | zip | doc | xls | ppt | ole | rtf | html | jpeg | png | tiff | gif | bmp | rar | 7z | gzip | unknown.
    Decided by the first bytes (and, for a zip, the member names; for an old Office file, its stream names). `name` is only a last tiebreak for an unrecognised OLE file."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return "unknown"
    if head[:11] == b"SPPP-DETAIL":
        return "sppp"
    if head[:4] == b"%PDF":
        return "pdf"
    if head[:2] == b"PK":
        try:
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
        except Exception:  # noqa: BLE001
            return "zip-bad"
        if "word/document.xml" in names:
            return "docx"
        if any(n.startswith("xl/") for n in names):
            return "xlsx"
        if any(n.startswith("ppt/") for n in names):
            return "pptx"
        return "zip"
    if head[:8] == OLE_MAGIC:
        try:
            with open(path, "rb") as fh:
                data = fh.read(MAX_BYTES)
        except OSError:
            data = head
        if _u16("WordDocument") in data:
            return "doc"
        if _u16("Workbook") in data or _u16("Book") in data:
            return "xls"
        if _u16("PowerPoint Document") in data:
            return "ppt"
        n = (name or "").lower()
        return "doc" if n.endswith(".doc") else "xls" if n.endswith(".xls") else "ppt" if n.endswith(".ppt") else "ole"
    if head[:5] == b"{\\rtf":
        return "rtf"
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:2] == b"BM" and len(head) > 14:
        return "bmp"
    if head[:4] == b"Rar!":
        return "rar"
    if head[:6] == b"7z\xbc\xaf\x27\x1c":
        return "7z"
    if head[:2] == b"\x1f\x8b":
        return "gzip"
    lead = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if lead.startswith(b"<") and re.search(rb"<(!doctype|html|head|body|style|div|table|p|span|meta|title|script)\b", lead):
        return "html"
    return "unknown"


def _sheet_text(path):
    """XLSX: every shared string and inline string, joined by spaces (the cell text, the same way DOCX text is read). Never evaluates a formula or macro."""
    out = []
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n == "xl/sharedStrings.xml" or re.match(r"xl/worksheets/sheet\d+\.xml$", n):
                xml = z.read(n).decode("utf-8", errors="ignore")
                out += [unescape(m) for m in re.findall(r"<t[^>]*>([^<]*)</t>", xml)]
    return " ".join(x.strip() for x in out if x.strip())


def _textutil(path, ext, d):
    """macOS textutil (built in) converts .doc / .rtf to plain text. Hard timeout; '' when it fails."""
    src = os.path.join(d, "conv." + ext)
    try:
        import shutil
        shutil.copyfile(path, src)
    except OSError:
        return ""
    if shutil.which("textutil"):
        return _run(["textutil", "-convert", "txt", "-stdout", src], 60)
    exe = shutil.which("soffice") or shutil.which("libreoffice")          # Linux / Windows: LibreOffice if it is installed
    if exe:
        _run([exe, "--headless", "--convert-to", "txt:Text", "--outdir", d, src], 120)
        try:
            return open(os.path.join(d, "conv.txt"), encoding="utf-8", errors="ignore").read()
        except OSError:
            return ""
    return ""


def _part(kind, text="", how="", err="", sha="", local="", skip="", scan=False, name=""):
    return dict(kind=kind, text=text, how=how, err=err, sha=sha, local=local, skip=skip, scan=scan, name=name)


def _image_part(f, kind, sha, d, name=""):
    """An image file (JPEG/PNG/...): local OCR, garbled check. A garbled or empty OCR makes it a scan the AI image reader may take."""
    if not os.path.exists(OCR_BIN):
        return _part(kind, how="", err=f"{kind} image, OCR helper missing", sha=sha, local=f, scan=True, name=name)
    t = _run([OCR_BIN, f], 60)
    q = ocr_quality(t, 1)
    if len(re.sub(r"\s+", "", t)) < 100:
        return _part(kind, err=f"{kind} image, OCR read nothing", sha=sha, local=f, scan=True, name=name)
    if q["garbage"]:
        return _part(kind, text=t, how=f"ocr GARBLED ({q['reason']}): open the scan", sha=sha, local=f, scan=True, name=name)
    return _part(kind, text=t, how="image ocr", sha=sha, local=f, scan=True, name=name)


def _read_file(f, d, name="", depth=0, state=None):
    """Read one file already on disk. Returns a list of parts (a zip gives one part per member read). Never raises."""
    import hashlib
    state = state if state is not None else dict(files=0, bytes=0)
    with open(f, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    kind = sniff(f, name)
    if kind == "sppp":                                # the portal's own bid detail page (entity, NIB, amount, dates), saved as text
        with open(f, encoding="utf-8", errors="replace") as fh:
            return [_part("sppp", fh.read()[11:], "sppp bid detail page", sha=sha, local=f, name=name)]
    if kind == "pdf":
        sub = os.path.join(d, sha[:10])
        os.makedirs(sub, exist_ok=True)
        t, how = _pdf_text(f, sub)
        scan = how != "pdftotext"                        # any OCR involvement: a scan (counted as unread when the OCR was garbled or empty)
        return [_part("pdf", t, how, sha=sha, local=f, scan=scan, name=name)]
    if kind == "docx":
        try:
            return [_part("docx", _docx_text(f), "docx", sha=sha, local=f, name=name)]
        except Exception as e:  # noqa: BLE001
            return [_part("docx", how=f"docx unreadable ({e.__class__.__name__})", sha=sha, local=f, name=name)]
    if kind == "xlsx":
        try:
            t = _sheet_text(f)
        except Exception as e:  # noqa: BLE001
            return [_part("xlsx", skip=SPREADSHEET_SKIP + f" (unreadable: {e.__class__.__name__})", sha=sha, local=f, name=name)]
        return [_part("xlsx", t[:KEEP_CHARS], "xlsx cell text", sha=sha, local=f, name=name)] if len(re.sub(r"\s+", "", t)) >= 100 else [_part("xlsx", skip=SPREADSHEET_SKIP, sha=sha, local=f, name=name)]
    if kind in ("xls",):
        return [_part("xls", skip=SPREADSHEET_SKIP, sha=sha, local=f, name=name)]
    if kind in ("doc", "rtf", "ole"):
        t = _textutil(f, "rtf" if kind == "rtf" else "doc", d)
        if len(re.sub(r"\s+", "", t)) >= 20:
            return [_part(kind, t, f"{kind} via textutil", sha=sha, local=f, name=name)]
        return [_part(kind, err=f"old Office file ({kind}) gave no text via textutil", sha=sha, local=f, name=name)]
    if kind == "html":
        from .fetch_pages import to_text
        with open(f, "rb") as fh:
            raw = fh.read(MAX_BYTES)
        t = _clean(to_text(raw.decode("utf-8-sig", errors="replace"), ""))
        return [_part("html", t, "html page", sha=sha, local=f, name=name)] if len(t) >= 80 else [_part("html", skip="html page with no readable text", sha=sha, local=f, name=name)]
    if kind in IMAGE_KINDS:
        return [_image_part(f, kind, sha, d, name)]
    if kind == "zip":
        return _zip_parts(f, d, depth, state, name)
    if kind in ("zip-bad",):
        return [_part(kind, err="zip archive could not be opened", sha=sha, local=f, name=name)]
    if kind == "rar":                                                     # round 11 item 4: read like a zip (same caps), through macOS bsdtar; nothing is executed
        return _zip_parts(f, d, depth, state, name)
    if kind in ("7z", "gzip", "pptx", "ppt"):
        label = {"7z": "7z archive", "gzip": "gzip file", "pptx": "PowerPoint presentation", "ppt": "PowerPoint presentation"}[kind]
        return [_part(kind, skip=f"{label} (not read)", sha=sha, local=f, name=name)]
    return [_part("unknown", err=f"unrecognised file type (starts with {open(f, 'rb').read(4).hex()})", sha=sha, local=f, name=name)]


def _unzip_members(f, d, depth, state):
    """Unzip into a fresh folder under d. -> (members [(path, original member name)], notes [(kind, text)] where kind is 'skip' or 'err').
    Caps: MAX_ZIP_FILES files and MAX_ZIP_BYTES uncompressed in total (shared by nested archives); a member's name never chooses a path (a generated name is used, so '../x' and absolute
    paths cannot escape the folder); a zip beyond MAX_ZIP_DEPTH levels is skipped. Nothing inside is ever executed."""
    members, notes = [], []
    if depth > MAX_ZIP_DEPTH:
        return members, [("skip", "nested zip past one level (not read)")]
    sub = os.path.join(d, "z%d_%d" % (depth, abs(hash(f)) % 10**6))
    os.makedirs(sub, exist_ok=True)
    if sniff(f) == "rar":
        return _rar_members(f, sub, state)
    try:
        with zipfile.ZipFile(f) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            for k, info in enumerate(infos):
                if state["files"] >= MAX_ZIP_FILES:
                    notes.append(("skip", f"archive limit: only the first {MAX_ZIP_FILES} files are read ({len(infos) - k} more not read)"))
                    break
                if state["bytes"] + info.file_size > MAX_ZIP_BYTES:
                    notes.append(("skip", f"archive limit: {MAX_ZIP_BYTES // (1024 * 1024)} MB of contents reached ({os.path.basename(info.filename)[:40]} and later files not read)"))
                    break
                with z.open(info) as zf:
                    data = zf.read(MAX_ZIP_BYTES - state["bytes"] + 1)
                if state["bytes"] + len(data) > MAX_ZIP_BYTES:
                    notes.append(("skip", f"archive limit: {MAX_ZIP_BYTES // (1024 * 1024)} MB of contents reached"))
                    break
                state["files"] += 1
                state["bytes"] += len(data)
                base = SAFE_NAME.sub("_", os.path.basename(info.filename.replace("\\", "/")))[:60] or "file"
                dest = os.path.join(sub, f"m{k}_{base}")
                with open(dest, "wb") as fh:
                    fh.write(data)
                members.append((dest, os.path.basename(info.filename.replace("\\", "/"))))
    except Exception as e:  # noqa: BLE001
        notes.append(("err", f"zip archive could not be read ({e.__class__.__name__})"))
    return members, notes


RAR_TOOL = "bsdtar"                               # macOS libarchive (reads RAR and RAR5); no pip package, nothing is installed


def _bsdtar(args, cap, timeout=60):
    """Run bsdtar with a list of arguments (never a shell). -> up to cap+1 bytes of stdout, or None when the tool is missing. Killed after `timeout` seconds or once cap+1 bytes were read."""
    import subprocess
    import threading
    try:
        p = subprocess.Popen([RAR_TOOL] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    try:
        data = p.stdout.read(cap + 1)
    finally:
        timer.cancel()
        if p.poll() is None:
            p.kill()
        p.stdout.close()
        p.wait()
    return data


def _rar_members(f, sub, state):
    """RAR twin of the zip reader (round 11 item 4). Same caps (MAX_ZIP_FILES files, MAX_ZIP_BYTES in total, shared with nested archives); a member's name never chooses a path (each file is
    streamed out of bsdtar to stdout and written under a generated name, so '../x' and absolute paths cannot escape the folder); nothing inside is executed. -> (members, notes)."""
    members, notes = [], []
    listing = _bsdtar(["-tf", f], 1_000_000)
    if listing is None:
        return members, [("skip", "RAR archive (the macOS tool bsdtar is not available; not read)")]
    names = [n for n in listing.decode("utf-8", errors="replace").split("\n") if n and not n.endswith("/") and "\r" not in n]
    if not names:
        return members, [("err", "RAR archive could not be opened or is empty (encrypted, damaged or an unsupported variant)")]
    for k, nm in enumerate(names):
        if state["files"] >= MAX_ZIP_FILES:
            notes.append(("skip", f"archive limit: only the first {MAX_ZIP_FILES} files are read ({len(names) - k} more not read)"))
            break
        room = MAX_ZIP_BYTES - state["bytes"]
        esc = re.sub(r"([\\*?\[\]])", r"\\\1", nm)                  # bsdtar reads member names as glob patterns: match this exact name only
        data = _bsdtar(["-xOf", f, "--", esc], room)
        if data is None:
            break
        if len(data) > room:
            notes.append(("skip", f"archive limit: {MAX_ZIP_BYTES // (1024 * 1024)} MB of contents reached ({os.path.basename(nm)[:40]} and later files not read)"))
            break
        if not data:
            notes.append(("err", f"RAR member {os.path.basename(nm)[:40]} could not be read (encrypted or damaged)"))
            continue
        state["files"] += 1
        state["bytes"] += len(data)
        base = SAFE_NAME.sub("_", os.path.basename(nm.replace("\\", "/")))[:60] or "file"
        dest = os.path.join(sub, f"m{k}_{base}")
        with open(dest, "wb") as fh:
            fh.write(data)
        members.append((dest, os.path.basename(nm.replace("\\", "/"))))
    return members, notes


def _zip_parts(f, d, depth, state, name=""):
    members, notes = _unzip_members(f, d, depth, state)
    out = []
    for dest, mname in members:
        for p in _read_file(dest, d, name=mname, depth=depth + 1, state=state):
            p["how"] = (("rar: " if sniff(f) == "rar" else "zip: ") + p["how"]) if p.get("how") else p.get("how", "")
            p["name"] = p.get("name") or mname
            out.append(p)
    for kind, msg in notes:
        out.append(_part("zip", skip=msg, local=f, name=name) if kind == "skip" else _part("zip", err=msg, local=f, name=name))
    return out


def flatten_files(f, d, name="", depth=0, state=None):
    """Round 10 item 3: every real file inside f (a zip is opened, nested once). -> [(path, kind, member name)]. Used by the AI image reader to find scans without reading text."""
    state = state if state is not None else dict(files=0, bytes=0)
    kind = sniff(f, name)
    if kind not in ("zip", "rar"):
        return [(f, kind, name)]
    out = []
    members, _ = _unzip_members(f, d, depth, state)
    for dest, mname in members:
        out += flatten_files(dest, d, mname, depth + 1, state)
    return out


def _read_parts(u, d, getter=None):
    """Download one URL into folder d, read it as whatever it is. Returns a list of parts (or one part carrying the download error)."""
    f = os.path.join(d, f"n{abs(hash(u)) % 10**8}.bin")
    try:
        (getter or _download)(u, f)
    except Exception as e:  # noqa: BLE001
        return [_part("error", err=f"download failed ({e.__class__.__name__})")]
    name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(u).path)) if "://" in u else os.path.basename(u)
    try:
        return _read_file(f, d, name=name)
    except Exception as e:  # noqa: BLE001
        return [_part("error", err=f"file could not be read ({e.__class__.__name__})")]


def _read_one(u, d, getter=None):
    """Kept for callers that want one answer: (text, how, error, sha256, local_path). A zip/multi-part file is joined; the error stays only when nothing was readable."""
    parts = _read_parts(u, d, getter)
    texts = [p["text"] for p in parts if p["text"]]
    if texts:
        return "\n\n".join(texts), " + ".join(dict.fromkeys(p["how"] for p in parts if p["text"] and p["how"])), "", parts[0]["sha"], parts[0]["local"]
    errs = [p["err"] or p["skip"] or p["how"] for p in parts if p["err"] or p["skip"] or p["how"]]
    return "", (parts[0]["how"] if parts else ""), "; ".join(dict.fromkeys(errs)), parts[0]["sha"] if parts else "", parts[0]["local"] if parts else ""


def read_notice(doc_urls, lead_id=None, getter=None, link_lister=None):
    """Reads every linked file whatever it is (PDF with OCR fallback, DOCX, old DOC/RTF, XLSX, HTML summary, images, ZIP of any of these). Returns dict(text <= KEEP_CHARS, full, how, error, path, gem,
    scans_unread, skipped, kinds, wrapper_only).
    Round 3 (23 Nov, Firozabad): identical files are read once (sha256 dedupe); a GeM bid PDF's table fields are parsed into plain sentences, and every buyer document / ATC it links is read too.
    A garbled part does not make the whole notice 'unread' when another part is readable.
    Round 10 (3 Dec): a notice is READ when ANY part gives real text. A skipped spreadsheet, an old .xls price sheet or an HTML summary never condemns it (skips are listed in `skipped`, not in `error`).
    `wrapper_only` is True when the only text came from HTML / spreadsheet parts (issuer, NIB, dates, prices): the lead is then NOT treated as read, so it can never be 'Apply this week' on that."""
    from . import gem
    if not doc_urls:
        return dict(text="", full="", how="", error="no document linked on the aggregator page", path="", scans_unread=0, skipped=[], kinds=[], wrapper_only=False)
    errs, parts, hows, seen, gem_fields, skipped, kinds, text_kinds = [], [], [], set(), {}, [], [], []
    scans_unread = 0
    queue = list(doc_urls[:MAX_DOCS])
    extra_budget = gem.MAX_ATTACHMENTS
    with tempfile.TemporaryDirectory() as d:
        while queue:
            u = queue.pop(0)
            for p in _read_parts(u, d, getter):
                t, how, err, sha, local = p["text"], p["how"], p["err"], p["sha"], p["local"]
                if p["kind"] and p["kind"] != "error":
                    kinds.append(p["kind"])
                if p["skip"]:
                    skipped.append(p["skip"] if not p.get("name") else f"{p['name'][:50]}: {p['skip']}")
                    continue
                if err:
                    errs.append(err)
                    if p.get("scan"):
                        scans_unread += 1
                    continue
                if sha in seen:
                    continue
                seen.add(sha)
                if t and len(re.sub(r"\s+", "", t)) >= (100 if p["kind"] not in ("html", "sppp", "doc", "rtf") else 60):
                    if p["kind"] == "pdf" and gem.is_gem_bid(t) and not gem_fields:
                        gem_fields = gem.parse_bid_fields(t)
                        table = gem.bid_table_text(gem_fields)
                        if table:
                            parts.append("=== GeM BID TABLE (parsed from the bid PDF) ===\n" + table)
                        links = gem.attachment_links(local, link_lister) if local else []
                        gem_fields["attachments"] = links
                        for lk in links:
                            if extra_budget > 0 and lk not in queue and lk not in doc_urls:
                                queue.append(lk)
                                extra_budget -= 1
                    label = "=== ATC (buyer's additional terms) ===\n" if "slafds" in u and "atc_" in u else ("=== PORTAL SUMMARY PAGE ===\n" if p["kind"] == "html" else ("=== SPREADSHEET TEXT ===\n" if p["kind"] == "xlsx" else ""))
                    parts.append(label + _clean(t))
                    hows.append(how)
                    text_kinds.append(p["kind"])
                    if p.get("scan") and ("GARBLED" in how or "garbled part" in how):
                        scans_unread += 1
                    continue
                errs.append(how or "no text")
                if p.get("scan"):
                    scans_unread += 1
    wrapper_only = bool(text_kinds) and all(k in WRAPPER_KINDS for k in text_kinds)
    skipped = list(dict.fromkeys(skipped))
    if parts:
        readable = [h for h in hows if "GARBLED" not in h]
        if readable:                                      # some part read fine: name garbled parts without condemning the whole notice
            hows = [h.replace("ocr GARBLED", "ocr garbled part") for h in hows]
        full = "\n\n=== NEXT DOCUMENT ===\n".join(parts)
        if wrapper_only:
            err = "only the portal's summary page / a spreadsheet could be read; no notice document gave text" + (("; " + "; ".join(dict.fromkeys(errs))) if errs else "")
            return dict(text=full[:KEEP_CHARS], full=full, how="portal summary only", error=err, path=store_full(lead_id, full), gem=gem_fields, scans_unread=scans_unread, skipped=skipped, kinds=kinds, wrapper_only=True)
        return dict(text=full[:KEEP_CHARS], full=full, how=" + ".join(dict.fromkeys(hows)), error="; ".join(errs), path=store_full(lead_id, full), gem=gem_fields,
                    scans_unread=scans_unread, skipped=skipped, kinds=kinds, wrapper_only=False)
    return dict(text="", full="", how="", error="; ".join(dict.fromkeys(errs)) or ("; ".join(skipped) if skipped else "not read"), path="", scans_unread=scans_unread, skipped=skipped, kinds=kinds, wrapper_only=False)


def full_text(L):
    """Round 2 (audit 31/32): the full notice of a lead. State keeps a 5,000-character preview; the full text lives in data/docs/<id>.txt."""
    p = (L or {}).get("notice_path") or ""
    if p and os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                return f.read()
        except OSError:
            pass
    return (L or {}).get("notice_text") or ""


def find_doc_links(html, base_url, max_files=6):
    links = []
    for m in re.findall(r'href=["\']([^"\']+)["\']', html or "", flags=re.I):
        path = urllib.parse.urlparse(m).path.lower()
        if not path.endswith(DOC_EXT) or any(s in path for s in SKIP_NAME):
            continue
        full = urllib.parse.urljoin(base_url, unescape(m))
        if urllib.parse.urlparse(full).scheme not in ("http", "https"):      # round 2 (audit 37)
            continue
        if full not in links:
            links.append(full)
    return links[:max_files]


def read_page_notice(url, lead_id=None, getter=None):
    """20 Nov (item 1, C11): a board lead's own page (plain HTTP, hard timeout) plus any PDF/DOCX it links (NGOBOX exposes the csrbox.org docx).
    Login-gated pages (OnePurpos) give only what is public: the lead then stays 'notice not read'."""
    if not url:
        return dict(text="", full="", how="", error="no url", path="", doc_urls=[])
    if getter is None:
        from .fetch_agg import get as getter
    try:
        st, html = getter(url, 30)
    except Exception as e:  # noqa: BLE001
        return dict(text="", full="", how="", error=f"page read failed ({e.__class__.__name__})", path="", doc_urls=[])
    if st != 200 or not html:
        return dict(text="", full="", how="", error=f"page http {st}", path="", doc_urls=[])
    if str(html)[:5].startswith("%PDF") or urllib.parse.urlparse(url).path.lower().endswith((".pdf", ".docx")):
        r = read_notice([url], lead_id)                   # round 3: the lead's own link IS the document (ICMR call, MCD notice): read it, never store PDF bytes
        r["doc_urls"] = [url]
        return r
    from .fetch_pages import to_text
    page = _clean(to_text(html, url))
    links = find_doc_links(html, url)
    doc = read_notice(links, None) if links else dict(full="", how="", error="", scans_unread=0, skipped=[], kinds=[])
    full = _clean(page + ("\n\n=== ATTACHED DOCUMENT ===\n" + doc["full"] if doc.get("full") else ""))
    how = "page" + (f" + {doc['how']}" if doc.get("full") else "")
    return dict(text=full[:KEEP_CHARS], full=full, how=how, error="" if full else "empty page", path=store_full(lead_id, full), doc_urls=links,
                scans_unread=doc.get("scans_unread", 0), skipped=doc.get("skipped", []), kinds=doc.get("kinds", []), wrapper_only=False)
