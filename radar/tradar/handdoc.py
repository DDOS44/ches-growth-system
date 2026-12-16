"""Create (or refresh) the private Google Doc listing the sites the operator checks by hand: captcha portals, portals that did not load, other blocked sites.
Uses the gws CLI (already authenticated as the operator). If gws auth fails, STOP and ask the operator to re-auth; no workarounds.
Usage: python -m tradar.handdoc [--refresh]"""
import json
import subprocess
import sys

from . import config as C
from . import state as S

TITLE = "CHES tenders: sites to check by hand (daily, or weekly where marked)"
WORDS = ["health", "awareness", "NGO", "camp", "IEC", "training", "HIV", "de-addiction", "empanelment", "expression of interest", "society", "community"]


def gws(args, body=None, params=None):
    cmd = ["gws"] + args
    if params:
        cmd += ["--params", json.dumps(params)]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    out = p.stdout[p.stdout.find("{"):] if "{" in p.stdout else p.stdout
    if p.returncode != 0:
        raise RuntimeError(f"gws failed: {(p.stderr or p.stdout)[-400:]}")
    return json.loads(out)


def build(hand, sources_n):
    """Return (text, styles) where styles = [(start, end, kind, extra)] with 1-based doc indexes."""
    t, styles = "", []

    def add(line, style=None, link=None, bold=False):
        nonlocal t
        start = len(t) + 1
        t += line + "\n"
        if style:
            styles.append((start, start + len(line) + 1, "para", style))
        if bold:
            styles.append((start, start + len(line), "bold", None))
        if link:
            i = line.find(link)
            if i >= 0:
                styles.append((start + i, start + i + len(link), "link", link))
    add(TITLE, "TITLE")
    add("Updated 20 Nov 2026. The radar cannot read these sites: they show a captcha, need a login, block robots, or did not load. Check them yourself once a day (about 10 minutes); sites marked WEEKLY once a week. No paid sites are listed.")
    add(f"The radar already watches {sources_n} other notice-board sources and two tender aggregators (TenderDetail, BidAssist) every day, so you do not need to open those.")
    add("How to check", "HEADING_2")
    add("1. Open each Advanced Search link below.")
    add("2. Set Published date (or Closing date from) to the last 2 days, then search each word: " + ", ".join(WORDS) + ".")
    add("3. Anything that looks like an NGO call, camp, awareness, training or empanelment: send the link to the radar chat.")
    add(f"Captcha portals ({len(hand['captcha'])})", "HEADING_2")
    for g in hand["captcha"]:
        add(g["name"], bold=True)
        add(g["url"], link=g["url"])
    if hand["not_loaded"]:
        add(f"Did not load for the radar ({len(hand['not_loaded'])})", "HEADING_2")
        for g in hand["not_loaded"]:
            add(g["name"], bold=True)
            add(g["url"], link=g["url"])
    add(f"Other sites to open yourself ({len(hand['other'])})", "HEADING_2")
    for g in hand["other"]:
        add(g["name"] + ("  (WEEKLY)" if g.get("cadence") == "weekly" else ""), bold=True)
        add(g["url"], link=g["url"])
        add("Why: " + g["why"][:160])
    return t, styles


def main():
    hand = S.read_json(C.HANDLIST_FILE, None)
    if not hand:
        sys.exit("run tradar.seed first")
    sources_n = len({s["source_id"] for s in S.read_json(C.SOURCES_FILE, [])})
    text, styles = build(hand, sources_n)
    doc_id = hand.get("doc_id")
    if not doc_id:
        doc_id = gws(["docs", "documents", "create"], body={"title": TITLE})["documentId"]
        hand["doc_id"] = doc_id
        hand["doc_url"] = f"https://docs.google.com/document/d/{doc_id}/edit"
        S.write_json(C.HANDLIST_FILE, hand)
    elif "--refresh" in sys.argv:
        d = gws(["docs", "documents", "get"], params={"documentId": doc_id})
        end = d["body"]["content"][-1]["endIndex"]
        if end > 2:
            gws(["docs", "documents", "batchUpdate"], params={"documentId": doc_id}, body={"requests": [{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end - 1}}}]})
    else:
        print("doc exists:", hand["doc_url"], "(use --refresh to rewrite it)")
        return
    reqs = [{"insertText": {"location": {"index": 1}, "text": text}}]
    for s, e, kind, extra in styles:
        rng = {"startIndex": s, "endIndex": e}
        if kind == "para":
            reqs.append({"updateParagraphStyle": {"range": rng, "paragraphStyle": {"namedStyleType": extra}, "fields": "namedStyleType"}})
        elif kind == "bold":
            reqs.append({"updateTextStyle": {"range": rng, "textStyle": {"bold": True}, "fields": "bold"}})
        elif kind == "link":
            reqs.append({"updateTextStyle": {"range": rng, "textStyle": {"link": {"url": extra}}, "fields": "link"}})
    gws(["docs", "documents", "batchUpdate"], params={"documentId": doc_id}, body={"requests": reqs})
    print("doc ready:", hand["doc_url"])


if __name__ == "__main__":
    main()
