"""Characterisation + golden tests of the whole run() funnel with every network and Gemini call faked.
Step 0 of the 20 Nov batch: freeze the funnel order BEFORE behaviour changes, so any rule change that moves a lead shows up here.
Run with the other tests: python -m unittest discover -s tests"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import config as C, judge, notify, run, state as S  # noqa: E402

NOW = dt.datetime(2026, 11, 20, 8, 0)
_REAL = {}


def setUpModule():
    """20 Nov incident: a test run overwrote the real state.json. Every real data file is fingerprinted before and checked after."""
    import hashlib
    for f in (C.STATE_FILE, C.HEALTH_FILE):
        _REAL[f] = hashlib.md5(open(f, "rb").read()).hexdigest() if os.path.exists(f) else None


def tearDownModule():
    import hashlib
    for f, h in _REAL.items():
        now = hashlib.md5(open(f, "rb").read()).hexdigest() if os.path.exists(f) else None
        assert now == h, f"TEST RUN CHANGED THE REAL FILE {f}: tests must patch C.STATE_FILE / C.HEALTH_FILE"


def card(i, title, closes="2026-12-05", state="Haryana"):
    return dict(id=str(i), title=title, url=f"https://www.tenderdetail.com/x/{i}", closes=closes, state=state, source="TenderDetail", department="Dept")


CARDS = [
    card(1, "Selection of NGO for school health awareness camps in Ambala"),                 # good: should reach a section
    card(2, "Engagement of agency for HIV awareness street plays", ),                        # listing EMD 2 lakh -> dropped (EMD)
    card(3, "NGO for de-addiction awareness programme", closes=""),                          # no closing date -> dropped
    card(4, "Health camps for tribal communities in Kerala", state="Kerala"),                 # outside footprint
    card(5, "Supply of medical kits"),                                                       # goods -> not a candidate
    card(6, "Selection of agency for road construction awareness"),                          # fit 0 today -> not a candidate
]
LABELS = {
    "1": dict(type="service_rfp_eoi", ngo_can_bid="yes", ches_fit=3, theme="school_health", activity="camp_screening", reason="r"),
    "2": dict(type="service_rfp_eoi", ngo_can_bid="yes", ches_fit=3, theme="hiv_aids", activity="street_play_events", reason="r"),
    "3": dict(type="service_rfp_eoi", ngo_can_bid="yes", ches_fit=3, theme="de_addiction_tobacco", activity="awareness_campaign_iec", reason="r"),
    "4": dict(type="service_rfp_eoi", ngo_can_bid="yes", ches_fit=3, theme="community_health_camp", activity="camp_screening", reason="r"),
    "5": dict(type="goods", ngo_can_bid="maybe", ches_fit=0, theme="non_social", activity="material_supply_printing", reason="r"),
    "6": dict(type="service_rfp_eoi", ngo_can_bid="maybe", ches_fit=0, theme="non_social", activity="other", reason="r"),
}
DETAIL = {
    "1": dict(closing="2026-12-05", location="Ambala → Haryana", value="Rs 5 Lakh", emd="Ref. Documents", doc_urls=["d1"]),
    "2": dict(closing="2026-12-05", location="Rohtak → Haryana", value="Rs 40 Lakh", emd="2 Lakhs", doc_urls=[]),
    "3": dict(closing="", location="Karnal → Haryana", value="", emd="", doc_urls=[]),
    "4": dict(closing="2026-12-05", location="Kochi → Kerala", value="", emd="", doc_urls=[]),
}
VERDICT = dict(what_it_is="School health camps in Ambala", work_kind="services_people_facing", ngo_eligibility="allowed", requirements=[], needs_we_lack=[],
               strongest_objection="o", ches_can_apply="yes", main_purpose="social", confidence="high", verdict_reason="health camps")


class FakeRun:
    """Runs run.run() in a temp data dir with fakes; returns (state, sent messages, funnel rows)."""

    NOTICE = "NGOs are invited to run school health camps in Ambala district schools. Bidders should have experience of health camps in Haryana."

    def __init__(self, cards=CARDS, labels=LABELS, detail=DETAIL, verdict=VERDICT, page_leads=None, st=None, notice_text=None):
        self.notice_text = notice_text or self.NOTICE
        self.cards, self.labels, self.detail, self.verdict, self.page_leads = cards, labels, detail, verdict, page_leads or []
        self.st = st or json.loads(json.dumps(S.EMPTY))
        self.sent_msgs = []
        self.docs = []

    def go(self, dry=False, hold=False, report_v2=False, **extra):
        d = tempfile.mkdtemp()
        for sub in ("runs", "pages", "backup", "outbox"):
            os.makedirs(os.path.join(d, sub))
        args = argparse.Namespace(force=True, dry_run=dry, no_agg=False, no_pages=False, no_gemini=False, limit_pages=0, hold_send=hold, **extra)
        self.dir = d
        sweep = lambda w, log=print: dict(cards=self.cards if w == "TenderDetail" else [], stopped="", canary_n=99, layout_suspects=[])  # noqa: E731
        first = lambda cards, log=print, **k: ({str(c["id"]): self.labels[str(c["id"])] for c in cards if str(c["id"]) in self.labels}, False)  # noqa: E731
        crit = lambda leads, log=print, **k: ({str(L["id"]): dict(self.verdict, id=str(L["id"])) for L in leads}, False)  # noqa: E731
        notice = lambda urls, lead_id=None: dict(text=self.notice_text if urls else "", full=self.notice_text if urls else "", how="pdftotext" if urls else "",  # noqa: E731
                                                 error="" if urls else "no document linked on the aggregator page", path="")
        patches = [mock.patch.object(C, "DATA", d), mock.patch.object(C, "HEALTH_FILE", os.path.join(d, "health.json")),
                   mock.patch.object(C, "STATE_FILE", os.path.join(d, "state.json")),          # 20 Nov: run() saves state before sending; never the real file
                   mock.patch.object(run.fetch_agg, "sweep", sweep), mock.patch.object(judge, "first_pass", first), mock.patch.object(judge, "critic_pass", crit),
                   mock.patch.object(run, "fetch_agg_detail", lambda c: self.detail.get(str(c["id"]))),
                   mock.patch.object(run.notice_doc, "read_notice", notice),
                   mock.patch.object(run, "run_pages", lambda st, args, log, now, H, outside: list(self.page_leads)),
                   mock.patch.object(run, "recheck_deadlines", lambda *a, **k: []),
                   mock.patch.object(run.fetch_eproc, "sweep", lambda st, today, log=print, **k: (list(getattr(self, "eproc_cards", [])), dict(getattr(self, "eproc_rep", {})))),
                   mock.patch.object(notify, "deliver", lambda m, kind="msg", log=print: self.sent_msgs.append(m) or "test"),
                   mock.patch.object(notify, "send_document", lambda *a, **k: self.docs.append(a[0]) or None),
                   mock.patch.object(C, "REPORT_V2", report_v2), mock.patch.object(C, "REPORT_V3", False), mock.patch.object(C, "VISION_PASS", False), mock.patch.object(C, "READ_RETRY", False),        # round 9: v3 is the live format; these tests check the long and v2 messages (v3 has its own tests)                       # round 6 (S4): the old tests check the LONG message; the short report has its own tests
                   mock.patch.object(run.report_short, "render_pdf", lambda h, p, runner=None, timeout=120: (open(p, "wb").close() or True, "")),
                   mock.patch.object(run.report_short, "pdf_pages", lambda p: 1)]
        for p in patches:
            p.start()
        try:
            run.run(self.st, args, lambda *a: None, NOW)
            self.funnel = json.load(open(os.path.join(d, "runs", NOW.date().isoformat(), "funnel.json")))
            self.today = json.load(open(os.path.join(d, "runs", NOW.date().isoformat(), "today.json")))
        finally:
            for p in patches:
                p.stop()
        return self


class Characterisation(unittest.TestCase):
    """G30-style freeze of the funnel as it stood on 20 Nov before the batch. If one of these changes, it must be on purpose (update RULES.md)."""

    def test_funnel_outcomes(self):
        r = FakeRun().go()
        out = {x["id"]: x["outcome"] for x in r.funnel}
        self.assertEqual(set(out), {"1", "2", "3", "4", "6"})         # 5 (goods) is dropped on kind; 20 Nov: 6 (fit 0) is a candidate (theme never drops)
        self.assertEqual(out["6"], "theme-weak C (no critic)")
        self.assertEqual(out["1"], "queued for second pass")
        self.assertTrue(out["2"].startswith("dropped: EMD payable"))
        self.assertEqual(out["3"], "dropped: no closing date or already closed")
        self.assertEqual(out["4"], "outside footprint")

    def test_good_lead_reaches_a_section_and_sent(self):
        r = FakeRun().go()
        a_titles = [x["title"] for x in r.today["A"]]
        self.assertEqual(len(a_titles), 1)
        self.assertIn("school health", a_titles[0].lower())
        self.assertEqual([x["title"] for x in r.today["C"]], ["Selection of agency for road construction awareness"])   # theme-weak C, shown not dropped
        self.assertEqual(len(r.st["sent"]), 2)
        self.assertTrue(r.sent_msgs)
        self.assertTrue(all(len(m) <= C.MSG_PART_CHARS for m in r.sent_msgs))

    def test_dry_run_sends_nothing(self):
        r = FakeRun().go(dry=True)
        self.assertEqual(r.sent_msgs, [])
        self.assertEqual(r.st["sent"], {})

    def test_hold_send_parks_message_and_marks_nothing_sent(self):
        r = FakeRun().go(hold=True)
        self.assertEqual(r.sent_msgs, [])
        self.assertEqual(r.st["sent"], {})
        h = json.load(open(os.path.join(r.dir, "outbox", f"held-{NOW.date().isoformat()}.json")))
        self.assertTrue(h["msgs"] and len(h["keys"]) == 2)

    def test_cards_are_marked_seen_once_judged(self):
        r = FakeRun().go()
        self.assertEqual(set(r.st["seen_cards"]), {"1", "2", "3", "4", "5", "6"})


class ClockStop(unittest.TestCase):
    """20 Nov real case: the Mac slept 11:30-15:09; the run judged 372 cards, then the wall-clock check stopped it before 'details' and the 43
    candidates were lost. Now they go back to pending WITH their labels, and the next run reuses the labels (no new Gemini call)."""

    def test_clock_stop_requeues_candidates_with_labels(self):
        import tempfile as tf
        d = tf.mkdtemp()
        st = json.loads(json.dumps(S.EMPTY))
        run.INFLIGHT.clear()
        run.INFLIGHT["1"] = (dict(CARDS[0]), dict(LABELS["1"]))
        st["seen_cards"]["1"] = dict(type="service_rfp_eoi")
        with mock.patch.object(C, "STATE_FILE", os.path.join(d, "state.json")):
            run.requeue_inflight(st, log=lambda *a: None)
        self.assertNotIn("1", st["seen_cards"])
        self.assertEqual(st["pending_cards"][0]["label"]["theme"], "school_health")
        calls = []
        r = FakeRun(cards=[], st=st)
        orig = r.labels
        r.labels = {}                                            # Gemini would return nothing: the kept label must be used
        out = r.go()
        self.assertIn("1", out.st["seen_cards"])
        self.assertTrue(any("school health" in x["title"].lower() for x in out.today["A"] + out.today["B"] + out.today["C"]))


class PartitionInvariant(unittest.TestCase):
    """G24 / C07: every fresh lead is rendered in a section or held with a recorded reason; only rendered leads are marked sent."""

    def test_unknown_prio_is_held_not_silently_sent(self):
        odd = dict(kind="notice-board", id="p:odd", title="Odd lead with a new prio", description="Odd lead with a new prio", what="Odd lead", url="u", urls=["u"],
                   closing="2026-12-09", prio="ZZ", foreign=False, late=False, tier=1, risks=[], fit="", ngo="")
        r = FakeRun(page_leads=[odd]).go()
        held = r.today.get("held", [])
        self.assertTrue(any(h["title"] == "Odd lead with a new prio" and h.get("reason") for h in held))
        self.assertNotIn(run.rules.lead_key(odd), r.st["sent"])

    def test_stale_notice_held_never_open(self):
        import datetime as _dt
        old = dict(kind="aggregator", id="lk", title="Tender For Regarding The Operation Of Private/Non-Subsidized De-Addiction Centers",
                   description="Tender For Regarding The Operation Of Private/Non-Subsidized De-Addiction Centers", what="De-addiction centres", url="u", urls=["u"],
                   closing="", prio="B", foreign=False, late=False, tier=1, risks=[], fit="", ngo="",
                   notice_text="Office of the District Social Welfare Officer, Lucknow. Notice No. 412 dated 18/11/2024. Applications invited for de-addiction centres.")
        self.assertEqual(run.rules.stale_reason(old, _dt.date(2026, 11, 20)), "stale: notice dated 2024-11-18")
        r = FakeRun(page_leads=[old]).go()
        self.assertTrue(any(h.get("reason") == "stale: notice dated 2024-11-18" for h in r.today["held"]))
        self.assertNotIn(run.rules.lead_key(old), r.st["sent"])
        fresh = dict(old, notice_text="Notice dated 10/11/2026. Last date 30/11/2026.", closing="2026-11-30")
        self.assertEqual(run.rules.stale_reason(fresh, _dt.date(2026, 11, 20)), "")

    def test_G24_award_goes_to_awards_section_and_sent(self):
        aw = dict(kind="notice-board", id="p:aw", title="Erase Indifference Challenge 2026", description="Erase Indifference Challenge 2026", what="Erase Indifference Challenge 2026",
                  url="https://ngoportal.org/erase", urls=["https://ngoportal.org/erase"], closing="2026-12-04", prio="AW", award_tag="needs proof: a CHES project after December 2023",
                  foreign=False, late=False, tier=0, risks=[], fit="", ngo="")
        r = FakeRun(page_leads=[aw]).go()
        self.assertEqual([x["title"] for x in r.today["awards"]], ["Erase Indifference Challenge 2026"])
        self.assertTrue(any("AWARDS FOR WORK ALREADY DONE" in m and "needs proof" in m for m in r.sent_msgs))
        self.assertIn(run.rules.lead_key(aw), r.st["sent"])


class RestoreMigration(unittest.TestCase):
    """G05 (real case): RBI Jammu creche, EMD Rs 22,000. Removed 16 Nov by regrade (amount only in removed_reason) AND dropped by the 19 Nov funnel
    (TenderDetail + BidAssist cards). After migrate_v2: ONE record, sent key cleared, alerted once with RESTORED, never again."""

    def test_G05_creche_restored_once(self):
        from tradar import migrate_v2
        d = tempfile.mkdtemp()
        for sub in ("runs/2026-11-19", "backup"):
            os.makedirs(os.path.join(d, sub))
        title = "Tender for Selection Of Ngo For Running A Creche/ Day Care Centre At Reserve Bank Of India, Jammu"
        key = "tenderforselectionofngoforrunningacrechedaycarecen|2026-12-11"
        st = json.loads(json.dumps(S.EMPTY))
        st["removed"][key] = dict(kind="seed", title=title, description=title, what=title[:160], closing="2026-12-11", prio="C", emd="Ref. Documents",
                                  removed_reason="EMD payable (22000); found on regrade 2026-11-16", urls=["https://www.tenderdetail.com/x/58593649"], tier=2)
        st["sent"][key] = "2026-11-09"
        st["seen_cards"]["58593649"] = dict(type="service_rfp_eoi", fit=2)
        cards = {"TenderDetail": [dict(id="58593649", title=title, url="u1", closes="2026-12-11", source="TenderDetail", state="Jammu And Kashmir")],
                 "BidAssist": [dict(id="1bfea5fd", title="Reserve Bank Of India - RBI - JK Tender | Selection Of Ngo For Running A Creche/ Day Care Centre At Reserve Bank Of India, Jammu",
                                    url="u2", closes="2026-12-11", source="BidAssist", state="Jammu And Kashmir")]}
        funnel = [dict(id="58593649", title=title, emd="22000", closing="2026-12-11", outcome="dropped: EMD payable (22000)"),
                  dict(id="1bfea5fd", title=cards["BidAssist"][0]["title"], emd="₹ 22,000", closing="2026-12-11", outcome="dropped: EMD payable (₹ 22,000)")]
        json.dump(cards, open(os.path.join(d, "runs/2026-11-19/agg_cards.json"), "w"))
        json.dump(funnel, open(os.path.join(d, "runs/2026-11-19/funnel.json"), "w"))
        with mock.patch.object(C, "DATA", d):
            restore, queued = migrate_v2.plan(st, NOW.date())
        self.assertEqual([k for k, _, _ in restore], [key])
        self.assertEqual(queued, [])                                   # both cards are the same tender as the restored lead
        # apply the moves the way main() does
        rec = st["removed"].pop(key)
        rec.update(restored="EMD rule changed", emd_tag="EMD Rs 22,000 (under Rs 50,000)")
        st["leads"][key], _ = rec, st["sent"].pop(key)
        st["restore_alerts"] = [key]
        r = FakeRun(cards=[], st=st).go()
        self.assertTrue(any("RESTORED" in m and "Creche" in m for m in r.sent_msgs))
        self.assertIn(key, r.st["sent"])
        self.assertEqual(r.st["restore_alerts"], [])
        r2 = FakeRun(cards=[], st=r.st).go()
        self.assertFalse(any("Creche" in m for m in r2.sent_msgs))     # alerted once only


class DropLog(unittest.TestCase):
    """C05: every stage-3 filter drop is recorded in st['dropped'] so a rule change can replay it."""

    def test_drops_recorded_with_reason(self):
        r = FakeRun().go()
        d = r.st["dropped"]
        self.assertEqual(d["2"]["reason"], "EMD payable")
        self.assertEqual(d["2"]["amount"], "2 Lakhs")
        self.assertEqual(d["3"]["reason"], "no closing date or closed")
        self.assertEqual(d["4"]["reason"], "outside footprint")
        self.assertNotIn("1", d)


class Vocabulary(unittest.TestCase):
    """C33: one vocabulary. Every type a prompt lists exists in kinds.TYPES; every critic work_kind exists in kinds.WORK_KINDS."""

    def test_prompt_types_in_kinds(self):
        import re
        from tradar import kinds
        self.assertIn(kinds.type_line(), judge.FIRST_BRIEF)
        self.assertIn(kinds.type_names(), judge.PAGE_BRIEF)
        wk = next(l for l in judge.CRITIC_BRIEF.splitlines() if l.strip().startswith("work_kind:"))
        names = set(re.findall(r"(?:^|\| )([a-z_]+)", re.sub(r"\([^()]*\)", "", wk.split(":", 1)[1]).strip()))
        self.assertEqual(names, set(kinds.WORK_KINDS))

    def test_no_type_literals_outside_kinds(self):
        from tradar import kinds
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tradar")
        for f in ("judge.py", "rules.py", "run.py", "regrade.py"):
            src = open(os.path.join(root, f), encoding="utf-8").read()
            for t in ("it_software", "manpower_recruitment", "result_or_corrigendum"):
                self.assertNotIn(f'"{t}"', src, f"{f} hard-codes type {t}: import it from kinds.py")


class NoFirecrawl(unittest.TestCase):
    """Item 21: page reads use Scrapling, never Firecrawl."""

    def test_no_firecrawl_in_code(self):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tradar")
        for f in os.listdir(root):
            if f.endswith(".py"):
                self.assertNotIn("firecrawl", open(os.path.join(root, f), encoding="utf-8").read().lower(), f)


if __name__ == "__main__":
    unittest.main()
