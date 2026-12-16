# ONBOARDING (for Claude)

You are the operator's Claude. The person talking to you probably knows nothing about this system. Explain as you go, in plain English with no jargon, and put any term they might not know in brackets the first time: `[a tender: a published request for bids]`.

Rules for the whole run:
- Do the work yourself. Ask only at steps marked **ASK**.
- Never send anything outward. Never spend money. Never create an account. Never type a password or key into a file in this repository. See `CLAUDE.md`.
- After every phase, append a short entry to `ONBOARDING-LOG.md`: date, what you did, what you saw, what is open. This file is the memory of the handover and it is how a later Claude session picks up where this one stopped.
- If a command fails, say so, show the error, fix it, and log it. Never report a step as done unless you ran it and saw it work.

---

## Phase 0. Tell them what they have (5 minutes)

Say, in your own words and in under 150 words:
1. This repository is the system Blaxify built for CHES: a daily opportunity radar and a cold-email engine, plus the method for writing CSR bids.
2. What you are about to do: check the machine, ask for CHES's private data pack, install the radar, run it once with nothing sent, show the result.
3. What it will cost to run (read `docs/06-costs-and-hosting.md` first and quote the real numbers).

Then read, in this order: `CLAUDE.md`, `docs/01-pipeline-one-page.md`, `docs/07-the-ten-systems.md`.

## Phase 1. Check the machine

Run and record the output of:

```bash
uname -a; python3 --version; node --version; git --version; which claude pdftotext pdftoppm
claude --version
```

Needs: Python 3.11 or newer, Node 20 or newer, `pdftotext` and `pdftoppm` (package `poppler-utils` on Linux, `brew install poppler` on macOS), the `claude` command, logged in.

**Where it runs matters.** The radar must run once a day, every day, so the machine must be on. A laptop that sleeps will miss days (this is exactly what stopped the old setup on 10 Dec 2026). Recommend, in this order:
1. A small always-on Linux server in India (see `docs/06-costs-and-hosting.md` for current prices).
2. An always-on desktop or mini-PC that never sleeps.

**ASK** the operator which one they will use. If they have no server yet, give them the steps to get one from `docs/06-costs-and-hosting.md` and wait. Do not buy or sign up for anything yourself.

Install anything missing that does not need a purchase (for example `sudo apt-get install -y python3-venv python3-pip poppler-utils nodejs npm`, then check `node --version` is 20 or newer; if not, install Node 20 from NodeSource or with nvm). Tell the operator what you installed.

## Phase 2. Get CHES's private data pack

The repository has no CHES facts, no rate ledger and no past bids on purpose (they are private to CHES). Read `data-pack/MANIFEST.md` to see exactly what the pack contains.

**ASK**: "Please share the link to the CHES private data pack (a Google Drive folder). Blaxify will have sent it, or Raghav Bhaiya's team holds it."

When you get it, download it into `private/` at the repository root (it is git-ignored). Check every file listed as REQUIRED in the manifest exists and parses (JSON loads, CSV opens). Report anything missing. Do not invent a missing fact. If `ches_facts.json` is missing, copy `radar/config/ches_facts.example.json`, then **ASK** Raghav Bhaiya for each "FILL" value, one at a time, with the source (certificate, audited statement) before you write it.

## Phase 3. Set up the radar

```bash
cd radar
python3 tools/setup_radar.py
```

This builds a private Python environment, installs packages and a headless browser, and prints a PASS / MISSING table. Fix every MISSING item that is free to fix. Optional items (like `tesseract` for scanned notices) can stay missing: say so.

Create `~/.radar.env` (plain `NAME=value` lines, mode 600) with:

```
CHES_FACTS_FILE=/full/path/to/ches-growth-system/private/ches_facts.json
RADAR_LLM=claude
RADAR_WA_JID=       # only if WhatsApp delivery is used (Phase 5)
TELEGRAM_BOT_TOKEN= # failure alerts (Phase 5); the operator pastes this, never you
TELEGRAM_CHAT_ID=
```

`RADAR_LLM=claude` makes every model step run through the `claude` command. Cost and limits are explained in the costs doc. Do not change model settings without telling the operator.

Run the tests (they use no network and no AI model, and run against a synthetic facts file so they pass without private data):

```bash
.venv/bin/python tools/run_tests.py
```

Expect about 524 tests with a few skipped and none failing. Report the exact numbers. If any fail, stop and diagnose before going on.

## Phase 4. First run, held

```bash
.venv/bin/python tools/run_radar.py --force
```

`HOLD_SEND_UNTIL_APPROVED` is true in `config/radar_flags.json`, so the message is written to `data/outbox/held-<date>.json` and nothing is sent. The first full run takes 30 minutes to a couple of hours.

When it ends, show the operator the held message in the chat, in full, and explain each section (grades A, B, C, "closing soon", the health line). Explain that **A never means certain**: it means "ready on paper". Facts only CHES knows are confirmed by Raghav Bhaiya.

**ASK**: "Is this the message you want every morning? Shall I switch sending on?" Only on a clear yes, set `HOLD_SEND_UNTIL_APPROVED` to false.

## Phase 5. Delivery and schedule

Delivery order is WhatsApp bridge, then Telegram, then a file in `data/outbox/`. A server with neither still works: the operator reads the outbox file. Offer Telegram first (free, one bot, five minutes: the operator creates the bot with @BotFather and gives you the token). WhatsApp needs a paired phone number and a bridge; only set it up if the operator asks.

Schedule it:

```bash
.venv/bin/python tools/install_schedule.py          # prints what it would install
.venv/bin/python tools/install_schedule.py --apply  # installs it (cron on Linux, launchd on macOS)
```

It runs every 30 minutes. The radar decides by itself whether to do anything (after 7 AM India time, once a day, at most 4 tries). That is safe.

## Phase 6. The cold-email engine (set up only on request)

Do not start campaigns during onboarding. Explain what `email-tools/` and `skills/` contain, and what accounts a campaign needs (Instantly, Apollo, Reoon: all CHES-owned, all paid). Install the skills so future sessions can use them:

```bash
mkdir -p ~/.claude/skills && cp -r skills/* ~/.claude/skills/
```

Read `docs/02-cold-email-pipeline.md` to the operator. If they want a campaign, follow the `cold-email-pipeline` skill from step 1.

## Phase 7. Close the handover

Write the closing entry in `ONBOARDING-LOG.md`:
- What runs now, and when.
- Where the data lives and who holds the keys.
- The three things the operator must do weekly (read the radar message, run `python tools/handlist_probe.py` monthly, tell Claude when CHES documents change).
- Anything still open.

Then say to the operator, plainly: what is working, what is not, and what you need from them next.

## Weekly upkeep (Claude does this when asked "run the weekly check")

1. Read the last 7 `data/runs/*/run.log` files and the health line. List sources that failed on 3 or more days.
2. Fix or retire failing sources in `config/` (one change per commit, test run after each).
3. Skim the A and B leads from the week and tell the operator which deserve a decision.
4. Confirm the daily message arrived every day. A missing day is a failure to report, not to hide.
5. Append the result to `ONBOARDING-LOG.md`.
