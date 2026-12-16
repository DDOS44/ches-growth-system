---
name: cold-email-reply-and-bounce-ops
description: Run a live CHES cold-email campaign safely: answer replies, guard sending reputation against bounces, protect leads from deletion, archive and clean Instantly. Use when replies arrive, bounces spike, the contact cap is reached, or a lead must be paused or deleted.
---

# Running a live campaign

## Replies

- Read the Instantly inbox **daily**. The reply-desk script (`email-tools/reply_desk/ches_replies.py`) classifies each new reply, drafts an answer with Claude and sends the draft to the alert chat; the operator answers `ok R3`, `edit R3 <text>` or `skip R3`. Without it, do the same by hand.
- Answer from the same inbox, in the same thread. Show the full draft before sending.
- Never promise what CHES does not run. If asked about a programme CHES does not run (for example a sports intervention), say so honestly and offer what it does run.
- **Positive reply** (wants an overview, a call, a proposal): mark the lead Interested, block-list that company's other contacts so nobody else is emailed, answer within a working day, offer a 15-minute call with Dr. Sanjeev and Raghav Anand (the signing names for outside companies), and attach or link the brochure.
- **Referral** ("talk to X"): write to X warmly, name who referred you, and log the promise. Do **not** pause the company's other contacts on a referral alone.
- **"Not now" or timing:** log it with a re-contact date (the new CSR budget year starts in April). Put the thread in the Not Now sheet.
- **Out of office and bounce notices:** log only.
- **Hard no:** log, add the company to the void list, stop.
- A reply from an address that is not the lead (an alias or a parent domain) is matched by local part; check it by hand.

## Bounce guard (hourly)

`bounce_guard/bounce_guard.py`: a domain with 2 or more bounced leads and 50% or more of its contacted leads bounced is "bad". Every lead still waiting there is block-listed (reversible) and the domain goes to `data/bad-domains.json`. It alerts when the 72-hour bounce rate passes 4% or a campaign stops. Investigate any alert the same day: a paused campaign sends nothing.

## Late replies

`bounce_guard/late_reply_watch.py` catches replies from leads already deleted from Instantly, using the archive. Keep the archive.

## When the contact cap is near (1,000)

1. `archive/archive_instantly.py` (read-only; writes leads, emails, campaigns, analytics).
2. `archive/upload_to_sheet.py <archive dir>`: uploads to one sheet and reads every cell back; continue only on PASS.
3. `archive/delete_finished.py --preflight`: read the whole result. It aborts on any doubt.
4. Show the operator the counts and ask. Then `--go`.

Deletable = completed the sequence with no reply, or bounced. **Never:** replied, tagged interested, a company with any reply, a void company, anyone the reply desk touched, anyone not in the verified archive. No Instantly plan upgrade is assumed.

## Daily report and slot watch

`daily_report/report.py` sends one report a day after the sending window. `slot_watch/slot_watch.py` alerts when finished leads pile up (time to archive and delete) or when free slots allow loading the next wave.

## Keys and safety

Instantly key: environment variable `CHES_INSTANTLY`, read in-process, never printed. Reply-draft credit: watch it (`reply_desk/credit_watch.py`); it ran out unnoticed once.
