"""Round 3 (23 Nov 2026, Firozabad case GEM/2026/B/8207998): GeM bid PDFs carry their eligibility in a fixed TABLE (minimum average annual
turnover with its unit, years of past experience, EMD / ePBG required, MSE relaxation, bid end date, organisation, office) and link the buyer's
own documents and ATC as PDF hyperlinks (pdftotext does not print them; `pdfinfo -url` does). Both are public plain GETs:
  https://bidplus.gem.gov.in/resources/upload_nas/<q>/bidding/biddoc/bid-<id>/<n>.pdf    (buyer documents; often the same file several times)
  https://fulfilment.gem.gov.in/contract/slafds?fileDownloadPath=...atc_....pdf         (buyer ATC: the real criteria, Firozabad: Rs 60 lakh EACH year)
parse_bid_fields(text) -> dict; bid_table_text(fields) -> plain sentences eligibility.evaluate reads; attachment_links(pdf_path) -> [url]."""
import re
import subprocess

KEEP = re.compile(r"https://(bidplus\.gem\.gov\.in/resources/upload_nas/[^\s]+?\.pdf|fulfilment\.gem\.gov\.in/contract/slafds\?fileDownloadPath=[^\s]+)", re.I)
MAX_ATTACHMENTS = 16


def is_gem_bid(text):
    return bool(re.search(r"Bid Number\s*:\s*GEM/\d{4}/B/\d+", text or "")) or ("Bid Document" in (text or "") and "GEM/" in (text or ""))


def attachment_links(pdf_path, runner=None):
    """Buyer documents + ATC linked inside a GeM bid PDF, in order, without repeats. Skips the GTC, the bid SLA page and the OMP download."""
    try:
        out = (runner or (lambda p: subprocess.run(["pdfinfo", "-url", p], capture_output=True, text=True, timeout=30).stdout))(pdf_path)
    except Exception:  # noqa: BLE001
        return []
    links = []
    for m in KEEP.finditer(out or ""):
        u = m.group(0).rstrip(").,")
        if u not in links:
            links.append(u)
    links.sort(key=lambda u: 0 if "slafds" in u else 1)        # the buyer's ATC first: it carries the real criteria (Firozabad: it was link 14 of 14)
    return links[:MAX_ATTACHMENTS]


def _num(s):
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def parse_bid_fields(text):
    """The fixed GeM table fields (bilingual layout: the English label, then the value, sometimes split across lines)."""
    t = text or ""
    flat = re.sub(r"[ \t]+", " ", t)
    f = {}
    m = re.search(r"Minimum Average Annual\s*([\d.,]+)\s*(Lakh|Crore|Lac)\s*\(s\)?", flat, re.I) or \
        re.search(r"Minimum Average Annual[\s\S]{0,120}?Turnover of the\s+bidder[\s\S]{0,160}?([\d.,]+)\s*(Lakh|Crore|Lac)", flat, re.I)
    if m:
        v = _num(m.group(1))
        unit = m.group(2).lower()
        f["min_avg_turnover_rs"] = v * (1e7 if unit.startswith("crore") else 1e5) if v is not None else None
        f["min_avg_turnover_text"] = f"{m.group(1)} {m.group(2)}"
    m = (re.search(r"Years of Past Experience Required for\s*(\d+)\s*Year", flat, re.I) or re.search(r"Years of Past Experience[^\n]{0,60}?(\d+)\s*Year", flat, re.I)
         or re.search(r"Years of Past Experience Required for[\s\S]{0,200}?(\d+)\s*Year\s*\(s\)", flat, re.I))
    if m:
        f["years_experience"] = int(m.group(1))
    m = re.search(r"EMD Detail[\s\S]{0,80}?Required\s*(Yes|No)", flat, re.I)
    if m:
        f["emd_required"] = m.group(1).title()
    m = re.search(r"EMD Amount[^\d\n]{0,80}?([\d,]{3,})", flat, re.I)          # older layout: 'EMD Amount/<Hindi label> 60000' 
    if m:
        f["emd_amount"] = m.group(1)
    m = re.search(r"ePBG Detail[\s\S]{0,80}?Required\s*(Yes|No)", flat, re.I)
    if m:
        f["epbg_required"] = m.group(1).title()
    m = re.search(r"MSE Relaxation for Years of\s*(Yes|No)", flat, re.I)
    if m:
        f["mse_relaxation"] = m.group(1).title()
    m = re.search(r"Bid End Date/Time[^\d\n]{0,60}?(\d{2}-\d{2}-\d{4})", flat)
    if m:
        f["bid_end"] = m.group(1)
        f["bid_end_iso"] = f"{m.group(1)[6:]}-{m.group(1)[3:5]}-{m.group(1)[:2]}"        # round 5: a board lead with no deadline takes it from the bid itself
    m = re.search(r"Bid Number[^\n]{0,60}?(GEM/\d{4}/B/\d+)|(GEM/\d{4}/B/\d+)", t)
    if m:
        f["bid_number"] = m.group(1) or m.group(2)
    m = re.search(r"Estimated Bid Value[^\d\n]{0,60}?(\d{4,})", flat, re.I)
    if m:
        f["estimated_value"] = m.group(1)
    for key, lab in (("organisation", "Organisation Name"), ("office", "Office Name")):
        m = re.search(lab + r"\s+([^\n]{3,80})", t)
        if m:
            f[key] = m.group(1).strip()
    return f


def bid_table_text(f):
    """Plain sentences from the table, so the Python eligibility read sees them like any clause (quoted as 'GeM bid table')."""
    out = []
    if f.get("min_avg_turnover_text"):
        out.append(f"GeM bid table: the bidder must have a minimum average annual turnover of Rs {f['min_avg_turnover_text']} for the last 3 financial years.")
    if f.get("years_experience"):
        out.append(f"GeM bid table: the bidder must have {f['years_experience']} years of past experience of the same or similar service.")
    if f.get("emd_required"):
        out.append(f"GeM bid table: EMD required: {f['emd_required']}" + (f", EMD amount Rs {f['emd_amount']}." if f.get("emd_amount") else "."))
    if f.get("epbg_required"):
        out.append(f"GeM bid table: ePBG required: {f['epbg_required']}.")
    if f.get("mse_relaxation"):
        out.append(f"GeM bid table: MSE relaxation for experience and turnover: {f['mse_relaxation']}.")
    return "\n".join(out)
