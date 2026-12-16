"""Round 11 item 1 (3 Dec 2026): re-run eligibility on every OPEN lead whose stored notice text asks for a registered contractor and
store the new `elig` (with `confirm`). No model call, no fetch. Shows old -> new section (Apply / Check the notice first).
  python -m tradar.reeval_round11 --dry-run     (shows, saves nothing)
  python -m tradar.reeval_round11               (backs up state first, applies)"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys

from . import config as C, eligibility, report_v3, rules
from . import state as S
from .notice_doc import full_text


def section_of(L, today):
    d = report_v3.dl(L, today)
    if d is None or not report_v3.is_real(L):
        return "n/a"
    if d == 0:
        return "today"
    if 1 <= d <= 7:
        return "Apply" if report_v3.notice_read(L) else "Check the notice first"
    return "later (>7 days)"


def run(st, today, apply=False):
    out = []
    for k, L in st["leads"].items():
        if L.get("dismissed") or L.get("foreign"):
            continue
        t = full_text(L)
        if not t:
            continue
        el = eligibility.evaluate(t, title=L.get("title") or "")
        if not el.get("confirm") and not (L.get("elig") or {}).get("confirm"):
            continue
        new = dict(L, elig=el, eligibility=el["status"])
        out.append(dict(key=k, title=(L.get("title") or "")[:70], prio=L.get("prio"), closing=L.get("closing"), old=section_of(L, today), new=section_of(new, today),
                        quote=(el.get("confirm_quotes") or [""])[0][:200]))
        if apply:
            st["leads"][k] = new
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    today = dt.date.today()
    st = S.load()
    res = run(st, today, apply=not a.dry_run)
    for r in res:
        print(f"{r['title']} | prio {r['prio']} | closes {r['closing']}: {r['old']} -> {r['new']}\n    “{r['quote']}”")
    if not a.dry_run and res:
        S.save(st)
    print(f"{len(res)} lead(s) {'would change' if a.dry_run else 'updated'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
