---
name: factory-training-campaign
description: How CHES sells first aid and fire safety training to factories by cold email, and how to find many more factory leads with the same method. Use whenever the work is the training campaign (T1), a new factory or building lead list, a hook or subject line for training emails, or pricing and offer questions for the training product. Not for CSR campaigns (use cold-email-pipeline).
---

# Factory first aid and fire training campaign (T1)

This is the second product CHES sells by cold email. The first is CSR funding (see `skills/cold-email-pipeline`). T1 sells a **paid** training day to factories. It reuses stages 3 to 8 of the CSR pipeline unchanged (verify, clean, load, run, free slots). Only the market, the people and the copy are new, and they are documented here.

Read in this order:
1. This file: what was built, what it produced, the rules.
2. `references/leads.md`: the funnel that found 845 safe leads, the ranked sources for MORE, the gates every batch must pass.
3. `references/offer-and-law.md`: what is sold, the cost per batch, what the law does and does not say.
4. `references/copy.md`: hooks, subject lines, openers, the four complete email options.

## What exists (checked live 16 Dec 2026)

- Campaign `CHES T1 - Factory First Aid + Fire Training` in Instantly. Wave 1 started 4 Dec, last email sent 9 Dec, paused 10 Dec. 450 leads loaded, 316 emails sent, 2 replies, 1 bounce.
- **845 Reoon-safe factory contacts were built (one person per company). Only 450 were loaded.** The other 395 are in the private pack (`data/ches-training-leads-safe-24nov.csv`) and have never been emailed. 350 catch-all addresses are parked and must NOT be sent.
- Cost of the 845: 1,347 Apollo credits (about 1.6 per sendable person) plus Reoon checks. Credits were never the constraint.
- Far more is available with the same method (see `references/leads.md`): about 1,236 second and third contacts at the same companies, wider NCR circles, other Apollo industry tags, free sources, triggers.
- The 2 replies need a human answer before anything is resumed.

## The idea in five lines

1. Buyer: a manufacturer in NCR with 50 to 500 workers. Sector is a tag for choosing the hook, not a gate.
2. Reader: owner or MD (50 to 150 workers); HR head, plant head, factory manager, EHS or welfare officer, admin head (150 to 500). Waterfall: the most qualified person first, then the next, never workers or random staff.
3. Offer: per pack of up to 25 workers, doctor-led first aid, fire safety with live extinguisher practice, one mock drill, and the paperwork file (attendance, photos, trainer credentials, certificates, drill report). The paperwork is what an inspector or buyer's auditor asks to see.
4. Email: short, plain text, no price, no link. Reply "yes" for the outline and prices. The price sheet goes out only after a reply.
5. Trigger beats history: the first line is about their problem, not "CHES has 39 years".

## Hard rules for this campaign

- Paid service, not a donation request. Say so plainly.
- No price in the cold email. No "complete compliance" and no "certified body".
- Subject lines: a stranger must understand each in two seconds. Never state deaths, police, blame or fear. Never rely on the reader knowing a place name. Company-name-only and first-name-only subjects are out.
- Openers give a reason; they never ask the reader to do work.
- Do not claim "the law requires 33% of workers first-aid trained" in any copy. The central rule probably binds only central-sphere establishments (PSUs, mines, railways). State rules are patchy (see `references/offer-and-law.md`). The safe, true hook is the buyer's audit (SMETA 7.0).
- Only Reoon "safe" is loaded. Catch-all is never loaded.
- A company already in a live CSR conversation, the void list, anyone who replied, bounced or unsubscribed, and bad domains are excluded before every load. If anyone at a company replies, pause its other contacts.
- Max 4 people per company in the waterfall (the CSR campaign allowed 5 only for CSR owners).
- Same pacing as the CSR engine: about 150 sends a day on 6 mailboxes, open tracking off, bodies as HTML `<div>` lines.
- Do not invent a trainer, certificate body, price or past training. CHES has no record of past paid trainings; the honest proof line is "medical and first-aid support since 1987". Dr. Sanjeev is never the trainer or doctor; trainers are hired and named by CHES.

## Open items before the campaign can resume (nothing here is decided)

- Who teaches, their day rate, who brings the equipment, what certificate participants get. Only Raghav Bhaiya can answer. Without this a "yes" cannot be fulfilled.
- The one-page outline and price sheet, the sample certificate and the sample drill report (the "send me details" kit) do not exist yet.
- Sender names per mailbox in Instantly.
- A reply playbook for training replies, and a place to log meetings.
- Whether corporate buyers will ask for a GST certificate (CHES has none; small orders are fine, larger ones may stall).

## How a new batch is run (short form)

1. Choose the source from `references/leads.md` (rank 1 is second contacts at companies that got the full sequence and did not reply).
2. Run the gates before any spend. Show the credit number to Raghav Bhaiya first (see the 500-credit rule in `skills/cold-email-lead-sourcing`).
3. Reveal in batches of 100 with the stop conditions, verify with Reoon, keep only "safe".
4. Deduplicate against the registry, void list and bad domains. Tag the source in the registry.
5. Build the campaign draft-only (`skills/cold-email-campaign-build`), run the prelaunch audit, show every email in full, get a yes.
6. Free slots first if Instantly is near its 1,000 contact cap (`skills/cold-email-reply-and-bounce-ops`).
7. Review replies on Sunday with `skills/campaign-analysis`; call a winner only at 95 percent or more.
