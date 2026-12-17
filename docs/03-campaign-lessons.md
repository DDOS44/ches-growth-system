# What the campaigns taught us

Source: an analysis on 19 Nov 2026 of 4,915 emails to 1,791 people at 1,090 companies, sent 30 Sep to 18 Nov 2026 from 6 mailboxes on 3 domains. Counts are **people**, not sends. Small samples: treat differences under about 4.5x as unproven.

## Numbers

| Finding | Evidence |
|---|---|
| A short first email beats a long personalised one | 14 of 243 people replied (5.8%) against 2 of 240 (0.8%) |
| CSR, ESG and foundation titles beat executive titles | 16 of 523 (3.1%) against 6 of 492 (1.2%) |
| But CSR people bounce far more | about 15% bounced against 1 to 6% for company secretaries and executives |
| Follow-ups carry the campaign | emails 3 and 4 produced 11 of the first 30 human replies; keep 4 steps |
| Replies come slowly | median 4.1 days to the first reply; 37% within a day; 30% after 7 days |
| Most "no" is timing, not rejection | about 8 of 20 "no" replies cited budget timing; plan a re-contact wave around the new CSR budget year (April) |
| Bounces cluster by domain | one company's domain rejecting you means all its contacts will bounce |

## Rules that came out of them

1. **Short first email by default.** The long version was tested and lost.
2. **CSR-only leads, at most 5 per company**, with the bounce guard and domain probe on (decided 16 Oct 2026).
3. **Keep open tracking off and plain text on.** Tracking pixels hurt landing.
4. **Reoon "safe" is final. "Unknown" and catch-all are unsafe.** A re-check sample of held addresses was not worth the credits.
5. **Delete a lead only after it completed the sequence or bounced, and only after the backup was checked.** Never anyone who replied.
6. **Sending capacity is 150 emails a day** (6 mailboxes x 25). Plan waves against that, not against the 1,000-contact cap.
7. **One change per week** in the weakest campaign. Log what changed and the number before.
8. **Call a winner at 95%**, not before. Three replies against six is not a winner.
9. **Pause only when the reply is about CSR.** A reply that only refers you to a colleague does not pause the company's other contacts.
10. **Reply fast and from the same inbox and thread.** Replies that came in were answered the same day; drafts were reviewed by a person before sending.
11. **Probe a new domain with one person first.**
12. **Check the real number before saying a number.** Pull counts from the provider; estimates say "about" and name the source.

## Mistakes worth not repeating

- Instantly silently drops a plain-text sequence body. Use HTML with a `<div>` per line.
- A step delay is the wait **before the next** step. A mis-set delay once created a 30 Sep resurface bug that had to be fixed with six one-email campaigns.
- Apollo reveals of people whose `has_email` was false are not free: 10 reveals cost 10 credits for 2 emails. Only reveal `has_email: true`.
- Apollo silently ignores an invalid filter and returns everything. Always check `total_entries`.
- The reply desk drafts only replies that carry a CHES campaign id. A reply from a deleted lead needs the late-reply watch.
- The reply-draft credit ran out unnoticed once; the credit watch exists because of it.
- Mailboxes for reply drafting and the Instantly inbox are separate things. Read the Instantly inbox daily or replies sit unseen.

## What the "no" replies said (themes)

Timing and budget already allocated; "we only work with our own foundation"; "send us your proposal on our CSR portal"; referrals to a colleague. Referrals are the warmest leads: reply to the named person, mention who referred you, and log the promise you made.

## The factory training campaign (T1)

Re-targeted the same machinery: factories with 50 to 500 workers in NCR; offer first-aid and fire-safety training. A list of 845 verified factory contacts was built (one person per company); only 450 were loaded. Wave 1 went out on 4 Dec 2026, the last email on 9 Dec, and it was paused on 10 Dec (316 emails sent, 2 replies, 1 bounce; read live on 16 Dec). It needs the two replies answered by a person before anything resumes. 395 verified leads were never emailed, and the same method finds many more (about 1,236 second contacts at the same companies, wider NCR, other sectors). The whole method, the funnel numbers, the ranked lead sources, the offer, the law position and the copy decisions are in `skills/factory-training-campaign`.
