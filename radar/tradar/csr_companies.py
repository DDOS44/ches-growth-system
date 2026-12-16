"""Channel 2 (round 6): the company CSR route list. Read-only loader and validator for
config/csr_companies.json (built by tools/build_csr_companies.py from the Nov 2026 scan).

Rules: watch PUBLIC pages only, never log in, register or submit. A company with no public
page has no watch target (the S3 weekly watch writes a health note for it instead).
"""
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(HERE, "config", "csr_companies.json")

ROUTE_STATES = ("open_form", "open_portal", "open_email", "call_with_deadline", "no_route")
CHES_STATES = ("none", "applied", "declined", "not_eligible")
GROUPS = ("psu", "private", "foundation", "bank")
CYCLES = ("rolling", "annual_rfp", "none")
REQUIRED = ("id", "name", "group", "route_state", "how_to_apply", "deadline", "quote", "urls",
            "ches_state", "verified", "source", "watch", "cycle")


class SeedError(ValueError):
    pass


def validate(doc):
    """Raise SeedError naming the first problem. Nothing is repaired silently."""
    if not isinstance(doc, dict) or not isinstance(doc.get("companies"), list) or not doc["companies"]:
        raise SeedError("csr_companies.json has no 'companies' list")
    seen = set()
    for c in doc["companies"]:
        cid = c.get("id", "?")
        for k in REQUIRED:
            if k not in c:
                raise SeedError(f"{cid}: missing field '{k}'")
        if not re.fullmatch(r"[a-z0-9_]+", c["id"]):
            raise SeedError(f"{cid}: id must be lower-case letters, digits, underscore")
        if c["id"] in seen:
            raise SeedError(f"{cid}: duplicate id")
        seen.add(c["id"])
        for field, allowed in (("route_state", ROUTE_STATES), ("ches_state", CHES_STATES),
                               ("group", GROUPS), ("cycle", CYCLES)):
            if c[field] not in allowed:
                raise SeedError(f"{cid}: {field}='{c[field]}' not in {allowed}")
        if c["verified"].get("state") not in ("yes", "no"):
            raise SeedError(f"{cid}: verified.state must be yes or no")
        if not (c["quote"] or "").strip():
            raise SeedError(f"{cid}: every company keeps its source quote")
        for u in c["urls"]:
            if not str(u.get("url", "")).startswith(("http://", "https://")):
                raise SeedError(f"{cid}: bad url {u.get('url')!r}")
            if not isinstance(u.get("public"), bool):
                raise SeedError(f"{cid}: url {u['url']} needs public true/false")
    return doc


def load(path=None):
    with open(path or PATH, encoding="utf-8") as f:
        return validate(json.load(f))["companies"]


def by_id(companies=None):
    return {c["id"]: c for c in (companies if companies is not None else load())}


def watch_targets(company):
    """Public URLs the weekly watch may read. Login or registration pages are never returned."""
    if not company.get("watch", {}).get("enabled", True):
        return []
    return [u for u in company["urls"] if u["public"]]


def load_effective(path=None, watch_path=None):
    """ONE source of truth (round 7 item 3): the seed with `verified` replaced by what the weekly watch has read since (data/company_watch.json).
    The seed file itself is never edited; anything that asks 'is this company verified?' reads THIS."""
    from . import company_watch as CW
    comps = load(path)
    cw = CW.load(watch_path)
    for c in comps:
        c["verified"] = dict(CW.effective_verified(c, cw))
    return comps


def unverified(companies=None):
    return [c for c in (companies if companies is not None else load_effective()) if c["verified"]["state"] != "yes"]


def applied(companies=None):
    return [c for c in (companies if companies is not None else load()) if c["ches_state"] == "applied"]


def open_routes(companies=None):
    """Routes that accept an application today (rolling form, portal or email)."""
    return [c for c in (companies if companies is not None else load())
            if c["route_state"] in ("open_form", "open_portal", "open_email")]


_MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"), 1)}


def first_deadline(company):
    """First 'dd[th] Month yyyy' in the deadline text as a date, or None. Text with no date
    ('none stated', 'rolling') gives None: such a route is never called closed on a guess."""
    import datetime
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", company.get("deadline") or "")
    if not m or m.group(2).lower() not in _MONTHS:
        return None
    try:
        return datetime.date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))
    except ValueError:
        return None


def call_is_closed(company, today):
    """True only for a call_with_deadline route whose stated first deadline is before today."""
    if company["route_state"] != "call_with_deadline":
        return False
    d = first_deadline(company)
    return d is not None and d < today
