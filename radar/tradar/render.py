"""The daily WhatsApp message and the full HTML day file. Plain words, no em dashes."""
import datetime as dt
import html
import re

from . import config as C
from . import facts
from . import notify
from . import rules

E = html.escape


def fdate(iso):
    try:
        return dt.date.fromisoformat(iso).strftime("%-d %b")
    except (TypeError, ValueError):
        return "date ?"


def when(L, today):
    dl = rules.days_left(L.get("closing"), today)
    if dl is None:
        return f"closes: {L.get('deadline_shown') or 'not found, open the notice'}"
    return f"closes {fdate(L['closing'])} ({dl}d)" if dl >= 0 else f"closed {fdate(L['closing'])}"


def where(L):
    loc = (L.get("location") or "").replace("→", ",").strip(" ,")
    return loc[:48] or "place not stated"


def value(L):
    v = (L.get("value_text") or "").strip()
    out = f"{v[:24]}" if v and v.lower() not in ("ref. documents", "refer documents", "n/a") else "value not shown"
    return out + (f" · {L['emd_tag'][:60]}" if L.get("emd_tag") else "")       # 20 Nov: EMD tag rides in the value fragment, no extra line


DETAIL_HINTS = ("full_rfp_eoi", "full_grant_announcement", "rfp-tender-description", "jobdescription.aspx", "TenderNotice", "/detail-")


def link(L):
    """The most useful public link: a detail page beats a listing page or a login-gated page (vivo: NGOBOX detail, not OnePurpos).
    Round 3 (Erase Indifference mix-up): the lead's OWN url wins when it is a detail page; a url that belongs to another listing (a source page)
    is never chosen over it."""
    own = L.get("url") or ""
    urls = [u for u in (L.get("urls") or [own]) if u]
    if own and any(h in own for h in DETAIL_HINTS):
        return own
    return next((u for u in urls if any(h in u for h in DETAIL_HINTS)), own or (urls[0] if urls else ""))


def tag_line(L):
    return f" [{L['fcra_tag'][:60]}]" if L.get("fcra_tag") else ""


def restored(L):
    """'RESTORED (why): ' for a lead brought back by a migration; the reason is the lead's own restored text, shortened."""
    r = str(L.get("restored") or "")
    if not r:
        return ""
    if r.lower().startswith("correction:"):
        return "CORRECTION: "
    why = "small EMD now allowed" if "EMD" in r else r.split(";")[0][:50]
    return f"RESTORED ({why}): "


def long_block(L, i, today):
    lines = [f"{i}. {restored(L)}{L['what'][:170]}",
             f"   {(L.get('authority') or '')[:55]} · {where(L)}",
             f"   {when(L, today)} · {value(L)} · NGO: {L.get('ngo', '?')}",
             f"   Why: {str(L.get('fit') or '')[:150]}",
             f"   Check: {str((L.get('risks') or [''])[0])[:150]}"]
    if L.get("requirements"):
        lines.append("   Asks: " + " | ".join(r[:90] for r in L["requirements"][:3]))
    if L.get("fcra_tag"):
        lines.append(f"   FCRA: {L['fcra_tag'][:100]}")
    if L.get("kind") == "notice-board":
        lines.append("   Source: notice board (document not opened yet)")
    lines.append(f"   {link(L)}")
    return "\n".join(lines)


def short_line(L, today):
    return f"• {restored(L)}{L['what'][:95]} · {where(L)[:28]} · {when(L, today)}{tag_line(L)}\n  {link(L)}"


# 20 Nov (C07): ONE table decides which section a fresh lead goes to. First match wins. A lead that matches nothing is HELD with a reason,
# shown as a health line, and NOT marked sent, so a new prio or kind can never vanish silently. Every section is in the day file.
SECTIONS = [
    ("not_ches_work", lambda r: bool(r.get("not_ches_work")) and r.get("prio") in ("A", "B", "C")),   # round 5: engineering / audit / testing / IT / goods work: day file only, never a C
    ("late", lambda r: bool(r.get("late"))),
    ("awards", lambda r: r.get("prio") == "AW"),               # 20 Nov: award for existing work, own short-line section, never A/B
    ("not_eligible", lambda r: r.get("prio") == "FAIL"),       # round 2: 'OBVIOUS NO' (5x turnover, impossible bidder type, state experience CHES can't show)
    ("foreign", lambda r: bool(r.get("foreign"))),
    ("empanelment_other", lambda r: bool(r.get("empanelment_not_ches"))),                   # round 4: a panel that is not CHES work: day file only, never the message
    ("get_on_list", lambda r: bool(r.get("open_empanelment")) and r.get("prio") in ("A", "B", "C")),   # round 2: open empanelment call = get on the panel
    ("shoot", lambda r: bool(r.get("shoot")) and r.get("prio") in ("A", "B", "C")),                     # round 2: ~70%+ of criteria met, something missing
    ("A", lambda r: r.get("prio") == "A"),
    ("B", lambda r: r.get("prio") == "B"),
    ("C", lambda r: r.get("prio") == "C"),
]


def partition(fresh):
    """Return ({section: [leads sorted by closing]}, held). Invariant: every fresh lead is in exactly one section or in held."""
    out = {name: [] for name, _ in SECTIONS}
    held = []
    for r in fresh:
        if r.get("stale"):                                       # 20 Nov: an old notice is never rendered as open
            held.append(dict(r, reason=r["stale"]))
            continue
        name = next((n for n, test in SECTIONS if test(r)), None)
        if name is None:
            held.append(dict(r, reason=f"no message section for prio={r.get('prio')!r} kind={r.get('kind')!r}"))
        else:
            out[name].append(r)
    for name in out:
        out[name].sort(key=lambda r: (r.get("g_fit") == 0, r.get("closing") or "9999"))   # theme-weak C leads go after real C leads (they fill spare slots only)
    assert sum(len(v) for v in out.values()) + len(held) == len(fresh), "partition lost a lead"
    return out, held


def facts_footer(path=None):
    return "A means ready on paper only. Raghav Bhaiya confirms " + ", ".join(facts.registrations_line(path)[1][:3]) + " and past-experience facts before we apply."


def build_messages(x):
    today = x["date"]
    head = [f"{C.MSG_PREFIX} · {today.strftime('%a %-d %b')}",
            f"Ran {x['now'].strftime('%H:%M')} · " + " · ".join(x["summary"])]
    if x.get("gap_note"):
        head.append(x["gap_note"])
    if x["problems"]:
        head.append("⚠️ PROBLEMS (" + str(len(x["problems"])) + ")\n" + "\n".join(f" - {p[:200]}" for p in x["problems"][:8]))
    blocks = ["\n".join(head)]
    A, B, Cc, F = x["A"], x["B"], x["C"], x["foreign"]
    if not (A or B or Cc or F or x.get("updates") or x.get("awards") or x.get("not_eligible") or x.get("late") or x.get("held")
            or x.get("shoot") or x.get("get_on_list") or x.get("company_changes")):
        blocks.append("No new leads today. Radar is healthy and ran on schedule.")
    if x.get("shoot"):
        SH = x["shoot"]
        blocks.append(f"🎯 SHOOT THE SHOT ({len(SH)})\n(most criteria met; what is missing is listed, knock-out clauses named)\n" + "\n".join(
            f"• {restored(L)}{L['what'][:90]} · {where(L)[:24]} · {when(L, today)}\n  {criteria_line(L)[:170]}\n  {link(L)}" for L in SH[:C.MAX_LIST_IN_MSG])
            + more(SH, C.MAX_LIST_IN_MSG))
    if x.get("get_on_list"):
        GL = x["get_on_list"]
        blocks.append(f"📋 GET ON THE LIST ({len(GL)})\n(open empanelment: once on the panel, future work comes without open competition)\n" + "\n".join(
            short_line(L, today) + (f"\n  {criteria_line(L)[:150]}" if (L.get('elig') or {}).get('total') else "") for L in GL[:C.MAX_LIST_IN_MSG]) + more(GL, C.MAX_LIST_IN_MSG))
    if A:
        blocks.append(f"✅ READY ON PAPER (A) {len(A)}\n(home state, NGO allowed in the text, people-facing work, 5+ days left)")
        blocks += [long_block(L, i, today) for i, L in enumerate(A[:C.MAX_AB_IN_MSG], 1)]
    if B:
        blocks.append(f"🟡 WORTH A SHOT (B) {len(B)}\n(plausible, but NGO eligibility unclear, short window, or notice not opened yet)")
        blocks += [long_block(L, i, today) for i, L in enumerate(B[:C.MAX_AB_IN_MSG], 1)]
    extra = max(0, len(A) - C.MAX_AB_IN_MSG) + max(0, len(B) - C.MAX_AB_IN_MSG)
    if extra:
        blocks.append(f"+{extra} more A/B in the day file")
    if Cc:
        blocks.append(f"⚪ STRETCH (C) {len(Cc)}\n" + "\n".join(short_line(L, today) for L in Cc[:C.MAX_C_IN_MSG]) + (f"\n+{len(Cc) - C.MAX_C_IN_MSG} more in the day file" if len(Cc) > C.MAX_C_IN_MSG else ""))
    if x.get("awards"):
        AW = x["awards"]
        blocks.append(f"🏅 AWARDS FOR WORK ALREADY DONE ({len(AW)})\n" + "\n".join(
            short_line(L, today) + f"\n  {L.get('award_tag', '')[:110]}" for L in AW[:C.MAX_AW_IN_MSG]) + (f"\n+{len(AW) - C.MAX_AW_IN_MSG} more in the day file" if len(AW) > C.MAX_AW_IN_MSG else ""))
    if F:
        blocks.append(f"🌍 FOREIGN-FUNDED, FCRA question ({len(F)})\n" + "\n".join(short_line(L, today) for L in F[:6]) + more(F, 6))
    if x.get("late"):
        LT = x["late"]
        blocks.append(f"⏳ CLOSING TOO SOON ({len(LT)})\n(under {C.MIN_DAYS_FOR_LEAD} days left: only if you can move today)\n" + "\n".join(
            short_line(L, today) for L in LT[:C.MAX_LATE_IN_MSG]) + more(LT, C.MAX_LATE_IN_MSG))
    if x.get("not_eligible"):
        NE = x["not_eligible"]
        blocks.append(f"🚫 OBVIOUS NO ({len(NE)})\n(impossible as written: quoted clause below; kept so you can check)\n" + "\n".join(
            f"• {restored(L)}{L['what'][:80]} · {L.get('fail_reason', '')[:110]}" + (f" · ask by {fdate(L['query_deadline'])}" if L.get("query_deadline") else "") + f"\n  {link(L)}"
            for L in NE[:C.MAX_FAIL_IN_MSG]) + more(NE, C.MAX_FAIL_IN_MSG))
    if x.get("company_changes"):
        CH = x["company_changes"]
        blocks.append(f"🏢 COMPANY CSR ROUTE CHANGED ({len(CH)})\n(a page we watch now talks about an opportunity: the new lines are quoted)\n" + "\n".join(
            f"• {a['name'][:60]}" + (" · ALREADY APPLIED" if a.get("ches_state") == "applied" else "") + "\n  " + " | ".join(ln[:140] for ln in a["lines"][:2])
            + (f"\n  new link: {a['new_links'][0]}" if a.get("new_links") else "") + f"\n  {a['url']}" for a in CH[:C.MAX_LIST_IN_MSG]) + more(CH, C.MAX_LIST_IN_MSG))
    if x.get("updates"):
        blocks.append("📅 DEADLINE UPDATES (leads we already track)\n" + "\n".join(
            f"• [{u['prio']}] {u['what'][:80]} · {fdate(u['old'])} -> {fdate(u['new'])}\n  {u['url']}" for u in x["updates"][:8]) + more(x["updates"], 8))
    if x["closing"]:
        blocks.append("⏰ CLOSING OR QUERY DATE IN 3 DAYS OR LESS\n" + "\n".join(
            f"• [{L['prio']}] {L['what'][:100]} · " + (f"ask by {fdate(L['query_deadline'])} · " if L.get("query_deadline") and L["query_deadline"] <= (L.get("closing") or "9999") else "") + f"{when(L, today)}\n  {link(L)}"
            for L in x["closing"][:8]) + more(x["closing"], 8))
    if x.get("held"):
        HD = x["held"]
        blocks.append(f"⏸ HELD, NOT SHOWN AS OPEN ({len(HD)})\n" + "\n".join(
            f"• {str(L.get('what') or L.get('title') or '')[:80]} · {str(L.get('reason', ''))[:70]}\n  {link(L)}" for L in HD[:C.MAX_HELD_IN_MSG]) + more(HD, C.MAX_HELD_IN_MSG))
    foot = []
    if x["outside_n"]:
        foot.append(f"Outside footprint today: {x['outside_n']} (saved in the day file)")
    if x.get("pending"):
        foot.append(x["pending"])
    if x.get("hand_doc_url"):
        foot.append(f"Check by hand today: {x['hand_n']} captcha/blocked sites -> {x['hand_doc_url']}")
    if A or B:
        foot.append(facts_footer())
    if foot:
        blocks.append("\n".join(foot))
    return cap_parts(blocks)


def more(xs, cap):
    """Round 2 (audit 25): every capped list says how many more are in the day file."""
    return f"\n+{len(xs) - cap} more in the day file" if len(xs) > cap else ""


def criteria_line(L):
    """'criteria met X of Y · missing: ... · knock-out clause: ...' from the Python eligibility read (round 2, shoot the shot)."""
    el = L.get("elig") or {}
    if not el.get("total"):
        return "criteria: none parsed from the notice (open it)"
    s = f"criteria met {el.get('met', 0)} of {el['total']}"
    miss = [c.get("label", "") for c in el.get("criteria", []) if c.get("met") is False]
    if miss:
        s += " · missing: " + "; ".join(m[:70] for m in miss[:3])
    ko = [c.get("label", "") for c in el.get("criteria", []) if c.get("knockout") and c.get("met") is False]
    if ko:
        s += " · KNOCK-OUT clause: " + ko[0][:60]
    return s


def needs_attachment(msgs, ctx):
    """Round 2 (audit 25): attach the day file whenever the message points at it, not only for A/B."""
    return any("day file" in m for m in msgs) or bool(ctx.get("A") or ctx.get("B") or ctx.get("awards") or ctx.get("shoot") or ctx.get("get_on_list"))


CUT_ORDER = ["⏸ HELD", "⚪ STRETCH", "🌍 FOREIGN", "📅 DEADLINE", "⏳ CLOSING TOO SOON", "🏅 AWARDS", "🚫 OBVIOUS NO", "📋 GET ON THE LIST", "🎯 SHOOT THE SHOT"]


def cap_parts(blocks, max_parts=None):
    """20 Nov (C27/G25): at most MAX_MSG_PARTS WhatsApp messages. Cut whole low-priority sections first (C list, foreign, deadline updates,
    awards, not-eligible), then B cards from the bottom, then A cards from the bottom. Everything cut is in the day file; a line says so."""
    max_parts = max_parts or C.MAX_MSG_PARTS
    blocks, cut = list(blocks), []

    def parts():
        tail = [f"More in the day file (attached): {', '.join(cut)}"] if cut else []
        return notify.split_parts(blocks + tail)
    for pre in CUT_ORDER:
        if len(parts()) <= max_parts:
            break
        i = next((j for j, b in enumerate(blocks) if b.startswith(pre)), None)
        if i is not None:
            cut.append(blocks.pop(i).split("\n")[0][2:].strip())
    for head in ("🟡 WORTH A SHOT", "✅ READY ON PAPER"):
        h = next((j for j, b in enumerate(blocks) if b.startswith(head)), None)
        while h is not None and len(parts()) > max_parts:
            nums = [j for j in range(h + 1, len(blocks)) if re.match(r"\d+\. ", blocks[j])]
            if not nums:
                break
            blocks.pop(nums[-1])
            label = "more B cards" if head.startswith("🟡") else "more A cards"
            if label not in cut:
                cut.append(label)
    return parts()


CSS = ("body{font:13px system-ui;margin:20px;max-width:1100px}.c{border:1px solid #ccc;border-radius:8px;padding:10px;margin:8px 0}.pA{border-left:6px solid #2a9d4b}.pB{border-left:6px solid #d9a400}"
       ".pC{border-left:6px solid #aaa}.t{font-size:14px}.m{color:#555}.k{margin:4px 0}.v{color:#555;font-size:12px;margin-top:4px}ul{margin:2px 0;padding-left:18px}")


def card(L, today):
    li = "".join(f"<li>{E(str(r))}</li>" for r in (L.get("risks") or []) if r)
    urls = " | ".join(f'<a href="{E(u)}">{E(u[:90])}</a>' for u in (L.get("urls") or [])[:3])
    return (f'<div class="c p{L.get("prio", "C")}"><div class=t><b>{L.get("prio", "?")}</b> {E(L["what"][:210])}</div><div class=m>{E(str(L.get("authority") or ""))} · {E(where(L))}</div>'
            f'<div class=k><b>{E(when(L, today))}</b> · {E(value(L))} · EMD {E(str(L.get("emd") or "n/a"))} · fee {E(str(L.get("doc_fee") or "n/a"))} · NGO: <b>{E(str(L.get("ngo")))}</b></div>'
            f'<div>{E(str(L.get("fit") or ""))}</div>'
            + (f'<div class=k>{E(criteria_line(L))}</div>' if (L.get("elig") or {}).get("total") else "")
            + f'<ul>{li}</ul>'
            + (f'<div><b>FCRA:</b> {E(L["fcra_tag"])}</div>' if L.get("fcra_tag") else "")
            + (f'<div class=v>Board quote: {E(str(L.get("quote")))}</div>' if L.get("quote") else "")
            + f'<div class=v>{E(L.get("source", ""))} · {urls}</div></div>')


def build_html(x):
    today = x["date"]
    sec = lambda t, xs: f"<h2>{t} ({len(xs)})</h2>" + "".join(card(L, today) for L in xs)  # noqa: E731
    h = f"<meta charset=utf-8><title>Tender radar {today}</title><style>{CSS}</style><h1>Tender radar, {today.strftime('%A %-d %B %Y')}</h1><p>{E(' · '.join(x['summary']))}</p>"
    if x["problems"]:
        h += "<h2>Problems</h2><ul>" + "".join(f"<li>{E(p)}</li>" for p in x["problems"]) + "</ul>"
    h += (sec("Shoot the shot (most criteria met)", x.get("shoot", [])) + sec("Get on the list (open empanelment)", x.get("get_on_list", []))
          + sec("Empanelment, not CHES work (not in the message)", x.get("empanelment_other", []))
          + sec("Not CHES work: survey / audit / testing / IT / goods (not in the message)", x.get("not_ches_work", []))
          + sec("A: ready on paper", x["A"]) + sec("B: worth a shot", x["B"]) + sec("C: stretch", x["C"]) + sec("Awards for work already done", x.get("awards", []))
          + sec("Obvious no (impossible as written; quoted clause; kept so you can check)", x.get("not_eligible", [])) + sec("Foreign-funded (FCRA question)", x["foreign"]))
    if x.get("theme_miss"):
        h += f"<h2>Theme-weak leads (C, kept, never dropped on theme) ({len(x['theme_miss'])})</h2><ul>" + "".join(
            f"<li>{E(str(L.get('what') or '')[:160])} · {E(link(L))}</li>" for L in x["theme_miss"]) + "</ul>"
    h += sec("Closing in 3 days or less (open A/B)", x["closing"]) + sec("Closing too soon / probably too late", x.get("late", []))
    h += sec("Outside footprint (not pushed)", x.get("outside", []))
    if x.get("dropped_today"):                          # round 2: every lead or card removed today, with the reason (nothing leaves silently)
        h += f"<h2>Removed today, with the reason ({len(x['dropped_today'])})</h2><ul>" + "".join(
            f"<li>{E(str(d.get('title') or d.get('id'))[:160])} · <i>{E(str(d.get('reason'))[:160])}</i> · {E(str(d.get('url') or ''))}</li>" for d in x["dropped_today"]) + "</ul>"
    if x.get("held"):
        h += f"<h2>Held: not shown as open ({len(x['held'])})</h2><ul>" + "".join(f"<li>{E(str(L.get('title') or L.get('what') or '')[:200])}: {E(L.get('reason', ''))}</li>" for L in x["held"]) + "</ul>"
    return h
