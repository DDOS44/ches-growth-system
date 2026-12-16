"""Re-render a held message (run --hold-send) from that day's today.json with the CURRENT render code. No fetch, no model call.
Report v3 (round 11): the held message is the short WhatsApp text; this rebuilds it, the PDF and health.txt, with `open_leads` read from the CURRENT state (so a re-grade or a re-read since the run shows)
and the portal status from the current state. Plain titles come from today.json (the one model call of that run); a lead without one gets the plain-code title. The old PDF and health.txt are copied to data/backup first.
  python -m tradar.rerender_held [--date YYYY-MM-DD]"""
import argparse
import datetime as dt
import json
import os
import shutil

from . import config as C, render


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--from-state", action="store_true", help="re-partition the held leads from their CURRENT state records (after reeval/fixes)")
    a = ap.parse_args(argv)
    day = os.path.join(C.DATA, "runs", a.date)
    held = os.path.join(C.DATA, "outbox", f"held-{a.date}.json")
    ctx = json.load(open(os.path.join(day, "today.json")))
    h = json.load(open(held))
    ctx["date"] = dt.date.fromisoformat(a.date)
    ctx["now"] = dt.datetime.fromisoformat(h["made"])
    if a.from_state:
        from . import state as S
        from .fetch_eproc import GOODS_WORKS, HARD_GOODS, SERVICE_STRONG
        st = S.load()
        recs = [st["leads"][k] for k in h["keys"] if k in st["leads"] and not st["leads"][k].get("dismissed")]      # round 4: a dismissed lead never comes back into a re-rendered message
        recs += [st["leads"][k] for k in st.get("restore_alerts", []) if k in st["leads"] and k not in h["keys"] and not st["leads"][k].get("dismissed")]
        sec, held_ = render.partition(recs)
        recs = [dict(r, open_empanelment=r.get("open_empanelment") and not (HARD_GOODS.search(r.get("title") or "") or (GOODS_WORKS.search(r.get("title") or "") and not SERVICE_STRONG.search(r.get("title") or ""))))
                for r in recs]
        for name in ("A", "B", "C", "awards", "not_eligible", "late", "shoot", "get_on_list", "empanelment_other", "not_ches_work"):
            ctx[name] = sec[name]
        ctx["foreign"], ctx["held"] = sec["foreign"], held_
        h["keys"] = [ (__import__("tradar.rules", fromlist=["lead_key"]).lead_key(x)) for v in sec.values() for x in v]
    if C.REPORT_V3 and "open_leads" in ctx:
        from . import portals, report_v3, rules, state as S
        st = S.load()
        d0 = ctx["date"]
        ctx["open_leads"] = [r for r in st["leads"].values() if not r.get("dismissed") and not r.get("foreign") and rules.days_left(r.get("closing"), d0) is not None and rules.days_left(r.get("closing"), d0) >= 0]
        ctx["portals"] = portals.current(st, d0)
        bk = os.path.join(C.DATA, "backup", f"rerender-{a.date}-{dt.datetime.now().strftime('%H%M%S')}")
        os.makedirs(bk, exist_ok=True)
        for f in ("report.pdf", "report.html", "health.txt", "today.json"):
            if os.path.exists(os.path.join(day, f)):
                shutil.copy2(os.path.join(day, f), os.path.join(bk, f))
        pdf_path, pdf_problem, _lvl = report_v3.build_pdf(ctx, day)
        if pdf_problem:
            ctx["problems"] = list(ctx.get("problems") or []) + [pdf_problem]
            print(f"PDF problem: {pdf_problem}")
        open(os.path.join(day, "health.txt"), "w", encoding="utf-8").write(report_v3.health_txt(ctx))
        h["pdf"] = pdf_path or h.get("pdf")
        h["msgs"] = [report_v3.short_text(ctx)]
        json.dump(h, open(held, "w"), indent=1)
        print(f"re-rendered report v3 (message, PDF, health.txt; old files in {bk}) -> {held}")
        print("\n" + h["msgs"][0])
        return
    h["msgs"] = render.build_messages(ctx)
    json.dump(h, open(held, "w"), indent=1)
    print(f"re-rendered {len(h['msgs'])} parts -> {held}")


if __name__ == "__main__":
    main()
