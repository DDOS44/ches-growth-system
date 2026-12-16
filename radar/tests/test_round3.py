"""Round 3 tests (23 Nov 2026): hung requests, sleeping Mac, no network, stage budgets, alert wording; GeM attachments; Bhadohi duplicate."""
import argparse
import datetime as dt
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tradar import config as C, fetch_agg, fetch_eproc, netguard, rules, run  # noqa: E402
from tradar import state as S  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def silent_server():
    """A local socket that ACCEPTS connections and never answers (the worst case: TCP up, server frozen)."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)
    conns = []

    def loop():
        while True:
            try:
                c, _ = srv.accept()
                conns.append(c)
            except OSError:
                return
    threading.Thread(target=loop, daemon=True).start()
    return srv, srv.getsockname()[1]


class HardLimits(unittest.TestCase):
    def test_R3_hung_aggregator_request_returns_inside_its_limit(self):
        srv, port = silent_server()
        try:
            t0 = time.time()
            st, body = fetch_agg.get(f"http://127.0.0.1:{port}/", timeout=3)
            took = time.time() - t0
        finally:
            srv.close()
        self.assertIsNone(st)
        self.assertLess(took, 3 + 5)                    # 23 Nov: requests ran ~900 s; the limit is real

    def test_R3_hung_eproc_page_returns_inside_its_limit_and_portal_survives(self):
        srv, port = silent_server()
        try:
            with mock.patch.object(C, "EPROC_REQUEST_TIMEOUT", 3):
                t0 = time.time()
                res = fetch_eproc.read_gepnic(dict(name="X", base=f"http://127.0.0.1:{port}"), pause=0)
                took = time.time() - t0
        finally:
            srv.close()
        self.assertLess(took, 3 + 5)
        self.assertTrue(res["partial"])
        self.assertIn("org list failed", res["errors"][0])

    def test_R3_request_that_outlives_its_limit_by_wall_clock_means_the_mac_slept(self):
        class Boom:
            @staticmethod
            def get(url, timeout=None, retries=1):
                raise TimeoutError("curl: (28) Operation timed out after 902238 milliseconds")
        clock = iter([1000.0, 1902.0])
        with mock.patch("scrapling.fetchers.Fetcher", Boom), mock.patch.object(fetch_agg.time, "time", lambda: next(clock)):
            st, why = fetch_agg.get("https://x.org/", timeout=45)
        self.assertEqual(st, fetch_agg.SLEPT)
        self.assertIn("the Mac slept", why)


class Gate(unittest.TestCase):
    def test_R3_darkwake_detected_from_pmset(self):
        self.assertFalse(netguard.awake("Current System Capabilities are: CPU Network \nCurrent Power State: 2"))
        self.assertTrue(netguard.awake("Current System Capabilities are: CPU Graphics Audio Network \nCurrent Power State: 4"))
        self.assertTrue(netguard.awake(""))                                  # unreadable: never blocks a run

    def test_R3_network_check(self):
        self.assertFalse(netguard.network_ok(resolver=lambda h, t: (None, "DNS timed out"))[0])
        self.assertFalse(netguard.network_ok(resolver=lambda h, t: ("1.2.3.4", ""), getter=lambda u, t: (None, "Timeout"))[0])
        self.assertTrue(netguard.network_ok(resolver=lambda h, t: ("1.2.3.4", ""), getter=lambda u, t: (200, "ok"))[0])

    def test_R3_no_network_exits_without_an_attempt_or_alert(self):
        d = tempfile.mkdtemp()
        for sub in ("runs", "backup", "outbox"):
            os.makedirs(os.path.join(d, sub))
        sf = os.path.join(d, "state.json")
        st = json.loads(json.dumps(S.EMPTY))
        st["seen_cards"] = {"x": {}}
        json.dump(st, open(sf, "w"))
        sent = []
        with mock.patch.object(C, "DATA", d), mock.patch.object(C, "STATE_FILE", sf), mock.patch.object(C, "LOCK_FILE", os.path.join(d, "lock")), \
                mock.patch.object(C, "FLAGS_FILE", os.path.join(d, "flags.json")), mock.patch.object(run, "pre_run_gate", lambda: "no network (DNS for x failed)"), \
                mock.patch.object(run.notify, "deliver", lambda *a, **k: sent.append(a)), mock.patch.object(run, "run", lambda *a, **k: self.fail("run must not start")):
            code = run.main(["--force"])
        self.assertEqual(code, 0)
        self.assertEqual(json.load(open(sf))["runs"], {})                    # no attempt counted
        self.assertEqual(sent, [])
        self.assertFalse(os.path.exists(os.path.join(d, "lock")))            # lock released
        self.assertEqual(run.pre_run_gate(awake=lambda: False, net=lambda: (True, "ok"))[:14], "Mac is asleep ")


class StageBudgets(unittest.TestCase):
    def test_R3_aggregator_stage_stops_on_its_wall_clock_budget_and_keeps_what_it_read(self):
        t = [0.0]

        def clock():
            t[0] += 400                                 # each check moves the wall clock 400 s (a slow network)
            return t[0]
        page = '<div class="tc tender-card"><a class="tc-title" href="/Indian-Tenders/TenderNotice/1/x">EOI for NGO health camps</a> Closes Dec 5, 2026</div>'
        res = fetch_agg.sweep("TenderDetail", getter=lambda u: (200, page), sleep=lambda s: None, log=lambda *a: None, budget_s=2000, clock=clock)
        self.assertIn("stage budget", res["stopped"])
        self.assertIn("keywords skipped", res["stopped"])
        self.assertEqual(len(res["cards"]), 1)

    def test_R3_sleeping_mac_stops_the_sweep(self):
        res = fetch_agg.sweep("BidAssist", getter=lambda u: (fetch_agg.SLEPT, "Timeout after 902 s wall clock"), sleep=lambda s: None, log=lambda *a: None)
        self.assertIn("the Mac slept", res["stopped"])
        self.assertEqual(res["requests"], 1)

    def test_R3_sleep_watch_sees_a_wall_clock_jump(self):
        w = netguard.SleepWatch(tick=10, gap=120)
        w.check(1000, 1012)
        self.assertFalse(w.slept)
        w.check(1000, 1000 + 10 + 900)
        self.assertTrue(w.slept)


class Alerts(unittest.TestCase):
    def test_R3_network_failure_wording_and_no_alert_until_last_attempt(self):
        tb = "curl: (28) Operation timed out after 902238 milliseconds"
        self.assertEqual(netguard.classify(tb), "network")
        self.assertEqual(netguard.classify("KeyError: 'title'", slept=True), "network")
        self.assertEqual(netguard.classify("KeyError: 'title'"), "crash")
        self.assertFalse(netguard.should_alert("network", 1, 4))
        self.assertTrue(netguard.should_alert("network", 4, 4))
        self.assertTrue(netguard.should_alert("crash", 1, 4))
        t = netguard.alert_text("network", 1, 4, tb, dt.datetime(2026, 11, 23, 7, 55))
        self.assertIn("no internet / sites timed out, will retry at 07:55", t)
        t = netguard.alert_text("crash", 1, 4, "KeyError: 'title'")
        self.assertIn("radar crashed: KeyError: 'title'", t)


class GeM(unittest.TestCase):
    """Real case: Nagar Nigam Firozabad, GEM/2026/B/8207998 (lead 58633688), bid PDF + buyer ATC saved in tests/fixtures (public tender documents)."""
    BID = os.path.join(FIX, "gem_firozabad_GEM-2026-B-8207998_bid.pdf")

    def bid_text(self):
        import subprocess
        return subprocess.run(["pdftotext", "-layout", self.BID, "-"], capture_output=True, text=True).stdout

    def test_R3_gem_bid_table_fields(self):
        from tradar import gem
        t = self.bid_text()
        self.assertTrue(gem.is_gem_bid(t))
        f = gem.parse_bid_fields(t)
        self.assertEqual(f["min_avg_turnover_rs"], 2000000.0)                # '20 Lakh (s)' in the table row
        self.assertEqual(f["years_experience"], 3)
        self.assertEqual(f["emd_required"], "No")
        self.assertEqual(f["epbg_required"], "No")
        self.assertEqual(f["bid_end"], "30-11-2026")
        self.assertIn("Firozabad", f["organisation"])
        self.assertIn("minimum average annual turnover of Rs 20 Lakh", gem.bid_table_text(f))

    def test_R3_gem_attachment_links_atc_first(self):
        from tradar import gem
        links = gem.attachment_links(self.BID)
        self.assertTrue(links[0].startswith("https://fulfilment.gem.gov.in/contract/slafds") and "atc_" in links[0])
        self.assertTrue(any("/biddoc/bid-10089759/1793110481.pdf" in u for u in links))
        self.assertEqual(len(links), len(set(links)))                        # 1793693937.pdf is linked twice in the PDF: read once
        self.assertFalse(any("gtc" in u or "bidsla" in u or "downloadOmppdfile" in u for u in links))

    def test_R3_firozabad_atc_makes_it_C(self):
        from tradar import eligibility, gem
        bid = self.bid_text()
        atc = open(os.path.join(FIX, "gem_firozabad_atc_ocr.txt"), encoding="utf-8").read()
        full = "=== GeM BID TABLE ===\n" + gem.bid_table_text(gem.parse_bid_fields(bid)) + "\n" + bid + "\n=== ATC ===\n" + atc
        el = eligibility.evaluate(full, title="Organising year-long awareness programmes under NCAP, Nagar Nigam Firozabad")
        labels = " | ".join(c["label"] for c in el["criteria"] if c["met"] is False)
        self.assertEqual(el["status"], "SHORT")                              # each-year 60 L vs 9.1 L: knock-out, NOT an obvious no (under 5x best year)
        self.assertIn("turnover Rs 60 lakh vs CHES lowest year in the window, FY2024-25 Rs 9.1 lakh", labels)
        self.assertIn("6.6x short", labels)                                  # not labelled a near-miss
        for need in ("GeM", "EPF", "ESIC", "coordinator in Firozabad"):
            self.assertIn(need, labels)
        self.assertNotIn("GST", labels)                                     # round 9: GST is a note, never an unmet criterion
        self.assertFalse(el["shoot"])
        L = dict(kind="aggregator", id="58633688", title="Organising year-long awareness programmes under NCAP in Firozabad", closing="2026-11-30", tier=1, g_fit=3,
                 g_type="service_rfp_eoi", notice_text="x", notice_how="pdftotext", elig=el, eligibility=el["status"], mode="Gem", tender_no="GEM/2026/B/8207998")
        rec = rules.grade(L, dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes", main_purpose="social"), dt.date(2026, 11, 23))
        self.assertEqual(rec["prio"], "C")                                   # was B 'worth a shot'
        self.assertTrue(any("below the 70% shoot-the-shot line" in r for r in rec["risks"]))

    def test_R3_identical_files_read_once(self):
        from tradar import notice_doc
        body = b"%PDF-1.4 fake"
        calls = []

        def getter(u, path):
            calls.append(u)
            open(path, "wb").write(body)
            return body[:5]
        with mock.patch.object(notice_doc, "_pdf_text", lambda f, d: ("Selection of NGO for awareness camps in Firozabad. " * 10, "pdftotext")):
            r = notice_doc.read_notice(["https://x/a.pdf", "https://x/b.pdf", "https://x/c.pdf"], None, getter=getter, link_lister=lambda p: "")
        self.assertEqual(len(calls), 3)
        self.assertEqual(r["full"].count("=== NEXT DOCUMENT ==="), 0)        # same sha256 three times = one document


class Audit3(unittest.TestCase):
    def test_R3_bhadohi_cross_aggregator_duplicate_merges(self):
        """Real pair: TenderDetail 58612166 and BidAssist 86b35645 (Nagar Panchayat Khamaria, Bhadohi, notice 388, EMD Rs 20,000, closes 24 Nov)."""
        td = dict(source="TenderDetail", id="58612166", closing="2026-11-24", emd="20000", authority="", location="bhadohi → Uttar Pradesh", state_hint="Uttar Pradesh",
                  title="...Training At The Ward And Municipal Body Level For Nagar Panchayat Khamaria, Bhadohi. (Financial Year 2026-27) Public Awareness And Outreach Activities For Nagar Panchayat Khamaria")
        td["description"] = td["title"]
        ba = dict(source="BidAssist", id="86b35645-efc5-4cd0-a71a-9f9a50bdfa8e", closing="2026-11-24", emd="₹ 20,000", authority="Nagar Panchayat", location="Overview Nagar Panchayat Tender", state_hint="Uttar Pradesh",
                  title="Nagar Panchayat - UP Tender | The work includes two components: 1. Training partner selection for door-to-door source segregation training at ward and body level for 3 months.",
                  description="The work includes two components: 1. Training partner selection for door-to-door source segregation training at ward and body level for 3 months. 2. Interpersonal communication (IPC) and mass media activities")
        self.assertIsNotNone(rules.find_duplicate(ba, {rules.lead_key(td): td}))
        self.assertIsNone(rules.find_duplicate(dict(ba, emd="₹ 25,000"), {rules.lead_key(td): td}))          # different EMD: not the same tender
        self.assertIsNone(rules.find_duplicate(dict(ba, source="TenderDetail"), {rules.lead_key(td): td}))   # same aggregator: strict rule stays

    def test_R3_link_prefers_the_leads_own_url(self):
        from tradar import render
        L = dict(url="https://ngobox.org/full_grant_announcement_Applications-Open-for-Erase-Indifference-Challenge-Erase-Indifference_13286",
                 urls=["https://ngobox.org/full_grant_announcement_Applications-Open-for-Erase-Indifference-Challenge-Erase-Indifference_13286",
                       "https://ngobox.org/full_rfp_eoi_Request-for-Proposal-(RFP)-for-Impact-Assessment-TITAN_19907"])
        self.assertIn("Erase-Indifference", render.link(L))
        from tradar import reread_boards
        self.assertIn("Erase-Indifference", reread_boards.best_url(L))

    def test_R3_titan_detail_page_is_not_a_watched_board(self):
        src = json.load(open(os.path.join(C.CONFIG, "sources.json")))
        for s in src:
            if not s.get("retired"):
                self.assertNotIn("full_rfp_eoi_", s["url"], s["pid"])           # a detail page is never a board

    def test_R3_pdf_link_is_read_as_a_document_not_stored_as_bytes(self):
        from tradar import notice_doc
        with mock.patch.object(notice_doc, "read_notice", lambda urls, lid=None, **k: dict(text="ICMR call text", full="ICMR call text", how="pdftotext", error="", path="")):
            r = notice_doc.read_page_notice("https://www.icmr.gov.in/icmrobject/uploads/Call/1790846907_call_fiw_2026.pdf", "x", getter=lambda u, t: (200, "%PDF-1.7 ..."))
        self.assertEqual(r["full"], "ICMR call text")

    def test_R3_upsacs_uses_the_valid_cert_mirror_with_checks_on(self):
        src = [s for s in json.load(open(os.path.join(C.CONFIG, "sources.json"))) if s["pid"].startswith("added-upsacs") and not s.get("retired")]
        self.assertEqual(len(src), 2)
        for s in src:
            self.assertIn("upsacs.demoquaeretech.in", s["url"])
            self.assertFalse(s.get("cert"))                                  # cert=false = verification ON


if __name__ == "__main__":
    unittest.main()
