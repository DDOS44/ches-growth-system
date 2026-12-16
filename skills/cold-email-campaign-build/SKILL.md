---
name: cold-email-campaign-build
description: Write CHES cold-email copy and build campaigns in Instantly safely (HTML bodies, drafts only, pre-launch audit, domain probe, launch on approval). Use when drafting or changing campaign copy, creating or editing Instantly campaigns, or preparing a launch.
---

# Campaign build and launch

## Copy

- Short step 1 wins (5.8% against 0.8%). Subject like `{{companyName}} CSR filing`. Opening line = the personalised `icebreaker`. One ask: a yes or no on receiving a short overview, or a 15-minute call.
- 4 steps. Emails 3 and 4 produce a third of first replies.
- Plain text. No images. No tracking pixel. Open tracking **off**.
- Signature from the sending mailbox. Claims only from `private/ches_facts.json`.
- Never promise delivery, guarantee results, name a partner that has not agreed, or call an NGO a "partner NGO".
- **Show every email in full** (all steps), never only the diff.
- `email-tools/campaign_build/instantly_bodies.py` is the single source for the agreed wording. Edit there, not in the Instantly screen.

## Instantly gotchas (each cost a day once)

- Sequence bodies must be HTML with one `<div>` per line. A plain-text body is silently dropped.
- A step's delay is the wait **before the next** step, not after this one. A wrong delay created a duplicate-send bug that needed six one-email campaigns to fix.
- 20 requests a minute on the API. Pace every loop.
- There is no per-lead pause. To stop a lead, add it to the block list (reversible by deleting the entry).
- The platform caps contacts at 1,000. Real capacity is mailboxes x 25 a day.
- Reply drafting only sees replies that carry a CHES campaign id.

## Build

`campaign_build/instantly_build.py` creates campaigns as **drafts** and never activates anything. Add leads in waves. Keep `data/bad-domain-blocks.jsonl` so a block can be reversed.

## Pre-launch audit (read-only)

`campaign_build/prelaunch_audit.py`: sequences complete and correct, mailboxes active and warmed, sending window, tracking off, no test campaign left. Fix every flag. Show the result to the operator.

## Domain probe

`domain_probe/domain_probe.py --stage leads.csv --dry-run` first. It emails **one** person per new domain and releases the colleagues only if the probe lands. One bounce costs one; five blind sends cost five (bounces cluster by domain).

## Launch

Only after the operator has seen the exact copy, the list size, the sending schedule and the audit, and said yes. After launch, `cold-email-reply-and-bounce-ops` takes over. Record the launch in the decision log: date, campaign, list, copy version, who approved.

## Changing a live campaign

One change a week in the weakest campaign. Log what changed and the number before it. Judge only at P(B better) of 95% or more (`campaign-analysis`).
