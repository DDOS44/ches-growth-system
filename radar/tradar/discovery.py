"""Round 6 (S5): web discovery of CSR and grant opportunities. Steps 1 to 7:

  1. vocabulary bank        config/discovery_vocab.json (English + Hindi), edited by hand
  2. operator templates     same file: quoted phrases, filetype:pdf, intitle:, inurl:, site:
  3. weekly query matrix    about 60 queries a week: 40% exploit (best yield so far), 60% explore (never run, spread over
                            templates and slot values, seeded by the ISO week so a re-run gives the same plan);
                            yield log data/discovery_queries.json (runs, results, new urls, relevant urls, yield)
  4. engines                Bing + DuckDuckGo through Scrapling (tradar/search_engines.py); SearXNG adapter exists, OFF.
                            A captcha or block stops that engine for the run and is a health note; never solved.
  5. harvest, canonicalise, dedupe   data/discovery_urls.json is the registry; known company routes, watched sources and
                            aggregator domains are never re-found
  6. code triage            Python drops junk with a stored reason (nothing leaves silently)
  7. model triage           Hydrogen LOW, 50 candidates per call, at most 20 calls a week. Candidates cut by the cap stay
                            pending (best first) and are listed in the day file.

Steps 8 to 12 (deep read, judge, store, route, add_link) are S6. Nothing here is sent anywhere and no page found here is
opened beyond the search result."""
import datetime as dt
import hashlib
import json
import os
import random
import re
import time
import urllib.parse

from . import config as C
from . import csr_companies as CC
from . import gemini
from . import search_engines as SE
from . import state as S

VOCAB_FILE = os.path.join(C.ROOT, "config", "discovery_vocab.json")
QUERIES_FILE = os.path.join(C.DATA, "discovery_queries.json")
URLS_FILE = os.path.join(C.DATA, "discovery_urls.json")
STATE_FILE = os.path.join(C.DATA, "discovery_state.json")

TRACKING = re.compile(r"(?i)^(utm_.*|fbclid|gclid|msclkid|igshid|mc_cid|mc_eid|ref|ref_src|source|spm|_ga|yclid)$")
DEVANAGARI = re.compile(r"[ऀ-ॿ]")


# ------------------------------------------------------------------ 1+2 vocabulary and templates
def load_vocab(path=None):
    v = S.read_json(path or VOCAB_FILE, None)
    if not v:
        raise ValueError("config/discovery_vocab.json missing: discovery cannot run without its vocabulary bank")
    validate_vocab(v)
    return v


def validate_vocab(v):
    """Fail loudly on a broken bank. Hindi must be real Devanagari (the first draft of a Hindi list once arrived garbled)."""
    for k in ("funder", "opportunity", "theme", "geo", "year", "docs", "domains", "templates", "hindi", "settings"):
        if k not in v:
            raise ValueError(f"vocab: missing '{k}'")
    for k in ("opportunity", "funder", "theme", "geo"):
        if not v["hindi"].get(k):
            raise ValueError(f"vocab: hindi.{k} is empty")
        for term in v["hindi"][k]:
            if not DEVANAGARI.search(term):
                raise ValueError(f"vocab: hindi.{k} term is not Devanagari: {term!r}")
    ids = [t["id"] for t in v["templates"]]
    if len(ids) != len(set(ids)):
        raise ValueError("vocab: duplicate template id")
    for t in v["templates"]:
        for slot in t["slots"]:
            if f"{{{slot}}}" not in t["pattern"]:
                raise ValueError(f"vocab: template {t['id']} slot {slot} not in its pattern")
    return v


def slot_values(v, slot):
    if slot.startswith("hi_"):
        return v["hindi"][slot[3:]]
    if slot == "domain":
        return v["domains"]
    return v[slot]


def build_matrix(v):
    """Every query the bank can make, as dict(q, template, slots). Deterministic order. Thousands of rows; only ~60 run a week."""
    rows = []
    for t in v["templates"]:
        vals = [slot_values(v, s) for s in t["slots"]]
        idx = [0] * len(vals)

        def rec(i, picked):
            if i == len(vals):
                q = t["pattern"]
                for s, val in zip(t["slots"], picked):
                    q = q.replace("{" + s + "}", val)
                rows.append(dict(q=re.sub(r"\s+", " ", q).strip(), template=t["id"], slots=dict(zip(t["slots"], picked)), lang=t["lang"]))
                return
            for val in vals[i]:
                rec(i + 1, picked + [val])
        rec(0, [])
    seen, out = set(), []
    for r in rows:
        if r["q"] not in seen:
            seen.add(r["q"])
            out.append(r)
    return out


def qkey(q):
    return hashlib.sha1(q.encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ 3 weekly plan + yield log
def load_queries(path=None):
    d = S.read_json(path or QUERIES_FILE, {})
    d.setdefault("queries", {})
    return d


def yield_of(rec):
    """Smoothed relevant-per-run, so one lucky run does not rule and an unlucky one does not bury a query."""
    return (rec.get("relevant", 0) + 0.5) / (rec.get("runs", 0) + 1)


def week_id(today):
    return "%d-W%02d" % today.isocalendar()[:2]


def dead_templates(qlog, v, today):
    """Round 7 item 2.5 (the operator): a Hindi template that found nothing relevant in 3 weeks is dropped. A template is judged only once it has run in 3 different
    weeks; the 3 most recent weeks of its yield log (qlog['tpl'][id][week] = {runs, relevant}) must all be zero. English templates are never dropped here."""
    need = v["settings"].get("hindi_dead_weeks", 3)
    dead = set()
    for t in v["templates"]:
        if t.get("lang") != "hi":
            continue
        wk = (qlog.get("tpl") or {}).get(t["id"], {})
        weeks = sorted(wk)[-need:]
        if len(weeks) >= need and sum(wk[w].get("relevant", 0) for w in weeks) == 0:
            dead.add(t["id"])
    return dead


def _pick(pool, slots, share, qlog, today, rng):
    """exploit: best smoothed yield among queries that ran before and are >= 7 days old (share of the slots); explore: never-run queries round-robin over templates."""
    if slots <= 0 or not pool:
        return []
    recs = qlog["queries"]
    ran = [(yield_of(recs[qkey(r["q"])]), r) for r in pool if qkey(r["q"]) in recs and recs[qkey(r["q"])].get("runs", 0) > 0]
    n_exploit = int(round(slots * share)) if ran else 0
    cooled = []
    for y, r in sorted(ran, key=lambda x: -x[0]):
        last = recs[qkey(r["q"])].get("last_run", "")
        if not last or (today - dt.date.fromisoformat(last)).days >= 7:
            cooled.append(r)
    exploit = cooled[:n_exploit]
    fresh = [r for r in pool if qkey(r["q"]) not in recs or recs[qkey(r["q"])].get("runs", 0) == 0]
    by_t = {}
    for r in fresh:
        by_t.setdefault(r["template"], []).append(r)
    for rows in by_t.values():
        rng.shuffle(rows)
    explore = []
    order = sorted(by_t)
    while len(exploit) + len(explore) < slots and any(by_t.values()):
        for tid in order:
            if by_t[tid] and len(exploit) + len(explore) < slots:
                explore.append(by_t[tid].pop())
    return [dict(r, why="exploit") for r in exploit] + [dict(r, why="explore") for r in explore]


def gone_queries(today, companies=None, cw=None, store=None, health=None, cap=5):
    """Round 7 item 7: pages that failed every day for 21+ days ('gone') get a Google search for their new address: `site:<domain>` plus the page's old title.
    Sources: company pages, scheme pages, watched notice-board pages. At most `cap` a week, they count inside the 60. Returns a list of query strings."""
    from . import company_watch as CW, retry_rule as RR, schemes as SC
    out = []
    companies = companies if companies is not None else CC.load()
    cw = cw if cw is not None else CW.load()
    out += [g["query"] for g in CW.gone_pages(cw, companies, today)]
    store = store if store is not None else SC.load_store()
    out += [g["query"] for g in SC.gone_pages(store, today)]
    h = health if health is not None else S.read_json(C.HEALTH_FILE, {"sources": {}})
    for k, e in (h.get("sources") or {}).items():
        if k.startswith("src:") and e.get("url") and RR.state(e, today) == "gone":
            out.append(RR.gone_query(e["url"], e.get("name") or ""))
    seen, res = set(), []
    for q in out:
        if q and q not in seen:
            seen.add(q)
            res.append(q)
    return res[:cap]


def plan_week(v, qlog, today, n=None, matrix=None, extra=None):
    """The ~60 queries for this week (round 7): the FIXED queries first (6 scheme searches + 3 login-only funders, they count inside the 60), then the matrix
    with Hindi capped at hindi_share (10% = 6 of 60, fixed Hindi included). Hindi templates that found nothing in 3 weeks are dropped. 40% of each pool is exploit
    (best yield, >= 7 days old), the rest explore (never run, round-robin over templates, shuffled by a seed from the ISO week: same week = same plan)."""
    st = v["settings"]
    n = n or st["queries_per_week"]
    matrix = matrix if matrix is not None else build_matrix(v)
    fixed = [dict(q=f["q"], template=f.get("template", "FIX"), slots={}, lang=f.get("lang", "en"), why="fixed", group=f.get("group", "")) for f in v.get("fixed_queries", [])]
    fixed += [dict(q=q, template="FIX-GONE", slots={}, lang="en", why="fixed", group="gone page: looking for the new address") for q in (extra or [])]      # item 7
    fixed = fixed[:n]
    week = week_id(today)
    dead = dead_templates(qlog, v, today)
    hi_cap = int(round(n * st.get("hindi_share", 0.10)))
    hi_slots = max(0, hi_cap - sum(1 for f in fixed if f["lang"] == "hi"))
    pool_hi = [r for r in matrix if r["lang"] == "hi" and r["template"] not in dead]
    pool_en = [r for r in matrix if r["lang"] != "hi"]
    hi_slots = min(hi_slots, len(pool_hi))
    en_slots = n - len(fixed) - hi_slots
    plan = fixed + _pick(pool_en, en_slots, st["exploit_share"], qlog, today, random.Random(week)) \
        + _pick(pool_hi, hi_slots, st["exploit_share"], qlog, today, random.Random(week + "-hi"))
    return plan


def update_yield(qlog, q, template, today, results, new, relevant=0):
    rec = qlog["queries"].setdefault(qkey(q), dict(q=q, template=template, runs=0, results=0, new=0, relevant=0, last_run=""))
    rec["runs"] += 1
    rec["results"] += results
    rec["new"] += new
    rec["relevant"] += relevant
    rec["last_run"] = today.isoformat()
    rec["yield"] = round(yield_of(rec), 3)
    tw = qlog.setdefault("tpl", {}).setdefault(template, {}).setdefault(week_id(today), dict(runs=0, relevant=0))      # round 7: yield per template per week
    tw["runs"] += 1
    tw["relevant"] += relevant


# ------------------------------------------------------------------ 5 canonicalise, known set, registry
def canonical(url):
    """One form per page: https, lower-case host without www, no tracking params or fragment, no index.html, no trailing slash."""
    try:
        p = urllib.parse.urlparse(url.strip())
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    host = re.sub(r"^www\d?\.", "", (p.hostname or "").lower())
    if p.port and p.port not in (80, 443):
        host += f":{p.port}"
    q = [(k, vv) for k, vv in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not TRACKING.match(k)]
    path = re.sub(r"/(index|default)\.(html?|aspx?|php)$", "/", p.path)
    path = path.rstrip("/") or ""
    return urllib.parse.urlunparse(("https", host, path, "", urllib.parse.urlencode(sorted(q)), ""))


def host_of(url):
    return re.sub(r"^www\d?\.", "", urllib.parse.urlparse(url).netloc.lower())


def known_urls(companies=None, sources=None):
    """Canonical URLs we already watch: company routes and notice-board sources. Never 'discovered' again."""
    known = set()
    for c in (companies if companies is not None else CC.load()):
        for u in c["urls"]:
            known.add(canonical(u["url"]))
    for s in (sources if sources is not None else S.read_json(os.path.join(C.ROOT, "config", "sources.json"), [])):
        known.add(canonical(s.get("url", "")))
    known.discard("")
    return known


def load_registry(path=None):
    d = S.read_json(path or URLS_FILE, {})
    d.setdefault("urls", {})
    return d


def domain_class(url, companies=None):
    h = host_of(url)
    if h.endswith((".gov.in", ".nic.in")) or h in ("csr.gov.in", "india.gov.in"):
        return "gov"
    if any(host_of(u["url"]) == h for c in (companies or []) for u in c["urls"]):
        return "company"
    if re.search(r"foundation|trust|fund", h):
        return "foundation"
    if re.search(r"news|times|hindu|express|mint|business|livemint|economictimes|csr(box|journal|world)", h):
        return "news"
    return "other"


def harvest(results_by_query, registry, known, today, skip_domains=()):
    """Merge search results into the registry. Returns (new_entries, per_query {q: (results, new)}). Known routes and skip-domains are counted, not stored."""
    new, per_q = [], {}
    for q, results in results_by_query.items():
        n_new = 0
        for r in results:
            cu = canonical(r["url"])
            if not cu:
                continue
            rec = registry["urls"].get(cu)
            hit = dict(q=q, engine=r.get("engine", ""), rank=r.get("rank", 0), date=today.isoformat())
            if rec:
                rec["last_seen"] = today.isoformat()
                rec["hits"] = (rec.get("hits", []) + [hit])[-12:]
                continue
            if cu in known:
                continue
            if any(host_of(cu) == d or host_of(cu).endswith("." + d) for d in skip_domains):
                registry["urls"][cu] = dict(first_seen=today.isoformat(), last_seen=today.isoformat(), title=r.get("title", "")[:200], snippet="", hits=[hit],
                                            status="dropped", drop_reason=f"skip domain ({host_of(cu)})")
                continue
            e = dict(url=r["url"], first_seen=today.isoformat(), last_seen=today.isoformat(), title=(r.get("title") or "")[:240], snippet=(r.get("snippet") or "")[:400],
                     hits=[hit], status="new")
            registry["urls"][cu] = e
            new.append(dict(e, canon=cu))
            n_new += 1
        per_q[q] = (len(results), n_new)
    return new, per_q


# ------------------------------------------------------------------ 6 code triage
def _terms(v):
    flat = lambda xs: [t.lower() for t in xs]  # noqa: E731
    opp = flat(v["opportunity"]) + flat(v["hindi"]["opportunity"]) + ["apply", "proposal", "grant", "tender", "rfp", "eoi", "empanel", "call for", "invite", "selection of", "operationalisation of", "operationalization of"]
    fun = flat(v["funder"]) + flat(v["hindi"]["funder"]) + ["csr", "foundation", "trust", "ngo", "ngos", "non-governmental", "voluntary organisation", "society", "npo", "npos", "cso", "csos", "civil society", "implementing partner"]
    thm = flat(v["theme"]) + flat(v["hindi"]["theme"]) + ["health", "education", "skill", "women", "disab", "nutrition", "sanitation", "swasthya"]
    return opp, fun, thm


JOB_WORDS = re.compile(r"(?i)\b(recruitment|vacancy|vacancies|walk-?in|hiring|jobs?|career|apply for the post|admit card|result)\b")


def code_triage(entry, v, companies=None):
    """Return dict(keep, reason, cls, score). Python only; every drop has a stored reason."""
    url = entry["url"]
    ext = re.search(r"\.([a-z0-9]{2,5})(?:$|\?)", urllib.parse.urlparse(url).path.lower())
    if ext and ext.group(1) in v.get("skip_extensions", []):
        return dict(keep=False, reason=f"file type .{ext.group(1)} is not a call or a guideline", cls="", score=0)
    text = f"{entry.get('title', '')} {entry.get('snippet', '')} {url}".lower()
    opp, fun, thm = _terms(v)
    h_opp = [t for t in opp if t in text]
    h_fun = [t for t in fun if t in text]
    h_thm = [t for t in thm if t in text]
    if JOB_WORDS.search(entry.get("title", "")) and not any(t in text for t in ("csr", "ngo", "grant", "proposal")):
        return dict(keep=False, reason="job or exam notice, no CSR / NGO / grant word", cls="", score=0)
    if not (h_opp or h_fun):
        return dict(keep=False, reason="no CSR, NGO, grant or call word in title, snippet or link", cls="", score=0)
    cls = domain_class(url, companies)
    score = (3 if any(t in entry.get("title", "").lower() for t in opp) else 0) + (2 if h_fun else 0) + (1 if h_thm else 0) \
        + (1 if url.lower().split("?")[0].endswith(".pdf") else 0) + (2 if cls in ("gov", "company", "foundation") else 0) \
        + (2 if re.search(r"20(2[6-9])[-/ ]?(\d{2})?", text) else 0) + (1 if DEVANAGARI.search(text) else 0)
    return dict(keep=True, reason="", cls=cls, score=score)


# ------------------------------------------------------------------ 7 model triage (Hydrogen low)
from . import facts  # noqa: E402

TRIAGE_KINDS = ("open_call", "csr_route", "scheme", "policy", "news", "other")
TRIAGE_REL = ("yes", "maybe", "no")

TRIAGE_TAIL = """
YOUR JOB (discovery triage): you see SEARCH RESULTS (title, short snippet, link, a domain class). You have NOT opened the pages. For EACH result decide whether a person at CHES
should open it, from the title and snippet alone.
LABELS (exactly one per field)
 relevance: yes = it looks like a live or recurring way for an NGO to get CSR money, a grant, an empanelment, a scheme window or an open call that CHES's work could fit
            maybe = it might be, or it is about how a company, PSU or foundation funds NGOs, or a CSR policy or guideline, or a government scheme or guideline document
            no = clearly not: a job notice, a sales page, a news story with no way to apply and no funder route, something outside health, education, awareness, disability or skills for NGOs, a page for companies not NGOs
 kind: open_call = a call, RFP, EOI or application window | csr_route = a funder page about how NGOs apply | scheme = a government scheme, mission or grant programme | policy = a CSR policy or guideline document | news = an article | other
 funder: the company, PSU, foundation or government body named in the title or snippet, or "" if none is named
 why: at most 20 words, using ONLY words from the title or snippet. Never invent a deadline, an amount or an eligibility rule.
UNCERTAINTY: when unsure, choose "maybe". Never choose "no" because the snippet is short or the title is vague: a later step reads the real page. Say NOT VERIFIED in why when you are guessing.
OUTPUT: ONE JSON object, no markdown fences, exactly one entry per id given, same ids. Example with two results:
{"results":[{"id":"r7","relevance":"yes","kind":"open_call","funder":"NTPC","why":"EOI inviting NGOs for health camps near Dadri, last date given in title"},
 {"id":"r8","relevance":"no","kind":"other","funder":"","why":"job vacancy notice, no NGO or CSR route"}]}
You have NO tools: do not try to read, write or run anything. Reply with the JSON object as plain text only.
"""


def triage_brief():
    return facts.prompt_block() + TRIAGE_TAIL


def _lv(call, level):
    return {"level": level} if call is gemini.call else {}


def model_triage(cands, max_calls, batch=50, call=None, log=print):
    """Label candidates 50 per call, at most max_calls calls. Returns (labels {canon: label}, cut [canon], quota_hit, calls_used).
    A candidate the model did not label stays pending (absent from labels); one cut by the cap is listed in `cut`. Never dropped silently."""
    call = call or gemini.call
    labels, cut, calls, quota = {}, [], 0, False
    for i in range(0, len(cands), batch):
        chunk = cands[i:i + batch]
        if calls >= max_calls:
            cut += [c["canon"] for c in chunk]
            continue
        body = "\n".join(f"id: {c['id']}\n  title: {c['title'][:200]}\n  snippet: {c['snippet'][:260]}\n  link: {c['url'][:160]} | class: {c.get('cls', '')}" for c in chunk)
        try:
            res = call(triage_brief() + "\n=== RESULTS ===\n" + body + "\n=== END ===\n", "results", log=log, **_lv(call, "discovery_triage"))
        except gemini.QuotaExhausted as e:
            log(f"[discovery] {e}")
            quota = True
            cut += [c["canon"] for c in cands[i:]]
            break
        calls += 1
        if not res:
            continue
        by_id = {c["id"]: c for c in chunk}
        for x in res:
            if isinstance(x, dict) and str(x.get("id")) in by_id and x.get("relevance") in TRIAGE_REL and x.get("kind") in TRIAGE_KINDS:
                labels[by_id[str(x["id"])]["canon"]] = dict(relevance=x["relevance"], kind=x["kind"], funder=str(x.get("funder") or "")[:80], why=str(x.get("why") or "")[:200])
    return labels, cut, quota, calls


# ------------------------------------------------------------------ the weekly run
def due(ds, today, force=False):
    """Weekly rule (first run on Saturday or later in the ISO week), PLUS: a week whose query plan is only part-done is due on every run until it is finished
    (round 7: the 60 queries are spread over several daily runs by the slice time budget)."""
    from . import company_watch as CW
    if (ds.get("week") or {}).get("plan"):
        return True
    return CW.due(dict(last_sweep=ds.get("last_run", "")), today, force)


MIN_QUALITY_QUERIES = 6                          # an engine answering this many queries ...
MIN_KEEP_RATE = 0.15                             # ... with fewer than this share of relevant-looking results is degraded: stopped, with a health note


def _triage_entry(g):
    """A Google /goto link is random text: relevance is judged on title + snippet only (a base64 link could contain 'ngo' by chance)."""
    return dict(url="" if g.get("goto") else g["url"], title=g.get("title", ""), snippet=g.get("snippet", ""))


def save_block_page(engine, ex, today):
    """The text of the page that blocked us, kept for diagnosis (data/discovery_blocks/<engine>-<date>.txt). Never solved, never retried."""
    try:
        d = os.path.join(C.DATA, "discovery_blocks")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{engine}-{today.isoformat()}.txt"), "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {ex}\n{getattr(ex, 'page', '')}\n\n")
    except OSError:
        pass


def engine_state(ds, e, today, wid):
    """'' when the engine may run now; else the reason it is stopped. Round 7: a blocked Google/Bing is stopped for the whole week, Brave for the day on a
    429 and for the week after 3 days in a row of 429. Stopped = never retried, never solved."""
    b = (ds.get("engine_block") or {}).get(e)
    if b and b.get("week") == wid:
        return b["reason"]
    p = (ds.get("engine_pause") or {}).get(e)
    if p and p.get("date") == today.isoformat():
        return p["reason"]
    return ""


def google_gate(ds, today, st, now=None):
    """'' when Google may be asked now; else why not. Round 8: never before its block expires, at most google_daily_cap queries a day, spaced google_min_spacing_minutes apart."""
    import datetime as _dt
    nb = ds.get("google_not_before")
    if nb and today.isoformat() < nb:
        return f"Google was blocked; not asked again before {nb}"
    n = (ds.get("google_asked") or {}).get(today.isoformat(), 0)
    if n >= st.get("google_daily_cap", 3):
        return f"Google daily cap of {st.get('google_daily_cap', 3)} queries reached"
    last = ds.get("google_last")
    if last and now is not None:
        try:
            if (now - _dt.datetime.fromisoformat(last)).total_seconds() < st.get("google_min_spacing_minutes", 120) * 60:
                return "Google asked recently; spaced out"
        except ValueError:
            pass
    return ""


def google_asked(ds, today, now=None):
    a = ds.setdefault("google_asked", {})
    a[today.isoformat()] = a.get(today.isoformat(), 0) + 1
    for d in sorted(a)[:-7]:
        a.pop(d)
    ds["google_last"] = (now or dt.datetime.now()).isoformat(timespec="seconds")


def record_block(ds, e, reason, today, wid, st=None):
    """Returns the health note for this block."""
    if e == "google_browser":                                     # round 8: a Google block pauses it for google_pause_days; the SECOND block in a week turns it off for the week
        st = st or {}
        gb = ds.setdefault("google_blocks", {})
        gb[wid] = sorted(set(gb.get(wid, []) + [today.isoformat()]))
        until = (today + dt.timedelta(days=st.get("google_pause_days", 3))).isoformat()
        ds["google_not_before"] = until
        if len(gb[wid]) >= st.get("google_blocks_max_per_week", 2):
            ds.setdefault("engine_block", {})[e] = dict(week=wid, reason=f"blocked {len(gb[wid])} times this week")
            return f"search engine {e} OFF for the week: blocked {len(gb[wid])} times ({reason}); never solved, never retried"
        return f"search engine {e} blocked ({reason}); paused until {until}, then at most {st.get('google_daily_cap', 3)} queries a day; never solved"
    if e == "brave_browser" and "429" in reason:
        days = sorted(set((ds.setdefault("brave_429", [])) + [today.isoformat()]))[-7:]
        ds["brave_429"] = days
        last3 = [dt.date.fromisoformat(d) for d in days[-3:]]
        if len(last3) == 3 and (last3[2] - last3[0]).days == 2 and (last3[1] - last3[0]).days == 1:
            ds.setdefault("engine_block", {})[e] = dict(week=wid, reason="429 three days in a row")
            return f"search engine {e} stopped for the WEEK: it answered 429 three days in a row"
        ds.setdefault("engine_pause", {})[e] = dict(date=today.isoformat(), reason=reason)
        return f"search engine {e} stopped for today: {reason}"
    ds.setdefault("engine_block", {})[e] = dict(week=wid, reason=reason)
    return f"search engine {e} stopped for the WEEK: {reason}"


def run_week(today, vocab=None, qlog=None, registry=None, ds=None, companies=None, known=None, search=None, call=None, sleep=time.sleep, log=print,
             plan=None, engines=None, read=True, fetch_all=None, pdf_reader=None, opps=None, deadline=None, resolver=None, persist=None):
    """One weekly discovery run (round 7: in slices). Returns (report, qlog, registry, ds). The caller saves them (one writer).
    The week's plan is fixed when the week starts and kept in ds['week']; each call runs queries until `deadline` (wall clock) and saves its place after every
    query. When the plan is finished the harvest, triage, deep read and judge run once and ds['last_run'] is set. A part-done call returns report['partial']."""
    v = vocab or load_vocab()
    st = v["settings"]
    qlog = qlog if qlog is not None else load_queries()
    registry = registry if registry is not None else load_registry()
    ds = ds if ds is not None else S.read_json(STATE_FILE, {})
    companies = companies if companies is not None else CC.load()
    known = known if known is not None else known_urls(companies)
    real_search = search is None or search is SE.search
    search = search or SE.search
    resolver = resolver or SE.resolve_goto
    engs = [e for e in (engines or st["engines"]) if e != "searxng" or st.get("searxng_enabled")]
    if st.get("searxng_enabled") and "searxng" not in engs:
        engs.append("searxng")
    wid = week_id(today)
    wk = ds.get("week")
    if not wk or not wk.get("plan"):
        pl = plan if plan is not None else plan_week(v, qlog, today, extra=gone_queries(today, companies))
        wk = dict(id=wid, started=today.isoformat(), plan=pl, next=0, results={}, engine_n={e: 0 for e in engs}, q_seen={e: [0, 0, 0] for e in engs},
                  health=[], unresolved=[])
        ds["week"] = wk
    wid = wk["id"]
    plan = wk["plan"]
    health = wk["health"]
    results_by_q, engine_n, q_seen = wk["results"], wk["engine_n"], wk["q_seen"]
    for e in engs:
        engine_n.setdefault(e, 0)
        q_seen.setdefault(e, [0, 0, 0])
    stopped = {e: engine_state(ds, e, today, wid) for e in engs if engine_state(ds, e, today, wid)}
    every = st.get("engine_every") or {}
    uses_browser = real_search and any(e.endswith("_browser") for e in engs)
    from contextlib import nullcontext
    session = SE.BrowserSession() if uses_browser else nullcontext()
    try:
        with session as bs:
            if uses_browser:
                SE.BROWSER[0] = bs
            while wk["next"] < len(plan):
                if deadline and time.time() > deadline:
                    break
                i, qr = wk["next"], plan[wk["next"]]
                live = [e for e in engs if e not in stopped]
                if not live:
                    note = "every search engine is blocked; discovery paused for this run (no captcha is ever solved)"
                    if note not in health:
                        health.append(note)
                    break
                res, asked = [], False
                for k, e in enumerate(live):
                    if e in stopped:
                        continue                                  # blocked a moment ago on this very query
                    if asked and every and (i + k) % every.get(e, 1) != 0:
                        continue                                  # Brave every query; Bing every 3rd; Google only through its gate; the first engine that answers is the primary
                    if e == "google_browser" and real_search and google_gate(ds, today, st, dt.datetime.now()):
                        continue                                  # not blocked, just not allowed yet (cap, spacing or pause): skipped quietly
                    try:
                        got = search(e, qr["q"], count=st["results_per_query"], searxng_url=st.get("searxng_url", ""))
                        engine_n[e] += 1
                        asked = True
                        if e == "google_browser" and real_search:
                            google_asked(ds, today)
                        qs_ = q_seen[e]
                        qs_[0] += 1
                        qs_[1] += len(got)
                        keep = []
                        for g in got:
                            ok = code_triage(_triage_entry(g), v, companies)["keep"]
                            qs_[2] += 1 if ok else 0
                            if g.get("goto"):
                                if not ok:
                                    wk["unresolved"].append(dict(title=g.get("title", "")[:160], snippet=g.get("snippet", "")[:160], query=qr["q"], engine=e,
                                                                 reason="no CSR, NGO, grant or call word in title or snippet (link not resolved)"))
                                    continue
                                sleep(st.get("resolve_pause_seconds", 1.5) * (0.7 + random.random() * 0.6))
                                real = resolver(g["url"])
                                if not real:
                                    wk["unresolved"].append(dict(title=g.get("title", "")[:160], snippet="", query=qr["q"], engine=e, reason="Google redirect did not resolve"))
                                    continue
                                g = dict(g, url=real, goto=False)
                            keep.append(g)
                        res += keep
                        if qs_[0] >= MIN_QUALITY_QUERIES and qs_[1] and qs_[2] / qs_[1] < MIN_KEEP_RATE:
                            stopped[e] = f"returns off-topic results ({qs_[2]} of {qs_[1]} pass the relevance test after {qs_[0]} queries)"
                            health.append(f"search engine {e} stopped for this run: {stopped[e]}")
                    except SE.Blocked as ex:
                        stopped[e] = str(ex)
                        if real_search:
                            save_block_page(e, ex, today)
                        health.append(record_block(ds, e, str(ex), today, wid, st) if real_search else f"search engine {e} stopped for this run: {ex}")
                    except Exception as ex:  # noqa: BLE001
                        health.append(f"search engine {e} failed on one query ({ex.__class__.__name__}: {str(ex)[:80]})")
                    if e.endswith("_browser") and real_search:
                        lo, hi = (st.get("gap_seconds") or {}).get(e) or (st.get("gap_min_seconds", 45), st.get("gap_max_seconds", 120))
                        sleep(random.uniform(lo, hi))
                    else:
                        sleep(st["pause_seconds"] + random.random() * 2)
                results_by_q[qr["q"]] = res
                wk["next"] += 1
                if persist:
                    persist(ds)
    finally:
        SE.BROWSER[0] = None
    ds["engines_stopped"] = stopped
    if wk["next"] < len(plan):                                    # part-done week: save the place, no triage yet
        report = dict(date=today.isoformat(), partial=True, queries_done=wk["next"], queries=len(plan), engine_requests=dict(engine_n), health=list(health), stopped=dict(stopped),
                      results=sum(len(r) for r in results_by_q.values()), new_urls=0, code_dropped=0, triaged=0, yes=0, maybe=0, no=0, model_calls=0, cut=[], found=[], dropped=[], read=None,
                      line=f"{wk['next']}/{len(plan)} queries done, continues on the next run")
        return report, qlog, registry, ds
    new, per_q = harvest(results_by_q, registry, known, today, v.get("skip_domains", ()))
    # 6. code triage over new + anything still waiting
    waiting = [dict(e, canon=k) for k, e in registry["urls"].items() if e.get("status") in ("new", "pending_model")]
    cands, dropped = [], []
    for e in waiting:
        t = code_triage(e, v, companies)
        rec = registry["urls"][e["canon"]]
        if not t["keep"]:
            rec.update(status="dropped", drop_reason=t["reason"])
            dropped.append(dict(url=e["url"], title=e["title"], reason=t["reason"]))
        else:
            rec.update(status="pending_model", cls=t["cls"], score=t["score"])
            cands.append(dict(canon=e["canon"], url=e["url"], title=e["title"], snippet=e["snippet"], cls=t["cls"], score=t["score"]))
    cands.sort(key=lambda c: (-c["score"], c["canon"]))
    for n, c in enumerate(cands, 1):
        c["id"] = f"r{n}"
    # 7. model triage
    total_budget = st["max_model_calls_per_week"]
    triage_cap = max(1, total_budget - st.get("judge_reserve", 8))        # triage may use all but the judge reserve; what it leaves flows to the judge
    labels, cut, quota, calls = model_triage(cands, triage_cap, st["triage_batch"], call=call, log=log)
    found = []
    for cu, lab in labels.items():
        rec = registry["urls"][cu]
        rec.update(triage=dict(lab, date=today.isoformat()), status="to_read" if lab["relevance"] in ("yes", "maybe") else "dropped",
                   drop_reason="" if lab["relevance"] in ("yes", "maybe") else f"model triage: no ({lab['why'][:80]})")
        if lab["relevance"] in ("yes", "maybe"):
            found.append(dict(url=rec["url"], title=rec["title"], snippet=rec["snippet"], cls=rec.get("cls", ""), **lab))
    cut_rows = [dict(url=registry["urls"][cu]["url"], title=registry["urls"][cu]["title"], score=registry["urls"][cu].get("score", 0)) for cu in cut]
    if quota:
        health.append("Hydrogen quota reached during discovery triage: the rest stay pending for next week")
    # yield log: relevant = new urls from this query that triage kept
    rel_by_q = {}
    for cu, lab in labels.items():
        if lab["relevance"] in ("yes", "maybe"):
            for h in registry["urls"][cu]["hits"]:
                if h["date"] == today.isoformat():
                    rel_by_q[h["q"]] = rel_by_q.get(h["q"], 0) + 1
    for qr in plan:
        if qr["q"] in per_q:
            r, n = per_q[qr["q"]]
            update_yield(qlog, qr["q"], qr["template"], today, r, n, rel_by_q.get(qr["q"], 0))
    read_rep, opps_out = None, opps
    if read and not quota:
        from . import add_link as AL, discovery_read as DR
        inbox_rows = AL.register_inbox(registry, today, companies)             # forwarded links first (source inbox)
        read_rep, opps_out = DR.process(registry, today, max(0, total_budget - calls), companies, fetch_all=fetch_all, pdf_reader=pdf_reader, call=call, log=log, opps=opps)
        AL.finish_inbox(inbox_rows, {c: AL.outcome_of(c, s, registry, opps_out) for _, c, s in inbox_rows}, today)
        calls += read_rep["model_calls"]
    ds["last_run"] = today.isoformat()
    ds["engines_stopped"] = stopped
    unresolved = wk.get("unresolved", [])
    ds.pop("week", None)                                          # the week is finished: next Saturday starts a new plan
    report = dict(date=today.isoformat(), queries=len(plan), engine_requests=engine_n, results=sum(len(r) for r in results_by_q.values()), new_urls=len(new),
                  code_dropped=len(dropped), triaged=len(labels), yes=sum(1 for x in labels.values() if x["relevance"] == "yes"),
                  maybe=sum(1 for x in labels.values() if x["relevance"] == "maybe"), no=sum(1 for x in labels.values() if x["relevance"] == "no"),
                  model_calls=calls, cut=cut_rows, found=found, dropped=dropped, health=health, stopped=stopped,
                  line=f"{len(plan)} queries, {sum(engine_n.values())} searches, {len(new)} new links, {calls} model calls", read=read_rep)
    report["model_calls"] = calls
    report["opps"] = opps_out
    report["unresolved"] = len(unresolved)
    report["dropped"] = report["dropped"] + [dict(url="", title=u["title"], reason=u["reason"]) for u in unresolved]      # nothing leaves silently
    return report, qlog, registry, ds


def live_test_queries(v, today):
    """Round 7 item 2.6: 10 queries, 8 English (one per template T1-T7 + the first fixed scheme query) and 2 Hindi (T8, T9). From the real week plan, so the test
    asks what the radar really asks."""
    plan = plan_week(v, {"queries": {}}, today)
    by_t = {}
    for r in plan:
        by_t.setdefault(r["template"], r)
    picked = [by_t[t] for t in ("T1", "T2", "T3", "T4", "T5", "T6", "T7") if t in by_t] + [by_t["FIX-S1"]] + [by_t[t] for t in ("T8", "T9") if t in by_t]
    return picked


def live_test(today, v=None, probes=None, sleep=time.sleep, log=print, search=None, resolver=None, out_path=None):
    """READ-ONLY live test of the browser route: nothing is written to the registry, the yield log or the discovery state. Round 8: Brave asks all 10 queries (one every 2 to 3
    minutes); Bing is probed on 2 of them with the plain query; Google is asked ONLY if its gate allows (it does not before its block expires). Per query: results, how many pass the
    relevance test, the top 3 relevant titles with RESOLVED urls, and up to 5 REJECTED titles so a human can judge whether the test is too strict."""
    v = v or load_vocab()
    st = v["settings"]
    qs = live_test_queries(v, today)
    probes = probes if probes is not None else {"bing_browser": [0, 7]}
    search = search or SE.search
    resolver = resolver or SE.resolve_goto
    rows, blocked = [], {}
    companies = CC.load_effective() if hasattr(CC, "load_effective") else CC.load()
    ds = S.read_json(STATE_FILE, {})
    from contextlib import nullcontext
    cm = SE.BrowserSession() if search is SE.search else nullcontext()
    with cm as bs:
        if search is SE.search:
            SE.BROWSER[0] = bs
        try:
            jobs = [("brave_browser", i, q) for i, q in enumerate(qs)] + [(e, i, qs[i]) for e, idx in probes.items() for i in idx]
            jobs.sort(key=lambda j: (j[1], ("brave_browser", "google_browser", "bing_browser").index(j[0])))
            for e, i, qr in jobs:
                if e in blocked:
                    rows.append(dict(engine=e, query=qr["q"], template=qr["template"], lang=qr["lang"], status=f"skipped, engine stopped: {blocked[e]}", results=0, relevant=0, top=[], rejected=[]))
                    continue
                if e == "google_browser" and google_gate(ds, today, st):
                    continue
                try:
                    got = search(e, qr["q"], count=st["results_per_query"])
                    keep, rej = [], []
                    for g in got:
                        (keep if code_triage(_triage_entry(g), v, companies)["keep"] else rej).append(g)
                    top = []
                    for g in keep[:3]:
                        url = g["url"]
                        if g.get("goto"):
                            sleep(st.get("resolve_pause_seconds", 1.5) * (0.7 + random.random() * 0.6))
                            url = resolver(g["url"]) or "(did not resolve)"
                        top.append(dict(title=g["title"], url=url))
                    rows.append(dict(engine=e, query=qr["q"], template=qr["template"], lang=qr["lang"], status="ok", results=len(got), relevant=len(keep), top=top,
                                     rejected=[g["title"][:110] for g in rej[:5]]))
                except SE.Blocked as ex:
                    blocked[e] = str(ex)
                    if search is SE.search:
                        save_block_page(e, ex, today)
                    rows.append(dict(engine=e, query=qr["q"], template=qr["template"], lang=qr["lang"], status=f"BLOCKED: {ex}", results=0, relevant=0, top=[], rejected=[], block_page=getattr(ex, "page", "")[:400]))
                except Exception as ex:  # noqa: BLE001
                    rows.append(dict(engine=e, query=qr["q"], template=qr["template"], lang=qr["lang"], status=f"failed: {ex.__class__.__name__}: {str(ex)[:80]}", results=0, relevant=0, top=[], rejected=[]))
                log(f"[live-test] {e} | {qr['q'][:70]} | {rows[-1]['status']} | results {rows[-1]['results']} relevant {rows[-1]['relevant']}")
                lo, hi = (st.get("gap_seconds") or {}).get(e) or (st.get("gap_min_seconds", 45), st.get("gap_max_seconds", 120))
                sleep(random.uniform(lo, hi))
        finally:
            SE.BROWSER[0] = None
    tot = sum(r["results"] for r in rows)
    rel = sum(r["relevant"] for r in rows)
    rep = dict(date=today.isoformat(), rows=rows, blocked=blocked, results=tot, relevant=rel, share=round(rel / tot, 3) if tot else 0.0)
    if out_path:
        S.write_json(out_path, rep)
    return rep


def save_all(report, qlog, registry, ds, today):
    S.write_json(QUERIES_FILE, qlog)
    S.write_json(URLS_FILE, registry)
    S.write_json(STATE_FILE, ds)
    d = os.path.join(C.DATA, "runs", today.isoformat())
    os.makedirs(d, exist_ok=True)
    S.write_json(os.path.join(d, "discovery.json"), {k: v for k, v in report.items() if k not in ("dropped", "cut", "opps")})
    if report.get("opps") is not None:
        S.write_json(os.path.join(C.DATA, "opportunities.json"), report["opps"])
    S.write_json(os.path.join(d, "discovery_dropped.json"), report["dropped"])      # every code-triage drop, with its reason
    S.write_json(os.path.join(d, "discovery_cut.json"), report["cut"])              # every candidate cut by the weekly model-call cap (they stay pending)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Web discovery (round 6, S5).")
    ap.add_argument("--plan", action="store_true", help="print this week's query plan and the Hindi list; run nothing")
    ap.add_argument("--run", action="store_true", help="LIVE: run the weekly discovery (needs the operator's OK on the Hindi list first)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--live-test", action="store_true", help="round 7: READ-ONLY test of the browser route, 10 queries; writes data/discovery_live_test_<date>.json only")
    a = ap.parse_args()
    v = load_vocab()
    today = dt.date.today()
    if a.live_test:
        rep = live_test(today, v, out_path=os.path.join(C.DATA, f"discovery_live_test_{today.isoformat()}.json"))
        print(json.dumps(rep, indent=1, ensure_ascii=False))
        raise SystemExit(0)
    if a.plan or not a.run:
        pl = plan_week(v, load_queries(), today)
        print(f"{len(build_matrix(v))} queries in the bank; this week's plan ({len(pl)}):")
        for r in pl:
            print(f"  [{r['template']} {r['why']}] {r['q']}")
        raise SystemExit(0)
    ds0 = S.read_json(STATE_FILE, {})
    if not due(ds0, today, a.force):
        print("not due (weekly rule); use --force")
        raise SystemExit(0)
    from . import run as R
    if not R.acquire_lock():
        print("skip: the radar holds the lock right now")
        raise SystemExit(0)
    try:
        rep, ql, rg, ds1 = run_week(today)
        save_all(rep, ql, rg, ds1, today)
    finally:
        R.release_lock()
    print(json.dumps({k: v2 for k, v2 in rep.items() if k in ("queries", "engine_requests", "results", "new_urls", "code_dropped", "triaged", "yes", "maybe", "no", "model_calls", "health")}, indent=1, ensure_ascii=False))
