# Onboarding log

The Claude that sets this system up writes here: what it did, in order, with the result of each check. Decisions and anything deferred go here too (decision, why, numbers, what would make you revisit it).

## 16 Dec 2026: repository assembled by Blaxify

- Radar ported to run through the `claude` command; 524 tests pass on a Mac (Python 3.14) and on Ubuntu 24.04 (Python 3.12) against a synthetic facts file.
- Not verified: a full live radar run on the Claude backend, token cost per run, the server size, Windows.
- Email tools were compiled and de-identified; they were not run against live services.
- Nothing has been sent to anyone.

## 16 Dec 2026 (night): review changes from the builder
- Added the factory training campaign as a skill (`skills/factory-training-campaign`): method, lead funnel and ranked sources, offer and law, copy. The private pack now carries `data/training/` (lead lists, company list, qualified people, reveal shortlist).
- Added a choice of delivery (`RADAR_NOTIFY`): email, Telegram, WhatsApp or a mix. Onboarding Phase 5 now asks the operator first. The WhatsApp bridge program is NOT in the repository.
- Costs rewritten: subscription route needs no API key (allowed-or-not NOT VERIFIED); server options with prices read 16 Dec; recommended Hostinger KVM 2 in India.
- Tests: 533 pass on a Mac. A clean Linux run of this version: see the next entry.

## 17 Dec 2026: review round 2
- Decision (Devansh): the radar runs on a Claude subscription only, no API. Buy Claude Pro through the iPhone app, about 2,000 rupees a month (about 2,399 elsewhere). The API route and its totals were removed from `docs/06-costs-and-hosting.md`. Total on the recommended server: about 4,500 rupees a month (Pro about 2,000 plus Hostinger KVM 2 about 2,477 with GST); KVM 1 about 3,950.
- Decision (Devansh): the old radar is described as live until 14 Dec. Facts kept: last full run 10 Dec, nothing 11 to 13 Dec (battery), 14 Dec 1:41 PM run skipped (Mac asleep). Instantly campaigns keep the real 10 Dec pause date.
- Clean Linux run of this version: Ubuntu 24.04, Python 3.12.3, synthetic facts only: 533 tests, OK (skipped=6); dry run sent nothing and saved no state.
- Still NOT VERIFIED: a personal subscription running unattended on a server; real email and Telegram delivery; tokens per run.

