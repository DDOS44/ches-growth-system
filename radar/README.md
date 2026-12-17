# Radar

A daily finder of tenders, EoIs, RFPs, NGO calls, company CSR routes and schemes for CHES. It reads the sources, judges each new find against the CHES facts file, and sends one short message plus a PDF. Why it is built this way: `../docs/04-radar-build-history.md`. How to run it week to week: `../skills/radar-operations/SKILL.md`.

## Layout

| Path | What |
|---|---|
| `tradar/` | the program (run, fetch, judge, rules, render, send) |
| `tradar/gemini.py` | the one place a model is called (name is historical; `RADAR_LLM=claude` is the default) |
| `config/` | sources, portals, schemes, company routes, hand list, flags |
| `tests/` | 533 tests, including the real incidents; they run against a synthetic facts file |
| `tools/` | `setup_radar.py`, `run_tests.py`, `run_radar.py`, `install_schedule.py`, `handlist_probe.py` and others |
| `RULES.md` | every rule, in precedence order, with the test that guards it |
| `PROMPTS.md` | the standard every model prompt follows |
| `PLAN.md` | the original design (historical) |
| `data/` | created at run time: state, runs, outbox (git-ignored) |

## Setup in short

Full steps are in `../ONBOARDING.md`. In short: `python3 tools/setup_radar.py` (checks Python 3.11+, Node 20+, poppler, the `claude` command; builds `.venv`), put the facts file path in `~/.radar.env` as `CHES_FACTS_FILE`, run `python tools/run_tests.py`, then `python tools/run_radar.py --dry-run` and a held first run. `python tools/install_schedule.py --apply` installs the 30-minute trigger.

## Environment variables

`RADAR_LLM` (claude by default), `RADAR_CLAUDE`, `RADAR_CLAUDE_FLAGS`, `RADAR_NOTIFY` (email, telegram, whatsapp, or a list; empty keeps the old order) with `RADAR_SMTP_USER`, `RADAR_SMTP_PASS`, `RADAR_MAIL_TO`, `RADAR_SMTP_HOST`, `RADAR_SMTP_PORT` for email, `RADAR_CLAUDE_LOW`/`MEDIUM`/`HIGH`/`XHIGH` (model per level), `CHES_FACTS_FILE`, `RADAR_WA_URL`, `RADAR_WA_JID`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `RADAR_CSR_SCAN`, `RADAR_SEED_SOURCE`, `RADAR_NODE_DIR`. All are read from `~/.radar.env`.

## Safe by default

`config/radar_flags.json` has `HOLD_SEND_UNTIL_APPROVED: true`: the message is written to `data/outbox/held-<date>.json` and nothing is sent until a person runs `python -m tradar.send_held`. Delivery order when released: WhatsApp bridge (if configured), Telegram, the outbox file. Messages are for CHES staff only; never send to an issuer.

## Do not

Solve captchas, log in to portals, register on portals, delete `data/state.json`, or change a rule without a line in `RULES.md` and a test.
