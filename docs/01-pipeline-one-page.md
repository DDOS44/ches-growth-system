# One page: from "an opportunity exists" to "a proposal is sent"

```
 FIND                      JUDGE                    DECIDE                BUILD                    SEND
 ----                      -----                    ------                -----                    ----
 Radar (daily)    ->  Two AI passes +        ->  Go / Go with pivot ->  Scope sheet        ->  Raghav Bhaiya reads the
 Cold email replies    hard rules in code        / Consortium / Pass    Budget (script)        dossier and says yes
 Warm referrals        grade A / B / C           + 3 questions only     Proposal documents  ->  Pre-flight checklist
 Direct inbound        read the ISSUER's own     Raghav Bhaiya can      Master index        ->  Draft in Gmail, shown
                       document                  answer                 Review dossier          in chat, then sent on "go"
```

## 1. Find (nothing is missed)

| Channel | Mechanism | Output |
|---|---|---|
| Tender and RFP boards, NGO-call boards, state e-procurement portals, GeM | the **radar** (`radar/`), every morning | one message and one PDF |
| Company CSR pages, CSR committees, schemes and foundations | the radar's company and scheme channels | same message |
| Companies that reply to cold email | the **cold-email engine** (`email-tools/`) | a reply to answer; a concept note if they ask |
| Referrals and inbound | the operator | the same triage below |

## 2. Judge (cheap and strict, before anyone spends an hour)

The radar and `skills/csr-tender-engine` use the same ladder:
1. **Four kill gates** (automatic): not a social service (hotel, laptop, solar plant), the issuer bars NGOs or demands a for-profit manufacturer, physical supply with no community delivery, work only in a distant region with no CHES footprint.
2. **Score** (deterministic, never a model's number): thematic fit 40, geography 30, capacity 20, compliance 10. Tier 1 at 70 or more; Tier 2 "pivot" 45 to 69; Tier 3 "consortium" 30 to 44; Tier 4 below 30.
3. **Human gates:** can CHES physically deliver with people it can hire, in that terrain, by the work window? Does CHES meet eligibility on the **audited** record? Is there enough time to get documents (the CA needs 3 business days)? Can CHES get at least 35% on day 1? Is the donor's budget at or above our honest cost?
4. **Never PASS on theme alone.** CHES's registered scope covers education, disability, health, awareness and rights. Judge on eligibility and proof.

Radar grades: **A** = ready on paper (home state, NGOs allowed, people-facing, 5 or more days left). **B** = worth a shot (eligibility unclear or short window). **C** = stretch. Foreign-funded buyers are tagged FCRA and shown in their own section, never dropped. **A never means certain.**

## 3. Decide

Output one line: `GO | GO with pivot | CONSORTIUM | PASS`, why, and the **three questions only Raghav Bhaiya can answer** (vendor quotes, hiring norms, an MoU practice, a fact about CHES's own record).

## 4. Build (about 70% of this is reusable)

| Step | Output | Reusable part |
|---|---|---|
| Intake and scope isolation | One-page scope sheet in physical units ("500 van-days" becomes "14 vans for 36 days") | The method |
| Budget engine | Every rupee = quantity x sourced rate; milestones; Day-1 cash test | `scripts/tender_budget.py`, the rate ledger (private pack) |
| Proposal documents | Technical proposal mirroring the RFP's structure; Golden Commercial Table; Gantt | Templates, section order, Notice of Scope |
| Master index | One Google Doc with live links to everything | Template |
| Review dossier | A document Raghav Bhaiya can decide from in one read | Template |

Principles that make a bid defensible: anti-LARP (never promise what we cannot physically do or prove), ground-truth simulation (can I walk each person's day hour by hour?), forensic unit economics (where did this number come from, does the column re-add?), single turnkey mandate (one scope, one price, no menu), "real, not lean" (price the actual day, with food, tea, tyres and permits).

## 5. Send (the operator's yes is the gate)

Pre-flight checklist (math re-added by script, facts match the audited record, mandatory annexures in the issuer's own format, Notice of Scope present, every link opened logged out, time left to the deadline shown in IST). Then a Gmail **draft**, the exact text shown in the chat, and a send only on Raghav Bhaiya's yes.

After sending: log it, schedule the follow-up, and add the lessons to `skills/csr-tender-engine/references/improvement-log.md`. A rule is added to the skill only after it shows up in two tenders or Raghav Bhaiya calls it standing.

## What the system does not do

It does not submit anything, solve a captcha, log in to a portal, or create an account. 35 portals could not be read automatically (13 show a captcha, 3 did not load, 19 for other reasons); they are on a hand list (`radar/config/handlist.json`) that a person checks monthly.
