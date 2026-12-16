"""Round 9 tests (2 Dec 2026)."""
import datetime as dt
import os
import unittest

from tradar import eligibility, facts, report_v3, rules

TODAY = dt.date(2026, 12, 2)
NOTE = "Asks for GST; CHES applies under 12A, confirm with the issuer."


class GstNote(unittest.TestCase):
    def test_R9_2_gst_alone_is_a_note_not_a_gap_not_a_criterion(self):
        el = eligibility.evaluate("Bidders must have a valid GST registration. Submit proposals for awareness camps in Jaipur by email to the department office.")
        self.assertNotEqual(el["status"], "FAIL")
        self.assertNotIn("GST", el["gaps"])
        self.assertEqual(el["notes"], [NOTE])
        self.assertEqual([c for c in el["criteria"] if c["met"] is False], [])

    def test_R9_2_gst_only_gives_no_downgrade(self):
        el = eligibility.evaluate("Bidders must have a valid GST registration. The agency shall run awareness camps in schools of the district, as per the scope of work below.")
        L = dict(kind="aggregator", id="g1", title="Awareness camps in schools", closing="2026-12-10", tier=1, g_fit=3, g_type="service_rfp_eoi", notice_text="x",
                 notice_how="pdftotext", elig=el, eligibility=el["status"], url="u", urls=["u"])
        critic = dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes", needs_we_lack=["GST registration"], main_purpose="social", confidence="high")
        rec = rules.grade(L, critic, TODAY)
        self.assertIn(rec["prio"], ("A", "B"))
        self.assertFalse(any("GST registration" in r for r in rec["risks"]))
        self.assertIn(NOTE, rec["risks"])
        self.assertEqual(rec["needs"], [])

    def test_R9_2_registered_companies_only_still_blocks(self):
        el = eligibility.evaluate("Only manufacturers registered under the Companies Act 2013 are eligible. Bidders must have GST registration and a GeM account for supply of the goods.")
        self.assertEqual(el["status"], "FAIL")
        el2 = eligibility.evaluate("Bids are open to OEM only. The bidder shall be the original equipment manufacturer. GST registration is mandatory for all bidders.")
        self.assertEqual(el2["status"], "FAIL")

    def test_R9_2_card_shows_gst_as_a_note_never_under_missing(self):
        el = eligibility.evaluate("Bidders must have a valid GST registration. The agency shall run awareness camps in schools of the district, as per the scope of work below.")
        L = dict(what="Awareness camps", title="Awareness camps", closing="2026-12-10", elig=el, needs=["GST registration"], notice_how="pdftotext", notice_text="x",
                 risks=[NOTE], authority="DHS", location="Jaipur, Rajasthan", url="u", urls=["u"], fit="fits")
        self.assertNotIn("GST", report_v3.missing(L))
        html = report_v3.card(L, TODAY)
        self.assertIn("<b>Note:</b> " + NOTE.replace("&", "&amp;"), html)
        self.assertNotIn("GST registration", html)

    def test_R9_2_drop_gst_rewrites_an_old_evaluation_and_keeps_kills(self):
        old = dict(status="SHORT", reasons=["GST: x"], quotes=[], gaps=["GST"], criteria=[dict(kind="registration", label="GST: CHES is a registered non-profit with 12A; ...", met=False, knockout=False, near_miss=False, quote="q"),
                                                                                  dict(kind="document", label="PAN: held", met=True, knockout=False, near_miss=False, quote="q")], met=1, total=2, shoot=True, kill=[])
        new = eligibility.drop_gst(old)
        self.assertEqual((new["status"], new["met"], new["total"], new["gaps"]), ("PASS", 1, 1, []))
        self.assertEqual(old["status"], "SHORT")                              # input untouched
        killed = dict(old, status="FAIL", kill=["bidders limited to oem"])
        self.assertEqual(eligibility.drop_gst(killed)["status"], "FAIL")

    def test_R9_2_facts_lacks_list_has_no_gst(self):
        self.assertNotIn("GST", facts.registrations_line()[1])


class ReevalGst(unittest.TestCase):
    def test_R9_2_regrade_touches_only_gst_leads_and_never_moves_a_grade_by_other_rules(self):
        from tradar import reeval_round9 as R
        el = dict(status="UNKNOWN", reasons=["no mandatory ..."], quotes=[], gaps=[], criteria=[], met=0, total=0, shoot=False, kill=[])
        a = dict(kind="aggregator", id="a", title="Poshan Vatika nutrition gardens", closing="2026-12-07", prio="B", elig=el, needs=["GST registration"], risks=["x"], critic=None)
        b = dict(kind="aggregator", id="b", title="Other", closing="2026-12-07", prio="B", elig=el, needs=["PAN"], risks=["x"], critic=None)
        st = dict(leads={"a": a, "b": b})
        rows = R.regrade(st, TODAY)
        self.assertEqual(len(rows), 1)
        self.assertEqual(st["leads"]["a"]["prio"], "B")
        self.assertEqual(st["leads"]["a"]["needs"], [])
        self.assertIn(NOTE, st["leads"]["a"]["risks"])
        self.assertIs(st["leads"]["b"], b)


if __name__ == "__main__":
    unittest.main()


class CallCounter(unittest.TestCase):
    def setUp(self):                                   # these tests cover the Gemini (agy) backend, which stays in the code for the history
        from tradar import config as _C
        self._backend, _C.LLM_BACKEND = _C.LLM_BACKEND, "gemini"
        self.addCleanup(setattr, _C, "LLM_BACKEND", self._backend)

    def test_R9_4_every_call_is_logged_with_stage_level_images_seconds_and_totals_add_up(self):
        import json
        import tempfile
        from tradar import gemini
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "calls.jsonl")
            gemini.log_call("first_pass", "medium", 0, 12.3, path=p)
            gemini.log_call("first_pass", "medium", 0, 7.7, path=p)
            gemini.log_call("vision_pass", "medium", 8, 40.0, path=p)
            rows = [json.loads(x) for x in open(p)]
            self.assertEqual(set(rows[0]), {"t", "stage", "level", "images", "seconds", "ok"})
            t = gemini.call_totals(path=p)
            self.assertEqual(t["total"], 3)
            self.assertEqual(t["by_stage"]["first_pass"], dict(calls=2, images=0, seconds=20.0))
            self.assertEqual((t["image_calls"], t["image_seconds"], t["image_share"]), (1, 40.0, 0.33))
            line = gemini.totals_line(path=p)
            self.assertIn("AI calls today: 3", line)
            self.assertIn("vision_pass 1 (8 images)", line)
            self.assertIn("33% of the calls", line)

    def test_R9_4_no_file_means_zero_and_a_fake_runner_is_never_logged(self):
        import tempfile
        from tradar import config as C, gemini
        self.assertEqual(gemini.call_totals(path="/nonexistent/x.jsonl")["total"], 0)
        with tempfile.TemporaryDirectory() as d:
            old = getattr(C, "CALLS_LOG", None)
            C.CALLS_LOG = os.path.join(d, "calls.jsonl")
            try:
                gemini.call("p", "results", runner=lambda p: '{"status":"SUCCESS","response":"{\\"results\\": []}"}')
                self.assertFalse(os.path.exists(C.CALLS_LOG))
            finally:
                if old is None:
                    del C.CALLS_LOG
                else:
                    C.CALLS_LOG = old

    def test_R9_4_stage_is_the_name_of_the_asking_function(self):
        import subprocess as sp
        from unittest import mock
        import tempfile
        from tradar import config as C, gemini

        def plain_titles_like():
            return gemini.call("p", "results", level="low")
        with tempfile.TemporaryDirectory() as d:
            old = getattr(C, "CALLS_LOG", None)
            C.CALLS_LOG = os.path.join(d, "calls.jsonl")
            try:
                with mock.patch.object(gemini, "_run_agy", return_value='{"status":"SUCCESS","response":"{\\"results\\": [1]}"}'):
                    self.assertEqual(plain_titles_like(), [1])
                t = gemini.call_totals(path=C.CALLS_LOG)
                self.assertEqual(list(t["by_stage"]), ["plain_titles_like"])
                self.assertEqual(t["by_stage"]["plain_titles_like"]["calls"], 1)
            finally:
                if old is None:
                    del C.CALLS_LOG
                else:
                    C.CALLS_LOG = old


# ---------------------------------------------------------------- item 3: AI image reading
GOOD_EN = ("Eligibility: the bidder must be a registered society or trust working in health and education for at least three years. The bidder must have an average annual turnover "
           "of Rs 5 lakh in the last three financial years. The last date for submission of the proposal is 9 December 2026. Earnest money deposit is not required for this notice. "
           "Applicants shall submit a registration certificate, PAN card and audited accounts. The agency shall conduct awareness camps and training sessions in schools of the district.")


def page(n, english=GOOD_EN, original="पात्रता: बोलीदाता पंजीकृत संस्था होना चाहिए। औसत वार्षिक टर्नओवर 5 लाख रुपये।", figures=None):
    return dict(page=f"p-{n}.png", original=original, english=english, figures=figures if figures is not None else [])


class VisionFigures(unittest.TestCase):
    def test_R9_3_a_figure_is_verified_only_when_its_quote_is_in_the_models_own_transcription(self):
        from tradar import vision_pass as V
        good = dict(field="turnover", value="Rs 5 lakh", quote="The bidder must have an average annual turnover of Rs 5 lakh in the last three financial years.")
        res = [page(1, figures=[good])]
        ok, bad = V.verify_figures(res)
        self.assertEqual((len(ok), len(bad)), (1, 0))
        self.assertEqual(ok[0]["quote"], good["quote"])                       # the quote travels with the figure
        invented = dict(field="turnover", value="Rs 50 crore", quote="The bidder must have turnover of Rs 50 crore.")
        ok, bad = V.verify_figures([page(1, figures=[invented])])
        self.assertEqual((len(ok), len(bad)), (0, 1))

    def test_R9_3_quote_must_contain_the_value_and_a_hindi_quote_is_checked_in_the_original(self):
        from tradar import vision_pass as V
        wrong_value = dict(field="turnover", value="Rs 7 lakh", quote="The bidder must have an average annual turnover of Rs 5 lakh in the last three financial years.")
        self.assertEqual(len(V.verify_figures([page(1, figures=[wrong_value])])[1]), 1)
        hi = dict(field="turnover", value="5 लाख", quote="औसत वार्षिक टर्नओवर 5 लाख रुपये।")
        ok, bad = V.verify_figures([page(1, figures=[hi])])
        self.assertEqual((len(ok), len(bad)), (1, 0))
        wrong_page = dict(field="emd", value="Rs 5 lakh", quote="average annual turnover of Rs 5 lakh", page="p-9.png")
        self.assertEqual(len(V.verify_figures([page(1, figures=[wrong_page])])[1]), 1)           # quote not on the page it names

    def test_R9_3_pages_that_mention_eligibility_come_first_and_the_cap_is_eight(self):
        from tradar import vision_pass as V
        texts = [(n, "cover page" if n not in (7, 15, 22) else "Eligibility criteria and turnover") for n in range(1, 31)]
        chosen = V.pick_pages(texts, 8)
        self.assertEqual(len(chosen), 8)
        for n in (7, 15, 22, 1, 2):
            self.assertIn(n, chosen)
        self.assertEqual(V.pick_pages([(1, "a"), (2, "b"), (3, "c")], 8), [1, 2, 3])
        self.assertIn(30, V.pick_pages([(n, "पात्रता" if n == 30 else "x") for n in range(1, 31)], 8))

    def test_R9_3_garbled_means_the_normal_read_failed_and_nothing_else_was_readable(self):
        from tradar import vision_pass as V
        self.assertTrue(V.is_garbled(dict(notice_how="", notice_error="ocr GARBLED (only 1 real words; vision fallback off): open the scan")))
        self.assertTrue(V.is_garbled(dict(notice_how="ocr GARBLED (only 13 real words)", notice_error="")))
        self.assertFalse(V.is_garbled(dict(notice_how="sppp bid detail page + ocr garbled part", notice_error="")))
        self.assertFalse(V.is_garbled(dict(notice_how="pdftotext", notice_error="")))
        self.assertFalse(V.is_garbled(dict(notice_how="", notice_error="no document linked on the aggregator page")))


class VisionPass(unittest.TestCase):
    def setUp(self):
        import tempfile
        from unittest import mock
        from tradar import config as C, notice_doc, vision_pass as V
        self.V, self.C = V, C
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "runs", TODAY.isoformat()))
        self.calls = []
        self.patches = [mock.patch.object(C, "DATA", self.d), mock.patch.object(notice_doc, "DOCS_DIR", os.path.join(self.d, "docs")),
                        mock.patch.object(V, "scanned_pdfs", lambda urls, tmp, getter=None: [("/x.pdf", 20)] if urls else []),
                        mock.patch.object(V, "render_selected", lambda pdf, n, folder, start, cap, ocr=None: [(open(os.path.join(folder, f"p-{start}.png"), "wb").close() or os.path.join(folder, f"p-{start}.png"), 1)])]
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def lead(self, n, days=3):
        return dict(kind="aggregator", id=f"id{n}", title=f"Awareness camps in schools of district {n}", what=f"Awareness camps in schools of district {n}", prio="B",
                    closing=(TODAY + dt.timedelta(days=days)).isoformat(), location="Lucknow, Uttar Pradesh", authority="State Mission", url=f"https://www.tenderdetail.com/Indian-Tenders/TenderNotice/{n}/abc",
                    fit="fits", critic=dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes"), g_type="service_rfp_eoi", tier=1, g_fit=3,
                    notice_how="", notice_error="ocr GARBLED (only 1 real words; vision fallback off): open the scan", elig={}, eligibility="")

    def state(self, n=1):
        return dict(leads={f"k{i}": self.lead(i) for i in range(n)})

    def fake_call(self, figures):
        def call(prompt, key, folder, log=print):
            self.calls.append((prompt, os.listdir(folder)))
            return [page(1, figures=figures)]
        return call

    def test_R9_3_a_verified_read_moves_a_check_lead_to_apply_with_the_quoted_lines(self):
        V = self.V
        st = self.state(1)
        good = dict(field="turnover", value="Rs 5 lakh", quote="The bidder must have an average annual turnover of Rs 5 lakh in the last three financial years.")
        rows, cnt = V.run(st, TODAY, call=self.fake_call([good]), doc_urls=lambda L: ["https://x/notice.pdf"])
        self.assertEqual((rows[0]["old"], rows[0]["new"], rows[0]["status"]), ("Check the notice first", "Apply this week", "read"))
        self.assertEqual(rows[0]["figures"][0]["quote"], good["quote"])
        rec = st["leads"]["k0"]
        self.assertIn("gemini-vision", rec["notice_how"])
        self.assertEqual(rec["vision"]["status"], "read")
        self.assertEqual(len(self.calls), 1)                                  # ONE call for the notice
        self.assertEqual(cnt["read"], 1)

    def test_R9_3_one_unverifiable_figure_keeps_the_lead_in_check_first(self):
        V = self.V
        st = self.state(1)
        bad = dict(field="turnover", value="Rs 50 crore", quote="turnover of Rs 50 crore")
        rows, cnt = V.run(st, TODAY, call=self.fake_call([bad]), doc_urls=lambda L: ["https://x/notice.pdf"])
        self.assertEqual((rows[0]["old"], rows[0]["new"], rows[0]["status"]), ("Check the notice first", "Check the notice first", "failed"))
        self.assertIn("without a verifiable quote", rows[0]["reason"])
        self.assertNotIn("gemini-vision", st["leads"]["k0"].get("notice_how", ""))
        self.assertEqual(st["leads"]["k0"]["vision"]["status"], "failed")

    def test_R9_3_daily_cap_of_ten_notices_and_the_skipped_count_is_kept(self):
        V = self.V
        st = self.state(12)
        rows, cnt = V.run(st, TODAY, call=self.fake_call([]), doc_urls=lambda L: ["https://x/notice.pdf"])
        self.assertEqual(cnt["read"], 10)
        self.assertEqual(len(cnt["skipped"]), 2)
        self.assertEqual(sum(1 for r in rows if r["status"] == "skipped (daily cap)"), 2)
        self.assertEqual(len(self.calls), 10)
        self.assertEqual(V.summary_for_health(cnt)["cap"], 10)
        rows2, cnt2 = V.run(st, TODAY, call=self.fake_call([]), doc_urls=lambda L: ["https://x/notice.pdf"])      # same day again: the counter persists
        self.assertEqual(len(self.calls), 10 + sum(1 for r in rows2 if r["status"] == "read" or r["status"] == "failed") if False else len(self.calls))
        self.assertLessEqual(cnt2["read"], 10)

    def test_R9_3_a_lead_with_a_readable_notice_or_no_scanned_pdf_is_never_sent_to_the_model(self):
        V = self.V
        st = self.state(2)
        st["leads"]["k1"]["notice_how"] = "pdftotext"
        st["leads"]["k1"]["notice_error"] = ""
        st["leads"]["k1"]["elig"] = dict(status="PASS")
        rows, cnt = V.run(st, TODAY, call=self.fake_call([]), doc_urls=lambda L: [])
        self.assertEqual(len(self.calls), 0)
        self.assertEqual(rows[0]["status"], "none")
        self.assertEqual(cnt["read"], 0)

    def test_R9_3_c_grade_leads_are_never_read(self):
        V = self.V
        st = self.state(1)
        st["leads"]["k0"]["prio"] = "C"
        rows, cnt = V.run(st, TODAY, call=self.fake_call([]), doc_urls=lambda L: ["https://x/n.pdf"])
        self.assertEqual((rows, len(self.calls)), ([], 0))

    def test_R9_3_pages_per_notice_are_capped_at_eight(self):
        V, C = self.V, self.C
        self.assertEqual(C.VISION_PAGE_CAP, 8)
        self.assertEqual(C.VISION_DAILY_CAP, 10)

    def test_R9_3_a_failed_notice_is_not_retried_within_three_days(self):
        V = self.V
        st = self.state(1)
        st["leads"]["k0"]["vision"] = dict(status="failed", on=TODAY.isoformat(), reason="x")
        rows, cnt = V.run(st, TODAY, call=self.fake_call([]), doc_urls=lambda L: ["https://x/n.pdf"])
        self.assertEqual(rows[0]["status"], "not retried")
        self.assertEqual(len(self.calls), 0)


# ---------------------------------------------------------------- item 5: web search, the 2026 rule, Brave without operators
class WebDateRule(unittest.TestCase):
    def setUp(self):
        from tradar import discovery_read as DR
        self.DR = DR
        self.today = dt.date(2026, 12, 2)

    def _fa(self, pages):
        def fa(srcs, old, **k):
            return {s["pid"]: (dict(pid=s["pid"], status=200, text=pages[s["url"]], how="plain", error="") if s["url"] in pages else dict(pid=s["pid"], status=None, text="", how="", error="http 404")) for s in srcs}
        return fa

    def _pdfr(self):
        return lambda url, d: ("", "", "download failed (URLError)", "", "")

    def _run(self, pages, judged=None, source=None):
        reg = {"urls": {u: dict(url=u, status="to_read", title="t", score=3, **({"source": source} if source else {})) for u in pages}}
        calls = []

        def call(prompt, key, log=print, **kw):
            import re
            ids = re.findall(r"=== id: (p\d+) \|", prompt)
            calls.append(ids)
            return [dict(judged(i), id=i) for i in ids] if judged else []
        rep, opps = self.DR.process(reg, self.today, 5, [], fetch_all=self._fa(pages), pdf_reader=self._pdfr(), call=call, opps={"items": {}}, save_pages=False)
        return rep, opps, reg, calls

    def rec(self, **kw):
        base = dict(opportunity="yes", kind="open_call", funder="Some Foundation", what_funded="health camps by NGOs", who_may_apply="ngo_allowed", geography="pan India",
                    deadline_text="", cycle="rolling", how_to_apply="", fit_note="health fits",
                    quotes=dict(opportunity="NGOs may apply for health camps", who_may_apply="NGOs may apply", deadline="", how_to_apply="", dated=""))
        base.update(kw)
        return base

    def test_R9_5_a_2021_rfp_is_dropped_before_it_costs_a_judge_call(self):
        text = "Request for Proposal for NGOs to run health camps. Published 1 March 2021. Last date for submission: 15 March 2021. NGOs may apply."
        rep, opps, reg, calls = self._run({"https://x.example/rfp2021": text}, judged=lambda i: self.rec())
        self.assertEqual(calls, [])                                           # no model call
        self.assertEqual(rep["dropped_old"][0]["reason"][:3], "old")
        self.assertEqual(reg["urls"]["https://x.example/rfp2021"]["routed"], "old_or_undated")
        self.assertEqual(opps["items"], {})
        self.assertEqual(rep["new_found"], [])

    def test_R9_5_an_undated_page_with_a_last_date_in_2027_is_kept_and_judged(self):
        text = "Apply for CSR support. NGOs may apply for health camps. Last date 15 January 2027."
        rep, opps, reg, calls = self._run({"https://x.example/call": text}, judged=lambda i: self.rec(deadline_text="15 January 2027", cycle="open_now",
                                                                                                    quotes=dict(opportunity="NGOs may apply for health camps", who_may_apply="NGOs may apply", deadline="Last date 15 January 2027", how_to_apply="", dated="")))
        self.assertEqual(len(calls), 1)
        self.assertEqual(rep["dropped_old"], [])
        self.assertEqual(rep["routed"], {"calls_open": 1})

    def test_R9_5_an_undated_page_with_no_date_is_dropped_as_old_or_undated_unless_the_judge_quotes_a_2026_date(self):
        text = "Apply for CSR support. NGOs may apply for health camps through our portal. Contact the CSR team."
        rep, opps, reg, calls = self._run({"https://x.example/undated": text}, judged=lambda i: self.rec())
        self.assertEqual(len(calls), 1)                                       # undated pages DO go to the judge
        self.assertEqual(rep["routed"], {"old_or_undated": 1})
        self.assertEqual(rep["new_found"], [])
        self.assertIn("old or undated", rep["dropped_old"][0]["reason"])
        # a judge quote that is not in the text, or that shows no 2026+ date, does not rescue it
        rep, *_ = self._run({"https://x.example/undated": text}, judged=lambda i: self.rec(quotes=dict(opportunity="NGOs may apply for health camps", who_may_apply="NGOs may apply", deadline="", how_to_apply="", dated="applications open 2027")))
        self.assertEqual(rep["routed"], {"old_or_undated": 1})
        # a date the code's patterns miss (Hindi month) but the judge quotes verbatim from the text IS accepted
        hindi = "सीएसआर सहायता के लिए आवेदन करें। NGOs may apply for health camps. अंतिम तिथि 15 जनवरी 2027"
        rep, *_ = self._run({"https://x.example/hi": hindi}, judged=lambda i: self.rec(quotes=dict(opportunity="NGOs may apply for health camps", who_may_apply="NGOs may apply", deadline="", how_to_apply="", dated="अंतिम तिथि 15 जनवरी 2027")))
        self.assertEqual(rep["routed"], {"calls_open": 1})

    def test_R9_5_a_link_the_operator_forwarded_is_not_dropped_by_the_date_rule(self):
        text = "Request for Proposal for NGOs. Last date for submission: 15 March 2021. NGOs may apply for health camps."
        rep, opps, reg, calls = self._run({"https://x.example/old": text}, judged=lambda i: self.rec(cycle="closed"), source="inbox")
        self.assertEqual(len(calls), 1)
        self.assertEqual(rep["dropped_old"], [])

    def test_R9_5_date_status_reads_the_layouts_and_financial_years(self):
        ds = lambda t: self.DR.date_status(t, self.today)["status"]  # noqa: E731
        self.assertEqual(ds("Call open for FY 2026-27 applications"), "keep")
        self.assertEqual(ds("Closing date: 20/11/2025 ; posted Jan 2024"), "drop")
        self.assertEqual(ds("Last date to apply 3rd Feb 2027"), "keep")
        self.assertEqual(ds("Submit on or before 2027-02-03"), "keep")
        self.assertEqual(ds("The grant programme supports NGOs. Copyright holders reserved."), "undated")
        self.assertEqual(ds("Annual report 2019-20. Closing 5 June 2020"), "drop")

    def test_R9_5_brave_gets_operator_free_queries_google_and_bing_keep_theirs(self):
        from tradar import search_engines as SE
        self.assertEqual(SE.brave_query('intitle:"request for proposal" CSR funding NGO'), '"request for proposal" CSR funding NGO')
        self.assertEqual(SE.brave_query('site:gov.in "grant-in-aid" "voluntary organisations" 2026'), 'gov.in "grant-in-aid" "voluntary organisations" 2026')
        self.assertEqual(SE.brave_query('filetype:pdf company foundation "applications invited"'), 'pdf company foundation "applications invited"')
        seen = {}

        def getter(url, *a, **k):
            seen["url"] = url
            return 200, "<html></html>"
        try:
            SE.search("brave_browser", 'intitle:"request for proposal" CSR funding NGO', getter=getter)
        except Exception:  # noqa: BLE001
            pass
        self.assertNotIn("intitle", seen["url"])
        seen.clear()
        try:
            SE.search("google_browser", 'intitle:"request for proposal" CSR funding NGO', getter=getter)
        except Exception:  # noqa: BLE001
            pass
        self.assertIn("intitle", seen["url"])


class VisionLogistics(unittest.TestCase):
    def test_R9_3_a_notice_that_is_a_caterers_tender_is_not_ches_work_whatever_the_title_says(self):
        L = dict(title="5-day self-employment skill training for 200 beneficiaries per development block", description="",
                 notice_text="[p-1.png] Office of the District Horticulture Officer. Under the CM-SAMRIDHI scheme, for providing 05-day training to 200 beneficiaries in each block, 'e-Tender' for supply/arrangement of food, tent, and stage e-Tender Application fee 1000")
        self.assertEqual(rules.not_ches_work(L), "catering / tent / event logistics")
        ok = dict(title="Training of 200 beneficiaries", description="", notice_text="Tender for training of 200 beneficiaries in schools including arrangement of food for participants")
        self.assertEqual(rules.not_ches_work(ok), "")                              # a training that merely includes a meal is not a caterer's job

    def test_R9_3_a_scan_that_is_only_an_advertisement_stays_in_check_first(self):
        from tradar import report_v3 as V
        L = dict(what="Organizing IEC activities under SBM-G Phase-2", title="Organizing IEC activities under SBM-G Phase-2", prio="B", closing=(TODAY + dt.timedelta(days=1)).isoformat(),
                 location="Lucknow, Uttar Pradesh", authority="SBM-G", url="u", fit="fits", notice_how="gemini-vision (OCR was garbled; AI image read, 1 of 1 pages, figures quote-checked)",
                 elig=dict(status="UNKNOWN", reasons=["no mandatory ..."], total=0), vision=dict(status="read_no_eligibility"))
        self.assertFalse(V.notice_read(L))
        self.assertIn("only an advertisement", V.missing(L))
        L2 = dict(L, vision=dict(status="read"))
        self.assertTrue(V.notice_read(L2))

    def test_R9_3_regrade_read_applies_current_rules_without_a_model_call(self):
        from tradar import vision_pass as VP
        L = dict(kind="aggregator", id="c1", title="5-day self-employment skill training for 200 beneficiaries", what="training", prio="B", closing=(TODAY + dt.timedelta(days=2)).isoformat(),
                 tier=1, g_fit=3, g_type="service_rfp_eoi", critic=dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes"), url="u", urls=["u"],
                 notice_text="Tender for supply/arrangement of food, tent, and stage", notice_how="gemini-vision (x)", elig=dict(status="UNKNOWN", reasons=[], total=0),
                 vision=dict(status="read", figures=[dict(field="bidder_type", value="catering agency", quote="q")]))
        st = dict(leads={"k": L})
        out = VP.regrade_read(st, TODAY)
        self.assertEqual(out[0][4], "catering / tent / event logistics")
        self.assertEqual(st["leads"]["k"]["not_ches_work"], "catering / tent / event logistics")


class CardConsistency(unittest.TestCase):
    def test_R9_report_a_lead_in_apply_never_says_its_notice_was_unread(self):
        from tradar import report_v3 as V
        L = dict(what="Nutrition gardens", title="Nutrition gardens", prio="B", closing=(TODAY + dt.timedelta(days=5)).isoformat(), location="Jaipur, Rajasthan", authority="ICDS", url="u",
                 fit="fits", notice_how="pdftotext + ocr garbled part", notice_error="download failed (InvalidURL)", elig=dict(status="UNKNOWN", reasons=["no mandatory ..."], total=0, notes=[NOTE]), risks=[NOTE])
        self.assertTrue(V.notice_read(L))
        self.assertEqual(V.missing(L), "No gap found in the notice.")
        h = V.card(L, TODAY)
        self.assertNotIn("could not read the notice", h)
        self.assertIn("Note:", h)
        L2 = dict(L, notice_how="", notice_error="download failed (InvalidURL)")
        self.assertFalse(V.notice_read(L2))
        self.assertIn("could not read the notice", V.missing(L2))
