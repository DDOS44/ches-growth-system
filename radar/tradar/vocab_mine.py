"""Round 7 item 8 (the operator, 2 Dec 2026): search words come from REAL data, not guesses.

Corpus
  English: our own notices graded A, B, Shoot or Get-on-list (title + what + description), last 60 days of the ledger.
  Hindi:   every Hindi line in our stored notice-board pages (Haldwani and the like), every Hindi card / e-proc title in the day files of the last 60 days, and the Google
           web + Google News results for ~15 broad Hindi seed queries restricted to the last 60 days (tbs=cdr:1,cd_min,cd_max). Collected by `collect_web` (browser route).
Counting (plain Python, no model): 1 to 3 word phrases inside runs of non-stop-words, counted once per ITEM. A phrase is kept only if it appears in >= MIN_ITEMS (5) items AND
at least once in an item we graded A, B, Shoot or Get-on-list. Result: top 40 per language with the count, the graded count and one example title.
If the gate leaves nothing (Hindi today: no Hindi notice has ever been graded A/B/Shoot/List) the report says so and lists the top phrases by count marked 'gate failed'.

  python -m tradar.vocab_mine --run [--web data/vocab_mine/web_hindi_<date>.json]       writes data/vocab_mine/vocab_mined_<date>.json and .md
The vocabulary bank (config/discovery_vocab.json) is NOT edited by this module. A monthly re-mine writes the new lists; merging them into the bank is the setting
`use_mined_vocab` (default false until the operator approves the first lists)."""
import datetime as dt
import glob
import json
import os
import re

from . import config as C

MIN_ITEMS = 5
TOP_N = 40
DEV = re.compile(r"[ऀ-ॿ]")
OUT_DIR = os.path.join(C.DATA, "vocab_mine")

STOP_EN = set("""a an and are as at be by for from has have in into is it its of on or per that the their this to under with within across against between towards through
tender tenders bid bids invited invites invite inviting notice notices regarding reg tender no of india indian government govt gov state department ltd limited pvt private
selection engagement appointment hiring work works services service providing provision proposal proposals request rfp eoi expression interest call calls
through upto up over using use used etc via per new one two three first second 2nd call under scheme schemes programme program project projects""".split())
GENERIC_UNIGRAMS = set("""development public agency agencies providers eligible setting sector area operation conducting activities basis when not medical implementation partner
delhi rajasthan pradesh haryana punjab uttar jharkhand uttarakhand programmes""".split())      # single generic words are not search terms on their own (the multi-word phrases around them are)
STOP_HI = set("""का की के में से पर और है हैं को एक यह वह हेतु द्वारा तथा लिए इस उस भी तो या कि जो ही नहीं था थी थे गया गयी गए कर करने करना किया जाना जाने जाएगा जायेगा होने होगा होगी
सहित अन्तर्गत अंतर्गत संबंधित सम्बंधित बारे बाबत आदि एवं व तक ने से हेतु रूप साथ बाद पूर्व वर्ष कार्यालय आमंत्रित सूचना निविदा नोटिस दिनांक अपर""".split())


def toks_en(t):
    return re.findall(r"[a-z][a-z0-9&-]{1,}", (t or "").lower())


def toks_hi(t):
    return re.findall(r"[ऀ-ॿ]{2,}", t or "")


def phrases(text, hindi=False, nmax=3):
    """Distinct 1-3 word phrases from runs of consecutive non-stop-words (a stop-word ends the run, so 'health camps for women' never makes 'camps women')."""
    stop = STOP_HI if hindi else STOP_EN
    toks = toks_hi(text) if hindi else toks_en(text)
    out, run = set(), []
    for tk in toks + [None]:
        if tk is None or tk in stop or (not hindi and len(tk) < 3):
            for n in range(1, nmax + 1):
                for i in range(0, len(run) - n + 1):
                    out.add(" ".join(run[i:i + n]))
            run = []
        else:
            run.append(tk)
    return out


HI_SEED_WORDS = ["शिविर", "स्वास्थ्य", "प्रशिक्षण", "जागरूकता", "परामर्श", "एनजीओ", "स्वैच्छिक संस्था", "कार्यशाला"]          # round 8: a Hindi phrase must co-occur with one of these (CHES service seeds)
MATRA = "ािीुूृॅॆेैॉॊोौ्ंँः"                        # dependent vowel signs and the virama: a real Hindi word never STARTS with one


def is_legacy_hindi(text):
    """Round 8: legacy-font Hindi (Kruti Dev and the like) extracts as mis-mapped symbols: tokens that start with a vowel sign, many odd Latin/symbol characters, or almost none of
    the plain function words real Hindi is full of. Such a document must not feed the word counts. Needs 10+ tokens to judge (shorter text is kept)."""
    toks = [t for t in re.split(r"[\s,;:|()\[\]]+", text or "") if t]
    dev = [t for t in toks if DEV.search(t)]
    if len(dev) < 10:
        return False
    bad_start = sum(1 for t in dev if DEV.match(t[0]) and t[0] in MATRA) / len(dev)
    odd = len(re.findall(r"[^\w\s.,;:!?()\[\]\-\u0900-\u097F\u2013\u2014'\"/&%+|]", text or "")) / max(1, len(text or ""))
    stop = sum(1 for t in dev if t in STOP_HI) / len(dev)
    return bad_start >= 0.03 or odd > 0.04 or stop < 0.04


def _dedupe_key_tokens(it):
    t = f"{it.get('title') or ''} {it['text']}"[:400]
    return set(re.findall(r"[a-z0-9]{3,}", t.lower())) | set(re.findall(r"[ऀ-ॿ]{3,}", t))


def dedupe_items(items):
    """Round 8: ONE item per notice. Same issuer (or either unknown) and near-same title (Jaccard >= 0.6, or one title contained in the other) = one item, so a hospital empanelment
    posted in 7 variants counts once. Greedy, order kept. Returns the kept items."""
    kept, sigs = [], []
    for it in items:
        sig = _dedupe_key_tokens(it)
        iss = (it.get("issuer") or "").lower()
        dup = False
        key = re.sub(r"\W+", "", str(it.get("key") or "").lower())[:60]
        if key and any(re.sub(r"\W+", "", str(k.get("key") or "").lower())[:60] == key for k in kept):
            continue                                                  # the same notice listed twice under an identical key
        for k, ks, ki in zip(kept, sigs, [x.get("issuer", "").lower() for x in kept]):
            if iss and ki and iss != ki:
                continue
            inter = len(sig & ks)
            if sig and ks and inter >= 3 and (inter / len(sig | ks) >= 0.6 or inter / min(len(sig), len(ks)) >= 0.85):
                dup = True
                break
        if not dup:
            kept.append(it)
            sigs.append(sig)
    return kept


def mine(items, graded_texts, hindi=False, min_items=MIN_ITEMS, top=TOP_N):
    """items = [dict(text, title, issuer?)]; graded_texts = texts of items graded A/B/Shoot/List. English gate: >= min_items distinct notices AND at least once in a graded item.
    Hindi gate (no Hindi notice has ever been graded): >= min_items distinct items AND at least 2 of them also contain a CHES service seed. Legacy-font Hindi is dropped first.
    Returns dict(passed=[...], failed_gate=[...])."""
    raw = len(items)
    legacy = 0
    if hindi:
        keep = []
        for it in items:
            if is_legacy_hindi(it["text"]):
                legacy += 1
            else:
                keep.append(it)
        items = keep
    items = dedupe_items(items)
    df, ex, seed_df = {}, {}, {}
    for it in items:
        has_seed = hindi and any(w in it["text"] for w in HI_SEED_WORDS)
        for p in phrases(it["text"], hindi):
            df[p] = df.get(p, 0) + 1
            ex.setdefault(p, it.get("title") or it["text"][:100])
            if has_seed:
                seed_df[p] = seed_df.get(p, 0) + 1
    gdf = {}
    for g in graded_texts:
        for p in phrases(g, hindi):
            gdf[p] = gdf.get(p, 0) + 1
    rows = [dict(phrase=p, items=n, graded_items=gdf.get(p, 0), seed_items=seed_df.get(p, 0), example=ex[p][:140]) for p, n in df.items()
            if n >= min_items and not (len(p.split()) == 1 and p in GENERIC_UNIGRAMS)]
    rows.sort(key=lambda r: (-(r["items"] * len(r["phrase"].split()) ** 0.5), r["phrase"]))     # a phrase that repeats beats a lone word that repeats as often
    # a phrase contained in a longer kept phrase with the same count is redundant: keep the longer one
    kept = []
    for r in rows:
        if any(r["phrase"] != k["phrase"] and r["phrase"] in k["phrase"] and r["items"] <= k["items"] + 1 for k in rows if len(k["phrase"].split()) > len(r["phrase"].split())):
            continue
        kept.append(r)
    ok = (lambda r: r["seed_items"] >= 2) if hindi else (lambda r: r["graded_items"] >= 1)
    passed = [r for r in kept if ok(r)][:top]
    failed = [r for r in kept if not ok(r)][:top]
    return dict(passed=passed, failed_gate=failed, phrases_seen=len(df), items=len(items), items_raw=raw, legacy_font_dropped=legacy, graded=len(graded_texts))


# ------------------------------------------------------------------ own corpus
def rules_junk(L):
    try:
        from . import rules
        return bool(rules.not_ches_work(L))
    except Exception:  # noqa: BLE001
        return False


def own_corpus(today, days=60, data=None, state=None):
    data = data or C.DATA
    since = (today - dt.timedelta(days=days)).isoformat()
    st = state if state is not None else json.load(open(os.path.join(data, "state.json")))
    graded_en, graded_hi, en_items, hi_items = [], [], [], []
    for k, L in st.get("leads", {}).items():
        fs = L.get("first_seen") or L.get("first_alert") or ""
        if fs and fs < since:
            continue
        text = " . ".join(str(L.get(f) or "") for f in ("title", "what"))
        is_graded = L.get("prio") in ("A", "B") or bool(L.get("shoot")) or bool(L.get("open_empanelment"))
        item = dict(text=text, title=(L.get("title") or "")[:140], key=str(L.get("what") or L.get("title") or ""), issuer=str(L.get("authority") or L.get("source") or ""))
        if is_graded:
            (graded_hi if DEV.search(text) else graded_en).append(text)
        if DEV.search(text):
            hi_items.append(item)
        elif is_graded or (L.get("prio") in ("C",) and not L.get("not_ches_work") and not L.get("foreign") and not rules_junk(L)):
            en_items.append(item)                        # round 8: every real CHES-type notice is a counted item; the GATE is the graded subset
    seen = set()
    for f in glob.glob(os.path.join(data, "runs", "*", "agg_cards.json")):
        day = os.path.basename(os.path.dirname(f))
        if day < since:
            continue
        for w, cards in json.load(open(f)).items():
            for c in cards:
                t = c.get("title") or ""
                if DEV.search(t) and t not in seen:
                    seen.add(t)
                    hi_items.append(dict(text=t, title=t[:140]))
    for f in glob.glob(os.path.join(data, "eproc", "*.jsonl")):
        if os.path.basename(f)[:10] < since:
            continue
        for ln in open(f, encoding="utf-8"):
            try:
                t = json.loads(ln).get("title", "")
            except ValueError:
                continue
            if DEV.search(t) and t not in seen:
                seen.add(t)
                hi_items.append(dict(text=t, title=t[:140]))
    for f in glob.glob(os.path.join(data, "pages", "*.txt")):
        for ln in open(f, encoding="utf-8", errors="ignore"):
            ln = re.sub(r"\[https?://[^\]]*\]", "", ln).strip(" |\t")
            if len(ln) >= 14 and len(DEV.findall(ln)) >= 6 and ln not in seen:
                seen.add(ln)
                hi_items.append(dict(text=ln, title=ln[:140]))
    return dict(en=en_items, hi=hi_items, graded_en=graded_en, graded_hi=graded_hi)


HI_SEEDS = ["स्वास्थ्य शिविर निविदा", "जागरूकता कार्यक्रम निविदा", "एनजीओ से आवेदन आमंत्रित", "प्रशिक्षण कार्यक्रम निविदा", "अनुदान योजना स्वैच्छिक संगठन",
            "स्वयंसेवी संस्था निविदा आमंत्रित", "सीएसआर परियोजना प्रस्ताव आमंत्रित", "नशा मुक्ति जागरूकता अभियान निविदा", "नेत्र जांच शिविर आयोजन निविदा",
            "दिव्यांगजन सहायता योजना आवेदन", "महिला सशक्तिकरण प्रशिक्षण निविदा", "स्वच्छता जागरूकता आईईसी गतिविधि निविदा", "स्वास्थ्य जांच शिविर संस्था चयन",
            "गैर सरकारी संगठन अनुदान आवेदन", "कौशल विकास प्रशिक्षण संस्था निविदा"]


def parse_brave_text(html):
    """Title + snippet of every Brave result (web or news), URL not needed for counting words."""
    from bs4 import BeautifulSoup
    out = []
    for x in BeautifulSoup(html or "", "html.parser").select("div.snippet"):
        t = x.select_one(".title, .search-snippet-title, .snippet-title")
        d = x.select_one(".content, .snippet-description, .generic-snippet, .snippet-content")
        if t and t.get_text(strip=True):
            out.append(dict(title=t.get_text(" ", strip=True), snippet=d.get_text(" ", strip=True) if d else ""))
    return out


def collect_web(today, days=60, seeds=None, sleep=None, gap=(40, 80), out_path=None, log=print, getter=None):
    """Hindi web + news results for the seed queries, restricted to the last `days` days. Google's tbs=cdr range was the plan, but Google blocked this IP on 2 Dec
    (live test, query 2), so the corpus is collected through Brave (`tf=<from>to<to>`), same real browser, same long gaps. A 429 or a challenge stops the collection
    and keeps what was read. Returns (rows, notes)."""
    import random
    import time
    import urllib.parse
    from . import search_engines as SE
    sleep = sleep or time.sleep
    start = (today - dt.timedelta(days=days)).isoformat()
    rows, notes = [], []
    cm = SE.BrowserSession() if getter is None else None
    from contextlib import nullcontext
    with (cm if cm else nullcontext()) as bs:
        get = getter or bs.get
        for seed in seeds or HI_SEEDS:
            for kind, base in (("web", "https://search.brave.com/search"), ("news", "https://search.brave.com/news")):
                url = f"{base}?q={urllib.parse.quote_plus(seed)}&tf={start}to{today.isoformat()}&source={'web' if kind == 'web' else 'news'}"
                status, body = get(url)
                if status in (403, 429) or (status == 200 and SE.BRAVE_BLOCK.search((body or "")[:6000]) and not parse_brave_text(body)):
                    notes.append(f"Brave stopped at '{seed}' ({kind}): http {status}; collection ends here, nothing retried")
                    return rows, notes
                if status != 200:
                    notes.append(f"'{seed}' ({kind}): {status} {str(body)[:60]}")
                else:
                    for r in parse_brave_text(body):
                        rows.append(dict(r, src=f"brave-{kind}", seed=seed))
                log(f"[vocab-collect] {kind} {seed}: {sum(1 for r in rows if r['seed'] == seed and r['src'] == 'brave-' + kind)} results")
                if out_path:
                    os.makedirs(os.path.dirname(out_path), exist_ok=True)
                    json.dump(rows, open(out_path, "w"), ensure_ascii=False, indent=1)
                sleep(random.uniform(*gap))
    return rows, notes


def load_web(path):
    if not path or not os.path.exists(path):
        return []
    return [dict(text=f"{r.get('title', '')} . {r.get('snippet', '')}", title=r.get("title", "")[:140], src=r.get("src", "web")) for r in json.load(open(path))]


def run(today, web_path=None, data=None, state=None):
    corp = own_corpus(today, data=data, state=state)
    hi_items = corp["hi"] + load_web(web_path)
    res = dict(date=today.isoformat(),
               english=mine(corp["en"], corp["graded_en"], hindi=False),
               hindi=mine(hi_items, corp["graded_hi"], hindi=True),
               hindi_sources=dict(own=len(corp["hi"]), web=len(hi_items) - len(corp["hi"])))
    return res


def to_markdown(res):
    out = [f"# Mined search words, {res['date']}", ""]
    for lang, key in (("English (our own A / B / Shoot / List notices)", "english"), ("Hindi (page lines, day files, Google web + news, last 60 days)", "hindi")):
        r = res[key]
        out += [f"## {lang}", f"items read: {r['items']} · phrases seen: {r['phrases_seen']} · graded A/B/Shoot/List items: {r['graded']}", ""]
        if r["passed"]:
            out += ["| # | phrase | in notices | in graded | with a service seed | example title |", "|---|---|---|---|---|---|"]
            out += [f"| {i} | {p['phrase']} | {p['items']} | {p['graded_items']} | {p.get('seed_items', '')} | {p['example']} |" for i, p in enumerate(r["passed"], 1)]
        else:
            out += ["No phrase passes the gate."]
        if r["failed_gate"] and (not r["passed"] or key == "hindi"):
            out += ["", "Top phrases that appear in >= 5 items but NOT in any graded item (gate failed, shown for information only):", "", "| # | phrase | in items | example |", "|---|---|---|---|"]
            out += [f"| {i} | {p['phrase']} | {p['items']} | {p['example']} |" for i, p in enumerate(r["failed_gate"], 1)]
        out.append("")
    return "\n".join(out)


def save(res, today):
    os.makedirs(OUT_DIR, exist_ok=True)
    jp = os.path.join(OUT_DIR, f"vocab_mined_{today.isoformat()}.json")
    json.dump(res, open(jp, "w"), indent=1, ensure_ascii=False)
    with open(os.path.join(OUT_DIR, f"vocab_mined_{today.isoformat()}.md"), "w", encoding="utf-8") as f:
        f.write(to_markdown(res))
    return jp


OPP_EN = re.compile(r"(?i)empanel|proposal|tender|\brfp\b|\beoi\b|invit|\bcall\b|application")
OPP_HI = re.compile(r"आवेदन|आमंत्रित|निविदा|प्रस्ताव|पैनल")
VOCAB_FILE = os.path.join(C.CONFIG, "discovery_vocab.json")
EN_ALLOW = {"health", "women", "skill", "skill development", "nutrition", "school", "sanitation", "survey", "campaign", "camp"}
HI_ALLOW = ["जांच", "जाँच", "एड्स", "एचआईवी", "अभियान", "सशक्तिकरण", "कौशल", "दिव्यांग", "पोषण", "स्वच्छता", "नशा", "आईईसी", "टीकाकरण"]


def merge_eligible(phrase, hindi=False):
    """Round 8: an automatic merge needs a guard, because nobody reviews the list. A phrase is merged only if it carries a CHES SERVICE word (the same lexicon the e-proc title filter
    uses, plus a few themes); generic words ('category', 'district', 'description', 'various', 'corporation', states) never are. Hindi: a CHES seed or a theme word."""
    if hindi:
        return any(w in phrase for w in HI_SEED_WORDS + HI_ALLOW) and not any(w in phrase for w in ("दिवस", "दिसंबर", "आयोजित", "आयोजन"))      # a day name or a past-tense event is not a search term
    from . import fetch_eproc
    return phrase in EN_ALLOW or bool(fetch_eproc.SERVICE_HINT.search(phrase))


def merge_into_vocab(res, path=None, top=20, backup_dir=None):
    """Round 8 (the operator: no hand review): put the top `top` Hindi and `top` English passed phrases into the vocabulary bank. English -> `theme` (or `opportunity` when the phrase is an
    opportunity word), Hindi -> `hindi.theme` (or `hindi.opportunity`). The previous mined phrases (recorded in v['mined']) are removed first, so the monthly rebuild replaces them.
    The bank is backed up before the write and validated after (Hindi must be real Devanagari). Returns the dict written under v['mined']."""
    import shutil
    path = path or VOCAB_FILE
    with open(path, encoding="utf-8") as f:
        v = json.load(f)
    if backup_dir:
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(backup_dir, f"discovery_vocab.before-mined-{res['date']}.json"))
    old = v.get("mined") or {}
    for lang in ("en", "hi"):
        for ph in old.get(lang, []):
            for lst in ((v["theme"], v["opportunity"]) if lang == "en" else (v["hindi"]["theme"], v["hindi"]["opportunity"])):
                if ph in lst:
                    lst.remove(ph)
    en_rows = [r for r in res["english"]["passed"] if merge_eligible(r["phrase"])][:top]
    hi_rows = [r for r in res["hindi"]["passed"] if DEV.search(r["phrase"]) and merge_eligible(r["phrase"], True)][:top]
    en, hi = [r["phrase"] for r in en_rows], [r["phrase"] for r in hi_rows]
    added = dict(date=res["date"], en=[], hi=[], counts={})
    for ph, r in zip(en, en_rows):
        tgt = v["opportunity"] if OPP_EN.search(ph) else v["theme"]
        if ph not in v["theme"] + v["opportunity"] + v["funder"]:
            tgt.append(ph)
            added["en"].append(ph)
        added["counts"][ph] = dict(items=r["items"], graded=r["graded_items"])
    for ph, r in zip(hi, hi_rows):
        tgt = v["hindi"]["opportunity"] if OPP_HI.search(ph) else v["hindi"]["theme"]
        if ph not in v["hindi"]["theme"] + v["hindi"]["opportunity"] + v["hindi"]["funder"]:
            tgt.append(ph)
            added["hi"].append(ph)
        added["counts"][ph] = dict(items=r["items"], seed_items=r["seed_items"])
    v["mined"] = added
    v.setdefault("settings", {})["use_mined_vocab"] = True
    from . import discovery
    discovery.validate_vocab(v)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(v, f, indent=1, ensure_ascii=False)
    return added


def monthly_due(today, data=None):
    """True when the newest vocab_mined_*.json is 30+ days old (or none exists)."""
    fs = sorted(glob.glob(os.path.join(data or C.DATA, "vocab_mine", "vocab_mined_*.json")))
    if not fs:
        return True
    try:
        last = dt.date.fromisoformat(os.path.basename(fs[-1])[len("vocab_mined_"):-5])
    except ValueError:
        return True
    return (today - last).days >= 30


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--web", default="")
    ap.add_argument("--merge", action="store_true", help="after mining, put the top 20 Hindi and top 20 English phrases into config/discovery_vocab.json (backed up first)")
    ap.add_argument("--collect", action="store_true", help="collect the Hindi web + news corpus (about 30 searches, 40-80 s apart) into data/vocab_mine/web_hindi_<date>.json")
    a = ap.parse_args()
    t = dt.date.today()
    if a.collect:
        rows, notes = collect_web(t, out_path=os.path.join(OUT_DIR, f"web_hindi_{t.isoformat()}.json"))
        print(len(rows), "results;", notes)
        raise SystemExit(0)
    web = a.web or (sorted(glob.glob(os.path.join(OUT_DIR, "web_hindi_*.json")))[-1:] or [""])[0]
    res = run(t, web)
    print(save(res, t))
    if a.merge:
        added = merge_into_vocab(res, backup_dir=os.path.join(C.DATA, "backup"))
        print("merged:", json.dumps(added, ensure_ascii=False))
    print(to_markdown(res)[:6000])
