# The cold-email pipeline, end to end

Goal of the whole thing: **book a conversation with the person who controls a CSR budget.** Not to sell in the email. CHES's CSR fundraising emails went to company CSR, sustainability and foundation staff in five states, and the same machinery was re-pointed at factories for a first-aid and fire-safety training offer.

Four things decide whether cold email works, in this order: **who** you write to (ICP), **what** you write (copy), **whether it lands** (deliverability), and **how many** (volume). Fix them in that order. More volume cannot rescue a wrong list or a mailbox that lands in spam.

```
 1 Define the lead      2 Find companies     3 Find people       4 Verify emails
 (who counts)           (MCA CSR filings)    (Apollo search)     (Reoon)
        \                    |                    |                  /
         `------------------ 5 Clean and de-duplicate  -------------'
                                   |
                  6 Write copy (short, personalised line)
                                   |
                7 Build campaigns in Instantly as DRAFTS (HTML bodies)
                                   |
                8 Pre-launch audit  ->  9 Launch (operator's yes)
                                   |
        10 Run: reply desk, bounce guard, daily report, Sunday review
                                   |
        11 Archive, then delete finished leads (frees the 1,000 cap)
                                   |
        12 Analyse (people, not sends)  ->  change ONE thing next week
```

Each step maps to a skill in `skills/` and scripts in `email-tools/`. Use the skills; they carry the rules. This page is the map.

## Accounts and keys the pipeline needs (all CHES-owned)

| Service | Used for | Env variable | Cost shape |
|---|---|---|---|
| Instantly | Sending, sequences, inbox, analytics | `CHES_INSTANTLY` | Monthly plan; holds 1,000 contacts at most |
| Apollo | Free people search; paid email reveal | `CHES_APOLLO_API` | Credits; search is free, reveals cost 1 to 9 credits each |
| Reoon | Email verification | `CHES_REOON` | 1 credit per address |
| Google Workspace | The 6 sending mailboxes on 3 domains | n/a | Per mailbox |
| OpenRouter (optional) | Reply-desk draft replies | `OPENROUTER_API_KEY` | A few dollars of credit |

Keys sit in a `.env` file in the folder named by `CHES_HOME` (mode 600, never committed). Tools read them in-process and never print them.

## 1. Define the lead

A lead is a **named person with a verified work email at a company that has CSR spend in a state CHES serves**. Agree the definition before scaling. CHES's rounds used:
- States: Delhi, Haryana, Uttar Pradesh, Rajasthan, Punjab (home footprint). Non-PSU companies.
- Titles: CSR, sustainability, ESG, foundation heads first. Company secretaries and executives only as a fallback (they reply 0.5 to 0.6%, against 1.4% for CSR staff, but CSR staff bounce more: 15% against 1 to 6%).
- Up to **5 people per company**, then the bounce guard and domain probe protect the domain.

## 2. Find companies

Source: the Ministry of Corporate Affairs CSR filing data (annual report of CSR spend by company, state and sector). It gave about 12,443 non-PSU companies in the five states. The spend line becomes the personalised opening of the email ("Saw your FY filing: Rs X into <sector> in <state>"). Other routes worth knowing: Board's Reports (the statutory CSR Committee names), BSE/NSE filings, company CSR pages, foundation sites.

Scripts: `lead_build/ches_mca_pool_pipeline.py` (free domain and people search on the never-touched pool), `lead_build/ches_sweetspot.py` (the Rs 1 to 10 crore band), `lead_build/ches_bing_resolve.py` (find the website of companies Apollo could not resolve, via a normal search page; never LinkedIn).

## 3. Find people (free first)

Apollo's `mixed_people/api_search` is free and returns `has_email` true or false. Filter to `has_email: true` before spending anything. Apollo ignores invalid filters silently (an undefined `organization_ids` once returned all 28.9 million people), so always sanity-check `total_entries`. Use company **domains**, not `q_keywords` (it also matches job titles).

## 4. Reveal and verify (the only paid step)

`lead_build/ches_reveal_run.py` runs 50 people at a time: Apollo bulk match (work email only, no phone, no waterfall), then free gates, then Reoon. It has `--dry` (no network, no credits) and `--go` (spends). Run `--go` only on the operator's explicit yes, after showing the credit number.

Free gates run **before** Reoon so a verification credit is never spent on a lead already dropped: no email, personal domain (gmail and similar), already known, bad domain, void company.

Reoon result rules: `safe` is final (never re-verify). `unknown` and `catch_all` are treated as unsafe and held.

## 5. Clean and de-duplicate

- Void-company list: companies that must never be emailed (an existing relationship, a stated no, a conflict). Filter it before every load.
- `data/bad-domains.json`: domains that bounced. Filter it too.
- The **lead registry**: every search and every person is logged. Check it before any search, reveal or send. Never pay for or email the same person twice.
- `lead_build/build_all_leads.py` merges every source into one master sheet and applies the rules; bad rows are rejected, not shipped.

## 6. Write the copy

Short wins. In the first round: a short first email got **5.8%** replies (14 of 243 people); a long personalised one got **0.8%** (2 of 240). The default is short.

Rules that were learned the hard way:
- 4 steps. The follow-ups carry the campaign: emails 3 and 4 produced 11 of the first 30 human replies.
- Plain text, no images, open tracking **off**.
- Step delay in Instantly means "wait before the **next** step", not "wait after this one".
- The sequence body must be HTML with one `<div>` per line. A plain-text body is silently dropped.
- The goal of the email is a meeting, not a donation.
- The truthful claims CHES can make are in `private/ches_facts.json` and the proof matrix. Never invent proof.

`campaign_build/instantly_bodies.py` is the single source for the agreed copy.

## 7. Build campaigns as drafts

`campaign_build/instantly_build.py` creates the campaigns as **drafts**. It never activates anything. Merge fields: `{{firstName}} {{companyName}} {{sendingAccountFirstName}} {{sendingAccountName}}` plus per-lead variables (`icebreaker`, `offer`, `offer_short`, `state`).

Sending capacity is 6 mailboxes x 25 a day = 150 a day. That, not the 1,000-contact cap, is the real limit.

## 8. Pre-launch audit

`campaign_build/prelaunch_audit.py` checks the workspace read-only: sequences present and correct, accounts warm and active, schedule, tracking off, no test campaigns left. Fix everything it flags before launch.

## 9. Launch

Only on the operator's yes, after they have seen the exact copy. Probe first: `domain_probe/domain_probe.py` emails **one** person per new domain and releases the colleagues only if that one lands. One probe costs one bounce; five blind sends cost five.

## 10. Run it

| Job | Script | What it does |
|---|---|---|
| Reply desk | `reply_desk/ches_replies.py` | New reply: classify, draft an answer with Claude, send the draft to the alert chat. The operator answers `ok R3` / `edit R3 <text>` / `skip R3`. On send, the reply goes in the same thread from the same inbox and is logged. Out-of-office and bounces are logged silently. |
| Bounce guard | `bounce_guard/bounce_guard.py` | Hourly. A domain with 2 or more bounces and 50% or more bounced is "bad"; everyone still waiting there is blocked (reversible). Alerts when the 72-hour bounce rate passes 4% or a campaign stops. |
| Late-reply watch | `bounce_guard/late_reply_watch.py` | Catches replies from leads already deleted from Instantly. |
| Daily report | `daily_report/report.py` | One report a day after the sending window. |
| Slot watch | `slot_watch/slot_watch.py` | Alerts when finished leads pile up (time to archive and delete) or free slots allow loading the next wave. |
| Credit watch | `reply_desk/credit_watch.py` | Warns before the draft-reply credit runs out. |

**Sunday review** (before touching any copy): compute per-variant and per-warmth-band reply counts from the API, then P(B truly better than A) using Beta(1+replies, 1+people-who-did-not-reply) posteriors and 100,000 draws. Unit = people. **Call a winner only at 95% or more.** Below that, both variants keep running. Change one thing a week in the weakest campaign and log the number before and after. `analysis/analyze.py` is the worked example.

**Positive reply rules:** mark the lead Interested, pause that company's other contacts only when the reply is about CSR (not for a referral alone), and answer within a working day.

## 11. Archive, then delete

Instantly holds 1,000 contacts. To load more, finished leads must go, and they must go **safely**:
1. `archive/archive_instantly.py`: read-only archive of everything (leads, emails, campaigns, analytics).
2. `archive/upload_to_sheet.py`: upload to a Google Sheet and read every cell back; PASS only if every row matches. (Needs the `gws` command, or adapt it to any sheet store.)
3. `archive/delete_finished.py --preflight`, read the result, then `--go`.

Deletable = completed the sequence with no reply, or bounced. **Never** delete: anyone who replied, anyone tagged interested, a company with any reply, a void company, anyone the reply desk touched, anyone not in the verified archive.

## 12. Analyse

Unit of analysis = **people**, not sends. Pull everything read-only (`analysis/pull.py`, `pull_emails.py`), then `analysis/analyze.py`. The findings so far are in `docs/03-campaign-lessons.md`.

## Re-pointing the engine

The same pipeline re-targets by changing steps 1 to 2 and the copy. CHES's factory first-aid and fire-safety training campaign changed the ICP (factories with 50 to 500 workers in NCR), the list source, and the offer; nothing else. The full method for that campaign, including how to find far more factory leads, is `skills/factory-training-campaign`.
