"""Round 6 (S6, step 11): a link the operator forwards goes straight into the discovery read.

  python -m tradar.add_link <url> [<url> ...]      read and judge these links now (1 model call per 3 links)
  python -m tradar.add_link                        read and judge whatever is in data/inbox_links.txt
  python -m tradar.add_link --queue-only <url>     only write it to the inbox (the weekly run reads it first)

data/inbox_links.txt: one link per line, '#' lines ignored. A processed line moves to data/inbox_done.txt with the date and
the outcome; nothing is deleted silently. A link that is already a watched company route, or already judged, is answered
from what we hold and costs no model call."""
import datetime as dt
import os
import sys

from . import config as C
from . import csr_companies as CC
from . import discovery as D
from . import discovery_read as DR
from . import state as S


def inbox_lines(path=None):
    p = path or DR.INBOX_FILE
    if not os.path.exists(p):
        return []
    out = []
    for ln in open(p, encoding="utf-8").read().splitlines():
        ln = ln.split("#")[0].strip() if ln.strip().startswith("#") else ln.strip()
        if ln and ln.split()[0].startswith(("http://", "https://")):
            out.append(ln.split()[0])
    return out


def register(urls, registry, today, companies=None):
    """Put links into the registry as 'to_read' (source inbox, no triage). Returns [(url, canon, state)] where state is
    new | already_watched:<company id> | already_judged | already_queued | invalid."""
    companies = companies if companies is not None else CC.load()
    known = {D.canonical(u["url"]): c["id"] for c in companies for u in c["urls"]}
    rows = []
    for u in urls:
        cu = D.canonical(u)
        if not cu:
            rows.append((u, "", "invalid"))
        elif cu in known:
            rows.append((u, cu, f"already_watched:{known[cu]}"))
        elif cu in registry["urls"] and registry["urls"][cu].get("status") == "judged":
            rows.append((u, cu, "already_judged"))
        else:
            e = registry["urls"].get(cu)
            if e and e.get("status") == "to_read":
                rows.append((u, cu, "already_queued"))
                continue
            registry["urls"][cu] = dict(url=u, first_seen=today.isoformat(), last_seen=today.isoformat(), title="", snippet="", hits=[], status="to_read", source="inbox", score=100)
            rows.append((u, cu, "new"))
    return rows


def register_inbox(registry, today, companies=None, path=None):
    return register(inbox_lines(path), registry, today, companies)


def finish_inbox(rows, outcomes, today, path=None, done=None):
    """Move processed inbox lines to the done file with their outcome; keep unprocessed lines in the inbox."""
    p, d = path or DR.INBOX_FILE, done or DR.INBOX_DONE
    if not os.path.exists(p):
        return
    kept, moved = [], []
    cans = {u: c for u, c, _ in rows}
    for ln in open(p, encoding="utf-8").read().splitlines():
        u = ln.split()[0] if ln.strip() and not ln.strip().startswith("#") else ""
        if u in cans and cans[u] in outcomes:
            moved.append(f"{today.isoformat()} | {outcomes[cans[u]]} | {u}")
        else:
            kept.append(ln)
    if moved:
        with open(d, "a", encoding="utf-8") as f:
            f.write("\n".join(moved) + "\n")
        S.write_text(p, "\n".join(kept) + ("\n" if kept else ""))


def outcome_of(canon, state, registry, opps):
    if state.startswith("already_watched"):
        return state
    if state == "invalid":
        return "invalid link"
    e = registry["urls"].get(canon, {})
    if state == "already_judged":
        return f"already judged earlier: {e.get('routed', '')}"
    it = opps["items"].get(canon)
    if it:
        return f"judged: {it['routed']}" + (f" ({it.get('funder', '')[:40]})" if it.get("funder") else "")
    if e.get("status") == "read_failed":
        return f"not read: {e.get('read_error', '')[:80]}"
    return "not judged yet (budget or quota); stays queued"


def add(urls, today, registry=None, opps=None, companies=None, fetch_all=None, pdf_reader=None, call=None, queue_only=False, log=print):
    """Register, then (unless queue_only) read and judge now. Returns (rows [(url, outcome, detail)], registry, opps, report)."""
    registry = registry if registry is not None else D.load_registry()
    opps = opps if opps is not None else DR.load_opps()
    companies = companies if companies is not None else CC.load()
    reg_rows = register(urls, registry, today, companies)
    report = None
    if not queue_only:
        new = [c for _, c, s in reg_rows if s in ("new", "already_queued")]
        if new:
            budget = max(1, -(-len(new) // DR.JUDGE_PER_CALL))
            report, opps = DR.process(registry, today, budget, companies, fetch_all=fetch_all, pdf_reader=pdf_reader, call=call, only=set(new), log=log)
    rows = []
    for u, cu, s in reg_rows:
        out = outcome_of(cu, s, registry, opps) if not (queue_only and s == "new") else "queued for the weekly run"
        it = opps["items"].get(cu)
        rows.append((u, out, (it or {}).get("quotes", {}).get("opportunity", "") if it else ""))
    return rows, registry, opps, report


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Forward a link to the radar.")
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--queue-only", action="store_true")
    a = ap.parse_args(argv)
    today = dt.date.today()
    from . import run as R
    if not R.acquire_lock():
        print("skip: the radar holds the lock right now; the link stays in the inbox, run again later")
        for u in a.urls:
            with open(DR.INBOX_FILE, "a", encoding="utf-8") as f:
                f.write(u + "\n")
        return 1
    try:
        urls = list(a.urls)
        from_inbox = not urls
        if from_inbox:
            urls = inbox_lines()
        elif a.queue_only:
            with open(DR.INBOX_FILE, "a", encoding="utf-8") as f:
                f.write("\n".join(urls) + "\n")
        if not urls:
            print("nothing to do: no link given and the inbox is empty")
            return 0
        rows, reg, opps, rep = add(urls, today, queue_only=a.queue_only)
        if not a.queue_only:
            S.write_json(D.URLS_FILE, reg)
            DR.save_opps(opps)
            outcomes = {D.canonical(u): o for u, o, _ in rows}
            finish_inbox([(u, D.canonical(u), "") for u, _, _ in rows], outcomes, today)
        for u, o, q in rows:
            print(f"{o} | {u}" + (f"\n   quote: {q}" if q else ""))
        if rep:
            print(f"read {rep['read']}, judged {rep['judged']}, model calls {rep['model_calls']}")
        return 0
    finally:
        R.release_lock()


if __name__ == "__main__":
    sys.exit(main())
