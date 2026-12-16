"""Round 8 (2 Dec 2026): SPPP notices, duplicates and junk, reader report v3, discovery order, word mining. Real titles from the 2 Dec live run."""
import datetime as dt
import json
import os
import tempfile
import unittest

from tradar import rules

TODAY = dt.date(2026, 12, 2)


def lead(title, what=None, source="TenderDetail", authority="Directorate Of Local Bodies", closing="2026-12-07", **k):
    return dict(title=title, what=what or title, description=title, source=source, authority=authority, closing=closing, id=k.pop("id", source + title[:12]), **k)


class Dedupe(unittest.TestCase):
    def test_R8_2_telhan_and_tilhan_are_one_bid(self):
        a = lead("TELHAN AATM NIRBHRTA 3 DAYS TRAINING camp", "Three-day Telhan Aatm Nirbharta training camp for Commissioner Agriculture Department in Rajasthan", "Rajasthan SPPP", "Commissioner Agriculture Department", "2026-12-10")
        b = lead("TILHAN AATM NIRBHRTA 3 DAYS TRAINING camp", "Three-day Tilhan Aatm Nirbharta training camp for Commissioner Agriculture Department in Rajasthan", "Rajasthan SPPP", "Commissioner Agriculture Department", "2026-12-10")
        self.assertTrue(rules.same_bid_variants(a, b)[0])

    def test_R8_2_nagaur_waste_tender_merges_across_sites_and_the_two_lots_stay_apart(self):
        td_01_20 = lead("...Based Door-To-Door Domestic Waste Collection, Separation And Transportation Of Collected Domestic Waste To Mrf Center, User Fee Collection And Organizing Iec Activities In Ward No. 01 To 20 Of Didwana Municipal Council Area (Duration Of Work 01 Year/",
                        "IoT-based door-to-door domestic waste collection, separation, transport to MRF center, user fee collection and IEC activities in Wards 01-20, Didwana Municipal Council")
        sp_01_20 = lead("डीडवाना नगर परिषद् क्षेत्र के वार्ड संख्या 01 से 20 में IoT आधारित डोर-टू-डोर घरेलू अपशिष्ट संग्रहण",
                        "IoT-based door-to-door domestic waste collection, segregation, transport to MRF center, user fee collection and IEC activities in Wards 01-20, Didwana Municipal Council",
                        "Rajasthan SPPP", "Directorate Local Bodies")
        ba_21_40 = lead("Directorate Of Local Bodies - Rajasthan Tender | Work including IOT based door-to-door domestic waste collection, segregation and transportation of collected domestic waste to MRF centre, collection of user fee and organizing IEC activities in Ward No. 21 to 40 of Didwana Municipal Council area",
                        "IoT-based door-to-door domestic waste collection, segregation, transport to MRF centre, user fee collection, and IEC in Didwana, Rajasthan", "BidAssist")
        sp_21_40 = lead("डीडवाना नगर परिषद् क्षेत्र के वार्ड संख्या 21 से 40 में IoT आधारित डोर-टू-डोर घरेलू अपशिष्ट संग्रहण",
                        "IoT-based door-to-door waste collection, segregation, transport to MRF, user fee collection and IEC in Didwana Municipal Council wards 21-40, Rajasthan", "Rajasthan SPPP", "Directorate Local Bodies")
        self.assertTrue(rules.same_bid_variants(td_01_20, sp_01_20)[0])
        self.assertTrue(rules.same_bid_variants(ba_21_40, sp_21_40)[0])
        sp_01_20_wards = dict(sp_01_20, what="IoT-based door-to-door waste collection in Wards 01-20, Didwana")
        self.assertFalse(rules.same_bid_variants(sp_01_20_wards, sp_21_40)[0])           # the two lots are two different bids

    def test_R8_2_integrated_msw_merges_across_eproc_and_sppp_but_clusters_stay_apart(self):
        ep = lead("Selection of Agency for Integrated MSW Mangement system including Door to Door collection transportation bin management iec activities under Cluster 3", source="Rajasthan eProc", authority="DLB")
        sp = lead("Integrated Municipal Solid Waste Management System including Door to Door Collection, Transportation, Bin Management, IEC Activities, User Charge Collection and Establishment of Processing Plant and its OandM for 7 Years in 7 ULBs of Cluster-3",
                  source="Rajasthan SPPP", authority="Directorate Local Bodies")
        c1 = dict(sp, title=sp["title"].replace("Cluster-3", "Cluster-1"), what=sp["what"].replace("Cluster-3", "Cluster-1"))
        self.assertTrue(rules.same_bid_variants(ep, sp)[0])
        self.assertFalse(rules.same_bid_variants(ep, c1)[0])

    def test_R8_2_different_services_of_one_issuer_never_merge(self):
        a = lead("Sports Nutrition training for school children in Jaipur", authority="Health Department", source="SPPP")
        b = lead("Physiotherapy training for school children in Jaipur", authority="Health Department", source="TenderDetail")
        self.assertFalse(rules.same_bid_variants(a, b)[0])
        self.assertFalse(rules.same_bid_variants(lead("HIV awareness camp in Delhi blocks", authority="SACS"), lead("TB awareness camp in Delhi blocks", authority="SACS"))[0])

    def test_R8_2_different_closing_dates_never_merge_but_a_missing_one_may(self):
        a = lead("Three-day Telhan Aatm Nirbharta training camp Commissioner Agriculture", authority="Commissioner Agriculture", closing="2026-12-10")
        b = dict(a, closing="2026-12-11", source="X")
        self.assertFalse(rules.same_bid_variants(a, b)[0])
        self.assertTrue(rules.same_bid_variants(a, dict(a, closing="", source="X"))[0])

    def test_R8_2_find_duplicate_uses_it(self):
        a = lead("TELHAN AATM NIRBHRTA 3 DAYS TRAINING camp", "Three-day Telhan Aatm Nirbharta training camp for Commissioner Agriculture Department in Rajasthan", "Rajasthan SPPP", "Commissioner Agriculture Department", "2026-12-10")
        b = dict(a, title="TILHAN AATM NIRBHRTA 3 DAYS TRAINING camp", what=a["what"].replace("Telhan", "Tilhan"), id="other")
        self.assertEqual(rules.find_duplicate(b, {"k": a}), "k")

    def test_R8_2_word_variants_need_five_letters_and_never_fold_numbers(self):
        self.assertTrue(rules.word_variants("telhan", "tilhan"))
        self.assertTrue(rules.word_variants("mangement", "management"))
        self.assertFalse(rules.word_variants("lot1", "lot2"))
        self.assertFalse(rules.word_variants("hiv", "hib"))


class JunkRound8(unittest.TestCase):
    def test_R8_2_waste_education_tour_manpower_science_lab_are_not_ches_work(self):
        self.assertEqual(rules.not_ches_work(lead("Integrated Municipal Solid Waste Management System including Door to Door Collection, Transportation, Bin Management, IEC Activities")), "municipal solid waste / waste collection")
        self.assertEqual(rules.not_ches_work(lead("डीडवाना नगर परिषद् क्षेत्र के वार्ड संख्या 01 से 20 में IoT आधारित डोर-टू-डोर घरेलू अपशिष्ट संग्रहण, पृथक्करण")), "municipal solid waste / waste collection")
        self.assertEqual(rules.not_ches_work(lead("EDUCATION TOUR MISC SERVICES", "Miscellaneous services for an education tour for Rajasthan Council of School Education")), "education tour logistics")
        self.assertEqual(rules.not_ches_work(lead("Tender For Empanelment Of Manpower Outsourcing Agencies And Consulting Agencies For Various Projects Relating To Capacity Building , Studies")), "manpower outsourcing empanelment")
        self.assertEqual(rules.not_ches_work(lead("RFP - Setting up Mini Science Labs (Mera STEM Kendra) in 50 Government Schools of Barmer, Rajasthan")), "science lab / equipment set-up")

    def test_R8_2_pgids_board_title_is_goods_because_its_notice_opens_supply_of_dental_equipment(self):
        L = lead("short tem E-tender Notice no. PGIDS/A-IV/2026/10623", notice_text="POST GRADUATE INSTITUTE OF DENTAL SCIENCES, ROHTAK Ref. NO.PGIDS/A-IV/2026/10623 E-Tender for supply of Dental Equipments :- Fully Adjustable Articulator & 3D Printer")
        self.assertEqual(rules.not_ches_work(L), "goods supply / hiring")
        self.assertEqual(rules.not_ches_work(lead("short tem E-tender Notice no. X")), "")                    # nothing read, nothing to judge on

    def test_R8_2_sanitation_awareness_under_swm_mission_stays_in(self):
        self.assertEqual(rules.not_ches_work(lead("Tender for All Sanitation Related Awareness And Iec Activities Under The Solid Waste Management Mission")), "")

    def test_R8_2_farmer_and_dairy_training_is_c_not_b(self):
        for t, w in (("TELHAN AATM NIRBHRTA 3 DAYS TRAINING camp", "Three-day Telhan Aatm Nirbharta training camp for Commissioner Agriculture Department"),
                     ("Selection of training Agency for Conducting NPDD- training Programs", "Selection of a training agency for NPDD dairy training programs for Rajasthan Cooperative Dairy Federation")):
            self.assertTrue(rules.farm_dairy_theme(lead(t, w)), t)
        self.assertFalse(rules.farm_dairy_theme(lead("Health camp for women farmers in Haryana", "Health camp for women farmers")))
        self.assertFalse(rules.farm_dairy_theme(lead("Health screening camps", "Health screening camps in schools", authority="Commissioner Agriculture Department")))
        L = dict(lead("TELHAN AATM NIRBHRTA 3 DAYS TRAINING camp", "Three-day Telhan Aatm Nirbharta training camp"), kind="aggregator", tier=1, g_type="service_rfp_eoi", g_fit=1, notice_text="x")
        critic = dict(ches_can_apply="yes", work_kind="training", ngo_eligibility="allowed", main_purpose="social", strongest_objection="", confidence="high", verdict_reason="ok", what_it_is="camp")
        rec = rules.grade(L, critic, TODAY)
        self.assertEqual(rec["prio"], "C")
        self.assertTrue(any("farmer / agriculture / dairy" in r for r in rec["risks"]))


class SpppNotices(unittest.TestCase):
    PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    DETAIL = ("Procuring Entity Name:\tMr. Executive Officer\nNIB Code\tDLB2627B0084\nBid Type\tWorks \nBid Amount\t12936000.00 \nBid Submission End Date\t07/12/2026  \n"
              "Office Address:\tMunicipal Council Didwana")

    def test_R8_1_fetch_docs_saves_detail_and_pdfs_per_ubn_and_skips_a_bid_already_saved(self):
        import base64
        from tradar import fetch_sppp as SP
        d = tempfile.mkdtemp()
        calls = []

        def fake(ubns):
            calls.append(list(ubns))
            return {u: dict(text=self.DETAIL, pdfs=[["NIB", base64.b64encode(self.PDF).decode()], ["Bid", base64.b64encode(b"not a pdf").decode()]], captcha=False, error="") for u in ubns}
        got = SP.fetch_docs(["DLB2627WSOB25297"], root=d, runner=fake)
        m = got["DLB2627WSOB25297"]
        self.assertEqual(sorted(os.path.basename(f) for f in m["files"]), ["detail.txt", "doc1.pdf"])           # a non-PDF payload is never saved as a PDF
        SP.fetch_docs(["DLB2627WSOB25297"], root=d, runner=fake)
        self.assertEqual(len(calls), 1)                                                                          # already saved: no second browser trip

    def test_R8_1_detail_fields_reads_entity_nib_amount_and_dates(self):
        from tradar import fetch_sppp as SP
        f = SP.detail_fields(self.DETAIL)
        self.assertEqual(f["entity"], "Mr. Executive Officer")
        self.assertEqual(f["nib"], "DLB2627B0084")
        self.assertEqual(f["closes"], "07/12/2026")

    def test_R8_1_a_captcha_on_the_detail_page_is_recorded_not_solved(self):
        from tradar import fetch_sppp as SP
        d = tempfile.mkdtemp()
        got = SP.fetch_docs(["X1"], root=d, runner=lambda u: {"X1": dict(text="Enter the code shown in the image", pdfs=[], captcha=True, error="")})
        self.assertTrue(got["X1"]["captcha"])
        self.assertFalse([f for f in got["X1"]["files"] if f.endswith(".pdf")])

    def test_R8_1_local_documents_are_only_read_from_the_sppp_docs_folder(self):
        from tradar import notice_doc as ND
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, "o.bin")
            with self.assertRaises(ValueError):
                ND._download("sppp-local:/etc/hosts", out)
            with self.assertRaises(ValueError):
                ND._download("sppp-local:../../etc/passwd", out)

    def test_R8_1_detail_text_and_pdf_become_one_notice(self):
        from tradar import config as C, fetch_sppp as SP, notice_doc as ND, run
        import shutil
        ubn = "ZZTEST2627WSOB00001"
        root = os.path.join(C.DATA, "sppp_docs")
        try:
            SP.save_docs(ubn, dict(text=self.DETAIL + "\nBid Title\tHealth awareness camps in Didwana blocks " * 3, pdfs=[], captcha=False), root)
            d = run.sppp_detail(dict(tender_id=ubn))
            self.assertTrue(d["doc_urls"] and all(u.startswith("sppp-local:") for u in d["doc_urls"]))
            r = ND.read_notice(d["doc_urls"], lead_id="t_sppp")
            self.assertIn("sppp bid detail page", r["how"])
            self.assertIn("Didwana", r["full"])
        finally:
            shutil.rmtree(SP.doc_dir(ubn, root), ignore_errors=True)
            try:
                os.remove(os.path.join(ND.DOCS_DIR, "t_sppp.txt"))
            except OSError:
                pass

    def test_R8_1_no_saved_files_means_no_detail(self):
        from tradar import run
        self.assertIsNone(run.sppp_detail(dict(tender_id="NEVERSAVED123")))


class ReaderV3Round8(unittest.TestCase):
    def ctx(self, leads):
        return dict(date=TODAY, now=dt.datetime(2026, 12, 2, 8, 0), open_leads=leads, A=[], B=[], C=[], shoot=[], get_on_list=[], problems=[], summary=[], eproc_note="", company_stats={}, discovery={}, schemes={}, company_changes=[], closing=[])

    def ld(self, what, days, read=True, **k):
        d = dict(what=what, title=what, prio="B", closing=(TODAY + dt.timedelta(days=days)).isoformat(), location="Lucknow → Lucknow, Uttar Pradesh", authority="State Mission", url="http://x/" + what[:6], fit="fits", elig={})
        if read:
            d.update(notice_how="pdftotext", elig=dict(status="PASS"))
        d.update(k)
        return d

    def test_R8_3_apply_needs_a_read_notice_and_checked_eligibility_unread_goes_to_check_first(self):
        from tradar import report_v3 as V
        s = V.sections(self.ctx([self.ld("Health screening camps in schools of Delhi NCR districts", 3), self.ld("Awareness campaign on anaemia in Jaipur blocks", 4, read=False),
                                 self.ld("Adolescent counselling sessions in Noida schools", 5, read=True, notice_how="ocr GARBLED (junk)", elig=dict(status="not_evaluated")),
                                 self.ld("Skill training of rural women in Alwar blocks", 6, read=True, elig=dict(status="not_evaluated"))]))
        self.assertEqual([r["what"][:6] for r in s["apply"]], ["Health"])
        self.assertEqual(sorted(r["what"][:6] for r in s["check"]), ["Adoles", "Awaren", "Skill "])

    def test_R8_3_whatsapp_has_the_check_section_between_apply_and_closing_today(self):
        from tradar import report_v3 as V
        t = V.short_text(self.ctx([self.ld("Health screening camps in schools of Delhi NCR districts", 3), self.ld("Awareness campaign on anaemia in Jaipur blocks", 4, read=False)]))
        self.assertLess(t.index("*Apply this week (1)*"), t.index("*Check the notice first (1)*"))
        self.assertLess(t.index("*Check the notice first (1)*"), t.index("*Closing today"))
        self.assertIn("2. " if False else "1. Awareness campaign", t)

    def test_R8_3_also_table_and_cards_follow_the_not_ches_filter(self):
        from tradar import report_v3 as V
        leads = [self.ld("Integrated Municipal Solid Waste Management System including Door to Door Collection", 3), self.ld("Education tour misc services", 4),
                 self.ld("Health screening camps in schools of Delhi NCR districts", 5), self.ld("Rejuvenation of ten ponds in the city", 6)]
        s = V.sections(self.ctx(leads))
        self.assertEqual([r["what"][:6] for r in s["apply"]], ["Health"])
        self.assertNotIn("Solid Waste", V.pdf_html(self.ctx(leads)))

    def test_R8_3_plain_titles_pass_the_fact_check_or_fall_back(self):
        from tradar import report_v3 as V
        L1 = self.ld("Organizing Information, Education And Communication (Iec) And Publicity Activities Under The Swachh Bharat Mission (Gramin) Phase-Ii In Uttar Pradesh", 3)
        L2 = self.ld("Providing Recognition of Prior Learning (RPL) skill training to construction workers across Punjab.", 3)
        L2["location"] = "Chandigarh → Punjab"
        k1, k2 = V.rules.lead_key(L1), V.rules.lead_key(L2)

        def call(prompt, kind, log=print, level=None):
            self.assertEqual(level, "low")
            ids = [ln.split("|")[0].replace("id:", "").strip() for ln in prompt.splitlines() if ln.startswith("id:")]
            return [dict(id=ids[0], title="IEC campaign, SBM-G, Lucknow"), dict(id=ids[1], title="Skill training, 500 workers, Punjab")]      # the second invents '500'
        got = V.plain_titles([L1, L2], call=call)
        self.assertEqual(got[k1], "IEC campaign, SBM-G, Lucknow")
        self.assertNotIn(k2, got)                                                                                # an invented number is refused: plain-code title is used
        self.assertTrue(V.short_title(L2).startswith("Providing Recognition"))
        t = V.short_text(dict(self.ctx([L1]), short_titles=got))
        self.assertIn("1. IEC campaign, SBM-G, Lucknow · Lucknow, Uttar Pradesh", t)

    def test_R8_3_a_failing_model_call_gives_plain_code_titles_never_an_error(self):
        from tradar import report_v3 as V
        def boom(*a, **k):
            raise RuntimeError("quota")
        self.assertEqual(V.plain_titles([self.ld("Health screening camps in schools of Delhi NCR districts", 3)], call=boom), {})
        self.assertEqual(V.plain_titles([self.ld("x", 3)], call=None), {})

    def test_R8_3_title_fact_check_rejects_cut_titles_and_new_capitalised_words(self):
        from tradar import report_v3 as V
        src = "IEC activities under Swachh Bharat Mission in Lucknow"
        self.assertTrue(V.title_ok("IEC campaign, SBM-G, Lucknow", src + " SBM-G"))
        self.assertFalse(V.title_ok("IEC campaign, Lucknow…", src))
        self.assertFalse(V.title_ok("IEC campaign, Varanasi", src))
        self.assertFalse(V.title_ok("IEC campaign (Lucknow", src))

    def test_R8_3_fallback_title_ends_at_a_clause_not_mid_sentence(self):
        from tradar import report_v3 as V
        t = V.short_title(dict(what="Organizing IEC and publicity or awareness activities under Swachh Bharat Mission (Gramin) Phase-II in Uttar Pradesh"))
        self.assertEqual(t, "Organizing IEC and publicity or awareness activities")

    def test_R8_3_footer_keeps_the_all_india_portal_line(self):
        from tradar import report_v3 as V
        x = dict(self.ctx([]), eproc_note="E-proc: NIC portals under maintenance (all India, since 2 Dec), will read when back")
        self.assertIn("govt e-proc portals down across India (not our fault)", V.pdf_html(x))
        self.assertIn("govt e-proc portals down across India (not our fault)", V.short_text(x))

    def test_R8_3_sppp_card_says_how_to_open_the_bid(self):
        from tradar import report_v3 as V
        h = V.card(self.ld("Health screening camps in schools of Delhi NCR districts", 3, ubn="AGR2627GSOB00562", open_how="Bid detail and NIB read from SPPP. To open it on the portal: Latest Active Bid, search UBN AGR2627GSOB00562"), TODAY)
        self.assertIn("search UBN AGR2627GSOB00562", h)


class VocabMineRound8(unittest.TestCase):
    def test_R8_5_one_notice_posted_in_seven_variants_counts_once(self):
        from tradar import vocab_mine as VM
        base = "Tender for empanelment of private hospital nursing home polyclinic clinics practitioners companies firms institutions involved in emergency medical care"
        items = [dict(text=base[: 150 - i * 3] + " variant", title=base[: 150 - i * 3], issuer="Health Department") for i in range(7)]
        items += [dict(text="eye screening camps notice number %d for schools" % i, title="eye screening camps notice %d" % i, issuer="Dept %d" % i) for i in range(5)]
        r = VM.mine(items, graded_texts=["eye screening camps for schools"])
        self.assertEqual(r["items"], 6)                                                   # the seven copies are one notice; the five camps stay five
        got = {x["phrase"] for x in r["passed"]}
        self.assertNotIn("emergency medical", got)
        self.assertIn("eye screening camps", got)

    def test_R8_5_different_issuers_with_similar_titles_are_not_merged(self):
        from tradar import vocab_mine as VM
        a = dict(text="health screening camps in schools of Jaipur", title="health screening camps in schools of Jaipur", issuer="Jaipur Municipal Corporation")
        b = dict(text="health screening camps in schools of Jaipur", title="health screening camps in schools of Jaipur", issuer="Education Department")
        self.assertEqual(len(VM.dedupe_items([a, b])), 2)

    def test_R8_5_legacy_font_hindi_is_detected_and_dropped(self):
        from tradar import vocab_mine as VM
        soup = "सामाजिक िाजर्त्व पररर्ोिना अर्वा कार्यक्रम के जडजाइननंग कं पनी अजधजनर्म जवत्तीर् वषय िुरू ऱ ि ि ि ि जनर्म"
        real = "राष्ट्रीय आयुर्वेद संस्थान द्वारा श्रीगंगानगर तहसील क्षेत्र में स्वास्थ्य जांच शिविर का आयोजन किया गया और लोगों को जागरूकता के बारे में बताया गया है"
        self.assertTrue(VM.is_legacy_hindi(soup))
        self.assertFalse(VM.is_legacy_hindi(real))
        self.assertFalse(VM.is_legacy_hindi("स्वास्थ्य शिविर"))                            # too short to judge: kept
        items = [dict(text=soup + " %d" % i, title="t%d" % i) for i in range(8)] + [dict(text=real + " %d" % i, title=f"real notice {i} unique words {i*7}") for i in range(6)]
        r = VM.mine(items, [], hindi=True)
        self.assertEqual(r["legacy_font_dropped"], 8)
        self.assertFalse(any("जडजाइननंग" in x["phrase"] for x in r["passed"] + r["failed_gate"]))

    def test_R8_5_hindi_gate_is_distinct_items_and_two_with_a_service_seed(self):
        from tradar import vocab_mine as VM
        villages = ["सांचौर", "बाड़मेर", "जैसलमेर", "पाली", "नागौर", "सीकर"]
        offices = ["अजमेर", "भरतपुर", "कोटा", "उदयपुर", "अलवर", "टोंक"]
        with_seed = [dict(text=f"स्वास्थ्य जांच शिविर आयोजन {villages[i]} ब्लॉक", title=f"शिविर {villages[i]}", issuer=villages[i]) for i in range(6)]
        no_seed = [dict(text=f"पेंशनर महंगाई भत्ता परिपत्र {offices[i]} वित्त", title=f"परिपत्र {offices[i]}", issuer=offices[i]) for i in range(6)]
        r = VM.mine(with_seed + no_seed, [], hindi=True)
        passed = {x["phrase"] for x in r["passed"]}
        failed = {x["phrase"] for x in r["failed_gate"]}
        self.assertIn("जांच शिविर आयोजन", passed)                                           # the longer phrase replaces its own parts
        self.assertTrue(any("महंगाई" in p for p in failed))
        self.assertFalse(any("महंगाई" in p for p in passed))

    def test_R8_5_english_gate_still_needs_a_graded_notice(self):
        from tradar import vocab_mine as VM
        items = [dict(text="camp number %d for fisheries cooperative societies" % i, title="fisheries cooperative camp %d" % i, issuer="D%d" % i) for i in range(6)]
        self.assertEqual(VM.mine(items, graded_texts=["a health camp"])["passed"], [])

    def test_R8_5_merge_adds_top_phrases_to_the_bank_backs_up_validates_and_replaces_on_rebuild(self):
        from tradar import vocab_mine as VM, config as C
        t = tempfile.mkdtemp()
        path = os.path.join(t, "v.json")
        import shutil
        shutil.copy(os.path.join(C.CONFIG, "discovery_vocab.json"), path)
        res = dict(date="2026-12-02", english=dict(passed=[dict(phrase="community radio", items=9, graded_items=3), dict(phrase="category", items=30, graded_items=2), dict(phrase="evaluation study", items=8, graded_items=2)]),
                   hindi=dict(passed=[dict(phrase="नशा मुक्ति अभियान", items=7, seed_items=4, graded_items=0), dict(phrase="पेंशनर", items=40, seed_items=3, graded_items=0)]))
        a = VM.merge_into_vocab(res, path, backup_dir=os.path.join(t, "bk"))
        v = json.load(open(path, encoding="utf-8"))
        self.assertIn("evaluation study", v["theme"])
        self.assertNotIn("category", v["theme"] + v["opportunity"])                          # generic word: never merged
        self.assertIn("नशा मुक्ति अभियान", v["hindi"]["theme"])
        self.assertNotIn("पेंशनर", v["hindi"]["theme"])
        self.assertTrue(os.path.exists(os.path.join(t, "bk", "discovery_vocab.before-mined-2026-12-02.json")))
        self.assertEqual(a["counts"]["evaluation study"], dict(items=8, graded=2))
        res2 = dict(res, date="2027-01-02", english=dict(passed=[dict(phrase="nutrition counselling", items=9, graded_items=3)]), hindi=dict(passed=[]))
        VM.merge_into_vocab(res2, path)
        v2 = json.load(open(path, encoding="utf-8"))
        self.assertNotIn("evaluation study", v2["theme"])                                    # the old mined phrases are replaced, hand-written ones stay
        self.assertIn("nutrition counselling", v2["theme"])
        self.assertIn("health camp", v2["theme"])
        self.assertTrue(v2["settings"]["use_mined_vocab"])


if __name__ == "__main__":
    unittest.main()


class DiscoveryRelevanceRound8(unittest.TestCase):
    def test_R8_4_npo_and_selection_titles_pass_but_phone_dialers_still_fail(self):
        import json as _j
        from tradar import discovery as D
        v = _j.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "discovery_vocab.json"), encoding="utf-8"))
        ok = lambda t, u="https://x.org/a": D.code_triage(dict(url=u, title=t, snippet=""), v)["keep"]  # noqa: E731
        self.assertTrue(ok("Selection of NPOs/CSOs/IPs for conducting non-invasive anaemia screening across Nand Ghars in select states"))
        self.assertTrue(ok("RFP for Operationalization of Mobile Medical Units (MMUs) in Kendujhar"))
        for junk in ("Free Call Online - Internet Calling from Your Browser", "Phone by Google - Apps on Google Play", "WhatsApp Voice and Video Calling"):
            self.assertFalse(ok(junk, "https://phone.example.com/"))
