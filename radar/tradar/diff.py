"""What is NEW on a notice-board page: lines that were not there last time, minus noise (counters, clocks, menus).
Round 2 (audit 5, 6): every new line that is NOT sent to Gemini is returned in info['filtered'] with its reason (the caller writes it to the day file),
so nothing leaves the page silently. A 'restructured' page still returns its signal lines (they are judged, the health flag stays)."""
import re

# Noise: whole-line chrome only. Anchored where a word could also appear inside a real notice ('feedback survey', 'login' in a portal name).
NOISE = re.compile(r"(?i)visitor|hit counter|total hits|page counter|last updated|last modified|copyright|all rights reserved|best viewed|screen reader|skip to|"
                   r"sitemap|contact us|privacy policy|terms (and|&) conditions|disclaimer|\d{1,2}:\d{2}:\d{2}|today is|font size|^\W*a\s*\+\s*a?\s*-?\W*$|^\W*a\s*-\s*a\W*$|"
                   r"^\W*home\W*$|^\W*(login|sign in|feedback)\W*$|add to google calendar")
SIGNAL = re.compile(r"(?i)https?://|\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b|\b\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}|"
                    r"tender|notice|\beoi\b|expression of interest|\brfp\b|\brfq\b|\brfi\b|request for|proposal|applications? (are )?invited|invit|empanel|\bngos?\b|\bcbos?\b|"
                    r"society|selection|\bbids?\b|quotation|corrigendum|hiring|engagement|consultan|agency|agencies|last date|deadline|grant|award|call for")
MIN_LINE = 6          # round 2: 'EOI for NGOs' (12 chars) was discarded at the old 12-char floor


def norm(line):
    return re.sub(r"\s+", " ", line).strip()


def lines_of(text):
    return [norm(ln) for ln in (text or "").splitlines() if len(ln.strip()) >= MIN_LINE]


def new_lines(old_text, new_text):
    """Return (lines_to_judge_in_order, info). info['restructured'] is True when most of the page changed (layout swap, not news);
    info['filtered'] = [(line, reason)] for every new line not sent to the judge."""
    new = lines_of(new_text)
    if old_text is None:
        return [], dict(baseline=True, restructured=False, total=len(new), changed=0, filtered=[])
    old = set(lines_of(old_text))
    fresh = [ln for ln in new if ln not in old]
    uniq, seen = [], set()
    for ln in fresh:
        if ln not in seen:
            seen.add(ln)
            uniq.append(ln)
    ratio = len(uniq) / max(1, len(set(new)))
    restructured = len(uniq) > 60 and ratio > 0.6
    informative, filtered = [], []
    for ln in uniq:
        if NOISE.search(ln):
            filtered.append((ln, "noise (counter, clock, menu, calendar link)"))
        elif not SIGNAL.search(ln):
            filtered.append((ln, "no notice word, date or link"))
        else:
            informative.append(ln)
    return informative, dict(baseline=False, restructured=restructured, total=len(new), changed=len(uniq), filtered=filtered)
