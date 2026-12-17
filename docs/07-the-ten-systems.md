# The ten systems

Everything Blaxify built for CHES between August and December 2026, with where it lives and what state it was in at handover (16 Dec 2026). "Not in this repo" means the thing exists but belongs to CHES's own accounts.

| # | System | What it does | Where | State at handover |
|---|---|---|---|---|
| 1 | **Cold-email engine** | 4-step plain-text emails to CSR contacts through Instantly, sent from 6 mailboxes on 3 domains (25 a day each). Open tracking off. | `email-tools/`, `skills/cold-email-pipeline` | Campaigns stopped. 4,915 emails sent by 18 Nov. Mailboxes active with warmup on. |
| 2 | **Reply desk, bounce guard, slot watch, daily report** | Four background jobs around the campaigns: draft answers to replies, block bouncing domains, watch free slots, one daily report. | `email-tools/reply_desk`, `bounce_guard`, `slot_watch`, `daily_report` | Switched off on 10 Dec. Replies now sit in the Instantly inbox, so a named person must read it. |
| 3 | **Lead data and registry** | Everyone searched or contacted is logged so nobody is bought or emailed twice. Blocked-domain list and void-company list. | private data pack | Complete up to the last campaign. Third-party contacts: keep restricted. |
| 4 | **Lead sourcing method** | MCA CSR filings (about 12,443 non-PSU companies in 5 states) to Apollo people search to Reoon email check to cleaning to load. | `email-tools/lead_build`, `skills/cold-email-lead-sourcing` | Documented and repeatable with the three accounts. |
| 5 | **LinkedIn system** | A read-only research method and a full playbook (profile, content pillars, warm outreach, safety limits) for LinkedIn growth. It was in its **building phase**: researched and designed, a search method built, never run as a campaign for CHES. | `docs/05-linkedin.md`, `skills/linkedin-playbook` | In building. Blaxify's own LinkedIn research is included for CHES to adapt. |
| 6 | **Website** (chhavisociety.org) | A static site on Netlify with a contact form and a brochure link. | Not in this repo (CHES's Netlify) | Live. Credentials page still needs the full list from CHES. |
| 7 | **Daily tender radar** | Finds tenders, EoIs and CSR calls every day, judges them for CHES, sends one message plus a PDF. | `radar/`, `skills/radar-operations` | Live on a Mac until 14 Dec 2026, but the Mac slept and the battery ran flat: last full run 10 Dec. Packaged here to run on a server. |
| 8 | **Factory first-aid and fire-safety training campaign** | The same cold-email machine pointed at factories with 50 to 500 workers in NCR. | `skills/factory-training-campaign` | Paused 10 Dec after wave 1 (started 4 Dec). 450 of 845 verified leads loaded; 2 replies waiting for a human answer. |
| 9 | **Proposals, tenders and document library** | Filed CSR proposals and EoIs, a Drive master folder of registration, financials, track record, photos and submissions. | CHES's Drive (not in this repo) | Complete to 8 Dec. Copy it into a CHES-owned Drive. |
| 10 | **Bid method** (`csr-tender-engine`) | How to qualify, price, write and review a CSR bid. About 70% of a proposal is reusable. | `skills/csr-tender-engine` | Reference. Complete. Built from four real bids. |

## How they connect

```
      (1,3,4) find and email CSR people ----> replies (2) ----> concept note / proposal (10)
                                                                       ^
      (7) radar finds tenders and calls  ------------------------------'
                                                                       |
      (8) same machine, new offer                       (9) proofs and past bids feed every proposal
      (5) LinkedIn warms the same people (planned)
      (6) the website is what a prospect checks before replying
```

The moat is not any single tool. It is that the pieces share one registry of who was contacted, one facts file of what CHES can truthfully claim, and one set of rules about never inventing proof.
