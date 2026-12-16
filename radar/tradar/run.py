"""Daily runner. `python -m tradar.run [--force] [--dry-run] [--no-pages] [--no-agg] [--limit-pages N]`
Order: gate -> aggregator sweeps -> first pass -> details -> second pass -> notice boards -> rank -> message -> persist.
An item is marked seen only after it was judged; anything Gemini could not do stays pending and is retried next tick."""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
import traceback

from . import config as C

logging.getLogger("scrapling").setLevel(logging.WARNING)      # one INFO line per fetch would fill the launchd log
from . import portals, company_watch, discovery, discovery_read, gemini, read_retry, report_short, report_v3, vision_pass, schemes, eligibility, fetch_agg, fetch_eproc, fetch_pages, judge, kinds, netguard, notice_doc, notify, render, rules
from . import state as S
from .diff import new_lines
from .health import Health


def log_to(path):
    f = open(path, "a", encoding="utf-8")

    def log(*a):
        line = " ".join(str(x) for x in a)
        print(line, flush=True)
        f.write(f"{dt.datetime.now().strftime('%H:%M:%S')} {line}\n")
        f.flush()
    return log


# ---------------- gate and lock ----------------
def should_run(st, now, force=False):
    day = now.date().isoformat()
    r = st["runs"].get(day, {})
    if force:
        return True, "forced"
    if r.get("ok"):
        return False, "already ran today"
    if now.hour < C.RUN_AFTER_HOUR:
        return False, f"before {C.RUN_AFTER_HOUR}:00"
    if r.get("attempts", 0) >= C.MAX_ATTEMPTS_PER_DAY:
        return False, "attempt limit reached today"
    la = r.get("last_attempt")
    if la and (now - dt.datetime.fromisoformat(la)).total_seconds() < C.MIN_MINUTES_BETWEEN_ATTEMPTS * 60:
        return False, "last attempt was minutes ago"
    return True, "due"


LOCK_NOTE = []      # set when a stale lock was broken; run() puts it at the top of the daily message
RUN_STARTED = [None]  # 20 Nov: wall-clock start of this run; checked between stages (a threading.Timer pauses while the Mac sleeps)
INFLIGHT = {}         # 20 Nov: card id -> (card, label) judged this run but not yet turned into a lead or a recorded drop; re-queued on a clock stop


class RunTimeout(RuntimeError):
    pass


def checkpoint(st, args, log=print):
    """Round 2 (audit 30): save a COPY of state in which every judged-but-unfinished candidate (INFLIGHT) is back in pending_cards WITH its
    label. If the run dies after this (crash, watchdog os._exit), the next run reuses the labels and loses nothing. Dry runs never save."""
    if getattr(args, "dry_run", False):
        return
    cp = json.loads(json.dumps(st, default=str))
    have = {str(p.get("id")) for p in cp["pending_cards"]}
    for cid, (c, lb) in INFLIGHT.items():
        cp["seen_cards"].pop(cid, None)
        if cid not in have:
            cp["pending_cards"].insert(0, dict(c, label=lb))
    S.save(cp)
    log(f"[checkpoint] state saved ({len(INFLIGHT)} judged candidates kept pending with labels until finished)")


def requeue_inflight(st, log=print):
    """20 Nov: a clock stop must not lose judged candidates. Un-mark them seen and put them back in pending_cards WITH their label, then save."""
    n = 0
    for cid, (c, lb) in list(INFLIGHT.items()):
        st["seen_cards"].pop(cid, None)
        if not any(str(p.get("id")) == cid for p in st["pending_cards"]):
            st["pending_cards"].insert(0, dict(c, label=lb))
            n += 1
    INFLIGHT.clear()
    S.save(st)
    log(f"[watchdog] {n} judged candidates re-queued with their labels (no new Gemini call next run); state saved")


def check_clock(stage, log=print):
    """Raise if the run is past RUN_MAX_MIN of WALL-CLOCK time (datetime.now, which keeps counting while the Mac sleeps)."""
    t0 = RUN_STARTED[0]
    if t0 is None:
        return
    mins = (dt.datetime.now() - t0).total_seconds() / 60
    if mins > C.RUN_MAX_MIN:
        log(f"[watchdog] wall clock {mins:.0f} min > {C.RUN_MAX_MIN} before stage '{stage}': stopping this run")
        raise RunTimeout(f"run exceeded {C.RUN_MAX_MIN} min wall clock before '{stage}' (Mac asleep or a stage hung)")


def descendants(pid):
    """All child, grandchild ... pids of pid (from ps; works for children in their own session too)."""
    try:
        rows = subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=10).stdout.split("\n")
    except Exception:  # noqa: BLE001
        return []
    kids = {}
    for r in rows:
        p = r.split()
        if len(p) == 2:
            kids.setdefault(int(p[1]), []).append(int(p[0]))
    out, todo = [], [pid]
    while todo:
        for k in kids.get(todo.pop(), []):
            out.append(k)
            todo.append(k)
    return out


def kill_tree(pid, include_self=True):
    """SIGTERM then SIGKILL pid's whole tree (node driver, Chrome, renderers)."""
    pids = descendants(pid) + ([pid] if include_self else [])
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in pids:
            try:
                os.kill(p, sig)
            except OSError:
                pass
        if sig == signal.SIGTERM:
            import time
            time.sleep(3)
    return pids


def _is_radar(pid):
    try:
        return "tradar.run" in subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout
    except Exception:  # noqa: BLE001
        return False


def acquire_lock():
    """Round 2 (audit 28): the lock is created atomically (O_CREAT|O_EXCL), so two launches can never both hold it. A corrupt lock (killed
    mid-write) is treated as stale and replaced, never as 'no lock'. A live, fresh lock means another run: return False."""
    for _ in range(3):
        try:
            fd = os.open(C.LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            with os.fdopen(fd, "w") as f:
                json.dump({"pid": os.getpid(), "at": dt.datetime.now().isoformat()}, f)
            return True
        except FileExistsError:
            pass
        try:
            with open(C.LOCK_FILE) as f:
                info = json.load(f)
            pid, at = int(info["pid"]), dt.datetime.fromisoformat(info["at"])
        except (OSError, ValueError, KeyError, TypeError):
            LOCK_NOTE.append("Lock file was corrupt (a run was killed while writing it). Replaced it.")
            _remove_lock()
            continue
        age = (dt.datetime.now() - at).total_seconds() / 60
        alive = True
        try:
            os.kill(pid, 0)
        except OSError:
            alive = False
        if alive and age < C.LOCK_STALE_MIN:
            return False
        if alive and _is_radar(pid):
            kill_tree(pid)
            LOCK_NOTE.append(f"PREVIOUS RUN HUNG: run started {info['at'][:16]} (pid {pid}) was still alive after {age / 60:.1f} h. Killed it and broke the lock.")
        elif alive:
            LOCK_NOTE.append(f"Stale lock from {info['at'][:16]} held by pid {pid} (not a radar process, left alone). Lock broken.")
        _remove_lock()
    return False


def _remove_lock():
    try:
        os.remove(C.LOCK_FILE)
    except OSError:
        pass


def release_lock():
    try:
        os.remove(C.LOCK_FILE)
    except OSError:
        pass


# ---------------- helpers ----------------
def card_priority(c):
    """Home-state cards first, then soonest closing. Used only to decide what to judge first when over the daily cap."""
    t = rules.stated_tier(c.get("state", ""), "", c.get("title", ""))
    return ({1: 0, 2: 1, 0: 2, 3: 3}[t], c.get("closes") or "9999")


def counts_line(name, cards, new_n, ok_ph):
    return f"{name} {len(cards)} cards (+{new_n} new)" if ok_ph else f"{name} FAILED"


def schemes_ctx(rep):
    """Channel 3 numbers for the report. None when the weekly read did not run today."""
    if not rep:
        return {}
    new = [dict(title=a["name"], window="; ".join(f"{d['field']}: {str(d['old'])[:30]} -> {str(d['new'])[:30]}" for d in a["diffs"][:2]), url=a["url"]) for a in rep["alerts"]]
    return dict(new=new, next_window=rep.get("next_window", ""), read=rep["read"], status="")


def discovery_ctx(rep, status):
    if rep:
        found = (rep.get("read") or {}).get("new_found", [])
        return dict(new=found, line=rep["line"], status="", health=rep["health"])
    return dict(new=[], line="", status=status)


def company_stats():
    """Channel-2 numbers for the short report: verified x of y routes, routes with no public page. Reads the seed + the watch file."""
    try:
        comps = company_watch.CC.load_effective()
        cw = company_watch.load()
        return dict(total=len(comps), verified=sum(1 for c in comps if c["verified"]["state"] == "yes"),
                    settled=sum(1 for c in comps if c["verified"]["state"] == "no" and c["verified"].get("settled")),
                    hand=sum(1 for c in comps if c.get("watch", {}).get("enabled", True) and not company_watch.CC.watch_targets(c)),
                    last_sweep=cw.get("last_sweep", ""))
    except Exception:  # noqa: BLE001           a broken seed is reported by the watch stage; the report just leaves the line out
        return {}


def run(st, args, log, now):
    today = now.date()
    day_dir = os.path.join(C.DATA, "runs", today.isoformat())
    os.makedirs(day_dir, exist_ok=True)
    H = Health()
    H.src_ok = H.src_total = 0
    for n in LOCK_NOTE:
        H.flag(n)
    problems, summary, quota_hit = [], [], False
    last = st.get("last_success", "")
    gap_note = ""
    if last:
        hrs = (now - dt.datetime.fromisoformat(last)).total_seconds() / 3600
        if hrs > C.GAP_NOTE_HOURS:
            gap_note = f"Radar was offline about {hrs / 24:.1f} days (Mac off or asleep). Everything still open was swept; a tender opened and closed inside the gap would be missed."

    # ---- 1. aggregators ----
    seen = st["seen_cards"]
    new_cards = []
    recheck = set()                                  # ledger keys whose deadline must be re-read today (a corrigendum card appeared)
    if not args.no_agg:
        ex = cf.ThreadPoolExecutor(2)                    # 20 Nov (C26): stage deadline; a stuck sweep is marked stopped, never waited on forever
        futs = {w: ex.submit(fetch_agg.sweep, w, log=log) for w in ("TenderDetail", "BidAssist")}
        sweeps = {}
        try:
            for f in cf.as_completed(futs.values(), timeout=C.AGG_STAGE_TIMEOUT):
                w = next(k for k, v in futs.items() if v is f)
                sweeps[w] = f.result()
        except cf.TimeoutError:
            pass
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        for w in futs:
            sweeps.setdefault(w, dict(cards=[], stopped=f"stage deadline {C.AGG_STAGE_TIMEOUT // 60} min hit", canary_n=0, layout_suspects=[]))
        for w, sw in sweeps.items():
            canary_min = C.CANARY[w][1]
            ok = bool(sw["cards"]) and not sw["stopped"] and (sw["canary_n"] or 0) >= canary_min and not sw["layout_suspects"]
            why = sw["stopped"] or ("no cards parsed" if not sw["cards"] else f"canary '{C.CANARY[w][0]}' returned {sw['canary_n']} (<{canary_min})" if (sw["canary_n"] or 0) < canary_min else
                                    "; ".join(sw["layout_suspects"][:2]))
            H.record(f"agg:{w}", w, ok, len(sw["cards"]), why)
            if not ok:
                H.flag(f"{w}: {why}")
            n_new = 0
            for c in sw["cards"]:
                if c["id"] not in seen:
                    if c.get("closes") and c["closes"] < today.isoformat():
                        seen[c["id"]] = dict(first_seen=today.isoformat(), closes=c["closes"], src=w, skipped="closed")
                    elif rules.is_corrigendum(c["title"]) and rules.match_lead_key_for(c, st["leads"], recheck):
                        seen[c["id"]] = dict(first_seen=today.isoformat(), closes=c.get("closes", ""), src=w, skipped="corrigendum of a known lead")
                    else:
                        new_cards.append(c)
                        n_new += 1
            summary.append(counts_line(w, sw["cards"], n_new, bool(sw["cards"])))
        json.dump({w: sw["cards"] for w, sw in sweeps.items()}, open(os.path.join(day_dir, "agg_cards.json"), "w"))

    # ---- 1b. e-procurement portals (step 8b, twice a week per portal) ----
    eproc_rep = {}
    eproc_note = ""
    if not getattr(args, "no_eproc", False):
        check_clock("e-proc", log)
        pend_ids = {str(c.get("id")) for c in st["pending_cards"]}
        ecards, eproc_rep = fetch_eproc.sweep(st, today, log=log)
        n_new = 0
        for name, r in eproc_rep.items():
            if r.get("maintenance"):
                H.maintenance(f"eproc:{name}")                    # round 7 item 1: NIC maintenance page = not a failure, not counted, no streak
                continue
            why = "; ".join(r["errors"]) or ("0 rows read" if not r["rows"] else f"rows {r['rows']} below Tender Count {r['tender_count']}")
            H.record(f"eproc:{name}", name, r["ok"], r["rows"] or None, why)
            if not r["ok"]:
                H.flag(f"E-PROC {name}: {why}")                 # G17: a due portal with 0 rows (or a short read) is LOUD
        sppp_new = [c for c in ecards if c.get("source") == "Rajasthan SPPP" and c["id"] not in seen and str(c["id"]) not in pend_ids]
        if sppp_new and not getattr(args, "no_pages", False):
            check_clock("sppp documents", log)
            try:
                from . import fetch_sppp
                got = fetch_sppp.fetch_docs([c["tender_id"] for c in sppp_new[:C.SPPP_DOC_CAP]])
                log(f"[sppp] documents saved for {sum(1 for m in got.values() if m and m.get('files'))} of {len(got)} new bids; captcha on {sum(1 for m in got.values() if m and m.get('captcha'))}")
            except Exception as e:  # noqa: BLE001
                H.flag(f"SPPP documents not read: {e.__class__.__name__}")
        for c in ecards:
            if c["id"] not in seen and str(c["id"]) not in pend_ids:
                new_cards.append(c)
                n_new += 1
        eproc_note = (st.get("eproc_status") or {}).get("line", "")
        n_read = sum(1 for r in eproc_rep.values() if not r.get("maintenance"))
        if eproc_note:
            summary.append(eproc_note)
        if eproc_rep and (n_read or not eproc_note):
            summary.append(f"e-proc {sum(r['rows'] for r in eproc_rep.values())} rows from {n_read} portals, {len(ecards)} pass the filter (+{n_new} new)")
        portals.update(st, today, eproc_rep=eproc_rep)                  # round 11 item 2: NIC portals down (timeouts count, not only maintenance pages)
        if eproc_rep:
            fetch_eproc.write_audit(today, eproc_rep, sorted({c["title"][:160] for c in ecards}))

    # ---- 1c. channel 2: company CSR routes (round 6 S3, weekly, 0 model calls) ----
    company_rep = None
    if not getattr(args, "no_company", True):          # argparse always sets it (default False = runs); a bare test namespace without it never touches the network
        check_clock("company routes", log)
        try:
            company_rep, cnotes = company_watch.run_stage(st, today, log=log)
        except Exception as e:  # noqa: BLE001           one bad stage is a problem line, never the end of the run
            company_rep, cnotes = None, [f"company route watch crashed ({e.__class__.__name__}: {str(e)[:100]}); tender channel unaffected"]
        for n in cnotes:
            H.flag(n)
        if company_rep:
            summary.append(company_watch.summary_line(company_rep))

    # ---- 1d. channel 3: schemes and programmes (round 6 S7, weekly, Hydrogen high only for new or changed pages) ----
    schemes_rep = None
    if not getattr(args, "no_company", True):
        check_clock("schemes", log)
        try:
            sch_store = schemes.load_store()
            sch_weekly = company_watch.due({"last_sweep": sch_store.get("last_run", "")}, today)
            sch_ids = None if sch_weekly else set(schemes.failing_ids(sch_store, today))      # round 7 item 7: a failed page is read again every day
            if sch_weekly or sch_ids:
                schemes_rep, sch_store = schemes.run_week(today, store=sch_store, opps=discovery_read.load_opps(), log=log, only_ids=sch_ids, weekly=sch_weekly)
                schemes.save(sch_store, schemes_rep, today)
                summary.append(f"schemes {schemes_rep['read']} read, {len(schemes_rep['alerts'])} changed, {schemes_rep['model_calls']} model calls" + ("" if sch_weekly else " (daily retry of failed pages)"))
                for hl in schemes_rep.get("health", []):
                    H.flag(hl)
                if schemes_rep["cut"]:
                    H.flag(f"{len(schemes_rep['cut'])} scheme page(s) waiting for next week's read budget (listed in the day file)")
        except Exception as e:  # noqa: BLE001
            H.flag(f"scheme reads crashed ({e.__class__.__name__}: {str(e)[:100]}); tender channel unaffected")

    # ---- 1e. web discovery (round 6 S5/S6, weekly). OFF until the operator flips DISCOVERY_ENABLED; the report says so. ----
    disc_rep, disc_status = None, ""
    if not getattr(args, "no_company", True):
        if getattr(args, "no_discovery", False):
            disc_status = "skipped for this run (--no-discovery)"
        elif not S.read_json(C.FLAGS_FILE, {}).get("DISCOVERY_ENABLED"):
            disc_status = "OFF, waiting for your OK (Hindi word list, search engine)"
        else:
            try:
                ds0 = S.read_json(discovery.STATE_FILE, {})
                if discovery.due(ds0, today):
                    check_clock("discovery", log)
                    slice_s = discovery.load_vocab()["settings"].get("slice_minutes", 25) * 60          # round 7: the 60 queries are spread over daily runs by this time budget
                    disc_rep, ql, rg, ds1 = discovery.run_week(today, log=log, deadline=time.time() + slice_s, persist=lambda d: S.write_json(discovery.STATE_FILE, d))
                    discovery.save_all(disc_rep, ql, rg, ds1, today)
                    summary.append(f"discovery {disc_rep['line']}")
                    for n in disc_rep["health"]:
                        H.flag("DISCOVERY: " + n)
                else:
                    disc_status = "not due (weekly, first Saturday run)"
            except Exception as e:  # noqa: BLE001
                H.flag(f"discovery crashed ({e.__class__.__name__}: {str(e)[:100]}); tender channel unaffected")
                disc_status = "crashed this run, see problems"

    check_clock("first pass", log)
    # ---- 2. first pass (new + pending, capped) ----
    queue, have = [], set()
    for c in st["pending_cards"] + new_cards:
        if c["id"] not in have and c["id"] not in seen:
            have.add(c["id"])
            queue.append(c)
    agg_q = sorted([c for c in queue if c.get("src_kind") != "eproc"], key=card_priority)
    ep_q = []
    for c in sorted([c for c in queue if c.get("src_kind") == "eproc"], key=lambda c: c.get("closes") or "9999"):
        if c.get("closes") and c["closes"] < today.isoformat():
            log_drop(st, dict(c, closing=c["closes"]), "e-proc: closed before it could be judged (backlog over the cap)", today)
            seen[c["id"]] = dict(first_seen=today.isoformat(), closes=c["closes"], src=c["source"], skipped="closed unjudged", title=c["title"][:200], url=c.get("url", ""))
            continue
        ep_q.append(c)
    todo = agg_q[:C.CAP_CARDS_PER_RUN] + ep_q[:C.CAP_EPROC_CARDS]          # e-proc has its own cap, soonest closing first; it never takes aggregator slots
    over = agg_q[C.CAP_CARDS_PER_RUN:] + ep_q[C.CAP_EPROC_CARDS:]
    if len(ep_q) > C.CAP_EPROC_CARDS:
        H.flag(f"e-proc backlog {len(ep_q) - C.CAP_EPROC_CARDS} cards wait for the next run (cap {C.CAP_EPROC_CARDS}, soonest closing first)")
    labels = {str(c["id"]): c["label"] for c in todo if c.get("label")}     # 20 Nov: labels kept from a stopped run are reused, no new Gemini call
    need = [c for c in todo if not c.get("label")]
    if need and not args.no_gemini:
        got, q = judge.first_pass(need, log=log)
        labels.update(got)
        quota_hit = quota_hit or q
    st["pending_cards"] = [c for c in todo if str(c["id"]) not in labels] + over
    cands = []
    for c in todo:
        lb = labels.get(str(c["id"]))
        if not lb:
            continue
        seen[c["id"]] = dict(first_seen=today.isoformat(), closes=c.get("closes", ""), src=c["source"], type=lb["type"], ngo=lb["ngo_can_bid"], fit=lb["ches_fit"],
                             title=(c.get("title") or "")[:200], url=c.get("url", ""))      # round 2 (audit 3): a judged card keeps its title and url
        if judge.is_candidate(lb):
            cands.append((c, lb))
            INFLIGHT[str(c["id"])] = ({k: v for k, v in c.items() if k != "label"}, lb)
        else:
            log_drop(st, dict(c, closing=c.get("closes", "")), f"first pass: kind {lb['type']} / ngo_can_bid {lb['ngo_can_bid']} ({str(lb.get('reason') or '')[:80]})", today)
    log(f"[agg] new {len(new_cards)} | judged {len(labels)}/{len(todo)} | candidates {len(cands)} | pending {len(st['pending_cards'])}")
    checkpoint(st, args, log)                          # round 2 (audit 30): Gemini labels survive a later crash or watchdog kill

    check_clock("details", log)
    # ---- 3. detail pages -> lead records ----
    outside, nodate, emd_dropped = [], 0, 0
    funnel = []                                       # 16 Nov: every candidate and what happened to it, for audit
    leads_direct = []                                 # 20 Nov: awards and theme-weak C leads graded without the critic
    for c, lb in cands:
        flight = INFLIGHT.pop(str(c["id"]), None)         # from here on the card ends as a pending_critic entry, a recorded drop, or a direct lead
        def hold_direct(rec, _c=c, _f=flight):           # round 2: a direct lead stays 'in flight' until the ledger is written (checkpoint re-queues it)
            leads_direct.append(rec)
            if _f:
                INFLIGHT[str(_c["id"])] = _f
        d = fetch_agg_detail(c)
        L = rules.make_lead(c, d, lb, today)
        if d and d.get("ubn"):                            # round 8 item 1: the bid's own identity, so the card can say exactly how to open it
            L["ubn"] = d["ubn"]
            L["open_how"] = ("SPPP needs a captcha for this bid: open it by UBN " if d.get("captcha") else "Bid detail and NIB read from SPPP. To open it on the portal: Latest Active Bid, search UBN ") + d["ubn"]
        elif c.get("source") == "Rajasthan SPPP":
            L["ubn"] = c.get("tender_id", "")
            L["open_how"] = "Notice not read (documents could not be saved). Open on SPPP: Latest Active Bid, search UBN " + str(c.get("tender_id", ""))
        if c.get("restored"):
            L["restored"] = c["restored"]             # 20 Nov migration: a card dropped by the old EMD rule, judged again
        funnel.append(dict(id=c["id"], title=c["title"][:160], url=c["url"], closing=L.get("closing"), emd=L.get("emd"), location=L.get("location"),
                           tier=L.get("tier"), type=lb.get("type"), fit=lb.get("ches_fit"), outcome="queued for second pass"))
        if not rules.open_and_dated(L, today):
            nodate += 1
            funnel[-1]["outcome"] = "dropped: no closing date or already closed"
            log_drop(st, L, "no closing date or closed", today)
            continue
        ea = rules.emd_assess(L)
        if ea["blocks"]:
            emd_dropped += 1
            funnel[-1]["outcome"] = f"dropped: EMD payable ({L.get('emd')}) above {C.EMD_MAX_RS}"
            log_drop(st, L, "EMD payable", today, amount=L.get("emd"))
            continue
        if L["tier"] == 3:
            funnel[-1]["outcome"] = "outside footprint"
            log_drop(st, L, "outside footprint", today)
            outside.append(dict(L, what=(L.get("description") or "")[:160], prio="-", risks=[], ngo="", fit=L.get("g_reason", "")))
            continue
        dup = rules.find_duplicate(L, st["leads"])
        if dup:
            funnel[-1]["outcome"] = f"duplicate of tracked lead {dup[:60]} (url merged)"
            if L["url"] not in st["leads"][dup].setdefault("urls", []):
                st["leads"][dup]["urls"].append(L["url"])
            continue
        if rules.CARE_SUPPORT.search(f"{L.get('title', '')} {L.get('description', '')}") and L["tier"] == 1 and L.get("closing", "") <= C.CARE_SUPPORT_UNTIL:
            funnel[-1]["outcome"] = "same programme as the manual HIV Care and Support leads"
            log_drop(st, L, "same programme as the two manual HIV Care and Support Centre leads (UPSACS, HSACS; tracked by hand)", today)
            continue
        if kinds.is_award(L.get("g_type")):               # 20 Nov: award calls skip the critic (it has no award vocabulary)
            rec = rules.grade_award(L, today)
            funnel[-1]["outcome"] = "award" if rec else "award: ineligible (held)"
            if rec:
                hold_direct(rec)
            continue
        if L.get("g_fit") == 0:                           # 20 Nov: theme never drops; theme-weak leads become C without a notice read or critic call
            funnel[-1]["outcome"] = "theme-weak C (no critic)"
            rec = rules.grade(L, None, today)
            if rec:
                hold_direct(rec)
            continue
        attach_notice(L, d)
        funnel[-1]["notice"] = L.get("notice_how") or ("not read: " + L.get("notice_error", ""))
        if L["tier"] == 0 and L.get("notice_text"):          # 20 Nov (C19): listing said 'India' or nothing; take the place from the notice
            t2 = rules.tier_from_text(notice_doc.full_text(L))
            if t2:
                L["tier"], L["tier_source"] = t2, "notice"
                funnel[-1]["tier"] = t2
            if t2 == 3:
                funnel[-1]["outcome"] = "outside footprint (from the notice)"
                log_drop(st, L, "outside footprint (from the notice)", today)
                outside.append(dict(L, what=(L.get("description") or "")[:160], prio="-", risks=[], ngo="", fit=L.get("g_reason", "")))
                continue
        funnel[-1]["eligibility"] = L.get("eligibility")
        if L.get("eligibility") == "FAIL":                 # 20 Nov: cheap Python FAIL before the expensive critic; recorded and shown, never dropped
            funnel[-1]["outcome"] = "not eligible as written: " + "; ".join(L["elig"]["reasons"][:1])
            hold_direct(rules.fail_record(L, today))
            continue
        L["pending_since"] = today.isoformat()
        st["pending_critic"].append(L)
    json.dump(funnel, open(os.path.join(day_dir, "funnel.json"), "w"), indent=1)
    log(f"[funnel] candidates {len(cands)} -> dropped, no closing date or closed {nodate} -> dropped, EMD above {C.EMD_MAX_RS} {emd_dropped} -> outside footprint {len(outside)} -> queued for second pass {len(st['pending_critic'])} (incl. earlier pending)")
    check_clock("second pass", log)
    # ---- 4. second pass ----
    leads_new = list(leads_direct)
    pend = st["pending_critic"]
    if pend:
        verdicts = {str(L["id"]): L["critic_cached"] for L in pend if L.get("critic_cached")}     # round 2: verdicts bought by a run that later died
        batch = [L for L in pend if str(L["id"]) not in verdicts][:C.CAP_CRITIC_PER_RUN]
        if batch and not args.no_gemini:
            got, q = judge.critic_pass(batch, log=log)
            verdicts.update(got)
            quota_hit = quota_hit or q
        if not args.dry_run:                            # checkpoint: pending leads carry their verdict, so a crash before the ledger save re-buys nothing
            st["pending_critic"] = [dict(L, critic_cached=verdicts[str(L["id"])]) if str(L["id"]) in verdicts else L for L in pend]
            checkpoint(st, args, log)
        keep = []
        for L in pend:
            L.pop("critic_cached", None)
            v = verdicts.get(str(L["id"]))
            overdue = (today - dt.date.fromisoformat(L.get("pending_since", today.isoformat()))).days >= C.PENDING_FORCE_DAYS
            if v is None and not overdue:
                keep.append(L)
                continue
            rec = rules.grade(L, v, today)           # v None + overdue => graded as unreviewed (never A)
            if rec is not None:
                leads_new.append(rec)
        st["pending_critic"] = keep
        log(f"[funnel] second pass: {len(verdicts)} verdicts for {len(batch)} sent | graded {len(leads_new)} | still pending {len(keep)}")
    check_clock("notice boards", log)
    # ---- 5. notice boards ----
    if not args.no_pages:
        leads_new += run_pages(st, args, log, now, H, outside)

    # ---- 5b. deadline updates on leads we already track ----
    updates = recheck_deadlines(st, today, recheck, log, args)

    # ---- 6. ledger, closing digest, message ----
    fresh = []
    for rec in leads_new:                       # one place dedupes: against the ledger AND against leads found in this same run
        dup = rules.find_duplicate(rec, st["leads"])
        if dup:
            for u in rec.get("urls", []):
                if u not in st["leads"][dup].setdefault("urls", []):
                    st["leads"][dup]["urls"].append(u)
            continue
        rec["first_alert"] = today.isoformat()
        sr = rules.stale_reason(rec, today)
        if sr:
            rec["stale"] = sr
        st["leads"][rules.lead_key(rec)] = rec
        if rules.lead_key(rec) not in st["sent"] and not rec.get("dup_of_manual"):
            fresh.append(rec)
    INFLIGHT.clear()                                  # every direct lead is now in the ledger
    for k in list(st.get("restore_alerts", [])):     # 20 Nov migration: leads moved back from 'removed' are alerted once, then leave the queue
        rec = st["leads"].get(k)
        if rec and k not in st["sent"] and (rec.get("closing") or "") >= today.isoformat():
            rec.setdefault("late", (rules.days_left(rec.get("closing"), today) or 0) < C.MIN_DAYS_FOR_LEAD)
            rec.setdefault("foreign", False)
            rec.setdefault("what", (rec.get("title") or "")[:160])
            fresh.append(rec)
    st["restore_alerts"] = []
    prune_seen(st, today)
    fresh_keys = {rules.lead_key(r) for r in fresh}
    for k, h in list(st.setdefault("held", {}).items()):  # round 2 (audit 24): a held lead is re-offered every run until released, closed or 14 days old
        rec = st["leads"].get(k)
        too_old = (today - dt.date.fromisoformat(h.get("since", today.isoformat()))).days > 14
        closed = bool(rec and rec.get("closing") and rec["closing"] < today.isoformat())
        if not rec or k in st["sent"] or too_old or closed:
            st["held"].pop(k, None)
            continue
        if k not in fresh_keys:
            rec = dict(rec)
            rec.pop("stale", None)
            sr = rules.stale_reason(rec, today)
            if sr:
                rec["stale"] = sr
            fresh.append(rec)
    sec, held = render.partition(fresh)               # 20 Nov: one SECTIONS table; anything unmatched is held with a reason, never silently sent
    A, B, Cc, F, late, AW, NE = sec["A"], sec["B"], sec["C"], sec["foreign"], sec["late"], sec["awards"], sec["not_eligible"]
    for h in held:
        st["held"].setdefault(rules.lead_key(h), dict(since=today.isoformat(), reason=h["reason"]))
    for name in sec:
        for r in sec[name]:
            st["held"].pop(rules.lead_key(r), None)
    if held:
        H.flag(f"{len(held)} lead(s) held (titles in the message and day file): " + "; ".join(h["reason"] for h in held[:2]))
    closing = []
    for k, r in st["leads"].items():
        first = min([d for d in (r.get("closing"), r.get("query_deadline")) if d] or [""])      # 20 Nov (C28): query date counts too
        dl = rules.days_left(first, today)
        if r.get("prio") in ("A", "B", "FAIL") and dl is not None and 0 <= dl <= 3 and not r.get("dismissed") and not r.get("foreign"):
            closing.append(r)
    closing.sort(key=lambda r: min([d for d in (r.get("closing"), r.get("query_deadline")) if d] or ["9999"]))
    if quota_hit:
        H.flag(f"Gemini quota reached: {len(st['pending_cards'])} cards and {len(st['pending_critic'])} leads wait for the next run")
    if args.no_gemini and (st["pending_cards"] or st["pending_critic"]):
        H.flag("Gemini skipped by flag")
    for p in H.problems:
        problems.append(p)
    summary.append(f"sites {H.src_ok}/{H.src_total} ok" if not args.no_pages else "sites skipped")
    hand = S.read_json(C.HANDLIST_FILE, {})
    if H.failed and not args.no_pages:
        summary.append("not read today: " + "; ".join(f[:60] for f in H.failed[:4]))
    retry_sum = None
    if C.READ_RETRY and not args.dry_run and not args.no_agg:           # round 10 item 2: failed notice reads are retried once a day (documents, second routes); no model call
        try:
            check_clock("read retry", log)
            rrows, retry_sum = read_retry.run(st, today)
            for rr_ in rrows:
                log(f"[retry] {rr_['status']}: {rr_['title'][:70]} | {rr_['old']} -> {rr_['new']} | route {rr_['route'] or '-'} | try #{rr_['count']} | {(rr_.get('how') or rr_['why'])[:100]}")
            log("[retry] " + read_retry.summary_line(retry_sum))
        except Exception as e:  # noqa: BLE001
            log(f"[retry] skipped: {e.__class__.__name__}: {str(e)[:100]}")
    try:                                                                # round 11 item 2: did the SPPP probe run in this process, and what did it find?
        from . import read_routes
        if "up" in read_routes._SPPP_UP:
            portals.update(st, today, sppp_up=bool(read_routes._SPPP_UP["up"]))
    except Exception:  # noqa: BLE001
        pass
    vision_sum = None
    if C.VISION_PASS and not args.no_gemini and not args.dry_run:      # round 9 item 3: AI image reading for garbled notices of Apply / Check leads (caps in config, one call per notice)
        try:
            check_clock("vision pass", log)
            vrows, vcnt = vision_pass.run(st, today, log=log)
            for vr in vrows:
                log(f"[vision] {vr['status']}: {vr['title'][:70]} | {vr['old']} -> {vr['new']} | {vr['reason'][:100]}")
            vision_sum = vision_pass.summary_for_health(vcnt)
        except Exception as e:  # noqa: BLE001
            log(f"[vision] pass skipped: {e.__class__.__name__}: {str(e)[:100]}")
    open_leads = [r for r in st["leads"].values() if not r.get("dismissed") and not r.get("foreign") and rules.days_left(r.get("closing"), today) is not None and rules.days_left(r.get("closing"), today) >= 0]
    ctx = dict(retry=retry_sum, vision=vision_sum, open_leads=open_leads, eproc_note=eproc_note, portals=portals.current(st, today), company_changes=(company_rep or {}).get("alerts", []), company_stats=company_stats(), schemes=schemes_ctx(schemes_rep), discovery=discovery_ctx(disc_rep, disc_status), date=today, now=now, summary=summary, problems=problems, gap_note=gap_note, A=A, B=B, C=Cc, foreign=F, closing=closing, outside_n=len(outside),
               pending=(f"Waiting for Gemini: {len(st['pending_cards'])} cards, {len(st['pending_critic'])} leads" if (st["pending_cards"] or st["pending_critic"]) else ""),
               hand_doc_url=hand.get("doc_url", ""), hand_n=hand.get("count", 0), late=late, outside=outside[:60], updates=updates, held=held,
               awards=AW, not_eligible=NE, theme_miss=[r for r in Cc if r.get("g_fit") == 0], shoot=sec["shoot"], get_on_list=sec["get_on_list"], empanelment_other=sec["empanelment_other"], not_ches_work=sec["not_ches_work"],
               dropped_today=[dict(v, id=k) for k, v in st.get("dropped", {}).items() if v.get("first_seen") == today.isoformat()])
    for u in st.pop("undelivered", []):              # round 2 (audit 25): a day file that failed to send yesterday is named today
        H.flag(f"day file not delivered on {u.get('date')}: {u.get('path')}")
        problems.append(f"day file not delivered on {u.get('date')}: {u.get('path')}")
    msgs_full = render.build_messages(ctx)            # the old long message: kept in the held file and day file, no longer what WhatsApp carries
    html_path = os.path.join(day_dir, "today.html")
    open(html_path, "w", encoding="utf-8").write(render.build_html(ctx))
    pdf_path = None
    if C.REPORT_V3:                                    # round 7 (item 5): reader's report; maintainer detail goes to health.txt
        try:                                           # round 8: ONE Hydrogen-low call for every title in the report; a failed call or a title that fails the fact check falls back to plain code
            rsec = report_v3.sections(ctx)                 # NOT `sec`: that name is the partition dict used further down
            ctx["short_titles"] = report_v3.plain_titles(rsec["apply"] + rsec["check"] + rsec["new"] + rsec["today"] + rsec["stretch"], call=None if args.no_gemini else gemini.call, log=log)
        except Exception as e:  # noqa: BLE001
            log(f"[report] plain titles skipped: {e.__class__.__name__}")
        pdf_path, pdf_problem, _lvl = report_v3.build_pdf(ctx, day_dir)
        if pdf_problem:
            H.flag(pdf_problem)
            ctx["problems"] = list(ctx["problems"]) + [pdf_problem]
        open(os.path.join(day_dir, "health.txt"), "w", encoding="utf-8").write(report_v3.health_txt(ctx))
        try:                                           # round 9 (item 4): today's AI call total by stage also goes into the day file
            with open(html_path, "a", encoding="utf-8") as fh:
                fh.write(f"<p><small>{gemini.totals_line()}</small></p>")
        except OSError:
            pass
        msgs = [report_v3.short_text(ctx)]
    elif C.REPORT_V2:                                  # round 6 (S4): <= 8 lines + a one-page PDF
        pdf_path, pdf_problem, _lvl = report_short.build_pdf(ctx, day_dir)
        if pdf_problem:
            H.flag(pdf_problem)
            ctx["problems"] = list(ctx["problems"]) + [pdf_problem]
        msgs = [report_short.short_text(ctx)]
    else:
        msgs = msgs_full
    json.dump({k: v for k, v in ctx.items() if k not in ("date", "now")} | {"date": str(today)}, open(os.path.join(day_dir, "today.json"), "w"), indent=1, default=str)
    log("\n----- MESSAGE -----\n" + "\n=====\n".join(msgs) + "\n-------------------")
    if args.dry_run:
        log("[dry-run] nothing sent, state not saved")
        return True
    keys = [rules.lead_key(x) for v in sec.values() for x in v]
    attach = render.needs_attachment(msgs_full, ctx) or any(r.get("restored") for r in fresh)
    if getattr(args, "hold_send", False):              # 20 Nov: real run, message held for the operator's yes; leads NOT marked sent until it goes out
        held = os.path.join(C.DATA, "outbox", f"held-{today.isoformat()}.json")
        json.dump(dict(msgs=msgs, msgs_full=msgs_full, html=html_path, pdf=pdf_path, attach=attach, keys=keys, made=now.isoformat()), open(held, "w"), indent=1)
        S.save(st)
        log(f"[hold-send] message held ({len(msgs)} parts), not sent: {held}. Send with: python -m tradar.send_held")
        H.save()
        return True
    for k in keys:                                     # only leads that appear in a section (message or day file) count as sent
        st["sent"][k] = today.isoformat()
    S.save(st)                                         # 20 Nov (C32): save BEFORE sending, so a crash or watchdog after sending cannot resend
    for m in msgs:
        notify.deliver(m, kind="msg", log=log)
    if pdf_path:
        if notify.send_document(pdf_path, f"CHES radar {today}: one-page report") is False:
            st.setdefault("undelivered", []).append(dict(date=today.isoformat(), path=pdf_path))
            log(f"[notify] PDF NOT delivered: {pdf_path} (named in tomorrow's problems)")
    if attach:                                         # 20 Nov (C27): also attach the day file for awards and restored leads
        if notify.send_document(html_path, f"Tender radar {today}: full detail") is False:
            st.setdefault("undelivered", []).append(dict(date=today.isoformat(), path=html_path))
            log(f"[notify] day file NOT delivered: {html_path} (named in tomorrow's problems)")
            S.save(st)
    H.save()
    return True


def recheck_deadlines(st, today, force_keys, log, args, limit=90):
    """Re-read the detail page of every open tracked lead (corrigendum matches first) and move the closing date if the source changed it."""
    out, n = [], 0
    order = sorted(st["leads"].items(), key=lambda kv: (kv[0] not in force_keys, kv[1].get("prio", "C"), kv[1].get("closing") or "9999"))
    for k, r in order:
        if n >= limit or args.no_agg:
            break
        dl = rules.days_left(r.get("closing"), today)
        if dl is None or dl < 0 or r.get("kind") == "notice-board":
            continue
        url = next((u for u in r.get("urls", []) if "tenderdetail.com" in u or "bidassist.com" in u), None)
        if not url:
            continue
        n += 1
        import time
        time.sleep(C.FETCH_PAUSE)
        d = fetch_agg.fetch_detail(dict(url=url, source="TenderDetail" if "tenderdetail.com" in url else "BidAssist"))
        r["last_checked"] = today.isoformat()
        if not d:
            continue
        old = rules.apply_closing_update(r, d.get("closing"), today)
        if old:
            out.append(dict(what=r.get("what") or r.get("title", ""), prio=r.get("prio", "C"), old=old, new=r["closing"], url=url))
    log(f"[updates] re-read {n} tracked leads | deadline changes {len(out)}")
    return out


def is_due(src, last_ok, today):
    """20 Nov (C22/G23): days since the last OK read >= the cadence interval. Retired sources are never due. Never read -> due."""
    if src.get("retired"):
        return False
    if not last_ok:
        return True
    try:
        gap = (today - dt.date.fromisoformat(last_ok[:10])).days
    except ValueError:
        return True
    return gap >= C.CADENCE_DAYS.get(src.get("cadence", "daily"), 1)


def job_detail_text(url):
    """Plain-HTTP read of a DevNet job page, hard 30 s timeout. '' on any failure (then the notice is kept, never dropped on a failed read)."""
    try:
        st_, body = fetch_agg.get(url, 30)
        return fetch_pages.to_text(body, url) if st_ == 200 and body else ""
    except Exception:  # noqa: BLE001
        return ""


def suspected_job_text(L, reader=None):
    """Round 2: the DevNet detail text when Python SUSPECTS a job ad (strong marker + 2 concepts, title not a call), else ''."""
    url = L.get("url") or ""
    if "jobdescription.aspx" not in url:
        return ""
    t = (reader or job_detail_text)(url)
    return t if t and kinds.py_kind(L.get("title", ""), t) == "job" else ""


def is_job_ad(L, reader=None):
    """Suspected only (kept for callers/tests). A drop needs judge.confirm_job with quotes."""
    return bool(suspected_job_text(L, reader))


def prune_seen(st, today):
    """Round 2 (8b): seen_cards whose closing date is C.SEEN_PRUNE_DAYS+ days past are MOVED to data/eproc/seen-pruned-<date>.json (never deleted)."""
    cut = (today - dt.timedelta(days=C.SEEN_PRUNE_DAYS)).isoformat()
    old = {k: v for k, v in st["seen_cards"].items() if v.get("closes") and v["closes"] < cut}
    if not old:
        return 0
    os.makedirs(os.path.join(C.DATA, "eproc"), exist_ok=True)
    p = os.path.join(C.DATA, "eproc", f"seen-pruned-{today.isoformat()}.json")
    prev = S.read_json(p, {})
    prev.update(old)
    S.write_json(p, prev)
    for k in old:
        st["seen_cards"].pop(k, None)
    return len(old)


def signal_lines(text):
    """Round 2: lines of a page read for the first time that carry a notice word, date or link (judged instead of swallowed as baseline)."""
    from .diff import NOISE, SIGNAL, lines_of
    out = []
    for ln in lines_of(text):
        if ln not in out and SIGNAL.search(ln) and not NOISE.search(ln):
            out.append(ln)
    return out


def page_drop_id(dr):
    import hashlib
    return f"page:{dr.get('page_id', '')}:" + hashlib.sha1((dr.get("title") or dr.get("quote") or dr.get("reason") or "").encode()).hexdigest()[:12]


def write_day_json(today, name, obj):
    d = os.path.join(C.DATA, "runs", today.isoformat())
    os.makedirs(d, exist_ok=True)
    S.write_json(os.path.join(d, name), obj)


def log_drop(st, L, reason, today, amount=None):
    """20 Nov (C05): every filter drop is recorded so a later rule change can replay it instead of losing the lead for good."""
    st.setdefault("dropped", {})[str(L.get("id"))] = dict(reason=reason, amount=amount, closing=L.get("closing") or "", first_seen=today.isoformat(),
                                                         title=(L.get("title") or "")[:200], url=L.get("url") or "", source=L.get("source") or "", card_closes=L.get("card_closing") or "")


def attach_notice(L, d=None, page_url=None):
    """16 Nov: read the issuer's own notice (PDF/DOCX, OCR if scanned) so the critic never grades from an aggregator title alone.
    20 Nov: full text stored per lead (data/docs/), then hard eligibility + notice facts (query date, email, reserves-the-right) from the FULL text."""
    r = notice_doc.read_page_notice(page_url, L.get("id")) if page_url else notice_doc.read_notice((d or {}).get("doc_urls") or [], L.get("id"))
    L["notice_text"], L["notice_how"], L["notice_error"], L["notice_path"] = r["text"], r["how"], r["error"], r.get("path", "")
    L["notice_scans_unread"], L["notice_wrapper_only"], L["notice_skipped"] = r.get("scans_unread", 0), bool(r.get("wrapper_only")), r.get("skipped", [])      # round 10: scans for the AI image reader; a portal summary alone is not a read notice
    L["doc_urls"] = list(((d or {}).get("doc_urls") or r.get("doc_urls") or []))[:8]
    L["notice_reader"] = notice_doc.READER_VERSION
    full = r.get("full") or ""
    L["notice_closing"] = (r.get("gem") or {}).get("bid_end_iso", "")      # round 5: the GeM bid's own end date (a board lead often has none)
    el = eligibility.evaluate(full, title=L.get("title") or "")
    L["eligibility"], L["elig"] = el["status"], el
    nf = eligibility.notice_facts(full, L.get("closing"))
    L["query_deadline"], L["submit_email"], L["reserves_right"] = nf["query_deadline"], nf["submit_email"], nf["reserves_right"]
    return L


def sppp_detail(c, root=None):
    """Round 8 item 1: an SPPP card's own detail page + NIB/bid PDFs (saved by fetch_sppp). Returns the detail dict, or None when nothing was saved."""
    from . import fetch_sppp
    m = fetch_sppp.read_manifest(c.get("tender_id") or "", root)
    if not m or not m.get("files"):
        return None
    txt = ""
    try:
        with open(os.path.join(fetch_sppp.doc_dir(c["tender_id"], root), "detail.txt"), encoding="utf-8") as f:
            txt = f.read()
    except OSError:
        pass
    f = fetch_sppp.detail_fields(txt)
    return dict(doc_urls=["sppp-local:" + p for p in m["files"] if p.endswith(".pdf")][:5] + ["sppp-local:" + p for p in m["files"] if p.endswith(".txt")][:1],
                authority_name=f.get("entity", ""), closing=c.get("closes", ""), ubn=c["tender_id"], captcha=bool(m.get("captcha")), nib=f.get("nib", ""), bid_amount=f.get("bid_amount", ""))


def fetch_agg_detail(c):
    if c.get("source") == "Rajasthan SPPP":
        return sppp_detail(c)
    if c.get("src_kind") == "eproc":
        return None                                    # GePNIC detail links are session-bound; the lead carries the Tender ID instead
    import time
    time.sleep(C.FETCH_PAUSE)
    return fetch_agg.fetch_detail(c)


def run_pages(st, args, log, now, H, outside):
    today = now.date()
    sources = S.read_json(C.SOURCES_FILE, [])
    due = [s for s in sources if is_due(s, st["pages"].get(s["pid"], {}).get("last_ok"), today)]
    if args.limit_pages:
        due = due[:args.limit_pages]
    res = fetch_pages.fetch_all(due, lambda pid: len(fetch_pages.load_old(pid) or ""), log=log)
    by_pid = {s["pid"]: s for s in due}
    per_src = {}                                   # health is per source (all of its pages), not per page
    for pid, r in res.items():
        s = by_pid[pid]
        d = per_src.setdefault(s["source_id"], dict(name=s["name"], ok=0, bad=0, chars=0, why="", url=s["url"]))
        if r["text"]:
            d["ok"] += 1
            d["chars"] += len(r["text"])
        else:
            d["bad"] += 1
            d["why"] = r["error"]
    for sid, d in per_src.items():
        good = d["ok"] > 0 and d["bad"] == 0
        H.record(f"src:{sid}", d["name"], good, d["chars"] or None, d["why"] or f"{d['bad']} page(s) failed", url=d["url"])
        if str(d["why"]).startswith("DEAD"):
            H.flag(f"DEAD source: {d['name']} ({d['why']}). Retire it in config/sources.json and find where it posts now.")
        H.src_total += 1
        H.src_ok += 1 if good else 0

    def keep_snapshot(pid, text):
        if args.dry_run:
            os.makedirs(os.path.join(C.DATA, "runs", today.isoformat(), "pages"), exist_ok=True)
            open(os.path.join(C.DATA, "runs", today.isoformat(), "pages", f"{pid}.txt"), "w", encoding="utf-8").write(text)
        else:
            fetch_pages.save_page(pid, text, today.isoformat())
            st["pages"][pid] = dict(last_ok=today.isoformat(), chars=len(text))

    blocks, restructured, baselined, filtered_log = [], [], 0, {}
    for pid, r in res.items():
        if not r["text"]:
            continue
        s = by_pid[pid]
        lines, info = new_lines(fetch_pages.load_old(pid), r["text"])
        if info["filtered"]:
            filtered_log[pid] = dict(name=s["name"], filtered=[dict(line=ln[:300], reason=why) for ln, why in info["filtered"]])
        if info["baseline"]:
            baselined += 1
            lines = signal_lines(r["text"])         # round 2: a first read (new source, lost baseline) is judged too, never swallowed as 'old'
        if info["restructured"]:
            restructured.append(s["name"])           # round 2 (audit 6): lines are still judged; only the health flag says the layout moved
        if lines:
            blocks.append(dict(page_id=pid, name=s["name"], url=s["url"], lines=lines, text=r["text"]))
        else:
            keep_snapshot(pid, r["text"])          # nothing to judge (every new line is in filtered_log with its reason): safe to move the baseline
    if restructured:
        H.flag("page layout changed a lot (lines still judged, check the day file): " + ", ".join(sorted(set(restructured))[:5]))
    write_day_json(today, "pages_filtered.json", filtered_log)
    log(f"[pages] changed pages {len(blocks)} | new baselines {baselined} | lines filtered (logged) {sum(len(v['filtered']) for v in filtered_log.values())}")
    leads = []
    if blocks and not args.no_gemini:
        kept, dropped, q, judged = judge.page_pass(blocks, log=log)
        if q:
            H.flag("Gemini quota reached during notice-board review: some changed pages will be re-read next run")
        for b in blocks:
            if b["page_id"] in judged:
                keep_snapshot(b["page_id"], b["text"])   # baseline moves only after EVERY chunk of the new lines was judged
        for dr in dropped:                               # round 2 (audit 2-5): every page-pass drop is recorded with its reason
            src = by_pid.get(str(dr.get("page_id")), {})
            log_drop(st, dict(id=page_drop_id(dr), title=dr.get("title"), url=src.get("url", ""), source=src.get("name", "")),
                     "page pass: " + dr["reason"], today)
        log(f"[pages] notices kept {len(kept)} | dropped {len(dropped)} (each logged with its reason in st['dropped'])")
        reads = jobs_checked = 0
        block_text = {str(b["page_id"]): b["text"] for b in blocks}
        for n in kept:
            s = by_pid[str(n["page_id"])]
            n = rules.repair_id_title(n, block_text.get(str(n["page_id"])))        # round 7 item 4: 'Tender ID: ...' is not a title; the board's own titled link line is
            L = rules.make_page_lead(s, n, today)
            if L["closing"] and L["closing"] < today.isoformat():
                log_drop(st, L, "closed (deadline on the board is past)", today)
                continue
            if kinds.is_bad_type(L.get("g_type")):
                log_drop(st, L, f"kind: {L.get('g_type')}", today)
                continue
            jt = suspected_job_text(L)                      # round 2: Python only SUSPECTS a job ad; Gemini must confirm with quotes before a drop
            if jt:
                if jobs_checked < C.JOB_CONFIRM_MAX and not args.no_gemini:
                    jobs_checked += 1
                    v = judge.confirm_job(L, jt, log=log)
                    if v.get("is_job") == "yes" and v.get("quotes"):
                        log_drop(st, L, "kind: job ad, confirmed by Gemini with quotes: " + " | ".join(q[:80] for q in v["quotes"][:3]), today)
                        continue
                    L["job_check"] = f"suspected job ad, not confirmed ({v.get('is_job', 'no answer')}): kept"
                else:
                    L["job_check"] = "suspected job ad, not checked today (cap or Gemini off): kept"
            own = rules.own_notice_url(L, s.get("url"))      # round 5: a listing row's own link may sit in its quote ('[https://.../jobdescription.aspx?job_id=308676] 10 Dec 2026')
            if own and own != L.get("url"):
                L["url"], L["urls"] = own, [own] + [u for u in (L.get("urls") or []) if u != own]
            if reads < C.MAX_PAGE_READS and L.get("url") and L["url"] != s.get("url"):
                reads += 1                                   # 20 Nov (item 1, C11): read the notice's own page + attachments, then eligibility
                attach_notice(L, page_url=L["url"])
                if L.get("notice_closing") and not L.get("closing"):
                    L["closing"] = L["notice_closing"]
                if not L.get("closing") and L.get("notice_text"):
                    L["closing"] = rules.closing_from_notice(notice_doc.full_text(L))      # round 7 item 4: a labelled 'Last date' in the issuer's own notice
                if L.get("notice_closing") and L["notice_closing"] < today.isoformat() and (not L.get("closing") or L["closing"] < today.isoformat()):
                    log_drop(st, L, f"closed (the bid itself ended {L['notice_closing']})", today)
                    continue
                if L["tier"] == 0 and L.get("notice_text"):
                    L["tier"] = rules.tier_from_text(notice_doc.full_text(L)) or 0
            rec = rules.grade_page(L, today)
            if rec is None:
                if L["tier"] == 3:
                    outside.append(dict(L, what=L["title"][:160], prio="-", risks=[], ngo="", fit=L.get("g_reason", "")))
                    log_drop(st, L, "outside footprint", today)
                else:
                    log_drop(st, L, f"not graded (type {L.get('g_type')})", today)
                continue
            dup = rules.find_duplicate(rec, st["leads"])
            if dup:
                for u in rec.get("urls", []):
                    if u not in st["leads"][dup].setdefault("urls", []):
                        st["leads"][dup]["urls"].append(u)
                continue
            leads.append(rec)
    elif blocks:
        log("[pages] Gemini skipped: changed pages keep their old baseline")
    return leads


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--hold-send", action="store_true", help="full run, state saved, message held in data/outbox/held-<date>.json until tradar.send_held")
    ap.add_argument("--no-agg", action="store_true")
    ap.add_argument("--no-pages", action="store_true")
    ap.add_argument("--no-gemini", action="store_true")
    ap.add_argument("--no-eproc", action="store_true")
    ap.add_argument("--no-company", action="store_true", help="skip the weekly company CSR route watch")
    ap.add_argument("--no-discovery", action="store_true", help="round 10: skip the weekly web-discovery slice (use for test runs; a forced run otherwise runs it, up to 25 minutes). Scheduled runs are unchanged")
    ap.add_argument("--limit-pages", type=int, default=0)
    args = ap.parse_args(argv)
    if S.read_json(C.FLAGS_FILE, {}).get("HOLD_SEND_UNTIL_APPROVED"):
        args.hold_send = True                          # 20 Nov (the operator): no unreviewed send until he approves one new-format message
    now = dt.datetime.now()
    day_dir = os.path.join(C.DATA, "runs", now.date().isoformat())
    os.makedirs(day_dir, exist_ok=True)
    log = log_to(os.path.join(day_dir, "run.log"))
    st = S.load()
    ok, why = should_run(st, now, args.force or args.dry_run)
    if not ok:
        print(f"skip: {why}")
        return 0
    if not acquire_lock():
        print("skip: another run holds the lock")
        return 0
    st = S.load()                                      # round 2 (audit 28): state is read AFTER the lock, so a run killed meanwhile can't be overwritten
    if not args.dry_run and not getattr(args, "skip_net_check", False):
        gate = pre_run_gate()                          # round 3: a DarkWake or no network is not an attempt and never an alert
        if gate:
            log(f"[gate] {gate}: not running now; no attempt counted, no alert; the next tick tries again")
            release_lock()
            return 0
    for n in LOCK_NOTE:
        log("[lock] " + n)
    RUN_STARTED[0] = dt.datetime.now()
    netguard.WATCH[0] = netguard.SleepWatch().start()
    dog = start_watchdog(log, args)
    try:
        S.backup()
        key = now.date().isoformat()
        r = st["runs"].setdefault(key, dict(attempts=0))
        if not args.dry_run:
            r["attempts"] += 1
            r["last_attempt"] = now.isoformat(timespec="seconds")
            S.save(st)
        log(f"=== run {now.isoformat(timespec='seconds')} attempt {r['attempts']} force={args.force} dry={args.dry_run} ===")
        if not st["seen_cards"] and not args.no_agg:
            raise RuntimeError("state has no seen_cards: run `python -m tradar.seed` first, otherwise the first run floods with old tenders")
        run(st, args, log, now)
        if not args.dry_run:
            r["ok"] = True
            r["finished"] = dt.datetime.now().isoformat(timespec="seconds")
            st["last_success"] = r["finished"]
            S.save(st)
        log("=== done ===")
        return 0
    except Exception as exc:  # noqa: BLE001
        tb = traceback.format_exc()
        log(tb)
        if INFLIGHT and not args.dry_run:               # round 2: any crash (not only a clock stop) re-queues judged candidates with labels
            requeue_inflight(st, log)
        attempts = st["runs"].get(now.date().isoformat(), {}).get("attempts", 1)
        w = netguard.WATCH[0]
        kind = netguard.classify(tb, slept=bool(w and w.slept))
        retry_at = dt.datetime.now() + dt.timedelta(minutes=C.MIN_MINUTES_BETWEEN_ATTEMPTS) if attempts < C.MAX_ATTEMPTS_PER_DAY else None
        text = netguard.alert_text(kind, attempts, C.MAX_ATTEMPTS_PER_DAY, f"{exc.__class__.__name__}: {exc}", retry_at, (w.events if w else None))
        log(f"[failure] {kind}: {text.splitlines()[-1]}")
        if not args.dry_run and netguard.should_alert(kind, attempts, C.MAX_ATTEMPTS_PER_DAY):    # round 3: network trouble alerts only on the last attempt
            notify.deliver(text, kind="alert", log=log)
        return 1
    finally:
        dog.cancel()
        if netguard.WATCH[0]:
            netguard.WATCH[0].stop()
        release_lock()


def pre_run_gate(awake=None, net=None):
    """'' when the run may start, else the reason. Round 3: a Mac in DarkWake (maintenance wake, about 20 s before it sleeps again) or no network."""
    if not (awake or netguard.awake)():
        return "Mac is asleep (DarkWake / maintenance wake: no Graphics in pmset systemstate)"
    ok, why = (net or netguard.network_ok)()
    return "" if ok else f"no network ({why})"


def start_watchdog(log, args, minutes=None, on_fire=None):
    """Wall-clock limit on the whole run. A hung fetch can never block the next day again: kill our process tree, alert loudly, free the lock, exit."""
    minutes = minutes or C.RUN_MAX_MIN

    def fire():
        msg = f"{C.MSG_PREFIX} RUN KILLED by watchdog after {minutes} min (hung). No message today from this run; next tick retries."
        try:
            log("[watchdog] " + msg)
            if on_fire:
                return on_fire(msg)
            kill_tree(os.getpid(), include_self=False)
            w = netguard.WATCH[0]
            if w and w.slept:
                log("[watchdog] the Mac slept during this run: treated as network trouble, no alert (the next tick retries)")
            elif not args.dry_run:
                notify.deliver(msg, kind="alert", log=log)
        finally:
            if not on_fire:
                release_lock()
                os._exit(3)
    t = threading.Timer(minutes * 60, fire)
    t.daemon = True
    t.start()
    return t


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)          # never wait on an abandoned worker thread at interpreter exit
