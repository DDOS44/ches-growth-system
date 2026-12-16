"""Round 2 golden tests (20 Nov 2026 night batch: the operator's decisions + the 40-finding code audit, context/tender-radar-code-audit-20nov.md).
Test names: R<step>_<what>. Step letters follow the round-2 prompt: A nothing silent, B audit 1+7-23, C robustness, D sceptic/kills/shoot/empanelment,
E prompts, F OCR, G facts, I e-proc. Each test is built from the audit's own failing input or a real stored case. Changed only on purpose (RULES.md line)."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import config as C, diff, judge, render, rules  # noqa: E402
from tradar import state as S  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
TODAY = dt.date(2026, 11, 20)
DIMAGI_TITLE = "Request for Information (RFI) for Connect Community Health Programs"


def fx(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f) if name.endswith(".json") else f.read()


class A_NothingSilent(unittest.TestCase):
    def test_RA_dimagi_ngobox_line_survives_page_pass(self):
        """Real case: NGOBOX listing 19924 was new on 13 Nov, went to the page pass and vanished with no record ('RFI' was not a call word)."""
        d = fx("ngobox_2026-11-12_13_dimagi.json")
        lines, info = diff.new_lines(d["old"], d["new"])
        self.assertTrue(any(DIMAGI_TITLE in l for l in lines))
        self.assertTrue(any("Deadline: 15 Dec. 2026" in l for l in lines))           # the deadline line now reaches Gemini too
        line = next(l for l in lines if DIMAGI_TITLE in l)
        notice = dict(page_id="993ba4df", title=DIMAGI_TITLE, deadline_shown="15 Dec. 2026", date_iso="2026-12-15", url="", type="service_rfp_eoi", ngo_can_bid="maybe",
                      why="RFI for community health programmes", quote=line.split(" [")[0])
        kept, dropped, q, judged = judge.page_pass([dict(page_id="993ba4df", name="NGOBOX", url="https://ngobox.org/rfp_eoi_listing.php", lines=lines)],
                                                   call=lambda p, k, log=print: [notice])
        self.assertEqual([k["title"] for k in kept], [DIMAGI_TITLE])
        self.assertEqual(dropped, [])
        self.assertEqual(judged, {"993ba4df"})
        self.assertIn("19924", kept[0]["url"])                                        # url realigned from its own line
        self.assertEqual(kept[0]["date_iso"], "2026-12-15")

    def test_RA_page_pass_drop_has_a_reason(self):
        lines = ["Minutes of the meeting of the governing body held on 3 Nov 2026 [https://x.org/m.pdf]"]
        x = dict(page_id="p1", title=lines[0].split(" [")[0], type="service_rfp_eoi", ngo_can_bid="yes", quote=lines[0].split(" [")[0], why="w")
        kept, dropped, q, judged = judge.page_pass([dict(page_id="p1", name="N", url="u", lines=lines)], call=lambda p, k, log=print: [x])
        self.assertEqual(kept, [])
        self.assertIn("no call word", dropped[0]["reason"])

    def test_RA_dimagi_tenderdetail_critic_no_is_C_not_deleted(self):
        """Real case: TenderDetail 58558181 (Dimagi RFI, multi-state, closes 15 Dec) went to the critic on 18 Nov and never came out."""
        L = dict(kind="aggregator", source="TenderDetail", id="58558181", url="https://www.tenderdetail.com/Indian-Tender/TenderNotice/58558181/x", urls=[], title=DIMAGI_TITLE,
                 description=DIMAGI_TITLE + " by Dimagi Software Innovations", authority="Dimagi Software Innovations", location="Multi State", closing="2026-12-15", tier=0,
                 g_type="service_rfp_eoi", g_ngo="maybe", g_fit=2, notice_text="Dimagi invites organisations running community health programs to share information ...")
        v = dict(work_kind="services_study", ngo_eligibility="not_stated", ches_can_apply="no", main_purpose="social", confidence="medium",
                 verdict_reason="request for information, not a call for bids", strongest_objection="not a bid")
        rec = rules.grade(L, v, TODAY)
        self.assertIsNotNone(rec)
        self.assertEqual(rec["prio"], "C")
        self.assertTrue(rec["sceptic_no"])
        self.assertIn("request for information", rec["risks"][0])

    def test_RA_every_new_line_judged_in_chunks(self):
        lines = [f"EOI for NGO health camp number {i} in Delhi [https://x.org/{i}]" for i in range(90)]
        calls = []

        def fake(p, k, log=print):
            calls.append(p)
            return []
        kept, dropped, q, judged = judge.page_pass([dict(page_id="p1", name="N", url="u", lines=lines)], call=fake, chunk=60)
        self.assertEqual(len(calls), 1)                                   # 2 chunks in one call (per_call 6)
        self.assertIn("number 89", calls[0])                              # line 90 is seen (audit 4: it was cut at 60)
        self.assertEqual(judged, {"p1"})
        answered = iter([[], None])                                        # 2nd chunk unanswered -> page NOT judged, baseline kept
        kept, dropped, q, judged = judge.page_pass([dict(page_id="p1", name="N", url="u", lines=lines)], call=lambda p, k, log=print: next(answered), per_call=1, chunk=60)
        self.assertEqual(judged, set())

    def test_RA_diff_keeps_real_notices_and_logs_the_rest(self):
        """Audit 5: four real-looking notices were lost as noise / not signal / too short."""
        old = "Notice about old tender dated 01-10-2026 [http://x/1]"
        add = ["Hiring of agency for training of ASHA workers in Delhi", "Request for feedback survey of health camps - last date 5/12/2026",
               "EOI for Odisha- Awareness programme", "EOI for NGOs", "Visitor count 12399", "Add to Google Calendar [http://www.google.com/calendar/event?x]", "About our team"]
        lines, info = diff.new_lines(old, old + "\n" + "\n".join(add))
        for a in add[:4]:
            self.assertIn(a, lines)
        reasons = dict(info["filtered"])
        self.assertIn("noise", reasons["Visitor count 12399"])
        self.assertIn("no notice word", reasons["About our team"])
        self.assertNotIn("About our team", lines)

    def test_RA_restructured_page_still_returns_its_lines(self):
        old = "\n".join(f"old tender notice line number {i} [http://x/{i}]" for i in range(80))
        new = "\n".join(f"brand new layout tender notice {i} [http://y/{i}]" for i in range(80))
        lines, info = diff.new_lines(old, new)
        self.assertTrue(info["restructured"])
        self.assertEqual(len(lines), 80)

    def test_RA_late_and_held_reach_the_message(self):
        late = dict(what="Late EOI for health camps", closing="2026-11-21", prio="B", late=True, urls=["https://x/late"])
        held = dict(what="Old de-addiction notice", reason="stale: notice dated 2026-03-03", urls=["https://x/old"])
        x = dict(date=TODAY, now=dt.datetime(2026, 11, 20, 7, 30), summary=[], problems=[], A=[], B=[], C=[], foreign=[], closing=[], outside_n=0,
                 late=[late], held=[held], awards=[], not_eligible=[], updates=[])
        msg = "\n".join(render.build_messages(x))
        self.assertNotIn("No new leads today", msg)
        self.assertIn("CLOSING TOO SOON", msg)
        self.assertIn("Late EOI for health camps", msg)
        self.assertIn("Old de-addiction notice", msg)
        self.assertIn("stale: notice dated 2026-03-03", msg)

    def test_RA_attach_when_message_points_at_day_file(self):
        self.assertTrue(render.needs_attachment(["+3 more in the day file"], {}))
        self.assertFalse(render.needs_attachment(["No new leads today."], {}))

    def test_RA_first_pass_rejection_is_logged_with_title(self):
        from tradar import run
        st = json.loads(json.dumps(S.EMPTY))
        run.log_drop(st, dict(id="58600001", title="Supply of hospital beds", url="https://x/58600001", closes="2026-12-01", source="TenderDetail"),
                     "first pass: kind goods / ngo_can_bid no (supply)", TODAY)
        d = st["dropped"]["58600001"]
        self.assertEqual(d["title"], "Supply of hospital beds")
        self.assertIn("first pass", d["reason"])

    def test_RA_backup_rotation_never_deletes_named_backups(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "backup"))
        sf = os.path.join(d, "state.json")
        with open(sf, "w") as f:
            json.dump(S.EMPTY, f)
        for i in range(1, 20):
            open(os.path.join(d, "backup", f"state-2026-10-{i:02d}.json"), "w").write("{}")
        named = os.path.join(d, "backup", "state-2026-10-01-before-round2.json")
        open(named, "w").write("{}")
        with mock.patch.object(C, "DATA", d), mock.patch.object(C, "STATE_FILE", sf):
            S.backup()
        left = os.listdir(os.path.join(d, "backup"))
        self.assertIn("state-2026-10-01-before-round2.json", left)        # a named safety backup is never rotated out
        self.assertEqual(len([x for x in left if S.DAILY_BACKUP.fullmatch(x)]), 14)


class B_WrongResults(unittest.TestCase):
    """Audit findings 7-23, each from the audit's own failing input plus real Indian-notice variants."""

    def test_RB18_money_amount_first_and_word_boundaries(self):
        from tradar import money
        cases = {"Rs. 3,00,000 as per GFR": 3e5, "Rs 2,00,000 mentioned in NIT": 2e5, "50,000 DD in favour of Audit Officer": 5e4,
                 "2,00,000 payable to Neurology Dept": 2e5, "2% of estimated value or Rs 50,000 whichever is less": 5e4, "1.20.000": 1.2e5,
                 "Rs 50 L": 5e6, "50 Lakh": 5e6, "1.20 Lakhs": 1.2e5, "5 Cr.": 5e7, "5 crore": 5e7, "INR 5 Cr.": 5e7, "₹ 5,00,00,000": 5e7}
        for t, v in cases.items():
            self.assertEqual(money.parse(t).rupees, v, t)
        self.assertEqual(money.parse("preference to MSME").kind, "unknown")
        self.assertEqual(money.parse("as per NIT 2026").kind, "unknown")
        self.assertEqual(money.parse("USD 1 million").kind, "foreign")

    def test_RB19_ngo_exemption_not_from_payee_name(self):
        from tradar import money
        self.assertEqual(money.exemption("Rs 2,00,000 (MSME exempt), DD in favour of Delhi State AIDS Control Society"), "msme")
        self.assertEqual(money.exemption("EMD exempted for NGOs and registered societies"), "ngo")
        self.assertTrue(rules.emd_blocks({"emd": "Rs 2,00,000 (MSME exempt), DD in favour of Delhi State AIDS Control Society"}))

    def test_RB20_dates(self):
        from tradar.eligibility import parse_dates
        for t in ("20 Marks for experience", "10 marketing consultants", "5 separate lots"):
            self.assertEqual(parse_dates(t), [], t)
        self.assertEqual(parse_dates("2026-11-25"), ["2026-11-25"])
        self.assertEqual(parse_dates("25.11.26"), ["2026-11-25"])
        self.assertEqual(parse_dates("11/25/2026"), ["2026-11-25"])
        self.assertEqual(parse_dates("Notice No. 412 dated 18/11/2024."), ["2024-11-18"])
        self.assertEqual(parse_dates("Deadline: 15 Dec. 2026"), ["2026-12-15"])
        self.assertEqual(parse_dates("28 Dec", closing="2027-01-15"), ["2026-12-28"])      # was 2027-12-28
        self.assertEqual(parse_dates("Published: 10 Nov 2026 / Last date: 30-Nov-2026"), ["2026-11-10", "2026-11-30"])

    def test_RB7_hyphen_deadline_not_replaced_by_publication_date(self):
        x = dict(title="EOI for health camps", date_iso="2026-11-30", deadline_shown="30 Nov 2026")
        judge.realign(x, ["EOI for health camps [https://x.org/eoi]", "Published: 10 Nov 2026", "Last date: 30-Nov-2026"])
        self.assertEqual(x["date_iso"], "2026-11-30")

    def test_RB8_page_date_validated(self):
        self.assertEqual(judge.valid_iso("15-12-2026"), "")
        self.assertEqual(judge.valid_iso("2026-12-15"), "2026-12-15")

    def test_RB21_query_deadline_is_not_the_bid_closing(self):
        from tradar.eligibility import notice_facts
        t = "Any questions regarding this RFP should be sent by email to x@y.com.\nLast date for submission: 30/11/2026"
        self.assertEqual(notice_facts(t, "2026-11-30")["query_deadline"], "")
        self.assertEqual(notice_facts("Last date for pre-bid queries\n24-11-2026\nLast date for submission: 30/11/2026", "2026-11-30")["query_deadline"], "2026-11-24")

    def test_RB11_RB12_tier_words_and_variants(self):
        self.assertEqual(rules.stated_tier("", "", "Training on goal setting for adolescents"), 0)
        self.assertEqual(rules.stated_tier("", "", "Goat rearing training"), 0)
        self.assertEqual(rules.tier_from_text("The project goals ... These goals ... Delhi office"), 0)
        for loc, t in {"Chattisgarh": 2, "Orissa": 3, "Uttrakhand": 1, "Telengana": 3, "Pondicherry": 3, "UP": 1, "Lucknow, U.P.": 1,
                       "Delhi, Odisha": 1, "Haryana, Maharashtra": 1, "Bilaspur": 0, "set up camps up to 5 km": 0}.items():
            self.assertEqual(rules.stated_tier(loc), t, loc)

    def test_RG_geography_tiers_from_facts(self):
        """the operator 20 Nov night: home / Hindi belt (farther) / outside."""
        for st in ("Delhi", "Haryana", "Uttar Pradesh", "Rajasthan", "Punjab", "Chandigarh", "Uttarakhand", "Himachal Pradesh"):
            self.assertEqual(rules.stated_tier(st), 1, st)
        for st in ("Madhya Pradesh", "Bihar", "Jharkhand", "Chhattisgarh", "Jammu and Kashmir"):
            self.assertEqual(rules.stated_tier(st), 2, st)
        for st in ("Kerala", "West Bengal", "Odisha", "Assam", "Gujarat", "Maharashtra", "Tamil Nadu", "Ladakh"):      # Ladakh: outside (the operator 21 Nov)
            self.assertEqual(rules.stated_tier(st), 3, st)

    def test_RB9_dedupe_different_tenders(self):
        def dup(t1, t2, c1="2026-12-01", c2="2026-12-01"):
            a, b = dict(title=t1, description=t1, closing=c1), dict(title=t2, description=t2, closing=c2)
            return rules.find_duplicate(b, {rules.lead_key(a): a}) is not None
        self.assertFalse(dup("Selection of NGO for health camps under the National Health Mission Delhi", "Selection of NGO for health camps under the National Health Mission Haryana"))
        self.assertFalse(dup("Awareness for HIV prevention in schools", "Awareness for TB prevention in schools"))
        self.assertFalse(dup("Empanelment of agencies for Lot 1 Delhi", "Empanelment of agencies for Lot 2 Haryana"))
        self.assertFalse(dup("Training of ASHA workers in Delhi", "Training of ASHA workers in Bihar", "", ""))
        self.assertTrue(dup("Selection of NGO for health camps in Ambala district", "Selection of NGO for health camps in Ambala distr"))

    def test_RB10_page_ids_do_not_collide(self):
        src = dict(pid="p1", name="B", url="u", region="")
        a = rules.make_page_lead(src, dict(title="Expression of Interest for selection of NGO to implement health camps in Delhi district under NHM"), TODAY)
        b = rules.make_page_lead(src, dict(title="Expression of Interest for selection of NGO to implement health camps in Haryana district under NHM"), TODAY)
        self.assertNotEqual(a["id"], b["id"])

    def test_RB22_job_result_award_markers(self):
        from tradar import kinds
        self.assertIsNone(kinds.py_kind("EOI for NGO partners", "Qualifications: registered society, at least 5 years of relevant experience, reporting to the district officer"))
        self.assertIsNone(kinds.py_kind("RFP for evaluation", "Key Responsibilities of team leader. Qualifications: PhD. 10 years of experience"))
        self.assertIsNone(kinds.py_kind("RFP: results framework and list of indicators"))
        self.assertIsNone(kinds.py_kind("Call for Proposals: Nutrition Challenge for NGOs"))
        self.assertEqual(kinds.py_kind("Mobilizers Skill Training", "Key Responsibilities: mobilise youth. Salary: Rs 15,000 per month."), "job")

    def test_RB23_care_support_is_hiv_csc_only(self):
        self.assertIsNone(rules.CARE_SUPPORT.search("Empanelment of NGOs for healthcare support services Delhi"))
        self.assertIsNone(rules.CARE_SUPPORT.search("Day care support centre"))
        self.assertIsNotNone(rules.CARE_SUPPORT.search("EoI for HIV Care and Support Centre (CSC) under HSACS"))


class C_Robustness(unittest.TestCase):
    """Audit 26-30, 34-38, 40: malformed and partial Gemini answers, lock, checkpoint, runner, file://, a crashing page."""

    def test_RC26_malformed_first_pass_items_never_fail(self):
        cards = [dict(id="1", title="t", tags=[], state="", closes="", value=""), dict(id="2", title="t", tags=[], state="", closes="", value="")]
        bad = ["a string item", None, 42, dict(id="2", type=None), dict(id="1", type="service_rfp_eoi", ngo_can_bid="yes", theme="MADE_UP", activity="x")]
        labels, q = judge.first_pass(cards, call=lambda p, k, log=print: bad)
        self.assertEqual(set(labels), {"1"})                       # out-of-vocabulary theme: kept with fit 1, never pending forever
        self.assertEqual(labels["1"]["ches_fit"], 1)

    def test_RC26_malformed_critic_and_partial_verdict(self):
        L = dict(id="1", title="t", description="School health camps", closing="2026-12-01", notice_text="NGOs are invited to run school health camps in Ambala.",
                 tier=1, g_type="service_rfp_eoi", g_fit=3, kind="aggregator")
        out, q = judge.critic_pass([L], call=lambda p, k, log=print: ["oops", None, dict(id="1", work_kind="services_people_facing", ches_can_apply="yes", ngo_eligibility="allowed")])
        self.assertIn("1", out)                                     # missing strongest_objection / needs_we_lack / requirements are tolerated
        rec = rules.grade(L, out["1"], TODAY)                       # was a KeyError that failed the whole day
        self.assertIn(rec["prio"], ("A", "B", "C"))
        self.assertIsNotNone(rules.grade(L, dict(work_kind="goods"), TODAY))     # a half verdict still grades

    def test_RC26_malformed_page_items(self):
        lines = ["EOI for selection of NGOs to run health camps closing 20-11-2026 [http://x/2]"]
        res = ["junk", dict(page_id="p1", title=None, quote=None, type="service_rfp_eoi", ngo_can_bid="yes")]
        kept, dropped, q, judged = judge.page_pass([dict(page_id="p1", name="N", url="u", lines=lines)], call=lambda p, k, log=print: res)
        self.assertEqual(kept, [])
        self.assertEqual(len(dropped), 2)
        self.assertEqual(judged, {"p1"})

    def test_RC28_corrupt_lock_is_replaced_and_lock_is_exclusive(self):
        from tradar import run
        d = tempfile.mkdtemp()
        lock = os.path.join(d, "radar.lock")
        with open(lock, "w") as f:
            f.write('{"pid": 12')                                    # killed mid-write
        with mock.patch.object(C, "LOCK_FILE", lock):
            self.assertTrue(run.acquire_lock())
            self.assertEqual(json.load(open(lock))["pid"], os.getpid())
            self.assertFalse(run.acquire_lock())                     # our own fresh, live lock: a second launch is refused
            run.release_lock()

    def test_RC30_checkpoint_keeps_judged_candidates_pending(self):
        from tradar import run
        import argparse
        d = tempfile.mkdtemp()
        st = json.loads(json.dumps(S.EMPTY))
        st["seen_cards"]["c1"] = dict(first_seen="2026-11-20")
        run.INFLIGHT.clear()
        run.INFLIGHT["c1"] = (dict(id="c1", title="EOI health camps", source="TenderDetail"), dict(type="service_rfp_eoi", ngo_can_bid="yes", ches_fit=3))
        try:
            with mock.patch.object(C, "STATE_FILE", os.path.join(d, "state.json")):
                run.checkpoint(st, argparse.Namespace(dry_run=False), log=lambda *a: None)
                saved = json.load(open(os.path.join(d, "state.json")))
        finally:
            run.INFLIGHT.clear()
        self.assertNotIn("c1", saved["seen_cards"])
        self.assertEqual(saved["pending_cards"][0]["label"]["ches_fit"], 3)
        self.assertIn("c1", st["seen_cards"])                       # the live state is untouched

    def test_RC38_quota_wait_not_an_attempt(self):
        from tradar import gemini
        outs = iter(["quota reached. Resets in 1s", "quota reached. Resets in 1s", '{"status":"SUCCESS","response":"{\\"results\\":[1]}"}'])
        with mock.patch.object(gemini.time, "sleep", lambda s: None):
            self.assertEqual(gemini.call("p", "results", log=lambda *a: None, attempts=1, runner=lambda p: next(outs)), [1])

    def test_RC37_no_local_files(self):
        from tradar import notice_doc
        self.assertEqual(notice_doc.find_doc_links('<a href="file:///Users/x/secret.pdf">x</a>', "https://board.org/"), [])
        with self.assertRaises(ValueError):
            notice_doc._download("file:///etc/hosts", os.path.join(tempfile.mkdtemp(), "x"))

    def test_RC27_one_crashing_page_does_not_kill_the_stage(self):
        from tradar import fetch_pages
        srcs = [dict(pid="a", url="https://a.org/x"), dict(pid="b", url="https://b.org/x")]

        def plain(url, cert):
            if "a.org" in url:
                raise RuntimeError("hostile page")
            return 200, "<p>" + "Tender notice for NGOs " * 20 + "</p>"
        with mock.patch.object(C, "FETCH_PAUSE", 0):
            out = fetch_pages.fetch_all(srcs, lambda pid: 0, log=lambda *a: None, plain=plain, chrome=lambda u, c: (None, "x"))
        self.assertIn("reader crashed", out["a"]["error"])
        self.assertTrue(out["b"]["text"])

    def test_RC35_empty_list_page_is_not_blocked(self):
        from tradar import health
        self.assertFalse(health.looks_blocked("Tenders\nNo tenders at present."))
        self.assertTrue(health.looks_blocked(""))


class D_ShootTheShot(unittest.TestCase):
    """the operator 20 Nov night: only obvious kills; criteria met X of Y; near-misses are shoot-the-shot; empanelment = tag; facility-only = C."""

    def ev(self, t, title=""):
        from tradar import eligibility as E
        return E.evaluate(t + " Proposals must be submitted by email to the district office before the closing date.", title=title)

    def test_RB1_rs_dot_crore_is_evaluated(self):
        """Audit 1 (spot-checked by the main session: 'Rs. 5 Crore' was UNKNOWN, 'Rs 5 Crore' FAIL)."""
        for t in ("The bidder must have minimum annual turnover of Rs. 5 Crore in the last financial year.",
                  "The bidder must have minimum annual turnover of Rs 5 Crore in the last financial year.",
                  "The bidder must have minimum annual turnover of ₹ 5 Crore in the last financial year.",
                  "The bidder must have minimum annual turnover of INR 5 Cr. in the last financial year.",
                  "Minimum turnover of last three years: Rs 5 Crore"):
            self.assertEqual(self.ev(t)["status"], "FAIL", t)          # 5 crore >= 5 x 63.0 lakh: obvious no
        self.assertEqual(self.ev("Eligibility criteria\nAnnual Turnover\nRs 5,00,00,000 (minimum, mandatory)")["status"], "FAIL")

    def test_RD_kill_threshold_is_5x_best_year_from_facts(self):
        from tradar import facts
        best, _ = facts.best_turnover()
        self.assertEqual(best * C.KILL_TURNOVER_MULTIPLE, 31500000)    # 5 x Rs 63,00,000 (computed, never a literal in code)
        self.assertEqual(self.ev("Bidders must have a minimum annual turnover of Rs 3.2 crore.")["status"], "FAIL")
        el = self.ev("Bidders must have a minimum annual turnover of Rs 3 crore.")
        self.assertEqual(el["status"], "SHORT")                         # below 5x: a knock-out clause, kept, not a kill
        self.assertTrue(any(c["knockout"] for c in el["criteria"]))

    def test_RD_turnover_near_misses_are_shoot_the_shot(self):
        el = self.ev("Bidders must have an average annual turnover of Rs 50 lakh in the last three years.")
        self.assertTrue(el["shoot"] and el["status"] == "SHORT")
        el = self.ev("Applicant should have a minimum turnover of Rs 10 lakh in each of the last three financial years.")
        self.assertTrue(el["shoot"] and el["status"] == "SHORT")

    def test_RB15_any_one_year_uses_best_year(self):
        el = self.ev("Applicants must have a turnover of at least Rs 50 lakh in any one of the last three financial years.")
        self.assertEqual(el["status"], "PASS")                          # FY2025-26 Rs 63.0 lakh meets it
        el = self.ev("Bidders must have minimum turnover of Rs 50 lakh in the last three years.")
        self.assertNotIn("average", el["criteria"][0]["label"])         # no 'average' word: not an average clause

    def test_RB16_amount_after_turnover_and_unit_L(self):
        el = self.ev("Applicants with EMD Rs 50,000 must have minimum turnover of at least Rs 5 crore.")
        self.assertEqual(el["status"], "FAIL")                          # was PASS on the EMD figure
        el = self.ev("Bidders must have a minimum turnover of Rs 50 L.")
        self.assertIn("Rs 50 lakh", el["criteria"][0]["label"])         # was Rs 50

    def test_RB17_turnover_word_without_amount_keeps_other_checks(self):
        el = self.ev("Only training partners empanelled with PSDM and holding annual turnover certificate may apply.")
        self.assertIn("PSDM", el["empanelment_required"])
        el = self.ev("Bidders must have GST registration and turnover certificate for the last three years.")
        self.assertNotIn("GST", el["gaps"])                              # round 9: a note, not a gap
        self.assertTrue(el["notes"])

    def test_RB13_registration_under_a_law_is_not_an_empanelment(self):
        self.assertEqual(self.ev("Only NGOs registered under the Societies Registration Act 1860 may apply.")["empanelment_required"], [])
        self.assertEqual(self.ev("Only organisations registered with NITI Aayog Darpan portal can apply.")["empanelment_required"], [])

    def test_RB14_ca_firm_as_certifier_is_not_a_bidder_class(self):
        self.assertNotEqual(self.ev("Accounts of the bidder must be audited by a CA firm and a certificate submitted.")["status"], "FAIL")
        self.assertNotEqual(self.ev("The CA firm must certify the turnover statement of the applicant.")["status"], "FAIL")
        self.assertEqual(self.ev("Only Chartered Accountant firms empanelled with C&AG are eligible to bid.")["status"], "FAIL")
        self.assertEqual(self.ev("Bidders must be registered civil contractors with the state PWD.")["status"], "FAIL")
        self.assertEqual(self.ev("The tender is open only to manufacturers or OEMs of the equipment.")["status"], "FAIL")

    def test_RD_state_experience_kill_only_when_scope_never_done(self):
        el = self.ev("The bidder must have at least 5 years of experience of school health check-ups in Rajasthan.")
        self.assertNotEqual(el["status"], "FAIL")                       # the operator's example: CHES did school check-ups in Delhi -> shoot the shot
        c = next(c for c in el["criteria"] if c["kind"] == "state_experience")
        self.assertIn("school health check-ups", c["label"])
        self.assertTrue(el["shoot"])
        el = self.ev("The bidder must have at least 7 years of experience of operating cold-chain warehouses in Gujarat.")
        self.assertEqual(el["status"], "FAIL")                          # never done anywhere + no work in that state
        self.assertEqual(self.ev("The bidder must have at least 3 years of experience of operating cold-chain warehouses in Gujarat.")["status"] != "FAIL", True)

    def test_RD_criteria_met_x_of_y(self):
        el = self.ev("Bidders must submit PAN, 12A and 80G registration certificates. Bidders must have FCRA registration.")
        self.assertEqual((el["met"], el["total"]), (4, 5))               # PAN, 12A, 80G, registration certificate held; FCRA not (round 9: this was GST; GST is now a note)
        self.assertTrue(el["shoot"])                                    # 80% met
        rec = rules.grade(dict(kind="aggregator", id="x", title="School health camps", closing="2026-12-10", tier=1, g_fit=3, g_type="service_rfp_eoi",
                               notice_text="x", elig=el, eligibility=el["status"]), dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes"), TODAY)
        self.assertTrue(rec["shoot"])
        self.assertTrue(any("criteria met 4 of 5" in r for r in rec["risks"]))
        sec, held = render.partition([dict(rec, what="x")])
        self.assertEqual(len(sec["shoot"]), 1)

    def test_RD_psdm_shown_with_empanelment_tag_and_esic_is_C(self):
        from tradar import eligibility as E
        el = E.evaluate(fx("psdm_amritsar_empanelled_only.txt"))
        L = dict(kind="aggregator", id="58561114", title="Traditional skill training EOI, PSDM Amritsar", closing="2026-12-05", tier=1, g_fit=3, g_type="service_rfp_eoi",
                 notice_text="x", elig=el, eligibility=el["status"])
        rec = rules.grade(L, dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes"), TODAY)
        self.assertNotEqual(rec["prio"], "FAIL")
        self.assertTrue(any("requires empanelment with PSDM (CHES not on file)" in r for r in rec["risks"]))
        self.assertFalse(rec["open_empanelment"])                       # a closed panel is not 'get on the list'
        el = E.evaluate(fx("esic_punjab_hospital_empanelment.txt"))
        L = dict(L, id="58607507", title="Empanelment of hospitals, ESIC Punjab", elig=el, eligibility=el["status"])
        rec = rules.grade(L, dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes"), TODAY)
        self.assertEqual(rec["prio"], "C")
        self.assertTrue(any("needs a hospital / diagnostic facility; CHES runs camps" in r for r in rec["risks"]))

    def test_RD_open_empanelment_goes_to_get_on_the_list(self):
        L = dict(kind="aggregator", id="e1", title="Empanelment of NGOs for IEC and awareness activities", closing="2026-12-10", tier=1, g_fit=3, g_type="empanelment", notice_text="")
        rec = rules.grade(L, dict(work_kind="ngo_selection_or_empanelment", ngo_eligibility="allowed", ches_can_apply="yes"), TODAY)
        self.assertTrue(rec["open_empanelment"])
        sec, held = render.partition([dict(rec, what="x")])
        self.assertEqual(len(sec["get_on_list"]), 1)

    def test_RD_job_confirmer_needs_quotes(self):
        page = "Programme Officer. Location: Delhi. Salary: Rs 25,000 per month. Apply with your updated CV to hr@ngo.org. Key responsibilities: field visits."
        L = dict(title="Programme Officer", url="https://devnetjobsindia.org/jobdescription.aspx?job_id=1")
        yes = lambda p, k, log=print: [dict(is_job="yes", quotes=["Salary: Rs 25,000 per month"], reason="one post")]          # noqa: E731
        self.assertEqual(judge.confirm_job(L, page, call=yes)["is_job"], "yes")
        invented = lambda p, k, log=print: [dict(is_job="yes", quotes=["Monthly stipend of 40,000"], reason="r")]              # noqa: E731
        self.assertEqual(judge.confirm_job(L, page, call=invented)["is_job"], "unsure")      # a quote not on the page never drops
        self.assertEqual(judge.confirm_job(L, page, call=lambda p, k, log=print: None)["is_job"], "unsure")
        from tradar import run
        eoi = "EOI from NGOs to act as district implementing agencies. Key responsibilities of the agency: mobilisation. 5 years of experience required."
        self.assertEqual(run.suspected_job_text(dict(title="EOI - District Implementing Agencies", url=L["url"]), reader=lambda u: eoi), "")

    def test_RD_award_cites_audited_activity_as_partial_proof(self):
        L = dict(kind="notice-board", title="Swachhta Champions Award 2026 for NGOs running cleanliness drives", closing="2026-12-20", g_type="award", tier=1, url="u", urls=["u"])
        rec = rules.grade_award(L, TODAY)
        self.assertEqual(rec["award_status"], "unknown_needs_proof")
        self.assertTrue(any("partial proof on file" in r and "cleanliness drive" in r for r in rec["risks"]))


class E_Prompts(unittest.TestCase):
    def _example(self, brief):
        i = brief.index('{"results":[')
        depth = 0
        for j, ch in enumerate(brief[i:], i):
            depth += ch == "{"
            depth -= ch == "}"
            if depth == 0:
                return json.loads(brief[i:j + 1].replace("\n", " "))

    def test_RE_every_prompt_has_a_parsable_filled_example_and_rules(self):
        from tradar import facts
        for name, b in (("first", judge.FIRST_BRIEF), ("critic", judge.CRITIC_BRIEF), ("page", judge.PAGE_BRIEF), ("job", judge.JOB_TAIL)):
            ex = self._example(b)
            self.assertTrue(ex["results"], name)
            self.assertNotIn("...", json.dumps(ex), name)                     # filled, not placeholders
            self.assertRegex(b.lower(), r"unsure|uncertain|doubt", name)
        for b in (judge.FIRST_BRIEF, judge.CRITIC_BRIEF, judge.PAGE_BRIEF):
            self.assertIn(facts.prompt_block(), b)
        self.assertIn("negative_quote", judge.CRITIC_BRIEF)
        self.assertIn("never delete", judge.CRITIC_BRIEF)
        self.assertIn("TODAY", judge.today_line())

    def test_RE_example_labels_are_in_the_vocabulary(self):
        from tradar import kinds, rubric
        for x in self._example(judge.FIRST_BRIEF)["results"]:
            self.assertIn(x["type"], kinds.TYPES)
            self.assertIn(x["theme"], rubric.THEMES)
            self.assertIn(x["activity"], rubric.ACTIVITIES)
        for x in self._example(judge.CRITIC_BRIEF)["results"]:
            self.assertIn(x["work_kind"], kinds.WORK_KINDS)


class F_OCR(unittest.TestCase):
    def test_RF_garbled_hindi_marathi_scans_detected(self):
        """Real stored OCR of 20 Nov: Thane SBM, Maharashtra SACS, Bhadohi, Jharkhand, Washim = garbage; English scans readable."""
        from tradar import notice_doc
        for nid, n in fx("ocr_previews_2026-11-20.json")["notices"].items():
            q = notice_doc.ocr_quality(n["text"])
            self.assertEqual(q["garbage"], n["expect"] == "garbled", f"{nid} {n['title'][:50]} {q}")

    def test_RF_vision_read_uses_gemini_answer_and_fails_safe(self):
        from tradar import notice_doc
        ans = lambda p, k, d: [dict(page="p-1.png", original="ठाणे महानगरपालिका स्वच्छ भारत अभियान", english="Thane Municipal Corporation, Swachh Bharat Mission")]  # noqa: E731
        self.assertIn("Swachh Bharat", notice_doc.vision_read(["/tmp/x/p-1.png"], call=ans))
        boom = lambda p, k, d: (_ for _ in ()).throw(RuntimeError("no"))                     # noqa: E731
        self.assertEqual(notice_doc.vision_read(["/tmp/x/p-1.png"], call=boom), "")
        self.assertFalse(C.OCR_VISION_FALLBACK)                                              # off until the operator approves a live test

    def test_RF_garbled_notice_never_counts_as_read(self):
        L = dict(kind="aggregator", id="58606978", title="Swachh Bharat awareness, Thane", closing="2026-12-10", tier=1, g_fit=3, g_type="service_rfp_eoi",
                 notice_text="THANE MUNICIPAL CORPORATION Мотор", notice_how="ocr GARBLED (only 5 real words): open the scan")
        rec = rules.grade(L, dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes"), TODAY)
        self.assertNotEqual(rec["prio"], "A")
        self.assertTrue(any("garbled scan" in r for r in rec["risks"]))


class G_Facts(unittest.TestCase):
    def test_RG_recent_activities_and_record_sources(self):
        from tradar import facts
        acts = {a["head"]: a for a in facts.activities()}
        self.assertEqual(acts["cleanliness drive"]["fy2023_24"], 970000)
        self.assertEqual(acts["blood donation camps"]["fy2025_26"], 780000)
        self.assertEqual(acts["nursery and plantation"]["fy2024_25"], 11000)
        self.assertIn("no places, headcounts or photos yet", facts.get("recent_activities", "note"))
        for r in facts.record_items():
            self.assertTrue(r["matrix_row"] and r["strength"])
        self.assertIn("and similar or related work", facts.get("scope_moa"))
        self.assertIn("arranged on request", facts.get("ca_certificate_on_request"))

    def test_RG_gst_tag_never_says_12a_is_gst(self):
        from tradar import facts
        t = facts.gst_tag()
        self.assertEqual(t, "Asks for GST; CHES applies under 12A, confirm with the issuer.")      # round 9 wording
        self.assertNotRegex(t.lower(), r"12a (is|equals|=) gst")
        self.assertIn(t, facts.prompt_block())


if __name__ == "__main__":
    unittest.main()
