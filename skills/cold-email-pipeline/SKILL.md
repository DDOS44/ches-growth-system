---
name: cold-email-pipeline
description: The end-to-end cold-email process for CHES (find CSR contacts, verify, write, load into Instantly, run, learn). Use whenever the work is a CHES email campaign, a new lead wave, a campaign report, or a question about how the email engine works. Start here, then use the four sibling skills for each stage.
---

# Cold-email pipeline (CHES)

Goal: **book a conversation with the person who controls a CSR budget.** Not to sell in the email.

Read `docs/02-cold-email-pipeline.md` once for the map and `docs/03-campaign-lessons.md` for what the numbers taught. Then run the stages in order. Each stage has its own skill:

| Stage | Skill | Gate to leave the stage |
|---|---|---|
| 1 to 5 Define, find, verify, clean | `cold-email-lead-sourcing` | A dry-run plan shown; the credit number shown; the registry and void list checked |
| 6 to 9 Copy, build, audit, launch | `cold-email-campaign-build` | Exact copy shown and approved; audit clean; **a person said yes** |
| 10 to 11 Run, archive, delete | `cold-email-reply-and-bounce-ops` | Backup verified before any delete |
| 12 Analyse | `campaign-analysis` | Counts pulled from Instantly, unit = people |

The first-aid and fire training campaign for factories (T1) reuses these stages with a different buyer, list and copy: see `factory-training-campaign`.

## Order of importance

Who you write to (ICP) > what you write (copy) > whether it lands (deliverability) > how many (volume). Never add volume to fix a list or deliverability problem.

## Hard rules (all stages)

1. **Nothing is sent, launched, deleted or paid for without the operator's explicit yes** after they have seen the exact text or number. A yes for one wave is not a yes for the next.
2. A lead is contacted once. Check the lead registry before any search, reveal or send.
3. Filter the void-company list and the bad-domain list before every load. Never email a void company.
4. Reoon `safe` is final; `unknown` and catch-all are unsafe.
5. Plain text, open tracking off, short first email, 4 steps. Instantly sequence bodies are HTML with one `<div>` per line (plain text is silently dropped). A step delay is the wait before the **next** step.
6. Spend paid credits as if 500 remain. Free search first. Show the number before buying.
7. Never delete a lead that replied, is tagged interested, or sits at a company that replied. Delete only completed or bounced leads, only after a verified backup.
8. Real counts from the provider before any number is stated. Estimates say "about" and name the source.
9. Keys come from the environment (`CHES_INSTANTLY`, `CHES_APOLLO_API`, `CHES_REOON`) and are never printed or committed.
10. Claims in copy come from `private/ches_facts.json` and the proof matrix. Never invent proof. Never say "partner NGO" (say "we have partners").

## Where the code is

`email-tools/` (parametrised with `CHES_HOME`, the folder holding `.env` and `data/`). Each script's docstring says what it reads, writes and spends. Run `--dry` or `--preflight` modes first wherever they exist.

## Starting a campaign: the 8 questions to ask the operator

1. Which offer and which proof (from the facts file)?
2. Which ICP (titles, states, company size)?
3. How many leads, from which source?
4. How many credits may be spent (hard cap)?
5. Which mailboxes and how many sends a day (capacity is mailboxes x 25)?
6. Which step-1 copy (short by default)?
7. Who answers replies, and within what time?
8. What number tells us to stop or change one thing (the Sunday review rule)?
