"""Step 8b golden tests (e-procurement card channel), built from the real Haryana GePNIC pages read on 20 Nov 2026."""
import datetime as dt
import gzip
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # round 3: 'from test_funnel import ...' works under discover AND -m unittest tests.test_eproc
from tradar import config as C, fetch_eproc as E  # noqa: E402
from tradar import state as S  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
TODAY = dt.date(2026, 11, 20)
HRY = dict(name="Haryana eProc", base="https://etenders.hry.nic.in", kind="eproc", reader="gepnic", region="Haryana", cadence="twice_weekly")


def gz(name):
    with gzip.open(os.path.join(FIX, name), "rt", encoding="utf-8") as f:
        return f.read()


class Gepnic(unittest.TestCase):
    def test_G16_haryana_all_rows_on_one_page(self):
        """Real page: 'Haryana Government' served all 1,528 rows on ONE page (no linkFwd); rows read == Tender Count, one request per org."""
        orgs_html, gov = gz("gepnic_haryana_orgs_2026-11-20.html.gz"), gz("gepnic_haryana_government_1528_rows_2026-11-20.html.gz")
        orgs = E.parse_orgs(orgs_html)
        self.assertEqual([o[0] for o in orgs], ["Haryana Board Corporation", "Haryana Government"])
        rows = E.parse_tenders(gov)
        self.assertEqual(len(rows), 1528)
        r = rows[1]
        self.assertEqual(r["title"], "Tender for Empanelment of Experienced Central/State PSUs for Providing Security Ancillary Services")
        self.assertEqual(r["tender_id"], "2026_HRY_561905_1")
        self.assertEqual(E.closes_iso(r["closes_raw"]), "2026-11-30")
        self.assertEqual(r["org"], "Haryana Government||Haryana Staff Selection Commission")
        calls = []

        def get(url):
            calls.append(url)
            if "page=FrontEndTendersByOrganisation&service=page" in url:
                return 200, orgs_html
            return 200, gov if "Sah2zYAQ5M9H4B0r42Ywf6w" in url else "<table></table>"
        res = E.read_gepnic(HRY, get=get, pause=0)
        self.assertEqual(len(res["rows"]), 1528)
        self.assertEqual(len(calls), 3)                                   # org list + 2 orgs, no paging
        self.assertFalse(res["partial"])

    def test_G16_paged_portal_follows_linkFwd_and_stops_on_repeat(self):
        orgs_html = '<table><tr><td>1</td><td>Dept A</td><td><a href="/nicgep/app?component=%24DirectLink&amp;sp=A">25</a></td></tr></table>'

        def page(n, start):
            rows = "".join(f"<tr><td>{i}</td><td>01-Nov-2026</td><td>30-Nov-2026 10:00 AM</td><td>x</td><td></td><td><a>[EOI {i}]</a> [R{i}][2026_TST_{i}_1]</td><td>Dept A</td></tr>" for i in range(start, start + n))
            return rows
        pages = {"sp=A": page(10, 1) + '<a id="linkFwd" href="/p2">Next</a>', "/p2": page(10, 11) + '<a id="linkFwd" href="/p3">Next</a>',
                 "/p3": page(5, 21) + '<a id="linkFwd" href="/p3">Next</a>'}          # the last page links to itself

        def get(url):
            if "service=page" in url:
                return 200, orgs_html
            return 200, next(v for k, v in pages.items() if url.endswith(k) or k in url)
        res = E.read_gepnic(dict(HRY, base="https://x.gov.in"), get=get, pause=0)
        self.assertEqual(len(res["rows"]), 25)
        self.assertEqual(res["tender_count"], 25)

    def test_card_ids_stable(self):
        row = dict(title="EOI for NGO", closes_raw="30-Nov-2026", closes="2026-11-30", tender_id="2026_HRY_1_1", org="X", ref="R1")
        self.assertEqual(E.to_card(row, HRY)["id"], E.to_card(dict(row), HRY)["id"])
        self.assertEqual(E.to_card(row, HRY)["id"], "Haryana eProc:2026_HRY_1_1")


class Prefilter(unittest.TestCase):
    def test_goods_works_closed_outside_dropped_services_kept_theme_never(self):
        mk = lambda t, c="2026-12-05": dict(title=t, closes=c, org="Haryana Government")    # noqa: E731
        self.assertIn("goods / works", E.prefilter(mk("Construction of boundary wall at PHC Rewari"), HRY, TODAY))
        self.assertIn("goods / works", E.prefilter(mk("Supply of medicines to district hospital"), HRY, TODAY))
        self.assertEqual(E.prefilter(mk("Engagement of NGO for health awareness camps"), HRY, TODAY), "")
        self.assertEqual(E.prefilter(mk("Selection of agency for third party monitoring of fisheries scheme"), HRY, TODAY), "")   # no theme drop
        self.assertEqual(E.prefilter(mk("Supply and training of ASHA workers on first aid"), HRY, TODAY), "")    # service hint keeps a mixed title
        self.assertIn("closed", E.prefilter(mk("EOI for NGO", "2026-11-01"), HRY, TODAY))
        self.assertIn("outside", E.prefilter(mk("EOI for NGO"), dict(HRY, region="Kerala"), TODAY))

    def test_21nov_service_word_required_and_too_soon_skipped(self):
        """the operator 21 Nov, from the held validation message (part 3 was mostly e-proc junk)."""
        mk = lambda t, c="2026-12-05": dict(title=t, closes=c, org="Haryana Government")    # noqa: E731
        for junk in ("Transportation of Sulphur from Panipat IOC Refinery to Sugar Mill Shahabad",
                     "Providing gym instructor services under electrical and mechanical maintenance at Saket District",
                     "Gap analysis of engineering works at Community Health Centre Doraha",
                     "Repair of Residence and Camp office of superintendent of Police in Police Lines, Palwal",
                     "Carrying out Bathymetry survey at Trunk Drain No.-I",
                     "UPGRADATION AND FINISHING WORKS OF EXTENDED PART OF COMMUNITY HALL AT VILLAGE RAIPUR",
                     "Empanelment of Training Venue and Supply of Lunch and Snacks Packet",
                     "empanelment of Hotels/Institutions for Training, Meeting and Workshop"):
            self.assertNotEqual(E.prefilter(mk(junk), HRY, TODAY), "", junk)
        for real in ("Regarding empanelment of agencies for IEC activites in Municipal Corporation Rohtak Area under SBM (Urban) 2.0",
                     "Public Outreach Program (Package 6B) under JICA assisted Delhi Water Supply Improvement Project",
                     "Expression of Interest (EOI) for empanelment of NGOs and Non Profit Section 8 Companies for Implementation of CSR",
                     "Selection of Training Agency for Conducting NPDD- Training Programs"):
            self.assertEqual(E.prefilter(mk(real), HRY, TODAY), "", real)
        self.assertIn("closes within 3 days", E.prefilter(mk("Engagement of NGO for health awareness camps", "2026-11-22"), HRY, TODAY))


class Sweep(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()
        self.p = mock.patch.object(E, "EPROC_DIR", os.path.join(self.d, "eproc"))
        self.p.start()
        self.f = os.path.join(self.d, "eproc.json")
        json.dump([HRY, dict(HRY, name="Delhi eProc", region="Delhi")], open(self.f, "w"))
        self.q = mock.patch.object(E, "EPROC_FILE", self.f)
        self.q.start()

    def tearDown(self):
        self.p.stop()
        self.q.stop()

    def test_G17_zero_rows_is_loud_and_not_due_records_nothing(self):
        st = json.loads(json.dumps(S.EMPTY))
        st["eproc"]["Delhi eProc"] = dict(last_ok=TODAY.isoformat())       # not due (read today)
        cards, rep = E.sweep(st, TODAY, log=lambda *a: None, reader=lambda p: dict(rows=[], tender_count=300, orgs=5, pages=6, errors=[], partial=False))
        self.assertEqual(set(rep), {"Haryana eProc"})                       # the not-due portal records nothing
        self.assertFalse(rep["Haryana eProc"]["ok"])                        # due + 0 rows = problem
        self.assertNotIn("Haryana eProc", st["eproc"])                      # last_ok not advanced: it stays due

    def test_every_raw_row_saved_and_audit_written(self):
        st = json.loads(json.dumps(S.EMPTY))
        rows = [dict(title="Construction of road", closes_raw="30-Nov-2026", tender_id="2026_HRY_1_1", org="PWD", ref="r"),
                dict(title="Engagement of NGO for awareness campaign", closes_raw="30-Nov-2026", tender_id="2026_HRY_2_1", org="Health", ref="r")]
        cards, rep = E.sweep(st, TODAY, log=lambda *a: None, reader=lambda p: dict(rows=[dict(r) for r in rows], tender_count=2, orgs=1, pages=2, errors=[], partial=False))
        self.assertEqual(len(cards), 2)                                     # one per portal (both portals due, same fake rows)
        raw = open(os.path.join(self.d, "eproc", f"{TODAY.isoformat()}.jsonl")).read().splitlines()
        self.assertEqual(len(raw), 4)                                       # ALL rows saved, filtered ones included, with the filter reason
        self.assertIn("goods / works", json.loads(raw[0])["filter"])
        a = E.write_audit(TODAY, rep, [c["title"] for c in cards], path=os.path.join(self.d, "audit.md"))
        self.assertIn("Engagement of NGO for awareness campaign", open(a).read())
        self.assertEqual(st["eproc"]["Haryana eProc"]["last_ok"], TODAY.isoformat())

    def test_stage_budget_cuts_a_hung_portal(self):
        st = json.loads(json.dumps(S.EMPTY))

        def reader(p):
            if p["name"] == "Delhi eProc":
                time.sleep(5)
            return dict(rows=[], tender_count=0, orgs=0, pages=1, errors=[], partial=False)
        t0 = time.time()
        cards, rep = E.sweep(st, TODAY, log=lambda *a: None, reader=reader, stage_timeout=1)
        self.assertLess(time.time() - t0, 4)
        self.assertIn("stage deadline hit", rep["Delhi eProc"]["errors"])


class CapAndBacklog(unittest.TestCase):
    def test_cap_soonest_first_rest_pending_closed_unjudged_logged(self):
        from test_funnel import FakeRun
        cards = [dict(id=f"Haryana eProc:2026_HRY_{i}_1", title=f"EOI for NGO awareness {i}", url="https://etenders.hry.nic.in/x", closes=f"2026-12-{1 + i % 28:02d}",
                      state="Haryana", department="Health", source="Haryana eProc", value="", tags=[], src_kind="eproc") for i in range(400)]
        closed = dict(cards[0], id="Haryana eProc:old", closes="2026-11-01")
        labels = {c["id"]: dict(type="goods", ngo_can_bid="maybe", ches_fit=1, theme="non_social", activity="other", reason="r") for c in cards}
        r = FakeRun(cards=[], labels=labels)
        r.eproc_cards = cards + [closed]
        r.go(hold=True)
        judged = [k for k in r.st["seen_cards"] if k.startswith("Haryana eProc:") and r.st["seen_cards"][k].get("type")]
        self.assertEqual(len(judged), C.CAP_EPROC_CARDS)
        pend = [c for c in r.st["pending_cards"] if c.get("src_kind") == "eproc"]
        self.assertEqual(len(pend), 400 - C.CAP_EPROC_CARDS)
        self.assertLessEqual(max(r.st["seen_cards"][k]["closes"] for k in judged), min(c["closes"] for c in pend))   # soonest closing judged first
        self.assertIn("closed before it could be judged", r.st["dropped"]["Haryana eProc:old"]["reason"])


if __name__ == "__main__":
    unittest.main()
