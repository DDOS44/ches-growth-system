"""Round 11 tests (3 Dec 2026): registered-contractor clause, portal-down note, place from the lead's own text, RAR archives."""
import datetime as dt
import os
import tempfile
import unittest
from unittest import mock

from tradar import eligibility, notice_doc as ND, portals, reeval_round11, report_v3 as V

TODAY = dt.date(2026, 12, 3)
PAD = " The agency shall perform street plays on social awareness in the municipal area as per the scope of work and submit the bid by the due date."
BUHANA = "Tenders are invited from registered contractors by Municipal Board Buhana for getting the following works done." + PAD
NOTE = "Asks for a registered contractor; confirm NGOs can bid or what registration is needed."


def lead(**kw):
    el = kw.pop("elig", None) or eligibility.evaluate(BUHANA)
    d = dict(what="Organizing street play in the municipal area", title="Organizing street play in the municipal area", prio="B", closing=(TODAY + dt.timedelta(days=3)).isoformat(),
             location="Jhunjhunu, Rajasthan", authority="Directorate Of Local Bodies", url="u", fit="fits", notice_how="gemini-vision (OCR was garbled; AI image read, 2 of 2 pages, figures quote-checked)",
             notice_text=BUHANA, elig=el, eligibility=el["status"], vision=dict(status="read"))
    d.update(kw)
    return d


def ctx(**kw):
    x = dict(date=TODAY, now=None, open_leads=[], problems=[], summary=[], eproc_note="", A=[], B=[], C=[], shoot=[], get_on_list=[])
    x.update(kw)
    return x


class RegisteredContractor(unittest.TestCase):
    def test_R11_1_buhana_clause_goes_to_check_the_notice_first_with_the_note(self):
        L = lead()
        self.assertEqual(L["elig"]["confirm"], [NOTE])
        self.assertNotEqual(L["elig"]["status"], "FAIL")                    # not an automatic no
        self.assertEqual(L["elig"]["kill"], [])
        s = V.sections(ctx(open_leads=[L]))
        self.assertEqual((len(s["apply"]), len(s["check"])), (0, 1))
        self.assertIn(NOTE, V.missing(L))
        self.assertIn("Tenders are invited from registered contractors", V.missing(L))

    def test_R11_1_the_same_lead_without_the_clause_stays_in_apply(self):
        el = eligibility.evaluate("Tenders are invited from agencies by Municipal Board Buhana for getting the following works done." + PAD)
        self.assertEqual(el["confirm"], [])
        s = V.sections(ctx(open_leads=[lead(elig=el)]))
        self.assertEqual((len(s["apply"]), len(s["check"])), (1, 0))

    def test_R11_1_plain_registered_firms_or_agencies_do_not_trigger(self):
        for t in ("Registered firms/agencies may apply for the work.", "Registered agencies, firms and societies are invited to submit proposals.",
                  "Registered NGOs and registered trusts may bid."):
            self.assertEqual(eligibility.evaluate(t + PAD)["confirm"], [], t)

    def test_R11_1_other_contractor_wordings_trigger(self):
        for t in ("The Bidder must be a enlisted Contractor in appropriate class with the Department.", "Bidders should be registered with PWD as Class A contractors.",
                  "Contractors registered with the Municipal Board are eligible.", "Approved contractors of the department only may submit."):
            self.assertEqual(eligibility.evaluate(t + PAD)["confirm"], [NOTE], t)

    def test_R11_1_an_explicit_bidder_limit_is_still_the_kill_not_a_check(self):
        el = eligibility.evaluate("Only registered civil contractors are eligible to bid for this work. Bidders must be registered contractors of the department." + PAD)
        self.assertTrue(el["kill"] or el["status"] == "FAIL")
        self.assertEqual(el["confirm"], [])

    def test_R11_1_regrade_moves_only_leads_with_the_clause_and_shows_old_new(self):
        a = lead()
        a = dict(a, elig=dict(a["elig"], confirm=[]), eligibility="PASS")      # the stored record from before round 11
        b = lead(notice_text="Agencies may apply." + PAD, elig=eligibility.evaluate("Agencies may apply." + PAD))
        st = dict(leads={"a": a, "b": b})
        with mock.patch.object(reeval_round11, "full_text", side_effect=lambda L: L["notice_text"]):
            res = reeval_round11.run(st, TODAY, apply=True)
        self.assertEqual([(r["key"], r["old"], r["new"]) for r in res], [("a", "Apply", "Check the notice first")])
        self.assertEqual(st["leads"]["a"]["elig"]["confirm"], [NOTE])


class PortalNote(unittest.TestCase):
    def rep(self, n, err="org list failed: Timeout: Failed to perform, curl: (28) Failed to connect to x.nic.in:443 after 75000 ms"):
        return {f"P{i} eProc": dict(maintenance=False, ok=False, rows=0, errors=[err]) for i in range(n)}

    def test_R11_2_timeouts_across_portals_say_down_across_india_in_the_radar_line_and_health(self):
        st = {}
        ps = portals.update(st, TODAY, eproc_rep=self.rep(9))
        self.assertTrue(ps["eproc_down"] and ps["eproc_all_india"])
        x = ctx(portals=portals.current(st, TODAY))
        self.assertEqual(V.radar_line(x), "working · govt e-proc portals down across India (not our fault)")
        self.assertIn("govt e-proc portals down across India (not our fault)", " ".join(portals.lines(ps)))
        h = V.health_txt(x)
        self.assertIn("PORTALS", h)
        self.assertIn("unreachable today (9)", h)

    def test_R11_2_maintenance_state_alone_turns_the_note_on(self):
        st = dict(eproc_maint=dict(since="2026-12-02", last_seen="2026-12-02", canary_down=True))
        self.assertEqual(portals.lines(portals.current(st, TODAY)), ["govt e-proc portals down across India (not our fault)"])
        st2 = dict(eproc_maint=dict(since="2026-12-02", canary_down=False))
        self.assertEqual(portals.lines(portals.current(st2, TODAY)), ["some govt e-proc portals down (not our fault)"])

    def test_R11_2_one_or_two_failed_portals_among_many_are_not_a_portal_outage(self):
        rep = {f"P{i} eProc": dict(maintenance=False, ok=True, rows=100, errors=[]) for i in range(8)}
        rep["P0 eProc"] = dict(maintenance=False, ok=False, rows=0, errors=["Failed to connect"])
        ps = portals.update({}, TODAY, eproc_rep=rep)
        self.assertFalse(ps["eproc_down"])
        self.assertEqual(portals.lines(ps), [])

    def test_R11_2_a_parse_failure_is_not_unreachable(self):
        rep = {f"P{i} eProc": dict(maintenance=False, ok=False, rows=0, errors=["0 rows: layout changed"]) for i in range(6)}
        self.assertEqual(portals.unreachable(rep), [])

    def test_R11_2_sppp_probe_failure_adds_its_own_line_and_a_new_day_starts_clean(self):
        st = {}
        portals.update(st, TODAY, sppp_up=False)
        x = ctx(portals=portals.current(st, TODAY))
        self.assertEqual(V.radar_line(x), "working · SPPP Rajasthan unreachable today")
        self.assertIn("SPPP Rajasthan (sppp.rajasthan.gov.in) did not answer", V.health_txt(x))
        self.assertEqual(portals.lines(portals.current(st, TODAY + dt.timedelta(days=1))), [])
        both = portals.update(dict(eproc_maint=dict(since="2026-12-02", canary_down=True)), TODAY, sppp_up=False)
        self.assertEqual(portals.lines(both), ["SPPP Rajasthan unreachable today"])   # eproc line comes from current(), which reads the maintenance state

    def test_R11_2_working_alone_when_everything_answers(self):
        st = {}
        portals.update(st, TODAY, sppp_up=True)
        self.assertEqual(V.radar_line(ctx(portals=portals.current(st, TODAY))), "working")

    def test_R11_2_the_old_eproc_note_still_works_and_is_not_printed_twice(self):
        self.assertEqual(V.radar_line(ctx(eproc_note="E-proc: NIC portals under maintenance (all India, since 2 Dec), will read when back")), "working · govt e-proc portals down across India (not our fault)")
        st = dict(eproc_maint=dict(since="2026-12-02", canary_down=True))
        x = ctx(eproc_note="E-proc: NIC portals under maintenance (all India, since 2 Dec), will read when back", portals=portals.current(st, TODAY))
        self.assertEqual(V.radar_line(x).count("e-proc portals down"), 1)


class PlaceFromOwnText(unittest.TestCase):
    def test_R11_3_deeg_printing_tender_takes_the_district_from_its_description(self):
        L = dict(title="Medical Health And Family Welfare Department - Rajasthan Tender | Printing And I.e.c. Arrangement", description="Tender for Printing/IEC Arrangement works in District Deeg.",
                 state_hint="Rajasthan", location="/ Medical Health And Family Welfare Department / Overview Medical Health And Family Welfare Department Tender ... More If you're looking for Rajasthan tenders")
        self.assertEqual(V.place(L), "Deeg, Rajasthan")

    def test_R11_3_cluster_library_takes_the_place_from_the_rfp_page(self):
        L = dict(title="RFP for Hiring of an Agency for Cluster Library Project Outcome Evaluation...", description="RFP for Hiring of an Agency for Cluster Library Project Outcome Evaluation...",
                 location="", state_hint=None, notice_text="RFP for Hiring of an Agency\nOrganisation: Smile Foundation\nLocation: Ratnagiri, Palghar, Maharashtra\nDeadline: 9 Dec 2026\n")
        self.assertEqual(V.place(L), "Ratnagiri, Palghar, Maharashtra")

    def test_R11_3_a_notice_that_says_location_india_or_lists_locations_is_a_place(self):
        self.assertEqual(V.place(dict(title="AV presentations", location="", notice_text="Organisation: SAATHII\nLocation: India Apply by: 10 Dec 2026 Relevant Sectors Communication")), "All India")
        self.assertEqual(V.place(dict(title="Hospital consultant", location="", notice_text="RFP\nLocations: Dehradun, Uttarakhand \nDeadline: x")), "Dehradun, Uttarakhand")

    def test_R11_3_state_hint_alone_beats_place_not_stated_and_nothing_known_still_says_so(self):
        self.assertEqual(V.place(dict(title="Street play", location="", state_hint="Rajasthan")), "Rajasthan")
        self.assertEqual(V.place(dict(title="Street play", location="", state_hint=None)), "place not stated")
        self.assertEqual(V.place(dict(title="Street play", location="Overview Department Tender ... More", state_hint="")), "place not stated")

    def test_R11_3_the_leads_own_location_still_wins_and_a_second_district_word_is_not_swallowed(self):
        self.assertEqual(V.place(dict(location="Jhunjhunu → Rajasthan", state_hint="Rajasthan", description="in District Deeg")), "Jhunjhunu, Rajasthan")
        L = dict(location="", state_hint="Rajasthan", description="Printing works in District Hospital Jaipur for the Health Department")
        self.assertNotIn("Hospital", V.place(L))

    def test_R11_3_short_title_line_carries_the_place(self):
        L = lead(location="", state_hint="Rajasthan", description="Tender for Printing/IEC Arrangement works in District Deeg.", notice_text="")
        line = V.short_text(ctx(open_leads=[L]))
        self.assertIn("Deeg, Rajasthan", line)
        self.assertNotIn("place not stated", line)


class RarArchives(unittest.TestCase):
    def fake(self, members, calls=None):
        """members: {name: bytes}. Stands in for bsdtar: '-tf' lists the names, '-xOf f -- pattern' streams one member."""
        def run(args, cap, timeout=60):
            if calls is not None:
                calls.append(list(args))
            if args[0] == "-tf":
                return "\n".join(members).encode()
            pat = args[-1].replace("\\", "")
            return members.get(pat, b"")[:cap + 1]
        return run

    def rar(self, d):
        f = os.path.join(d, "x.rar")
        with open(f, "wb") as fh:
            fh.write(b"Rar!\x1a\x07\x01\x00" + b"\0" * 20)
        return f

    def test_R11_4_sniff_knows_rar_and_a_rar_is_read_like_a_zip(self):
        notice = b"<html><body><p>Eligibility: bidders must be a registered society with 3 years of experience in health awareness.</p></body></html>" * 3
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            self.assertEqual(ND.sniff(f, "x.rar"), "rar")
            with mock.patch.object(ND, "_bsdtar", self.fake({"folder/Notice.html": notice})):
                parts = ND._read_file(f, d, name="x.rar", state=dict(files=0, bytes=0))
        self.assertEqual(len(parts), 1)
        self.assertTrue(parts[0]["how"].startswith("rar: "))
        self.assertIn("registered society", parts[0]["text"])
        self.assertEqual(parts[0]["name"], "Notice.html")

    def test_R11_4_same_caps_as_zip_file_count_and_total_bytes(self):
        members = {f"f{i}.txt": b"hello tender text " * 10 for i in range(ND.MAX_ZIP_FILES + 5)}
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "_bsdtar", self.fake(members)):
                got, notes = ND._unzip_members(f, d, 0, dict(files=0, bytes=0))
        self.assertEqual(len(got), ND.MAX_ZIP_FILES)
        self.assertTrue(any("archive limit" in n[1] for n in notes))
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "_bsdtar", self.fake({"big.bin": b"x" * 100})), mock.patch.object(ND, "MAX_ZIP_BYTES", 50):
                got, notes = ND._unzip_members(f, d, 0, dict(files=0, bytes=0))
        self.assertEqual(got, [])
        self.assertTrue(any("MB of contents reached" in n[1] or "archive limit" in n[1] for n in notes))

    def test_R11_4_member_names_never_choose_a_path_and_are_passed_after_double_dash(self):
        calls = []
        evil = {"../../etc/evil.txt": b"payload text " * 20, "/abs/path.txt": b"payload text " * 20}
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "_bsdtar", self.fake(evil, calls)):
                got, _ = ND._unzip_members(f, d, 0, dict(files=0, bytes=0))
            for dest, _name in got:
                self.assertTrue(os.path.realpath(dest).startswith(os.path.realpath(d) + os.sep))
        self.assertEqual(len(got), 2)
        self.assertTrue(all(c[-2] == "--" for c in calls if c[0] == "-xOf"))

    def test_R11_4_glob_characters_in_a_member_name_are_escaped(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "_bsdtar", self.fake({"Annex[1]*.txt": b"data " * 30}, calls)):
                ND._unzip_members(f, d, 0, dict(files=0, bytes=0))
        self.assertEqual(calls[1][-1], r"Annex\[1\]\*.txt")

    def test_R11_4_without_bsdtar_the_rar_is_skipped_with_a_reason_not_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "RAR_TOOL", "bsdtar-does-not-exist"):
                parts = ND._read_file(f, d, name="x.rar", state=dict(files=0, bytes=0))
        self.assertEqual(len(parts), 1)
        self.assertIn("bsdtar is not available", parts[0]["skip"])

    def test_R11_4_a_broken_or_encrypted_rar_is_an_error_part_never_a_crash(self):
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "_bsdtar", lambda *a, **k: b""):
                parts = ND._read_file(f, d, name="x.rar", state=dict(files=0, bytes=0))
        self.assertEqual(len(parts), 1)
        self.assertIn("could not be opened", parts[0]["err"])

    def test_R11_4_flatten_files_opens_a_rar_for_the_image_reader(self):
        with tempfile.TemporaryDirectory() as d:
            f = self.rar(d)
            with mock.patch.object(ND, "_bsdtar", self.fake({"scan.pdf": b"%PDF-1.4 fake"})):
                got = ND.flatten_files(f, d)
        self.assertEqual([(k, n) for _p, k, n in got], [("pdf", "scan.pdf")])

    def test_R11_4_real_bsdtar_reads_a_real_archive_when_one_is_available(self):
        import shutil
        import subprocess
        if not shutil.which("bsdtar"):
            self.skipTest("bsdtar not installed")
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "n.txt")
            with open(src, "w") as fh:
                fh.write("Eligibility: bidders must be a registered society. " * 5)
            tarf = os.path.join(d, "x.tar")
            subprocess.run(["bsdtar", "-cf", tarf, "-C", d, "n.txt"], check=True)
            self.assertEqual(ND._bsdtar(["-tf", tarf], 1000).decode().split(), ["n.txt"])
            self.assertIn(b"registered society", ND._bsdtar(["-xOf", tarf, "--", "n.txt"], 10000))


if __name__ == "__main__":
    unittest.main()
