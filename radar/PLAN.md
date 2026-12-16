# CHES Tender Radar (daily) — build plan

> Historical design document from 10 Nov 2026. It is kept because the reasoning is still right. Where it says Gemini or `agy`, read "the model call": the one function that makes it is `tradar/gemini.py`, and `RADAR_LLM=claude` (the default in this repository) sends every call through the `claude` command instead. Where it says the "alert chat", that is whichever channel is set in `~/.radar.env` (Telegram, a WhatsApp bridge, or the outbox file).

Written 10 Nov 2026. Owner: the operator. Status: PLAN, reviewed once (section 9), build follows section 10.

## 1. What it must do (end result first)
Every day, without the operator doing anything:
1. Look at every place a tender CHES could apply for might appear (2 aggregators by keyword, 70 notice-board pages, plus a hand list of captcha portals he checks himself).
2. Find only what is NEW since yesterday.
3. Decide, with two separate Gemini passes plus hard rules in Python, whether CHES can apply.
4. Send ONE WhatsApp message to the alert chat: what is ready, what is worth a shot, what closes soon, and one health line proving the radar ran.
5. If anything breaks, say so loudly on WhatsApp AND Telegram. Silence is never "all fine".

## 2. Lead grades (the thing the operator asked about)
Computed in code (final_leads.py logic, ported):
- **A = "ready on paper"**: stated place is a home state (Delhi, Haryana, UP, Rajasthan, Punjab, Chandigarh, Uttarakhand, Himachal) AND the notice text itself invites NGOs/societies/trusts (or any agency for a service) AND the work is people-facing (awareness, camps, training, IEC, counselling, NGO selection/empanelment) AND 5+ days left AND under Rs 1.5 crore.
- **B = "worth a shot"**: home state and people-facing work, but NGO eligibility is not stated or unclear, or fewer than 5 days left. Also every lead found on a notice board whose document the radar has not yet opened (page leads are capped at B).
- **C = "stretch"**: stretch states (J&K, Ladakh, MP, WB, Gujarat, Bihar, Jharkhand, Chhattisgarh), pan-India, or weaker fit.
- **FCRA-tagged**: foreign-funded buyers (INGOs, foreign govt agencies). Shown in their own section, never dropped. UN agencies tagged "exempt (CA to confirm)".
- **Outside footprint** (Maharashtra, Odisha, Kerala, Karnataka, Assam, Telangana, Tamil Nadu, Tripura, Andhra, Sikkim, Arunachal, Goa, ...): counted in the health line, listed in the day file, not pushed.
- "A" never means certain. Facts only CHES knows (Darpan ID, GST, FCRA, past experience) are confirmed by Raghav Bhaiya.

## 3. Cadence (decision: daily, one run, catch-up built in)
Why daily: tender windows for NGO calls are often 5-15 days. A weekly run loses up to 7 of them; twice a week loses up to 3-4 and still misses short windows. Daily costs almost nothing extra: fetching is free, and Gemini reads only NEW items, so total Gemini volume is set by how many tenders appear, not by how often we look.
Scheduling (launchd, `com.claudeos.ches-tender-radar`, separate from the CSR radar `com.claudeos.ches-radar`, which is not touched):
- Fires every 30 min while the Mac is awake (same proven pattern as the CSR radar).
- A tick runs the full pipeline only if: no successful run today AND time >= 07:00 AND last attempt was > 25 min ago AND < 4 attempts today.
- Sleep or shutdown just means the first tick after wake does the day's run. A gap of more than 30h is announced in the message ("offline N days; everything still open was swept").
- Weekly-cadence sources (26 dormant boards) run on Mondays only.
- Lock file prevents two runs at once.

## 4. Pipeline (every step is a script; node by node, each testable alone)
Folder: `csr-scraper/tender-radar/`. Gemini = `agy` Flash (gemini-3.8-flash-medium, plan mode, JSON out, quota-aware). Python does fetching, diffing, rules, quote checks.

| # | Step | Tool | Output |
|---|------|------|--------|
| 0 | Gate: lock, "ran today?", gap note | Python | go / skip |
| 1 | Fetch aggregator keyword sweeps (TenderDetail 50 kw x pages 1-2, BidAssist 50 kw x pages 1-3, 1 s apart, stop on 429) | Scrapling Fetcher | cards |
| 2 | Fetch notice-board pages (daily list + Monday list; plain HTTP, real-Chrome fallback only for the 12 that need it) | Scrapling | page text |
| 3 | Diff: new card ids vs state; new lines vs last snapshot (noise lines stripped) | Python | new items |
| 4 | Aggregator detail pages for new cards that pass step 5 | Scrapling | authority, location, value, EMD, closing |
| 5 | First pass: Gemini labels each new card (type, ngo_can_bid, fit 0-3, needs_fcra) in batches of 25 | agy | labels |
| 6 | Page leads: Gemini labels only the NEW lines (type, ngo_can_bid, exact quote); Python checks quote exists | agy + Python | notices |
| 7 | Hard rules in code: India, not closed, services not goods/works/IT/manpower, value cap, geography tier from stated place, dedupe | Python | candidates |
| 8 | Second pass: sceptical Gemini reviewer sees full facts, must argue why CHES cannot win | agy | critic verdicts |
| 9 | Rank A/B/C (rules in section 2), FCRA tag, GeM flag, closing-date mismatch flag | Python | leads |
| 10 | Persist: state, leads ledger, day file (HTML + JSON), backup | Python | files |
| 11 | Message: build, send WhatsApp (Telegram fallback, outbox retry) | Python | message |
| 12 | Health: evaluate every source, heartbeat, alerts | Python | health line |

## 5. State and data safety (the operator's coding principles: data loss > crashes > bugs)
- `data/state.json`: seen aggregator ids (with first_seen, closes), last text of every watched page, lead ledger (first_seen, grade, closing, status), pending queue, per-source health history. Written atomically (temp file + rename), daily backup kept 14 days, one writer (the runner under the lock).
- Raw fetched pages saved per day under `data/runs/<date>/` (never deleted automatically).
- An item is marked "seen" only AFTER it has been judged. Gemini down, quota out, or crash mid-run = item stays in `pending` and is retried next tick. Nothing is ever lost to a failure.
- First run seeds state from today's research (3,581 aggregator cards from the 8 Nov sweeps, 167 page snapshots from 8 Nov, 56 ranked + 8 foreign leads) so it does not flood the operator with old items. Known leads still appear in the "closing soon" digest.

## 6. The WhatsApp message (one per day, up to 3 parts)
```
TENDER RADAR  Tue 11 Nov
Ran 07:42 · TD 391 cards (+14 new) · BA 188 (+9) · 44/44 daily sites ok · 0 problems

READY ON PAPER (A) 1
 1. <what it is, 1 line>
    <buyer> · <where> · closes 21 Nov (11 days) · Rs 12L · NGO allowed
    Why: <fit>   Check: <top risk>   Link: <url>

WORTH A SHOT (B) 3  ... same shape, shorter
STRETCH (C) 4  ... one line each, max 8
FOREIGN-FUNDED (FCRA) 1 ... one line each
CLOSING IN 3 DAYS OR LESS ... open A/B leads, one line each
Outside footprint today: 6 (in the file)
Check by hand today: 13 captcha portals -> <Google Doc link>
```
- Full detail (rules, risks, original link) goes in `data/runs/<date>/today.html`, attached as a document when there is at least one new A or B.
- If nothing new: the heartbeat still goes ("no new leads, radar healthy").
- Closing-date reminders: no tracking of what he is "working on" (the radar cannot know). Instead a stateless line lists every still-open A/B lead closing within 3 days. No per-lead reminders.

## 7. Health and silent-failure defence (ideas from the web, adapted)
Sources of the ideas: scraper-monitoring guides (relative baselines, canary records, unique-id high-water marks, dead-man heartbeats): [shifter.io](https://shifter.io/blog/how-to-monitor-a-web-scraping-pipeline), [dev.to schema canary](https://dev.to/0012303/http-200-is-a-lie-a-30-line-schema-canary-for-source-drift-4m74), [dev.to 50 rows of 4000](https://dev.to/0012303/your-scraper-collected-50-rows-there-were-4000-5bo4), [dead-man's-switch ADR](https://jerdaw.github.io/waittimecanada/adr/0006-dead-mans-switch-monitoring/); launchd sleep behaviour: [Apple forum](https://developer.apple.com/forums/thread/815034), [launchd-dev](https://lists.macosforge.org/pipermail/launchd-dev/2009-June/000540.html); free alert channels: [pagecrawl](https://pagecrawl.io/blog/india-government-tender-monitoring), [CPPP overview](https://www.cbse.gov.in/cbsenew/documents/CPPP_Overview.pdf).
Checks, per source and per run:
1. **Heartbeat = the message itself.** Every run day produces a message, even with zero leads. No message by 09:30 = the radar is down (Mac off, bridge down). Telegram carries a second copy of any failure (it does not depend on the WhatsApp bridge).
2. **HTTP 200 is not success.** A page counts as failed if it is a captcha / "Access denied" / "Just a moment" / empty shell, or text length < 50% of its own 7-run median.
3. **Relative baselines**: aggregator cards today vs 7-run median (alert if < 50%); parsed cards vs the aggregator's own "N tenders" total (alert if total > 0 and parsed = 0, meaning the layout changed).
4. **Canary**: TenderDetail keyword "awareness" and BidAssist keyword "NGO" must each return >= 10 cards; if not, it is a parser/layout failure, not "no tenders today".
5. **Consecutive failures**: a source failing 2 days in a row is named in the message with its last-good date.
6. **Gemini health**: quota or JSON failures list how many items are pending; items pending > 2 days are pushed anyway as "UNREVIEWED".
7. **Crash**: any uncaught exception sends WhatsApp + Telegram with the traceback tail, state untouched.
8. **Bridge down**: message goes to Telegram and into `outbox/`; resent on the next tick when `/health` is 200; macOS notification as last resort.
9. **Gap notice**: first run after > 30h offline says so.

## 8. The hand list (captcha portals)
13 NIC captcha portals + 3 that did not load + 21 other sites to open yourself, written into a Google Doc "CHES tenders: sites to check by hand daily" (private, in the operator's Drive via gws), with the Advanced Search link, suggested search words, and a "set Published date to last 2 days" tip. The Doc link is sent to WhatsApp once, and repeated as one line in the daily message. Not scraped, never bypassed.

## 9. Devil's advocate: what could go wrong, and what the plan does about it
1. **Mac asleep or off at 07:30.** launchd may or may not run a missed job at wake (not guaranteed, [Apple forum](https://developer.apple.com/forums/thread/815034)). Fix: tick every 30 min + "ran today?" guard + gap notice. Residual risk: a tender opened AND closed entirely inside an offline gap is missed. Option for the operator: `sudo pmset repeat wakeorpoweron MTWRFSU 07:20:00` (needs his password; I will not run it). Later option: move fetch+diff to a VPS, keep judging on the Mac.
2. **Gemini says yes too easily (already seen).** Two separate passes, quotes checked in Python, hard rules in code, A needs the reviewer's "NGO allowed", page leads capped at B, the operator reads everything.
3. **An aggregator changes its HTML.** Parse returns 0 and nobody notices. Fix: canaries, baseline vs own history, parsed-vs-stated-total check (section 7).
4. **Aggregator dates are wrong** (BidAssist said 12 Dec, real notice said 21 Nov). Fix: detail page is the source of truth, mismatch flagged, message says "verify on the original".
5. **Aggregators do not carry everything** (NGO calls often sit only on department pages or in the news). Fix: notice-board channel + hand list. Extra idea (the operator's action, I cannot create accounts): subscribe CHES's email to the free alert emails of CPPP and one aggregator as a redundant second channel.
6. **First-run flood.** Fix: seed state from research; message caps (max 6 A/B, 8 C, rest "+N in file"); noise-line filter on pages.
7. **WhatsApp bridge down or session dead.** Fix: Telegram fallback, outbox retry, macOS notification, `/health` check before sending.
8. **State corruption or crash mid-run.** Fix: atomic writes, backups, "seen only after judged", pending queue, lock file with stale-lock timeout.
9. **real-Chrome or `agy` fail under launchd** (no shell env, different PATH). Fix: absolute paths, explicit env, and the build includes a real `launchctl kickstart` test, not just a terminal test.
10. **Gemini quota.** Daily cap (150 cards, 40 critic leads), home-state leads first, rest queued; quota-reset waits up to 6 h, otherwise item pending and health line says so. Moderate use rule (Gemini ~68% used on 4 Nov) respected: only new items are ever sent.
11. **Aggregators block us.** ~250 polite requests/day (1 s apart, randomised order, stop on 429, back off). Daily keyword depth reduced to pages 1-2/1-3 (research sweep used 3/5).
12. **Radar hides good leads outside the footprint.** Fix: unknown-place and pan-India stay in (tier 0); out-of-footprint is counted daily and saved, so volume is visible and the footprint can be widened in one line.
13. **Two bots in one WhatsApp group** (CSR radar already posts there). Fix: every tender message starts "TENDER RADAR"; CSR radar untouched.
14. **"A" read as certain.** Fix: wording "ready on paper", plus the standing line "Raghav Bhaiya confirms Darpan / GST / FCRA facts".
15. **Silent decay.** A scraper can pass every run while its yield slides. Fix: 7-run median baselines and a weekly yield line (Mondays).
16. **Reminders for leads he is working on.** Cannot be known, so dropped; replaced by the stateless closing-soon list.
17. **Page diff noise** (visitor counters, "last updated"). Fix: normalisation + ignore patterns + require new line to carry a link, date, or deadline word.
18. **Duplicate alerts** across days or across the two aggregators. Fix: sent ledger keyed on normalised (what, place, closing) as in final_leads.py; same lead never sent twice; changed closing date is flagged once.
19. **Secrets and privacy.** Telegram token read from `~/.zprofile` (never logged); lead data stays local; Doc is private and holds only public portal URLs.
20. **Time zone / date bugs.** Mac runs IST; all dates compared as local calendar dates; tests cover day-boundary cases.

Changes made to the plan because of this review: seen-after-judged + pending queue; first-run seeding; multi-tick idempotent schedule; caps; page leads capped at B; always-send heartbeat; parsed-vs-stated-total check; real launchd test.

## 10. Build order (each step tested before the next)
1. Core: config, atomic state, Gemini wrapper, notify (WhatsApp/Telegram/outbox), health.  Unit tests.
2. Aggregator channel: fetch + parse + diff.  Test on live pages, compare with 8 Nov cards.
3. Page channel: fetch (plain/chrome) + diff + noise filter.  Test against 8 Nov snapshots.
4. Judging: first pass, page-lead pass, detail fetch, critic.  Test on 10 real new items.
5. Rules + rank + render (ported from final_leads.py), check it reproduces today's A/B/C on the seeded set.
6. Runner: gate, lock, pending queue, message builder.  Dry run (no send) and read the message.
7. Hand-list Google Doc via gws, link into config.
8. One real send to the alert chat, then install the launchd job and prove it fires with `launchctl kickstart`.
9. Log decisions, update memory and vault map.

Deferred (with trigger): read the notice document for page leads so they can reach A (build when page leads start appearing in the daily message and the operator asks "is it really open to NGOs"); weekly yield report; VPS move (trigger: Mac misses 2+ days in a month); "reply WORKING <id>" to track leads (trigger: the operator wants per-lead reminders).
