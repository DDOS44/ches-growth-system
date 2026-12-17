# How the radar was built, round by round

Read this when you need to know **why** the radar behaves as it does before you change it. Every rule below has a line in `radar/RULES.md` and a test. The original design is `radar/PLAN.md`. Dates are 2026. The test counts are the suite size at the end of each stage (38 on 20 Nov, 524 now).

## What it is for

CHES wins work when it sees an opportunity in time and judges it honestly. Tender windows for NGO calls are often 5 to 15 days. A weekly look loses up to 7 of them; a daily look costs almost nothing extra because fetching is free and the AI reads only what is new. The design goals, in the order they were set:

1. **High recall, hard gates.** Score everything; push only qualified items to a person's phone.
2. **Never silent.** One message a day even with zero leads, so silence means the radar is down. If anything breaks, say so loudly on two channels.
3. **Nothing is dropped without a record.** A lead may be removed only by a named, quoted rule.
4. **Shoot the shot.** A near-miss is shown with what is met and what is missing; only *obvious* mismatches are killed.
5. **Read the issuer's own document**, not the listing.

## Timeline

| Date | Stage | What changed and why |
|---|---|---|
| 10 Nov | **Build** | Plan and first build: two aggregators by keyword (TenderDetail, BidAssist), about 70 notice-board pages, a hand list for captcha portals. Two AI passes (label, then a sceptical critic) plus hard rules in Python decide the grade. One run a day after 7 AM, up to 4 attempts, 25 minutes apart, so a sleep or outage only delays the day's run. A lock file stops two runs at once. |
| 12 Nov | Handoff | First end-to-end validation. A Rs 1.5 crore value cap that came from an old facts file, not from a decision, was removed: value is shown, never used to reject. |
| 15 to 17 Nov | **The hang** | A run stuck for 26 hours inside a browser fetch with no timeout and blocked every following day silently. Fixes: a hard timeout on every browser call, a wall-clock watchdog for the whole run, a stale-aware lock (a lock older than N hours with a log that has stopped moving is broken, loudly), kill the whole process tree. Also proven: the 13 "captcha" government portals are **not** closed; only the search form and the document downloads need a captcha. The "tenders by organisation" list pages are open, so the radar reads them without solving anything. |
| 19 to 20 Nov | **Audit, clash report, rebuild** | A read-only code audit found about 40 problems and a clash report found 35 places where two rules could contradict each other. The audit verdict: the safety scaffolding is real (atomic state save, save before send, kill the process tree, wall-clock watchdog, a facts file with sources, golden tests from real tenders, a drop log); the weak layer is every regex that reads messy human text (sentence splitting, money, dates, state names). The worst: "Rs. 5 Crore" (dot, space, digit) split the sentence so turnover clauses written that way were never evaluated. Every test fixture wrote "Rs 5 crore", which is why the tests stayed green. Outcome: a **rule registry with precedence** (`RULES.md`), 30 golden tests from real tenders, a "test every fix" law, and the clash-safety system. |
| 20 Nov | **Round 2** | Decisions that define the radar today: the **sceptic never deletes a lead** (it can grade it C with its reason shown); the **only kills are obvious ones**, computed in Python with the quoted clause (turnover at least 5x CHES's best audited year, a bidder type CHES can never be, five or more years in a state where CHES has no work and has never done that kind of work anywhere); **near-misses are shot, not failed** ("criteria met X of Y"); "only partners already empanelled with X" is a tag, not a kill; an **open empanelment call** gets its own "get on the list" section; a suspected **job ad** is dropped only if the model confirms it **and quotes lines that exist word for word on the page**; GePNIC e-procurement portals are read **twice a week**. Facts moved into one file read only through `facts.py`. |
| 20 Nov | Facts fix | The audited FY24-25 figure was wrong in the facts file (built from an early version of the instructions). Corrected from the CA-certified scan, and a test now fails if a fact is hard-coded anywhere outside the facts file. |
| 20 Nov | **Step 8b** | The government e-procurement card channel: one session per portal, all organisations, sub-organisations to depth 3, follow the next-page link, cap per run. Pre-filter before any AI call: home and Hindi-belt states only, services not goods or works, still open, title must carry a service word, at least `MIN_DAYS_FOR_LEAD` left (never spend the cap on tomorrow's tenders). |
| 23 Nov | **Rounds 3 and 4** | A morning WhatsApp failure led to plain-language failure alerts (network trouble is told only on the last attempt of the day; a crash says "radar crashed: <error>"). A GeM bid whose real terms were inside the attached PDF taught the rule to read attachments. A false "OBVIOUS NO" on a swachh-bharat IEC tender (wrongly read as manufacturer-only) was fixed and re-graded. |
| 25 Nov | **Round 6: opportunity radar** | From a tender radar to an opportunity radar: (1) switch the model and make the level per job (low for labels and dedupe, medium for most, high only for long reasoning: "don't always use it on high"); (2) **company CSR routes** (open forms, portals, emails) watched weekly, login portals watched only on their public pages, never logged in; (3) **schemes and foundations**; (4) a **web discovery engine** with a vocabulary mined from real data, not guesses; (5) a new reader-focused daily report. |
| 2 Dec | **Rounds 7 to 10** | NIC took every GePNIC portal down for maintenance: the radar now records `maintenance` and shows one line instead of nine failing ones. Search through a real browser (Google, then Bing, then Brave, with long random gaps, stopping at the first captcha or 429, never solving one). Plain-text and PDF card reports rebuilt after the first format was rejected as written for the maintainer, not for the person who applies. GST alone became a note, never a gap or a downgrade. AI image reading was added for scanned notices (scoped to Apply and Check leads). Every file type is read, failed reads are retried every day, a failing site must not go dark for weeks, second routes are tried when an aggregator hides the document. 288 to 432 tests. |
| 3 Dec | **Round 11** | "Registered contractors" is not a PASS; the portal-down note was restored to the radar line; "place not stated" when the place was known. 488 tests. |
| 10 Dec | Last full run | 29 model calls, 11:04 AM. The laptop battery then ran flat; nothing ran 11 to 13 Dec. |
| 14 Dec | Live until here | The radar stayed scheduled and live until 14 Dec; that day's 1:41 PM run was skipped because the Mac was asleep. |
| 16 Dec | **Round 12: this repository** | The radar was made portable: `RADAR_LLM=claude` sends every call through the `claude` command (the original used Gemini through the Antigravity CLI); platform guards for Linux and Windows; setup and schedule scripts; a synthetic facts file so the tests run with no private data; an English word list shipped for OCR garbage detection (Linux has none by default). Verified on Ubuntu 24.04 with Python 3.12. |
| 16 Dec | **Round 13: choice of delivery** | The operator picks where the daily message goes with `RADAR_NOTIFY` (email, Telegram, WhatsApp or a mix). Email by SMTP with a checked TLS certificate and PDF attachments; Telegram documents; a message that finds no working channel waits in `data/outbox/` and is resent. With `RADAR_NOTIFY` empty the old order is unchanged. 9 tests; the suite is 533. |

## The rules that matter most (and the incident behind each)

| Rule | Incident |
|---|---|
| A hard timeout on every external call and a wall-clock watchdog | The 26-hour hang (15 Nov) |
| The lock is stale-aware | The same hang blocked every later day |
| State is saved atomically and **before** a message is sent | So a crash never causes a duplicate send or a lost lead |
| The critic never deletes | A critic marked a legitimate NGO call "cannot apply" and it vanished with no record |
| Kill only on an obvious, quoted clause, in Python | Regexes reading messy text silently misjudged tenders |
| Turnover kill is 5x the best audited year, computed from facts | A literal figure in code went stale |
| One facts file, each fact with its source document | A wrong FY24-25 figure shipped for a day |
| Never solve a captcha, never log in, never register | Portal terms and account safety |
| Read the notice, not the listing | Listings truncated an 8-section RFP that had 15 sections and four annexures with the budget ceiling |
| Take location from the document | A listing said "India"; the RFP said Gurugram |
| Hindi and English search words come from real data | Guessed words found nothing |
| A source gone quiet must be retired or fixed, not left red | Sites went dark for three weeks unnoticed |
| Plain, honest failure alerts | "FAILED" alone told the reader nothing |

## Known limits (stated plainly)

- The radar cannot read the captcha portals; a person checks `config/handlist.json` monthly.
- It does not read what is behind a login. Application forms are done by hand.
- The Hindi and Marathi scan reader depends on the AI image pass; it can still mis-read.
- A source can be wrong for one run and right the next; the "failing 3 or more days" rule exists for that.
- Token use per run was never measured (it logged call counts only). Measure in week 1.
- Run times seen: 33 minutes (1 Dec) to 2 hours 22 minutes (3 Dec).
- It took 11 build and fix rounds in three weeks. Treat it as a service with an owner, not a finished program.

## Where the full record is

`radar/RULES.md` (every rule with its test), `radar/PLAN.md` (original design, historical), `radar/PROMPTS.md` (the standard for every AI prompt: what it is given, the output shape, the quote-or-drop rule), `radar/tests/` (the incidents as golden tests). The 17 build prompts and the clash and audit reports belong to Blaxify's records; ask Blaxify if a specific one is needed.
