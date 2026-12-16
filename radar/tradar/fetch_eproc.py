"""Step 8b (round 2, 20 Nov 2026 night): government e-procurement portals (GePNIC 'Tenders by Organisation', no captcha) -> tender CARDS that
enter the SAME first pass / critic / grade pipeline as TenderDetail and BidAssist. Twice a week per portal (cadence twice_weekly = 3+ days since
the last OK read). Never through the notice-board line diff.

Verified on etenders.hry.nic.in, 20 Nov 2026: the org list page sets a JSESSIONID; the per-org DirectLink pages are EMPTY without that session
(stateless GET = 1,427 bytes, 0 rows), so one session per portal is used (curl_cffi, Chrome fingerprint, plain HTTP, no browser). 'Haryana Government'
served all 1,528 rows on one page in 0.9 s. Tender rows have 7 cells: S.No | e-Published | Closing | Opening | ref | [Title] [ref][Tender ID] | org chain.
Detail links are session-bound, so a card links to the portal's org page and carries the Tender ID (search it on the portal).

Every portal runs in a CHILD process (`python -m tradar.fetch_eproc '<portal json>'`) with a hard wall-clock limit; the tree is killed on timeout.
Every raw row read is saved (data/eproc/<date>.jsonl) with what the Python pre-filter decided, so a sweep can always be re-checked."""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from html import unescape

from . import config as C

EPROC_FILE = os.path.join(C.CONFIG, "eproc.json")
EPROC_DIR = os.path.join(C.DATA, "eproc")
ORG_PAGE = "/nicgep/app?page=FrontEndTendersByOrganisation&service=page"

# Pre-filter (the operator, 20 Nov): services only. Goods / works / commercial words in the TITLE drop a row before any Gemini call (recorded in the jsonl).
GOODS_WORKS = re.compile(r"(?i)\b(supply|supplying|purchase|procurement of|construction|constructing|repair|repairs|renovation|civil work|civil works|"
                         r"\bamc\b|annual maintenance|hiring of vehicles?|hiring of (?:a )?(?:car|taxi|bus|vehicle)|printing of|rate contract|"
                         r"installation|erection|laying|road|bridge|drain|sewer|pipeline|boring|tubewell|tube well|building|boundary wall|"
                         r"\bwork of\b|special repair|maintenance of|sale of|auction|lease of|e-?auction|disposal|scrap|fabrication|painting|"
                         r"electrification|electrical works|street ?light|pumping|desilting|dredging|plantation work|hardware|software|computers?|"
                         r"furniture|equipment|vehicle|medicines?|drugs|stationery|uniforms?|ration|catering|canteen|housekeeping|security guards?|"
                         r"manpower|outsourc\w*|sanitary pads|cctv|dnit|c/o|constt\.?|providing and fixing|providing & fixing|flooring|plastering|"
                         r"dpr|detailed project report|geotechnical|boq|estimates|soak pit|sanitary complex|led lights?|sub-?station|transformer|"
                         r"transportation of|carriage of|loading|unloading|tiles?|paver|interlocking|culvert|retaining wall|toilet blocks?|ugpl|const\.?|roofing|"
                         r"finishing|replacement of|nala|works|substation|kv|mva|stray dogs|parking|resort|bathymetry|tariff|carbon financing)(?![a-z])")
# round 7 item 6: Rajasthan SPPP titles are mostly Hindi. Devanagari has combining marks, so \b does not work: plain substring match.
HINDI_SERVICE = re.compile(r"जागरूकता|शिविर|प्रशिक्षण|स्वास्थ्य जांच|स्वास्थ्य जाँच|सर्वेक्षण|सर्वे|कौशल|एनजीओ|स्वयंसेवी|आईईसी|नुक्कड़|परामर्श|मूल्यांकन|क्षमता निर्माण|जन जागरण|काउंसलिंग|पोषण|दिव्यांग")
HINDI_GOODS = re.compile(r"आपूर्ति|क्रय|निर्माण कार्य|मरम्मत|सड़क|पुल का|भवन|नाली|ट्यूबवेल|पाइप|खरीद")
HARD_GOODS = re.compile(r"(?i)\b(venues?|lunch|snacks?|catering|caterers?|hotels?|accommodation|refreshments?|travel agenc\w*|tentage|tent house|banquet)\b")   # 21 Nov: no service word overrules these
CAMP = r"(?:health|medical|eye|dental|blood donation|blood test|screening|awareness|immuni[sz]ation|vaccination|check-?up|legal aid|skill)\s+camps?"
SURVEY = r"(?:household|baseline|endline|socio-?economic|beneficiary|kap|knowledge|perception|satisfaction|impact|health|nutrition|sample|door to door)\s+(?:survey|assessment)s?"
SERVICE_STRONG = re.compile(r"(?i)\b(awareness|iec|bcc|training|" + CAMP + r"|campaigns?|" + SURVEY + r"|counsell?ing|sensiti[sz]\w*|street plays?|nukkad|"
                            r"evaluation|social audit|third party monitoring|outreach|mobili[sz]ation|capacity building|health education)\b")
SERVICE_HINT = re.compile(r"(?i)\b(awareness|iec|bcc|ipc|training|trainings?|campaigns?|study|studies|evaluation|assessment|research|baseline|endline|"
                          r"consultan\w*|ngos?|cbos?|societ(?:y|ies)|trusts?|voluntary|empane?l\w*|counsell?ing|outreach|sensiti[sz]\w*|mobili[sz]\w*|workshops?|"
                          r"capacity building|implementing agency|third party monitoring|monitoring and evaluation|social audit|street plays?|nukkad|"
                          r"eoi|expression of interest|rfp|request for proposal|community|health education|screening|immuni[sz]ation|vaccination|"
                          r"nutrition|anganwadi|asha|adolescent|women|girls?|child|children|elderly|senior citizens?|disabilit\w*|divyang|hiv|aids|tb|"
                          r"tuberculosis|tobacco|de-?addiction|drug abuse|yoga|wellness|first aid|fire safety|disaster management|swachh\w*|hygiene|"
                          r"menstrual|skill development|skilling|livelihood|self help group|shg|literacy|education|school health|mental health|"
                          r"exhibition|mela|rally|seminar|conference|events?|publicity|media|radio|film|documentary)\b|"
                          r"\b(?:health|medical|eye|dental|blood donation|screening|awareness|immuni[sz]ation|check-?up|skill)\s+camps?\b|"
                          r"\b(?:household|baseline|endline|socio-?economic|beneficiary|kap|knowledge|perception|satisfaction|impact|health|nutrition|sample|door to door)\s+survey")


MAINT = re.compile(r"(?i)portal under maintenance")
CANARY_URL = "https://eprocure.gov.in/eprocure/app"      # round 7 item 1: the central portal, read once a run to tell 'NIC is down' from 'our reader broke'


def is_maintenance(text, url=""):
    """Round 7 item 1 (2 Dec 2026): NIC took every GePNIC portal down; each one redirects to /Announcement.html, a 'Portal Under Maintenance' page that answers
    HTTP 200 with no org table. That is a maintenance notice, not a failing reader."""
    return str(url or "").lower().rstrip("/").endswith("/announcement.html") or bool(MAINT.search(text or ""))


def canary(get=None):
    """True = the central portal is under maintenance, False = it answered with something else, None = could not be reached. One request."""
    try:
        st_, body = (get or _plain_get)(CANARY_URL)
    except Exception:  # noqa: BLE001
        return None
    if st_ != 200:
        return None
    return is_maintenance(body)


def _plain_get(url, verify=True):
    from curl_cffi import requests
    r = requests.get(url, impersonate="chrome", timeout=C.EPROC_REQUEST_TIMEOUT, verify=verify)
    body = r.text
    if str(r.url).lower().rstrip("/").endswith("/announcement.html") and not MAINT.search(body):
        body = "Portal Under Maintenance (redirected to /Announcement.html)"
    return r.status_code, body


def txt(c):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", c or ""))).strip()


def parse_orgs(html):
    """Org table rows: S.No | Organisation | Tender Count (the DirectLink sits on the count). Returns [(name, count, href)]."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html or "", re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) == 3 and txt(cells[2]).isdigit():
            a = re.search(r'href="([^"]*DirectLink[^"]*)"', row)
            if a:
                out.append((txt(cells[1]), int(txt(cells[2])), unescape(a.group(1))))
    return out


TID = re.compile(r"\[([0-9]{4}_[A-Z0-9]+_[0-9]+_[0-9]+)\]")


def parse_tenders(html):
    """Tender rows (6+ cells, first cell a serial number). Returns [dict(published, closes, opening, title, ref, tender_id, org)]."""
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html or "", re.S):
        c = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(c) < 6 or not txt(c[0]).rstrip(".").isdigit():
            continue
        tcell = c[5] if len(c) >= 7 else c[4]
        a = re.search(r">\s*\[(.*?)\]\s*</a>", tcell, re.S)
        title = txt(a.group(1)) if a else txt(tcell).split("] [")[0].strip("[] ")
        rest = txt(tcell[a.end():]) if a else txt(tcell)
        tid = TID.search(rest) or TID.search(txt(tcell))
        refs = re.findall(r"\[([^\]]+)\]", rest)
        rows.append(dict(published=txt(c[1]), closes_raw=txt(c[2]), opening=txt(c[3]), title=title, ref=refs[0] if refs else "",
                         tender_id=tid.group(1) if tid else "", org=txt(c[6]) if len(c) >= 7 else ""))
    return rows


def next_link(html):
    m = re.search(r'<a[^>]*id="linkFwd"[^>]*href="([^"]+)"', html or "") or re.search(r'<a[^>]*href="([^"]+)"[^>]*id="linkFwd"', html or "")
    return unescape(m.group(1)) if m else ""


def read_gepnic(portal, deadline_s=None, get=None, pause=1.0, max_pages=200):
    """Read one GePNIC portal. Returns dict(rows, tender_count, orgs, pages, errors, partial). `get(url)` -> (status, html) (tests inject a fake)."""
    deadline = time.time() + (deadline_s or C.EPROC_PORTAL_TIMEOUT - 30)         # round 3: WALL clock (monotonic stops while the Mac sleeps)
    base = portal["base"].rstrip("/")
    if get is None:
        from curl_cffi import requests
        sess = requests.Session(impersonate="chrome")

        def get(url):
            t0 = time.time()
            try:
                r = sess.get(url, timeout=C.EPROC_REQUEST_TIMEOUT, verify=not portal.get("cert"))
                if str(r.url).lower().rstrip("/").endswith("/announcement.html") and not MAINT.search(r.text):
                    return r.status_code, "Portal Under Maintenance (redirected to /Announcement.html)"
                return r.status_code, r.text
            except Exception as e:  # noqa: BLE001  round 3: one failed page is an error record, never the end of the portal
                took = time.time() - t0
                if took > C.EPROC_REQUEST_TIMEOUT + C.SLEPT_REQUEST_MARGIN:
                    return "slept", f"{e.__class__.__name__} after {took:.0f} s wall clock: the Mac slept"
                return None, f"{e.__class__.__name__}: {str(e)[:80]}"
    out = dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[], partial=False)
    st_, html = get(base + ORG_PAGE)
    out["pages"] += 1
    if st_ != 200:
        out["errors"].append(f"org list {'failed: ' + str(html)[:100] if st_ in (None, 'slept') else 'http ' + str(st_)}")
        out["partial"] = True
        return out
    if is_maintenance(html):
        out["maintenance"] = True                           # NIC maintenance notice: not an error, not a failing streak
        return out
    orgs = parse_orgs(html)
    out["orgs"] = len(orgs)
    out["tender_count"] = sum(n for _, n, _ in orgs)
    seen = set()

    def crawl(href, chain, depth):
        url = href if href.startswith("http") else base + href if href.startswith("/") else base + "/nicgep/" + href
        pages = 0
        while url and pages < max_pages:
            if time.time() > deadline:
                out["partial"] = True
                out["errors"].append("portal time budget hit")
                return
            time.sleep(pause)
            s2, h2 = get(url)
            out["pages"] += 1
            pages += 1
            if s2 == "slept":
                out["partial"] = True
                out["errors"].append(f"{chain}: {h2}")
                raise _Slept()
            if s2 == 200 and is_maintenance(h2):
                out["maintenance"] = True
                out["partial"] = True
                out["errors"].append(f"{chain}: portal went under maintenance during the read")
                return
            if s2 != 200:
                out["errors"].append(f"{chain}: {'failed ' + str(h2)[:80] if s2 is None else 'http ' + str(s2)}")
                out["partial"] = True
                return
            rows = parse_tenders(h2)
            if not rows and depth < 3:
                for nm, _n, hh in parse_orgs(h2):           # a 3-cell table on an org page = sub-organisations: recurse
                    crawl(hh, f"{chain}||{nm}", depth + 1)
                return
            new = 0
            for r in rows:
                key = r["tender_id"] or (r["title"] + r["closes_raw"])
                if key in seen:
                    continue
                seen.add(key)
                new += 1
                r["org"] = r["org"] or chain
                out["rows"].append(r)
            nxt = next_link(h2)
            if not nxt or new == 0:                          # no next page, or a page that adds nothing new (linkFwd repeating the last page)
                return
            url = nxt if nxt.startswith("http") else base + nxt
    try:
        for name, n, href in orgs:
            if n:
                crawl(href, name, 1)
    except _Slept:
        pass                                             # the Mac slept: keep what was read, stop this portal
    return out


class _Slept(Exception):
    pass


def closes_iso(raw):
    from .eligibility import parse_dates
    ds = parse_dates(raw or "")
    return ds[0] if ds else ""


def prefilter(row, portal, today):
    """Plain-code filter before Gemini. Returns '' (keep) or a reason. the operator 20 Nov: home or Hindi-belt tier only, services not goods/works, still open.
    the operator 21 Nov (after the validation run let 4,537 of 12,034 rows through, incl. 'Transportation of Sulphur'): the title must carry a SERVICE word,
    and a tender closing within MIN_DAYS_FOR_LEAD (3) days is skipped. Every raw row stays saved in data/eproc/<date>.jsonl with this decision."""
    from . import rules
    if not row.get("closes") or row["closes"] < today.isoformat():
        return "closed or no closing date"
    tier = portal.get("tier") or rules.stated_tier(portal.get("region", ""), "", "")
    if not tier:
        tier = rules.stated_tier(row.get("org", ""), "", row.get("title", ""))
    if tier == 3:
        return "outside footprint (tier 3)"
    if row["closes"] < (today + dt.timedelta(days=C.MIN_DAYS_FOR_LEAD)).isoformat():
        return f"closes within {C.MIN_DAYS_FOR_LEAD} days (too soon to bid)"          # the operator 21 Nov: never spend the cap on tomorrow's tenders
    t = row.get("title", "")
    if HINDI_GOODS.search(t) and not (SERVICE_STRONG.search(t) or HINDI_SERVICE.search(t)):
        return "goods / works / commercial words in the title: " + HINDI_GOODS.search(t).group(0)
    if HARD_GOODS.search(t):
        return "goods / works / commercial words in the title: " + HARD_GOODS.search(t).group(0).lower()
    if GOODS_WORKS.search(t) and not SERVICE_STRONG.search(t):    # a works word is overruled only by a strong service word ('community hall' is not one)
        return "goods / works / commercial words in the title: " + GOODS_WORKS.search(t).group(0).lower()
    if not SERVICE_HINT.search(t) and not HINDI_SERVICE.search(t):
        return "no service word in the title (awareness, training, camp, NGO, survey, ...)"   # the operator 21 Nov: positive service-word filter
    return ""


def to_card(row, portal):
    import hashlib
    key = row.get("tender_id") or hashlib.sha1((row["title"] + row.get("closes_raw", "")).encode()).hexdigest()[:12]   # stable across runs (never hash())
    return dict(id=f"{portal['name']}:{key}", title=row["title"], url=portal.get("list_url") or portal["base"].rstrip("/") + ORG_PAGE,
                closes=row.get("closes", ""), state=portal.get("region", ""), department=row.get("org", ""), source=portal["name"], value="", tags=[],
                tender_no=row.get("ref", ""), tender_id=row.get("tender_id", ""), src_kind="eproc",
                note=f"search Tender ID {row.get('tender_id')} on {portal['base']} (detail links on GePNIC are session-bound)")


def save_raw(date, portal, rows):
    os.makedirs(EPROC_DIR, exist_ok=True)
    with open(os.path.join(EPROC_DIR, f"{date}.jsonl"), "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(dict(r, portal=portal["name"]), ensure_ascii=False) + "\n")


def run_child(portal, timeout=None):
    """One portal in a child process with a hard wall-clock limit (tree killed on timeout). Returns the reader dict."""
    from .fetch_pages import kill_group
    timeout = timeout or C.EPROC_PORTAL_TIMEOUT
    proc = subprocess.Popen([sys.executable, "-m", "tradar.fetch_eproc", json.dumps(portal)], cwd=C.ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        return dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[f"portal child killed after {timeout}s"], partial=True)
    try:
        return json.loads(out)
    except Exception:  # noqa: BLE001
        return dict(rows=[], tender_count=0, orgs=0, pages=0, errors=["portal child gave no JSON"], partial=True)


def maint_line(st, n_maint, n_due, canary_down):
    """The ONE line shown when portals are in maintenance (round 7 item 1). '' when none."""
    m = st.get("eproc_maint") or {}
    if not n_maint:
        return ""
    since = m.get("since", "")
    try:
        since_txt = dt.date.fromisoformat(since).strftime("%-d %b")
    except ValueError:
        since_txt = since
    who = "NIC portals" if (canary_down or n_maint >= n_due) else f"{n_maint} of {n_due} portals"
    scope = "all India, " if canary_down else ""
    return f"E-proc: {who} under maintenance ({scope}since {since_txt}), will read when back"


def sweep(st, today, log=print, reader=None, stage_timeout=None, canary_get=None):
    """Stage 1b. Reads every DUE portal (in parallel, stage deadline), saves every raw row, pre-filters, returns (cards, per_portal report).
    `reader(portal)` -> reader dict (tests inject a fake). Health: a due portal with 0 rows, or rows far below its Tender Count, is LOUD."""
    import concurrent.futures as cf
    from .run import is_due
    portals = [p for p in json.load(open(EPROC_FILE)) if not p.get("retired")]
    # round 7 item 1: a portal that was in maintenance is read on the very next run even if its twice-weekly slot is not due (the backlog is about a week)
    due = [p for p in portals if is_due(p, st.setdefault("eproc", {}).get(p["name"], {}).get("last_ok"), today) or st["eproc"].get(p["name"], {}).get("maint")]
    reader = reader or run_child
    rep, cards = {}, []
    if not due:
        return cards, rep
    ex = cf.ThreadPoolExecutor(min(4, len(due)))
    futs = {ex.submit(reader, p): p for p in due}
    res = {}
    wall_deadline = time.time() + (stage_timeout or C.EPROC_STAGE_TIMEOUT)      # round 3: WALL-clock stage budget
    try:
        pending = set(futs)
        while pending and time.time() < wall_deadline:
            done, pending = cf.wait(pending, timeout=min(5, max(0.1, wall_deadline - time.time())), return_when=cf.FIRST_COMPLETED)
            for f in done:
                try:
                    res[futs[f]["name"]] = f.result()
                except Exception as e:  # noqa: BLE001
                    res[futs[f]["name"]] = dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[f"reader crashed: {e.__class__.__name__}"], partial=True)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    for p in due:
        r = res.get(p["name"]) or dict(rows=[], tender_count=0, orgs=0, pages=0, errors=["stage deadline hit"], partial=True)
        rows = r.get("rows") or []
        kept = 0
        for row in rows:
            row["closes"] = closes_iso(row.get("closes_raw"))
            row["filter"] = prefilter(row, p, today)
            if not row["filter"]:
                cards.append(to_card(row, p))
                kept += 1
        save_raw(today.isoformat(), p, rows)
        maint = bool(r.get("maintenance")) and not rows
        ok = bool(rows) and not r.get("partial") and (not r.get("tender_count") or len(rows) >= 0.9 * r["tender_count"])
        rep[p["name"]] = dict(maintenance=maint, rows=len(rows), tender_count=r.get("tender_count", 0), orgs=r.get("orgs", 0), pages=r.get("pages", 0), passed_filter=kept,
                              partial=bool(r.get("partial")), errors=r.get("errors", [])[:5], ok=ok,
                              filtered={k: v for k, v in _count(rows).items()})
        if ok:
            st["eproc"][p["name"]] = dict(last_ok=today.isoformat(), rows=len(rows), tender_count=r.get("tender_count", 0))
        elif maint:
            st["eproc"].setdefault(p["name"], {})["maint"] = True          # keeps last_ok; read again next run whatever the cadence
        elif p["name"] in st["eproc"]:
            st["eproc"][p["name"]].pop("maint", None)
        log(f"[eproc] {p['name']}: rows {len(rows)} / Tender Count {r.get('tender_count', 0)} | pass filter {kept} | "
            f"{'OK' if ok else 'MAINTENANCE (NIC notice page)' if maint else 'PROBLEM: ' + '; '.join(r.get('errors', [])[:2] or ['0 rows'])}")
    n_maint = sum(1 for r in rep.values() if r.get("maintenance"))
    any_ok = any(r["ok"] for r in rep.values())
    if n_maint:
        canary_down = canary(canary_get)                          # one request: is the central portal down too (= all India)?
        em = st.setdefault("eproc_maint", {})
        em.setdefault("since", today.isoformat())
        em["last_seen"] = today.isoformat()
        em["canary_down"] = bool(canary_down)
        st["eproc_status"] = dict(line=maint_line(st, n_maint, len(due), bool(canary_down)), maintenance=n_maint, due=len(due))
    else:
        st.pop("eproc_status", None)
        if any_ok and st.get("eproc_maint"):
            log(f"[eproc] portals are back after maintenance (since {st['eproc_maint'].get('since')})")
            st.pop("eproc_maint", None)
    return cards, rep


def _count(rows):
    out = {}
    for r in rows:
        k = (r.get("filter") or "kept").split(":")[0]
        out[k] = out.get(k, 0) + 1
    return out


def write_audit(today, rep, survivors_titles, path=None):
    """data/eproc/<date>-audit.md: rows read per portal, survivors of each filter, survivor titles (the main session checks it)."""
    os.makedirs(EPROC_DIR, exist_ok=True)
    p = path or os.path.join(EPROC_DIR, f"{today.isoformat()}-audit.md")
    lines = [f"# E-proc sweep audit {today.isoformat()}", "", "| portal | rows read | Tender Count | closed / no date | closes within 3 days | outside | goods/works | no service word | passed filter | partial | errors |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, r in rep.items():
        f = r.get("filtered", {})
        lines.append(f"| {name} | {r['rows']} | {r['tender_count']} | {f.get('closed or no closing date', 0)} | {f.get('closes within 3 days (too soon to bid)', 0)} | "
                     f"{f.get('outside footprint (tier 3)', 0)} | {f.get('goods / works / commercial words in the title', 0)} | "
                     f"{f.get('no service word in the title (awareness, training, camp, NGO, survey, ...)', 0)} | {r['passed_filter']} | {r['partial']} | {'; '.join(r['errors'])[:120]} |")
    lines += ["", "## Titles that passed the Python filter (go to Gemini, soonest closing first, cap C.CAP_EPROC_CARDS)", ""]
    lines += [f"- {t}" for t in survivors_titles]
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return p


if __name__ == "__main__":
    portal = json.loads(sys.argv[1])
    try:
        if portal.get("reader") == "sppp":
            from .fetch_sppp import read_sppp
            res = read_sppp(portal)
        else:
            res = read_gepnic(portal) if portal.get("reader", "gepnic") == "gepnic" else dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[f"reader {portal.get('reader')} not built"], partial=True)
    except Exception as e:  # noqa: BLE001
        res = dict(rows=[], tender_count=0, orgs=0, pages=0, errors=[f"reader crashed: {e.__class__.__name__}: {str(e)[:120]}"], partial=True)
    sys.stdout.write(json.dumps(res, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(0)
