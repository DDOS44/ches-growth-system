import datetime as dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import rubric, config as C, diff, health, judge, notify, rules, run, state as S, gemini, fetch_pages, fetch_agg  # noqa: E402

TODAY = dt.date(2026, 11, 10)


def lead(**kw):
    base = dict(kind="aggregator", id="1", source="TenderDetail", url="u", urls=["u"], title="t", description="School health awareness camps for NGOs", authority="Dept", location="Ambala → Haryana",
                state_hint="Haryana", closing="2026-11-25", value_text="Rs 5 Lakh", value_rs=5e5, tier=1, g_type="service_rfp_eoi", g_ngo="yes", g_fit=3, g_fcra="no", g_reason="r", closing_mismatch=False, mode="Online", tender_no="X1", notice_text="NGOs are invited to run school health awareness camps", notice_how="pdftotext")
    base.update(kw)
    return base


def critic(**kw):
    base = dict(id="1", what_it_is="x", work_kind="services_people_facing", strongest_objection="o", ngo_eligibility="allowed", ches_can_apply="yes", confidence="high", verdict_reason="v")
    base.update(kw)
    return base


class Gate(unittest.TestCase):
    def st(self, **runs):
        s = json.loads(json.dumps(S.EMPTY))
        s["runs"] = runs
        return s

    def test_runs_after_7(self):
        self.assertEqual(run.should_run(self.st(), dt.datetime(2026, 11, 10, 8, 0))[0], True)
        self.assertEqual(run.should_run(self.st(), dt.datetime(2026, 11, 10, 6, 59))[0], False)

    def test_once_a_day(self):
        self.assertFalse(run.should_run(self.st(**{"2026-11-10": dict(ok=True)}), dt.datetime(2026, 11, 10, 12, 0))[0])

    def test_retry_spacing_and_limit(self):
        recent = dt.datetime(2026, 11, 10, 8, 0).isoformat()
        self.assertFalse(run.should_run(self.st(**{"2026-11-10": dict(attempts=1, last_attempt=recent)}), dt.datetime(2026, 11, 10, 8, 10))[0])
        self.assertTrue(run.should_run(self.st(**{"2026-11-10": dict(attempts=1, last_attempt=recent)}), dt.datetime(2026, 11, 10, 8, 30))[0])
        self.assertFalse(run.should_run(self.st(**{"2026-11-10": dict(attempts=4, last_attempt=recent)}), dt.datetime(2026, 11, 10, 18, 0))[0])

    def test_new_day_resets(self):
        self.assertTrue(run.should_run(self.st(**{"2026-11-09": dict(ok=True)}), dt.datetime(2026, 11, 10, 7, 30))[0])


class Diff(unittest.TestCase):
    def test_baseline_has_no_new(self):
        lines, info = diff.new_lines(None, "a long enough line here\nanother long enough line")
        self.assertEqual(lines, [])
        self.assertTrue(info["baseline"])

    def test_new_notice_found_noise_dropped(self):
        old = "Notice about old tender dated 01-10-2026 [http://x/1]\nVisitor count 12345 today for this page"
        new = old + "\nEOI for NGOs health camps closing 20-11-2026 [http://x/2]\nVisitor count 12399 today for this page\nLast updated 10:11:12 on page"
        lines, info = diff.new_lines(old, new)
        self.assertEqual(lines, ["EOI for NGOs health camps closing 20-11-2026 [http://x/2]"])

    def test_restructure_detected(self):
        old = "\n".join(f"old tender notice line number {i} [http://x/{i}]" for i in range(80))
        new = "\n".join(f"brand new layout tender notice {i} [http://y/{i}]" for i in range(80))
        _, info = diff.new_lines(old, new)
        self.assertTrue(info["restructured"])


class Health(unittest.TestCase):
    def test_blocked(self):
        self.assertTrue(health.looks_blocked("Enter Captcha " * 5))
        self.assertTrue(health.looks_blocked("x" * 100))
        self.assertFalse(health.looks_blocked("Tender notice " * 400))

    def test_drop_and_fail_streak(self):
        e = {"hist": [10000, 9800, 10100, 9900], "fails": 0}
        p, _ = health.evaluate(e, True, 3000, "2026-11-10")
        self.assertIn("fell", p)
        p, e2 = health.evaluate(e, False, None, "2026-11-10")
        self.assertIsNone(p)
        self.assertIsNone(p)                              # round 7 item 7: day 2 is still a quiet daily retry
        p, e3 = health.evaluate(e2, False, None, "2026-11-12")
        self.assertIn("not read for 3 days", p)           # shown from day 3 (counted in days, not runs)
        p, e4 = health.evaluate(e3, True, 10000, "2026-11-13")
        self.assertEqual(e4["fails"], 0)


class Rules(unittest.TestCase):
    def test_tier(self):
        self.assertEqual(rules.stated_tier("Dumka → Jharkhand"), 2)
        self.assertEqual(rules.stated_tier("Neyveli → Tamil Nadu", "", "Uttar Pradesh Power"), 3)
        self.assertEqual(rules.stated_tier("Ambala → Haryana"), 1)
        self.assertEqual(rules.stated_tier("Mumbai → Maharashtra"), 3)          # round 2 flip (the operator geography tiers): Maharashtra is outside
        self.assertEqual(rules.stated_tier("Bhubaneswar → Odisha"), 3)
        self.assertEqual(rules.stated_tier("", ""), 0)

    def test_rupees(self):
        self.assertEqual(rules.rupees("1.5 Crore"), 1.5e7)
        self.assertEqual(rules.rupees("Rs 5,00,000"), 500000)
        self.assertIsNone(rules.rupees("Ref. Documents"))

    def test_grade_A_B_C(self):
        self.assertEqual(rules.grade(lead(), critic(), TODAY)["prio"], "A")
        self.assertEqual(rules.grade(lead(closing="2026-11-13"), critic(), TODAY)["prio"], "B")            # < 5 days
        self.assertEqual(rules.grade(lead(), critic(ngo_eligibility="not_stated"), TODAY)["prio"], "B")
        self.assertEqual(rules.grade(lead(tier=2), critic(), TODAY)["prio"], "C")
        self.assertEqual(rules.grade(lead(value_rs=3e9), critic(), TODAY)["prio"], "A")      # no value cap (12 Nov)
        self.assertEqual(rules.grade(lead(), None, TODAY)["prio"], "B")                                        # unreviewed never A
        r = rules.grade(lead(), critic(ches_can_apply="no"), TODAY)           # round 2, conscious flip (the operator): the sceptic never deletes; 'no' = C with its reason
        self.assertEqual(r["prio"], "C")
        self.assertIn("sceptic says CHES can't apply", r["risks"][0])
        # 16 Nov: notice not read -> never A; keyword-only (non_social) -> C; boilerplate title with no notice -> C
        r = rules.grade(lead(notice_text="", notice_error="scanned PDF, OCR read nothing"), critic(), TODAY)
        self.assertEqual(r["prio"], "B")
        self.assertTrue(any("notice not read" in x for x in r["risks"]))
        self.assertEqual(rules.grade(lead(), critic(main_purpose="non_social"), TODAY)["prio"], "C")
        jk = "Tender For Implementing The National Aids Control Programme (Nacp) In Jammu Kashmir And Ladakh Who Has Received Funds From Government Of India Towards The Cost Of National Aids Control Programme & Blood Transfusion Services And Intends To Apply A..."
        self.assertEqual(rules.grade(lead(description=jk, title=jk, notice_text=""), critic(), TODAY)["prio"], "C")
        self.assertEqual(rules.grade(lead(), critic(work_kind="goods"), TODAY)["prio"], "C")    # round 2 flip: kept as C

    def test_undated_aggregator_lead_is_dropped(self):
        self.assertFalse(rules.open_and_dated(lead(closing=""), TODAY))
        self.assertFalse(rules.open_and_dated(lead(closing="2026-11-09"), TODAY))
        self.assertTrue(rules.open_and_dated(lead(closing="2026-11-10"), TODAY))

    def test_late_flag_and_fcra(self):
        r = rules.grade(lead(closing="2026-11-11"), critic(), TODAY)
        self.assertTrue(r["late"])
        r = rules.grade(lead(authority="UNICEF India"), critic(), TODAY)
        self.assertFalse(r["foreign"])
        self.assertIn("UN agency", r["fcra_tag"])
        r = rules.grade(lead(authority="ADRA India"), critic(), TODAY)
        self.assertTrue(r["foreign"])

    def test_duplicates(self):
        a = lead()
        led = {rules.lead_key(a): a}
        self.assertIsNotNone(rules.find_duplicate(lead(id="2", description="School health awareness camps for NGOs in Ambala"), led))
        self.assertIsNone(rules.find_duplicate(lead(id="3", description="Completely different yoga programme", closing="2026-11-25"), led))
        self.assertIsNone(rules.find_duplicate(lead(id="4", closing="2026-12-30"), led))

    def test_mismatch_and_gem_risks(self):
        r = rules.grade(lead(closing_mismatch=True, card_closing="2026-12-12", tender_no="GEM/2026/B/1"), critic(), TODAY)
        self.assertTrue(any("differs" in x for x in r["risks"]))
        self.assertTrue(any("GeM" in x for x in r["risks"]))

    def test_page_lead_caps_at_B(self):
        src = dict(pid="p", name="Haryana Health", url="http://h", region="Haryana")
        L = rules.make_page_lead(src, dict(title="EOI for NGOs", date_iso="2026-11-30", type="service_rfp_eoi", ngo_can_bid="yes", why="w", quote="q" * 30), TODAY)
        self.assertEqual(rules.grade_page(L, TODAY)["prio"], "B")
        src["region"] = "Bihar"                    # round 2 flip: Gujarat is now outside (the operator tiers); Bihar is the tier-2 example
        L = rules.make_page_lead(src, dict(title="EOI for NGOs", date_iso="2026-11-30", type="service_rfp_eoi", ngo_can_bid="yes", why="w", quote="q" * 30), TODAY)
        self.assertEqual(rules.grade_page(L, TODAY)["prio"], "C")
        src["region"] = "Odisha"
        L = rules.make_page_lead(src, dict(title="EOI for NGOs", date_iso="", type="service_rfp_eoi", ngo_can_bid="yes", why="w", quote="q" * 30), TODAY)
        self.assertIsNone(rules.grade_page(L, TODAY))


class Watchdog(unittest.TestCase):
    """16 Nov: a browser call hung 26 h and blocked every later run. A hung fetch must fail loudly and fast."""
    def test_pages_stage_deadline(self):
        import time as _t
        srcs = [dict(pid="ok1", url="https://a.example/x", name="A", chrome=True), dict(pid="hang", url="https://b.example/y", name="B", chrome=True)]
        def chrome(url, cert):
            if "b.example" in url:
                _t.sleep(30)
            return 200, "<p>" + "tender notice for NGOs " * 20 + "</p>"
        t0 = _t.monotonic()
        out = fetch_pages.fetch_all(srcs, lambda pid: 0, log=lambda *a: None, chrome=chrome, stage_timeout=2)
        self.assertLess(_t.monotonic() - t0, 6)
        self.assertTrue(out["ok1"]["text"])
        self.assertEqual(out["hang"]["text"], "")
        self.assertIn("timeout", out["hang"]["error"])

    def test_chrome_child_hard_timeout(self):
        import time as _t
        from unittest import mock
        real = fetch_pages.subprocess.Popen
        with mock.patch.object(fetch_pages.subprocess, "Popen", lambda *a, **k: real([sys.executable, "-c", "import time; time.sleep(60)"], **k)):
            t0 = _t.monotonic()
            st, why = fetch_pages._chrome("https://x.example", False, timeout=1)
        self.assertLess(_t.monotonic() - t0, 10)
        self.assertEqual((st, why), (None, "timeout"))

    def test_run_watchdog_fires(self):
        import threading as _th
        hit = _th.Event()
        class A: dry_run = True
        dog = run.start_watchdog(lambda *a: None, A(), minutes=0.02, on_fire=lambda m: hit.set())
        self.assertTrue(hit.wait(5))
        dog.cancel()

    def test_lock_stale_kill_note(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d, mock.patch.object(C, "LOCK_FILE", os.path.join(d, "l")), \
                mock.patch.object(run, "_is_radar", lambda pid: True), mock.patch.object(run, "kill_tree", lambda pid: [pid]) as _k:
            old = (dt.datetime.now() - dt.timedelta(hours=26)).isoformat()
            json.dump({"pid": os.getpid(), "at": old}, open(C.LOCK_FILE, "w"))
            run.LOCK_NOTE.clear()
            self.assertTrue(run.acquire_lock())
            self.assertIn("PREVIOUS RUN HUNG", run.LOCK_NOTE[0])
            run.LOCK_NOTE.clear()


class Emd(unittest.TestCase):
    def test_emd_rule(self):
        # 20 Nov (renamed from has_emd, conscious change): only a LISTING amount above EMD_MAX_RS blocks; small amounts, percent and unknown are kept
        self.assertTrue(rules.emd_blocks({"emd": "80000"}))
        self.assertTrue(rules.emd_blocks({"emd": "Rs. 1.3 lakh"}))
        self.assertTrue(rules.emd_blocks({"risks": ["Large EMD of 3.5 lakhs indicates scale"]}))
        self.assertFalse(rules.emd_blocks({"emd": "0"}))
        self.assertFalse(rules.emd_blocks({"emd": "Exempted"}))
        self.assertFalse(rules.emd_blocks({"emd": "Ref. Documents"}))   # not stated: keep, a human checks
        self.assertFalse(rules.emd_blocks({}))


class Rubric(unittest.TestCase):
    def test_table(self):
        self.assertEqual(rubric.fit("community_health_camp", "camp_screening"), 3)
        self.assertEqual(rubric.fit("de_addiction_tobacco", "awareness_campaign_iec"), 3)
        self.assertEqual(rubric.fit("school_health", "study_survey_evaluation"), 2)
        self.assertEqual(rubric.fit("sanitation_swachh", "awareness_campaign_iec"), 2)
        self.assertEqual(rubric.fit("education_literacy", "facility_operation"), 1)
        self.assertEqual(rubric.fit("skilling_livelihood", "training_workshop"), 1)
        self.assertEqual(rubric.fit("non_social", "camp_screening"), 0)
        self.assertEqual(rubric.fit("non_social", "ngo_selection_or_empanelment"), 1)   # audit rule: NGO-type work with an unclear theme stays visible
        self.assertEqual(rubric.fit("non_social", "other"), 0)

    def test_every_theme_and_activity_scores(self):
        for t in rubric.THEMES:
            for a in rubric.ACTIVITIES:
                self.assertIn(rubric.fit(t, a), (0, 1, 2, 3))

    def test_candidate_gate(self):
        base = dict(type="other", ngo_can_bid="maybe", ches_fit=1)
        self.assertTrue(judge.is_candidate(base))
        self.assertFalse(judge.is_candidate(dict(base, type="goods")))
        self.assertFalse(judge.is_candidate(dict(base, ngo_can_bid="no")))
        self.assertTrue(judge.is_candidate(dict(base, ches_fit=0)))      # 20 Nov, conscious flip (the operator): theme never drops; fit 0 -> theme-weak C


class DeadlineUpdates(unittest.TestCase):
    LED = {"k1": dict(description="Selection of agency for IEC activities under Swachh Bharat Mission in Panipat municipal area", closing="2026-11-13")}

    def test_corrigendum_matches_known_lead(self):
        self.assertTrue(rules.is_corrigendum("Corrigendum : Tender for Selection of agency for IEC activities under Swachh Bharat Mission in Panipat"))
        self.assertFalse(rules.is_corrigendum("Tender for something"))
        self.assertEqual(rules.match_ledger("Corrigendum : Tender for Selection of agency for IEC activities under Swachh Bharat Mission in Panipat", self.LED), "k1")
        self.assertIsNone(rules.match_ledger("Corrigendum : Tender for repair of lift in hospital building", self.LED))

    def test_closing_update(self):
        r = dict(closing="2026-11-13")
        self.assertEqual(rules.apply_closing_update(r, "2026-11-20", TODAY), "2026-11-13")
        self.assertEqual((r["closing"], r["closing_history"]), ("2026-11-20", ["2026-11-13"]))
        self.assertIsNone(rules.apply_closing_update(r, "2026-11-20", TODAY))          # unchanged
        self.assertIsNone(rules.apply_closing_update(r, "2026-11-01", TODAY))          # a date in the past is never accepted
        self.assertIsNone(rules.apply_closing_update(r, "", TODAY))


class Judge(unittest.TestCase):
    def test_first_pass_validates(self):
        cards = [dict(id="1", title="t", tags=[], state="", closes="", value=""), dict(id="2", title="t", tags=[], state="", closes="", value="")]
        fake = lambda prompt, key, log=print: [dict(id="1", type="service_rfp_eoi", ngo_can_bid="yes", theme="community_health_camp", activity="camp_screening", needs_fcra="no", reason="r"),
                                               dict(id="2", type="NONSENSE", ngo_can_bid="yes", theme="school_health", activity="camp_screening"),
                                               dict(id="3", type="service_rfp_eoi", ngo_can_bid="yes", theme="MADE_UP", activity="camp_screening"),
                                               dict(id="999", type="goods", ngo_can_bid="no", theme="non_social", activity="other")]
        labels, q = judge.first_pass(cards, call=fake)
        self.assertEqual(set(labels), {"1"})
        self.assertEqual(labels["1"]["ches_fit"], 3)                     # computed by the rubric, not by Gemini
        self.assertFalse(q)

    def test_first_pass_quota_leaves_pending(self):
        def boom(prompt, key, log=print):
            raise gemini.QuotaExhausted("x")
        labels, q = judge.first_pass([dict(id="1", title="t")], call=boom)
        self.assertEqual(labels, {})
        self.assertTrue(q)

    def test_page_pass_quote_must_exist(self):
        blocks = [dict(page_id="p1", name="N", url="u", lines=["EOI for selection of NGOs to run health camps closing 20-11-2026 [http://x/2]"])]
        good = dict(page_id="p1", title="EOI for selection of NGOs to run health camps", type="service_rfp_eoi", ngo_can_bid="yes", quote="EOI for selection of NGOs to run health camps closing 20-11-2026", why="w")
        bad = dict(good, quote="Invented sentence that is not on the page at all, sorry")
        kept, dropped, q, judged = judge.page_pass(blocks, call=lambda p, k, log=print: [good, bad])
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(dropped), 1)                # round 2: dropped is a list of records with reasons
        self.assertIn("quote not found", dropped[0]["reason"])
        self.assertEqual(judged, {"p1"})
        kept, dropped, q, judged = judge.page_pass(blocks, call=lambda p, k, log=print: None)
        self.assertEqual(judged, set())

    def test_page_pass_drops_letters_that_are_not_calls(self):
        line = "Regarding designing a Teacher Awareness Program workshop for teachers under the War on Drugs campaign SCERT"
        blocks = [dict(page_id="p1", name="N", url="u", lines=[line])]
        x = dict(page_id="p1", title=line, type="service_rfp_eoi", ngo_can_bid="yes", quote=line, why="w")
        kept, dropped, q, judged = judge.page_pass(blocks, call=lambda p, k, log=print: [x])
        self.assertEqual((len(kept), len(dropped)), (0, 1))

    def test_critic_requirements_must_be_quoted_from_text(self):
        L = lead(description="Bidders must have turnover of Rs 50 lakh and a valid GST registration")
        v = critic(requirements=["turnover of Rs 50 lakh", "five years in Antarctica"], needs_we_lack=["GST registration"])
        out, q = judge.critic_pass([L], call=lambda p, k, log=print: [v])
        self.assertEqual(out["1"]["requirements"], ["turnover of Rs 50 lakh"])
        r = rules.grade(L, out["1"], TODAY)
        self.assertEqual(r["prio"], "A")                 # missing GST must not downgrade or kill
        self.assertFalse(any("GST registration" in x for x in r["risks"]))          # round 9: GST is a note, not a "need CHES lacks"
        self.assertTrue(any("Asks for GST; CHES applies under 12A" in x for x in r["risks"]))

    def test_gemini_parse_and_quota(self):
        out = json.dumps({"status": "SUCCESS", "response": "```json\n{\"results\": [{\"id\": \"1\"}]}\n```"})
        self.assertEqual(gemini.parse(out)[0]["results"][0]["id"], "1")
        self.assertEqual(gemini.quota_wait("Individual quota reached. Resets in 1h 2m"), 3600 + 120 + 45)
        self.assertIsNone(gemini.parse("garbage")[0])
        self.assertEqual(gemini.call("p", "results", runner=lambda p: out, attempts=1), [{"id": "1"}])
        with self.assertRaises(gemini.QuotaExhausted):
            gemini.call("p", "results", runner=lambda p: "quota reached. Resets in 5h")


class Misc(unittest.TestCase):
    def test_split_parts(self):
        parts = notify.split_parts(["a" * 2000, "b" * 2000, "c" * 100])
        self.assertEqual(len(parts), 2)
        self.assertTrue(all(len(p) <= 3500 for p in parts))

    def test_state_atomic_roundtrip(self):
        d = tempfile.mkdtemp()
        old = C.STATE_FILE
        C.STATE_FILE = os.path.join(d, "s.json")
        try:
            s = S.load()
            s["seen_cards"]["1"] = {"a": 1}
            S.save(s)
            self.assertEqual(S.load()["seen_cards"]["1"], {"a": 1})
            open(C.STATE_FILE, "w").write("{corrupt")
            with self.assertRaises(Exception):
                S.load()           # corrupt state must fail loudly, never silently reset
        finally:
            C.STATE_FILE = old

    def test_parse_td_and_ba(self):
        td = '<div class="tc tender-card"><a class="tc-title" href="/Indian-Tenders/TenderNotice/123/abc">Health camp</a><small class="tc-m badge">Online</small> Closes Nov 25, 2026 ₹ 5 Lakh Tender Document Haryana View Notice</div>'
        c = fetch_agg.parse_td(td)
        self.assertEqual((c[0]["id"], c[0]["closes"], c[0]["state"]), ("123", "2026-11-25", "Haryana"))
        ld = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [{"item": {"url": "https://bidassist.com/x/detail-ab12-cd", "name": "Dept Tender", "description": "desc", "validThrough": "25 Nov 2026", "price": 500000, "areaServed": "Haryana"}}]}
        b = '<script type="application/ld+json">' + json.dumps(ld, separators=(",", ":")) + "</script>"
        c = fetch_agg.parse_ba(b)
        self.assertEqual((c[0]["id"], c[0]["closes"]), ("ab12-cd", "2026-11-25"))

    def test_sweep_flags_layout_and_429(self):
        calls = []

        def g(url, timeout=40):
            calls.append(url)
            return 200, "<html>of <span>500</span> tenders</html>"
        sw = fetch_agg.sweep("TenderDetail", getter=g, sleep=lambda s: None, log=lambda *a: None)
        self.assertTrue(sw["layout_suspects"])
        self.assertEqual(sw["cards"], [])
        sw = fetch_agg.sweep("BidAssist", getter=lambda u, t=40: (429, ""), sleep=lambda s: None, log=lambda *a: None)
        self.assertIn("429", sw["stopped"])

    def test_fetch_one_blocked_page_is_failure(self):
        src = dict(pid="p", url="http://x", cert=False, chrome=False)
        r = fetch_pages.fetch_one(src, 0, plain=lambda u, c: (200, "<html>Enter Captcha</html>"), chrome=lambda u, c: (200, "<html>Enter Captcha</html>"))
        self.assertEqual(r["text"], "")
        ok_html = "<html>" + "<p>Tender notice for NGOs health camp</p>" * 200 + "</html>"
        r = fetch_pages.fetch_one(src, 0, plain=lambda u, c: (200, ok_html), chrome=lambda u, c: (None, "x"))
        self.assertTrue(r["text"])
        self.assertEqual(r["how"], "plain")


if __name__ == "__main__":
    unittest.main(verbosity=1)
