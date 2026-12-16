"""Round 6 tests (29 Nov 2026 on): Hydrogen model switch with a level per call; later stages add their tests below."""
import os
import sys
import datetime
import json
import re
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tradar import config as C, gemini, judge  # noqa: E402


class ModelLevels(unittest.TestCase):
    def setUp(self):                                   # these tests cover the Gemini (agy) backend, which stays in the code for the history
        from tradar import config as _C
        self._backend, _C.LLM_BACKEND = _C.LLM_BACKEND, "gemini"
        self.addCleanup(setattr, _C, "LLM_BACKEND", self._backend)

    def test_R6_model_names(self):
        self.assertEqual(gemini.model_name(), "gemini-4-hydrogen-medium")
        self.assertEqual(gemini.model_name("low"), "gemini-4-hydrogen-low")
        self.assertEqual(gemini.model_name("xhigh"), "gemini-4-hydrogen-xhigh")
        self.assertEqual(gemini.model_name("job_confirm"), "gemini-4-hydrogen-low")
        self.assertEqual(gemini.model_name("critic_long"), "gemini-4-hydrogen-high")
        self.assertEqual(gemini.model_name("page_pass"), "gemini-4-hydrogen-medium")

    def test_R6_unknown_level_raises_never_runs_on_a_guess(self):
        with self.assertRaises(ValueError):
            gemini.model_name("turbo")

    def test_R6_no_flash_anywhere_in_config(self):
        self.assertNotIn("flash", C.MODEL.lower())
        self.assertTrue(all(gemini.model_name(j).startswith("gemini-4-hydrogen-") for j in C.MODEL_LEVELS))

    def test_R6_agy_command_carries_the_requested_level(self):
        seen = []

        class P:
            returncode = 0

            def communicate(self, timeout=None):
                return "{}", ""
        with mock.patch.object(gemini.subprocess, "Popen", lambda cmd, **kw: seen.append(cmd) or P()):
            gemini.call("x", "results", attempts=1, level="low", log=lambda *a: None)
            gemini.call("x", "results", attempts=1, level="critic_long", log=lambda *a: None)
            gemini.call("x", "results", attempts=1, log=lambda *a: None)
        self.assertEqual([c[c.index("--model") + 1] for c in seen], ["gemini-4-hydrogen-low", "gemini-4-hydrogen-high", "gemini-4-hydrogen-medium"])
        self.assertNotIn("--dangerously-skip-permissions", seen[0])


class JudgeLevels(unittest.TestCase):
    def rec(self):
        seen = []

        def fake(prompt, key, log=print, level=None, **kw):
            seen.append(level)
            return []
        return seen, fake

    def test_R6_each_job_uses_its_level(self):
        seen, fake = self.rec()
        with mock.patch.object(gemini, "call", fake):
            judge.first_pass([dict(id="1", title="t")], log=lambda *a: None)
            judge.page_pass([dict(page_id="p", name="N", url="u", lines=["a notice line here"])], log=lambda *a: None)
            judge.confirm_job(dict(title="t", url="u"), "page text " * 20, log=lambda *a: None)
        self.assertEqual(seen, ["first_pass", "page_pass", "job_confirm"])

    def test_R6_critic_goes_high_only_for_long_notices(self):
        seen, fake = self.rec()
        short = dict(id="1", title="t", notice_text="short notice " * 20)
        long_ = dict(id="2", title="t", notice_text="long guideline " * 8000)
        with mock.patch.object(gemini, "call", fake):
            judge.critic_pass([short], log=lambda *a: None)
            judge.critic_pass([long_], log=lambda *a: None)
        self.assertEqual(seen, ["critic", "critic_long"])


class CardBatch(unittest.TestCase):
    def test_R6_first_pass_sends_60_cards_per_call(self):
        sizes = []

        def fake(prompt, key, log=print, **kw):
            sizes.append(prompt.count("\nid: "))
            return []
        cards = [dict(id=str(i), title=f"title {i}") for i in range(130)]
        self.assertEqual(C.CARD_BATCH, 60)
        judge.first_pass(cards, call=fake, log=lambda *a: None)
        self.assertEqual(sizes, [60, 60, 10])                # 3 calls, not 7

    def test_R6_batch_of_278_cards_is_5_calls(self):
        n = [0]

        def fake(prompt, key, log=print, **kw):
            n[0] += 1
            return []
        judge.first_pass([dict(id=str(i), title="t") for i in range(278)], call=fake, log=lambda *a: None)
        self.assertEqual(n[0], 5)


class CsrCompanies(unittest.TestCase):
    """S2: the company CSR route seed. Golden entries from the Nov 2026 scan."""

    @classmethod
    def setUpClass(cls):
        from tradar import csr_companies as cc
        cls.cc = cc
        cls.all = cc.load()
        cls.by = cc.by_id(cls.all)

    def test_R6_seed_loads_47_companies_and_41_start_unverified(self):
        self.assertEqual(len(self.all), 47)
        self.assertEqual(len(self.cc.unverified(self.all)), 41)

    def test_R6_igl_form_page_golden(self):
        igl = self.by["igl"]
        urls = [u["url"] for u in igl["urls"]]
        self.assertIn("https://iglonline.net/uploads/files/CSR_Application_Form_26_27.pdf", urls)
        self.assertIn("csr@igl.co.in", igl["how_to_apply"])
        self.assertEqual(igl["ches_state"], "applied")
        self.assertEqual(igl["verified"]["state"], "yes")
        self.assertEqual([c["id"] for c in self.cc.applied(self.all)], ["igl"])

    def test_R6_nbcc_form_golden(self):
        n = self.by["nbcc"]
        self.assertEqual(n["route_state"], "open_form")
        self.assertIn("https://www.nbccindia.in/webEnglish/csrform.aspx", [u["url"] for u in n["urls"]])
        self.assertIn("csr@nbccindia.com", n["how_to_apply"])
        self.assertEqual(n["cycle"], "rolling")
        self.assertTrue(n["ches_verdict"].startswith("APPLY WITH FIX"))

    def test_R6_sbi_gram_seva_rfp_is_a_closed_call(self):
        import datetime
        sbi = self.by["sbi_foundation"]
        self.assertEqual(sbi["route_state"], "call_with_deadline")
        self.assertEqual(self.cc.first_deadline(sbi), datetime.date(2026, 10, 23))
        self.assertTrue(self.cc.call_is_closed(sbi, datetime.date(2026, 12, 1)))
        self.assertFalse(self.cc.call_is_closed(sbi, datetime.date(2026, 10, 23)))      # last day still open
        self.assertFalse(self.cc.call_is_closed(self.by["nbcc"], datetime.date(2030, 1, 1)))  # no date: never closed

    def test_R6_login_portals_have_no_public_watch_target(self):
        for cid in ("hdfc_bank_parivartan", "infosys_foundation", "mahindra"):
            self.assertEqual(self.cc.watch_targets(self.by[cid]), [], cid)
        for c in self.all:
            for u in self.cc.watch_targets(c):
                self.assertTrue(u["public"])
                for bad in ("fluxx.io", "/login", "/register", "powerappsportals", "s2platform", "mgrant.in"):
                    self.assertNotIn(bad, u["url"], c["id"])

    def test_R6_every_company_keeps_source_and_quote(self):
        for c in self.all:
            self.assertTrue(c["quote"].strip(), c["id"])
            self.assertTrue(c["source"].strip(), c["id"])

    def test_R6_validator_refuses_a_broken_seed(self):
        import copy
        doc = {"companies": copy.deepcopy(self.all)}
        doc["companies"][0]["route_state"] = "maybe"
        with self.assertRaises(self.cc.SeedError):
            self.cc.validate(doc)
        doc = {"companies": copy.deepcopy(self.all)}
        doc["companies"][1]["id"] = doc["companies"][0]["id"]
        with self.assertRaises(self.cc.SeedError):
            self.cc.validate(doc)
        doc = {"companies": copy.deepcopy(self.all)}
        doc["companies"][2]["quote"] = ""
        with self.assertRaises(self.cc.SeedError):
            self.cc.validate(doc)


class CompanyWatch(unittest.TestCase):
    """S3: weekly company-page watch. No network, no model: fetchers are fakes."""

    def setUp(self):
        from tradar import company_watch as CW, csr_companies as cc
        self.CW, self.cc = CW, cc
        self.all = cc.load()
        self.by = cc.by_id(self.all)
        self.old = {}                                   # fake page store
        self.today = datetime.date(2026, 12, 5)         # a Saturday

    def _fetch_all(self, text_of):
        def f(srcs, old_chars_of, log=print, stage_timeout=None, **kw):
            out = {}
            for s in srcs:
                t = text_of(s)
                out[s["pid"]] = dict(pid=s["pid"], status=200 if t else None, text=t or "", how="plain", error="" if t else "http 503")
            return out
        return f

    def _sweep(self, text_of, cw=None, today=None, **kw):
        return self.CW.sweep(today or self.today, companies=self.all, cw=cw if cw is not None else {"companies": {}, "alerts_open": [], "last_sweep": "", "version": 1},
                             log=lambda *a: None, fetch_all=self._fetch_all(text_of),
                             pdf_reader=lambda u, d: ("", "", "no pdf in test", "", ""),
                             load_old=lambda pid: self.old.get(pid), save_page=lambda pid, t, d=None: self.old.__setitem__(pid, t), **kw)

    def test_R6_weekly_due_rule(self):
        due, d = self.CW.due, datetime.date
        self.assertTrue(due({}, d(2026, 12, 1)))                                         # never swept: due now
        cw = {"last_sweep": "2026-11-28"}                                                  # swept Saturday 28 Nov
        self.assertFalse(due(cw, d(2026, 12, 1)))                                          # Tue: no
        self.assertFalse(due(cw, d(2026, 12, 4)))                                          # Fri, 6 days: no
        self.assertTrue(due(cw, d(2026, 12, 5)))                                           # next Saturday: yes
        self.assertTrue(due({"last_sweep": "2026-12-05"}, d(2026, 12, 8)) is False)        # Tue after: no
        self.assertFalse(due({"last_sweep": "2026-12-05"}, d(2026, 12, 6)))                # Sunday same week: no
        self.assertTrue(due({"last_sweep": "2026-11-28"}, d(2026, 12, 7)))                 # Mac off all weekend: Monday catches up (9 days)

    def test_R6_sources_are_public_only_and_login_portals_are_listed_for_hand_check(self):
        srcs, none = self.CW.sources(self.all)
        self.assertEqual(sorted(none), ["hdfc_bank_parivartan", "infosys_foundation", "mahindra"])
        for s in srcs:
            for bad in ("fluxx.io", "powerappsportals", "s2platform", "mgrant.in", "/register"):
                self.assertNotIn(bad, s["url"])
        self.assertTrue(all(s["pid"].startswith("co_") for s in srcs))

    def test_R6_first_run_verifies_unverified_with_a_verbatim_quote(self):
        ntpc = self.by["ntpc_limited"]
        seed_clause = self.CW._clauses(ntpc["quote"])[0]
        page = "Some menu\n" + seed_clause.upper().replace("  ", " ") + "\nfooter"          # case differs: match is case-insensitive
        rep, cw = self._sweep(lambda s: page if s["company"] == "ntpc_limited" else "")
        v = cw["companies"]["ntpc_limited"]["verified"]
        self.assertEqual(v["state"], "yes")
        self.assertIn(seed_clause.upper()[:30], v["quote"].upper())                          # verbatim slice of the page
        self.assertTrue(v["url"].startswith("http"))
        # a company whose pages all failed is verified NO with a reason, never yes
        hal = cw["companies"]["hal"]["verified"]
        self.assertEqual(hal["state"], "no")
        self.assertIn("no public page was read", hal["reason"])

    def test_R6_page_without_the_quote_is_verified_no(self):
        rep, cw = self._sweep(lambda s: "Welcome to our site. " * 40 if s["company"] == "dabur_india" else "")
        v = cw["companies"]["dabur_india"]["verified"]
        self.assertEqual(v["state"], "no")
        self.assertIn("neither the seed quote nor an apply sentence", v["reason"])

    def test_R6_open_route_verified_by_an_apply_sentence(self):
        page = "Header\nNGOs may apply for CSR support by submitting a proposal through the online form on this page.\nFooter"
        rep, cw = self._sweep(lambda s: page if s["company"] == "pfc_placeholder" else (page if s["company"] == "power_finance_corporation" else ""))
        pfc = [c for c in self.all if c["name"].startswith("Power Finance")][0]
        v = cw["companies"][pfc["id"]]["verified"]
        self.assertEqual(v["state"], "yes")
        self.assertIn("submitting a proposal", v["quote"])

    def test_R6_already_verified_companies_are_not_reread_for_verification(self):
        rep, cw = self._sweep(lambda s: "x " * 300)
        ids = {v["id"] for v in rep["verified_now"]}
        self.assertNotIn("igl", ids)
        self.assertNotIn("nbcc", ids)
        self.assertEqual(len(ids), 41)

    def test_R6_second_sweep_alerts_on_an_opportunity_line_not_on_noise(self):
        base = "CSR policy page\n" + "\n".join(f"Paragraph {i} about our long term community work" for i in range(30))
        self.old.clear()
        self._sweep(lambda s: base if s["company"] == "ntpc_limited" else "")               # baseline, no alert
        newer = base + "\nApplications are invited from registered NGOs for CSR projects FY 2027-28, last date 15 Jan 2027\nVisitor counter 12345\nCopyright 2026"
        rep, cw = self._sweep(lambda s: newer if s["company"] == "ntpc_limited" else "", today=datetime.date(2026, 12, 12))
        al = [a for a in rep["alerts"] if a["company"] == "ntpc_limited"]
        self.assertEqual(len(al), 1)
        self.assertEqual(al[0]["kind"], "opportunity_changed")
        self.assertTrue(any("Applications are invited" in ln for ln in al[0]["lines"]))
        self.assertFalse(any("Visitor counter" in ln or "Copyright" in ln for ln in al[0]["lines"]))
        rep2, _ = self._sweep(lambda s: newer + "\nVisitor counter 99999" if s["company"] == "ntpc_limited" else "", today=datetime.date(2026, 12, 19))
        self.assertEqual([a for a in rep2["alerts"] if a["company"] == "ntpc_limited"], [])    # counter change alone: silence

    def test_R6_baseline_run_never_alerts(self):
        self.old.clear()
        rep, _ = self._sweep(lambda s: "Apply now, proposals invited, last date soon " * 20)
        self.assertEqual(rep["alerts"], [])

    def test_R6_new_form_link_is_its_own_alert(self):
        base = "CSR page\n" + "\n".join(f"Line {i} of ordinary words here" for i in range(30))
        self.old.clear()
        self._sweep(lambda s: base if s["company"] == "ntpc_limited" else "")
        newer = base + "\nNew CSR online form https://www.example.com/csr/proposal-form.aspx"
        rep, _ = self._sweep(lambda s: newer if s["company"] == "ntpc_limited" else "", today=datetime.date(2026, 12, 12))
        al = [a for a in rep["alerts"] if a["company"] == "ntpc_limited"]
        self.assertEqual(len(al), 1)
        self.assertIn("https://www.example.com/csr/proposal-form.aspx", al[0]["new_links"])

    def test_R6_page_failing_shows_in_the_report_from_day_3_round7(self):
        rep1, cw = self._sweep(lambda s: "")
        self.assertEqual([h for h in rep1["health"] if "NTPC" in h], [])                     # day 1: quiet, but retried every day
        rep2, cw = self._sweep(lambda s: "", cw=cw, today=datetime.date(2026, 12, 6))
        self.assertEqual([h for h in rep2["health"] if "NTPC" in h], [])                     # day 2: still quiet
        rep3, cw = self._sweep(lambda s: "", cw=cw, today=datetime.date(2026, 12, 7))
        self.assertTrue(any("NTPC" in h and "not read for 3 days" in h for h in rep3["health"]))

    def test_R6_longest_verbatim_run_verifies_a_collated_seed_quote(self):
        """The seed quotes were collated by an earlier read and can splice list items; a long verbatim run on the page still verifies."""
        c = self.by["indian_oil_corporation"]
        page = ("7.1. The Action Plan for undertaking CSR activities shall be formulated annually,\n based on the following guiding principles:\n"
                "7.1.1. Selection\n (i) Need Assessment / Baseline Survey,")
        v = self.CW.verify(c, [("https://x", page)], self.today)
        self.assertEqual(v["state"], "yes")
        self.assertEqual(v["match"], "part")
        self.assertIn("shall be formulated annually, based on the following guiding principles", v["quote"])

    def test_R6_unrelated_page_stays_no_and_shows_the_closest_line(self):
        c = self.by["petronet_lng"]
        page = "These efforts are generally undertaken around its work centres mostly in the areas of Education, Rural Infrastructure, Healthcare and local development."
        v = self.CW.verify(c, [("https://x", page)], self.today)
        self.assertEqual(v["state"], "no")
        self.assertIn("work centres", v.get("closest", ""))

    def test_R6_bad_certificate_is_named_and_never_skipped(self):
        self.assertIn("certificate", self.CW.why_failed("<urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed>"))
        self.assertIn("no longer resolves", self.CW.why_failed("[Errno 8] nodename nor servname provided, or not known"))
        r = self.CW.read_pdf("https://x.example/a.pdf", pdf_reader=lambda u, d: ("", "", "download failed (URLError: [SSL: CERTIFICATE_VERIFY_FAILED])", "", ""))
        self.assertIn("certificate invalid", r["error"])

    def test_R6_url_without_pdf_extension_that_answers_with_a_pdf_is_read_as_pdf(self):
        src = [dict(pid="co_x_0", name="x", url="https://x.example/policy", kind="page", company="x", chrome=False)]
        fa = lambda srcs, old, **k: {"co_x_0": dict(pid="co_x_0", status=200, text="%PDF-1.6 binary junk", how="plain", error="")}   # noqa: E731
        res = self.CW.fetch(src, lambda p: 0, fetch_all=fa, pdf_reader=lambda u, d: ("Policy text about CSR proposals " * 20, "pdftotext", "", "sha", ""))
        self.assertTrue(res["co_x_0"]["text"].startswith("Policy text"))
        self.assertNotIn("%PDF", res["co_x_0"]["text"])

    def test_R6_pdf_download_error_text_is_kept_so_a_bad_certificate_is_named(self):
        import ssl, urllib.error
        from unittest import mock
        err = urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed: unable to get local issuer certificate"))
        with mock.patch("tradar.notice_doc._download", side_effect=err):
            r = self.CW.read_pdf("https://bad-cert.example/policy.pdf", browser=lambda u: (None, None, "Error: Page.goto: net::ERR_CERT_AUTHORITY_INVALID at https://bad-cert.example/"))
        self.assertIn("certificate invalid", r["error"])                                      # round 7: the browser retry ran, also rejected it, and it is still named

    def test_R6_failed_html_page_is_retried_once_in_the_same_sweep(self):
        calls = []
        def fa(srcs, old, **k):
            calls.append(len(srcs))
            return {s["pid"]: dict(pid=s["pid"], status=200 if len(calls) > 1 else None, text="ok text " * 40 if len(calls) > 1 else "", how="plain", error="" if len(calls) > 1 else "http None") for s in srcs}
        src = [dict(pid="co_x_0", name="x", url="https://x.example/a", kind="page", company="x", chrome=False)]
        res = self.CW.fetch(src, lambda p: 0, fetch_all=fa)
        self.assertEqual(calls, [1, 1])
        self.assertTrue(res["co_x_0"]["text"])

    def test_R6_same_day_rerun_does_not_count_as_a_second_failed_day(self):
        rep1, cw = self._sweep(lambda s: "")
        rep2, cw = self._sweep(lambda s: "", cw=cw)                                  # same day again
        self.assertEqual([h for h in rep2["health"] if "NTPC" in h], [])
        pg = list(cw["companies"]["ntpc_limited"]["pages"].values())[0]
        self.assertEqual(pg["fails"], 1)                                             # still ONE day of failing
        rep3, cw = self._sweep(lambda s: "", cw=cw, today=datetime.date(2026, 12, 7))   # 3rd calendar day
        self.assertTrue(any("NTPC" in h for h in rep3["health"]))

    def test_R6_run_stage_skips_when_not_due_and_saves_when_due(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            wf = os.path.join(d, "company_watch.json")
            with mock.patch.object(self.CW, "WATCH_FILE", wf), mock.patch.object(self.CW, "write_day_file", lambda *a: None), \
                    mock.patch.object(self.CW.FP, "load_old", lambda pid: None), mock.patch.object(self.CW.FP, "save_page", lambda *a, **k: None), \
                    mock.patch.object(self.CW.FP, "fetch_all", self._fetch_all(lambda s: "")), \
                    mock.patch.object(self.CW, "read_pdf", lambda url, pdf_reader=None, browser=None: dict(text="", error="no pdf in test", how="pdf")):
                rep, notes = self.CW.run_stage({}, datetime.date(2026, 12, 5), log=lambda *a: None)      # Saturday, never swept
                self.assertIsNotNone(rep)
                self.assertTrue(any("no public page" in n for n in notes))                               # HDFC/Infosys/Mahindra named
                self.assertEqual(json.load(open(wf))["last_sweep"], "2026-12-05")
                rep2, notes2 = self.CW.run_stage({}, datetime.date(2026, 12, 6), log=lambda *a: None)    # Sunday same week: not due, BUT round 7 reads the failed pages again
                self.assertIsNotNone(rep2)                                                               # (daily retry sweep of the companies with a failing page)
                self.assertEqual(json.load(open(wf))["last_sweep"], "2026-12-05")                        # the retry never moves the weekly clock
                self.assertFalse(any("no public page" in n for n in notes2))                             # the hand-list note is weekly only

    def test_R6_report_block_names_changed_route_and_already_applied(self):
        from tradar import render
        ctx = dict(date=datetime.date(2026, 12, 5), now=datetime.datetime(2026, 12, 5, 8, 0), summary=["s"], problems=[], A=[], B=[], C=[], foreign=[],
                   closing=[], outside_n=0, company_changes=[dict(company="igl", name="Indraprastha Gas Limited (IGL)", url="https://www.iglonline.net/csr",
                                                                    kind="opportunity_changed", lines=["Applications invited for FY 2027-28"], new_links=[],
                                                                    ches_state="applied", route_state="open_form")])
        msg = "\n".join(render.build_messages(ctx))
        self.assertIn("COMPANY CSR ROUTE CHANGED (1)", msg)
        self.assertIn("ALREADY APPLIED", msg)
        self.assertIn("Applications invited for FY 2027-28", msg)
        self.assertNotIn("No new leads today", msg)


def _ctx(**kw):
    lead = lambda i, **k: dict(what=f"Tender number {i} for health camps in Delhi NCR", location="Delhi", closing="2026-12-0%d" % (i + 1), ngo="yes",   # noqa: E731
                               url=f"https://x.example/{i}", prio=k.get("prio", "B"))
    base = dict(date=datetime.date(2026, 12, 1), now=datetime.datetime(2026, 12, 1, 8, 5), summary=["BidAssist 600 cards (+20 new)", "sites 43/47 ok"], problems=[],
                A=[], B=[lead(i) for i in range(1, 9)], C=[lead(1, prio="C")], foreign=[], closing=[lead(1), lead(2)], outside_n=3, shoot=[], get_on_list=[lead(3)],
                company_changes=[], company_stats=dict(total=47, verified=34, hand=3))
    base.update(kw)
    return base


class ShortReport(unittest.TestCase):
    """S4: <= 8 line WhatsApp text and a one-page PDF."""

    def test_R6_short_text_is_at_most_8_lines_and_each_line_short(self):
        from tradar import report_short as RS
        probs = [f"problem number {i} " + "x" * 300 for i in range(22)]
        ctx = _ctx(problems=probs, company_changes=[dict(name="Indraprastha Gas Limited (IGL)", url="u", lines=["l"], new_links=[], ches_state="applied")] * 3,
                   discovery=dict(new=[dict(title="t")] * 4, line="12 queries, 3 engines"), schemes=dict(new=[dict(title="s")], next_window="NHM call May 2027"))
        t = RS.short_text(ctx)
        lines = t.split("\n")
        self.assertLessEqual(len(lines), 8)
        self.assertTrue(all(len(l) <= RS.LINE_CHARS for l in lines), [len(l) for l in lines])
        self.assertIn("22 problem(s)", lines[0])
        self.assertEqual(lines[-1], "One-page PDF attached; long detail: day file")

    def test_R6_short_text_healthy_day_reads_clean(self):
        from tradar import report_short as RS
        t = RS.short_text(_ctx(B=[], C=[], get_on_list=[], closing=[], company_stats={}))
        self.assertIn("healthy", t.split("\n")[0])
        self.assertIn("Tenders new: none today", t)
        self.assertNotIn("Companies:", t)

    def test_R6_short_text_names_company_route_change_and_counts(self):
        from tradar import report_short as RS
        ch = [dict(name="NBCC (India)", url="u", lines=["Applications invited FY 2027-28"], new_links=[], ches_state="none")]
        t = RS.short_text(_ctx(company_changes=ch))
        self.assertIn("1 route changed: NBCC", t)
        self.assertIn("verified 34/47", t)
        self.assertIn("3 to check by hand", t)
        self.assertIn("Tenders new: B 8 · Get-on-list 1 · C 1", t)

    def test_R6_pdf_html_lists_are_capped_with_a_plus_n_more_line(self):
        from tradar import report_short as RS
        h = RS.pdf_html(_ctx(), level=0)
        block = h.split("Tenders: new today")[1].split("<h2>")[0]
        self.assertEqual(block.count("<div class=it>"), 7)                              # cap 7 of 9 tender leads (1 list + 8 B)
        self.assertIn("+2 more in the day file", block)
        self.assertEqual(RS.pdf_html(_ctx(), level=3).split("Tenders: new today")[1].split("<h2>")[0].count("<div class=it>"), 3)
        self.assertNotIn("\u2014", h)                                                    # no em dashes

    def test_R6_fit_loop_shrinks_until_one_page_and_names_a_problem_if_it_never_fits(self):
        from tradar import report_short as RS
        import tempfile
        pages = iter([3, 2, 1])
        runner = lambda h, p: (open(p, "wb").write(b"%PDF") or True, "")               # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            path, prob, lvl = RS.build_pdf(_ctx(), d, runner=runner, pages_of=lambda p: next(pages))
            self.assertEqual((prob, lvl), (None, 2))
            self.assertTrue(path.endswith("report.pdf"))
            path, prob, lvl = RS.build_pdf(_ctx(), d, runner=runner, pages_of=lambda p: 2)
            self.assertIn("2 pages at the smallest size", prob)
            self.assertEqual(lvl, len(RS.CAPS) - 1)
            path, prob, lvl = RS.build_pdf(_ctx(), d, runner=lambda h, p: (False, "boom"), pages_of=lambda p: 1)
            self.assertIsNone(path)
            self.assertIn("could not be made", prob)

    def test_R6_real_pdf_is_exactly_one_page_with_a_heavy_day(self):
        """Real Chromium render (skipped when node/playwright/pdfinfo are missing)."""
        import shutil, tempfile
        from tradar import report_short as RS
        if not (shutil.which("node") and shutil.which("pdfinfo") and os.path.isdir(os.path.expanduser("~/.claude/tools/deck-to-pdf/node_modules/playwright"))):
            self.skipTest("node/playwright/pdfinfo not available")
        probs = [f"problem line {i}: Haryana eProc failing 3 runs in a row (last good: 2026-11-26)" for i in range(22)]
        with tempfile.TemporaryDirectory() as d:
            path, prob, lvl = RS.build_pdf(_ctx(problems=probs), d)
            if path is None:
                self.skipTest("Chromium could not launch here (sandbox): " + str(prob))
            self.assertIsNone(prob)
            self.assertEqual(RS.pdf_pages(path), 1)


class ShortReportInRun(unittest.TestCase):
    """S4 wiring: the real run() path sends the short text, then the PDF; the long message is kept; the held file carries both."""

    def _run(self, **kw):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
        import test_funnel as TF
        r = TF.FakeRun()
        return r.go(report_v2=True, **kw)

    def test_R6_run_sends_short_text_then_pdf_and_keeps_the_long_message(self):
        r = self._run()
        self.assertEqual(len(r.sent_msgs), 1)
        self.assertLessEqual(len(r.sent_msgs[0].split("\n")), 8)
        self.assertTrue(r.sent_msgs[0].startswith("CHES RADAR"))
        self.assertTrue(any(str(d).endswith("report.pdf") for d in r.docs))
        self.assertTrue(os.path.exists(os.path.join(r.dir, "runs", "2026-11-20", "today.html")))

    def test_R6_hold_send_file_has_short_msgs_long_msgs_and_pdf(self):
        r = self._run(hold=True)
        held = [f for f in os.listdir(os.path.join(r.dir, "outbox")) if f.startswith("held-")]
        self.assertEqual(len(held), 1)
        h = json.load(open(os.path.join(r.dir, "outbox", held[0])))
        self.assertEqual(len(h["msgs"]), 1)
        self.assertTrue(h["msgs"][0].startswith("CHES RADAR"))
        self.assertTrue(len(h["msgs_full"]) >= 1)
        self.assertIn("TENDER RADAR", h["msgs_full"][0])
        self.assertTrue(h["pdf"].endswith("report.pdf"))
        self.assertEqual(r.sent_msgs, [])                                           # held: nothing delivered


def _b64u(u):
    import base64
    return "a1" + base64.urlsafe_b64encode(u.encode()).decode().rstrip("=")


BING_HTML = ('<ol id="b_results"><li class="b_algo"><h2><a href="https://www.bing.com/ck/a?!&&p=1&u=%s&ntb=1">Call for proposals: CSR health camps</a></h2>'
             '<div class="b_caption"><p>NGOs may apply for CSR grant 2026-27</p></div></li>'
             '<li class="b_algo"><h2><a href="https://plain.example.org/csr">Plain link</a></h2><div class="b_caption"><p>snippet two</p></div></li></ol>') % _b64u("https://example.com/csr/call?utm_source=bing")
DDG_HTML = ('<div class="result"><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Frfp.pdf&rut=abc">RFP for NGOs</a>'
            '<a class="result__snippet">Request for proposal, NGOs invited</a></div>')


class Discovery(unittest.TestCase):
    """S5 (steps 1 to 7): vocabulary, templates, weekly plan, engines, harvest, code triage, model triage. No network, no model."""

    def setUp(self):
        from tradar import discovery as D, search_engines as SE
        self.D, self.SE = D, SE
        self.v = D.load_vocab()
        self.v["settings"]["engines"] = ["bing", "ddg"]              # round 7: the generic engine layer is tested with fake engines asked on every query;
        self.v["settings"].pop("engine_every", None)                 # the real browser engines and their schedule are tested in test_round7
        self.today = datetime.date(2026, 12, 5)

    # --- 1+2 vocabulary and templates
    def test_R6_vocab_loads_and_hindi_is_real_devanagari(self):
        for k in ("opportunity", "funder", "theme", "geo"):
            self.assertTrue(self.v["hindi"][k])
            for t in self.v["hindi"][k]:
                self.assertRegex(t, r"[\u0900-\u097F]")
        self.assertIn("प्रस्ताव आमंत्रित", self.v["hindi"]["opportunity"])
        self.assertIn("सीएसआर", self.v["hindi"]["funder"])

    def test_R6_vocab_validator_refuses_latin_text_in_the_hindi_list(self):
        import copy
        bad = copy.deepcopy(self.v)
        bad["hindi"]["funder"][0] = "CSR garbled"
        with self.assertRaises(ValueError):
            self.D.validate_vocab(bad)

    def test_R6_operator_templates_cover_the_needed_operators(self):
        pats = " ".join(t["pattern"] for t in self.v["templates"])
        for op in ("filetype:pdf", "intitle:", "inurl:", "site:", '"{opportunity}"'):
            self.assertIn(op, pats)
        m = self.D.build_matrix(self.v)
        self.assertGreater(len(m), 1000)
        self.assertEqual(len({r["q"] for r in m}), len(m))                              # no duplicate query
        self.assertTrue(any(r["lang"] == "hi" for r in m))

    # --- 3 weekly plan and yield log
    def test_R6_plan_is_60_queries_spread_over_templates_and_stable_within_a_week(self):
        plan = self.D.plan_week(self.v, {"queries": {}}, self.today)
        self.assertEqual(len(plan), 60)
        self.assertEqual({r["template"] for r in plan}, {t["id"] for t in self.v["templates"]} | {f["template"] for f in self.v["fixed_queries"]})
        self.assertEqual(plan, self.D.plan_week(self.v, {"queries": {}}, datetime.date(2026, 12, 6)))      # same ISO week, same plan
        self.assertNotEqual([r["q"] for r in plan], [r["q"] for r in self.D.plan_week(self.v, {"queries": {}}, datetime.date(2026, 12, 12))])

    def test_R6_yield_log_moves_good_queries_into_the_exploit_share(self):
        D = self.D
        plan1 = D.plan_week(self.v, {"queries": {}}, self.today)
        qlog = {"queries": {}}
        matrix_q = [r for r in plan1 if r["why"] != "fixed"]                               # round 7: the 9 fixed queries repeat every week and are not part of the exploit pool
        for i, r in enumerate(matrix_q):
            D.update_yield(qlog, r["q"], r["template"], self.today, results=10, new=5, relevant=4 if i < 5 else 0)
        plan2 = D.plan_week(self.v, qlog, datetime.date(2026, 12, 19))
        exploit = [r["q"] for r in plan2 if r["why"] == "exploit"]
        self.assertEqual(len(exploit), 20)                                                 # 40% of the 45 English slots (18) + 40% of the 5 Hindi slots (2)
        self.assertTrue({r["q"] for r in matrix_q[:5]} <= set(exploit))                    # the 5 that produced relevant links come back first
        self.assertFalse({r["q"] for r in plan2 if r["why"] == "explore"} & {r["q"] for r in plan1})   # explore never repeats a query that already ran
        rec = qlog["queries"][D.qkey(matrix_q[0]["q"])]
        self.assertEqual((rec["runs"], rec["results"], rec["new"], rec["relevant"]), (1, 10, 5, 4))

    def test_R6_a_query_that_ran_less_than_7_days_ago_is_not_exploited_again(self):
        D = self.D
        plan1 = D.plan_week(self.v, {"queries": {}}, self.today)
        qlog = {"queries": {}}
        for r in plan1:
            D.update_yield(qlog, r["q"], r["template"], self.today, 10, 5, 3)
        plan2 = D.plan_week(self.v, qlog, datetime.date(2026, 12, 8))                       # 3 days later
        self.assertEqual([r for r in plan2 if r["why"] == "exploit"], [])

    # --- 4 engines
    def test_R6_bing_parser_decodes_the_redirect_and_keeps_plain_links(self):
        r = self.SE.parse_bing(BING_HTML)
        self.assertEqual([x["url"] for x in r], ["https://example.com/csr/call?utm_source=bing", "https://plain.example.org/csr"])
        self.assertEqual(r[0]["title"], "Call for proposals: CSR health camps")
        self.assertIn("NGOs may apply", r[0]["snippet"])
        self.assertEqual(r[1]["rank"], 2)

    def test_R6_ddg_parser_decodes_uddg(self):
        r = self.SE.parse_ddg(DDG_HTML)
        self.assertEqual(r[0]["url"], "https://example.org/rfp.pdf")
        self.assertEqual(r[0]["engine"], "ddg")

    def test_R6_captcha_page_raises_blocked_and_never_returns_results(self):
        page = "<html><body><div id='b_captcha'>Please solve the challenge, unusual traffic</div></body></html>"
        with self.assertRaises(self.SE.Blocked):
            self.SE.search("bing", "csr ngo", getter=lambda url, timeout=30: (200, page))
        with self.assertRaises(self.SE.Blocked):
            self.SE.search("ddg", "csr ngo", getter=lambda url, timeout=30: (202, "<html>anomaly</html>"))

    def test_R6_searxng_adapter_exists_and_is_off_by_default(self):
        self.assertFalse(self.v["settings"]["searxng_enabled"])
        r = self.SE.search("searxng", "q", getter=lambda url, timeout=30: (200, json.dumps({"results": [{"url": "https://a.org/x", "title": "t", "content": "c"}]})))
        self.assertEqual(r[0]["engine"], "searxng")
        called = []
        rep, *_ = self._run(search=lambda e, q, **k: called.append(e) or [])
        self.assertNotIn("searxng", called)                                                  # OFF: never called by the weekly run

    # --- 5 canonicalise, harvest, dedupe
    def test_R6_canonical_urls(self):
        c = self.D.canonical
        self.assertEqual(c("HTTP://www.Example.com/csr/index.html?utm_source=x&b=2&a=1#top"), "https://example.com/csr?a=1&b=2")
        self.assertEqual(c("https://example.com/csr/"), c("https://www.example.com/csr"))
        self.assertEqual(c("https://cms.example.in:8000/a/"), "https://cms.example.in:8000/a")
        self.assertEqual(c("ftp://x.org/a"), "")

    def test_R6_harvest_dedupes_against_registry_known_routes_and_skip_domains(self):
        D = self.D
        reg = {"urls": {}}
        known = {D.canonical("https://www.iglonline.net/csr")}
        res = {"q1": [dict(url="https://www.iglonline.net/csr?utm_source=x", title="IGL CSR", snippet="", rank=1, engine="bing"),
                      dict(url="https://new.example.org/call", title="Call", snippet="s", rank=2, engine="bing"),
                      dict(url="https://www.facebook.com/somepage", title="fb", snippet="", rank=3, engine="bing")],
               "q2": [dict(url="https://new.example.org/call/", title="Call", snippet="s", rank=1, engine="ddg")]}
        new, per_q = D.harvest(res, reg, known, self.today, self.v["skip_domains"])
        self.assertEqual([n["canon"] for n in new], ["https://new.example.org/call"])
        self.assertEqual(per_q["q1"], (3, 1))
        self.assertEqual(per_q["q2"], (1, 0))                                               # same page via another query/engine: not new
        self.assertEqual(len(reg["urls"]["https://new.example.org/call"]["hits"]), 2)
        self.assertEqual(reg["urls"]["https://facebook.com/somepage"]["status"], "dropped")  # skip domain: counted, stored with its reason
        self.assertNotIn(D.canonical("https://www.iglonline.net/csr"), reg["urls"])           # known route: never "discovered"

    # --- 6 code triage
    def test_R6_code_triage_keeps_signal_and_drops_junk_with_a_reason(self):
        T = lambda **e: self.D.code_triage(dict(url=e.pop("url", "https://x.org/a"), title=e.get("title", ""), snippet=e.get("snippet", "")), self.v, [])   # noqa: E731
        self.assertTrue(T(title="Expression of interest for NGOs", url="https://x.org/eoi.pdf")["keep"])
        self.assertFalse(T(title="Cheap shoes sale", snippet="best price")["keep"])
        self.assertIn("no CSR", T(title="Cheap shoes sale")["reason"])
        self.assertFalse(T(title="Recruitment of clerks 2026", snippet="vacancy")["keep"])
        self.assertIn("job", T(title="Walk-in hiring for accountants")["reason"])
        self.assertFalse(T(title="CSR image", url="https://x.org/a.jpg")["keep"])
        hi = T(title="सीएसआर के लिए आवेदन आमंत्रित", url="https://x.in/a")
        self.assertTrue(hi["keep"])
        better = T(title="CSR call for proposals FY 2026-27 NGOs", url="https://csr.gov.in/x.pdf")
        self.assertGreater(better["score"], hi["score"])

    # --- 7 model triage
    def _cands(self, n):
        return [dict(canon=f"https://x.org/{i}", id=f"r{i}", url=f"https://x.org/{i}", title=f"CSR call {i}", snippet="NGOs may apply", cls="other", score=1) for i in range(n)]

    def test_R6_model_triage_sends_50_per_call_at_level_low_and_validates(self):
        seen = []

        def fake(prompt, key, log=print, **kw):
            ids = re.findall(r"\nid: (r\d+)", prompt)
            seen.append(len(ids))
            return [dict(id=i, relevance="yes", kind="open_call", funder="F", why="w") for i in ids]
        import re
        labels, cut, quota, calls = self.D.model_triage(self._cands(120), 20, 50, call=fake)
        self.assertEqual(seen, [50, 50, 20])
        self.assertEqual((len(labels), cut, quota, calls), (120, [], False, 3))

    def test_R6_real_gemini_call_gets_level_discovery_triage(self):
        levels = []
        with mock.patch.object(gemini, "call", lambda prompt, key, log=print, level=None, **k: levels.append(level) or []):
            self.D.model_triage(self._cands(3), 20, 50)
        self.assertEqual(levels, ["discovery_triage"])
        self.assertEqual(C.MODEL_LEVELS["discovery_triage"], "low")

    def test_R6_weekly_cap_cuts_survivors_and_lists_them_never_silently(self):
        fake = lambda prompt, key, log=print, **kw: []                                       # noqa: E731
        labels, cut, quota, calls = self.D.model_triage(self._cands(130), 2, 50, call=fake)
        self.assertEqual(calls, 2)
        self.assertEqual(len(cut), 30)                                                      # 130 - 2*50 listed, none lost
        self.assertEqual(cut[0], "https://x.org/100")

    def test_R6_unlabelled_or_invalid_items_stay_pending_not_dropped(self):
        import re

        def fake(prompt, key, log=print, **kw):
            ids = re.findall(r"\nid: (r\d+)", prompt)
            return [dict(id=ids[0], relevance="yes", kind="open_call", funder="", why="ok"), dict(id=ids[1], relevance="definitely", kind="open_call"), dict(id="zzz", relevance="no", kind="other")]
        labels, cut, quota, calls = self.D.model_triage(self._cands(4), 20, 50, call=fake)
        self.assertEqual(list(labels), ["https://x.org/0"])                                  # only the valid one; the rest are simply absent (pending)

    def test_R6_quota_stops_triage_and_leaves_the_rest_pending(self):
        def fake(prompt, key, log=print, **kw):
            raise gemini.QuotaExhausted("resets in 3h")
        labels, cut, quota, calls = self.D.model_triage(self._cands(60), 20, 50, call=fake)
        self.assertTrue(quota)
        self.assertEqual(len(cut), 60)

    # --- the weekly run end to end with fakes
    def _run(self, search=None, call=None, plan=None, read=False, **kw):
        import re

        def default_search(engine, q, **k):
            return [dict(url=f"https://funder{abs(hash(q)) % 7}.example.org/csr-call-ngo", title="CSR call for proposals NGOs", snippet="NGOs may apply for CSR grants", rank=1, engine=engine),
                    dict(url="https://shop.example.com/shoes", title="Cheap shoes", snippet="sale", rank=2, engine=engine)]

        def default_call(prompt, key, log=print, **kw):
            return [dict(id=i, relevance="yes", kind="open_call", funder="F", why="NGO call") for i in re.findall(r"\nid: (r\d+)", prompt)]
        return self.D.run_week(self.today, vocab=self.v, qlog={"queries": {}}, registry={"urls": {}}, ds={}, companies=[], known=set(), search=search or default_search,
                               call=call or default_call, sleep=lambda s: None, log=lambda *a: None, plan=plan or self.D.plan_week(self.v, {"queries": {}}, self.today)[:6], read=read, **kw)

    def test_R6_weekly_run_end_to_end_report_registry_and_yield(self):
        rep, qlog, reg, ds = self._run()
        self.assertEqual(rep["queries"], 6)
        self.assertEqual(rep["engine_requests"], {"bing": 6, "ddg": 6})
        self.assertGreater(rep["new_urls"], 0)
        self.assertEqual(rep["code_dropped"], 1)                                            # the shoe shop link: dropped by code with its reason
        shoe = [e for e in reg["urls"].values() if "shop.example.com" in e["url"]][0]
        self.assertEqual(shoe["status"], "dropped")
        self.assertIn("no CSR", shoe["drop_reason"])
        self.assertEqual(rep["dropped"][0]["reason"], shoe["drop_reason"])
        self.assertEqual(rep["yes"], rep["triaged"])
        self.assertTrue(all(e["status"] in ("to_read", "dropped") for e in reg["urls"].values()))
        self.assertTrue(rep["found"] and all(f["relevance"] == "yes" for f in rep["found"]))
        self.assertEqual(len(qlog["queries"]), 6)
        self.assertTrue(all(r["runs"] == 1 for r in qlog["queries"].values()))
        self.assertEqual(ds["last_run"], "2026-12-05")
        self.assertTrue(rep["line"].startswith("6 queries"))

    def test_R6_captcha_stops_that_engine_for_the_run_and_is_a_health_note(self):
        def search(engine, q, **k):
            if engine == "bing":
                raise self.SE.Blocked("bing blocked or asked for a captcha (http 200)")
            return [dict(url="https://funder.example.org/csr-call-ngo", title="CSR call for proposals NGOs", snippet="NGOs may apply", rank=1, engine="ddg")]
        rep, *_ = self._run(search=search)
        self.assertEqual(rep["engine_requests"]["bing"], 0)
        self.assertEqual(rep["engine_requests"]["ddg"], 6)
        self.assertIn("bing", rep["stopped"])
        self.assertEqual(sum(1 for h in rep["health"] if "bing" in h), 1)                    # one note, not one per query

    def test_R6_engine_returning_off_topic_results_is_stopped_with_a_health_note(self):
        def junk(engine, q, **k):
            return [dict(url=f"https://shop{abs(hash((q, i))) % 9999}.example.com/p", title="Free call online dialer", snippet="phone app", rank=i, engine=engine) for i in range(10)]
        rep, *_ = self._run(search=junk, plan=self.D.plan_week(self.v, {"queries": {}}, self.today)[:12])
        self.assertIn("bing", rep["stopped"])
        self.assertIn("off-topic", rep["stopped"]["bing"])
        self.assertEqual(rep["engine_requests"]["bing"], 6)                                  # stopped at the 6th query, not after all 12
        self.assertEqual(sum(1 for h in rep["health"] if "bing" in h and "off-topic" in h), 1)
        self.assertTrue(any("every search engine is blocked" in h for h in rep["health"]))   # both engines degraded: the run stops itself

    def test_R6_good_engine_is_not_stopped_by_the_quality_guard(self):
        rep, *_ = self._run(plan=self.D.plan_week(self.v, {"queries": {}}, self.today)[:12])
        self.assertEqual(rep["stopped"], {})
        self.assertEqual(rep["engine_requests"], {"bing": 12, "ddg": 12})

    def test_R6_all_engines_blocked_stops_the_run_with_a_health_note(self):
        def search(engine, q, **k):
            raise self.SE.Blocked("blocked")
        rep, *_ = self._run(search=search)
        self.assertTrue(any("every search engine is blocked" in h for h in rep["health"]))
        self.assertEqual(rep["new_urls"], 0)

    def test_R6_cut_candidates_stay_pending_and_go_first_next_week(self):
        v = json.loads(json.dumps(self.v))
        v["settings"]["max_model_calls_per_week"] = 1
        v["settings"]["triage_batch"] = 2
        import re

        def search(engine, q, **k):
            n = abs(hash((q, engine))) % 100000
            return [dict(url=f"https://funder{n}.example.org/csr-call-ngo", title=f"CSR call for proposals NGOs {n}", snippet="NGOs may apply", rank=1, engine=engine)]

        def call(prompt, key, log=print, **kw):
            return [dict(id=i, relevance="maybe", kind="csr_route", funder="", why="w") for i in re.findall(r"\nid: (r\d+)", prompt)]
        rep, qlog, reg, ds = self.D.run_week(self.today, vocab=v, qlog={"queries": {}}, registry={"urls": {}}, ds={}, companies=[], known=set(), search=search, call=call,
                                              sleep=lambda s: None, log=lambda *a: None, plan=self.D.plan_week(v, {"queries": {}}, self.today)[:5], read=False)
        self.assertEqual(rep["model_calls"], 1)
        self.assertEqual(rep["triaged"], 2)
        self.assertEqual(len(rep["cut"]), rep["new_urls"] - 2)
        pend = [k for k, e in reg["urls"].items() if e["status"] == "pending_model"]
        self.assertEqual(len(pend), len(rep["cut"]))


SBI_TEXT = ("SBI Foundation Request for Proposal. This Request for Proposal (RFP) is to invite potential grantees with a proven track record in the field of Integrated Rural Development.\n"
            "Registered NGOs may submit the technical and financial proposal via email before the closing deadline.\n"
            "The last date of submission of proposals is 23rd October 2026.\n"
            "Apply form [https://sbifoundation.example/rfp/form.pdf] and Guidelines [https://sbifoundation.example/guidelines.pdf] and Login [https://sbifoundation.example/login]")


def _judge_rec(**kw):
    rec = dict(id="p1", opportunity="yes", kind="open_call", funder="SBI Foundation", what_funded="integrated rural development", who_may_apply="ngo_allowed",
               geography="pan India", deadline_text="23rd October 2026", cycle="open_now", how_to_apply="submit the technical and financial proposal via email",
               fit_note="health fits", quotes=dict(opportunity="invite potential grantees with a proven track record", who_may_apply="Registered NGOs may submit the technical and financial proposal",
                                                  deadline="The last date of submission of proposals is 23rd October 2026", how_to_apply="submit the technical and financial proposal via email"))
    rec.update(kw)
    return rec


class DiscoveryRead(unittest.TestCase):
    """S6 (steps 8 to 11): deep read with one hop, judge with verbatim quotes, store and route, add_link. No network, no model."""

    def setUp(self):
        from tradar import discovery as D, discovery_read as DR, add_link as AL
        self.D, self.DR, self.AL = D, DR, AL
        self.today = datetime.date(2026, 12, 1)
        self.companies = __import__("tradar.csr_companies", fromlist=["x"]).load()

    def _fa(self, pages):
        def fa(srcs, old, **k):
            return {s["pid"]: (dict(pid=s["pid"], status=200, text=pages[s["url"]], how="plain", error="") if s["url"] in pages else dict(pid=s["pid"], status=None, text="", how="", error="http 404")) for s in srcs}
        return fa

    def _pdfr(self, docs):
        def r(url, d):
            if url in docs:
                return docs[url], "pdftotext", "", "sha", ""
            return "", "", "download failed (URLError)", "", ""
        return r

    # --- 8 deep read
    def test_R6_hop_links_pick_forms_and_guidelines_skip_login_and_social(self):
        text = "Apply form [https://x.example/rfp/form.pdf]\nGuidelines [https://x.example/guidelines.pdf]\nLogin [https://x.example/login]\nFacebook [https://facebook.com/x]\nAbout us [https://x.example/about]\nCSR proposal format [https://x.example/csr-proposal]"
        hops = self.DR.hop_links(text, "https://x.example/page")
        self.assertEqual(len(hops), 3)
        self.assertNotIn("https://x.example/login", hops)
        self.assertNotIn("https://facebook.com/x", hops)
        self.assertNotIn("https://x.example/about", hops)
        self.assertEqual(hops[0].endswith(".pdf"), True)                                  # PDFs first

    def test_R6_deep_read_follows_exactly_one_hop(self):
        pages = {"https://sbifoundation.example/rfp": SBI_TEXT + "\nMore [https://sbifoundation.example/more-guidelines]"}
        docs = {"https://sbifoundation.example/rfp/form.pdf": "FORM: name of the NGO, registration number " * 5,
                "https://sbifoundation.example/guidelines.pdf": "GUIDELINES: eligible NGOs need three years of work " * 5 + " Hop [https://sbifoundation.example/deeper-guidelines.pdf]"}
        r = self.DR.deep_read(dict(url="https://sbifoundation.example/rfp"), fetch_all=self._fa(pages), pdf_reader=self._pdfr(docs))
        urls = [u for u, _ in r["sources"]]
        self.assertIn("https://sbifoundation.example/rfp/form.pdf", urls)
        self.assertIn("https://sbifoundation.example/guidelines.pdf", urls)
        self.assertNotIn("https://sbifoundation.example/deeper-guidelines.pdf", urls)       # one hop, not two
        self.assertNotIn("https://sbifoundation.example/login", urls)
        self.assertIn("=== SOURCE: https://sbifoundation.example/rfp ===", r["text"])

    def test_R6_garbled_ocr_pdf_is_not_judged_and_is_listed(self):
        reg = {"urls": {"https://x.example/scan": dict(url="https://x.example/scan.pdf", status="to_read", title="Scan")}}
        reg["urls"]["https://x.example/scan"]["url"] = "https://x.example/scan.pdf"
        garbled = lambda url, d: ("xx", "ocr GARBLED (latin junk; vision fallback off): open the scan", "", "sha", "")      # noqa: E731
        called = []
        rep, _ = self.DR.process(reg, self.today, 5, [], pdf_reader=garbled, call=lambda *a, **k: called.append(1) or [], opps={"items": {}}, save_pages=False)
        self.assertEqual(called, [])
        self.assertEqual(rep["judged"], 0)
        self.assertEqual(reg["urls"]["https://x.example/scan"]["status"], "read_failed")
        self.assertIn("garbage", rep["unread"][0]["reason"])

    # --- 9 judge: quotes verified by Python
    def test_R6_verbatim_quotes_verify_and_a_fabricated_quote_becomes_not_verified(self):
        good = self.DR.check_quotes(_judge_rec(), SBI_TEXT)
        self.assertEqual(good["opportunity"], "yes")
        self.assertTrue(all(good["verified"].values()))
        bad = self.DR.check_quotes(_judge_rec(quotes=dict(opportunity="a grant of Rs 50 lakh is available", who_may_apply="NGOs of all kinds may apply anywhere",
                                                          deadline="last date 5 January 2027", how_to_apply="post a hard copy"), deadline_text="5 January 2027"), SBI_TEXT)
        self.assertEqual(bad["opportunity"], "unclear")                                     # yes needs a verified quote
        self.assertEqual(bad["who_may_apply"], "NOT VERIFIED")
        self.assertEqual(bad["deadline_text"], "NOT VERIFIED")
        self.assertEqual(bad["how_to_apply"], "NOT VERIFIED")
        self.assertEqual(bad["quotes"]["opportunity"], "")
        self.assertIn("downgraded", bad)

    def test_R6_judge_runs_at_level_discovery_judge_and_ignores_invalid_items(self):
        levels = []
        with mock.patch.object(gemini, "call", lambda prompt, key, log=print, level=None, **k: levels.append(level) or [_judge_rec(), dict(id="p2", opportunity="maybe!", kind="open_call"), dict(id="zz")]):
            out = self.DR.judge_batch([dict(id="p1", url="u1", text=SBI_TEXT), dict(id="p2", url="u2", text="x")])
        self.assertEqual(levels, ["discovery_judge"])
        self.assertEqual(C.MODEL_LEVELS["discovery_judge"], "medium")
        self.assertEqual(list(out), ["p1"])                                                 # p2 invalid, zz unknown: absent, not guessed

    # --- 10 store and route
    def test_R6_sbi_gram_seva_rfp_is_a_closed_call_after_its_date_and_open_before_it(self):
        rec = self.DR.check_quotes(_judge_rec(), SBI_TEXT)
        self.assertEqual(self.DR.route(rec, "https://sbifoundation.in/rfp", self.companies, datetime.date(2026, 12, 1)), "calls_closed")
        self.assertEqual(self.DR.route(rec, "https://sbifoundation.in/rfp", self.companies, datetime.date(2026, 10, 23)), "calls_open")      # last day still open
        self.assertTrue(self.DR.is_closed(self.DR.check_quotes(_judge_rec(cycle="closed", deadline_text=""), SBI_TEXT), datetime.date(2026, 1, 1)))

    def test_R6_routes_by_kind_and_by_whether_the_funder_is_already_watched(self):
        r = lambda **k: self.DR.route(self.DR.check_quotes(_judge_rec(**k), SBI_TEXT), "https://newfunder.example.org/csr", self.companies, self.today)   # noqa: E731
        self.assertEqual(r(kind="csr_route", deadline_text="", funder="Brand New Foundation"), "new_company_candidate")
        self.assertEqual(self.DR.route(self.DR.check_quotes(_judge_rec(kind="csr_route", funder="NBCC"), SBI_TEXT), "https://www.nbccindia.in/x", self.companies, self.today), "known_company_page")
        self.assertEqual(r(kind="scheme"), "scheme_candidate")
        self.assertEqual(r(kind="news"), "news")
        self.assertEqual(r(opportunity="no"), "not_an_opportunity")
        self.assertEqual(self.DR.route(self.DR.check_quotes(_judge_rec(quotes={}), SBI_TEXT), "https://x.example/a", self.companies, self.today), "unclear_check")

    def test_R6_process_stores_routes_uses_one_call_per_three_pages_and_lists_cut(self):
        pages = {f"https://f{i}.example/call": SBI_TEXT for i in range(4)}
        reg = {"urls": {f"https://f{i}.example/call": dict(url=f"https://f{i}.example/call", status="to_read", title=f"t{i}", score=4 - i) for i in range(4)}}
        calls = []

        def call(prompt, key, log=print, **kw):
            ids = re.findall(r"=== id: (p\d+) \|", prompt)
            calls.append(ids)
            return [_judge_rec(id=i) for i in ids]
        import re
        rep, opps = self.DR.process(reg, self.today, 1, self.companies, fetch_all=self._fa(pages), pdf_reader=self._pdfr({}), call=call, opps={"items": {}}, save_pages=False)
        self.assertEqual([len(c) for c in calls], [3])                                       # budget 1: one call of 3 pages
        self.assertEqual(rep["judged"], 3)
        self.assertEqual(len(rep["cut"]), 1)                                                # the 4th page listed, not lost
        self.assertEqual(rep["cut"][0]["reason"], "weekly model-call budget used")
        self.assertEqual(sum(1 for e in reg["urls"].values() if e["status"] == "to_read"), 1)   # stays to_read for next run
        self.assertEqual(len(opps["items"]), 3)
        self.assertEqual(rep["routed"], {"calls_closed": 3})                                 # 23 Oct 2026 has passed on 1 Dec

    # --- 11 add_link
    def test_R6_forwarded_link_is_read_judged_now_and_reported_with_its_quote(self):
        pages = {"https://newfunder.example.org/ngo-call": "Call for NGOs\n" + SBI_TEXT.replace("23rd October 2026", "15th January 2027")}
        rec = _judge_rec(deadline_text="15th January 2027", quotes=dict(opportunity="invite potential grantees with a proven track record", who_may_apply="Registered NGOs may submit the technical and financial proposal",
                                                                         deadline="15th January 2027", how_to_apply="submit the technical and financial proposal via email"))
        rows, reg, opps, rep = self.AL.add(["https://newfunder.example.org/ngo-call?utm_source=wa"], self.today, registry={"urls": {}}, opps={"items": {}}, companies=self.companies,
                                           fetch_all=self._fa({"https://newfunder.example.org/ngo-call?utm_source=wa": pages["https://newfunder.example.org/ngo-call"]}),
                                           pdf_reader=self._pdfr({}), call=lambda p, k, log=print, **kw: [dict(rec, id="p1")])
        self.assertTrue(rows[0][1].startswith("judged: calls_open"))
        self.assertIn("invite potential grantees", rows[0][2])
        self.assertEqual(rep["model_calls"], 1)
        self.assertEqual(reg["urls"]["https://newfunder.example.org/ngo-call"]["source"], "inbox")

    def test_R6_forwarded_link_that_is_a_watched_route_or_already_judged_costs_no_model_call(self):
        called = []
        rows, reg, opps, rep = self.AL.add(["https://www.iglonline.net/csr"], self.today, registry={"urls": {}}, opps={"items": {}}, companies=self.companies,
                                           call=lambda *a, **k: called.append(1) or [])
        self.assertEqual(rows[0][1], "already_watched:igl")
        self.assertEqual(called, [])
        reg2 = {"urls": {"https://done.example.org/x": dict(url="https://done.example.org/x", status="judged")}}
        rows2, *_ = self.AL.add(["https://done.example.org/x"], self.today, registry=reg2, opps={"items": {}}, companies=self.companies, call=lambda *a, **k: called.append(1) or [])
        self.assertTrue(rows2[0][1].startswith("already judged earlier"))
        self.assertEqual(called, [])

    def test_R6_inbox_file_lines_move_to_done_with_the_outcome_and_nothing_is_deleted(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            inbox, done = os.path.join(d, "inbox.txt"), os.path.join(d, "done.txt")
            open(inbox, "w").write("# my links\nhttps://a.example.org/x\nhttps://b.example.org/y\n")
            self.assertEqual(self.AL.inbox_lines(inbox), ["https://a.example.org/x", "https://b.example.org/y"])
            self.AL.finish_inbox([("https://a.example.org/x", "https://a.example.org/x", "")], {"https://a.example.org/x": "judged: calls_open"}, self.today, path=inbox, done=done)
            self.assertEqual(self.AL.inbox_lines(inbox), ["https://b.example.org/y"])        # unprocessed line stays
            self.assertIn("2026-12-01 | judged: calls_open | https://a.example.org/x", open(done).read())
            self.assertIn("# my links", open(inbox).read())                                  # comments kept

    # --- weekly run shares one budget
    def test_R6_weekly_run_triage_and_judge_share_the_20_call_budget(self):
        import re
        D = self.D
        v = D.load_vocab()
        calls = {"triage": 0, "judge": 0}

        def search(engine, q, **k):
            n = abs(hash((q,))) % 1000
            return [dict(url=f"https://funder{n}.example.org/csr-call-ngo", title="CSR call for proposals NGOs", snippet="NGOs may apply for CSR grant", rank=1, engine=engine)]

        def call(prompt, key, log=print, **kw):
            if "discovery triage" in prompt:
                calls["triage"] += 1
                return [dict(id=i, relevance="yes", kind="open_call", funder="F", why="w") for i in re.findall(r"\nid: (r\d+)", prompt)]
            calls["judge"] += 1
            return [_judge_rec(id=i, deadline_text="", quotes=dict(opportunity="invite potential grantees with a proven track record", who_may_apply="Registered NGOs may submit the technical and financial proposal",
                                                                    deadline="", how_to_apply="submit the technical and financial proposal via email")) for i in re.findall(r"=== id: (p\d+) \|", prompt)]
        fa = lambda srcs, old, **k: {s["pid"]: dict(pid=s["pid"], status=200, text=SBI_TEXT, how="plain", error="") for s in srcs}      # noqa: E731
        with mock.patch.object(self.DR, "PAGES_DIR", tempfile_dir()):
            rep, ql, reg, ds = D.run_week(self.today, vocab=v, qlog={"queries": {}}, registry={"urls": {}}, ds={}, companies=[], known=set(), search=search, call=call,
                                          sleep=lambda s: None, log=lambda *a: None, plan=D.plan_week(v, {"queries": {}}, self.today)[:8], read=True, fetch_all=fa,
                                          pdf_reader=self._pdfr({}), opps={"items": {}})
        self.assertGreater(calls["triage"], 0)
        self.assertGreater(calls["judge"], 0)
        self.assertEqual(rep["model_calls"], calls["triage"] + calls["judge"])
        self.assertLessEqual(rep["model_calls"], 20)
        self.assertEqual(rep["read"]["judged"], len(rep["opps"]["items"]))
        self.assertTrue(rep["read"]["new_found"])


def tempfile_dir():
    import tempfile
    return tempfile.mkdtemp()


DPE_TEXT = """F.No. 8/2/2018-Dir (CSR) (FTS-11223)
Government of India
Dated 3rd August, 2026
OFFICE MEMORANDUM
Subject: Alignment of CSR expenditure of Central Public Enterprises (CPSEs) with
national priorities - common theme for the FY 2026-27 and 2027-28 - regarding
The undersigned is directed to state that in supersession of this Department's
O.M. of even no. dated 18th June, 2026 (copy enclosed) on the subject mentioned above,
the competent authority has approved the following themes as the common theme for CSR activities by CPSEs for
the FY 2026-27 and 2027-28:
Health
a. PM TB Mukt Bharat Abhiyaan
Nutrition: Anganwadi infrastructure
Development to Sporting Activities
Innovative Livelihood Enhancement
Water Conservation
PM Internship Scheme
Kailash Bhandari
Dated 18th June, 2026
OFFICE MEMORANDUM
the following themes: (1) Nutrition: Anganwadi infrastructure (ii) Development to Sporting Activities (III) Innovative Livelihood Enhancement
"""


class Channel3(unittest.TestCase):
    """S7: DPE memo verified from source, csr.gov.in once, scheme store. No network, no model."""

    def setUp(self):
        from tradar import dpe_memo, csr_gov_once, schemes
        self.dpe, self.gov, self.sch = dpe_memo, csr_gov_once, schemes
        self.today = datetime.date(2026, 12, 1)

    # --- DPE memo
    def test_R6_dpe_memo_claims_are_verified_line_by_line_from_the_text(self):
        v = self.dpe.verify(DPE_TEXT)
        self.assertEqual(v["memo_date_iso"], "2026-08-03")
        self.assertTrue(v["all_claims_found"])
        self.assertEqual(len(v["themes"]), 6)
        self.assertTrue(all(t["found"] and t["quote"] for t in v["themes"]))
        self.assertIn("PM TB Mukt Bharat Abhiyaan", v["themes"][0]["quote"])
        self.assertIn("CPSEs", v["applies_to"])
        self.assertIn("supersession", v["supersedes"])
        self.assertEqual(sorted(v["older_memo_themes"]), sorted(["Nutrition: Anganwadi infrastructure", "Sporting activities", "Innovative Livelihood Enhancement (ITIs, PMDDKY districts)"]))

    def test_R6_dpe_memo_missing_theme_is_reported_not_assumed(self):
        v = self.dpe.verify(DPE_TEXT.replace("Water Conservation", "Something else"))
        self.assertFalse(v["all_claims_found"])
        self.assertFalse([t for t in v["themes"] if t["theme"] == "Water Conservation"][0]["found"])

    def test_R6_dpe_memo_run_stores_nothing_when_the_pdf_cannot_be_read(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = self.dpe.run(reader=lambda url: dict(text="", error="site certificate invalid"), path=os.path.join(d, "m.json"))
            self.assertFalse(out["ok"])
            self.assertFalse(os.path.exists(os.path.join(d, "m.json")))

    # --- csr.gov.in once
    def test_R6_csr_gov_in_captcha_pages_are_handed_back_not_solved(self):
        import tempfile
        gated = "State Wise\n Enter Captcha\n Captcha: \n Refresh Captcha\n Submit"
        readable = "x" * 2000

        def fetch_one(src, old):
            return dict(status=200, how="chrome", text=readable if "dynamic" in src["url"] else gated, error="")
        with tempfile.TemporaryDirectory() as d:
            out = self.gov.run(fetch_one=fetch_one, path=os.path.join(d, "o.json"), today=self.today)
        self.assertEqual(sorted(out["hand_back"]), ["company_wise", "sector_wise", "state_wise"])
        self.assertEqual(out["pages"]["dynamic_report"]["state"], "readable")
        self.assertIn("never solves captchas", out["how_to"])

    # --- scheme store
    def test_R6_scheme_seed_has_names_and_public_urls_but_no_hand_typed_facts(self):
        seeds = self.sch.load_seed()
        self.assertGreaterEqual(len(seeds), 6)
        for s in seeds:
            self.assertTrue(all(u["public"] and u["url"].startswith("https://") for u in s["urls"]))
            self.assertNotIn("eligibility", s)
            self.assertNotIn("cycle", s)

    def _rec(self, **kw):
        r = dict(id="s1", name="Test Scheme", body="Ministry of X", kind="govt_scheme", ngo_role="ngo_can_apply", eligibility_text="registered NGOs with three years of work", cycle="annual",
                 next_window_text="applications open 1 April to 30 April 2027", how_to_apply="apply on the portal", geography="pan India", ches_fit_note="screening fits",
                 quotes=dict(ngo_role="registered NGOs may apply", eligibility="NGOs with three years of work", window="applications open 1 April to 30 April 2027", how_to_apply="apply on the portal"))
        r.update(kw)
        return r

    PAGE = "Test Scheme. Registered NGOs may apply. NGOs with three years of work are eligible. Applications open 1 April to 30 April 2027. Apply on the portal."

    def _seeds(self):
        return [dict(id="t1", name="Test Scheme", body="X", urls=[dict(url="https://x.example/scheme", role="route_page", kind="page", public=True)])]

    def _fa(self, text):
        return lambda srcs, old, **k: {s["pid"]: dict(pid=s["pid"], status=200, text=text, how="plain", error="") for s in srcs}

    def test_R6_scheme_quotes_are_verified_by_python(self):
        good = self.sch.check_quotes(self._rec(), self.PAGE)
        self.assertTrue(all(good["verified"].values()))
        bad = self.sch.check_quotes(self._rec(quotes=dict(ngo_role="all NGOs get Rs 5 lakh", eligibility="", window="open all year", how_to_apply="post a form")), self.PAGE)
        self.assertEqual(bad["ngo_role"], "NOT VERIFIED")
        self.assertEqual(bad["next_window_text"], "NOT VERIFIED")
        self.assertEqual(bad["how_to_apply"], "NOT VERIFIED")

    def test_R6_unchanged_page_costs_no_model_call_changed_page_alerts_with_old_and_new(self):
        calls = []

        def call(prompt, key, log=print, **kw):
            calls.append(1)
            return [self._rec(id="s1", **self._new)]
        self._new = {}
        rep1, store = self.sch.run_week(self.today, seeds=self._seeds(), store={"items": {}}, fetch_all=self._fa(self.PAGE), pdf_reader=lambda u, d: ("", "", "x", "", ""), call=call)
        self.assertEqual((rep1["judged"], rep1["model_calls"], len(calls)), (1, 1, 1))
        rep2, store = self.sch.run_week(datetime.date(2026, 12, 8), seeds=self._seeds(), store=store, fetch_all=self._fa(self.PAGE), pdf_reader=lambda u, d: ("", "", "x", "", ""), call=call)
        self.assertEqual((rep2["unchanged"], rep2["model_calls"], len(calls)), (1, 0, 1))          # same text: no call
        page2 = self.PAGE.replace("1 April to 30 April 2027", "1 June to 30 June 2027")
        self._new = dict(next_window_text="applications open 1 June to 30 June 2027", quotes=dict(ngo_role="registered NGOs may apply", eligibility="NGOs with three years of work", window="applications open 1 June to 30 June 2027", how_to_apply="apply on the portal"))
        rep3, store = self.sch.run_week(datetime.date(2026, 12, 15), seeds=self._seeds(), store=store, fetch_all=self._fa(page2), pdf_reader=lambda u, d: ("", "", "x", "", ""), call=call)
        self.assertEqual(rep3["model_calls"], 1)
        self.assertEqual(len(rep3["alerts"]), 1)
        d = rep3["alerts"][0]["diffs"][0]
        self.assertEqual(d["field"], "next_window_text")
        self.assertIn("1 April", d["old"])
        self.assertIn("1 June", d["new"])

    def test_R6_scheme_reader_runs_at_level_scheme_high_and_budget_cut_is_listed(self):
        levels = []
        with mock.patch.object(gemini, "call", lambda prompt, key, log=print, level=None, **k: levels.append(level) or []):
            self.sch.read_batch([dict(id="s1", name="n", text=self.PAGE)])
        self.assertEqual(levels, ["scheme"])
        self.assertEqual(C.MODEL_LEVELS["scheme"], "high")
        seeds = [dict(id=f"t{i}", name=f"S{i}", body="", urls=[dict(url=f"https://x{i}.example/s", role="route_page", kind="page", public=True)]) for i in range(5)]
        rep, store = self.sch.run_week(self.today, seeds=seeds, store={"items": {}}, fetch_all=self._fa(self.PAGE), pdf_reader=lambda u, d: ("", "", "x", "", ""),
                                       call=lambda p, k, log=print, **kw: [], budget=1)
        self.assertEqual(rep["model_calls"], 1)
        self.assertEqual(len(rep["cut"]), 3)                                                   # 5 schemes, 2 per call, budget 1: 3 listed, none lost
        self.assertEqual(rep["cut"][0]["reason"], "weekly scheme-read budget used")

    def test_R6_upcoming_window_feeds_the_short_report_line(self):
        rep, store = self.sch.run_week(self.today, seeds=self._seeds(), store={"items": {}}, fetch_all=self._fa(self.PAGE.replace("1 April to 30 April 2027", "15 January 2027")),
                                       pdf_reader=lambda u, d: ("", "", "x", "", ""),
                                       call=lambda p, k, log=print, **kw: [self._rec(id="s1", next_window_text="15 January 2027", quotes=dict(ngo_role="registered NGOs may apply", eligibility="NGOs with three years of work", window="15 January 2027", how_to_apply="apply on the portal"))])
        self.assertEqual(rep["upcoming"][0]["date"], "2027-01-15")
        self.assertIn("15 January 2027", rep["next_window"])

    def test_R6_discovery_scheme_candidates_are_adopted_into_the_store(self):
        opps = {"items": {"https://new.example.org/scheme.pdf": dict(routed="scheme_candidate", url="https://new.example.org/scheme.pdf", funder="Ministry Y", what_funded="x")}}
        store = {"items": {}}
        ids = self.sch.adopt_candidates(opps, self._seeds(), store)
        self.assertEqual(len(ids), 1)
        it = store["items"][ids[0]]
        self.assertEqual(it["source"], "discovery")
        self.assertEqual(it["urls"][0]["kind"], "pdf")
        self.assertEqual(self.sch.adopt_candidates(opps, self._seeds(), store), [])             # not adopted twice? (already in store by url)


class WeeklyStagesInRun(unittest.TestCase):
    """S8: channel 2, channel 3 and discovery inside the real run() path, with fakes. HOLD_SEND untouched."""

    def _go(self, flags=None, due=True, **fakes):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
        import test_funnel as TF
        from tradar import run, company_watch, schemes, discovery, discovery_read
        r = TF.FakeRun()
        calls = {"schemes": 0, "discovery": 0, "saved": 0}

        def fake_schemes(today, store=None, opps=None, log=print, **k):
            calls["schemes"] += 1
            if fakes.get("schemes_crash"):
                raise RuntimeError("boom")
            return dict(date=str(today), schemes=8, read=8, unchanged=6, judged=2, model_calls=1, cut=[], unread=[dict(id="x", name="NACO", url="u", reason="http 503")], health=["scheme page NACO u not read for 3 days (since 2026-12-03, retried daily; last good: never) - http 503"],
                        alerts=[dict(id="nhm", name="National Health Mission", diffs=[dict(field="next_window_text", old="1 April 2027", new="1 June 2027")], url="https://nhm.gov.in/")],
                        upcoming=[], adopted=[], next_window="NHM: 1 June 2027"), store

        def fake_disc(today, **k):
            calls["discovery"] += 1
            return dict(date=str(today), queries=60, line="60 queries, 120 searches, 14 new links, 9 model calls", health=["search engine bing stopped for this run: returns off-topic results"],
                        read=dict(new_found=[dict(url="https://f.example/call", title="CSR call", funder="F", kind="open_call", what="health camps", deadline="", quote="NGOs may apply", routed="calls_open")]),
                        opps={"items": {}}, dropped=[], cut=[]), {"queries": {}}, {"urls": {}}, {}
        patches = [mock.patch.object(run.company_watch, "run_stage", lambda st, today, log=print, **k: (dict(alerts=[], pages=1, pages_ok=1, failed=[], verified_now=[], hand_list=[], health=[], date=str(today)), [])),
                   mock.patch.object(run.schemes, "load_store", lambda: {"items": {}, "last_run": ""}),
                   mock.patch.object(run.schemes, "run_week", fake_schemes),
                   mock.patch.object(run.schemes, "save", lambda *a, **k: calls.__setitem__("saved", calls["saved"] + 1)),
                   mock.patch.object(run.discovery_read, "load_opps", lambda: {"items": {}}),
                   mock.patch.object(run.discovery, "due", lambda ds, today, force=False: due),
                   mock.patch.object(run.discovery, "run_week", fake_disc),
                   mock.patch.object(run.discovery, "save_all", lambda *a, **k: calls.__setitem__("saved", calls["saved"] + 1)),
                   mock.patch.object(run.S, "read_json", (lambda real: (lambda path, default: (flags if path == C.FLAGS_FILE and flags is not None else real(path, default))))(run.S.read_json))]
        for p in patches:
            p.start()
        try:
            r.go(report_v2=True, hold=True, no_company=False)
        finally:
            for p in patches:
                p.stop()
        held = [f for f in os.listdir(os.path.join(r.dir, "outbox")) if f.startswith("held-")]
        h = json.load(open(os.path.join(r.dir, "outbox", held[0])))
        return r, h, calls

    def test_R6_discovery_off_says_so_in_the_short_message_and_never_runs(self):
        r, h, calls = self._go(flags={"HOLD_SEND_UNTIL_APPROVED": True, "DISCOVERY_ENABLED": False})
        self.assertEqual(calls["discovery"], 0)
        self.assertIn("Discovery: OFF, waiting for your OK", h["msgs"][0])
        self.assertLessEqual(len(h["msgs"][0].split("\n")), 8)
        self.assertEqual(r.sent_msgs, [])                                             # HOLD_SEND: nothing delivered

    def test_R6_schemes_run_weekly_and_a_changed_window_shows_in_the_short_message(self):
        r, h, calls = self._go(flags={"HOLD_SEND_UNTIL_APPROVED": True, "DISCOVERY_ENABLED": False})
        self.assertEqual(calls["schemes"], 1)
        self.assertIn("Schemes: 1 changed · next window: NHM: 1 June 2027", h["msgs"][0])
        self.assertEqual(sum(1 for c in r.today["problems"] if "scheme page" in c), 1)   # NACO unread is a named problem

    def test_R6_discovery_on_runs_when_due_and_its_found_items_and_health_line_reach_the_report(self):
        r, h, calls = self._go(flags={"HOLD_SEND_UNTIL_APPROVED": True, "DISCOVERY_ENABLED": True})
        self.assertEqual(calls["discovery"], 1)
        self.assertIn("Discovery: 1 new this week · 60 queries, 120 searches", h["msgs"][0])
        self.assertTrue(any("DISCOVERY: search engine bing stopped" in p for p in r.today["problems"]))
        self.assertEqual(calls["saved"], 2)                                           # schemes store and discovery files each saved once

    def test_R6_discovery_on_but_not_due_this_week_does_not_run(self):
        r, h, calls = self._go(flags={"HOLD_SEND_UNTIL_APPROVED": True, "DISCOVERY_ENABLED": True}, due=False)
        self.assertEqual(calls["discovery"], 0)
        self.assertIn("not due", h["msgs"][0])

    def test_R6_a_crash_in_a_weekly_stage_is_a_problem_line_never_the_end_of_the_tender_run(self):
        r, h, calls = self._go(flags={"HOLD_SEND_UNTIL_APPROVED": True, "DISCOVERY_ENABLED": False}, schemes_crash=True)
        self.assertTrue(any("scheme reads crashed" in p for p in r.today["problems"]))
        self.assertTrue(r.today["A"] or r.today["B"] or r.today["C"])                 # the tender leads were still produced


if __name__ == "__main__":
    unittest.main()
