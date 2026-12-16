# CHES Growth System

Everything Blaxify built to find funding and tenders for Chhavi Health & Educational Society (CHES), packaged so that **you can run and maintain it yourself, with Claude doing the work**.

This repository holds code, methods and instructions only. CHES's own data (facts file, rate ledger, past bids, lead lists) is **not** here. It lives in a separate private data pack that you will be asked for during setup.

---

## If you are Claude: start here

Raghav Bhaiya (CHES) and the person who opened you know nothing about what was built or how it works. Your job is to accept this knowledge transfer, set the system up, and explain every step in plain words.

1. Read [`CLAUDE.md`](CLAUDE.md). It holds the standing rules. They apply from the first message.
2. Read [`ONBOARDING.md`](ONBOARDING.md) and follow it phase by phase. Do the setup yourself wherever you can. Stop and ask only where it says **ASK**.
3. When you finish a phase, append what you did to `ONBOARDING-LOG.md` (create it) in plain language: what you ran, what you found, what is still open.
4. Do not send anything outward (email, WhatsApp, a tender submission) unless Raghav Bhaiya has seen the exact text and said yes. See `CLAUDE.md`.

## If you are a person: what this is

CHES wins work in two ways. Both are covered here.

| Channel | What it does | Where it lives |
|---|---|---|
| **Tender and opportunity radar** | Every morning it searches tender portals, NGO-RFP boards, company CSR pages and government schemes, judges each find against what CHES can legally and practically bid for, and sends one short message (plus a PDF) with what is worth acting on. | [`radar/`](radar/) |
| **Cold-email engine** | A repeatable way to find the people who control CSR budgets, check their emails, load 4-step plain-text campaigns into Instantly, and handle replies and bounces safely. | [`email-tools/`](email-tools/), [`skills/`](skills/) |

Around those sit the **bid method** (how to qualify, price and write a CSR proposal; about 70% of a proposal is reusable), the **lessons** from 4,900 emails and four real bids, and Blaxify's LinkedIn research (the LinkedIn system was in its building phase and was never run for CHES).

## Read in this order

| File | Why |
|---|---|
| [`docs/01-pipeline-one-page.md`](docs/01-pipeline-one-page.md) | The whole pipeline from "an opportunity exists" to "a proposal is sent", on one page |
| [`docs/02-cold-email-pipeline.md`](docs/02-cold-email-pipeline.md) | The cold-email process end to end |
| [`docs/03-campaign-lessons.md`](docs/03-campaign-lessons.md) | What the numbers taught us |
| [`docs/04-radar-build-history.md`](docs/04-radar-build-history.md) | How the radar was built, round by round, and why it works the way it does |
| [`docs/05-linkedin.md`](docs/05-linkedin.md) | LinkedIn research and the system that was being built |
| [`docs/06-costs-and-hosting.md`](docs/06-costs-and-hosting.md) | What it costs to run, and where to run it |
| [`docs/07-the-ten-systems.md`](docs/07-the-ten-systems.md) | Every system that was built, with its state |
| [`data-pack/MANIFEST.md`](data-pack/MANIFEST.md) | What the private data pack must contain |

## Layout

```
README.md  ONBOARDING.md  CLAUDE.md
docs/            the explanations
skills/          Claude skills (copy into ~/.claude/skills): bid method, radar ops, cold-email pipeline, LinkedIn
radar/           the daily opportunity radar (Python; runs on Linux, macOS or WSL)
email-tools/     cold-email scripts (Instantly, Reoon, Apollo, reply desk, bounce guard)
data-pack/       the manifest of the private pack (the pack itself is NOT in this repo)
```

## The shortest possible setup

On a machine that stays on (a small Linux server is best, see the hosting doc), with the `claude` command installed and logged in:

```bash
git clone <this repo> ches-growth-system && cd ches-growth-system
claude          # then say: "Read README.md and onboard me."
```

Claude reads the files, asks for the private data pack link, installs the radar, runs it once in held mode (nothing is sent), shows the result, and writes `ONBOARDING-LOG.md`.

## Safe by default

- The radar ships with `HOLD_SEND_UNTIL_APPROVED: true`. Its first runs are written to a file, never sent. A person approves one message, then sending is switched on.
- No script here sends email to a prospect without being told to. Campaigns are built paused.
- No key, password or CHES identifier is in this repository. `.gitignore` blocks the usual places they end up. See `CLAUDE.md` section "Secrets".
