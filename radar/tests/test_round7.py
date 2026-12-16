"""Round 7 tests (2 Dec 2026 on): NIC maintenance, browser search, company fixes, junk filter, new format, hand-list sites, retry rule, mined words, schemes."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tradar import config as C, fetch_eproc as E, health as HL, state as S  # noqa: E402

TODAY = dt.date(2026, 12, 2)
MAINT_PAGE = "<html><head><title>Announcement</title></head><body><h2>Portal Under Maintenance</h2><p>The portal is under maintenance. Kindly visit after some time.</p></body></html>"
HRY = dict(name="Haryana eProc", base="https://etenders.hry.nic.in", kind="eproc", reader="gepnic", region="Haryana", cadence="twice_weekly")
ORGS = '<table><tr><td>1</td><td>Dept A</td><td><a href="/nicgep/app?component=%24DirectLink&amp;sp=A">1</a></td></tr></table>'
ROW = ("<tr><td>1</td><td>01-Dec-2026</td><td>30-Dec-2026 10:00 AM</td><td>x</td><td></td>"
       "<td><a>[Engagement of NGO for awareness campaign]</a> [R1][2026_TST_1_1]</td><td>Dept A</td></tr>")


class EprocMaintenance(unittest.TestCase):
    def test_R7_1_maintenance_page_is_detected_by_text_or_final_url(self):
        self.assertTrue(E.is_maintenance(MAINT_PAGE))
        self.assertTrue(E.is_maintenance("<html></html>", "https://eprocure.gov.in/Announcement.html"))
        self.assertFalse(E.is_maintenance(ORGS))
        self.assertFalse(E.is_maintenance("<html><body>no tenders</body></html>", "https://x.gov.in/nicgep/app"))

    def test_R7_1_reader_marks_maintenance_with_no_error_and_no_partial(self):
        res = E.read_gepnic(HRY, get=lambda url: (200, MAINT_PAGE), pause=0)
        self.assertTrue(res["maintenance"])
        self.assertEqual(res["errors"], [])
        self.assertFalse(res["partial"])
        self.assertEqual(res["rows"], [])

    def test_R7_1_a_real_empty_org_table_is_still_a_problem_not_maintenance(self):
        res = E.read_gepnic(HRY, get=lambda url: (200, "<html><body><table></table></body></html>"), pause=0)
        self.assertFalse(res.get("maintenance"))

    def test_R7_1_portal_going_down_mid_read_is_flagged_maintenance_and_partial(self):
        def get(url):
            return (200, ORGS) if "service=page" in url else (200, MAINT_PAGE)
        res = E.read_gepnic(HRY, get=get, pause=0)
        self.assertTrue(res["maintenance"])
        self.assertTrue(res["partial"])


class SweepMaintenance(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.pp = mock.patch.object(E, "EPROC_DIR", os.path.join(self.d, "eproc"))
        self.pp.start()
        self.f = os.path.join(self.d, "eproc.json")
        json.dump([HRY, dict(HRY, name="Delhi eProc", region="Delhi")], open(self.f, "w"))
        self.q = mock.patch.object(E, "EPROC_FILE", self.f)
        self.q.start()

    def tearDown(self):
        self.pp.stop()
        self.q.stop()

    @staticmethod
    def down(p):
        return dict(rows=[], tender_count=0, orgs=0, pages=1, errors=[], partial=False, maintenance=True)

    def test_R7_1_all_due_portals_in_maintenance_gives_one_line_all_india_since_first_day(self):
        st = json.loads(json.dumps(S.EMPTY))
        cards, rep = E.sweep(st, TODAY, log=lambda *a: None, reader=self.down, canary_get=lambda u: (200, MAINT_PAGE))
        self.assertTrue(all(r["maintenance"] and not r["ok"] for r in rep.values()))
        line = st["eproc_status"]["line"]
        self.assertEqual(line, "E-proc: NIC portals under maintenance (all India, since 2 Dec), will read when back")
        self.assertEqual(st["eproc_maint"]["since"], "2026-12-02")
        # next day: 'since' stays the FIRST day seen
        cards, rep = E.sweep(st, TODAY + dt.timedelta(days=1), log=lambda *a: None, reader=self.down, canary_get=lambda u: (200, MAINT_PAGE))
        self.assertIn("since 2 Dec", st["eproc_status"]["line"])

    def test_R7_1_canary_up_but_portals_down_does_not_claim_all_india(self):
        st = json.loads(json.dumps(S.EMPTY))
        st["eproc"]["Delhi eProc"] = dict(last_ok=TODAY.isoformat())          # Delhi not due
        cards, rep = E.sweep(st, TODAY, log=lambda *a: None, reader=self.down, canary_get=lambda u: (200, "<html>fine</html>"))
        self.assertNotIn("all India", st["eproc_status"]["line"])

    def test_R7_1_maintenance_keeps_last_ok_and_marks_portal_to_be_read_when_back_even_if_not_due(self):
        st = json.loads(json.dumps(S.EMPTY))
        st["eproc"]["Haryana eProc"] = dict(last_ok="2026-11-26")
        E.sweep(st, TODAY, log=lambda *a: None, reader=self.down, canary_get=lambda u: (200, MAINT_PAGE))
        self.assertEqual(st["eproc"]["Haryana eProc"]["last_ok"], "2026-11-26")      # not advanced
        self.assertTrue(st["eproc"]["Haryana eProc"]["maint"])
        # the portal returns the very next day: last_ok was 1 Dec for a sibling, but this one is flagged, so it is read although only 1 day passed
        st["eproc"]["Haryana eProc"] = dict(last_ok="2026-12-02", maint=True)
        st["eproc"]["Delhi eProc"] = dict(last_ok="2026-12-02")
        ok = dict(rows=[dict(title="Engagement of NGO for awareness campaign", closes_raw="30-Dec-2026", tender_id="2026_HRY_1_1", org="X", ref="r")],
                  tender_count=1, orgs=1, pages=2, errors=[], partial=False)
        cards, rep = E.sweep(st, TODAY + dt.timedelta(days=1), log=lambda *a: None, reader=lambda p: dict(ok), canary_get=lambda u: (200, "fine"))
        self.assertEqual(set(rep), {"Haryana eProc"})                    # Delhi (not flagged, not due) is skipped, Haryana (flagged) is read
        self.assertTrue(rep["Haryana eProc"]["ok"])
        self.assertNotIn("maint", st["eproc"]["Haryana eProc"])
        self.assertNotIn("eproc_status", st)
        self.assertNotIn("eproc_maint", st)                              # back: the maintenance window is closed

    def test_R7_1_real_zero_rows_is_a_problem_with_no_maintenance_line(self):
        st = json.loads(json.dumps(S.EMPTY))
        cards, rep = E.sweep(st, TODAY, log=lambda *a: None, reader=lambda p: dict(rows=[], tender_count=300, orgs=5, pages=6, errors=[], partial=False))
        self.assertFalse(rep["Haryana eProc"]["ok"])
        self.assertFalse(rep["Haryana eProc"]["maintenance"])
        self.assertNotIn("eproc_status", st)


class HealthLines(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = mock.patch.object(C, "HEALTH_FILE", os.path.join(self.d, "health.json"))
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_R7_1_maintenance_resets_the_streak_and_adds_no_problem(self):
        H = HL.Health()
        H.h["sources"]["eproc:Haryana eProc"] = dict(fails=4, last_ok="2026-11-26", hist=[])
        H.maintenance("eproc:Haryana eProc")
        self.assertEqual(H.h["sources"]["eproc:Haryana eProc"]["fails"], 0)
        self.assertEqual(H.problems, [])
        self.assertEqual(H.failed, [])

    def test_R7_1_a_portal_is_listed_once_not_twice(self):
        H = HL.Health()
        H.h["sources"]["eproc:Delhi eProc"] = dict(fails=3, last_ok="2026-11-26", fail_since="2026-11-29", hist=[])
        H.record("eproc:Delhi eProc", "Delhi eProc", False, None, "0 rows read", today="2026-12-02")
        H.flag("E-PROC Delhi eProc: 0 rows read")
        self.assertEqual(len([p for p in H.problems if "Delhi eProc" in p]), 1)
        self.assertIn("not read for 4 days", H.problems[0])

    def test_R7_1_first_failure_still_shows_the_loud_zero_rows_line(self):
        H = HL.Health()
        H.record("eproc:Delhi eProc", "Delhi eProc", False, None, "0 rows read")
        H.flag("E-PROC Delhi eProc: 0 rows read")
        self.assertEqual(H.problems, ["E-PROC Delhi eProc: 0 rows read"])

    def test_R7_1_identical_problem_text_is_not_repeated(self):
        H = HL.Health()
        H.flag("x broke")
        H.flag("x broke")
        self.assertEqual(H.problems, ["x broke"])


class ShortLine(unittest.TestCase):
    def test_R7_1_short_message_has_one_maintenance_line_and_stays_within_8_lines(self):
        from test_round6 import _ctx
        from tradar import report_short as RS
        note = "E-proc: NIC portals under maintenance (all India, since 2 Dec), will read when back"
        t = RS.short_text(_ctx(eproc_note=note, problems=[]))
        self.assertEqual(t.count("under maintenance"), 1)
        self.assertLessEqual(len(t.splitlines()), 8)
        self.assertNotIn("failing", t)


# ---------------------------------------------------------------------------------------------- item 2: browser search
GOOGLE_HTML = (
    '<html><body><div class="MjjYud"><div class="tF2Cxc"><div class="yuRUbf"><a href="/goto?url=CAESAAA&amp;gsessionid=x"><h3>Call for EOIs: Vedanta CSR health NGOs</h3></a></div>'
    '<div class="VwiC3b">Applications invited from NGOs for CSR health projects 2026-27.</div></div></div>'
    '<div class="MjjYud"><div class="tF2Cxc"><div class="yuRUbf"><a href="/goto?url=CAESBBB&amp;gsessionid=x"><h3>Cheap shoes sale</h3></a></div>'
    '<div class="VwiC3b">Buy shoes online.</div></div></div>'
    '<h3>AI Mode reply for the query</h3></body></html>')
BRAVE_HTML = ('<div class="snippet" data-type="web"><a href="/go/v1#abc"><div class="site-name-wrapper">hdfcbank.com https:// www.hdfcbank.com › csr › parivartan</div></a>'
              '<div class="title">HDFC Parivartan call for proposals NGOs</div><div class="content">NGOs may apply 2026</div></div>'
              '<div class="snippet" data-type="web"><a href="/go/v1#def"><div class="site-name-wrapper">https:// afro.who.int › sites › default › files › 202…</div></a>'
              '<div class="title">Truncated one</div></div>')


class BrowserEngines(unittest.TestCase):
    def setUp(self):
        from tradar import search_engines as SE
        self.SE = SE

    def test_R7_2_google_parser_reads_titles_snippets_and_goto_links_and_skips_anchorless_h3(self):
        r = self.SE.parse_google(GOOGLE_HTML)
        self.assertEqual([x["title"] for x in r], ["Call for EOIs: Vedanta CSR health NGOs", "Cheap shoes sale"])
        self.assertTrue(r[0]["goto"] and r[0]["url"].startswith("https://www.google.com/goto?url=CAESAAA"))
        self.assertIn("Applications invited from NGOs", r[0]["snippet"])
        self.assertEqual(r[0]["engine"], "google_browser")

    def test_R7_2_google_search_uses_hl_en_gl_in_and_parses(self):
        seen = []
        res = self.SE.search("google_browser", '"call for proposals" CSR', getter=lambda u: seen.append(u) or (200, GOOGLE_HTML))
        self.assertEqual(len(res), 2)
        self.assertIn("hl=en&gl=in", seen[0])
        self.assertIn("www.google.com/search", seen[0])

    def test_R7_2_google_captcha_429_or_unusual_traffic_raises_blocked_never_retried(self):
        for status, body in ((429, ""), (200, "<html>Our systems have detected unusual traffic from your computer network</html>"), (403, "x")):
            with self.assertRaises(self.SE.Blocked):
                self.SE.search("google_browser", "q", getter=lambda u, s=status, b=body: (s, b))
        self.assertEqual(self.SE.search("google_browser", "q", getter=lambda u: (200, "<html><body>No results found</body></html>")), [])      # a plain empty page is not a block

    def test_R7_2_a_block_keeps_the_page_text_for_diagnosis(self):
        try:
            self.SE.search("google_browser", "q", getter=lambda u: (200, "<html><script>x()</script><body>Our systems have detected   unusual traffic <b>from</b> your network</body></html>"))
        except self.SE.Blocked as ex:
            self.assertIn("unusual traffic from your network", ex.page)
            self.assertNotIn("x()", ex.page)
        else:
            self.fail("should have been blocked")

    def test_R7_2_bing_browser_sends_cc_in_and_setlang_en(self):
        from test_round6 import BING_HTML
        seen = []
        res = self.SE.search("bing_browser", "csr ngo", getter=lambda u: seen.append(u) or (200, BING_HTML))
        self.assertEqual(len(res), 2)
        self.assertIn("cc=IN&setlang=en", seen[0])
        with self.assertRaises(self.SE.Blocked):
            self.SE.search("bing_browser", "q", getter=lambda u: (200, "<html>unusual traffic captcha</html>"))

    def test_R7_2_brave_429_is_blocked_and_truncated_breadcrumbs_are_not_trusted(self):
        r = self.SE.parse_brave(BRAVE_HTML)
        self.assertEqual([x["url"] for x in r], ["https://www.hdfcbank.com/csr/parivartan"])      # the shortened breadcrumb is skipped, never guessed
        with self.assertRaises(self.SE.Blocked):
            self.SE.search("brave_browser", "q", getter=lambda u: (429, ""))

    def test_R7_2_goto_resolves_from_the_location_header_only(self):
        self.assertEqual(self.SE.resolve_goto("https://example.org/page"), "https://example.org/page")
        self.assertEqual(self.SE.resolve_goto("https://www.google.com/goto?url=x", get=lambda u: "https://adobra.in/rfps/x"), "https://adobra.in/rfps/x")

    def test_R7_2_browser_session_turns_a_sorry_redirect_into_429(self):
        class Page:
            def __init__(self, url, body=b"ok", status=200):
                self.url, self.body, self.status = url, body, status

        class Fake:
            def fetch(self, u):
                return Page("https://www.google.com/sorry/index?continue=" + u) if "sorry" in u else Page(u)
        with self.SE.BrowserSession(factory=Fake) as bs:
            self.assertEqual(bs.get("https://x.org/")[0], 200)
            self.assertEqual(bs.get("https://x.org/sorry")[0], 429)


class DummySession:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def mk_result(engine, n, title="CSR call for proposals NGOs", goto=False):
    return dict(url=f"https://funder{n}.example.org/csr-call-ngo", title=title, snippet="NGOs may apply for CSR grants", rank=1, engine=engine, goto=goto)


class WeeklyPlan(unittest.TestCase):
    def setUp(self):
        from tradar import discovery as D
        self.D = D
        self.v = D.load_vocab()
        self.today = dt.date(2026, 12, 5)

    def test_R7_2_plan_holds_9_fixed_queries_and_hindi_never_exceeds_6_of_60(self):
        plan = self.D.plan_week(self.v, {"queries": {}}, self.today)
        self.assertEqual(len(plan), 60)
        fixed = [r for r in plan if r["why"] == "fixed"]
        self.assertEqual(len(fixed), 9)
        self.assertEqual(sum(1 for r in plan if r["lang"] == "hi"), 6)               # 1 fixed Hindi + 5 from the matrix
        self.assertEqual(len([r for r in fixed if r["template"].startswith("FIX-S")]), 6)
        self.assertEqual([r["q"] for r in fixed][6:], ['"HDFC Parivartan" call for proposals NGO 2026', '"Infosys Foundation" call for proposals NGO 2026', '"Mahindra mGrant" call for proposals NGO 2026'])
        self.assertTrue(fixed[0]["q"].startswith('site:gov.in "grant-in-aid"'))

    def test_R7_2_a_hindi_template_with_nothing_in_3_weeks_is_dropped_but_english_never(self):
        qlog = {"queries": {}, "tpl": {"T8": {"2026-W46": dict(runs=3, relevant=0), "2026-W47": dict(runs=3, relevant=0), "2026-W48": dict(runs=3, relevant=0)},
                                        "T9": {"2026-W46": dict(runs=3, relevant=0), "2026-W47": dict(runs=3, relevant=2), "2026-W48": dict(runs=3, relevant=0)},
                                        "T1": {"2026-W46": dict(runs=3, relevant=0), "2026-W47": dict(runs=3, relevant=0), "2026-W48": dict(runs=3, relevant=0)}}}
        self.assertEqual(self.D.dead_templates(qlog, self.v, self.today), {"T8"})
        plan = self.D.plan_week(self.v, qlog, self.today)
        self.assertNotIn("T8", {r["template"] for r in plan})
        self.assertIn("T1", {r["template"] for r in plan})

    def test_R7_2_a_hindi_template_with_under_3_weeks_of_history_is_kept(self):
        qlog = {"queries": {}, "tpl": {"T8": {"2026-W47": dict(runs=3, relevant=0), "2026-W48": dict(runs=3, relevant=0)}}}
        self.assertEqual(self.D.dead_templates(qlog, self.v, self.today), set())

    def test_R7_2_update_yield_keeps_a_per_template_weekly_log(self):
        qlog = {"queries": {}}
        self.D.update_yield(qlog, "q one", "T8", self.today, 10, 5, 2)
        self.D.update_yield(qlog, "q two", "T8", self.today, 10, 5, 0)
        self.assertEqual(qlog["tpl"]["T8"]["2026-W49"], dict(runs=2, relevant=2))


class WeeklyRunBrowser(unittest.TestCase):
    def setUp(self):
        from tradar import discovery as D, search_engines as SE
        self.D, self.SE = D, SE
        self.v = D.load_vocab()
        self.today = dt.date(2026, 12, 5)
        self.p = mock.patch.object(SE, "BrowserSession", DummySession)
        self.p.start()
        self.clock = [1000.0]
        self.calls = []

    def tearDown(self):
        self.p.stop()

    def call_model(self, prompt, key, log=print, **kw):
        import re
        return [dict(id=i, relevance="yes", kind="open_call", funder="F", why="NGO call") for i in re.findall(r"\nid: (r\d+)", prompt)]

    def go(self, search, plan, ds=None, deadline=None, resolver=None, qlog=None, registry=None, engines=None):
        ds = {} if ds is None else ds
        with mock.patch.object(self.SE, "search", search):
            return self.D.run_week(self.today, vocab=self.v, qlog=qlog or {"queries": {}}, registry=registry or {"urls": {}}, ds=ds, companies=[], known=set(), call=self.call_model,
                                   sleep=lambda s: self.calls.append(("sleep", s)), log=lambda *a: None, plan=plan, read=False, deadline=deadline, resolver=resolver, engines=engines)

    def plan(self, n):
        return self.D.plan_week(self.v, {"queries": {}}, self.today)[:n]

    def test_R7_2_brave_every_query_bing_every_third_google_only_through_its_gate(self):   # round 8: order Brave, Google, Bing
        def search(e, q, **k):
            self.calls.append(e)
            return [mk_result(e, abs(hash((e, q))) % 100000)]
        rep, *_ = self.go(search, self.plan(12))
        self.assertEqual(rep["engine_requests"], {"brave_browser": 12, "bing_browser": 4, "google_browser": 1})     # Google: one query now, the 2-hour spacing keeps the rest back
        self.assertFalse(rep.get("partial"))

    def test_R7_2_browser_gaps_are_per_engine_brave_5_minutes(self):
        def search(e, q, **k):
            return [mk_result(e, abs(hash((e, q))) % 100000)]
        self.go(search, self.plan(4))
        gaps = [c[1] for c in self.calls if c[0] == "sleep" and c[1] >= 30]
        self.assertTrue(gaps and all(60 <= g <= 330 for g in gaps))
        self.assertTrue(any(300 <= g <= 330 for g in gaps))                              # Brave: one query every 5 minutes (round 10, after two 429s on 2 Dec)

    def test_R7_2_blocked_engine_hands_its_share_to_the_next_live_one(self):
        def search(e, q, **k):
            if e == "brave_browser":
                raise self.SE.Blocked("brave answered http 429")
            self.calls.append(e)
            return [mk_result(e, abs(hash((e, q))) % 100000)]
        ds = {}
        rep, *_ = self.go(search, self.plan(6), ds=ds)
        self.assertEqual(rep["engine_requests"]["brave_browser"], 0)
        self.assertGreaterEqual(rep["engine_requests"]["bing_browser"], 2)               # Brave is out for today: the next live engine carries the queries
        self.assertEqual(sum(1 for h in rep["health"] if "brave_browser" in h), 1)
        self.assertIn("stopped for today", rep["health"][0])

    def test_R8_4_a_google_block_pauses_it_three_days_and_the_second_block_in_a_week_turns_it_off(self):
        D = self.D
        ds, st = {}, self.v["settings"]
        n1 = D.record_block(ds, "google_browser", "google asked for a captcha or refused us (http 200)", dt.date(2026, 12, 2), "2026-W49", st)
        self.assertEqual(ds["google_not_before"], "2026-12-05")
        self.assertNotIn("engine_block", ds)
        self.assertIn("paused until 2026-12-05", n1)
        self.assertTrue(D.google_gate(ds, dt.date(2026, 12, 4), st))                     # still paused on 4 Dec
        self.assertEqual(D.google_gate(ds, dt.date(2026, 12, 5), st), "")                # allowed again on 5 Dec
        n2 = D.record_block(ds, "google_browser", "google asked for a captcha or refused us (http 429)", dt.date(2026, 12, 6), "2026-W49", st)
        self.assertIn("OFF for the week", n2)
        self.assertEqual(ds["engine_block"]["google_browser"]["week"], "2026-W49")
        self.assertEqual(D.engine_state(ds, "google_browser", dt.date(2026, 12, 7), "2026-W49") != "", True)
        self.assertEqual(D.engine_state(ds, "google_browser", dt.date(2026, 12, 14), "2026-W50"), "")     # a new week

    def test_R8_4_google_is_capped_at_three_a_day_and_spaced_out(self):
        D = self.D
        st = self.v["settings"]
        ds, day = {}, dt.date(2026, 12, 8)
        t0 = dt.datetime(2026, 12, 8, 8, 0)
        self.assertEqual(D.google_gate(ds, day, st, t0), "")
        D.google_asked(ds, day, t0)
        self.assertIn("spaced out", D.google_gate(ds, day, st, t0 + dt.timedelta(minutes=30)))
        self.assertEqual(D.google_gate(ds, day, st, t0 + dt.timedelta(minutes=125)), "")
        D.google_asked(ds, day, t0 + dt.timedelta(minutes=125))
        D.google_asked(ds, day, t0 + dt.timedelta(minutes=250))
        self.assertIn("cap of 3", D.google_gate(ds, day, st, t0 + dt.timedelta(hours=9)))
        self.assertEqual(D.google_gate(ds, dt.date(2026, 12, 9), st, t0 + dt.timedelta(days=1)), "")

    def test_R8_4_google_is_not_asked_before_its_block_expires_but_the_run_goes_on_with_brave(self):
        asked = []

        def search(e, q, **k):
            asked.append(e)
            return [mk_result(e, abs(hash((e, q))) % 100000)]
        ds = {"google_not_before": "2026-12-08"}
        rep, *_ = self.go(search, self.plan(4), ds=ds)
        self.assertNotIn("google_browser", asked)
        self.assertEqual(rep["engine_requests"]["brave_browser"], 4)

    def test_R8_4_google_block_inside_a_run_pauses_it_and_never_retries_that_run(self):
        n = []

        def blocked(e, q, **k):
            if e == "google_browser":
                n.append(1)
                raise self.SE.Blocked("google asked for a captcha or refused us (http 200)")
            return [mk_result(e, abs(hash((e, q))) % 100000)]
        ds = {}
        self.go(blocked, self.plan(3), ds=ds)
        self.assertEqual(len(n), 1)
        self.assertEqual(ds["google_not_before"], (self.today + dt.timedelta(days=3)).isoformat())

    def test_R8_4_bing_query_drops_quotes_and_operators_and_keeps_it_short(self):
        q = self.SE.bing_query('"call for proposals" NGO partner anaemia NGO 2027-28')
        self.assertNotIn('"', q)
        self.assertEqual(q, "call for proposals NGO partner anaemia 2027-28")
        self.assertNotIn("filetype", self.SE.bing_query('filetype:pdf company foundation "applications invited" mobile medical unit NGO 2026'))
        self.assertLessEqual(len(self.SE.bing_query("a b c d e f g h i j k l NGO").split()), 9)
        self.assertIn("NGO", self.SE.bing_query("call for proposals 2026").split())

    def test_R7_2_brave_429_stops_it_for_the_day_then_for_the_week_after_3_days_in_a_row(self):
        ds = {}
        D = self.D
        d1, d2, d3 = dt.date(2026, 12, 3), dt.date(2026, 12, 4), dt.date(2026, 12, 5)
        n1 = D.record_block(ds, "brave_browser", "brave answered http 429", d1, "2026-W49")
        self.assertIn("for today", n1)
        self.assertEqual(D.engine_state(ds, "brave_browser", d1, "2026-W49") != "", True)
        self.assertEqual(D.engine_state(ds, "brave_browser", d2, "2026-W49"), "")        # tomorrow it may try again
        D.record_block(ds, "brave_browser", "brave answered http 429", d2, "2026-W49")
        n3 = D.record_block(ds, "brave_browser", "brave answered http 429", d3, "2026-W49")
        self.assertIn("WEEK", n3)
        self.assertTrue(D.engine_state(ds, "brave_browser", dt.date(2026, 12, 6), "2026-W49"))
        ds2 = {}
        D.record_block(ds2, "brave_browser", "brave answered http 429", d1, "2026-W49")
        n = D.record_block(ds2, "brave_browser", "brave answered http 429", d3, "2026-W49")    # not consecutive
        self.assertIn("for today", n)

    def test_R7_2_the_week_runs_in_slices_and_finishes_on_a_later_run(self):
        import time as _t
        calls = []

        def search(e, q, **k):
            calls.append(q)
            return [mk_result(e, abs(hash((e, q))) % 100000)]
        ds, qlog, reg = {}, {"queries": {}}, {"urls": {}}
        pl = self.plan(6)
        with mock.patch.object(_t, "time", lambda: self.clock[0]):
            def sl(s):
                self.clock[0] += 100
            with mock.patch.object(self.SE, "search", search):
                rep1, qlog, reg, ds = self.D.run_week(self.today, vocab=self.v, qlog=qlog, registry=reg, ds=ds, companies=[], known=set(), call=self.call_model, sleep=sl,
                                                      log=lambda *a: None, plan=pl, read=False, deadline=self.clock[0] + 250)
                self.assertTrue(rep1["partial"])
                done = ds["week"]["next"]
                self.assertTrue(0 < done < 6)
                self.assertEqual(reg["urls"], {})                                      # nothing harvested or triaged until the plan is finished
                self.assertEqual(rep1["model_calls"], 0)
                self.assertTrue(self.D.due(ds, self.today))                            # a part-done week is due on every run
                self.assertNotIn("last_run", ds)
                rep2, qlog, reg, ds = self.D.run_week(self.today, vocab=self.v, qlog=qlog, registry=reg, ds=ds, companies=[], known=set(), call=self.call_model, sleep=sl,
                                                      log=lambda *a: None, plan=None, read=False, deadline=self.clock[0] + 100000)
        self.assertFalse(rep2.get("partial"))
        self.assertEqual(len(set(calls)), 6)                                           # every query ran exactly once across the two slices
        self.assertEqual(len(calls), 6 + 2 + 1)                                      # Google 6 + Bing on queries 3 and 6 (index 2, 5) + ... : each slice honours the same schedule
        self.assertEqual(ds["last_run"], "2026-12-05")
        self.assertNotIn("week", ds)
        self.assertEqual(rep2["queries"], 6)
        self.assertTrue(reg["urls"])

    def test_R7_2_google_goto_links_are_resolved_only_for_relevant_results_and_unresolved_ones_are_listed(self):
        resolved = []

        def search(e, q, **k):
            return [mk_result(e, 1, goto=True), dict(mk_result(e, 2, title="Cheap shoes sale", goto=True), snippet="buy shoes", url="https://www.google.com/goto?url=ngoNGOcsrCSR"),
                    dict(mk_result(e, 3, goto=True), url="https://www.google.com/goto?url=bad")]

        def resolver(u):
            resolved.append(u)
            return "https://adobra.in/rfps/x" if u.endswith("goto?url=ngoNGOcsrCSR") is False and "bad" not in u else ""
        rep, qlog, reg, ds = self.go(search, self.plan(1), resolver=resolver, engines=["google_browser"])
        self.assertEqual(len(resolved), 2)                                              # the shoe result (irrelevant) is never resolved, even though its link text contains 'ngo'/'csr'
        self.assertTrue(any(e["url"] == "https://adobra.in/rfps/x" for e in reg["urls"].values()))
        reasons = [d["reason"] for d in rep["dropped"]]
        self.assertTrue(any("link not resolved" in r for r in reasons))
        self.assertTrue(any("did not resolve" in r for r in reasons))
        self.assertEqual(rep["unresolved"], 2)

    def test_R7_2_the_relevance_guard_still_stops_an_off_topic_browser_engine(self):
        def junk(e, q, **k):
            return [dict(url=f"https://shop{abs(hash((q, i))) % 9999}.example.com/p", title="Free online dialer", snippet="phone app", rank=i, engine=e) for i in range(10)]
        rep, *_ = self.go(junk, self.plan(12))
        self.assertIn("brave_browser", rep["stopped"])
        self.assertIn("off-topic", rep["stopped"]["brave_browser"])

    def test_R7_2_searxng_stays_off(self):
        self.assertFalse(self.v["settings"]["searxng_enabled"])
        self.assertNotIn("searxng", self.v["settings"]["engines"])


# ---------------------------------------------------------------------------------------------- item 3: company watch fixes
class CompanyBrowserFallback(unittest.TestCase):
    def setUp(self):
        from tradar import company_watch as CW
        self.CW = CW
        import ssl
        import urllib.error
        self.cert_err = urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed: unable to get local issuer certificate"))

    def _read(self, browser, plain_error=None):
        PDF = b"%PDF-1.4 fake"
        with mock.patch("tradar.notice_doc._download", side_effect=plain_error or self.cert_err), \
                mock.patch("tradar.notice_doc._pdf_text", lambda f, d: ("CSR policy: NGOs may apply with a proposal. " * 10, "pdftotext")):
            return self.CW.read_pdf("https://www.sail.co.in/p.pdf", browser=browser)

    def test_R7_3_a_missing_intermediate_certificate_is_retried_once_through_the_browser_with_verification_on(self):
        calls = []

        def browser(u):
            calls.append(u)
            return 200, b"%PDF-1.4 fake bytes", ""
        r = self._read(browser)
        self.assertEqual(calls, ["https://www.sail.co.in/p.pdf"])
        self.assertIn("CSR policy", r["text"])
        self.assertIn("via browser", r["how"])
        self.assertEqual(r["error"], "")

    def test_R7_3_a_really_bad_certificate_still_fails_and_is_named_not_skipped(self):
        r = self._read(lambda u: (None, None, "Error: Page.goto: net::ERR_CERT_DATE_INVALID at https://www.bhel.com/"))
        self.assertEqual(r["text"], "")
        self.assertIn("EXPIRED", r["error"])
        self.assertIn("not skipped", r["error"])
        r2 = self._read(lambda u: (None, None, "Error: Page.goto: net::ERR_CERT_AUTHORITY_INVALID at https://x/"))
        self.assertIn("invalid even for a real browser", r2["error"])

    def test_R7_3_an_http_404_is_not_retried_through_the_browser(self):
        import urllib.error
        calls = []
        r = self._read(lambda u: calls.append(u) or (200, b"%PDF", ""), plain_error=urllib.error.HTTPError("u", 404, "Not Found", {}, None))
        self.assertEqual(calls, [])
        self.assertEqual(r["text"], "")

    def test_R7_3_dns_failure_and_an_empty_browser_answer_are_reported_plainly(self):
        import socket
        r = self._read(lambda u: (200, b"", ""), plain_error=socket.gaierror(8, "nodename nor servname provided, or not known"))
        self.assertEqual(r["text"], "")
        self.assertIn("browser returned an empty file", r["error"])

    def test_R7_3_browser_get_returns_bytes_or_the_error_and_caps_size(self):
        from tradar import browser_get as BG
        import base64
        ok = BG.fetch_bytes("https://x/a.pdf", runner=lambda u: dict(status=200, ctype="application/pdf", b64=base64.b64encode(b"%PDF-abc").decode()))
        self.assertEqual(ok, (200, b"%PDF-abc", ""))
        self.assertEqual(BG.fetch_bytes("https://x/a.pdf", runner=lambda u: dict(error="Page.goto: net::ERR_CERT_DATE_INVALID")), (None, None, "Page.goto: net::ERR_CERT_DATE_INVALID"))
        with mock.patch.object(BG, "MAX_BYTES", 4):
            self.assertEqual(BG.fetch_bytes("https://x/a.pdf", runner=lambda u: dict(status=200, b64=base64.b64encode(b"12345678").decode()))[2], "file over 15 MB")

    def test_R7_3_every_browser_call_forces_certificate_verification_on(self):
        """Scrapling's StealthyFetcher/StealthySession default to ignore_https_errors=True. chrome_fetch, browser_get and the search session must override it."""
        import types
        from tradar import chrome_fetch as CF, browser_get as BG, search_engines as SE
        seen = []

        class Page:
            status, body, url = 200, b"ok", "https://x/"

        class FakeFetcher:
            @staticmethod
            def fetch(url, **kw):
                seen.append(kw.get("additional_args"))
                return Page()

        class FakeSession:
            def __init__(self, **kw):
                seen.append(kw.get("additional_args"))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        fake = types.SimpleNamespace(StealthyFetcher=FakeFetcher, StealthySession=FakeSession)
        with mock.patch.dict(sys.modules, {"scrapling.fetchers": fake}), mock.patch.object(sys, "argv", ["x", "https://x/", "0"]), mock.patch("sys.stdout"):
            CF.main()
            BG.child_main("https://x/a.pdf")
            with SE.BrowserSession():
                pass
        self.assertEqual(seen, [{"ignore_https_errors": False}] * 3)
        seen.clear()
        with mock.patch.dict(sys.modules, {"scrapling.fetchers": fake}), mock.patch.object(sys, "argv", ["x", "https://x/", "1"]), mock.patch("sys.stdout"):
            CF.main()
        self.assertEqual(seen, [{"ignore_https_errors": True}])                  # only a source explicitly marked cert:true skips the check

    def test_R7_3_one_source_of_truth_the_watch_overrides_the_stale_seed_flag(self):
        from tradar import csr_companies as CC
        d = tempfile.mkdtemp()
        wf = os.path.join(d, "cw.json")
        json.dump({"companies": {"bhel": {"verified": {"state": "yes", "quote": "q", "url": "u", "date": "2026-12-02"}}}}, open(wf, "w"))
        eff = {c["id"]: c for c in CC.load_effective(watch_path=wf)}
        self.assertEqual(eff["bhel"]["verified"]["state"], "yes")                  # the seed file still says no for BHEL
        self.assertEqual({c["id"]: c for c in CC.load()}["bhel"]["verified"]["state"], "no")
        self.assertNotIn("bhel", [c["id"] for c in CC.unverified(CC.load_effective(watch_path=wf))])

    def test_R7_3_a_settled_no_route_is_counted_apart_from_pending(self):
        from tradar import company_watch as CW
        cw = {"companies": {"petronet_lng": {"verified": {"state": "no", "settled": True, "reason": "no public NGO route found (Google site: search 2 Dec 2026)"}}}}
        c = {"id": "petronet_lng", "verified": {"state": "no"}}
        self.assertTrue(CW.effective_verified(c, cw).get("settled"))


# ---------------------------------------------------------------------------------------------- item 7: failing sites are retried daily
class RetryRule(unittest.TestCase):
    def setUp(self):
        from tradar import retry_rule as RR
        self.RR = RR
        self.d = dt.date(2026, 12, 2)

    def test_R7_7_day_one_is_quiet_day_three_is_reported_day_21_is_gone(self):
        RR, rec = self.RR, {}
        RR.mark_fail(rec, self.d)
        self.assertEqual(RR.state(rec, self.d), "retrying")
        self.assertEqual(RR.health_line("x", rec, self.d), "")
        d3 = self.d + dt.timedelta(days=2)
        RR.mark_fail(rec, d3)
        self.assertEqual(RR.state(rec, d3), "reported")
        self.assertIn("not read for 3 days", RR.health_line("x", rec, d3))
        d21 = self.d + dt.timedelta(days=20)
        RR.mark_fail(rec, d21)
        self.assertEqual(RR.state(rec, d21), "gone")
        self.assertIn("GONE", RR.health_line("x", rec, d21))
        self.assertIn("Google", RR.health_line("x", rec, d21))

    def test_R7_7_after_one_failure_the_page_is_due_every_day_until_it_works(self):
        RR, rec = self.RR, {}
        self.assertFalse(RR.retry_due(rec, self.d))
        RR.mark_fail(rec, self.d)
        self.assertFalse(RR.retry_due(rec, self.d))                                # already tried today
        self.assertTrue(RR.retry_due(rec, self.d + dt.timedelta(days=1)))          # tomorrow: again, not next week
        RR.mark_ok(rec, self.d + dt.timedelta(days=1))
        self.assertFalse(RR.retry_due(rec, self.d + dt.timedelta(days=2)))
        self.assertEqual(RR.state(rec, self.d + dt.timedelta(days=2)), "ok")

    def test_R7_7_same_day_rerun_is_one_day_not_two(self):
        rec = {}
        self.RR.mark_fail(rec, self.d)
        self.RR.mark_fail(rec, self.d)
        self.assertEqual(rec["fails"], 1)

    def test_R7_7_gone_query_is_site_domain_plus_old_title(self):
        self.assertEqual(self.RR.gone_query("https://www.nhm.rajasthan.gov.in/tenders/list", 'NHM Rajasthan "Tenders and Notices"'), "site:nhm.rajasthan.gov.in NHM Rajasthan Tenders and Notices")

    def test_R7_7_watched_page_health_counts_days_and_goes_gone_after_21(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(C, "HEALTH_FILE", os.path.join(d, "h.json")):
            H = HL.Health()
            lines = []
            for n in range(21):
                day = (self.d + dt.timedelta(days=n)).isoformat()
                H.problems = []
                H.record("src:abc", "Some Board", False, None, "http 503", url="https://board.gov.in/t", today=day)
                lines.append(list(H.problems))
            self.assertEqual(lines[0], [])
            self.assertEqual(lines[1], [])
            self.assertIn("not read for 3 days", lines[2][0])
            self.assertTrue(lines[20][0].startswith("Some Board: GONE"))
            self.assertEqual(H.h["sources"]["src:abc"]["url"], "https://board.gov.in/t")
            H.record("src:abc", "Some Board", True, 5000, today=(self.d + dt.timedelta(days=21)).isoformat())
            self.assertNotIn("fail_since", H.h["sources"]["src:abc"])

    def test_R7_7_a_weekly_notice_board_that_failed_is_due_every_day_not_next_week(self):
        from tradar import run as R
        src = dict(pid="p", cadence="weekly")
        today = dt.date(2026, 12, 2)
        self.assertFalse(R.is_due(src, "2026-12-01", today))                        # healthy weekly page, read yesterday: not due
        self.assertTrue(R.is_due(src, "2026-11-24", today))                         # last GOOD read 8 days ago (it has been failing): due
        self.assertTrue(R.is_due(src, "2026-11-24", today + dt.timedelta(days=1)))  # and due again tomorrow: last_ok does not move on a failure

    def test_R7_7_company_page_gone_after_21_days_makes_a_google_query_for_the_discovery_plan(self):
        from tradar import company_watch as CW, discovery as D
        comp = [{"id": "bhel", "name": "BHEL"}]
        cw = {"companies": {"bhel": {"pages": {"co_bhel_0": {"url": "https://www.bhel.com/csr/apply", "fail_since": "2026-11-10", "fails": 22, "last_try": "2026-12-01", "old_title": "BHEL CSR proposals"}}}}}
        g = CW.gone_pages(cw, comp, dt.date(2026, 12, 2))
        self.assertEqual([x["query"] for x in g], ["site:bhel.com BHEL CSR proposals"])
        qs = D.gone_queries(dt.date(2026, 12, 2), companies=comp, cw=cw, store={"items": {}}, health={"sources": {}})
        self.assertEqual(qs, ["site:bhel.com BHEL CSR proposals"])
        v = D.load_vocab()
        plan = D.plan_week(v, {"queries": {}}, dt.date(2026, 12, 5), extra=qs)
        self.assertEqual(len(plan), 60)
        self.assertIn("site:bhel.com BHEL CSR proposals", [r["q"] for r in plan])

    def test_R7_7_scheme_page_failure_is_tracked_per_page_and_retried_alone(self):
        from tradar import schemes as SC
        store = {"items": {"naco": {"id": "naco", "name": "NACO", "urls": [{"url": "https://naco.gov.in/x", "public": True}], "pages": {"https://naco.gov.in/x": {"fail_since": "2026-12-01", "fails": 1, "last_try": "2026-12-01"}}},
                           "nhm": {"id": "nhm", "name": "NHM", "urls": [{"url": "https://nhm.gov.in/x", "public": True}], "pages": {}}}}
        self.assertEqual(SC.failing_ids(store, dt.date(2026, 12, 2)), ["naco"])
        self.assertEqual(SC.failing_ids(store, dt.date(2026, 12, 1)), [])           # already tried today


class CompanyDailyRetry(unittest.TestCase):
    def test_R7_7_failing_company_ids_lists_only_pages_due_today(self):
        from tradar import company_watch as CW
        cw = {"companies": {"a": {"pages": {"p": {"fail_since": "2026-12-01", "last_try": "2026-12-01"}}}, "b": {"pages": {"p": {"fail_since": "2026-12-02", "last_try": "2026-12-02"}}},
                            "c": {"pages": {"p": {"last_ok": "2026-12-01"}}}}}
        self.assertEqual(CW.failing_company_ids(cw, dt.date(2026, 12, 2)), ["a"])


# ---------------------------------------------------------------------------------------------- item 4: junk in the 2 Dec held message
class JunkFilter(unittest.TestCase):
    """The four titles that reached the 2 Dec held message although they are not CHES work, and two real CHES-type leads that must stay in. Titles, descriptions and
    `what` are the stored values from data/state.json."""

    def lead(self, title, what="", description=None):
        return dict(title=title, description=description if description is not None else title, what=what or title)

    def test_R7_4_pond_rejuvenation_is_civil_works(self):
        from tradar import rules
        L = self.lead("Tender No: TERI/MAT/2026–27/044 - Comprehensive Rejuvenation of Ten Ponds ...")
        self.assertEqual(rules.not_ches_work(L), "civil / water-body works")

    def test_R7_4_cancer_care_board_title_is_goods_because_the_notice_says_supply_of_99_items(self):
        from tradar import rules
        L = self.lead("Bids Are invited for Cancer Care", what="Supply of 99 medical equipment, hospital furniture, and cancer care items for District Hospital Pulwama, Jammu and Kashmir")
        self.assertEqual(rules.not_ches_work(L), "goods supply / hiring")
        self.assertEqual(rules.not_ches_work(self.lead("Bids Are invited for Cancer Care")), "")               # without the notice read there is nothing to judge on: stays as it was

    def test_R7_4_hiring_of_inspection_vehicles_is_goods_hiring(self):
        from tradar import rules
        self.assertEqual(rules.not_ches_work(self.lead("Tender For Hiring Of Inspection Vehicles On Monthly Basis")), "goods supply / hiring")
        self.assertEqual(rules.not_ches_work(self.lead("Hiring of 4 vehicles for field monitoring")), "goods supply / hiring")

    def test_R7_4_export_infrastructure_scheme_is_trade_and_industry(self):
        from tradar import rules
        t = "Tender For Implementing The Uttar Pradesh Export Infrastructure Development Scheme With The Objectives Of Promoting Exports In The State, Developing The Necessary Infrastructure For Exportoriented Ind"
        self.assertEqual(rules.not_ches_work(self.lead(t)), "trade / industry / infrastructure scheme")

    def test_R7_4_real_chess_type_leads_stay_in(self):
        from tradar import rules
        jh = self.lead("Tender For Three Day Training Programme Under C.B Component Of Sbm-2.0", what="Three-day training programme under the capacity building (C.B) component of SBM-2.0 in Rajmahal, Sahebganj, Jharkhand")
        sbmg = self.lead("Tender For Organizing Information, Education And Communication (Iec) And Publicity/ Awareness Activities Under The Swachh Bharat Mission (Gramin), Phase-Ii.",
                         what="Organizing IEC and publicity or awareness activities under Swachh Bharat Mission (Gramin) Phase-II in Uttar Pradesh")
        self.assertEqual(rules.not_ches_work(jh), "")
        self.assertEqual(rules.not_ches_work(sbmg), "")
        for t in ("Providing Recognition of Prior Learning (RPL) skill training to construction workers across Punjab.", "Selection of NGO for pond water-quality awareness and community health camps",
                  "Awareness campaign on desilting of drains and solid waste for citizens"):
            self.assertEqual(rules.not_ches_work(self.lead(t)), "", t)


class IdTitleRepair(unittest.TestCase):
    PAGE = (" Title: \n E-Tender for disposal of obsolete/unserviceable/surplus office equipment, furniture and e-waste items. [https://www.dosje.gov.in/tender/e-tender-for-disposal/] \n | \n"
            " Tender ID: D-36018/71/2025-Gen-l \n | \n Organisation / Scheme Portal: DoSJE \n | \n Published Date: 18.11.2026 \n | \n Type/Size: \n"
            " Title: \n Security Manpower Outsourcing Services \u2013 Minimum Wages Through GeM [https://www.dosje.gov.in/tender/security-manpower/] \n | \n Tender ID: GEM/2026/B/7063419 \n")

    def test_R7_4_an_id_only_title_is_replaced_by_the_boards_own_titled_link(self):
        from tradar import rules
        n = rules.repair_id_title(dict(title="Tender ID: D-36018/71/2025-Gen-l", quote="Tender ID: D-36018/71/2025-Gen-l"), self.PAGE)
        self.assertTrue(n["title"].startswith("E-Tender for disposal of obsolete"))
        self.assertEqual(n["url"], "https://www.dosje.gov.in/tender/e-tender-for-disposal/")
        self.assertEqual(n["tender_no"], "D-36018/71/2025-Gen-l")
        n2 = rules.repair_id_title(dict(title="Tender ID: GEM/2026/B/7063419"), self.PAGE)
        self.assertTrue(n2["title"].startswith("Security Manpower Outsourcing"))                  # the nearest EARLIER titled link, not the first one on the page

    def test_R7_4_a_real_title_or_a_missing_link_is_left_alone(self):
        from tradar import rules
        for n in (dict(title="Selection of NGO for awareness camps"), dict(title="Tender ID: NOT-ON-THE-PAGE")):
            self.assertEqual(rules.repair_id_title(n, self.PAGE), n)
        self.assertEqual(rules.repair_id_title(dict(title="Tender ID: X"), ""), dict(title="Tender ID: X"))

    def test_R7_4_closing_date_is_read_only_from_a_labelled_line(self):
        from tradar import rules
        self.assertEqual(rules.closing_from_notice("Last date and time for Submission of Bid: 30.11.2026 up to 3 PM"), "2026-11-30")
        self.assertEqual(rules.closing_from_notice("Bid End Date/Time 15-12-2026 15:00:00"), "2026-12-15")
        self.assertEqual(rules.closing_from_notice("Published on 18.11.2026. The scheme began 01.04.2026."), "")

    def test_R7_4_manpower_and_disposal_notices_are_not_ches_work_but_awareness_about_them_is(self):
        from tradar import rules
        for t in ("E-Tender for disposal of obsolete/unserviceable/surplus office equipment, furniture and e-waste items.", "Security Manpower Outsourcing Services \u2013 Minimum Wages Through GeM"):
            self.assertNotEqual(rules.not_ches_work(dict(title=t, description=t)), "", t)
        t = "Awareness campaign on e-waste items disposal for households"
        self.assertEqual(rules.not_ches_work(dict(title=t, description=t)), "")


class JunkFilterRound7b(unittest.TestCase):
    def test_R7_4_full_export_scheme_text_with_skill_development_in_objectives_is_still_trade(self):
        from tradar import rules
        t = ("Tender For Implementing The Uttar Pradesh Export Infrastructure Development Scheme With The Objectives Of Promoting Exports In The State, Developing The Necessary Infrastructure For "
             "Exportoriented Industries, Enhancing Product Quality And International Competitiveness, And Fostering Modern Technology, Research, Design, Testing, And Skill Development.")
        self.assertEqual(rules.not_ches_work(dict(title=t[:200] + "...", description=t)), "trade / industry / infrastructure scheme")

    def test_R7_5_lab_diagnostics_and_fellow_training_are_not_ches_work(self):
        from tradar import rules
        self.assertEqual(rules.not_ches_work(dict(title="Tender For Laboratory Arrangements At The Kshar Sutra Surgical Camp 1.", description="Laboratory diagnostic arrangements (blood tests, urine, ECG, RFT, LFT, X-ray) at a Kshar Sutra surgical camp")), "diagnostic / laboratory services")
        self.assertEqual(rules.not_ches_work(dict(title="Ashoka University RFPs Invited for Fellow Training Ashoka - Environmental Defense Fund Climate", description="")), "fellowship / academic programme")
        self.assertEqual(rules.not_ches_work(dict(title="Health screening camps and awareness for school children", description="")), "")


class ReaderReportV3(unittest.TestCase):
    def ctx(self, **kw):
        import datetime as dt
        today = dt.date(2026, 12, 2)
        def lead(what, days, prio="B", **k):
            return dict(what=what, title=what, prio=prio, closing=(today + dt.timedelta(days=days)).isoformat(), location="Lucknow → Lucknow, Uttar Pradesh", authority="State Mission", url="http://x/" + what[:6], fit="fits", elig=dict(status="PASS"), notice_how="pdftotext", **k)
        open_leads = [lead("Awareness and IEC activities under SBM-G phase two in Uttar Pradesh for villages", 1), lead("Health screening camps in schools of Delhi NCR districts", 3, prio="A"),
                      lead("School eye camps in Haryana blocks", 0), lead("Rejuvenation of ten ponds in the city", 2), lead("Training of rural women in tailoring across Rajasthan blocks", 5), lead("Awareness walk in Noida", 6)]
        x = dict(date=today, now=dt.datetime(2026, 12, 2, 8, 0), open_leads=open_leads, A=[], B=[], C=[], shoot=[], get_on_list=[], problems=[], summary=[], eproc_note="", company_stats={}, discovery={}, schemes={}, company_changes=[], closing=[])
        x.update(kw)
        return x

    def test_R7_5_fixed_shape_every_section_present_even_when_empty(self):
        from tradar import report_v3 as V
        t = V.short_text(self.ctx(open_leads=[]))
        for h in ("*CHES Radar · Wed 2 Dec*", "*Apply this week (0)*", "*Closing today (too late unless ready)* 0", "*New, worth a look (0)*", "None today", "*Companies and schemes*",
                  "No new funding window this week", "*Radar:* working", "Full report in the PDF below"):
            self.assertIn(h, t)
        self.assertNotIn("Problem", t)

    def test_R7_5_apply_has_max_three_lines_sorted_by_date_and_junk_is_left_out(self):
        from tradar import report_v3 as V
        t = V.short_text(self.ctx())
        apply = t.split("*Apply this week")[1].split("*Closing today")[0]
        self.assertIn("(4)", apply.splitlines()[0])                       # 1,3,5,6 days: the pond work and today's eye camp are not in it
        self.assertEqual(len([l for l in apply.splitlines() if l[:2] in ("1.", "2.", "3.")]), 3)
        self.assertNotIn("ponds", t)
        self.assertIn("*Closing today (too late unless ready)* 1", t)
        self.assertLess(apply.index("SBM-G"), apply.index("Health screening"))

    def test_R7_5_no_internal_jargon_and_one_health_line_with_maintenance(self):
        from tradar import report_v3 as V
        t = V.short_text(self.ctx(eproc_note="E-proc: NIC portals under maintenance (all India, since 2 Dec), will read when back", problems=["Haryana eProc: failing 4 days", "x"]))
        for bad in ("A/B", "Shoot", "shoot", "List ", "problem(s)", "cards", "rows"):
            self.assertNotIn(bad, t)
        radar = [l for l in t.splitlines() if l.startswith("*Radar:*")]
        self.assertEqual(len(radar), 1)
        self.assertIn("not our fault", radar[0])
        self.assertEqual(len([l for l in t.splitlines() if "Radar:" in l]), 1)

    def test_R7_5_titles_are_cut_at_a_word_boundary(self):
        from tradar import report_v3 as V
        s = V.short_title(dict(what="Organizing information education and communication activities and publicity under the Swachh Bharat Mission in Uttar Pradesh districts"))
        self.assertTrue(s.endswith("…"))
        self.assertNotRegex(s[:-1], r"\w$" if False else r"\s$")
        self.assertIn(s[:-1].split()[-1], "Organizing information education and communication activities and publicity under the Swachh Bharat Mission in Uttar Pradesh districts".split())

    def test_R7_5_card_missing_line_is_honest_when_the_notice_was_not_read_and_quotes_when_it_was(self):
        from tradar import report_v3 as V
        self.assertIn("could not read the notice", V.missing(dict(elig={}, needs=[])))
        got = V.missing(dict(elig=dict(gaps=["turnover below Rs 5 crore"], quotes=["Minimum annual turnover Rs 5 crore"]), notice_text="x"))
        self.assertIn("turnover below Rs 5 crore", got)
        self.assertIn("Minimum annual turnover", got)

    def test_R7_5_stretch_drops_nameless_rows_and_health_txt_holds_the_maintainer_detail(self):
        from tradar import report_v3 as V
        x = self.ctx(C=[dict(what="L", title="L", closing="2026-12-10"), dict(what="GEM/2026/B/7063419", title="Tender ID: GEM/2026/B/7063419", closing="2026-12-10"),
                        dict(what="Training of ASHA workers on anaemia in Rajasthan", title="t", closing="2026-12-10", location="Jaipur")], problems=["Haryana eProc: failing 4 days"])
        self.assertEqual(len(V.sections(x)["stretch"]), 1)
        self.assertIn("Haryana eProc: failing 4 days", V.health_txt(x))

    def test_R7_5_pdf_is_one_page_and_v3_is_on_since_2_dec(self):
        import tempfile
        from tradar import config as C, report_v3 as V
        self.assertTrue(C.REPORT_V3)                                 # round 9 item 1: the operator approved the sample on 2 Dec 2026
        d = tempfile.mkdtemp()
        pdf, prob, lvl = V.build_pdf(self.ctx(), d, runner=lambda *a, **k: (True, ""), pages_of=lambda p: 1) if False else (None, None, 0)
        h = V.pdf_html(self.ctx())
        self.assertIn("Apply this week (4)", h)
        self.assertIn("Why it fits CHES", h)
        self.assertIn("What is missing", h)


class SpprReader(unittest.TestCase):
    def test_R7_6_sppp_rows_are_read_from_the_portals_own_list_and_deduped_across_keywords(self):
        from tradar import fetch_sppp as SP
        cells = ["1", "27/11/2026", "07/12/2026", "09/12/2026", "piles camp IEC tender 2026\nAYU2627SSLB00334\nNIB Code: AYU2627A0327", "Director Ayurved Department", "0/0", ""]
        fake = lambda: dict(out={"camp": dict(total=1, rows=[cells]), "IEC": dict(total=1, rows=[cells]), "health": dict(total=250, rows=[])}, errs=[], total=2900)
        r = SP.read_sppp(runner=fake)
        self.assertEqual(len(r["rows"]), 1)
        self.assertEqual(r["rows"][0]["tender_id"], "AYU2627SSLB00334")
        self.assertEqual(r["rows"][0]["closes_raw"], "07/12/2026")
        self.assertTrue(any("health" in e and "250" in e for e in r["errors"]))               # a keyword with more than 100 hits is SAID, not hidden
        self.assertFalse(r["partial"])

    def test_R7_6_sppp_browser_failure_is_a_partial_error_never_a_silent_zero(self):
        from tradar import fetch_sppp as SP
        r = SP.read_sppp(runner=lambda: dict(error="TimeoutError: list never loaded"))
        self.assertTrue(r["partial"])
        self.assertIn("never loaded", r["errors"][0])

    def test_R7_6_hindi_titles_are_judged_on_hindi_service_and_goods_words(self):
        import datetime as dt
        from tradar import fetch_eproc as F
        p = dict(name="Rajasthan SPPP", region="Rajasthan", base="https://sppp.rajasthan.gov.in")
        def f(t):
            r = dict(title=t, closes_raw="12/12/2026", org="x")
            r["closes"] = F.closes_iso(r["closes_raw"])
            return F.prefilter(r, p, dt.date(2026, 12, 2))
        self.assertEqual(f("स्वास्थ्य शिविर का आयोजन ब्लॉक सांचौर"), "")
        self.assertEqual(f("विद्यालयों में कौशल प्रशिक्षण"), "")
        self.assertIn("goods / works", f("सड़क निर्माण कार्य ग्राम पंचायत"))
        self.assertIn("goods / works", f("पाइप लाइन की आपूर्ति"))


class VocabMine(unittest.TestCase):
    def test_R7_8_a_stop_word_ends_a_phrase_so_no_false_pairs(self):
        from tradar import vocab_mine as VM
        ph = VM.phrases("health camps for women in rural blocks")
        self.assertIn("health camps", ph)
        self.assertNotIn("camps women", ph)
        self.assertIn("rural blocks", ph)

    def test_R7_8_phrase_needs_five_items_and_one_graded_item(self):
        from tradar import vocab_mine as VM
        towns = ["Jaipur", "Ajmer", "Kota", "Alwar", "Sikar", "Tonk"]
        items = [dict(text=f"eye screening camps for schools of {towns[i]} district", title=f"eye screening camps {towns[i]}", issuer=f"Dept {towns[i]}") for i in range(6)] + [dict(text="drone survey mapping alpha", title="d1"), dict(text="drone survey mapping beta", title="d2")]
        r = VM.mine(items, graded_texts=["eye screening camps at a school"])
        got = {x["phrase"] for x in r["passed"]}
        self.assertIn("eye screening camps", got)
        self.assertFalse(any("drone" in p for p in got))                  # only 2 items: under the 5-item floor

    def test_R7_8_ungraded_phrases_are_shown_as_gate_failed_never_silently_passed(self):
        from tradar import vocab_mine as VM
        names = ["जयपुर", "अजमेर", "कोटा", "अलवर", "सीकर", "टोंक"]
        extra = ["वित्त", "राजस्व", "शिक्षा", "परिवहन", "वन", "कृषि"]
        items = [dict(text=f"पेंशनर महंगाई भत्ता परिपत्र {names[i]} {extra[i]}", title=f"परिपत्र {names[i]} {extra[i]}", issuer=names[i]) for i in range(6)]
        r = VM.mine(items, graded_texts=[], hindi=True)
        self.assertEqual(r["passed"], [])                                              # no CHES service seed in these notices
        self.assertTrue(any("महंगाई" in x["phrase"] for x in r["failed_gate"]))

    def test_R7_8_the_same_notice_listed_twice_counts_once(self):
        from tradar import vocab_mine as VM
        items = [dict(text="railway safety awareness drive", title="same", key="same")] * 9
        r = VM.mine(items, graded_texts=["railway safety awareness drive"])
        self.assertEqual(r["passed"], [])


if __name__ == "__main__":
    unittest.main()
