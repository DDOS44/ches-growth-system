# Templates

Copy a skeleton, fill it from real data, and never leave a placeholder in a document that leaves the building.
Anything wrapped in <angle brackets> is a slot.

---

## 1. Golden Commercial Table

Six columns, in this order, always. Letter the categories A, B, C. Keep optimised-away rows at ₹0 with the reason.
Generate the numbers with `scripts/tender_budget.py`; never type a subtotal.

| S.No. | Cost Component & Activity | Unit Description & Ground Reality | Scope / Qty | Unit Rate (₹) | Total Value (₹) |
|:---:|:---|:---|:---:|:---:|:---:|
| **A.** | **<CATEGORY NAME, with scale: e.g. VIDEO VANS (500 DAYS ACROSS 21 DISTRICTS)>** | | | | |
| 1. | <role or item> | <who does it, what exactly, how long a day, what is included, where they eat and sleep if it matters> | <qty + unit> | <₹ / unit> | <₹> |
| 2. | <item optimised away> | **₹0:** <why: "driver meals are inside the vendor rate", "handled by the Programme Director"> | <qty + unit> | ₹0 | ₹0 |
| | **SUBTOTAL A** | | | | **<₹>** |
| | **TOTAL DIRECT FIELD OUTLAY** | | | | **<₹>** |
| n. | Institutional administration (<x>%) | <what it covers: bookkeeper, CA certification, legal, statutory filings> | <x>% | Flat | <₹> |
| n+1. | Operational risk and contingency (<y>%) | <what it covers> | <y>% | Flat | <₹> |
| | **TOTAL (EXCLUDING GST)** | | | | **<₹>** |

Amount in words under the total. If the issuer mandates GST, add the GST row and a GRAND TOTAL row.

Two versions, same structure:
- **Raghav version:** full Ground Reality text, ₹0 rows with the reason, an extra "Why this number" note where the rate is judged, then below the table: ground cost, retained surplus (₹ and %), Day-1 cash cushion, the sensitivity table.
- **Client version:** same rows, client-safe wording ("included in vendor rate" not "Raghav said"), no surplus, no margin, no percentage-of-budget claims, no internal cash-flow commentary. Where a QCBS bid wants no itemisation in the open envelope, collapse to the issuer's own lump-sum lines (Bid B sent six lines) and keep the itemised table for the Raghav dossier.

Never in a client table: the words profit, margin, surplus; "99% of your CSR budget"; cost-plus maths.

## 2. Payment milestones

Say what each release achieves; a bare "35/35/20/10" means nothing to the donor or to Raghav.

| Milestone | Share | Amount (₹) | Released when | What it pays for |
|---|:---:|:---:|---|---|
| M1 Day-1 mobilisation advance | 35% | <₹> | agreement signed, before field deployment | <vehicle hire, kits, staff for months 1 to 2> |
| M2 Mid-term progress | 35% | <₹> | <objective event: first N schools done, first report> | <running cost to the midpoint> |
| M3 Delivery complete | 20% | <₹> | <all sites done, all items handed over> | <rest of delivery> |
| M4 Closure | 10% | <₹> | <final report, CA Utilisation Certificate, media ledger> | <retention until paperwork closes> |

Raghav-only line beneath: `M1 <₹> minus months 1 to 2 committed outflow <₹> = Day-1 cushion <₹>`. If the cushion is negative, raise the advance to 40 percent or move cost into later months. Do not shave the plan.

## 3. Notice of Scope (the disclaimer Raghav asked for, 26 Oct 2026)

Raghav's instruction: every proposal must say it is subject to further discussion. Put it in the document before the first send; sent PDFs cannot be edited afterwards.
Adapt the wording; the sentence below is a starting point, not an approved text.

> **Notice of Scope.** This proposal reflects CHES's understanding of the requirement as shared with us to date. Quantities, locations, rates, staffing and timelines are indicative and are subject to further discussion and written agreement between <ISSUER> and CHES before the contract is signed.

Add one line in the cover email pointing to it.

## 4. Raghav review dossier skeleton (latest order, Bid D v6, 29 Oct 2026)

Title carries no person's name. Header: prepared for Raghav Bhaiya and Dr. Sanjeev, date.

1. **Read this first**: "I have <N> questions. They are at the end of this document. Please read the document first."
2. **30-second summary**: parameters table (issuer, what they want, where, deadline, our price, advance, children or beneficiaries, surplus, why we qualify).
3. **Who the issuer is** in two paragraphs, assuming Raghav knows nothing.
4. **Words explained**: every term in plain English (turnkey, station, coordinator, QCBS, UC, MoU, whatever this bid uses).
5. **Where and who**: sites, distances from our base measured by road, beneficiary numbers.
6. **How a day runs**: stations or crew, minutes per person, capacity per day, number of days, hours table.
7. **Who does what**: each role, how they are hired (day or month), rate.
8. **Budget**: Golden table, then payment steps, then months 1 and 2 cash flow, then price against scale (three scenarios).
9. **Assumptions** in a numbered list, each one something we are choosing, with its alternative.
10. **Wording for the note**: Notice of Scope and any selection wording.
11. **Next steps**.
12. **Questions for Raghav Bhaiya**: three to five, each as `Question. Our default. Why it matters.`

Content rules: no mention of earlier contact dates or lateness; no email draft inside (give it to the operator separately); no profanity; neutral voice ("it is proposed"), never "the operator decided"; facts the operator already knows are stated as facts, not questions; every number traceable; "Raghav Bhaiya" in documents, "Raghav" only in chat.

Older reviews (Bid A, Bid C) ended with a draft submission email and a Part 4 of negotiation rules. The later instruction supersedes that: the email draft lives outside the dossier.

## 5. Message to Raghav Bhaiya

English only, no Hinglish. Three to five lines of TL;DR plus the link. A follow-up says only what is new.
Show the operator the exact text first; nothing is sent to Raghav Bhaiya without a clear yes.

> Raghav Bhaiya, the <ISSUER> proposal is ready for your review: <one line of what and where>, <₹ value>, <deadline>.
> The review document is here: <link>. It explains everything from the start, so it can be read without any background.
> There are <N> questions at the very end. We will send only after your confirmation.

## 6. Cover email (client)

- **To / CC:** the issuer's named contact; CC the CHES contacts. The official sending address is CHES's own Gmail account (see the private pack). Reply in an existing thread from the inbox that thread lives in; check it first.
- **Subject:** specific and clickable: `Proposal Submission: <Programme> | <RFP no. or funder programme> | Chhavi Health & Educational Society (CHES)`.
- **Body (formal English):** one-sentence purpose; what is attached, numbered; the Master Index link (one doc with links to technical proposal, itemised budget, deck, Gantt, annexures, statutory vault), set to anyone-with-link read, every link clickable; QCBS password sentence if it applies ("the financial proposal is password-protected as required; the password will be shared on written technical qualification"); the Notice of Scope pointer; contact line.
- **Signature:** Raghav Bhaiya's phone first, then Dr. Sanjeev's (numbers in the private pack). No availability sentence ("let us know when you can talk"): Raghav calls anytime. Never a number that belongs to the recipient.
- **Instantly:** body must be HTML in `<div>` tags (plain text is silently dropped); no attachments through the reply endpoint, links only. Tender submissions are normally sent from Gmail, not Instantly.
- **Save the exact attachment set** in `~/Downloads/<Project>-Submission-Package/` so the operator can drag and drop. Draft in Gmail only; do not send.

## 7. Radar card (WhatsApp, mobile first)

```
━━━━━━━━━━━━━━━━
*<Issuer>*
<Tender title>
📍 <Location>
⏳ <Deadline>
🎯 *<score> pts* • Tier <n> <name>
💡 <The play, one line>
━━━━━━━━━━━━━━━━
```

One attribute per line, no pipes, no scoring arithmetic, a 16-character divider (20 wraps on a 390 px screen), at most three full cards, then one-line index entries. Only qualified tenders go to WhatsApp; the rest go to a tier list in chat.
