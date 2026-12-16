"""Round 11 item 2 (3 Dec 2026): which govt portals are down today, as ONE honest line for the reader and detail for health.txt.
Why: on 3 Dec every NIC portal timed out (no maintenance page, so `eproc_status` stayed empty) and SPPP Rajasthan was unreachable, but the held message said only 'Radar: working'.
State: st["portal_status"] = dict(date, eproc_down, eproc_all_india, eproc_since, unreachable=[names], sppp_down, sppp_known).
  update(st, today, eproc_rep=None, sppp_up=None)  after the e-proc sweep (eproc_rep) and after the read stage (sppp_up: True/False/None = probe did not run)
  current(st, today) -> dict   (today's status; falls back to the NIC maintenance state `st["eproc_maint"]`)
  lines(ps) -> [reader lines]    detail(ps) -> [health.txt lines]"""
import re

UNREACH = re.compile(r"(?i)failed to connect|timed?[ -]?out|timeout|connection (?:refused|reset|aborted)|could not resolve|name or service not known|unreachable|net::err|handshake|curl: \((?:6|7|28|35|52|56)\)")
ALL_INDIA_AT = 5          # this many NIC portals unreachable at once (different states) = not one state's problem
SPPP_NAME = re.compile(r"(?i)sppp")


def _is_sppp(name):
    return bool(SPPP_NAME.search(str(name)))


def unreachable(rep):
    """Names of portals whose read failed because the site could not be reached (not maintenance pages, not parse failures)."""
    out = []
    for name, r in (rep or {}).items():
        if r.get("maintenance") or r.get("ok"):
            continue
        if any(UNREACH.search(str(e)) for e in r.get("errors") or []):
            out.append(name)
    return out


def update(st, today, eproc_rep=None, sppp_up=None):
    iso = today.isoformat()
    ps = dict(st.get("portal_status") or {})
    if ps.get("date") != iso:
        ps = dict(date=iso)                                              # a new day starts clean: a portal that is back is not reported
    em = st.get("eproc_maint") or {}
    if eproc_rep is not None:
        nic = {n: r for n, r in eproc_rep.items() if not _is_sppp(n)}
        un = unreachable(nic)
        down = bool(em) or len(un) >= max(2, (len(nic) + 1) // 2)
        ps.update(eproc_down=down, eproc_all_india=bool(em.get("canary_down")) or len(un) >= ALL_INDIA_AT, unreachable=sorted(un),
                  eproc_since=em.get("since") or (iso if down else ""))
        sp = [n for n in eproc_rep if _is_sppp(n)]
        if sp and sppp_up is None:
            ps["sppp_down"], ps["sppp_known"] = bool(unreachable({n: eproc_rep[n] for n in sp})), True
    if sppp_up is not None:
        ps["sppp_down"], ps["sppp_known"] = (not sppp_up), True
    st["portal_status"] = ps
    return ps


def current(st, today):
    """Today's status. When today's sweep did not run (--no-eproc, or a re-render) the NIC maintenance state still speaks."""
    ps = dict(st.get("portal_status") or {})
    if ps.get("date") != today.isoformat():
        ps = dict(date=today.isoformat())
    em = st.get("eproc_maint") or {}
    if em and not ps.get("eproc_down"):
        ps.update(eproc_down=True, eproc_all_india=bool(em.get("canary_down")), eproc_since=em.get("since") or "")
    return ps


def lines(ps):
    out = []
    if (ps or {}).get("eproc_down"):
        out.append("govt e-proc portals down across India (not our fault)" if ps.get("eproc_all_india") else "some govt e-proc portals down (not our fault)")
    if (ps or {}).get("sppp_down"):
        out.append("SPPP Rajasthan unreachable today")
    return out


def detail(ps):
    out = []
    if (ps or {}).get("eproc_down"):
        since = f" (since {ps['eproc_since']})" if ps.get("eproc_since") else ""
        out.append(f"NIC e-proc portals down{since}: {'all India' if ps.get('eproc_all_india') else 'some portals'}; the radar reads them when they are back")
        if ps.get("unreachable"):
            out.append(f"unreachable today ({len(ps['unreachable'])}): " + ", ".join(ps["unreachable"]))
    if (ps or {}).get("sppp_down"):
        out.append("SPPP Rajasthan (sppp.rajasthan.gov.in) did not answer the probe; its bid pages and NIB documents were not read today")
    elif (ps or {}).get("sppp_known"):
        out.append("SPPP Rajasthan answered the probe")
    return out
