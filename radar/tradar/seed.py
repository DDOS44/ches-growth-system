"""One-time seed from the 8-10 Nov research so the first real run does not flood the operator with old items.
Builds config/sources.json, config/handlist.json, and a fresh state with: every aggregator card already seen (2,581), page baselines from the 8 Nov snapshots,
and the 56 ranked + 8 foreign leads already in the ledger (marked sent). Refuses to overwrite an existing state unless --force.
Usage: python -m tradar.seed [--force]"""
import datetime as dt
import json
import os
import shutil
import sys

from . import config as C
from . import state as S

R = os.environ.get("RADAR_SEED_SOURCE", "")   # one-time seed from the Nov 2026 research folder; not needed on a fresh install
REGION = {"r01": "", "r02": "", "r03": "Delhi", "r04": "Haryana", "r05": "Uttar Pradesh", "r06": "Rajasthan", "r07": "Punjab", "r08": "Uttarakhand",
          "r09": "Madhya Pradesh", "r10": "Jammu Kashmir Ladakh", "r11": "West Bengal", "Uttar Pradesh": "Uttar Pradesh"}
CERT_IDS = {"3a13e87f", "f8065874", "389003c7", "99db80f4", "e0a7d2b7", "c437ffdb", "f0488b38", "7e6daac5", "f95a528b", "25b5f93d"}


def j(p):
    return json.load(open(os.path.join(R, p)))


def main():
    force = "--force" in sys.argv
    if os.path.exists(C.STATE_FILE) and not force:
        sys.exit("state.json exists; refusing to overwrite (use --force and keep the backup)")
    if os.path.exists(C.STATE_FILE):
        shutil.copy2(C.STATE_FILE, C.STATE_FILE + ".before-reseed")
    reg = {x["source_id"]: x for x in j("registry2.json")}
    ml = j("monitor_list.json")
    region_of = {e["source_id"]: REGION.get(str(e["region"]), "") for e in ml["A_daily"] + ml["B_weekly"]}
    ri = j("radar/2026-11-08/radar_index.json")
    fi = {r["source_id"]: r for r in j("fetch_index.json")}
    sources, baseline = [], 0
    for r in ri:
        sid = r["source_id"]
        chrome = r["how"] == "chrome" or fi.get(sid, {}).get("method", "").startswith(("real_chrome", "stealthy")) or bool(fi.get(sid, {}).get("rebrowsed"))
        sources.append(dict(pid=r["page_id"], source_id=sid, url=r["url"], name=r["name"], region=region_of.get(sid, ""),
                            cadence="daily" if r["verdict"] in ("MONITOR_HIGH", "MONITOR_LOW") else "weekly", chrome=bool(chrome), cert=sid in CERT_IDS))
        src = os.path.join(R, "radar", "2026-11-08", r["page_id"] + ".txt")
        if r["how"] != "FAILED" and os.path.exists(src):
            shutil.copy2(src, os.path.join(C.DATA, "pages", r["page_id"] + ".txt"))
            baseline += 1
    for pid, url in (("added-upsacs-news", "https://upsacs.up.gov.in/Welcome/newslists"), ("added-upsacs-tender", "http://upsacs.up.gov.in/Welcome/tenderlist")):
        sources.append(dict(pid=pid, source_id="added-upsacs", url=url, name="UP State AIDS Control Society (UPSACS)", region="Uttar Pradesh", cadence="daily", chrome=False, cert=False))
    S.write_json(C.SOURCES_FILE, sources)

    # hand list
    hand = dict(captcha=[dict(name=g["name"], url=g["advanced_search"], home=g["home"]) for g in ml["D_hand_portals_captcha"]],
                not_loaded=[dict(name=g["name"], url=g["url"], why=g["why"][:100]) for g in ml["D_hand_portals_not_loaded"]],
                other=[dict(name=g["name"], url=g["url"], why=g["why"][:200], verdict=g["verdict"]) for g in ml["D_hand_other"]])
    hand["count"] = len(hand["captcha"]) + len(hand["not_loaded"]) + len(hand["other"])
    S.write_json(C.HANDLIST_FILE, hand)

    # state
    st = json.loads(json.dumps(S.EMPTY))
    today = dt.date.today().isoformat()
    n = 0
    for f in ("agg/tenderdetail_2026-11-08.json", "agg/bidassist_2026-11-08.json"):
        d = j(f)
        for c in d["cards"]:
            st["seen_cards"][c["id"]] = dict(first_seen="2026-11-08", closes=c.get("closes", ""), src="seed")
            n += 1
    fl = j("final_leads.json")
    import re
    for L in fl["leads"] + fl["foreign_funded"]:
        key = re.sub(r"\W+", "", (L["title"] or "").lower())[:50] + "|" + (L.get("closes") or "")
        st["leads"][key] = dict(kind="seed", description=L["title"], title=L["title"], what=L["title"][:160], authority=L.get("buyer"), location=L.get("where") or "", closing=L.get("closes") or "",
                                prio=L.get("prio", "C"), foreign=L in fl["foreign_funded"], fcra_tag=L.get("fcra_tag", ""), urls=[u.strip() for u in str(L.get("where_original", "")).split("|") if u.strip().startswith("http")] or [],
                                fit=L.get("fit", ""), risks=(L.get("risks") or [])[:2], ngo=str(L.get("ngo") or ""), first_alert="2026-11-09", source="seed", value_text=str(L.get("value") or ""))
        st["sent"][key] = "2026-11-09"
    for p in os.listdir(os.path.join(C.DATA, "pages")):
        st["pages"][p[:-4]] = dict(last_ok="2026-11-08", chars=os.path.getsize(os.path.join(C.DATA, "pages", p)))
    S.save(st)
    print(f"seeded: {n} cards seen, {len(st['leads'])} known leads, {baseline} page baselines, {len(sources)} watched pages, {hand['count']} hand-list sites")


if __name__ == "__main__":
    main()
