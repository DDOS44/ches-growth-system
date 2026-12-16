"""Round 5 tests (25 Nov 2026): saved agy grants, stale held files, board-lead notice read, old GeM layout, not-CHES-work service check."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tradar import config as C, gem, gemini, notice_doc, render, rules, send_held  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


@unittest.skipUnless(os.path.exists(gemini.GRANTS_FILE), "config/agy_grants.json is not shipped (it is the old Gemini backend's local permission file)")
class Grants(unittest.TestCase):
    def setUp(self):                                   # these tests cover the Gemini (agy) backend, which stays in the code for the history
        from tradar import config as _C
        self._backend, _C.LLM_BACKEND = _C.LLM_BACKEND, "gemini"
        self.addCleanup(setattr, _C, "LLM_BACKEND", self._backend)

    def test_R5_saved_grant_is_read_only_and_project_confined(self):
        g = gemini.saved_grants()
        self.assertTrue(g)
        proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for e in g:
            self.assertTrue(e.startswith("read_file(" + proj + "/data/"), e)

    def test_R5_agy_gets_settings_not_skip_permissions(self):
        seen = {}

        class P:
            returncode = 0

            def communicate(self, timeout=None):
                return "{}", ""

        def fake(cmd, **kw):
            seen["cmd"] = cmd
            return P()
        with mock.patch.object(gemini.subprocess, "Popen", fake):
            gemini._run_agy("x")
        self.assertIn("--settings", seen["cmd"])
        self.assertNotIn("--dangerously-skip-permissions", seen["cmd"])
        self.assertIn("read_file(", seen["cmd"][seen["cmd"].index("--settings") + 1])

    def test_R5_missing_grants_file_means_no_grants(self):
        self.assertEqual(gemini.saved_grants("/nonexistent/x.json"), [])


class SlashOem(unittest.TestCase):
    def test_R5_bidder_slash_oem_never_fires(self):
        """Real 25 Nov quotes (IEC hoarding bid 58700098): 'Bidder/OEM should ...' pairs the bidder with its OEM."""
        from tradar import eligibility
        for q in ("10- Bidder/OEM should have submitted MSME in same and similar category product 11- ASSURANCE FOR QUALITY CONTROL- Bidder/OEM should be ISO certified.",
                  "12- Bidder/OEM should have to submitted CA certified OEM annual turno ver certificate.", "14- Bidder/OEM should have to submit price breakup with brand name of each materials."):
            self.assertIsNone(eligibility.who_may_bid_hit(q), q)
        self.assertIsNone(eligibility.who_may_bid_hit("In case Primary product of only one OEM is left in contention for participation in RA on elimination of H-1."))
        self.assertTrue(eligibility.who_may_bid_hit("Only OEMs may bid in this tender and traders are not allowed."))


class StaleHeld(unittest.TestCase):
    def test_R5_send_held_refuses_a_stale_message(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "outbox"))
        json.dump(dict(msgs=["x"], keys=[], html="", attach=False, made="2026-11-23T18:00:00", stale="built before round 4"), open(os.path.join(d, "outbox", "held-2026-11-23.json"), "w"))
        with mock.patch.object(C, "DATA", d), mock.patch.object(send_held.run, "acquire_lock", lambda: True), mock.patch.object(send_held.run, "release_lock", lambda: None), \
                mock.patch.object(send_held.notify, "deliver", side_effect=AssertionError("must not send")):
            self.assertEqual(send_held.main(["--date", "2026-11-23"]), 3)
        shutil.rmtree(d)


class BoardNotice(unittest.TestCase):
    URL = "https://upsacs.demoquaeretech.in/assets/admin/tenderfile/Pub-GeM-Bidding-4983406 (Training ICTC).pdf"

    def test_R5_url_with_spaces_and_brackets_is_encoded(self):
        self.assertEqual(notice_doc.safe_url(self.URL), "https://upsacs.demoquaeretech.in/assets/admin/tenderfile/Pub-GeM-Bidding-4983406%20(Training%20ICTC).pdf")
        self.assertEqual(notice_doc.safe_url("https://x/a%20b.pdf"), "https://x/a%20b.pdf")

    def test_R5_board_lead_with_direct_pdf_link_ends_with_notice_read(self):
        src = os.path.join(FIX, "gem_firozabad_GEM-2026-B-8207998_bid.pdf")
        got = []

        def fake_dl(url, path, timeout=40):
            got.append(url)
            shutil.copy(src, path)
            return b"%PDF-"
        with mock.patch.object(notice_doc, "_download", fake_dl), mock.patch.object(notice_doc, "store_full", lambda *a, **k: ""):
            r = notice_doc.read_page_notice(self.URL, "t", getter=lambda u, t: (200, "%PDF-1.4 data"), )
        self.assertEqual(got[0], self.URL)
        self.assertTrue(r["full"])
        self.assertEqual(r["error"], "")
        self.assertIn("pdftotext", r["how"])

    def test_R5_own_notice_url_from_quote(self):
        L = dict(url="https://devnetjobsindia.org/rfp_assignments.aspx", quote="[https://devnetjobsindia.org/jobdescription.aspx?job_id=308676] 10 Dec 2026")
        self.assertEqual(rules.own_notice_url(L, "https://devnetjobsindia.org/rfp_assignments.aspx"), "https://devnetjobsindia.org/jobdescription.aspx?job_id=308676")
        self.assertEqual(rules.own_notice_url(dict(url="https://a/b", quote=""), "https://devnetjobsindia.org/rfp_assignments.aspx"), "https://a/b")


class OldGemLayout(unittest.TestCase):
    def test_R5_2023_upsacs_bid_fields_and_end_date(self):
        f = gem.parse_bid_fields(open(os.path.join(FIX, "gem_upsacs_ictc_2023_bid.txt"), encoding="utf-8").read())
        self.assertEqual(f["min_avg_turnover_rs"], 3000000.0)
        self.assertEqual(f["years_experience"], 3)
        self.assertEqual(f["emd_amount"], "60000")
        self.assertEqual(f["bid_end_iso"], "2023-07-26")
        self.assertEqual(f["bid_number"], "GEM/2023/B/3647208")


class NotChesWork(unittest.TestCase):
    def nc(self, t, **kw):
        return rules.not_ches_work(dict(title=t, **kw))

    def test_R5_real_24_nov_titles_are_not_ches_work(self):
        for t in ("National Thermal Power Corporation Limited - NTPC - MP Tender | Dgps And Drone Survey Of Ntpc Khargone.",
                  "Forest Department - Rajasthan Tender | Bid For Survey Geo Refrencing ,digital Mapping & Ground Marking Of Forest Boundary Pillars",
                  "Chhattisgarh State Renewable Energy Development Agency - CREDA - CG Tender | Category: Financial Audit Services",
                  "Chhattisgarh Road And Infrastructure Development Corporation Limited - CG Tender | Eoi For Testing Of Construction Materials",
                  "Tender for Proposal For Complete Building Consultancy Services / Health Assessment / Structure Audit Of The Existing Building"):
            self.assertTrue(self.nc(t), t)

    def test_R5_real_ches_type_c_leads_stay(self):
        for t in ("Tender for Skill Development Training Program For 30 Candidates At Cipet Hajipur",
                  "Government Of Jharkhand - Jharkhand Tender | Expression Of Interest For Mason Training Under Pmay-g: Drdb",
                  "Tender For Baseline Study For Krushi Sankalp Phase 2: Improved Livelihoods And Gender Integration Through Value Chain Initiatives",
                  "Request For Proposal (Rfp) For Procurement Of Training And Capacity Building Services"):
            self.assertEqual(self.nc(t), "", t)

    def test_R5_not_ches_work_section_is_day_file_only(self):
        sec, held = render.partition([dict(prio="C", not_ches_work="engineering / land survey", what="x", closing="2026-12-07")])
        self.assertEqual(len(sec["not_ches_work"]), 1)
        self.assertFalse(sec["C"])


if __name__ == "__main__":
    unittest.main()
