> **Worked example, not a CHES plan.** Written in Oct to Nov 2026 for Blaxify's own LinkedIn account (an AI-automation agency selling to recruitment firms). The platform facts, safety limits and method transfer to any account; the audience, offer and examples do not. Adapt them for CHES (funders, CSR heads, foundations). Personal details were removed.

# Blaxify LinkedIn Strategy (v1, 2026-10-30)

Method: mechanism first, then creator consensus, then first-principles check, then live tests (see thinking-framework #10 in the vault).
Supersedes the playbook parts of `linkedin-system.md` (the ban-risk analysis there still stands).

Raw material lives in `research/linkedin/`:
- `algo_truth.md`: sourced algorithm and limits ledger (Gemini-built)
- `consensus.md`: 871 tactics from 61 videos / 48 channels, clustered and tagged
- `icp_research.md`: ICP frameworks + candidate scoring (Gemini-built)
- `selected.tsv`: the 50 chosen videos

---

## 0. How much to trust this

| Layer | What it is | Trust |
|---|---|---|
| Algorithm facts | Gemini read LinkedIn engineering papers, exec statements, big datasets | Medium. I have NOT re-verified each number. Gemini tagged several tool-vendor claims (Taplio etc.) as "official". Treat vendor-sourced limits as vendor-grade. |
| Creator consensus | 3+ channels agree | Medium-low. Many sell LinkedIn services or courses, most "own_data" is self-reported, and several cite the same van der Blom report. |
| Single-creator ideas | 535 of ~620 clusters | Hypotheses, not facts. |
| ICP scores | Gemini's judgment, not data | Directional. |

Only 40 clusters reached 3+ channels. That is the useful core. Everything else is a thesis to test.

Numbers I'm building on and want spot-checked before we rely on them: Qwen3-0.6B profile embeddings (reported), 97% pod-detection accuracy (reported), "August 2026 comment-ranking update" (reported), 18-hour second-post cannibalisation (single source).

---

## 1. What the platform rewards (mechanism + consensus both agree)

1. **Interest graph, not network.** Initial distribution to your connections fell 70% (2024) → 54% → 10% (2026). Interest-matched distribution rose 5% → 50%. LinkedIn also says it boosts accounts with fewer connections. A small account is not doomed.
2. **Profile = topic fingerprint.** Headline (220 chars), About (2,600) and experience titles are parsed to decide who sees your posts. A profile that does not match your posts caps reach. 25 channels say "rewrite the headline to the outcome for your ICP".
3. **Dwell time.** The first 2–3 lines decide whether people click "see more". Predicted short dwell is a negative signal.
4. **Golden hour.** Reply to every comment in the first 30–60 minutes. Reported +64% comments and 2.3x views.
5. **Saves > comments > reposts > likes.** Save about 4x a like, comment about 2x, instant repost under 1x. Optimise for saves: frameworks, checklists, teardowns people keep.
6. **Cadence 3 posts/week** (2–4 range). Daily posting is a minority view and the data disagrees with it.
7. **Format.** Document carousels lead (reported 7% engagement, 7–12 slides, 25–50 words per slide). Short vertical video under 60–90s gets its own feed. Plain text is fine for stories. Polls are mostly dead (exception only for 50k+ accounts).
8. **No links in the post body** (reported 25–68% reach cut). Put the link in Featured or the profile.
9. **Suppressed:** engagement pods, generic AI comments, self-liking your own post and self-comment seeding, engagement bait ("comment YES"). Suppression is silent.

Contradictions the data resolved against the creators: daily posting, pods/masterminds for early engagement, first-comment link trick, horizontal video, "notes on every connection request" (free accounts get about 5 personalised notes a month), high outbound volume (40/day, 250/week).

---

## 2. ICP (STATUS: v1 AGREED 1 Nov 2026, see memory project-blaxify-icp; analysis below is the earlier proposal)

> Superseded as the working starting point by the founder's own locked-ICP note (vault `AI/blaxify/recruitment/trojan-horse-thesis-and-super-recruiter-icp.md`, 24 Oct): the "Super-Recruiter". ICP is being decided jointly. Search the research index before changing this.

**Who:** owners of small recruitment agencies (1–15 recruiters), niche desks (IT, finance, healthcare, construction, exec search).

**Why this and not "anyone who buys AI":**
- 4 channels say hyper-narrow first, expand after dominance.
- Non-ICP clients cost delivery capacity and churn (3 channels).
- Your call data and proof, your 60-problem list and your 90 agencies are all recruitment. Starting wide throws that away.
- Recruiters are among the most AI-curious and most LinkedIn-native buyers. Staffing & Recruiting is the best-performing vertical on LinkedIn outreach (36.5% acceptance, about 2x average, Expandi 13.2M requests, vendor data).
- Your "sell AI stuff to people" goal is served by the topic, not the audience: posts about AI systems you build will also attract other business owners as a side effect.

**Geography is the real decision.** Gemini scored UK/US/AU boutique owners 4.2–4.3 and Indian boutique owners about 4.25. They tie on its scoring, but its own detail is the tiebreaker:

| | India owners | UK/US/AU owners |
|---|---|---|
| Can pay | ₹25–50k/mo cap | $1.5–3.5k/mo is routine |
| Time to case study | about 14 days | 21–30 days |
| Your channel | cold calls already cover them | LinkedIn is the cheapest way to reach them |

Your own arithmetic: ₹3L MRR = 2 international clients or 20 Indian ones.

**My proposal (not a decision):**
- LinkedIn's job is the **international** pipeline (UK first: English-speaking, large boutique market, accepting of remote vendors; US and AU second).
- India owners are warmed on LinkedIn only as a side effect of calls ("connect after every call").
- Proof from India clients (case studies with exact numbers) feeds the international pitch.

**Validate in 30 days (don't trust the table):** track acceptance, reply and booked-call rate by segment. Compare UK vs India, and IT staffing vs generalist agencies. Keep the segment with the best reply rate per 100 connection requests.

---

## 3. Day 0 to day 90 (the "new person with a phone" playbook)

### Day 0 (1–2 hours, no posting yet)
1. Write the ICP sentence: "I help [recruitment agency owners] [get X] by [Y]."
2. Rewrite the profile (section 4). Profile before outreach, always.
3. Follow 20–30 recruitment-agency owners and 10 AI/operations creators. This also trains your feed toward your topic.
4. Export your warm list (phone contacts, email, Instagram/WhatsApp, past clients, college, family contacts, Saraev-community people). Three channels do this first.

### Days 1–7: warm-up
- Connect with people who already know you: 5–10 a day, aim for 50–100 total. High acceptance builds trust.
- Comment on 5–10 posts a day from your followed list (section 6).
- First post around day 3–5: your origin/journey post (single-source advice, but you have a real story).

### Weeks 2–4
- 3 posts a week.
- Start ICP connections, warm-first: comment on their post a few days before connecting (45–65% acceptance vs 28.5% cold, vendor data).
- DM only after they accept (section 7).
- Same-day connect after every non-hostile cold call.

### Day 30 check (my targets, not sourced)
- 150+ connections, 10+ posts, acceptance 40%+, 5+ real conversations with ICP owners, at least 1 call booked from LinkedIn.
- If acceptance < 25% or any warning: stop connecting for 7 days.

### Days 31–90
- Double down on the pillar and format with the most saves and ICP comments.
- Add video/voice-note DMs (section 7).
- Run the tests in section 9.
- Month 2: decide what to scale.

---

## 4. Profile (do this first)

- **Headline** (outcome for the ICP, one word you own): e.g. "I build AI systems that take screening and follow-ups off recruiters' plates | Founder, Blaxify". Final wording is yours.
- **Photo:** smiling, clear eyes, distinctive background (8 channels).
- **Banner:** a billboard. Offer in one line plus one real number or proof (10 channels).
- **About:** problem you solve for recruiters → your story → what to expect from your posts. Short lines (7 channels). Replace the generic n8n/Make framing.
- **Featured:** slot 1 = booking link / free audit, slot 2 = a downloadable teardown or screening demo (6 channels).
- **Experience:** embed demo videos or workflow screenshots under the Blaxify role (5 channels).
- **Test:** repeat the same offer in banner, headline and Featured slot 1 (single-source).

---

## 5. Content

**Positioning:** AI systems for recruitment agencies, built in public. Claude Code is how, not what.

**Four pillars (4 channels agree on 3–4 archetypes):**
1. **Field notes from calls.** Real objections and numbers (anonymised). Open with a literal sales-call objection in quotes, then take it apart (3 channels). Your proprietary asset.
2. **Build logs.** Screen recordings or carousels of systems you build. Show failures too (5 channels on build-in-public).
3. **Money-leak teardowns.** One recruiter pain from your 60-problem list and how it gets fixed. Carousel format, built to be saved.

**Rules:**
- 3 posts a week, at least 18 hours apart. Mix: 1 carousel, 1 story/text, 1 build log or short video.
- Hook = a specific claim with a non-round number. No "excited to share". Lines 1–2 carry the point.
- Short lines, plain words, no corporate jargon.
- Write in your voice. Specific details, self-correction and unresolved complexity are the human signals (your own content research). You write the hook and the specifics; Claude structures.
- No link in the body. No hashtag stuffing. No self-liking or self-seeded comments.
- Stay online 60 minutes after posting and reply to every comment.

---

## 6. Commenting

- **Volume:** 10 a day by hand, not the 30 some creators claim. It's about 30–40 minutes.
- **Targets:** your ICP owners first, then 10–15 bigger voices in recruiting and AI ops.
- **Quality:** 10+ words that add a fact, a number or a real question. No "Great post", no emoji-only.
- **Timing:** within the first hour of their post when possible.
- **Why:** comments pull profile visits from exactly your ICP; it's the cheapest growth for an empty account.

---

## 7. Connecting and DMs

**Connection request:** blank or minimal after you've commented. Do not pitch in the note (4 channels). Save the ~5 monthly personalised notes for top targets.

**Limits** (late-2026 vendor ranges, so stay under): weeks 1–2 about 30/week; until 200 connections or 3 months old about 50/week; later 70–100/week. Max about 15–20/day and under 10/hour. Withdraw invites pending over 3 weeks. Replies to "I don't know this person" hurt you most, which is why warm-first matters.

**DM sequence (7 channels: no pitch-slapping):**
1. On accept: a thank-you plus one diagnostic question about their desk. Example angle: "Which eats most of your team's time: screening, CTC/notice-period calls or post-offer follow-up?" (same menu question as the call pitch).
2. Day 3–7: give something free instead of asking for a call: a 60-second Loom or voice note on their agency, or a one-page teardown (5 channels on voice/video, 4 on free asset).
3. Follow up 3–5 times, every 3–7 days, with new value each time.
4. Then ask for a 15-minute call.

**Warm triggers:** people who liked, commented or visited your profile are the best DM targets (3 channels).

**Not for this account:** Sales Navigator scraping with your `li_at` cookie (Vayne etc., recommended by several creators). That is the fastest route to a restriction.

---

## 8. Daily loop (Claude, Gemini, you)

**Gemini (cheap, bulk):** prospect research from logged-out sources, creator post tracking, transcript and trend extraction, first drafts of comments.

**Claude (judgment, and your session):** once a day, read your feed and inbox read-only in your browser (low volume, spaced out). Produce:
- 8–10 posts to comment on: link, one-line summary, draft comment
- DM and connect-request replies drafted
- the next post draft when it's a post day
- your edits get saved to a comment/post style guide so drafts converge on your voice

**You:** edit, paste, send. About 20–30 minutes a day. Claude never clicks post/comment/connect/send.

---

## 9. Metrics and tests

**Track weekly:** acceptance rate, ICP share of connections, saves and comments per post (ICP share of commenters), profile views, DMs → conversations → booked calls. **North star: booked calls from LinkedIn.** Impressions and likes do not predict pipeline (5 channels).

**Tests (1–2 at a time, 2–4 weeks each, from the thesis list):**
1. Reply speed: respond to DMs within 60 seconds vs a 4-hour batch.
2. 12-word opener vs a 50-word diagnostic opener (need volume to read).
3. Carousel-only vs the 3-format mix.
4. Comment-to-DM lead magnet post (9 channels recommend it). **Caution:** it can collide with the engagement-bait filter. Run once, with a real asset, and watch reach.
5. 10 vs 25 comments a day, measured by profile views and accepted connections.
6. Segment test from section 2.

---

## 10. Do not do

- Pods, engagement groups, self-engagement tricks.
- AI-generated comments sent without your edit.
- Pitching in the connection note or the first DM.
- Posting more than once within 18 hours.
- Links in the post body.
- Automation tools or cookie-scraping on the main account.
- Daily posting because a creator said so.

---

## 11. Open items

- Spot-check the reported algorithm numbers listed in section 0.
- Which LinkedIn identity was used in the 30 Aug Chrome profile (separate account, you said). Confirm the main account has no automation history.
- Pick the UK vs India segment after 30 days of data.
