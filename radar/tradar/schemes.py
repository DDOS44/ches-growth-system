"""Round 6 (S7): channel 3, schemes and programmes. A scheme store with cycle, who may apply, how, and the next window,
read weekly from public pages (and one hop to guideline documents). Read-only: nothing is submitted, no login.

  config/schemes.json   seed: names and public URLs only. NO facts are typed by hand.
  data/schemes.json     the store: per scheme the page hashes, the last record, the last read.
  Weekly: each page is read; if the text is unchanged since the last read there is NO model call; if new or changed, Hydrogen HIGH
  (`scheme`) fills the record with a verbatim quote per claim and Python verifies every quote (the discovery rule).
  A changed cycle / window / NGO role raises a 'scheme changed' alert with the old and new values.
  Schemes the discovery judge routed 'scheme_candidate' are adopted into the store (source: discovery).
Budget: `SCHEME_CALLS_PER_WEEK` model calls (separate from the discovery budget); the rest stay unread and are listed."""
import datetime as dt
import hashlib
import json
import os
import re

from . import config as C
from . import csr_companies as CC
from . import discovery as D
from . import discovery_read as DR
from . import gemini
from . import retry_rule as RR
from . import state as S

SEED_FILE = os.path.join(C.ROOT, "config", "schemes.json")
STORE_FILE = os.path.join(C.DATA, "schemes.json")
SCHEME_CALLS_PER_WEEK = 6
PER_CALL = 2
KINDS = ("govt_scheme", "foundation_programme", "portal", "policy", "other")
NGO_ROLE = ("ngo_can_apply", "ngo_partner_selected", "not_for_ngos", "not_stated")
QUOTE_FIELDS = ("ngo_role", "eligibility", "window", "how_to_apply")

SCHEME_TAIL = """
YOUR JOB (scheme reader): you see the TEXT of a government or programme page (and a document it links to). Fill the record for the scheme or programme it describes. You decide nothing about
whether CHES qualifies: you only report what the text says.
FIELDS (exactly as listed)
 name: the scheme or programme name as written
 body: the ministry, agency or foundation that runs it, as written, or ""
 kind: govt_scheme | foundation_programme | portal | policy | other
 ngo_role: ngo_can_apply (the text says NGOs, societies, trusts or voluntary organisations may apply or be funded) | ngo_partner_selected (NGOs take part only when the body selects or empanels them) | not_for_ngos | not_stated
 eligibility_text: at most 30 words on who is eligible, from the text, or ""
 cycle: open_now | rolling | annual | closed | not_stated
 next_window_text: the next or current application window / last date copied EXACTLY as written, or ""
 how_to_apply: at most 30 words (portal, form, email, post), from the text, or ""
 geography: as the text says, or ""
 ches_fit_note: at most 25 words on how CHES's work (health camps, screening, first aid, fire safety training, school health, disability, awareness, skills) could fit, or "none"
 quotes: an object with keys ngo_role, eligibility, window, how_to_apply. Each value is ONE sentence or phrase COPIED CHARACTER FOR CHARACTER from the text (at most 200 characters), or "" when the text does not say it.
RULES: every claim needs its quote; no exact quote means "" and the field becomes NOT VERIFIED. Never invent a date, an amount or an eligibility rule. A home page with no NGO route: ngo_role not_stated, window "".
OUTPUT: ONE JSON object, no markdown fences, exactly one entry per id given, same ids. Example:
{"results":[{"id":"s1","name":"Example Grant Scheme","body":"Ministry of X","kind":"govt_scheme","ngo_role":"ngo_can_apply","eligibility_text":"registered NGOs with three years of work","cycle":"annual",
 "next_window_text":"applications open 1 April to 30 April","how_to_apply":"apply on the ministry portal","geography":"pan India","ches_fit_note":"health screening component fits",
 "quotes":{"ngo_role":"registered NGOs may apply","eligibility":"NGOs with three years of work","window":"applications open 1 April to 30 April","how_to_apply":"apply on the ministry portal"}}]}
You have NO tools: do not try to read, write or run anything. Reply with the JSON object as plain text only.
"""


def brief():
    from . import facts
    return facts.prompt_block() + SCHEME_TAIL


def load_seed(path=None):
    d = S.read_json(path or SEED_FILE, None)
    if not d or not d.get("schemes"):
        raise ValueError("config/schemes.json missing or empty")
    ids = [s["id"] for s in d["schemes"]]
    if len(ids) != len(set(ids)):
        raise ValueError("config/schemes.json: duplicate id")
    for s in d["schemes"]:
        for u in s["urls"]:
            if not u["url"].startswith("http"):
                raise ValueError(f"schemes: bad url {u['url']}")
    return d["schemes"]


def load_store(path=None):
    d = S.read_json(path or STORE_FILE, {})
    d.setdefault("items", {})
    d.setdefault("last_run", "")
    return d


def check_quotes(rec, text):
    flat = DR._norm(text)
    q = rec.get("quotes") if isinstance(rec.get("quotes"), dict) else {}
    ok = {k: bool(str(q.get(k) or "").strip()) and DR._norm(str(q.get(k))) in flat for k in QUOTE_FIELDS}
    rec["quotes"] = {k: (str(q.get(k)).strip() if ok[k] else "") for k in QUOTE_FIELDS}
    rec["verified"] = ok
    if rec.get("ngo_role") not in ("not_stated", None) and not ok["ngo_role"]:
        rec["ngo_role"] = "NOT VERIFIED"
    if rec.get("eligibility_text") and not ok["eligibility"]:
        rec["eligibility_text"] = "NOT VERIFIED"
    if rec.get("next_window_text") and not (ok["window"] and DR._norm(rec["next_window_text"]) in flat):
        rec["next_window_text"] = "NOT VERIFIED"
    if rec.get("how_to_apply") and not ok["how_to_apply"]:
        rec["how_to_apply"] = "NOT VERIFIED"
    return rec


def read_batch(items, call=None, log=print):
    call = call or gemini.call
    body = "\n".join(f"=== id: {i['id']} | {i['name']} ===\n{DR.excerpt(i['text'])}\n=== END {i['id']} ===" for i in items)
    res = call(brief() + "\n" + body + "\n", "results", log=log, **({"level": "scheme"} if call is gemini.call else {}))
    by = {i["id"]: i for i in items}
    out = {}
    for x in res or []:
        if isinstance(x, dict) and str(x.get("id")) in by and x.get("kind") in KINDS:
            x["ngo_role"] = x.get("ngo_role") if x.get("ngo_role") in NGO_ROLE else "not_stated"
            x["cycle"] = x.get("cycle") if x.get("cycle") in DR.CYCLE else "not_stated"
            out[str(x["id"])] = check_quotes(x, by[str(x["id"])]["text"])
    return out


def window_date(rec):
    return CC.first_deadline({"deadline": rec.get("next_window_text", "")}) if rec.get("next_window_text") not in (None, "", "NOT VERIFIED") else None


def changed(old, new):
    """What differs in the fields a person acts on. Empty list = no alert."""
    diffs = []
    for k in ("cycle", "ngo_role", "next_window_text"):
        if (old or {}).get(k) not in (None, "NOT VERIFIED") and (old or {}).get(k) != new.get(k):
            diffs.append(dict(field=k, old=old.get(k), new=new.get(k)))
    return diffs


def adopt_candidates(opps, seeds, store):
    """Schemes the discovery judge found (routed scheme_candidate) join the store as source 'discovery'. Returns the adopted ids."""
    have = {D.canonical(u["url"]) for s in seeds for u in s["urls"]} | {D.canonical(it["urls"][0]["url"]) for it in store["items"].values() if it.get("urls")}
    out = []
    for cu, it in (opps or {}).get("items", {}).items():
        if it.get("routed") == "scheme_candidate" and cu not in have:
            sid = "disc_" + hashlib.sha1(cu.encode()).hexdigest()[:8]
            store["items"].setdefault(sid, dict(id=sid, name=it.get("funder") or it.get("what_funded", "")[:60] or cu, source="discovery",
                                                urls=[dict(url=it["url"], role="route_page", kind="pdf" if it["url"].lower().endswith(".pdf") else "page", public=True)], record=None, hashes={}))
            out.append(sid)
    return out


def failing_ids(store, today):
    """Scheme items with a page in a failing streak: read again on every daily run (round 7 item 7)."""
    return sorted(sid for sid, it in store.get("items", {}).items() if any(RR.retry_due(p, today) for p in (it.get("pages") or {}).values()))


def gone_pages(store, today):
    """Scheme pages failing 21+ days: dict(name, url, title, query) for the weekly Google search of the new address."""
    out = []
    for sid, it in store.get("items", {}).items():
        for url, p in (it.get("pages") or {}).items():
            if RR.state(p, today) == "gone":
                out.append(dict(name=it["name"], url=url, title=p.get("old_title") or it["name"], query=RR.gone_query(url, p.get("old_title") or it["name"])))
    return out


def run_week(today, seeds=None, store=None, opps=None, fetch_all=None, pdf_reader=None, call=None, budget=SCHEME_CALLS_PER_WEEK, log=print, only_ids=None, weekly=True):
    """weekly=False (round 7 item 7): a daily RETRY of the scheme items that have a failing page; at most 2 model calls; last_run is not moved."""
    seeds = seeds if seeds is not None else load_seed()
    store = store if store is not None else load_store()
    if not weekly:
        budget = min(budget, 2)
    for s in seeds:
        store["items"].setdefault(s["id"], dict(id=s["id"], name=s["name"], body=s.get("body", ""), source="seed", urls=s["urls"], record=None, hashes={}))
    adopted = adopt_candidates(opps, seeds, store)
    ready, unread, unchanged = [], [], []
    health = []
    for sid, it in store["items"].items():
        if only_ids is not None and sid not in only_ids:
            continue
        parts, hashes = [], {}
        pages = it.setdefault("pages", {})
        for u in it["urls"]:
            if not u.get("public", True):
                continue
            r = DR.deep_read(dict(url=u["url"]), fetch_all, pdf_reader)
            pg = pages.setdefault(u["url"], {})
            if r["text"]:
                parts.append(r["text"])
                hashes[u["url"]] = hashlib.sha256(r["text"].encode("utf-8")).hexdigest()[:16]
                RR.mark_ok(pg, today)
                pg["old_title"] = next((ln.strip()[:100] for ln in r["text"].splitlines() if len(ln.strip()) >= 8), "")
            else:
                unread.append(dict(id=sid, name=it["name"], url=u["url"], reason=r["error"]))
                RR.mark_fail(pg, today)
                line = RR.health_line(f"scheme page {it['name'][:50]} {u['url'][:70]}", pg, today, extra=f" - {str(r['error'])[:60]}")
                if line:
                    health.append(line)
        if not parts:
            it["last_error"] = "no page read"
            continue
        it["last_error"] = ""
        if it.get("record") and hashes == it.get("hashes"):
            unchanged.append(sid)
            it["last_read"] = today.isoformat()
            continue
        ready.append(dict(id=f"s{len(ready) + 1}", sid=sid, name=it["name"], text="\n\n".join(parts), hashes=hashes))
    alerts, calls, cut, judged = [], 0, [], 0
    for i in range(0, len(ready), PER_CALL):
        chunk = ready[i:i + PER_CALL]
        if calls >= budget:
            cut += [dict(id=c["sid"], name=c["name"], reason="weekly scheme-read budget used") for c in chunk]
            continue
        try:
            got = read_batch(chunk, call=call, log=log)
        except gemini.QuotaExhausted as e:
            log(f"[schemes] {e}")
            cut += [dict(id=c["sid"], name=c["name"], reason="Hydrogen quota reached") for c in ready[i:]]
            break
        calls += 1
        for c in chunk:
            rec = got.get(c["id"])
            if not rec:
                continue
            it = store["items"][c["sid"]]
            diffs = changed(it.get("record"), rec)
            if diffs:
                alerts.append(dict(id=c["sid"], name=it["name"], diffs=diffs, url=it["urls"][0]["url"]))
            it.update(record=rec, hashes=c["hashes"], last_read=today.isoformat())
            judged += 1
    upcoming = []
    for sid, it in store["items"].items():
        d = window_date(it.get("record") or {})
        if d and d >= today and (d - today).days <= 90:
            upcoming.append(dict(id=sid, name=it["name"], date=d.isoformat(), text=it["record"]["next_window_text"]))
    upcoming.sort(key=lambda x: x["date"])
    if weekly:
        store["last_run"] = today.isoformat()
    report = dict(health=health, date=today.isoformat(), schemes=len(store["items"]), read=len(ready) + len(unchanged), unchanged=len(unchanged), judged=judged, model_calls=calls, cut=cut,
                  unread=unread, alerts=alerts, upcoming=upcoming, adopted=adopted,
                  next_window=(f"{upcoming[0]['name'][:40]}: {upcoming[0]['text'][:50]}" if upcoming else ""))
    return report, store


def save(store, report, today):
    S.write_json(STORE_FILE, store)
    d = os.path.join(C.DATA, "runs", today.isoformat())
    os.makedirs(d, exist_ok=True)
    S.write_json(os.path.join(d, "schemes.json"), report)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Weekly scheme reads (round 6, S7). Read-only.")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    today = dt.date.today()
    if not a.run:
        for s in load_seed():
            print(s["id"], "|", s["name"], "|", s["urls"][0]["url"])
        raise SystemExit(0)
    from . import run as R
    if not R.acquire_lock():
        print("skip: the radar holds the lock right now")
        raise SystemExit(0)
    try:
        opps = DR.load_opps()
        rep, st = run_week(today, opps=opps)
        save(st, rep, today)
    finally:
        R.release_lock()
    print(json.dumps({k: v for k, v in rep.items() if k not in ("upcoming",)}, indent=1, ensure_ascii=False)[:3000])
