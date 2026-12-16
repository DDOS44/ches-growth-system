"""Round 8 (2 Dec 2026): bring the existing ledger up to the new rules. Backs up state first. Nothing is deleted: a merged duplicate moves to st['removed'] with its reason.
  1. every open Rajasthan SPPP lead: read its own bid detail page + NIB / bid PDFs (UBN), attach the notice (download, text, OCR, garbled check), re-run eligibility
  2. merge the same bid listed under several sites / spellings / languages (rules.same_bid_variants)
  3. re-run the 'not CHES work' check on every open lead; farmer / dairy training is capped at C
  python -m tradar.reeval_round8 --dry-run | python -m tradar.reeval_round8"""
import argparse
import datetime as dt
import os
import shutil

from . import config as C, fetch_sppp, notice_doc, rules, run
from . import state as S


def keeper(a, b):
    """Which of two records of one bid stays: the one whose notice was read, then the SPPP one (it has its own UBN), then the earlier first_seen."""
    def score(r):
        return (bool(r.get("notice_how")) and "GARBLED" not in str(r.get("notice_how")), r.get("source") == "Rajasthan SPPP", -(int((r.get("first_seen") or "9999-99-99").replace("-", "")) if (r.get("first_seen") or "").count("-") == 2 else 99999999))
    return (a, b) if score(a) >= score(b) else (b, a)


def merge_duplicates(st, today, dry=False):
    """Returns [(kept_title, removed_title, why)]. Open leads only."""
    keys = [k for k, r in st["leads"].items() if rules.days_left(r.get("closing"), today) is not None and rules.days_left(r.get("closing"), today) >= 0]
    gone, out = set(), []
    for i, ka in enumerate(keys):
        if ka in gone:
            continue
        for kb in keys[i + 1:]:
            if kb in gone or ka in gone:
                continue
            ok, why = rules.same_bid_variants(st["leads"][ka], st["leads"][kb])
            if not ok:
                continue
            keep_k, drop_k = (ka, kb) if keeper(st["leads"][ka], st["leads"][kb])[0] is st["leads"][ka] else (kb, ka)
            kept, dropped = st["leads"][keep_k], st["leads"][drop_k]
            out.append(((kept.get("what") or kept.get("title"))[:70] + f" [{kept.get('source')}]", (dropped.get("what") or dropped.get("title"))[:70] + f" [{dropped.get('source')}]", why))
            if not dry:
                kept["urls"] = list(dict.fromkeys((kept.get("urls") or [kept.get("url")]) + (dropped.get("urls") or [dropped.get("url")])))
                kept["merged_ids"] = list(dict.fromkeys((kept.get("merged_ids") or []) + [str(dropped.get("id"))] + (dropped.get("merged_ids") or [])))
                st.setdefault("removed", {})[drop_k] = dict(dropped, removed_reason=f"duplicate of {str(kept.get('id'))[:60]} (round 8: {why})", removed_on=today.isoformat())
                st["leads"].pop(drop_k)
            gone.add(drop_k)
            if drop_k == ka:
                break
    return out


def read_sppp_notices(st, today, dry=False, runner=None):
    """Fetch the bid detail + PDFs of every open SPPP lead and attach the notice. Returns [(title, how)]."""
    sp = [(k, r) for k, r in st["leads"].items() if r.get("source") == "Rajasthan SPPP" and rules.days_left(r.get("closing"), today) is not None and rules.days_left(r.get("closing"), today) >= 0]
    rows = []
    if not sp or dry:
        return [((r.get("what") or r.get("title"))[:70], "dry run") for k, r in sp]
    ubns = [str(r["id"]).split(":", 1)[1] for k, r in sp]
    got = fetch_sppp.fetch_docs(ubns, runner=runner)
    for (k, r), u in zip(sp, ubns):
        d = run.sppp_detail(dict(r, tender_id=u))
        if not d:
            r["ubn"], r["open_how"] = u, "Notice not read (documents could not be saved). Open on SPPP: Latest Active Bid, search UBN " + u
            rows.append(((r.get("what") or r.get("title"))[:70], "not read: " + str((got.get(u) or {}).get("error") or "no files")))
            continue
        L = dict(r)
        run.attach_notice(L, d)
        for f in ("notice_text", "notice_how", "notice_error", "notice_path", "eligibility", "elig", "query_deadline", "submit_email", "reserves_right", "notice_closing"):
            r[f] = L.get(f)
        r["ubn"] = u
        r["open_how"] = ("SPPP needs a captcha for this bid: open it by UBN " if d.get("captcha") else "Bid detail and NIB read from SPPP. To open it on the portal: Latest Active Bid, search UBN ") + u
        r["procuring_entity"] = d.get("authority_name") or ""          # the issuing office on the detail page; `authority` (the department) is NOT overwritten: duplicate matching uses it
        rows.append(((r.get("what") or r.get("title"))[:70], r.get("notice_how") or "not read: " + str(r.get("notice_error"))))
    return rows


def recheck(st, today, dry=False):
    n_junk, n_farm = [], []
    for k, r in st["leads"].items():
        if rules.days_left(r.get("closing"), today) is None or rules.days_left(r.get("closing"), today) < 0:
            continue
        nc = rules.not_ches_work(r)
        if nc and not r.get("not_ches_work"):
            n_junk.append(((r.get("what") or r.get("title"))[:70], nc, r.get("prio")))
            if not dry:
                r["not_ches_work"] = nc
        if r.get("prio") in ("A", "B") and rules.farm_dairy_theme(r):
            n_farm.append(((r.get("what") or r.get("title"))[:70], r.get("prio")))
            if not dry:
                r["prio"] = "C"
                r["risks"] = list(r.get("risks") or []) + ["farmer / agriculture / dairy training: training, but not a CHES theme and CHES has no record in it; graded C, never dropped"]
    return n_junk, n_farm


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-notices", action="store_true", help="skip the SPPP browser trip (notices already read)")
    a = ap.parse_args(argv)
    today = dt.date.today()
    if not run.acquire_lock():
        print("skip: a radar run holds the lock")
        return 1
    try:
        st = S.load()
        if not a.dry_run:
            shutil.copy2(C.STATE_FILE, os.path.join(C.DATA, "backup", f"state-{today.isoformat()}-before-round8-reeval.json"))
        print("== SPPP notices")
        for t, h in ([] if a.no_notices else read_sppp_notices(st, today, a.dry_run)):
            print(f"  {t} | {h}")
        print("== merged duplicates")
        for kept, dropped, why in merge_duplicates(st, today, a.dry_run):
            print(f"  KEEP {kept}\n   DROP {dropped}\n   ({why})")
        print("== not CHES work (newly caught) / farm-dairy to C")
        junk, farm = recheck(st, today, a.dry_run)
        for t, nc, pr in junk:
            print(f"  [{pr}] {t} -> {nc}")
        for t, pr in farm:
            print(f"  [{pr}->C] {t}")
        if not a.dry_run:
            S.save(st)
        return 0
    finally:
        run.release_lock()


if __name__ == "__main__":
    raise SystemExit(main())
