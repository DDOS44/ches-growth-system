"""Golden tests G01-G30 from the 20 Nov clash report (context/tender-radar-clash-report-20nov.md section 5), built from real cases.
Each test name starts with its report id. A golden test is only changed on purpose, with a RULES.md line saying why."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tradar import config as C, money, rules  # noqa: E402


class Money(unittest.TestCase):
    def test_G20_turnover_parsing(self):
        self.assertEqual(money.rupees("Rs. 10 crore"), 1e8)
        self.assertEqual(money.rupees("₹10Cr"), 1e8)
        self.assertEqual(money.rupees("10 Crore+"), 1e8)
        self.assertEqual(money.rupees("Rs 10 million"), 1e7)
        self.assertEqual(money.parse("USD 1 million").kind, "foreign")
        self.assertIsNone(money.rupees("USD 1 million"))
        self.assertEqual(money.rupees("Rs. 10,00,00,000/-"), 1e8)

    def test_C01_percent_is_never_an_amount(self):
        self.assertEqual(money.parse("2% of estimated value").kind, "percent")
        self.assertIsNone(money.rupees("2 %"))


class Emd(unittest.TestCase):
    def test_G06_emd_boundary(self):
        self.assertFalse(rules.emd_blocks({"emd": "50,000"}))
        self.assertTrue(rules.emd_blocks({"emd": "50,001"}))
        self.assertFalse(rules.emd_blocks({"emd": "Rs. 50,000/-"}))
        self.assertIn("under Rs 50,000", rules.emd_assess({"emd": "50,000"})["tag"])
        with mock.patch.object(C, "EMD_MAX_RS", 25000):          # threshold read from config
            self.assertFalse(rules.emd_blocks({"emd": "₹ 22,000"}))
            self.assertTrue(rules.emd_blocks({"emd": "30,000"}))

    def test_G05_rbi_creche_small_emd_kept_and_tagged(self):
        a = rules.emd_assess({"emd": "₹ 22,000"})
        self.assertFalse(a["blocks"])
        self.assertEqual(a["tag"], "EMD Rs 22,000 (under Rs 50,000)")

    def test_G07_two_lakh_still_dropped(self):
        a = rules.emd_assess({"emd": "2 Lakhs"})
        self.assertTrue(a["blocks"])
        self.assertEqual(a["rupees"], 200000)

    def test_G08_percent_kept(self):
        a = rules.emd_assess({"emd": "2% of estimated value"})
        self.assertFalse(a["blocks"])
        self.assertEqual(a["kind"], "percent")
        self.assertIn("amount not stated", a["tag"])
        self.assertNotIn("Rs 2", a["tag"])

    def test_G09_msme_exemption_does_not_apply(self):
        a = rules.emd_assess({"emd": "Rs 5,00,000 (exempted for MSME)"})
        self.assertTrue(a["blocks"])                               # the operator 20 Nov: CHES is not an MSME
        self.assertEqual(a["exemption"], "msme")
        b = rules.emd_assess({"emd": "EMD 2 Lakh, Exemption allowed for registered NGOs"})
        self.assertFalse(b["blocks"])
        self.assertIn("exempt for NGOs", b["tag"])

    def test_G10_unknown_kept(self):
        for t in ("Ref. Documents", "Refer Document", ""):
            a = rules.emd_assess({"emd": t})
            self.assertFalse(a["blocks"], t)
            self.assertEqual(a["tag"], "EMD not stated", t)

    def test_G11_document_emd_tags_never_drops(self):
        a = rules.emd_assess({"emd": "Ref. Documents", "notice_text": "Bidders must deposit Earnest Money Rs 3,00,000 by demand draft."})
        self.assertFalse(a["blocks"])
        self.assertEqual(a["source"], "notice")
        self.assertIn("Rs 3 lakh (from notice)", a["tag"])


class Tier(unittest.TestCase):
    def test_G21_tier_city_hints(self):
        for loc, t in (("Gurugram", 1), ("Greater Noida West", 1), ("Noida", 1), ("Faridabad", 1), ("India", 0), ("Multi State", 0),
                       ("Gurugram, Haryana", 1), ("Kochi", 3), ("Srinagar", 2), ("Agartala Tripura", 3)):
            self.assertEqual(rules.stated_tier(loc), t, loc)

    def test_G22_tier_after_document(self):
        self.assertEqual(rules.stated_tier("India"), 0)
        notice = "The programme will be implemented in government schools of Gurugram. Applicants must have an office in Gurugram, Haryana."
        self.assertEqual(rules.tier_from_text(notice), 1)
        self.assertEqual(rules.tier_from_text("Head office: New Delhi. Work across Kerala, Kochi and Thiruvananthapuram districts."), 3)
        self.assertEqual(rules.tier_from_text("Contact us at our office."), 0)


ERASE = "Erase Indifference Challenge 2026: Global Awards of Up to €20,000 for NGOs and Social Impact Organisations [https://ngoportal.org/erase-indifference-challenge-2026-e20000-awards-for-ngos/]"
DEVNET = [  # data/runs/2026-11-19/pages/b05a0ecd_dbc295c.txt lines 601-614 (real)
    " Salesperson / Marketing Executive ", " BAIF Institute for Sustainable Livelihoods and Development ", " Location: Ujjain, Madhya Pradesh ",
    " Apply by: 20 Nov 2026 [https://devnetjobsindia.org/jobdescription.aspx?job_id=306975] ", " | ",
    " EOI - District-Level Implementing Agencies / Programme Organising Partners ", " Sustainable Resources for Nature Foundation ",
    " Location: Maharashtra, Odisha, Chhattisgarh, Bihar ", " Apply by: 23 Nov 2026 [https://devnetjobsindia.org/jobdescription.aspx?job_id=307072] ", " | ",
    " Mobilizers Skill Training ", " B K Welfare Foundation ", " Location: Delhi ", " Apply by: 09 Dec 2026 [https://devnetjobsindia.org/jobdescription.aspx?job_id=307017] "]


class Kinds(unittest.TestCase):
    def _page(self, lines, notice):
        from tradar import judge
        return judge.page_pass([dict(page_id="p1", name="NGO Portal", url="https://ngoportal.org/", lines=lines)], call=lambda p, k, log=print: [notice])

    def test_G03_erase_indifference_award(self):
        import datetime as dt
        from tradar import rules as R
        n = dict(page_id="p1", title=ERASE.split(" [")[0], deadline_shown="", date_iso="", url="", type="other", ngo_can_bid="yes", why="global award for NGOs",
                 quote="Erase Indifference Challenge 2026: Global Awards of Up to €20,000 for NGOs")
        kept, dropped, q, judged = self._page([" " + ERASE + " "], n)
        self.assertEqual((len(kept), len(dropped)), (1, 0))                     # survives the call-word test as an award
        self.assertEqual(kept[0]["type"], "award")
        self.assertTrue(kept[0]["url"].startswith("https://ngoportal.org/erase"))
        L = R.make_page_lead(dict(pid="ngop", name="NGO Portal", url="https://ngoportal.org/", region=""), kept[0], dt.date(2026, 11, 20))
        self.assertTrue(R.open_and_dated(dict(L, kind="aggregator"), dt.date(2026, 11, 20)))   # undated award allowed
        rec = R.grade_page(L, dt.date(2026, 11, 20))
        self.assertEqual(rec["prio"], "AW")
        self.assertEqual(rec["award_status"], "unknown_needs_proof")       # proof bank empty today
        self.assertIn("needs proof", rec["award_tag"])

    def test_G04_award_result_announcement_dropped(self):
        from tradar import kinds
        line = " Winners of Erase Indifference Challenge 2025 announced: meet the NGOs who won [https://ngoportal.org/winners-2025/] "
        n = dict(page_id="p1", title="Winners of Erase Indifference Challenge 2025 announced", type="award", ngo_can_bid="yes", why="w",
                 quote="Winners of Erase Indifference Challenge 2025 announced: meet the NGOs who won", url="", date_iso="", deadline_shown="")
        kept, dropped, q, judged = self._page([line], n)
        self.assertTrue(len(dropped) == 1 or kinds.is_bad_type(kept[0]["type"]))   # result: never an award call

    def test_G12_G13_devnet_url_and_date_from_own_block(self):
        from tradar import judge
        x = dict(title="EOI - District-Level Implementing Agencies / Programme Organising Partners", url="https://devnetjobsindia.org/jobdescription.aspx?job_id=307017",
                 date_iso="2026-12-09", deadline_shown="09 Dec 2026")
        judge.realign(x, DEVNET)
        self.assertEqual(x["url"], "https://devnetjobsindia.org/jobdescription.aspx?job_id=307072")
        self.assertEqual(x["date_iso"], "2026-11-23")

    def test_G12_devnet_job_ad_classified(self):
        from tradar import run
        job = dict(title="Mobilizers Skill Training", url="https://devnetjobsindia.org/jobdescription.aspx?job_id=307017")
        eoi = dict(title="EOI - District-Level Implementing Agencies", url="https://devnetjobsindia.org/jobdescription.aspx?job_id=307072")
        jd = "Key Responsibilities: mobilise youth. Qualifications required: graduate. Salary: Rs 15,000 per month."
        self.assertTrue(run.is_job_ad(job, reader=lambda u: jd))
        self.assertFalse(run.is_job_ad(eoi, reader=lambda u: "Expression of interest from NGOs to act as district implementing agencies. Submit proposal by 23 Nov."))
        self.assertFalse(run.is_job_ad(eoi, reader=lambda u: ""))         # failed read never drops


FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


class Eligibility(unittest.TestCase):
    """Real case: vivo School 360 RFP (NGOBOX 19926 -> csrbox.org/media/vivo---RFP-School-360.docx, read 20 Nov 2026)."""

    def vivo(self):
        return open(os.path.join(FIX, "vivo_rfp_school360.txt"), encoding="utf-8").read()

    def test_G01_vivo_turnover_fail(self):
        import datetime as dt
        from tradar import eligibility as E
        el = E.evaluate(self.vivo())
        self.assertEqual(el["status"], "FAIL")
        self.assertIn("Rs 10 crore", el["reasons"][0])
        self.assertIn("5x or more of CHES's best audited year (FY2025-26 Rs 63.0 lakh)", el["reasons"][0])   # round 2: obvious no = 5x best year
        self.assertIn("Organization should have a turnover of at least INR 10 Crores in the last FY", el["quotes"][0])   # quoted word for word
        nf = E.notice_facts(self.vivo(), "2026-12-01")
        self.assertEqual(nf["query_deadline"], "2026-11-26")
        self.assertEqual(rules.tier_from_text(self.vivo()), 1)                  # Gurugram, Haryana
        L = dict(kind="notice-board", title="RFP - Implementation partnership for a CSR School Development project", closing="2026-12-01", eligibility="FAIL", elig=el,
                 query_deadline=nf["query_deadline"], g_type="service_rfp_eoi", tier=1, url="u", urls=["u"])
        rec = rules.grade_page(L, dt.date(2026, 11, 20))
        self.assertEqual(rec["prio"], "FAIL")                                   # recorded and shown, not dropped, not A/B/C

    def test_G02_vivo_listing_only_unknown(self):
        from tradar import eligibility as E
        self.assertEqual(E.evaluate("")["status"], "not_evaluated")             # document not read: never FAIL from listing words
        self.assertIn(E.evaluate("RFP - Implementation partnership for a CSR School Development project through Employee Volunteering. Apply on the portal.")["status"], ("UNKNOWN", "not_evaluated"))

    def test_G14_us_only_grant_country_fail(self):
        from tradar import eligibility as E
        t = ("The Box Impact Fund supports community organisations. Eligibility: the fund is open only to organisations based in the United States that hold "
             "501(c)(3) status. Applications close on 15 January 2027 and must be submitted online through the portal.")
        el = E.evaluate(t)
        self.assertEqual(el["status"], "FAIL")
        self.assertIn("India", el["reasons"][0])
        india = "This grant is open to organisations based in the United States, India and Kenya. Applicants must submit a two-page proposal by email to the fund team."
        self.assertNotEqual(E.evaluate(india)["status"], "FAIL")

    def test_turnover_average_clause_uses_three_year_average(self):
        from tradar import eligibility as E
        el = E.evaluate("Bidders must have an average annual turnover of Rs 50 lakh in the last three years. Proposals are to be submitted by email to the department.")
        self.assertEqual(el["status"], "SHORT")                      # round 2 flip (the operator): 50 L vs 42.05 L average = near-miss, SHOOT THE SHOT, not FAIL
        self.assertIn("three-year average Rs 42.03 lakh", el["reasons"][0])
        self.assertIn("knock-out clause", el["reasons"][0])
        self.assertTrue(el["shoot"])

    def test_turnover_each_year_clause_is_a_gap_on_lowest_year(self):
        from tradar import eligibility as E
        el = E.evaluate("Applicant should have a minimum turnover of Rs 10 lakh in each of the last three financial years. The care and support centre must open in the district.")
        self.assertNotEqual(el["status"], "PASS")                    # never a silent pass (Bihar/UP/Haryana CSC case)
        self.assertNotEqual(el["status"], "FAIL")
        self.assertIn("FY2024-25 Rs 9.1 lakh below Rs 10 lakh (knock-out clause)", el["gaps"][0])
        self.assertTrue(el["shoot"])                                 # round 2 (the operator): 10 L each year vs 9.1 L = shoot the shot

    def test_turnover_each_year_met(self):
        from tradar import eligibility as E
        el = E.evaluate("Applicant should have a minimum turnover of Rs 5 lakh in each of the last three financial years. Proposals go to the state society office.")
        self.assertEqual(el["status"], "PASS")

    def test_bidder_class_psdm_empanelled_only(self):
        """Real case 20 Nov: PSDM Amritsar traditional skill training (TenderDetail 58561114), sent as B."""
        from tradar import eligibility as E
        el = E.evaluate(open(os.path.join(FIX, "psdm_amritsar_empanelled_only.txt"), encoding="utf-8").read())
        self.assertEqual(el["status"], "SHORT")                      # round 2 flip (the operator): empanelment CHES lacks = TAG, shown if scope fits, never NOT ELIGIBLE
        self.assertIn("PSDM", el["empanelment_required"])
        c = next(c for c in el["criteria"] if c["kind"] == "empanelment")
        self.assertIn("requires empanelment with PSDM (CHES not on file)", c["label"])
        self.assertIn("Only training partners empanelled with PSDM on the date of floating of the EOI are eligible", c["quote"])

    def test_bidder_class_esic_hospital_empanelment(self):
        """Real case 20 Nov: ESIC Punjab and Chandigarh super-speciality empanelment (TenderDetail 58607507), sent as B."""
        from tradar import eligibility as E
        el = E.evaluate(open(os.path.join(FIX, "esic_punjab_hospital_empanelment.txt"), encoding="utf-8").read())
        self.assertNotEqual(el["status"], "FAIL")                    # round 2 flip (the operator 'we do other shit too'): C with a tag, not NOT ELIGIBLE
        self.assertTrue(el["facility_only"])
        c = next(c for c in el["criteria"] if c["kind"] == "facility")
        self.assertIn("needs a hospital / diagnostic facility; CHES runs camps", c["label"])
        self.assertIn("Empanelment of Hospitals Diagnostic Centres and Blood Banks", c["quote"])

    def test_bidder_class_not_triggered_when_ngos_named_or_body_held(self):
        from tradar import eligibility as E
        t = "Selection of NGO for running a dispensary and health camps; NGOs, trusts and societies may apply. Empanelment of hospitals is not part of this call. "
        self.assertNotEqual(E.evaluate(t * 2)["status"], "FAIL")
        def m(x):
            x["empanelments"]["value"] = ["PSDM"]
        import json, tempfile
        from tradar import facts
        d = json.load(open(facts.FACTS_FILE)); m(d["facts"])
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); json.dump(d, f); f.close(); facts.reset()
        try:
            el = E.evaluate(open(os.path.join(FIX, "psdm_amritsar_empanelled_only.txt"), encoding="utf-8").read(), path=f.name)
            self.assertNotEqual(el["status"], "FAIL")                   # once CHES holds the PSDM empanelment, the call is open to it
        finally:
            facts.reset()

    def test_G10_gst_is_a_note_never_a_gap_or_a_fail(self):
        from tradar import eligibility as E
        t = "Bidders must have a valid GST registration and PAN. Bidders should have experience of health camps in Haryana. Submit proposals by email to the department."
        el = E.evaluate(t)
        self.assertNotEqual(el["status"], "FAIL")
        self.assertNotIn("GST", el["gaps"])                              # round 9 (the operator): GST alone is a note
        self.assertIn("Asks for GST; CHES applies under 12A, confirm with the issuer.", el["notes"])

    def test_G27_critic_cannot_override_fail(self):
        from tradar import eligibility as E
        el = E.evaluate(self.vivo())
        L = dict(kind="aggregator", title="vivo RFP", closing="2026-12-01", eligibility="FAIL", elig=el, tier=1, g_fit=3, url="u", urls=["u"])
        rec = rules.grade(L, dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes", main_purpose="social",
                                  strongest_objection="o", verdict_reason="great fit"), None)
        self.assertEqual(rec["prio"], "FAIL")
        self.assertIn("Rs 10 crore", rec["fail_reason"])

    def test_soft_turnover_wording_never_fails(self):
        from tradar import eligibility as E
        t = "Organisations with an annual turnover above INR 5 crore will be given additional weightage marks in the technical evaluation of proposals."
        self.assertNotEqual(E.evaluate(t)["status"], "FAIL")


class Sources(unittest.TestCase):
    def test_eproc_sources_are_twice_weekly(self):
        """the operator 20 Nov: every GePNIC / CPPP source runs twice a week. Fails the day an e-proc source lands as weekly or daily."""
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        hosts = ("nicgep", "etender", "eproc", "eprocure.gov.in", "tenders.gov.in", "govtprocurement")
        for f in ("sources.json", "eproc.json"):
            p = os.path.join(root, "config", f)
            if not os.path.exists(p):
                continue
            for x in json.load(open(p)):
                if any(h in x.get("url", "") for h in hosts) or x.get("kind") == "eproc":
                    self.assertEqual(x.get("cadence"), "twice_weekly", x.get("name"))


    def test_G15_no_paid_sources(self):
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        h = json.load(open(os.path.join(root, "config", "handlist.json")))
        names = [e["name"] for g in ("captcha", "not_loaded", "other") for e in h.get(g, [])]
        self.assertNotIn("FundsforNGOs", names)
        self.assertNotIn("TendersOnTime", names)                 # its own site sells subscription plans (checked 20 Nov)
        self.assertEqual(h["count"], len(names))
        src = json.load(open(os.path.join(root, "config", "sources.json")))
        self.assertFalse(any("fundsforngos.org" in x["url"] or "tendersontime.com" in x["url"] for x in src))

    def test_csrbox_plain_not_chrome(self):
        """20 Nov: CSRBOX failed 2 runs (Chrome child timed out under load). index.php is read by plain HTTP; the redirect-shell root is retired."""
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = {x["pid"]: x for x in json.load(open(os.path.join(root, "config", "sources.json")))}
        self.assertFalse(src["cc8de8b6_d9ba7e9"]["chrome"])
        self.assertTrue(src["cc8de8b6"].get("retired"))

    def test_G23_cadence_catch_up(self):
        import datetime as dt
        from tradar import run
        tue = dt.date(2026, 11, 24)
        tw = dict(cadence="twice_weekly")
        self.assertTrue(run.is_due(tw, "2026-11-20", tue))         # 4 days -> due
        self.assertFalse(run.is_due(tw, "2026-11-22", tue))        # 2 days -> not due
        self.assertTrue(run.is_due(dict(cadence="weekly"), "2026-11-17", tue))   # Monday missed: due Tuesday (7 days)
        self.assertTrue(run.is_due(dict(cadence="weekly"), "2026-11-11", dt.date(2026, 11, 19)))   # 8 days, a Thursday
        self.assertTrue(run.is_due(dict(cadence="daily"), None, tue))            # never read -> due
        self.assertFalse(run.is_due(dict(cadence="daily", retired=True), None, tue))

    def test_G28_usacs_suspended_is_dead(self):
        from tradar import fetch_pages, health
        body = '<html><head><meta http-equiv="refresh" content="0;url=/cgi-sys/suspendedpage.cgi"></head><body>Account Suspended</body></html>'
        self.assertTrue(health.looks_dead(body))
        r = fetch_pages.fetch_one(dict(pid="cf85f9bd", url="https://www.usacs.org.in/tenders.html"), 0, plain=lambda u, c: (200, body), chrome=lambda u, c: (200, body))
        self.assertTrue(r["error"].startswith("DEAD"))
        self.assertFalse(health.looks_dead("Tenders invited from NGOs for HIV awareness. Last date 30 Nov 2026."))


class Message(unittest.TestCase):
    def test_G25_message_caps(self):
        import datetime as dt
        from tradar import render
        def L(i, prio, **kw):
            d = dict(what=f"Lead {prio}{i} " + "health camps for NGOs in Haryana schools " * 3, authority="Dept of Health Haryana", location="Ambala → Haryana",
                     closing="2026-12-10", prio=prio, ngo="allowed", fit="fits CHES record " * 6, risks=["check this " * 10], requirements=["turnover 50 lakh " * 3],
                     url=f"https://x.example/{prio}{i}", urls=[f"https://x.example/{prio}{i}"], value_text="Rs 5 Lakh", emd_tag="EMD Rs 20,000 (under Rs 50,000)")
            d.update(kw)
            return d
        x = dict(date=dt.date(2026, 11, 20), now=dt.datetime(2026, 11, 20, 7, 30), summary=["TenderDetail 2100 cards (+300 new)", "BidAssist 680 cards (+90 new)", "sites 160/171 ok"],
                 problems=["a problem " * 15] * 3, A=[L(i, "A") for i in range(6)], B=[L(i, "B") for i in range(6)], C=[L(i, "C") for i in range(8)], foreign=[],
                 awards=[L(i, "AW", award_tag="needs proof: a CHES project after December 2023") for i in range(3)],
                 not_eligible=[L(i, "FAIL", fail_reason="needs turnover Rs 10 crore; CHES Rs 63.0 lakh", query_deadline="2026-11-26") for i in range(5)],
                 closing=[], outside_n=4, pending="", hand_doc_url="https://docs.google.com/x", hand_n=36, updates=[], late=[], outside=[])
        msgs = render.build_messages(x)
        self.assertLessEqual(len(msgs), 3)
        self.assertTrue(all(len(m) <= C.MSG_PART_CHARS for m in msgs))
        self.assertIn("More in the day file", msgs[-1])
        self.assertIn("READY ON PAPER (A) 6", msgs[0])


class Dedupe(unittest.TestCase):
    """Real case, 20 Nov funnel: two different empanelments from one issuer, same closing date, 50% shared words. They must NOT merge."""

    def test_distinct_empanelments_do_not_merge(self):
        a = dict(title="Tender for Empanelment Of Sports Nutrition And Wellness Partners For A Period Of Two Years", closing="2026-11-28")
        a["description"] = a["title"]
        b = dict(title="Tender for Empanelment Of Sports Physiotherapy And Rehabilitation Partners For A Period Of Two Years", closing="2026-11-28")
        b["description"] = b["title"]
        self.assertIsNone(rules.find_duplicate(b, {rules.lead_key(a): a}))

    def test_true_duplicate_still_merges(self):
        a = dict(title="Tender for Selection Of Ngo For Running A Creche/ Day Care Centre At Reserve Bank Of India, Jammu", closing="2026-12-11")
        a["description"] = a["title"]
        b = dict(title="Selection Of Ngo For Running A Creche Day Care Centre At Reserve Bank Of India Jammu", closing="2026-12-11")
        b["description"] = b["title"]
        self.assertIsNotNone(rules.find_duplicate(b, {rules.lead_key(a): a}))


class Legacy(unittest.TestCase):
    def test_G26_boilerplate_still_c(self):
        jk = ("Tender For Implementing The National Aids Control Programme (Nacp) In Jammu Kashmir And Ladakh Who Has Received Funds From Government Of India "
              "Towards The Cost Of National Aids Control Programme & Blood Transfusion Services And Intends To Apply A...")
        L = dict(kind="aggregator", id="1", title=jk, description=jk, closing="2026-12-05", tier=1, g_fit=3, url="u", urls=["u"], notice_text="")
        v = dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes", main_purpose="social", strongest_objection="o", verdict_reason="v")
        import datetime as dt
        self.assertEqual(rules.grade(L, v, dt.date(2026, 11, 20))["prio"], "C")

    def test_G29_corrigendum_closing_update(self):
        import datetime as dt
        rec = dict(closing="2026-11-25")
        self.assertEqual(rules.apply_closing_update(rec, "2026-12-02", dt.date(2026, 11, 20)), "2026-11-25")
        self.assertEqual(rec["closing"], "2026-12-02")
        self.assertIsNone(rules.apply_closing_update(rec, "2026-11-10", dt.date(2026, 11, 20)))   # a past date never moves a lead back

    def test_G30_old_state_loads_and_grades(self):
        import datetime as dt, json, tempfile
        from tradar import state as S, render
        src = os.path.join(FIX, "state_2026-11-19_slice.json")       # slice of the real 19 Nov state, records without any 20 Nov field
        d = tempfile.mkdtemp()
        dst = os.path.join(d, "state.json")
        open(dst, "w").write(open(src).read())
        with mock.patch.object(C, "STATE_FILE", dst):
            st = S.load()
        for k in ("removed", "dropped", "eproc", "restore_alerts"):
            self.assertIn(k, st)                                       # back-filled from EMPTY
        for k, r in st["leads"].items():
            self.assertIsNone(r.get("eligibility"))                    # not evaluated: no effect on grade
            if r.get("kind") == "aggregator" and r.get("closing"):
                rec = rules.grade(dict(r, notice_text=r.get("notice_text") or ""), r.get("critic"), dt.date(2026, 11, 20))
                self.assertIn(rec["prio"] if rec else None, ("A", "B", "C", None))
        sec, held = render.partition([dict(r, late=False, foreign=False) for r in st["leads"].values() if r.get("prio") in ("A", "B", "C")])
        self.assertEqual(held, [])


class Facts(unittest.TestCase):
    def _tmp(self, mutate):
        import json, tempfile
        from tradar import facts
        d = json.load(open(facts.FACTS_FILE))
        mutate(d["facts"])
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(d, f)
        f.close()
        facts.reset()
        return f.name

    def test_G18_fact_change_propagates(self):
        from tradar import facts, judge
        def m(x):
            x["turnover_fy2025_26"]["value"] = 7000000
            x["turnover_three_year_average"]["value"] = (5400000 + 910000 + 7000000) // 3
        p = self._tmp(m)
        try:
            for name, b in judge.build_briefs(p).items():
                self.assertIn("FY2025-26 Rs 70.0 lakh", b, name)
                self.assertNotIn("Rs 63.0 lakh", b, name)
            self.assertEqual(facts.latest_turnover(p), (7000000, "FY2025-26"))
        finally:
            facts.reset()

    def test_G18_one_fact_reaches_prompt_gaplist_doc_and_footer(self):
        from tradar import facts, judge, raghav_doc, render
        def m(x):
            x["turnover_fy2024_25"]["value"] = 1200000
            x["turnover_three_year_average"]["value"] = (5400000 + 1200000 + 6300000) // 3
            x["gst"]["value"] = "GSTIN-TEST"                          # GST now held: must leave every 'does not hold' list
        p = self._tmp(m)
        try:
            b = judge.build_briefs(p)
            self.assertIn("FY2024-25 Rs 12.0 lakh", b["first"])
            self.assertNotIn("GST, a turnover", b["critic"])             # critic gap list
            self.assertIn("FY2024-25 Rs 12.0 lakh", raghav_doc.facts_bullets(p)[0])
            self.assertNotIn("GST", raghav_doc.facts_bullets(p)[1])
            self.assertNotIn("GST", render.facts_footer(p))
            self.assertNotIn("GST", render.facts_footer())               # round 9: GST is no longer a "does not hold" item; CHES applies under 12A
        finally:
            facts.reset()

    def test_G19_fact_without_source_rejected(self):
        from tradar import facts
        p = self._tmp(lambda x: x["pan"].pop("source_doc"))
        with self.assertRaises(facts.FactError):
            facts.load(p)
        p2 = self._tmp(lambda x: x["turnover_three_year_average"].update(value=4203334))
        with self.assertRaises(facts.FactError):
            facts.load(p2)
        p3 = self._tmp(lambda x: x.update(turnover_two_year_average=dict(value=5850000, source_doc="x", source_page_or_line="x", verified_on="x", verified_by="x")))
        with self.assertRaises(facts.FactError):                    # the operator 20 Nov: the two-year average must never exist again
            facts.load(p3)
        facts.reset()
        self.assertEqual(facts.get("turnover_fy2024_25"), 910000)
        self.assertEqual(facts.get("turnover_three_year_average"), 4203333)
        self.assertFalse(any("58.5" in v or "not held" in v for _, v in facts.turnover_lines()))

    def test_G18_no_literal_facts_outside_facts_file(self):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tradar")
        from tradar import facts
        banned = [str(facts.get(k)) for k in ("registration_no", "pan", "turnover_fy2023_24", "turnover_fy2024_25", "turnover_fy2025_26", "turnover_three_year_average")]
        banned += [str(facts.get("csr1")), str(facts.get("darpan_id"))]
        for f in os.listdir(root):
            if f.endswith(".py"):
                src = open(os.path.join(root, f), encoding="utf-8").read()
                for b in banned:
                    self.assertNotIn(b, src, f"{f} hard-codes the CHES fact '{b}': read it from tradar/facts.py")


if __name__ == "__main__":
    unittest.main()
