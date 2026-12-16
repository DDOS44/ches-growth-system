---
name: csr-tender-engine
description: The end-to-end method for qualifying, pricing, writing and reviewing CSR tenders, RFPs, NITs, EOIs and warm inbound concept notes for Chhavi Health & Educational Society (CHES). Use whenever the work is a CHES bid, proposal, concept note, budget, Golden Commercial Table, Raghav Bhaiya review dossier, QCBS two-envelope submission, or the qualification of scraped tenders. Not for Blaxify work.
---

# CSR Tender Engine (CHES)

> In this public copy the past bids are labelled Bid A to Bid F. The private pack's case library says which real bid each letter is. Real rates, past bids, run folders and the improvement log are in `private/csr-tender-engine/`.

This skill replicates how an opportunity is taken from a raw RFP to a sendable, defensible package.
It was built from the corrections made across four bids (Bid A, Bid B, Bid C, Bid D
a Rajasthan town) between 21 and 30 Oct 2026, plus the radar that finds them. Three bids were sent (Bid A, Bid B, Bid C); Bid D is built but unsent.
It encodes what was rejected, not what an assistant would write unprompted.

Files in this skill:
- `private/csr-tender-engine/references/rate-ledger.md` (private pack): every locked or provisional rate, with status. Read before pricing.
- `private/csr-tender-engine/references/case-library.md` (private pack): the bids as "AI draft, rejected, final". Read once for the pattern.
- `references/templates.md`: Golden table, milestones, Notice of Scope, Raghav dossier, emails, radar card.
- `scripts/tender_budget.py`: deterministic arithmetic. `python3 -I scripts/tender_budget.py selftest` must pass.

## 0. Hard rules (these override convenience)

1. **Nothing goes outward without Raghav Bhaiya's explicit yes after he has seen the exact text.** That covers email, Instantly, WhatsApp, and sharing any link with an issuer. Drafts stay drafts. Approval for one send is not approval for the next.
2. **Names.** In chat and in any document say "Raghav Bhaiya" (never bare "Raghav"; an email to an outside issuer is signed "Raghav Anand"). Always "Dr. Sanjeev", never "Sanjeev". Dr. Sanjeev is the top-level advisor: governance, oversight and grant signatory. He does no ground-level paid field work and is never the doctor. Every field or clinical role in a budget is filled by a hired MBBS, oncologist or specialist. Do not attach his name or a fee to a field line.
3. **Anti-LARP.** Write only what CHES can deliver and prove. No invented staff, studios, partners, MOUs, registrations or references. If a capability is outsourced, say it is outsourced. If a number came from the audited accounts, it must match them to the rupee.
4. **Explain everything.** Assume the reader does not know the jargon. Every technical, medical, legal or CSR term is explained in brackets the first time: `[turnkey: the agency runs the whole job]`. Raghav-facing writing is formal, concise English, no Hindi or Hinglish.
5. **Numbers show their working.** Every figure given to the operator carries its source (file and line, chat turn, listing or Raghav quote) and the calculation that produced it. Never hand-type a subtotal or total: build lines in `tender_budget.py`, re-add every column, and verify each figure against its source before stating it. Estimates say "about" and name the source.
6. **No Blaxify** in CHES material. It is a separate business.
7. **Official sender** is CHES's own Gmail account (address in the private pack). The cold-email domains are for cold email only. A reply inside a live warm thread goes from the inbox that thread lives in; check which before drafting.
8. **Do not restate the news the reader already has.** No "we are late", no earlier contact dates in a Raghav document, no re-explaining in follow-ups.
9. **Show full artefacts.** A revised email or table is shown complete, never as a diff. Review versions are shown rendered, not as a raw markdown block.
10. **Record decisions as they happen** in `decisions/running-notepad.md`: the decision, the why, numbers chosen, anything deferred and its trigger.
11. **Change control.** Apply exactly the changes the operator gives and leave every other line as it was. If he says "keep it as earlier", restore the earlier value. Before regenerating after a round of feedback, list each change (old to new) and wait for his OK. An AI that set Bid B's diesel to ₹0 unasked drew an objection. Numbers that came from Raghav are not re-argued unless the operator reopens them.
12. **Write so CHES cannot be sued later.** Anything that reads as a guarantee ("delivered within 14 days", "100% restored") needs a real basis or comes out.
13. **Read the issuer's actual documents, never only the listing.** Before any analysis, download every attachment the notice offers (RFP, annexures, forms, price formats) and read it line by line. Listings truncate: the Bid E DevNet page showed 8 sections, while the attached Word file held 15 sections and Annexures A to D (budget ceiling, QCBS weights, payment schedule, no-subcontracting clause, penalties, the district-wise show schedule, the issuer's own Annexure B and C formats). Keep the original and its extracted text in the run folder and in the package's `Source-documents/` folder, and send the document to the operator's WhatsApp. `scripts/devnet_download.py <job_id> <stem>` fetches DevNet attachments. Added 10 Nov 2026 (Bid E).
14. **Price against the issuer's ceiling first.** Find any budget ceiling, envelope or per-unit estimate in the full document before costing. If our honest cost is above it, that is a decision for the operator and Raghav Bhaiya, shown with the working, never a quiet squeeze of rates.
15. **Show it in the chat first.** Every artefact (proposal text, tables, emails, messages) is shown in the conversation, not only saved to a folder. Files in Downloads are copies.
16. **Use the issuer's formats.** Where the issuer gives annexure text or a price format, use it as given. Where it gives none, use the standard formats of the sent bids (Bid A, Bid B, Bid C).
17. **Devil's advocate before presenting.** After drafting, argue against the package as the issuer's evaluator, as Raghav Bhaiya and as a rival bidder. Fix what can be fixed, list what cannot, and show the operator the objections and the fixes. It is separate from the pre-flight checklist, which checks facts and arithmetic.
18. **Ask only when truly doubtful.** Solve obvious things from the folders, the vault, the CHES website or the web, and say how. Ask the operator when the choice is his or no file or site can settle it. Facts from the CHES website (address, contacts) beat older drafts.

## 1. How the method thinks

| Principle | Rule | Test question |
|---|---|---|
| Anti-LARP | Never promise what we cannot physically do or prove | If the donor phoned our office on day 1, could we deliver this sentence? |
| Ground-truth simulation | A proposal is the blueprint of a machine | Can I walk each person's day hour by hour: where they eat, sleep, park, get paid, upload proof? |
| Asset equity | Buy when renting costs as much as owning | Does rent per day times days reach buy price minus realistic resale? |
| Cash-flow fortress | CHES is an executor, not a bank | Is the day-1 advance larger than months 1 and 2 of committed outflow? |
| Forensic unit economics | Every rupee is quantity times a sourced rate | Where did this number come from, and does the column re-add? |
| Golden Commercial Table | One six-column format, ₹0 rows kept | Does the table say how many days, hours, units and why? |
| Donor envelope and QCBS | Price between honest ground cost and the donor's real wallet | What is their budget, what will rivals bid, and can we deliver at this price? |
| Single turnkey mandate | One scope, one price, no Pack A/B/C | Am I offering the client a menu? Remove it. |
| One clickable index | One master document, live links, anyone-with-link read | Can the reviewer open everything from one page? |
| High recall, hard gates | Score everything, send only qualified tenders to his phone | Is this an eligible, in-turf, service-delivery bid? |
| Real, not lean | "We are not trying to be lean. We are trying to be real." | Is this the price of the actual day, including food, tea, tyres, permits and rough-terrain wear? |
| Layered costing | A cost label hides the elements that make it possible | Have I gone one layer deeper than the label, and priced that layer? |
| Explain or cut | Raghav has no context | Could Raghav, knowing nothing, follow this in one read? |
| Raghav owns market facts | Ask him for vendor quotes, hiring norms, MoU practice | Am I guessing something Raghav can find out in one call? |

**The question loop he runs on every budget line.** What exactly is this, in plain words? Who does it, hired how, for how many days or months, from where? What does the market charge and what would that person actually accept (a real listing or a Raghav quote, not a guess)? How long is their day, what do they eat, where do they sleep or park, what breaks (tyre, rain, heat, a missing vendor)? Is the quantity real, and is that number the issuer's own cap or our guess (and what if more people turn up than the cap)? Who legally buys or holds it (a SIM needs the buyer's Aadhaar; miking needs police clearance; leased vehicles need permits)? What if the person or item does not show up (an absent patient, a failed vendor)? Rent or buy? Does the issuer actually ask for it, and is it true? What does it do to cash on day 1?

**Layered costing.** For any cost, ask what elements make it possible, then what makes each of those possible, and price each layer. Example from Bid C: "hospital MSSU coordination meeting" became who meets whom, how many meetings, who books them, what is printed, how people travel, what refreshments, each with a price, and only then a total. Check the answer against real prices on the web, and say where each came from.

**Curiosity check.** At the end of a costing pass, ask "was I as curious as the operator would be about every line?" If not, go round again.

**Price direction.** With no quote, price at the worst case or just above average and round up. With a Raghav quote, use the quote even when it lowers the total (Bid B's van, ₹5,000 all-in). If the bottom-up number exceeds the donor's envelope, change scope or terms and show Raghav the working; do not quietly squeeze rates. Winning at a price we cannot deliver is as useless as losing at a price we could. Raghav's ballpark (about ₹33 lakh on Bid B and Bid C) was not binding: both bids were priced bottom-up (final ₹63.46 lakh and ₹55.04 lakh) and his review dossier showed him the working.

**Stopping rule.** Depth is the method; the deadline is the stop. Stop modelling when every line has an answer to the loop, the totals reconcile in the script, and the remaining unknowns sit in the Assumptions list, the Notice of Scope or a question for Raghav. Reserve at least an hour for pre-flight (Bid A's ran 50 minutes before noon).

## 2. Pipeline

| Step | Output | Exit gate |
|---|---|---|
| 1 Intake and scope isolation | One-page Scope Sheet in physical units | Every number translated into things and days |
| 2 Go/No-Go | GO, GO with pivot, CONSORTIUM or PASS, plus three questions for Raghav | Four gates and human gates passed |
| 3 Budget engine | Costed model, milestones, Day-1 cash test | Script totals reconcile; cash cushion positive |
| 4 Proposal documents | Client package and master index | Facts verified, disclaimer in |
| 5 Raghav dossier | Review document | The operator has read it and approved |
| 6 Pre-flight | Signed-off checklist | Zero open items |
| 7 Dispatch | Gmail draft, then send on "go" | The operator's explicit go |

## 3. Step 1: Intake and scope isolation

1. **Get the primary document** and make it readable. Keep a clean copy (PDF) of the raw RFP; Raghav asks for it, with paragraph citations for the eligibility clauses (Bid A: paras 102 to 106, 118 to 134, clause 169).
2. **Strip the portal.** Take the scope text only. Bounded extraction used by the radar:
   - SAMS STC: from `<div class="rfpd-desc">` to `<h2 class="rfpd-section-title"`, `<div class="rfpd-sidebar"` or "Hetram House". The footer and recommended links carry "New Delhi" and falsely satisfy the geography gate.
   - DevNetJobs: from `ContentPlaceHolder1_JD1_tdDesc` to `ContentPlaceHolder1_JD1_trEmail`. An early nested `</td>` truncates the body if you stop there.
   - NGOBOX: from `class="card_body"` to "More RFP/EOI" or `<footer`.
   - Read the whole RFP line by line before drafting anything. Verify every email address and subject-line instruction.
   - Also read the listing page the tender came from for submission rules, required account or reference code, and format.
3. **Fill the Scope Sheet:**
   - Issuer and its legal type; who may bid (NGOs allowed? OEM or for-profit only?).
   - Geography down to district and village; our nearest feasible base and the road distance to the sites.
   - Deliverables, each in physical units: how many people, sites, days, items.
   - Dates: issue, pre-bid, submission deadline with time in IST, work window.
   - Evaluation: QCBS weights or L1; whether the financial bid is a separate envelope or password-protected.
   - Eligibility clauses with paragraph numbers: turnover, years of experience, registrations (12A, 80G, CSR-1, NGO Darpan), blacklisting declaration.
   - Required annexures and formats; submission email, subject line and file size limits.
   - Payment terms: advance? milestones? reimbursement? GST treatment?
   - What the issuer supplies (Bid B supplied the videos and templates; CHES only localised audio and printed banners).
   - Budget signals: a stated envelope, or the donor's annual CSR spend in its MCA filing.
4. **Translate every number into things.** "500 van-days" is not 500 vans; it is 14 vans for about 36 days. Write one plain sentence per deliverable. If it is ambiguous, ask Raghav or send a pre-bid query. Do not guess inside a document.
5. **Price what is asked and what is physically needed to deliver it, and nothing else.** Bid B's client document had to lose a scoring-weights table, a date-by-date plan and a verification architecture nobody asked for.
6. **Use real places.** Replace guessed geography with the government list of actual schools or sites and measured road distances. Bid D's "10 villages" became 14 real schools in 4 villages. Straight-line distance is not a distance.

## 4. Step 2: Go/No-Go matrix

**Layer 1: four kill gates** (in the radar these live in `radar/tradar/eligibility.py` and `rules.py`; do the same by hand on the isolated scope text). These are the only automatic kills.

| Gate | Kills when | Examples |
|---|---|---|
| 1 Fatal keywords | The work is not a social service | hotel, banquet, laptop, desktop, server, solar power/system plant, check dam, catering service, staff vehicle hire |
| 2 Legal entity | The RFP bars NGOs or demands a for-profit OEM | "only for-profit entities", "NGOs are not eligible", "must be an OEM" |
| 3 Commodity | Physical supply with no community delivery | toothpaste, bath soap, detergent, xerox printing press, motorised wheelchairs |
| 4 Geographic turf | Work is only in a distant region with no home footprint | all-South/West/East work, e.g. Andhra, Telangana, Karnataka, Maharashtra, Mysuru |

Home turf: Delhi NCR, Noida/Greater Noida/the site, Ghaziabad, Gurugram, Faridabad, Uttar Pradesh (Lucknow, Varanasi, Agra, Kanpur, Meerut), Haryana, Rajasthan (Jaipur, Alwar, Dholpur). North India is the allowance, not a guarantee of profit: a remote site passes the gate but only works with a local base inside about 50 km and locally hired staff.

**Layer 2: score and tier** (deterministic, never an LLM's number). Thematic fit 40, geography 30, capacity 20, compliance 10. Tier 1 Direct Strike at 70 and above; Tier 2 Pivot at 45 to 69 with an automatic pitch angle; Tier 3 Consortium at 30 to 44; Tier 4 below 30 is a real non-fit. Do not drop a borderline tender on a keyword. Use a live clock (`datetime.now()`), never a hard-coded date.

**Layer 3: human gates.** Ask each before committing hours:
- Can we physically deliver with roles we can hire, in the terrain, by the work window?
- Eligibility against the audited record (see section 10). Honest figures with a 35-year legacy note; never an interpolated year labelled certified.
- Deadline against document lead time (the CA needs 3 business days for statements).
- Can we get at least 35 percent on day 1? A reimbursement-only RFP with CHES floating ₹10 to 20 lakh for 90 days is a pass or a negotiation, not a bid.
- Donor wallet against our floor: our honest price at or below their envelope, or scope down.
- Is there a pivot that makes a Tier 2 tender fit (adolescent anaemia as school-absenteeism, eye screening as community health)?

Output: `GO | GO with pivot | CONSORTIUM | PASS`, one line why, and the three questions only Raghav can answer.

**Alerting.** Only qualified tenders reach WhatsApp, as mobile cards (template 7). Tiered also-rans are shown to the operator in chat. Deduplicate against `data/sent_alerts.json`; when the machine is off or the delivery channel is down, defer without marking anything sent.

## 5. Step 3: Budget and commercial engine

1. **Define the machine.** Write the operating day for every role from first task to last upload. Name the roles, who reports to whom, and how data and proof reach the office (for example geotagged photos uploaded by 7 PM using a free app).
2. **Capacity.** Throughput = effective minutes per day divided by the slowest station's minutes per person. Bid D: 300 effective minutes, doctor and optometrist 10 minutes, nurse 5, so 30 children a day and 40 camp days for 1,200 children. Never adopt a "per day" figure from a pasted draft; derive it. Activities that cannot share a day (girls' session, first-aid workshop, spectacle handover) each get their own day.
3. **Days, crew, vehicle-days.** Field days, plus travel and handover days, plus spare days. Check the lease terms: if a vendor leases by the month and the plan needs 36 days, either price the second month or get a daily rate from the vendor.
4. **Rate every line** from the ledger or a fresh source and mark its status (locked, Raghav quote, benchmark, provisional). Doctors and specialists: use real job and locum listings, take the top of the credible range, and treat salary divided by 30 as a floor that understates a freelancer. Confirm with Raghav.
5. **Rent or buy.** Compute `rent_per_day × days × units` against `buy − resale` (`rent_vs_buy`). Buy and keep the asset in CHES's name when renting is dead burn. Mention the rental deposit if it hurts the Day-1 cushion.
6. **Overhead and contingency** are percentages of direct field outlay (7 to 8 percent overhead, 5 percent contingency). Always say "of what" in the Raghav dossier and show the rupee amount and what it covers (bookkeeper, CA, legal, statutory filings). When direct cost rises, they rise. Retained surplus lives inside rates, governance and buffers, about 17 to 23 percent across past bids, and is shown only to Raghav.
7. **Keep optimised rows.** When Raghav or the operator cuts a cost, keep the row at ₹0 with the reason so the reviewer sees it was considered.
8. **One mandate.** The client sees one price. Choices that are internal (buy or rent TVs, van all-in or separate) go to Raghav as decisions, with a lean-floor figure, never to the client as options.
9. **GST.** Quote excluding GST unless the issuer mandates inclusion (then add the GST row and a grand total).
10. **Cash flow.** Run `Budget.milestones()` and `Budget.day1_check()`. Standard split 35/35/20/10, with 40 percent where capital purchases are heavy and 35 percent as the fallback floor. Show the Day-1 cushion in the Raghav dossier only.
11. **Test sensitivity.** Show three scenarios in the Raghav dossier (for example 1,076, 1,200 and 1,300 children) so the price against scale is visible.
12. **Reconcile with the script** before anything is written: `Budget.assert_stated(...)` against any figure that already appears in a document.

## 6. Step 4: Proposal document architecture

**Technical proposal** (formal Indian English, real headings, no brochure fluff; mirror the RFP's own structure so the evaluator can tick boxes):
1. Cover and contacts. 2. Our understanding of the scope, in the issuer's words. 3. Why CHES: 35 years, verifiable work, statutory record. 4. Implementation approach: the machine, roles, daily flow, capacity, proof and reporting. 5. Work plan and Gantt, at a level we can honour. 6. Deliverables and milestones. 7. Risks and mitigations. 8. Team as real roles (named only if they are real). 9. Commercial summary and pointer to the table. 10. Statutory annexures. 11. Notice of Scope.

**Claim audit.** Run this on every sentence of the technical proposal and every slide, as the operator does when he reads one:
1. Did the issuer ask for this, or are we volunteering it? 2. How exactly do we pull it off, and who does it? 3. Is the cost in the budget? 4. Is the number theirs or ours, and what happens above it? 5. Could we deliver it on day 1, and prove it? 6. Would a reader who does not know the term understand it? 7. Is it true for this location (does a scheme such as a national child-health scheme actually operate there)? Cut or rewrite anything that fails.

**Commercial proposal:** Golden Commercial Table (`references/templates.md` section 1), amount in words, milestones with what each release achieves, validity. Client version carries no margin, surplus or percentage-of-budget language.

**Work plan:** Gantt by month or week, tied to milestones.

**Master Application Index:** one Google Doc with live links to the technical proposal, itemised budget, deck, Gantt, annexures and the statutory vault, set to anyone-with-link read. One index, not four links. Update Google files in place so links already shared stay valid. Make every link clickable; test them while logged out.

**Two-envelope (QCBS) bids:** zero money figures in the technical envelope. The financial proposal is a separate PDF encrypted with `pypdf` (AES). Release the password only on written technical qualification, never before. Keep the password in the private pack or a password manager; never copy it into a skill, a repository or a chat.

**Slides** (if asked): widescreen, boxes inside margins, no empty bands, readable text, embedded fonts. Check visually.

**Cover email** and message templates: `references/templates.md` sections 5 and 6.

**Notice of Scope** goes in every proposal before the first send.

## 7. Step 5: Raghav review dossier

Purpose: give Raghav everything he needs to decide in one read, without reading it all. Order and rules are in `references/templates.md` section 4. In short: a "read this first" line, a 30-second parameter table, the issuer explained from zero, every term in brackets, how a day runs, who does what, the Golden table with "why this number", payment steps and Day-1 cash flow, scenarios, assumptions, the note wording, next steps, and **three to five questions at the very end**.

Standards:
- Concise formal English. No profanity, no "the operator decided". No lateness. No outgoing email draft inside.
- Forensic transparency: vendor cost versus billed cost, retained surplus in ₹ and %, risk and fallback.
- Facts we already know are stated as facts (we own no equipment, we have no doctor or trainer on staff, the registration number). Do not turn them into questions.
- Anything non-obvious in the budget gets a short bracket or a closing note: what the ₹25,000 is for, what an MSSU meeting is.
- Anticipate Raghav's "why do we need this person or cost?" and answer it beside the line (Bid C's medical adviser needed its role and hours spelled out before he could ask).
- Include the project's own organisation chart (people on the job, hours, who reports to whom, how the client and ground staff are reached), not CHES's corporate one.
- Before regenerating numbers after feedback, tell the operator the list of changes and wait for his OK.
- Update the same Google file in place; link permissions anyone-with-link reader.
- the operator sends it to Raghav himself, or says "send". Never forward it unprompted.

## 8. Step 6: Pre-flight checklist (all must be ticked)

**Math**
- [ ] `selftest` passes and the model script reproduces every figure printed in the documents.
- [ ] Every subtotal and total re-added by the script, not by hand; all copies of the document show the same figures.
- [ ] Per-beneficiary and percentage figures recomputed.
- [ ] Day-1 advance exceeds months 1 and 2 committed outflow.

**Facts**
- [ ] Registration number, 12A URN, PAN, 80G wording and turnover match section 10 and the vault documents.
- [ ] Contact numbers belong to CHES; none belong to the recipient.
- [ ] Issuer name, scheme name, RFP number and address are spelled exactly as in the RFP.
- [ ] Distances are road distances from a named base.
- [ ] No Dr. Sanjeev on a field or doctor line; no invented names or capabilities.

**Compliance**
- [ ] Every mandatory annexure and declaration is included in the issuer's own format.
- [ ] QCBS: no money figures in the technical file; financial PDF encrypted; password held back.
- [ ] Notice of Scope present.
- [ ] Optional items the issuer did not ask for are removed.

**Packaging**
- [ ] Master Index complete; all Google files set to anyone-with-link read; every link opened logged out.
- [ ] Attachment set saved in `~/Downloads/<Project>-Submission-Package/`.
- [ ] Subject line, To, CC, signature, phone order correct; no availability sentence.
- [ ] Read the final text word by word and letter by letter.

**Gate**
- [ ] Raghav's sign-off obtained or explicitly waived by the operator.
- [ ] Time left before the deadline is shown to the operator, in IST.
- [ ] the operator has seen the exact text and said "go". Until then: draft only.

## 9. Dispatch and after

1. Raghav Bhaiya reviews and says yes. Open a Gmail draft from the CHES account; never send autonomously.
2. Show the exact text to Raghav Bhaiya (or the operator he names) before any send. A yes for one send is not a yes for the next.
3. Log the result in the decision log: what was sent, when, to whom, file IDs, the password-release trigger for a two-envelope bid.
4. If a late change is needed after sending (a disclaimer, a corrected number), update the cloud files in place and send a short cover note; PDFs already sent cannot be edited. Prevent this by completing section 8.

## 10. CHES facts and live traps

CHES's statutory facts (registration number, PAN, 12A, 80G, CSR-1, turnover by year, CA details, geography tiers, phone numbers) are **not in this repository**. They are in the private data pack as `private/ches_facts.json`, each with its source document, and in the proof matrix. Read the actual document before quoting any registration detail, and check the fact against the file before every proposal. Rules that hold regardless of the numbers:

- 12A and 80G are held by CHES. 12A is a provisional registration with a URN and order date in the facts file. Write 80G as "approved". Never present either as a gap and never ask Raghav Bhaiya to confirm either.
- Turnover: quote only certified years, and describe the figure honestly (for example "average of the certified years"). Never interpolate a year and label it certified. Use the three-year average only as the facts file states it.
- The name on the CA statements and on the registration may differ by a word ("Education" and "Educational"). Ask the CA to align them before a bid where a mismatch would be checked.
- Never place a prospect's own phone number in CHES's signature.
- Distances are road distances from a named base. Straight-line distance is not a distance.
- The private pack also holds the rate ledger, the case library of past bids (draft, rejected, final), the improvement log and the folders of past bids. Read `references/` in the pack before pricing.

## 11. Tooling pointers

- Radar and filter: `radar/` in this repository (`python tools/run_radar.py`), results in `radar/data/runs/<date>/`.
- Budget arithmetic: `scripts/tender_budget.py` (`python3 -I scripts/tender_budget.py selftest` must pass).
- DevNet attachments: `scripts/devnet_download.py <job_id> <stem>`.
- Documents: build the proposal from the templates in `references/templates.md`. Keep the original issuer documents and their extracted text beside the proposal.
- Google Drive and Docs: use the operator's Google tools. Upload only from the current directory. Updating a file in place keeps its link valid. Set "anyone with the link" reader only on documents meant for the issuer.
- Exact figures from websites (prices, rates, job listings): fetch with a headless browser, not a summarising fetch. A summarised price is a wrong price.

## 12. Changing this skill (rule hygiene)

Rules here are never added automatically. A new tender's lessons go into `private/csr-tender-engine/references/improvement-log.md` first (a blank template is in `references/improvement-log.md`) (skill output vs the operator's corrected version). Only the operator turns a log row into a change.

For every proposed change, before it is shown to him:
1. **Classify it.** One-off (a fact about one tender: log only), rate or fact (edit `rate-ledger.md` or section 10), template wording (edit `templates.md`), or a rule or principle (continue below).
2. **Prefer editing over adding.** Look for an existing rule it refines, merges with or replaces. Add a new line only when no existing rule can carry it.
3. **Clash check, written out.** Name every rule it touches, say whether it tightens, loosens or contradicts each, and what output would change on the last four tenders (Bid A, Bid B, Bid C, Bid F) if it had been in force. If it contradicts, say which rule yields and edit that rule in the same change.
4. **Precedence when rules disagree:** section 0 hard rules, then section 1 principles, then checklists (sections 3 to 9), then templates. A lower layer never overrides a higher one.
5. **Repeat test.** A pattern should show up in two tenders, or the operator must call it standing. A single correction is logged, not ruled.
6. **the operator approves each change.** Show old text and new text, the clash check, and wait. Then log the decision in `decisions/running-notepad.md` and mark the log row approved.

If the rule count keeps climbing, propose a merge pass instead of another rule.
