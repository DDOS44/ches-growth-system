# CHES private data pack: manifest

The repository holds **code and method only**. Everything that is CHES's own, or a third party's personal data, lives in a separate private pack (a Google Drive folder shared only with the people Raghav Bhaiya names). Download it into `private/` at the repository root. `private/` is git-ignored.

**Keys are never in the pack.** The Instantly, Apollo, Reoon and OpenRouter keys are handed over in person by Blaxify or created fresh by CHES. Put them in `~/.radar.env` (radar) and the `.env` in `CHES_HOME` (email tools), mode 600.

Check every REQUIRED file exists and parses (JSON loads, CSV opens) before you continue. Report anything missing to the operator.

| File or folder in the pack | Need | Used by | Copy or point to |
|---|---|---|---|
| `ches_facts.json` | REQUIRED | radar, tender engine, email copy claims | `CHES_FACTS_FILE=<repo>/private/ches_facts.json` |
| `ids.env` | REQUIRED for email tools | Google Sheet IDs (Not Now, Void, Archive), the reply-thread tab, the CSR-1 number | append its lines to `.env` in `CHES_HOME` |
| `proof/` (proof matrix, photo catalogue, page indexes of the credentials folders) | REQUIRED | every claim in copy and bids | read before writing any claim |
| `csr-tender-engine/references/` (rate ledger, case library, improvement log, templates) | REQUIRED for bids | `skills/csr-tender-engine` | copy over the skill's `references/` |
| `csr-tender-engine/runs/` (past bid packages, anonymised in the skill as Bid A to F) | Optional | worked examples | read for precedent |
| `data/lead-registry.csv` | REQUIRED before any lead work | de-duplication | `CHES_HOME/data/` |
| `data/void-companies.json`, `data/bad-domains.json` | REQUIRED before any send | filters | `CHES_HOME/data/` |
| `data/CHES-ALL-LEADS.csv` | Optional | master lead list | `CHES_HOME/data/` |
| `data/replies-log.csv`, `replies-state.json`, `late-reply-state.json`, `scheduled-releases.json`, `probe-*.json`, `*-campaign-ids.json` | Optional (needed to continue the reply desk without repeating) | reply desk, probe, campaigns | `CHES_HOME/data/` |
| `data/training/` (safe and catch-all lead CSVs, company list, qualified people, reveal shortlist, free scan, raw Apollo pulls) | Optional | the first-aid and fire-training campaign (`skills/factory-training-campaign`); the shortlist holds about 1,236 more people to reveal | `CHES_HOME/data/training/` |
| `data/archive/` (Instantly exports of the sent campaigns) | Optional but advised | late-reply watch, analysis | `CHES_HOME/data/archive/` |
| `radar/csr-company-scan/` | Optional | company CSR-route list | `RADAR_CSR_SCAN` |
| `radar/state/` (the live radar's `state.json`, last run) | Optional, advised on a move | avoids re-sending old leads | `radar/data/` |
| `linkedin/` (lookups, queue, the handoff note) | Optional | `skills/linkedin-playbook` | read only |

## What is deliberately NOT in the pack

Billing, retainer or payment history; the operator's personal files; Aadhaar or any ID scan (those stay in the separate private folder CHES already holds); account passwords.

## Handling rules

- The lead files are third-party personal data (names and work emails of company staff). Keep them private. Never paste them into a chat tool, a public repository or a shared sheet.
- After download, run `python3 -I -c "import json; json.load(open('private/ches_facts.json'))"`. The radar refuses to start without a facts file.
- If a file seems out of date (for example the lead registry), say so in `ONBOARDING-LOG.md` and ask before relying on it.
