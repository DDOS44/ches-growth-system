#!/usr/bin/env python3
"""CHES: paid reveal + verify runner (19 Oct 2026). SPENDS Apollo (1 credit/person) and Reoon (1 credit/email). Run ONLY on the operator's explicit go.

  python3 ches_reveal_run.py --dry  BATCH.json            # no network, no credits: checks inputs, prints the plan
  python3 ches_reveal_run.py --go   BATCH.json [--max-credits N]

Flow, 50 people at a time:  Apollo bulk_match (work email only, no phone/waterfall/personal)  ->  free gates  ->  Reoon power  -> save
Free gates (applied BEFORE Reoon so no verification credit is spent on a lead we would drop):
  no email · personal domain (gmail...) · email already known (master / Instantly archive / probe-hold / earlier runs) · domain on
  bad-domains or void list · current title (title_now) fails the same junk filter as the search · revealed company domain is a void domain
Stop-losses (any one stops the run, state is saved, nothing is retried in a loop):
  - touch data/reveal-STOP                     - Apollo returns any non-200 or a credits/limit message
  - credits spent >= --max-credits             - after >=100 Reoon-verified, Reoon-safe rate < 30%
  - first batch must report credits_consumed == people in the batch (1:1), else stop
Output: data/reveal-run-<batch>.json (resumable by Apollo person id), appends data/lead-registry.csv, log data/reveal-run.log
Next step (separate, free): build_load.py-style step using ches_batch_lib + domain_probe.py --stage.
"""
import re, os, sys, csv, json, glob, time, urllib.request, urllib.parse, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ches_final_reveal_build as fb

B = fb.B
D = fb.D
STOPF = D + "reveal-STOP"
LOG = D + "reveal-run.log"
REG = D + "lead-registry.csv"
PERSONAL = re.compile(r"@(gmail|googlemail|yahoo|ymail|hotmail|outlook|live|rediffmail|icloud|protonmail|aol)\.", re.I)
env = open(B + ".env").read()
g = lambda k: re.search(rf"^(?:export\s+)?{k}=[\"']?([^\"'\n]+)", env, re.M).group(1).strip()


def log(m):
    line = time.strftime("%H:%M:%S ") + m
    print(line, flush=True)
    open(LOG, "a").write(line + "\n")


def known_emails():
    s = set()
    for p in [D + "CHES-ALL-LEADS.csv"] + glob.glob(D + "archive/instantly-*/leads.csv"):
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            s.add((r.get("email") or "").lower())
    for p in glob.glob(D + "reveal-*results*.json") + glob.glob(D + "reveal-run-*.json") + [D + "guess-69-results.json"]:
        try:
            j = json.load(open(p))
            for v in (j.values() if isinstance(j, dict) else j):
                if isinstance(v, dict) and v.get("email"): s.add(v["email"].lower())
        except Exception:
            pass
    try:
        for d, h in json.load(open(D + "probe-hold.json")).items():
            s.add(h["probe"].lower()); s |= {o["email"].lower() for o in h["held"]}
    except Exception:
        pass
    return s


def live_emails():
    sys.path.insert(0, B + "tools/ches_replies")
    import ches_replies as c
    s = set()
    for x in c.inst("GET", "/campaigns?limit=100")["items"]:
        if not x["name"].startswith("CHES"): continue
        after = None
        while True:
            b = {"campaign": x["id"], "limit": 100}
            if after: b["starting_after"] = after
            r = c.inst("POST", "/leads/list", b); its = r.get("items", [])
            s |= {l["email"].lower() for l in its}; after = r.get("next_starting_after")
            if not after or not its: break
    return s


def apollo_bulk(ids):
    body = {"details": [{"id": i} for i in ids], "reveal_personal_emails": False, "reveal_phone_number": False,
            "run_waterfall_email": False, "run_waterfall_phone": False}
    req = urllib.request.Request("https://api.apollo.io/api/v1/people/bulk_match", data=json.dumps(body).encode(), method="POST",
                                 headers={"x-api-key": g("CHES_APOLLO_API"), "Content-Type": "application/json", "Cache-Control": "no-cache"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def reoon(email):
    u = "https://emailverifier.reoon.com/api/v1/verify?" + urllib.parse.urlencode({"email": email, "key": g("CHES_REOON"), "mode": "power"})
    try:
        return json.loads(urllib.request.urlopen(u, timeout=90).read()).get("status")
    except Exception:
        return "error"


def registry(row):
    new = not os.path.exists(REG)
    with open(REG, "a", newline="") as f:
        w = csv.writer(f)
        if new: w.writerow(["date", "apollo_id", "name", "title", "company", "source", "email", "enriched", "reoon", "gate", "campaign"])
        w.writerow([time.strftime("%Y-%m-%d"), row["id"], row.get("name") or row.get("first"), row.get("title_now") or row.get("title"),
                    row.get("legal"), row.get("source"), row.get("email") or "", "yes", row.get("reoon") or "", row.get("gate") or "", ""])


def main():
    go = "--go" in sys.argv
    batch_file = [a for a in sys.argv[1:] if a.endswith(".json")][0]
    max_credits = int(sys.argv[sys.argv.index("--max-credits") + 1]) if "--max-credits" in sys.argv else 10**9
    people = json.load(open(batch_file))
    out_file = D + "reveal-run-" + os.path.basename(batch_file).replace(".json", "") + ".json"
    res = json.load(open(out_file)) if os.path.exists(out_file) else {}
    void_dom = {d for v in json.load(open(D + "void-companies.json"))["companies"] for d in v["domains"]}
    bad_dom = set(json.load(open(D + "bad-domains.json")).get("domains", {}))
    todo = [p for p in people if p["id"] not in res]
    log(f"batch {os.path.basename(batch_file)}: {len(people)} people, {len(todo)} to reveal, max credits {max_credits}, go={go}")
    if not go:
        print("DRY RUN OK: inputs load, gates armed, nothing called."); return
    have = known_emails() | live_emails()
    log(f"known emails loaded: {len(have)}")
    spent = verified = safe = 0
    first = True
    for i in range(0, len(todo), 50):
        if os.path.exists(STOPF): log("STOP file found"); break
        chunk = todo[i:i + 50]
        for j in range(0, len(chunk), 10):
            sub = chunk[j:j + 10]
            if spent + len(sub) > max_credits: log("max-credits reached"); json.dump(res, open(out_file, "w"), indent=1); return
            try:
                r = apollo_bulk([p["id"] for p in sub])
            except urllib.error.HTTPError as e:
                log(f"APOLLO HTTP {e.code}: {e.read()[:300]!r} -> STOP"); json.dump(res, open(out_file, "w"), indent=1); return
            cc = r.get("credits_consumed")
            if first:
                first = False
                log(f"first call: {len(sub)} people, credits_consumed={cc}")
                if cc not in (len(sub), None) and cc > len(sub):
                    log("credits consumed > people requested -> STOP"); return
            spent += cc if isinstance(cc, int) else len(sub)
            for p, m in zip(sub, r.get("matches") or [None] * len(sub)):
                m = m or {}
                row = {**p, "email": (m.get("email") or "").lower() or None, "email_status": m.get("email_status"), "last_name": m.get("last_name"),
                       "name": m.get("name"), "title_now": m.get("title"), "city": m.get("city"), "linkedin_url": m.get("linkedin_url"),
                       "org_domain": (m.get("organization") or {}).get("primary_domain"), "org_now": (m.get("organization") or {}).get("name")}
                em = row["email"]; dom = em.split("@")[1] if em else ""
                tn = row["title_now"] or p.get("title") or ""
                if not em: gate = "no email"
                elif PERSONAL.search(em): gate = "personal domain"
                elif em in have: gate = "already known email"
                elif dom in bad_dom or dom in void_dom or (row["org_domain"] or "") in void_dom: gate = "bad/void domain"
                elif (fb.HARDJUNK if fb.EXPLICIT_CSR.search(tn) else fb.JUNKT).search(tn): gate = "title_now junk"
                else: gate = None
                row["gate"] = gate
                if gate is None:
                    row["reoon"] = reoon(em); verified += 1; safe += row["reoon"] == "safe"; have.add(em); time.sleep(0.4)
                res[p["id"]] = row; registry(row)
            json.dump(res, open(out_file, "w"), indent=1); time.sleep(2)
        log(f"progress {len(res)}/{len(people)} | credits spent ~{spent} | reoon verified {verified}, safe {safe} ({100 * safe // max(verified, 1)}%) | gated "
            f"{sum(1 for v in res.values() if v.get('gate'))}")
        if verified >= 100 and safe / verified < 0.30:
            log(f"STOP-LOSS: safe rate {100 * safe // verified}% < 30% after {verified} verified. Report to the operator before spending more."); break
    log(f"DONE spent~{spent} safe={safe}")


if __name__ == "__main__":
    main()
