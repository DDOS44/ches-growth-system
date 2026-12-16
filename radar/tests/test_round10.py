"""Round 10 tests (3 Dec 2026): every file type, daily retry, scans to the image reader, second routes, Tehri vs Garhwal."""
import datetime as dt
import io
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

from tradar import config as C, notice_doc as ND, read_routes as RR

FX = os.path.join(os.path.dirname(__file__), "fixtures")
TODAY = dt.date(2026, 12, 3)


def fx(name):
    with open(os.path.join(FX, name), "rb") as f:
        return f.read()


def getter_for(files):
    """files: {url: bytes}. Writes the bytes where the reader asks."""
    def g(u, path):
        with open(path, "wb") as f:
            f.write(files[u])
        return files[u][:5]
    return g


def make_docx(text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>" % text)
    return b.getvalue()


def make_xlsx(strings):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join("<si><t>%s</t></si>" % s for s in strings) + "</sst>")
    return b.getvalue()


def make_zip(members):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in members:
            z.writestr(n, d)
    return b.getvalue()


LONG = "The agency shall run awareness camps in schools of the district as per the scope of work. Bidders must be registered societies with three years of experience. " * 3


class FileTypes(unittest.TestCase):
    def sniff(self, data, name=""):
        with tempfile.NamedTemporaryFile(delete=False) as t:
            t.write(data)
        try:
            return ND.sniff(t.name, name)
        finally:
            os.remove(t.name)

    def test_R10_1_first_bytes_decide_the_kind(self):
        self.assertEqual(self.sniff(fx("r10_tenderfiles_summary.html")), "html")        # starts with a BOM and <style
        self.assertEqual(self.sniff(fx("r10_sppp_bid_detail.html")), "html")
        self.assertEqual(self.sniff(fx("r10_biddersheet.xls"), "biddersheetfinal1211.xls"), "xls")      # OLE with a Workbook stream
        self.assertEqual(self.sniff(fx("r10_chittorgarh_bid_document.pdf"), "x.docx"), "pdf")         # the name lies, the bytes do not
        self.assertEqual(self.sniff(fx("r10_dumka_small.zip")), "zip")                  # 'PK' without word/document.xml is NOT a docx
        self.assertEqual(self.sniff(make_docx("hello")), "docx")
        self.assertEqual(self.sniff(make_xlsx(["a"])), "xlsx")
        self.assertEqual(self.sniff(b"{\\rtf1\\ansi hello}"), "rtf")
        self.assertEqual(self.sniff(b"\xff\xd8\xff\xe0" + b"0" * 20), "jpeg")
        self.assertEqual(self.sniff(b"\x89PNG\r\n\x1a\n" + b"0" * 20), "png")
        self.assertEqual(self.sniff(b"Rar!\x1a\x07\x00" + b"0" * 20), "rar")
        self.assertEqual(self.sniff(b"7z\xbc\xaf\x27\x1c" + b"0" * 20), "7z")
        self.assertEqual(self.sniff(b"\x00\x01\x02\x03 nothing known"), "unknown")

    def test_R10_1_html_summary_is_read_as_text_and_alone_does_not_make_a_notice_read(self):
        r = ND.read_notice(["https://tenderfiles.com/a.html"], None, getter=getter_for({"https://tenderfiles.com/a.html": fx("r10_tenderfiles_summary.html")}))
        self.assertIn("Punjab Skill Development Mission", r["full"])
        self.assertIn("PSDM/PB/2026/3889", r["full"])
        self.assertTrue(r["wrapper_only"])
        self.assertEqual(r["how"], "portal summary only")
        self.assertIn("no notice document gave text", r["error"])

    def test_R10_1_old_xls_is_skipped_with_a_reason_and_never_condemns_the_notice(self):
        files = {"u/sheet.xls": fx("r10_biddersheet.xls"), "u/notice.pdf": b"%PDF-1.4 fake"}
        with mock.patch.object(ND, "_pdf_text", lambda f, d: (LONG, "pdftotext")):
            r = ND.read_notice(["u/sheet.xls", "u/notice.pdf"], None, getter=getter_for(files))
        self.assertIn("awareness camps", r["full"])
        self.assertEqual(r["error"], "")                                           # a skipped price sheet is not an error
        self.assertTrue(any("bidder price sheet), not needed for eligibility" in s for s in r["skipped"]))
        self.assertFalse(r["wrapper_only"])
        self.assertEqual(r["how"], "pdftotext")
        only = ND.read_notice(["u/sheet.xls"], None, getter=getter_for(files))
        self.assertEqual(only["full"], "")
        self.assertIn("bidder price sheet", only["error"])                         # nothing else to read: the reason is shown

    def test_R10_1_xlsx_cell_text_is_read_like_docx(self):
        x = make_xlsx(["Item of work", "Printing of IEC material for the district health society", "Quantity 500", "Rate to be quoted by the bidder in rupees only"])
        r = ND.read_notice(["u/boq.xlsx"], None, getter=getter_for({"u/boq.xlsx": x}))
        self.assertIn("Printing of IEC material", r["full"])
        self.assertTrue(r["wrapper_only"])                                         # price cells alone never make a notice read

    def test_R10_1_zip_of_two_pdfs_is_unzipped_and_each_read(self):
        z = make_zip([("a.pdf", b"%PDF-1.4 one"), ("b.pdf", b"%PDF-1.4 two")])
        seen = []

        def fake(f, d):
            seen.append(f)
            return ("Expression of interest for empanelment of training providers. " * 8 + str(len(seen)), "pdftotext")
        with mock.patch.object(ND, "_pdf_text", fake):
            r = ND.read_notice(["u/all.zip"], None, getter=getter_for({"u/all.zip": z}))
        self.assertEqual(len(seen), 2)
        self.assertIn("NEXT DOCUMENT", r["full"])
        self.assertTrue(r["how"].startswith("zip: pdftotext"))
        self.assertEqual(r["error"], "")
        self.assertFalse(r["wrapper_only"])

    def test_R10_1_the_real_dumka_style_zip_is_not_called_a_docx(self):
        with mock.patch.object(ND, "_pdf_text", lambda f, d: ("Notice inviting expression of interest for Rural Mason Training under PMAY-G. " * 6, "pdftotext")):
            r = ND.read_notice(["u/dumka.zip"], None, getter=getter_for({"u/dumka.zip": fx("r10_dumka_small.zip")}))
        self.assertIn("Rural Mason", r["full"])
        self.assertNotIn("docx unreadable", r["error"])
        self.assertNotIn("KeyError", r["error"])

    def test_R10_1_zip_members_never_choose_their_path(self):
        z = make_zip([("../../evil.pdf", b"%PDF-1.4 evil"), ("/tmp/r10_abs_evil.pdf", b"%PDF-1.4 evil2"), ("sub/ok.pdf", b"%PDF-1.4 ok")])
        with tempfile.TemporaryDirectory() as outer:
            inner = os.path.join(outer, "work")
            os.makedirs(inner)
            with mock.patch.object(ND, "_pdf_text", lambda f, d: ("Selection of training agencies for the district health mission. " * 8, "pdftotext")):
                f = os.path.join(inner, "n.bin")
                open(f, "wb").write(z)
                parts = ND._read_file(f, inner)
            self.assertEqual(len([p for p in parts if p["text"]]), 3)
            self.assertFalse(os.path.exists(os.path.join(outer, "evil.pdf")))
            self.assertFalse(os.path.exists("/tmp/r10_abs_evil.pdf"))
            for root, _, files in os.walk(outer):
                self.assertTrue(os.path.realpath(root).startswith(os.path.realpath(outer)))

    def test_R10_1_zip_caps_files_bytes_and_depth(self):
        many = make_zip([(f"d{i}.docx", make_docx(LONG)) for i in range(25)])
        r = ND.read_notice(["u/many.zip"], None, getter=getter_for({"u/many.zip": many}))
        self.assertEqual(r["full"].count("=== NEXT DOCUMENT ==="), 0)               # identical docs dedupe to one text, but only 20 files were opened
        self.assertTrue(any("only the first 20 files are read" in s for s in r["skipped"]))
        big = make_zip([("a.docx", make_docx(LONG + "alpha")), ("b.docx", make_docx(LONG + "beta"))])
        with mock.patch.object(ND, "MAX_ZIP_BYTES", len(make_docx(LONG)) + 50):
            r2 = ND.read_notice(["u/big.zip"], None, getter=getter_for({"u/big.zip": big}))
        self.assertTrue(any("archive limit" in s for s in r2["skipped"]))
        self.assertIn("alpha", r2["full"])
        self.assertNotIn("beta", r2["full"])
        inner3 = make_zip([("z.docx", make_docx(LONG + "deep"))])
        inner2 = make_zip([("three.zip", inner3), ("keep.docx", make_docx(LONG + "level two"))])
        inner1 = make_zip([("two.zip", inner2)])
        r3 = ND.read_notice(["u/n.zip"], None, getter=getter_for({"u/n.zip": inner1}))
        self.assertIn("level two", r3["full"])
        self.assertNotIn("deep", r3["full"])
        self.assertTrue(any("nested zip past one level" in s for s in r3["skipped"]))

    @unittest.skipUnless(shutil.which("textutil"), "needs macOS textutil")
    def test_R10_1_old_doc_and_rtf_read_through_textutil(self):
        with tempfile.TemporaryDirectory() as d:
            rtf = os.path.join(d, "n.rtf")
            open(rtf, "w").write("{\\rtf1\\ansi " + LONG.replace(".", ".\\par ") + "}")
            subprocess.run(["textutil", "-convert", "doc", rtf, "-output", os.path.join(d, "n.doc")], check=True, capture_output=True)
            doc = open(os.path.join(d, "n.doc"), "rb").read()
            rtfb = open(rtf, "rb").read()
        self.assertEqual(self.sniff(doc), "doc")
        r = ND.read_notice(["u/n.doc", "u/n.rtf"], None, getter=getter_for({"u/n.doc": doc, "u/n.rtf": rtfb + b" "}))
        self.assertIn("awareness camps", r["full"])
        self.assertIn("via textutil", r["how"])
        self.assertEqual(r["error"], "")

    @unittest.skipUnless(shutil.which("pdftoppm") and os.path.exists(ND.OCR_BIN), "needs pdftoppm and the OCR helper")
    def test_R10_1_a_jpeg_scan_goes_through_ocr(self):
        with tempfile.TemporaryDirectory() as d:
            pdf = os.path.join(d, "n.pdf")
            open(pdf, "wb").write(fx("r10_chittorgarh_bid_document.pdf"))
            subprocess.run(["pdftoppm", "-r", "110", "-jpeg", "-f", "1", "-l", "1", pdf, os.path.join(d, "pg")], check=True, capture_output=True)
            jpg = open(os.path.join(d, [x for x in os.listdir(d) if x.endswith(".jpg")][0]), "rb").read()
        self.assertEqual(self.sniff(jpg), "jpeg")
        r = ND.read_notice(["u/scan.jpg"], None, getter=getter_for({"u/scan.jpg": jpg}))
        self.assertTrue(r["full"] or r["scans_unread"])          # read by OCR, or flagged as an unread scan for the AI reader
        self.assertIn("jpeg", r["kinds"])

    def test_R10_1_7z_is_skipped_naming_the_type_and_a_damaged_rar_says_so(self):
        # round 11 item 4: RAR is now READ (bsdtar, like a zip: tests in test_round11); 7z is still skipped with its type named. Bytes that are not a real RAR are a named error, not a crash.
        r = ND.read_notice(["u/a.rar", "u/b.7z"], None, getter=getter_for({"u/a.rar": b"Rar!\x1a\x07\x00" + b"1" * 30, "u/b.7z": b"7z\xbc\xaf\x27\x1c" + b"2" * 30}))
        self.assertTrue(any("7z archive (not read)" in s for s in r["skipped"]))
        self.assertIn("RAR archive", r["error"])

    def test_R10_1_unknown_bytes_name_the_start_of_the_file(self):
        r = ND.read_notice(["u/x.bin"], None, getter=getter_for({"u/x.bin": b"\x00\x01\x02\x03 who knows"}))
        self.assertIn("unrecognised file type (starts with 00010203)", r["error"])

    def test_R10_1_a_real_text_layer_is_not_called_legacy_but_mis_mapped_text_is(self):
        import subprocess as sp
        for name in ("r10_chittorgarh_bid_document.pdf", "gem_firozabad_GEM-2026-B-8207998_bid.pdf"):             # real Unicode Hindi BoQ; real bilingual GeM bid with dropped vowel signs
            txt = sp.run(["pdftotext", "-layout", os.path.join(FX, name), "-"], capture_output=True, text=True).stdout
            self.assertEqual(ND.legacy_font_text(txt), "", name)
        devanagari_mismapped = "ाकि ीमन ुपर ेहै ॉनत ोगा ौर ंस ःक ्रम " * 12
        self.assertIn("mis-mapped", ND.legacy_font_text(devanagari_mismapped))
        latin_junk = ("lwpuk izkIr djus gsrq vkosnu vkeaf=r fd;s tkrs gSa fu;e mi;qDr izdkj ls ;g fufonk " * 30)
        self.assertIn("real words", ND.legacy_font_text(latin_junk))
        with mock.patch.object(ND, "_run", lambda cmd, tt: latin_junk):
            t2, how2 = ND._pdf_text("x.pdf", tempfile.gettempdir())
        self.assertIn("GARBLED", how2)
        self.assertIn("legacy-font", how2)
        short_english_table = "Item 1 Rs 500 Qty 3 " * 30
        self.assertEqual(ND.legacy_font_text(short_english_table), "")                 # a short numeric table is not junk

    def test_R10_1_old_one_answer_reader_still_works_for_company_watch(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(ND, "_pdf_text", lambda f, dd: (LONG, "pdftotext")):
                t, how, err, sha, local = ND._read_one("u/a.pdf", d, getter=getter_for({"u/a.pdf": b"%PDF-1.4 x"}))
        self.assertIn("awareness camps", t)
        self.assertEqual((how, err), ("pdftotext", ""))
        self.assertTrue(sha and local)


if __name__ == "__main__":
    unittest.main()


# ================================================================================================================ items 2, 3, 4, 5
from tradar import read_retry as RT, rules, vision_pass as V, report_v3  # noqa: E402

CHECK_ERR = "document is neither PDF nor DOCX; document is neither PDF nor DOCX"
GOOD_TEXT = ("Request for proposal for selection of NGOs to run awareness camps in schools of the district. Eligible bidders: registered societies or trusts with 3 years of experience "
             "in health awareness. Submit proposals by email to the district office. " * 3)


def good_read(**kw):
    r = dict(text=GOOD_TEXT[:5000], full=GOOD_TEXT, how="pdftotext", error="", path="", gem={}, scans_unread=0, skipped=[], kinds=["pdf"], wrapper_only=False, doc_urls=[])
    r.update(kw)
    return r


def agg_lead(n, days=5, **kw):
    L = dict(kind="aggregator", id=f"id{n}", title=f"Awareness camps in schools of district {n}", what=f"Awareness camps in schools of district {n}", description=f"Awareness camps in schools of district {n}",
             prio="B", closing=(TODAY + dt.timedelta(days=days)).isoformat(), location="Lucknow, Uttar Pradesh", state_hint="Uttar Pradesh", authority="State Mission",
             url=f"https://www.tenderdetail.com/Indian-Tenders/TenderNotice/{n}/abc", urls=[f"https://www.tenderdetail.com/Indian-Tenders/TenderNotice/{n}/abc"], source="TenderDetail", fit="fits",
             critic=dict(work_kind="services_people_facing", ngo_eligibility="allowed", ches_can_apply="yes", needs_we_lack=[], main_purpose="social", confidence="high"),
             g_type="service_rfp_eoi", tier=1, g_fit=3, notice_how="", notice_error=CHECK_ERR, elig={}, eligibility="not_evaluated")
    L.update(kw)
    return L


class DailyRetry(unittest.TestCase):
    def state(self, *leads):
        return dict(leads={f"k{i}": L for i, L in enumerate(leads)})

    def fake_sources(self, urls=("https://t/a.pdf",), route="own aggregator page", notes=()):
        return lambda L, st, today, getters=None: dict(urls=list(urls), page_url="", route=route, notes=list(notes))

    def test_R10_2_failed_read_means_no_text_or_only_a_portal_summary(self):
        self.assertTrue(RT.failed_read(agg_lead(1)))
        self.assertTrue(RT.failed_read(agg_lead(1, notice_how="portal summary only", notice_wrapper_only=True)))
        self.assertFalse(RT.failed_read(agg_lead(1, notice_how="pdftotext", notice_error="download failed (URLError)")))        # one stray attachment error is not a failed read
        self.assertFalse(RT.failed_read(agg_lead(1, notice_how="gemini-vision", vision=dict(status="read"))))
        self.assertFalse(RT.failed_read(agg_lead(1, notice_how="ocr GARBLED (only 3 real words)")))                          # a garbled scan is the image reader's job

    def test_R10_2_a_fixed_read_moves_the_lead_out_of_check_and_logs_the_retry(self):
        st = self.state(agg_lead(1))
        rows, s = RT.run(st, TODAY, sources_fn=self.fake_sources(), reader=lambda u, page, lid: good_read())
        self.assertEqual((rows[0]["old"], rows[0]["status"]), ("Check the notice first", "read"))
        self.assertEqual(rows[0]["new"], "Apply this week")
        L = st["leads"]["k0"]
        self.assertEqual(L["notice_how"], "pdftotext")
        self.assertEqual(L["notice_error"], "")
        self.assertEqual(L["read_retry"]["count"], 1)
        self.assertEqual(L["read_retry"]["result"], "read")
        self.assertEqual(L["read_route"], "own aggregator page")
        self.assertEqual(L["doc_urls"], ["https://t/a.pdf"])
        self.assertEqual(s, dict(tried=1, fixed=1, gave_up=[]))

    def test_R10_2_once_a_day_only(self):
        st = self.state(agg_lead(1))
        calls = []

        def reader(u, page, lid):
            calls.append(1)
            return dict(text="", full="", how="", error="page http 503", path="")
        RT.run(st, TODAY, sources_fn=self.fake_sources(), reader=reader)
        RT.run(st, TODAY, sources_fn=self.fake_sources(), reader=reader)                    # same day: not tried again
        self.assertEqual(len(calls), 1)
        self.assertEqual(st["leads"]["k0"]["read_retry"]["count"], 1)
        RT.run(st, TODAY + dt.timedelta(days=1), sources_fn=self.fake_sources(), reader=reader)
        self.assertEqual(len(calls), 2)
        self.assertEqual(st["leads"]["k0"]["read_retry"]["count"], 2)

    def test_R10_2_five_days_of_the_same_failure_and_it_stops(self):
        st = self.state(agg_lead(1, prio="C", g_fit=1, days=30))
        calls = []

        def reader(u, page, lid):
            calls.append(1)
            return dict(text="", full="", how="", error="page http 503", path="")
        for i in range(8):
            rows, s = RT.run(st, TODAY + dt.timedelta(days=i), sources_fn=self.fake_sources(), reader=reader, cap=5)
        self.assertEqual(len(calls), 5)                                                  # days 1-5 tried, then left alone
        rr = st["leads"]["k0"]["read_retry"]
        self.assertTrue(rr["gave_up"])
        self.assertEqual(rr["count"], 5)
        self.assertEqual(len(s["gave_up"]), 1)                                           # named in the summary / health.txt

    def test_R10_2_a_different_failure_resets_the_count_of_the_same_failure(self):
        st = self.state(agg_lead(1, prio="C", g_fit=1, days=30))
        errs = iter(["page http 503", "page http 503", "page http 503", "download failed (URLError)", "page http 503", "page http 503"])

        def reader(u, page, lid):
            return dict(text="", full="", how="", error=next(errs), path="")
        for i in range(6):
            RT.run(st, TODAY + dt.timedelta(days=i), sources_fn=self.fake_sources(), reader=reader)
        rr = st["leads"]["k0"]["read_retry"]
        self.assertFalse(rr.get("gave_up"))
        self.assertEqual(rr["same"], 2)

    def test_R10_2_no_route_gives_a_plain_note_for_the_card_and_still_counts(self):
        st = self.state(agg_lead(1))
        rows, s = RT.run(st, TODAY, sources_fn=self.fake_sources(urls=(), route="", notes=["BidAssist lists no document for this bid (BidAssist keeps documents behind its login)"]))
        self.assertEqual(rows[0]["status"], "failed")
        L = st["leads"]["k0"]
        self.assertIn("BidAssist keeps documents behind its login", L["read_note"])
        self.assertIn("BidAssist keeps documents behind its login", report_v3.missing(L))
        self.assertFalse(report_v3.notice_read(L))

    def test_R10_4_the_card_names_a_second_route_when_one_was_used(self):
        el = dict(status="PASS", reasons=[], gaps=[], quotes=[], criteria=[], notes=[])
        L = agg_lead(1, notice_how="pdftotext", notice_error="", elig=el, eligibility="PASS", read_route="the same bid's other aggregator page", location="Lucknow, Uttar Pradesh")
        self.assertIn("read through the same bid&#x27;s other aggregator page", report_v3.card(L, TODAY).replace("&#39;", "&#x27;"))
        self.assertNotIn("read through", report_v3.card(dict(L, read_route="own aggregator page"), TODAY))

    def test_R10_2_portal_summary_alone_is_not_a_read_notice(self):
        L = agg_lead(1, notice_how="portal summary only", notice_wrapper_only=True, elig=dict(status="UNKNOWN"), eligibility="UNKNOWN")
        self.assertFalse(report_v3.notice_read(L))
        self.assertIn("summary page", report_v3.missing(L))

    def test_R10_2_c_leads_with_a_real_theme_and_an_unread_notice_follow_the_section_leads_within_the_cap(self):
        sec_lead = agg_lead(1)
        c_lead = agg_lead(2, prio="C", g_fit=1, notice_error="docx unreadable (KeyError)", days=8)
        weak = agg_lead(3, prio="C", g_fit=0, days=8)
        st = self.state(sec_lead, c_lead, weak)
        cands, _ = RT.candidates(st, TODAY)
        self.assertEqual([L["id"] for L in cands], ["id1", "id2"])                      # weak-theme C is not retried

    def test_R10_2_a_failed_notice_after_a_partial_read_keeps_the_portal_text_but_stays_unread(self):
        st = self.state(agg_lead(1))
        summary_only = good_read(how="portal summary only", wrapper_only=True, error="only the portal's summary page / a spreadsheet could be read; no notice document gave text")
        rows, s = RT.run(st, TODAY, sources_fn=self.fake_sources(), reader=lambda u, page, lid: summary_only)
        self.assertEqual(rows[0]["status"], "failed")
        L = st["leads"]["k0"]
        self.assertTrue(L["notice_wrapper_only"])
        self.assertEqual(L["read_retry"]["result"], "failed")
        self.assertEqual(rows[0]["new"], "Check the notice first")


class ScansToTheImageReader(unittest.TestCase):
    def test_R10_3_any_unread_scan_makes_a_lead_a_candidate_not_only_the_garbled_flag(self):
        st = dict(leads={"k0": agg_lead(1, notice_how="html page + pdftotext", notice_error="", notice_scans_unread=1, elig=dict(status="PASS"), eligibility="PASS"),
                         "k1": agg_lead(2, notice_how="pdftotext", notice_error="", elig=dict(status="PASS"), eligibility="PASS"),
                         "k2": agg_lead(3, notice_how="gemini-vision", notice_scans_unread=0, vision=dict(status="read"), elig=dict(status="PASS"), eligibility="PASS")})
        cands, _ = V.candidates(st, TODAY)
        self.assertEqual([L["id"] for L in cands], ["id1"])

    def test_R10_3_a_scan_inside_a_zip_and_a_photographed_page_are_found(self):
        z = make_zip([("scan.pdf", b"%PDF-1.4 scan"), ("text.pdf", b"%PDF-1.4 text"), ("photo.jpg", b"\xff\xd8\xff\xe0" + b"1" * 40)])
        files = {"u/all.zip": z}

        def fake_run(cmd, timeout):
            if cmd[0] == "pdftotext":
                return "word " * 200 if open(cmd[-2], "rb").read().endswith(b"text") else ""
            if cmd[0] == "pdfinfo":
                return "Pages: 12\n"
            return ""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ND, "_run", fake_run):
            pdfs = V.scanned_pdfs(["u/all.zip"], tmp, getter_for(files))
            imgs = V.scanned_images(["u/all.zip"], tmp, getter_for(files))
        self.assertEqual([n for _, n in pdfs], [12])                                  # the scan, not the readable text PDF
        self.assertEqual(len(imgs), 1)

    def test_R10_3_a_legacy_font_text_layer_counts_as_a_scan(self):
        junk = ("lwpuk izkIr djus gsrq vkosnu vkeaf=r fd;s tkrs gSa fu;e mi;qDr izdkj ls ;g fufonk " * 30)

        def fake_run(cmd, timeout):
            return junk if cmd[0] == "pdftotext" else ("Pages: 3\n" if cmd[0] == "pdfinfo" else "")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ND, "_run", fake_run):
            pdfs = V.scanned_pdfs(["u/n.pdf"], tmp, getter_for({"u/n.pdf": b"%PDF-1.4 x"}))
        self.assertEqual(len(pdfs), 1)

    def test_R10_3_an_image_only_notice_is_read_by_one_call_with_the_page_budget(self):
        english = ("Notice inviting applications from registered NGOs for running health awareness camps in schools of the district. The bidder must have an average annual turnover of "
                   "Rs 5 lakh in the last three financial years. Eligible agencies include registered societies and trusts working in health and education sectors of the district. "
                   "Proposals must be submitted before the closing date together with registration certificates, audited accounts and experience letters from earlier projects.")
        quote = "The bidder must have an average annual turnover of Rs 5 lakh in the last three financial years."
        calls = []

        def call(prompt, key, folder, log=print):
            calls.append((prompt, sorted(os.listdir(folder))))
            return [dict(page="p-1.png", original=english, english=english, figures=[dict(field="turnover", value="Rs 5 lakh", quote=quote)])]
        L = agg_lead(1, notice_how="", notice_error="jpeg image, OCR read nothing", notice_scans_unread=1)
        with mock.patch.object(V, "scanned_pdfs", lambda urls, tmp, getter=None: []), mock.patch.object(V, "scanned_images", lambda urls, tmp, getter=None: ["/x/photo.jpg"]), \
                mock.patch.object(V, "render_image", lambda path, folder, k: (open(os.path.join(folder, f"p-{k}.png"), "wb").close() or os.path.join(folder, f"p-{k}.png"), 1)):
            rd = V.read_lead(L, TODAY, ["u/photo.jpg"], call=call)
        self.assertEqual(rd["status"], "read")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], ["p-1.png"])
        self.assertEqual(rd["figures"][0]["quote"], quote)


class SecondRoutes(unittest.TestCase):
    BOARD = """<table><tr class="gridRow"><td><a id="x" href="javascript:__doPostBack(1)"><img src="joblogos/308727.png" id="img47"/></a>
      <a><span id="ContentPlaceHolder1_grdJobs_lblJobTitle_47">RFP for Hiring of an Agency for Cluster Library Project Outcome Evaluation...</span></a></td></tr>
      <tr class="gridRow"><td><span id="ContentPlaceHolder1_grdJobs_lblJobTitle_48">ToR For Baseline Survey For Climate Resilient Water Security In Jhargram D...</span></td></tr>
      <tr class="gridRow"><td><img src="joblogos/308800.png"/><span id="ContentPlaceHolder1_grdJobs_lblJobTitle_49">RFP - Setting up Mini Science Labs (Mera STEM Kendra) in 50 Government Sch...</span></td></tr></table>"""

    def test_R10_4_devnet_row_id_comes_from_the_logo_and_a_row_without_a_logo_is_never_paired_with_the_neighbours(self):
        self.assertEqual(RR.devnet_detail_url("RFP for Hiring of an Agency for Cluster Library Project Outcome Evaluation – Round 1 (2027), Ratnagiri", self.BOARD),
                         "https://devnetjobsindia.org/jobdescription.aspx?job_id=308727")
        self.assertEqual(RR.devnet_detail_url("RFP for Hiring of an Agency for Cluster Library Project Outcome Evalua", self.BOARD), "https://devnetjobsindia.org/jobdescription.aspx?job_id=308727")     # the lead's own title may be cut too
        self.assertEqual(RR.devnet_detail_url("ToR For Baseline Survey For Climate Resilient Water Security In Jhargram District", self.BOARD), "")        # that row has no logo id: no guess
        self.assertEqual(RR.devnet_detail_url("Some other RFP that is not on the board at all, long enough", self.BOARD), "")

    def test_R10_4_devnet_route_checks_the_detail_page_carries_the_title(self):
        L = dict(url="https://devnetjobsindia.org/rfp_assignments.aspx", title="RFP for Hiring of an Agency for Cluster Library Project Outcome Evalua...")
        page_ok = "<title>RFP for Hiring of an Agency for Cluster Library Project Outcome Evaluation – Round 1 (2027) | DevNetJobsIndia</title>"

        def get_ok(u, t):
            return (200, self.BOARD if "rfp_assignments" in u else page_ok)

        def get_wrong(u, t):
            return (200, self.BOARD if "rfp_assignments" in u else "<title>Some other job</title>")
        self.assertEqual(RR.devnet_route(L, get_ok)["page_url"], "https://devnetjobsindia.org/jobdescription.aspx?job_id=308727")
        self.assertEqual(RR.devnet_route(L, get_wrong)["page_url"], "")
        self.assertIn("does not carry this title", RR.devnet_route(L, get_wrong)["note"])

    def test_R10_4_devnet_detail_page_text_is_the_notice(self):
        page = "<html><head><title>RFP Cluster Library</title></head><body><h1>RFP for Hiring of an Agency for Cluster Library Project Outcome Evaluation</h1>" + "<p>" + GOOD_TEXT + "</p></body></html>"
        r = ND.read_page_notice("https://devnetjobsindia.org/jobdescription.aspx?job_id=308727", "t", getter=lambda u, t: (200, page))
        self.assertIn("Cluster Library", r["full"])
        self.assertEqual(r["error"], "")

    # real strings: BidAssist lead and the SPPP row for the Deeg printing / IEC bid (data/eproc/2026-12-02.jsonl)
    DEEG = dict(title="Medical Health And Family Welfare Department - Rajasthan Tender | Printing And I.e.c. Arrangement", description="Tender for Printing/IEC Arrangement works in District Deeg.",
                authority="Medical Health And Family Welfare Department", tender_no="***", closing="2026-12-09", state_hint="Rajasthan")
    ROW = dict(published="25/11/2026", closes="2026-12-09", ref="MHS2627A3344", tender_id="MHS2627SSOB04482", org="Medical and health Services", title="PRINTING AND I.E.C. ARRANGEMENT", portal="Rajasthan SPPP")

    def test_R10_4_sppp_row_matched_by_closing_date_issuer_and_title(self):
        other = dict(self.ROW, tender_id="MHS2627SSOB04999", ref="MHS2627A9999", title="CLEANING SERVICE AT CHC GUDAMALANI")
        self.assertEqual(RR.sppp_match(self.DEEG, [other, self.ROW])["tender_id"], "MHS2627SSOB04482")
        self.assertIsNone(RR.sppp_match(dict(self.DEEG, closing="2026-12-10"), [self.ROW]))                       # different closing date
        self.assertIsNone(RR.sppp_match(self.DEEG, [dict(self.ROW, org="Directorate Local Bodies")]))             # different issuer
        self.assertEqual(RR.sppp_match(dict(self.DEEG, tender_no="MHS2627A3344", title="x", description="x"), [self.ROW])["tender_id"], "MHS2627SSOB04482")   # the NIB code alone
        twin = dict(self.ROW, tender_id="MHS2627SSOB04483", ref="MHS2627A3345")
        self.assertIsNone(RR.sppp_match(self.DEEG, [self.ROW, twin]))                                              # two equal rows: ambiguous, no guess

    def test_R10_4_a_day_with_no_sppp_rows_does_not_hide_the_last_good_list(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "2026-12-02.jsonl"), "w").write(json.dumps(self.ROW) + "\n")
            open(os.path.join(d, "2026-12-03.jsonl"), "w").write(json.dumps(dict(portal="Haryana eProc", title="x")) + "\n")        # today: SPPP was unreachable, no SPPP rows
            rows = RR.sppp_rows(d)
        self.assertEqual([r["tender_id"] for r in rows], ["MHS2627SSOB04482"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(RR.sppp_rows(d), [])

    def test_R10_4_sppp_route_saves_the_bid_documents_once_and_never_solves_a_captcha(self):
        RR._SPPP_UP.clear()
        saved = {}

        def detail(c):
            return saved.get("d")

        def fetch_docs(ubns):
            saved["d"] = dict(doc_urls=["sppp-local:/x/detail.txt", "sppp-local:/x/nib.pdf"], captcha=False)
        d = RR.sppp_route(self.DEEG, rows=[self.ROW], fetch_docs=fetch_docs, detail=detail, probe=lambda: True)
        self.assertEqual(d["ubn"], "MHS2627SSOB04482")
        self.assertEqual(len(d["urls"]), 2)
        d2 = RR.sppp_route(self.DEEG, rows=[self.ROW], fetch_docs=lambda u: 1 / 0, detail=lambda c: None, probe=lambda: True)
        self.assertIn("could not be saved", d2["note"])
        cap = RR.sppp_route(self.DEEG, rows=[self.ROW], fetch_docs=lambda u: None, detail=lambda c: dict(doc_urls=["sppp-local:/x/d.txt"], captcha=True))
        self.assertIn("captcha for this bid (never solved)", cap["note"])

    def test_R10_4_an_unreachable_sppp_costs_one_probe_not_three_minutes_per_lead(self):
        RR._SPPP_UP.clear()
        probes = []

        def probe():
            probes.append(1)
            return False
        fetched = []
        for _ in range(3):
            d = RR.sppp_route(self.DEEG, rows=[self.ROW], fetch_docs=lambda u: fetched.append(u), detail=lambda c: None, probe=probe)
        self.assertEqual((len(probes), fetched), (1, []))
        self.assertIn("could not be reached today", d["note"])
        RR._SPPP_UP.clear()

    def test_R10_2_the_retry_stage_has_a_time_budget(self):
        st = dict(leads={f"k{i}": agg_lead(i) for i in range(4)})
        ticks = iter(range(0, 10000, 400))
        rows, s = RT.run(st, TODAY, sources_fn=lambda L, st_, today, getters=None: dict(urls=[], page_url="", route="", notes=["x"]), reader=lambda u, p, l: None, budget_seconds=900, clock=lambda: next(ticks))
        self.assertGreaterEqual(sum(1 for r in rows if r["status"] == "not tried (cap)"), 1)
        self.assertIn("time budget", [r for r in rows if r["status"] == "not tried (cap)"][0]["why"])

    def test_R10_4_the_other_aggregators_copy_supplies_the_documents(self):
        td = "https://www.tenderdetail.com/Indian-Tenders/TenderNotice/1/aaa"
        ba = "https://bidassist.com/rajasthan-tenders/x/detail-1"
        L = agg_lead(1, url=ba, urls=[ba, td], source="BidAssist")
        seen = []

        def fd(card):
            seen.append(card["url"])
            return dict(doc_urls=["https://tenderfiles.com/n.pdf"]) if "tenderdetail" in card["url"] else dict(doc_urls=[])
        src = RT.sources(L, dict(leads={"k": L}), TODAY, getters=dict(fetch_detail=fd, sites=[]))
        self.assertEqual(src["urls"], ["https://tenderfiles.com/n.pdf"])
        self.assertEqual(seen, [ba, td])                                                 # own page first, then the other aggregator's copy
        self.assertEqual(src["route"], "the same bid's other aggregator page")

    def test_R10_4_twin_lead_in_the_ledger_is_used_by_the_dedupe_rule(self):
        td = agg_lead(1, id="58000001", title="Printing IEC arrangement works in district Deeg Rajasthan", description="Printing IEC arrangement works in district Deeg Rajasthan",
                      url="https://www.tenderdetail.com/Indian-Tenders/TenderNotice/58000001/abc", urls=["https://www.tenderdetail.com/Indian-Tenders/TenderNotice/58000001/abc"])
        ba = agg_lead(2, id="ba1", title="Printing IEC arrangement works in district Deeg Rajasthan", description="Printing IEC arrangement works in district Deeg Rajasthan",
                      url="https://bidassist.com/x/detail-ba1", urls=["https://bidassist.com/x/detail-ba1"], source="BidAssist", closing=td["closing"])
        self.assertEqual(RR.twin_urls(ba, {"a": td, "b": ba}), [td["url"]])
        unrelated = agg_lead(3, title="Supply of laboratory equipment for the hospital", description="Supply of laboratory equipment for the hospital", closing=td["closing"])
        self.assertEqual(RR.twin_urls(ba, {"a": unrelated, "b": ba}), [])

    def test_R10_4_bidassist_without_any_copy_says_so_on_the_card(self):
        ba = "https://bidassist.com/rajasthan-tenders/x/detail-9"
        L = agg_lead(9, url=ba, urls=[ba], source="BidAssist", state_hint="", location="")
        src = RT.sources(L, dict(leads={"k": L}), TODAY, getters=dict(fetch_detail=lambda c: dict(doc_urls=[]), sites=[]))
        self.assertEqual(src["urls"], [])
        self.assertTrue(any("BidAssist keeps documents behind its login" in n for n in src["notes"]))

    SITE = dict(name="REC Foundation / RECPDCL", match="rec foundation|recpdcl", pages=["https://www.recpdcl.in/tenders", "https://www.recpdcl.in/csr"])

    def test_R10_4_issuer_site_notice_found_by_title_words_plus_closing_date(self):
        L = dict(title="Conducting Skill Development Training Programmes (SDTP) for 300 Short-Term Training (STT) candidates and 2,000 Recognition of Prior Learning (RPL) candidates under the REC Foundation's CSR initiative",
                 description="Conducting Skill Development Training Programmes (SDTP) for 300 Short-Term Training (STT) candidates and 2,000 Recognition of Prior Learning (RPL) candidates under the REC Foundation's CSR initiative",
                 closing="2026-12-10", authority="Private Company")
        page = ("Some other tender for smart meters [https://www.recpdcl.in/assets/data/tenders/meters.pdf] 12.11.2026\n"
                "RFP for Conducting Skill Development Training Programmes (SDTP) for 300 STT candidates and 2000 Recognition of Prior Learning RPL candidates REC Foundation CSR "
                "[https://www.recpdcl.in/assets/data/tenders/sdtp_rfp.pdf] Last date 10.12.2026\n")
        d = RR.issuer_route(L, sites=[self.SITE], getter=lambda u, t: (200, "<html><body><a href='x'>x</a></body></html>" if False else page_to_html(page)))
        self.assertEqual(d["urls"], ["https://www.recpdcl.in/assets/data/tenders/sdtp_rfp.pdf"])
        none = RR.issuer_route(L, sites=[self.SITE], getter=lambda u, t: (200, "<html><body><a href='/a.pdf'>Supply of smart meters for the project area</a></body></html>"))
        self.assertEqual(none["urls"], [])
        self.assertIn("notice not found", none["note"])
        self.assertIn("search the issuer's site by hand", none["note"])
        down = RR.issuer_route(L, sites=[self.SITE], getter=lambda u, t: (_ for _ in ()).throw(TimeoutError()))
        self.assertIn("TimeoutError", down["note"])
        self.assertEqual(RR.issuer_route(dict(L, title="Printing of leaflets", description="Printing of leaflets", authority="Municipal body"), sites=[self.SITE])["urls"], [])      # not a known issuer: no route

    def test_R10_4_a_wrong_date_or_few_shared_words_is_not_a_match(self):
        title = "Conducting Skill Development Training Programmes (SDTP) for 300 STT candidates and 2000 RPL candidates under REC Foundation CSR"
        line = "Skill Development Training Programmes SDTP 300 STT candidates 2000 RPL candidates REC Foundation CSR [https://x/a.pdf] 11.12.2026"
        self.assertEqual(RR.find_notice_link(line, title, "2026-12-10"), "")                 # another day's date: another cycle's notice
        undated = "Skill Development Training Programmes SDTP 300 STT candidates 2000 RPL candidates REC Foundation CSR [https://x/a.pdf]"
        self.assertEqual(RR.find_notice_link(undated, title, "2026-12-10"), "https://x/a.pdf")     # no date on the line but 8+ shared words
        self.assertEqual(RR.find_notice_link("Skill Development [https://x/b.pdf] 10.12.2026", title, "2026-12-10"), "")

    def test_R10_4_nic_eproc_lead_says_portal_down_and_tries_the_aggregator_copy(self):
        L = agg_lead(5, source="Uttarakhand eProc", url="https://uktenders.gov.in/nicgep/app?page=FrontEndTendersByOrganisation&service=page", urls=["https://uktenders.gov.in/nicgep/app?page=FrontEndTendersByOrganisation&service=page"],
                     state_hint="Uttarakhand", location="")
        src = RT.sources(L, dict(leads={"k": L}), TODAY, getters=dict(fetch_detail=lambda c: dict(doc_urls=[]), sites=[]))
        self.assertTrue(any("under maintenance; read when it is back" in n for n in src["notes"]))


def page_to_html(text):
    import re as _re
    return "<html><body>" + _re.sub(r"(.+?) \[(https?://[^\]]+)\]", r"<p><a href='\2'>\1</a></p>", text) + "</body></html>"


class TehriVsGarhwal(unittest.TestCase):
    GARHWAL = dict(kind="aggregator", id="58636405", source="TenderDetail", state_hint="Uttarakhand", closing="2026-12-04", not_ches_work="catering / tent / event logistics", prio="B",
                   title="E-Tender For Providing 5-Day Training To 200 Beneficiaries In Each Development Block Of The District, Arrangement Of Food Tent And Stage.",
                   description="E-Tender For Providing 5-Day Training To 200 Beneficiaries In Each Development Block Of The District, Arrangement Of Food Tent And Stage.")
    TEHRI = dict(kind="aggregator", id="Uttarakhand eProc:2026_AGRI_102679_1", source="Uttarakhand eProc", state_hint="", closing="2026-12-04", prio="B",
                 title="CM SAMRIDHI 5 Days Training Program in 9 blocks of tehri", description="CM SAMRIDHI 5 Days Training Program in 9 blocks of tehri")

    def test_R10_5_a_similar_title_alone_never_merges_them(self):
        self.assertIsNone(rules.find_duplicate(self.TEHRI, {"g": self.GARHWAL}))

    def test_R10_5_evidence_is_food_tent_stage_or_the_horticulture_office(self):
        self.assertTrue(RR.same_bid_evidence("Tender for supply and arrangement of food, tent and stage for the 5 day training"))
        self.assertTrue(RR.same_bid_evidence("Office of the District Horticulture Officer, Tehri Garhwal"))
        self.assertFalse(RR.same_bid_evidence("Training of 200 beneficiaries in self employment by a registered training agency"))
        self.assertFalse(RR.same_bid_evidence("The training will include a meal for participants"))

    def test_R10_5_with_evidence_in_the_read_notice_the_tehri_lead_takes_the_garhwal_verdict_without_it_stays_apart(self):
        st = dict(leads={"g": dict(self.GARHWAL), "t": dict(self.TEHRI)})
        text = ("Tender for supply and arrangement of food, tent and stage for the CM SAMRIDHI 5 day training programme in 9 blocks of Tehri. " * 3)
        rec = dict(self.TEHRI)
        RT.link_same_bid(st, "t", rec, text)
        self.assertTrue(rec["not_ches_work"].startswith("catering / tent / event logistics (same bid as the tracked lead"))
        self.assertEqual(rec["same_bid_as"], "g")
        apart = dict(self.TEHRI)
        RT.link_same_bid(st, "t", apart, "Training of 200 beneficiaries in self employment. Registered societies may apply with three years of experience in training. " * 3)
        self.assertNotIn("not_ches_work", apart)
        other_day = dict(self.TEHRI, closing="2026-12-06")
        RT.link_same_bid(st, "t", other_day, text)
        self.assertNotIn("not_ches_work", other_day)                                       # same words but another closing date: not the same bid

    def test_R10_5_a_read_tehri_notice_that_names_food_tent_stage_is_not_ches_work_by_the_catering_rule_itself(self):
        text = "e-Tender for supply/arrangement of food, tent and stage for the CM SAMRIDHI 5 day training programme in 9 blocks of Tehri Garhwal. Bidders: catering agencies. " * 2
        L = dict(self.TEHRI, notice_text=text)
        self.assertEqual(rules.not_ches_work(L)[:8] if rules.not_ches_work(L) else "", "catering")


# ================================================================================================================ item 6
class NoDiscovery(unittest.TestCase):
    def test_R10_6_the_flag_exists_and_scheduled_runs_are_unchanged(self):
        import argparse
        from tradar import run as runmod
        src = open(runmod.__file__, encoding="utf-8").read()
        self.assertIn('"--no-discovery"', src)
        self.assertIn('getattr(args, "no_discovery", False)', src)
        # a Namespace without the attribute (the scheduler's own call) still runs discovery
        self.assertFalse(getattr(argparse.Namespace(), "no_discovery", False))

    def test_R10_6_brave_waits_five_minutes_between_queries(self):
        import json
        d = json.load(open(os.path.join(C.ROOT, "config", "discovery_vocab.json"), encoding="utf-8"))
        lo, hi = d["settings"]["gap_seconds"]["brave_browser"]
        self.assertGreaterEqual(lo, 300)
        self.assertLessEqual(hi, 360)


class MixedPdfAndReaderVersion(unittest.TestCase):
    def test_R10_1_blank_pages_found_from_the_form_feeds_only_for_a_mixed_scan(self):
        text_page = "Annexure E list of districts and number of candidates to be trained under the scheme " * 3
        mixed = "\f".join([" ", " ", text_page, text_page, " ", text_page]) + "\f"                         # 3 of 6 pages have no text layer
        self.assertEqual(ND.blank_pages(mixed), [1, 2, 5])
        normal = "\f".join([text_page] * 8) + "\f"
        self.assertEqual(ND.blank_pages(normal), [])
        one_picture = "\f".join([text_page] * 9 + [" "]) + "\f"                                           # 1 of 10: a picture page, not a mixed scan
        self.assertEqual(ND.blank_pages(one_picture), [])

    def test_R10_1_a_mixed_pdf_gets_its_text_less_pages_ocr_read(self):
        body = "Eligibility: the bidder shall be a registered society with three years of experience in skill training of construction workers in the state of Punjab. " * 4
        text_page = "Annexure E list of districts and the number of candidates to be trained " * 4
        layer = "\f".join([" ", text_page, " ", text_page]) + "\f"
        calls = []

        def fake_run(cmd, timeout):
            calls.append(cmd[0])
            if cmd[0] == "pdftotext":
                return layer
            if cmd[0] == "pdftoppm":
                open(cmd[-1] + ".png", "wb").write(b"png")
                return ""
            return body                                                                                  # the OCR helper
        with mock.patch.object(ND, "_run", fake_run), mock.patch.object(ND, "OCR_BIN", __file__):
            t, how = ND._pdf_text("x.pdf", tempfile.mkdtemp())
        self.assertIn("pdftotext + ocr of 2 scanned pages", how)
        self.assertIn("registered society", t)
        self.assertIn("Annexure E", t)
        self.assertEqual(calls.count("pdftoppm"), 2)                                                     # only the 2 text-less pages were rendered

    def test_R10_1_garbled_ocr_on_a_mixed_pdf_keeps_it_readable_and_counts_one_unread_scan(self):
        text_page = "Annexure E list of districts and the number of candidates to be trained " * 6
        layer = "\f".join([" ", text_page, " ", text_page]) + "\f"
        junk = "lwpuk izkIr djus gsrq vkosnu vkeaf=r fd;s tkrs gSa fu;e mi;qDr izdkj ls ;g fufonk " * 5

        def fake_run(cmd, timeout):
            if cmd[0] == "pdftotext":
                return layer
            if cmd[0] == "pdftoppm":
                open(cmd[-1] + ".png", "wb").write(b"png")
                return ""
            return junk
        with mock.patch.object(ND, "_run", fake_run), mock.patch.object(ND, "OCR_BIN", __file__):
            r = ND.read_notice(["u/n.pdf"], None, getter=getter_for({"u/n.pdf": b"%PDF-1.4 x"}))
        self.assertIn("ocr garbled part", r["how"])
        self.assertNotIn("GARBLED", r["how"])
        self.assertEqual(r["scans_unread"], 1)
        self.assertIn("Annexure E", r["full"])

    def test_R10_1_blank_illustration_pages_that_ocr_reads_as_nothing_change_nothing(self):
        text_page = "Annexure E list of districts and the number of candidates to be trained " * 6
        layer = "\f".join([" ", text_page, " ", text_page]) + "\f"

        def fake_run(cmd, timeout):
            if cmd[0] == "pdftotext":
                return layer
            if cmd[0] == "pdftoppm":
                open(cmd[-1] + ".png", "wb").write(b"png")
            return ""
        with mock.patch.object(ND, "_run", fake_run), mock.patch.object(ND, "OCR_BIN", __file__):
            t, how = ND._pdf_text("x.pdf", tempfile.mkdtemp())
        self.assertEqual(how, "pdftotext")

    def test_R10_2_a_lead_read_by_an_older_reader_is_read_once_more_in_apply_or_check(self):
        el = dict(status="UNKNOWN", reasons=[], gaps=[], quotes=[], criteria=[], notes=[])
        old = agg_lead(1, notice_how="html page + pdftotext", notice_error="", elig=el, eligibility="UNKNOWN")
        new = agg_lead(2, notice_how="pdftotext", notice_error="", elig=el, eligibility="UNKNOWN", notice_reader=ND.READER_VERSION)
        st = dict(leads={"a": old, "b": new})
        cands, _ = RT.candidates(st, TODAY)
        self.assertEqual([L["id"] for L in cands], ["id1"])
        rows, s = RT.run(st, TODAY, sources_fn=lambda L, st_, t, getters=None: dict(urls=["u"], page_url="", route="own aggregator page", notes=[]), reader=lambda u, p, l: good_read())
        self.assertEqual(st["leads"]["a"]["notice_reader"], ND.READER_VERSION)
        self.assertEqual(st["leads"]["a"]["read_retry"]["reader"], ND.READER_VERSION)
        rows2, s2 = RT.run(st, TODAY, sources_fn=lambda L, st_, t, getters=None: 1 / 0, reader=lambda u, p, l: 1 / 0)
        self.assertEqual(s2["tried"], 0)                                                                 # now current: not read again the same day

    def test_R10_2_a_failed_second_read_of_a_readable_lead_never_replaces_its_good_notice_with_an_error(self):
        el = dict(status="PASS", reasons=[], gaps=[], quotes=[], criteria=[], notes=[])
        old = agg_lead(1, notice_how="html page + pdftotext", notice_error="", notice_text="GOOD", elig=el, eligibility="PASS")
        st = dict(leads={"a": old})
        RT.run(st, TODAY, sources_fn=lambda L, st_, t, getters=None: dict(urls=["u"], page_url="", route="x", notes=[]), reader=lambda u, p, l: dict(text="", full="", how="", error="page http 503", path=""))
        L = st["leads"]["a"]
        self.assertEqual((L["notice_how"], L["notice_text"], L["notice_error"]), ("html page + pdftotext", "GOOD", ""))
        self.assertNotIn("read_note", L)
        self.assertEqual(L["read_retry"]["result"], "failed")


class PanelOnlyWithoutTheWordOnly(unittest.TestCase):
    RPL = ("Punjab Skill Development Mission (PSDM) proposes to engage agency(ies) out of its empaneled training partners in the State of Punjab for carrying out Recognition of Prior Learning (RPL) "
           "for construction workers of Punjab as mentioned in scope of work at Annexure-A. The application shall be submitted on the e-procurement portal only. Tender fee Rs 1000.")

    def test_R10_1_the_real_rpl_punjab_sentence_is_a_panel_limit_not_a_pass(self):
        from tradar import eligibility
        el = eligibility.evaluate(self.RPL, title="RPL training to construction workers Punjab")
        self.assertNotEqual(el["status"], "PASS")
        self.assertTrue(any("own empanelled partners" in str(x) for x in el["empanelment_required"]))
        self.assertTrue(any(c["kind"] == "empanelment" and c["met"] is False for c in el["criteria"]))

    def test_R10_1_an_open_call_that_merely_mentions_empanelled_partners_elsewhere_is_unchanged(self):
        from tradar import eligibility
        el = eligibility.evaluate("The agency shall run awareness camps in schools of the district. Registered societies with three years of experience may apply. "
                                  "Training will be delivered with the help of the department's empanelled trainers.", title="Awareness camps")
        self.assertEqual(el["empanelment_required"], [])
