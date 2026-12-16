---
name: radar-operations
description: Run, check, repair and change the CHES daily opportunity radar (tender, EoI, RFP, CSR-call and scheme finder). Use for the weekly health check, a missed or failed day, a source that stopped working, a wrong grade on a lead, adding or retiring a source, changing a rule, or moving the radar to a new machine.
---

# Radar operations

The radar (`radar/`) searches tender portals, NGO-RFP boards, company CSR pages and schemes every morning, judges each new find against what CHES can bid for, and sends one short message plus a PDF. Read `radar/README.md` for the layout and `docs/04-radar-build-history.md` for why it is built this way.

## Where things are

| What | Where |
|---|---|
| Daily outputs | `radar/data/runs/<date>/` (`run.log`, `health.txt`, `calls.jsonl` = every AI call, the day's lead files) |
| State (what has been seen and sent) | `radar/data/state.json` (back it up before changing anything) |
| The held message when sending is off | `radar/data/outbox/held-<date>.json` |
| Switches | `radar/config/radar_flags.json` (`HOLD_SEND_UNTIL_APPROVED`, `DISCOVERY_ENABLED`) |
| Sources and portals | `radar/config/sources.json`, `eproc.json`, `csr_companies.json`, `schemes.json`, `issuer_sites.json` |
| Sites a person must open | `radar/config/handlist.json` (captcha portals, pages that do not load) |
| CHES facts (private) | `private/ches_facts.json`, path in `CHES_FACTS_FILE` |
| Rules and their tests | `radar/RULES.md`, `radar/tests/` |
| The AI call | `radar/tradar/gemini.py` (one function; `RADAR_LLM=claude`) |

## The weekly check (about 20 minutes)

1. Read the last 7 `run.log` files and each `health.txt`. A line with `=== done ===` means the run finished. List every source that failed on 3 or more days.
2. Confirm the daily message arrived each day (outbox file or the channel). A missing day is a failure to report, never to hide.
3. Fix or retire the failing sources (below), one change at a time.
4. Skim the A and B leads; tell the operator which deserve a decision, using the triage format in `skills/csr-tender-engine` (section 4).
5. Monthly: `python tools/handlist_probe.py`, then update `config/handlist.json`.
6. Append the result to `ONBOARDING-LOG.md`.

## A missed or failed day

- No run log for the date: the scheduler did not run, or the machine was off. Check `crontab -l`, then `data/radar.log`. The radar retries by itself (after 7 AM India time, at least 25 minutes apart, at most 4 attempts a day), so a single missed trigger is harmless.
- `data/radar.lock` exists and the process is not running: it is stale. The radar replaces a stale lock itself; if it does not, check the pid with `ps` first. **Never kill a running radar without asking.**
- Log shows "quota reached" or a usage limit: the AI quota is spent. Items stay pending; the next run continues. If this repeats daily, the plan is too small for the load: see `docs/06-costs-and-hosting.md`.
- Log shows network errors for every site: the machine has no internet or DNS. Fix the machine.

## A source stopped working

1. Open the page by hand (or fetch it with the headless browser) and see what changed: a new address, a captcha, a login wall, a hosting-suspended page.
2. Moved: update its URL in `config/sources.json`. Captcha or login: move it to `handlist.json` (never solve a captcha, never log in, never register on a portal). Dead: retire it (the radar reports DEAD pages itself).
3. Add or update a test if the cause was a parsing rule. Run the full suite.

## A wrong grade or a wrong drop

1. Find the lead in `data/runs/<date>/` and the rule that fired (`RULES.md` is in precedence order).
2. Decide with the operator whether the rule or the case is wrong.
3. Back up `data/state.json`. Change the rule in code **and** its line in `RULES.md`, add a golden test from the real case, run `python tools/run_tests.py`, then re-grade (`python -m tradar.regrade`).
4. Log the decision (what, why, which lead).

## Changing facts

CHES facts live only in `private/ches_facts.json`, read only through `tradar/facts.py`, each with a source document. Change a fact only with the document in hand. `python tools/run_tests.py` has a test that fails if a fact is hard-coded anywhere else.

## Moving the radar to another machine

Follow `ONBOARDING.md` phases 1 to 5 on the new machine, copy `radar/data/state.json` so nothing is sent twice, run once with `--dry-run`, then once held, then switch the old scheduler off. Two machines running the radar will message twice.

## Never

Bypass a captcha, log in to a portal, register on a portal, delete state, send a held message nobody has read, or change a rule without a test.
