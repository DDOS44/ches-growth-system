# Email tools

The scripts that ran the CHES cold-email engine. The method is in `../skills/cold-email-pipeline` (start there) and `../docs/02-cold-email-pipeline.md`. These scripts were used live; they were **not** re-run against live services when this repository was assembled, so run each with its dry or preflight mode first.

## Set-up

1. Choose a folder for the working data and call it `CHES_HOME`. Export `CHES_HOME`. It holds a `.env` and a `data/` folder.
2. Copy the private pack's `ids.env` lines into `CHES_HOME/.env`. Add the keys by hand (never commit): `CHES_INSTANTLY`, `CHES_APOLLO_API`, `CHES_REOON`, and `OPENROUTER_API_KEY` for reply drafts.
3. Copy the pack's `data/` files into `CHES_HOME/data/` (see `../data-pack/MANIFEST.md`).
4. Install the Google Workspace command-line tool (`gws`) and sign in as the CHES sending account owner, or set `GWS_BIN`.
5. Optional: a WhatsApp bridge for alerts (`CHES_WA_BRIDGE`, `CHES_ALERT_JID`). Without it the alerts print to the log.

Python 3.11+ and only the standard library plus `requests` are needed.

## Map

| Folder | Scripts | Purpose |
|---|---|---|
| `lead_build/` | `ches_reveal_run`, `ches_batch_lib`, `reoon_sample`, `build_all_leads`, `ches_mca_pool_pipeline`, `ches_sweetspot`, `ches_bing_resolve` | find, reveal, verify, clean and merge leads |
| `campaign_build/` | `instantly_bodies`, `instantly_build`, `prelaunch_audit` | the agreed copy, create draft campaigns, read-only audit |
| `domain_probe/` | `domain_probe` | one probe email per new domain before the colleagues |
| `reply_desk/` | `ches_replies`, `credit_watch` | classify and draft replies; watch the drafting credit |
| `bounce_guard/` | `bounce_guard`, `late_reply_watch` | hourly bounce protection; replies from deleted leads |
| `daily_report/` | `report` | one daily summary |
| `slot_watch/` | `slot_watch` | alert when finished leads pile up or slots free |
| `archive/` | `archive_instantly`, `upload_to_sheet`, `delete_finished` | back up, verify, then delete only completed or bounced leads |
| `analysis/` | `pull`, `pull_emails`, `analyze` | read-only counts and the full report |

Placeholders like `<CSR_OWNERS_CAMPAIGN_ID>` in the scripts must be replaced with the real campaign IDs from the pack's `*-campaign-ids.json` before use.

## Before any run

Read the script's docstring (what it reads, writes and spends). Use `--dry`, `--dry-run` or `--preflight` where offered. Anything that sends, launches, spends credits or deletes needs the operator's yes after they see the exact numbers.
