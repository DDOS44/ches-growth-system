"""Round 2 step H (20 Nov 2026 night): re-evaluate every OPEN stored lead under the round-2 rules (obvious kills only, shoot the shot,
empanelment = tag, facility-only = C, critic never deletes, full notice text, new geography tiers). Lists every grade or section change old -> new.
A lead whose SECTION changes and that was already sent is queued for ONE 'CORRECTION' line in the next message. Nothing is deleted.
Also SIZES (never queues on its own) the cards the old rules lost: critic kills with no record, and title-only 'ngo no' service cards.
  python -m tradar.reeval_round2 --dry-run      (writes data/runs/<today>/reeval_round2.json, saves nothing)
  python -m tradar.reeval_round2                (backs up state, applies)"""
import argparse
import datetime as dt
import glob
import json
import os
import shutil
import sys

from . import config as C, eligibility, judge, kinds, render, rules, run
from . import state as S
from .notice_doc import full_text, ocr_quality


def section_of(r):
    """Section ignoring 'late' (closing within 3 days is the calendar, not a rule change)."""
    sec, held = render.partition([dict(r, what=r.get("what") or (r.get("title") or "")[:160], late=False)])
    for name, xs in sec.items():
        if xs:
            return name
    return "held: " + (held[0]["reason"] if held else "?")


def regrade(r, today):
    """Grade a stored lead again with the round-2 rules. Returns the new record (never None: an ungradable lead keeps its old record)."""
    L = dict(r)
    t = full_text(L)
    if t:
        el = eligibility.evaluate(t, title=L.get("title") or "")
        L["eligibility"], L["elig"] = el["status"], el
        if "ocr" in str(L.get("notice_how") or "") and "GARBLED" not in str(L.get("notice_how")) and ocr_quality(t)["garbage"]:
            L["notice_how"] = f"ocr GARBLED ({ocr_quality(t)['reason']}): open the scan"
    keep = {k: r.get(k) for k in ("first_alert", "first_seen", "restored", "urls", "closing_history", "updated_on") if r.get(k) is not None}
    if L.get("kind") == "notice-board":
        L["tier"] = rules.stated_tier(L.get("location") if L.get("location") not in ("India", "National", "Central") else "", "", L.get("title", "")) or L.get("tier", 0)
        rec = rules.grade_page(L, today)
    elif kinds.is_award(L.get("g_type")):
        rec = rules.grade_award(L, today)
    else:
        L["tier"] = rules.stated_tier(L.get("location", ""), L.get("state_hint", "")) or (rules.tier_from_text(t) if t else 0)
        rec = rules.grade(L, rules.normalise_verdict(L.get("critic")), today) if L.get("tier") != 3 else None
    if rec is None:
        return dict(r, regrade_note="round 2: would be outside footprint / ungradable; old record kept for review"), "kept (outside or ungradable)"
    rec.update(keep)
    return rec, ""


def lost_cards(st, today):
    """Size the cards the old rules lost (no Gemini). Titles from data/runs/*/agg_cards.json."""
    titles = {}
    for f in sorted(glob.glob(os.path.join(C.DATA, "runs", "*", "agg_cards.json"))):
        try:
            for w, cards in json.load(open(f)).items():
                for c in cards:
                    titles[str(c.get("id"))] = c
        except (OSError, ValueError):
            continue
    lead_ids = {str(r.get("id")) for r in st["leads"].values()} | {str(r.get("id")) for r in st.get("removed", {}).values()}
    lead_urls = {u for r in st["leads"].values() for u in (r.get("urls") or [])}
    pend = {str(c.get("id")) for c in st["pending_cards"]} | {str(L.get("id")) for L in st["pending_critic"]}
    killed, ngo_no = [], []
    for cid, s in st["seen_cards"].items():
        if (s.get("closes") or "") < today.isoformat() or not s.get("type") or cid in pend or cid in st.get("dropped", {}):
            continue
        c = titles.get(cid) or {}
        open_ = dict(id=cid, title=(c.get("title") or s.get("title") or "")[:160], url=c.get("url") or s.get("url", ""), closes=s.get("closes"), type=s["type"], ngo=s.get("ngo"), fit=s.get("fit"), card=c)
        was_cand = s["type"] not in kinds.BAD_TYPES and s.get("ngo") in ("yes", "maybe")
        if was_cand and cid not in lead_ids and open_["url"] not in lead_urls:
            killed.append(open_)
        elif s["type"] in kinds.SERVICE_TYPES and s.get("ngo") == "no":
            ngo_no.append(open_)
    return killed, ngo_no


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    today = dt.date.today()
    if not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if not a.dry_run:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-reeval-round2.json"))
        rows, counts, outside_kept = [], {}, []
        for k, r in list(st["leads"].items()):
            if (r.get("closing") or "9999") < today.isoformat() or r.get("dismissed"):
                continue
            if r.get("kind") not in ("aggregator", "notice-board"):
                counts["skipped: hand-entered / seed lead (not re-graded)"] = counts.get("skipped: hand-entered / seed lead (not re-graded)", 0) + 1
                continue
            old_sec, old_prio = section_of(r), r.get("prio")
            rec, note = regrade(r, today)
            new_sec, new_prio = section_of(rec), rec.get("prio")
            el = rec.get("elig") or {}
            if note:                                         # outside under the new tiers or ungradable: old record kept, not alerted, counted
                counts["kept as is: outside footprint under the new tiers (or ungradable)"] = counts.get("kept as is: outside footprint under the new tiers (or ungradable)", 0) + 1
                outside_kept.append((r.get("title") or "")[:90])
                continue
            if (old_sec, old_prio) == (new_sec, new_prio):
                st["leads"][k] = rec                         # same place: refreshed fields (criteria line, tags), no alert
                continue
            row = dict(key=k, title=(r.get("title") or "")[:100], old=f"{old_prio}/{old_sec}", new=f"{new_prio}/{new_sec}", note=note,
                       criteria=f"{el.get('met', 0)} of {el.get('total', 0)}" if el.get("total") else "", why=(el.get("reasons") or [""])[:2], sent=k in st["sent"])
            rows.append(row)
            counts[f"{row['old']} -> {row['new']}"] = counts.get(f"{row['old']} -> {row['new']}", 0) + 1
            if not note:
                if k in st["sent"] or k in st.get("restore_alerts", []):
                    rec["restored"] = f"correction: {old_prio} ({old_sec}) -> {new_prio} ({new_sec}) under the round-2 rules, {today}"
                    st["sent"].pop(k, None)
                    if k not in st.setdefault("restore_alerts", []):
                        st["restore_alerts"].append(k)
                st["leads"][k] = rec
            else:
                st["leads"][k] = rec
        killed, ngo_no = lost_cards(st, today)
        crit_calls = -(-(len(killed) + len(ngo_no)) // C.CRITIC_BATCH)
        rep = dict(changes=rows, counts=counts, outside_kept=outside_kept, lost_critic_kills_open=[{k: v for k, v in x.items() if k != "card"} for x in killed],
                   lost_ngo_no_service_open=[{k: v for k, v in x.items() if k != "card"} for x in ngo_no],
                   gemini_cost_to_restore=dict(first_pass_calls=0, critic_calls_up_to=crit_calls, note="labels reused from seen_cards; only the critic runs (batch of %d)" % C.CRITIC_BATCH))
        run.write_day_json(today, "reeval_round2.json", rep)
        for r in rows:
            print(f"  {r['old']:>22} -> {r['new']:<22} {r['criteria']:>7} {'SENT' if r['sent'] else '    '} | {r['title'][:70]} {('| ' + r['note']) if r['note'] else ''}")
        print("counts:", json.dumps(counts, indent=1))
        print(f"lost cards still open: critic kills (no record) {len(killed)}, title-only 'ngo no' service cards {len(ngo_no)}; restoring = up to {crit_calls} critic calls (NOT queued; needs the operator's yes)")
        if not a.dry_run:
            S.save(st)
        print(f"done: {len(rows)} changes" + (" (dry run, nothing saved)" if a.dry_run else ""))
        return 0
    finally:
        run.release_lock()


def requeue_lost(st, items, today):
    """Put lost cards back in pending_cards WITH their stored label (no first-pass call). Used only after the operator's yes."""
    have = {str(c.get("id")) for c in st["pending_cards"]}
    n = 0
    for x in items:
        if x["id"] in have:
            continue
        c = dict(x.get("card") or dict(id=x["id"], title=x["title"], url=x["url"], closes=x["closes"], source="TenderDetail" if "tenderdetail" in x["url"] else "BidAssist"))
        c["label"] = dict(type=x["type"], ngo_can_bid=x["ngo"] if x["ngo"] in ("yes", "maybe", "no") else "maybe", ches_fit=x.get("fit") if x.get("fit") is not None else 1,
                          reason="restored in round 2 (lost under the old rules)", fit_basis="stored label")
        c["restored"] = "lost under the old rules (critic kill or title-only 'ngo no'); judged again in round 2"
        st["seen_cards"].pop(x["id"], None)
        st["pending_cards"].insert(0, c)
        n += 1
    return n


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
