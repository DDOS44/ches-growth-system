"""Round 4 tests (23 Nov 2026): GeM boilerplate vs who-may-bid, no-EMD duplicate merge, GET ON THE LIST scope."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tradar import eligibility, rules, render  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


class WhoMayBid(unittest.TestCase):
    def test_R4_mse_exemption_boilerplate_never_fires(self):
        s = "Under MSE category, only manufacturers for goods and Service Providers for Services are eligible for exemption from EMD."
        self.assertIsNone(eligibility.who_may_bid_hit(s))

    def test_R4_bidder_or_its_oem_never_fires(self):
        for s in ("The Bidder or its OEM {themselves or through re-seller(s)} should have supplied same or similar Category Products for 50% of bid quantity.",
                  "CERTIFICATES TO BE SUBMITTED BY THE BIDDER OR ITS OEM:- 1. ISO 9001:2015"):
            self.assertIsNone(eligibility.who_may_bid_hit(s))

    def test_R4_real_only_oem_still_fires(self):
        self.assertTrue(eligibility.who_may_bid_hit("Only OEMs may bid in this tender and traders are not allowed."))
        self.assertTrue(eligibility.who_may_bid_hit("Bids are restricted to manufacturers; dealers and traders not eligible."))

    def test_R4_iec_sbm_golden_not_obvious_no(self):
        t = open(os.path.join(FIX, "gem_iec_sbm_raebareli_bid.txt"), encoding="utf-8").read()
        el = eligibility.evaluate(t, title="Bids Are invited for Iec Work Under Sbm")
        self.assertNotEqual(el["status"], "FAIL")
        self.assertFalse([r for r in el["reasons"] if "bidders limited to" in r])


class NoEmdMerge(unittest.TestCase):
    BA = dict(source="BidAssist", kind="aggregator", closing="2026-11-25", authority="Centre For Catalyzing Change / Overview Centre For Catalyzing Change Tender ... More",
              title="Centre For Catalyzing Change - Rajasthan Tender | Description: Rfp - Design And Implementation Of A Community Radio Campaign On Gender Awareness And Prevention Of Gender-based Violence...",
              urls=["https://bidassist.com/rajasthan-tenders/centre-for-catalyzing-change/detail-77426518"])
    BOARD = dict(source="DevNetJobsIndia RFP & Assignments", kind="notice-board", closing="", authority="DevNetJobsIndia RFP & Assignments",
                 title="RFP - Design and Implementation of a Community Radio Campaign on Gender Aw...",
                 urls=["https://www.samsstc.com/rfp-tender/rfp-tender-description/rfp-design-and-implementation-of-a-community-radio-campaign-on-gender-awareness-and-prevention-of-genderbased-violence-centre-for-catalyzing-change-c3/1359"])

    def test_R4_community_radio_records_merge(self):
        self.assertTrue(rules.same_rfp_no_emd(self.BA, self.BOARD)[0])
        self.assertEqual(rules.find_duplicate(self.BOARD, {"k": self.BA}), "k")

    def test_R4_two_different_rfps_same_issuer_same_closing_stay_apart(self):
        other = dict(self.BOARD, title="RFP - Livelihoods and Care Economy: A Rapid Assessment of Livelihood Opportunities for Women...", closing="2026-11-25",
                     urls=[self.BOARD["urls"][0].replace("community-radio", "x")])
        self.assertFalse(rules.same_rfp_no_emd(self.BA, other)[0])
        video = dict(self.BA, source="TenderDetail", title=self.BA["title"].replace("Radio", "Video"))
        self.assertFalse(rules.same_rfp_no_emd(self.BA, video)[0])


class GetOnList(unittest.TestCase):
    def sc(self, t):
        return rules.empanelment_scope(dict(title=t))

    def test_R4_todays_five_calls(self):
        self.assertTrue(self.sc("Empanelment of training partners for skill development training in the construction sector"))
        for t in ("Empanelment of ultrasound clinics and diagnostic centers under NHM Jharkhand", "Empanelment of ultrasound clinics and diagnostic centers under NHM in Ramgarh, Jharkhand.",
                  "Tender for Empanelment Of Agencis For Advertisment Publication", "Request For Empanelment Of Vendor For Mess Management"):
            self.assertFalse(self.sc(t), t)

    def test_R4_ngo_named_or_service_stays(self):
        self.assertEqual(self.sc("Empanelment of NGOs for health camps"), "ngo")
        self.assertTrue(self.sc("Empanelment of agencies for IEC activities in Municipal Corporation Rohtak"))

    def test_R4_not_ches_section_exists_and_is_day_file_only(self):
        r = dict(prio="C", empanelment_not_ches=True, open_empanelment=False, what="x", closing="2026-12-07")
        sec, held = render.partition([r])
        self.assertEqual(len(sec["empanelment_other"]), 1)
        self.assertFalse(sec["get_on_list"])


if __name__ == "__main__":
    unittest.main()
