"""Create the private Google Doc for Raghav Bhaiya: should the tender radar also watch goods, manpower-supply and placement-linked skilling tenders.
House rules (memory feedback_raghav_review_docs): full context from zero, 'Raghav Bhaiya', three decisions at the top, plain English, no profanity, private until the operator shares.
Usage: python -m tradar.raghav_doc"""
import re

from . import facts
from .handdoc import gws

def facts_bullets(path=None):
    """The 'has / does not have' bullets, from config/ches_facts.json only (G18)."""
    has, lacks = facts.registrations_line(path)
    return ("Has: " + "; ".join(has) + ". CA-certified turnover: " + "; ".join(f"{fy} {v}" for fy, v in facts.turnover_lines(path)) + ".",
            "Does not have: " + ", ".join(lacks) + ",")


TITLE = "Tender radar: should it also watch goods, manpower and skilling tenders? (for Raghav Bhaiya)"
GEM_GOODS = "https://tenders.bhel.com/sites/default/files/gem_bidding_vyasi_poles.pdf"
GEM_MANP = "https://www.aiimsmangalagiri.edu.in/wp-content/uploads/2024/09/GeM-Bidding-2836680.pdf"
DOC = [
    ("title", TITLE),
    ("h2", "30-second summary"),
    ("p", "We now have a program that checks about 70 government and NGO notice sites and two big tender websites every morning, and tells us which tenders Chhavi Health & Educational Society (CHES) could apply for. About 3,000 tenders appear on those websites. Most are not for an NGO, so the program sorts them into kinds of work. Three kinds are currently thrown away without a look: supplying goods, supplying contract staff (manpower), and skill training that is paid only when trainees get jobs (placement-linked skilling). Works (construction) stays out because CHES builds nothing."),
    ("p", "The question for this conversation: should any of these three be added back? This note explains each in plain words, with real documents we read, and what CHES would need."),
    ("h2", "Three decisions"),
    ("p", "DECISION 1. Goods (supplying things such as medicines, yoga mats, first-aid kits, printed posters). Add to the radar, or keep out? Recommendation: keep out for now."),
    ("p", "DECISION 2. Manpower supply (CHES would become a staffing contractor that supplies counsellors, yoga teachers, nurses and helpers to a department). Add, or keep out? Recommendation: keep out."),
    ("p", "DECISION 3. Placement-linked skilling (training where the government pays mostly after trainees are placed in jobs). Add, or keep out? Recommendation: keep out."),
    ("p", "One fact we need either way: does CHES plan to register for GST? Details are at the end."),
    ("h2", "What CHES has and does not have (as on file)"),
    ("b", facts_bullets()[0]),     # 20 Nov: from config/ches_facts.json
    ("b", facts_bullets()[1] + " a training centre, trainers or assessors on payroll, equipment, any past contract for supplying goods, staff or placement-linked training."),
    ("b", "Not on file, so unknown: EPF and ESIC registrations, a contract-labour licence."),
    ("h2", "1. Goods"),
    ("p", "What it means in plain words: a department wants to buy physical things. The winner buys or makes them and delivers them. Examples seen on the tender websites this week: Panchakarma equipment for yoga (Rajasthan Sanskrit University, Rs 5.35 lakh, online tender); child oxygen masks, bandages and injections (a GeM bid from Bathinda, Punjab); sports and gym equipment; hospital furniture and medicines. About 680 open goods tenders matched health or awareness words, most of them hospital medicines and equipment."),
    ("p", "What a goods tender asks of the seller. We read a real GeM goods bid document in full (bid GEM/2021/B/973005, 30 street-light poles, Rs 5.77 lakh, Noida). It is old and not a CHES item, but the conditions are the standard GeM ones:"),
    ("b", "Experience criteria and past performance: the bidder or its manufacturer must have supplied the same or similar item for 80% of the bid quantity in at least one of the last three financial years to a Central or State government body, PSU or listed company, with copies of the contracts."),
    ("b", "Bidder turnover certificate."),
    ("b", "The seller must be the manufacturer (OEM), or hold the manufacturer's authorisation to sell. GeM states: the seller on GeM is either the OEM or a seller authorised by the OEM."),
    ("b", "Exemptions for micro and small enterprises and start-ups for turnover and experience were switched off (\"No\") in this bid; buyers can switch them on or off. The purchase preference and EMD (deposit) exemption for small enterprises apply to manufacturers, not traders."),
    ("b", "GST invoice uploaded for every sale, inspection before dispatch, and certificates (for example a BIS licence) where the item needs one."),
    ("p", "Where CHES stands: no GST, no past supply contracts, not a manufacturer, no dealer authorisation. GeM itself does allow a registered society to become a seller (its official prerequisites list a trust or society), but guides say GST is needed to sell goods, and we could not confirm that on GeM's own pages. There is also a tax question for the CA: supplying goods is trading, and trading income of a charitable society has to be incidental to its objects and kept in separate books (section 11(4A) of the Income-tax Act; tribunals have decided similar cases both ways)."),
    ("p", "Where goods could still work: a small quotation that only asks for registration, PAN and an NGO profile, or goods that are one line inside a service CHES wins (camp consumables, printed IEC material). The radar already allows that second kind. Recommendation: keep pure goods supply out unless CHES decides to take GST and dealer authorisations anyway."),
    ("h2", "2. Manpower supply (explained from scratch)"),
    ("p", "The picture: a hospital needs 100 helpers, data-entry operators and counsellors. It does not want them on its own payroll. So it invites a contractor. The contractor finds the people, puts them on the contractor's payroll, pays their wages on time, deposits their provident fund (PF) and health insurance (ESI), and sends the hospital one bill every month. The hospital's own supervisors tell those people what to do. If someone is absent, the contractor sends a replacement. The contractor is a labour supplier; it does not run a programme and is not judged on results."),
    ("p", "CHES's own work is the opposite: CHES designs and runs a camp, a campaign or a training and is judged on what it delivered."),
    ("p", "A real document, read in full: GeM bid GEM/2021/B/1664231 by AIIMS Mangalagiri for office staff (data-entry operators, office assistants, multi-tasking staff, helpers). It is from 2021 and shown only for how such a tender is built:"),
    ("b", "Value Rs 17.5 crore for 2 years."),
    ("b", "Bidder must show an average annual turnover of Rs 8 crore (800 lakh) and 3 years of experience."),
    ("b", "Past similar work: one order of 80% of the value, or two orders of 50% each, or three orders of 40% each, in the last three years for Government bodies or PSUs; plus 3 projects each supplying 100 staff."),
    ("b", "A registered or branch office in Andhra Pradesh, preferably within 30 km of the hospital. Exemptions for small enterprises and start-ups: \"No\". Performance guarantee of 3% valid for 26 months."),
    ("b", "The price form: minimum daily wage Rs 795 for 26 working days, plus PF Rs 69.23 a day, ESI Rs 25.83 a day, and two small charges of Rs 3.97 a day. That is about Rs 23,350 per person per month before the contractor's own margin and GST (our arithmetic from the bid's numbers)."),
    ("p", "Open examples this week: National Education Society, Dohad (Gujarat), about Rs 95 lakh, includes psychology graduates as counsellors, closes 13 Nov; Ministry of Women and Child Development, Chandigarh, Rs 8.5 crore, closes 12 Nov."),
    ("p", "Where CHES stands: no EPF or ESIC registration on file, no labour licence on file, no GST, no past manpower contracts, and the turnover in most of these bids is many times Rs 63 lakh. Small bids can be less strict. We did not find a standard service-charge rate for such bids. Recommendation: keep out. The one grey area is a small counsellor or yoga-teacher supply bid; CHES hires per project anyway, but it would still need the registrations above."),
    ("h2", "3. Placement-linked skilling"),
    ("p", "Skilling means training people in a trade, for example tailoring, data entry, nursing assistant. Placement-linked means the government pays the training agency mostly after the trainees are certified and have a job. The best-known scheme is DDU-GKY. Its operating manual (which we read) says the placement target is 75% of the training target for each project, and that every instalment of money is released only after placements are verified by sampling. Reports of a 70% minimum in Parliament answers could not be opened, so we use the manual's 75%. PMKVY is different in its older guidelines: placement is an effort, not a fixed percentage. We could not confirm PMKVY's payment instalments from an official page."),
    ("p", "What an agency needs: training centres with approved infrastructure, certified trainers and assessors, employer tie-ups that actually hire, and a sanctioned project from a ministry or state skill mission. CHES has none of these. Its trainings are awareness, first aid and fire safety. Recommendation: keep out."),
    ("h2", "What would change in the radar for each decision"),
    ("b", "Goods added: the daily message would also list goods tenders matching CHES themes (camp consumables, yoga equipment, IEC printing), each marked 'needs GST + dealer authorisation'. Volume is high and mostly irrelevant, so we would limit it to those themes."),
    ("b", "Manpower added: about 44 open bids at any time; almost all need turnover and registrations CHES does not have."),
    ("b", "Skilling added: a handful of calls at a time, and all need a training centre."),
    ("h2", "Questions that need Raghav Bhaiya"),
    ("b", "Does CHES plan to register for GST? Some paid service contracts with departments also ask for a GST number even when they are not goods."),
    ("b", "Does CHES hold an MSME (Udyam) certificate, and EPF or ESIC registrations?"),
    ("b", "For the CA: may CHES supply goods or staff under its objects, and how would the books be kept separately?"),
    ("b", "Has CHES ever done supply, staffing or placement-linked training work with a completion certificate we can show?"),
    ("h2", "Documents read for this note"),
    ("b", "GeM goods bid, street-light poles, GEM/2021/B/973005: " + GEM_GOODS),
    ("b", "GeM manpower bid, AIIMS Mangalagiri, GEM/2021/B/1664231: " + GEM_MANP),
    ("b", "GeM seller prerequisites (society or trust allowed as seller): https://assets-bg.gem.gov.in/resources/pdf/seller-registration-pre-requisites-v1.2.pdf"),
    ("b", "DDU-GKY operating manual (75% placement target, releases against verified placement): https://glpc.gipl.in/downloads/SOP_Part_2.pdf"),
    ("b", "Open examples: Panchakarma yoga equipment https://www.tenderdetail.com/Indian-Tenders/TenderNotice/58255968/7f8244a7b9ac6e9d3116ad413c894446 ; Dohad counsellor manpower https://www.tenderdetail.com/Indian-Tenders/TenderNotice/58225356/e37a580515278e6dc214691f7b105548 ; Chandigarh WCD manpower https://www.tenderdetail.com/Indian-Tenders/TenderNotice/58335246/cd43d3bc9a4d9f67de2b65edc6c912f5"),
]


def build():
    t, styles = "", []
    for kind, text in DOC:
        if kind == "b":
            text = "• " + text
        start = len(t) + 1
        t += text + "\n"
        if kind == "title":
            styles.append((start, start + len(text) + 1, "para", "TITLE"))
        elif kind == "h2":
            styles.append((start, start + len(text) + 1, "para", "HEADING_2"))
        for m in re.finditer(r"https?://[^\s;)]+", text):
            styles.append((start + m.start(), start + m.end(), "link", m.group(0)))
        if kind == "p" and text.startswith("DECISION"):
            styles.append((start, start + text.index(".") , "bold", None))
    return t, styles


def main():
    text, styles = build()
    doc_id = gws(["docs", "documents", "create"], body={"title": TITLE})["documentId"]
    reqs = [{"insertText": {"location": {"index": 1}, "text": text}}]
    for s, e, kind, extra in styles:
        rng = {"startIndex": s, "endIndex": e}
        if kind == "para":
            reqs.append({"updateParagraphStyle": {"range": rng, "paragraphStyle": {"namedStyleType": extra}, "fields": "namedStyleType"}})
        elif kind == "bold":
            reqs.append({"updateTextStyle": {"range": rng, "textStyle": {"bold": True}, "fields": "bold"}})
        else:
            reqs.append({"updateTextStyle": {"range": rng, "textStyle": {"link": {"url": extra}}, "fields": "link"}})
    gws(["docs", "documents", "batchUpdate"], params={"documentId": doc_id}, body={"requests": reqs})
    url = f"https://docs.google.com/document/d/{doc_id}/edit"
    print("doc ready:", url)
    return url


if __name__ == "__main__":
    main()
