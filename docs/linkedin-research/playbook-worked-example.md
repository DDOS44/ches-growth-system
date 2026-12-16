> **Worked example, not a CHES plan.** Written in Oct to Nov 2026 for Blaxify's own LinkedIn account (an AI-automation agency selling to recruitment firms). The platform facts, safety limits and method transfer to any account; the audience, offer and examples do not. Adapt them for CHES (funders, CSR heads, foundations). Personal details were removed.

# LinkedIn System: research + playbook

Built 2026-10-07. Sources at the bottom. Vendor numbers are marked as such. Treat them as direction, not truth.

---

## 0. Starting position (checked 7 Oct, read-only, one page view)

- Headline: "AI Automation Specialist | Building agentic workflows with n8n & Make | Helping businesses 10x ops efficiency". It doesn't mention recruitment and is written for nobody in particular.
- Activity: a few comments, on posts by Nick Saraev, Tim Scheuer and Ryan Gomez.

---

## 1. How LinkedIn works now

**The ranker.** LinkedIn replaced its 5 separate retrieval systems with one LLM-based system (codename 360Brew, plus an Oct 2025 engineering paper on LLM retrieval). Posts and members are turned into embeddings in a shared space and matched by meaning, not keywords.

**The single most important number (van der Blom, 2026 report, 1.3M posts):**
share of a post's initial distribution that goes to your connections fell from 70% (2024) to 54% (2025) to **10% (2026)**. The interest graph went from 5% to 21% to **50%**.
→ Reach follows *topic*, not *network*. A post goes to people interested in what it's about, whoever they are connected to.

**Pipeline a post goes through:**
1. Quality gate (instant): spam / low quality / ok. It kills engagement bait ("comment YES"), recycled templates and obvious automation.
2. Test audience (first 60–90 min): a small sample of engaged connections plus people interested in the topic.
3. Engagement scoring: comments, saves, dwell time and replies.
4. Extended distribution: 2nd and 3rd degree connections plus interest clusters, sometimes for days.

**Signal weights (best available data, AuthoredUp, 621k posts):**
| Signal | Weight vs a like |
|---|---|
| Save | ~4x (strongest) |
| Comment | ~2x (the "15x" figure that circulates has no traceable source) |
| Threaded replies on your post | up to 2.4x more reach |
| Dwell time | separate model; *predicted short dwell = negative signal* |
| Like | 1x |

**What else the data says:**
- Your **profile affects post distribution**: headline, about and experience act as your "topic fingerprint". A vague profile caps reach.
- Replying to comments **within 30 min** gives +64% total comments and 2.3x views (van der Blom).
- Hashtags: no effect. 3–5 slightly hurt, 6+ hurt more.
- External links: reach drops reported at 25–68%. LinkedIn says links aren't penalised if the post stands on its own. Default: no link in the body.
- Formats: carousel/document posts get about a 1.45x reach multiplier (van der Blom). Polls are dead after the March 2026 "Authenticity Update".
- Overall: average views are down about 50% and follower growth down about 59% over two years. Posting volume is up 15%, so there's more competition.
- Actively suppressed: engagement pods (reported reach drops of 60–97%), AI slop, and automated comments. Suppression is silent: your connections still see the post, nobody else does.
- About 30% of comments in Apr–Jun 2026 were fully AI-generated. Van der Blom says about 80% of the comments he gets in the first minutes are AI. LinkedIn now ranks comments by relevance.

---

## 2. Detection and ban risk (security view)

### The detection stack

| Layer | What LinkedIn does | Relevance to Claude-in-Chrome on the account |
|---|---|---|
| **L1 Extension probing** | "Spectroscopy" script probes for **6,236 extension IDs** on every visit by requesting their exposed files (BleepingComputer confirmed). The list grew from ~2,000 (2025) to 6,236 (2026). | **Verified on your machine:** the Claude extension (v1.0.98, in Brave) exposes `accessibility-tree.js` and `agent-visual-indicator.js` to **all sites**, with a fixed path (`use_dynamic_url: false`). That is exactly the kind of file the probe detects. It's **not** in the public Feb 2026 list (2,953 IDs, checked). Whether it's in the current 6,236 is unknown. Assume it can be added any day. |
| **L2 Device fingerprint** | 48 device attributes, RSA-encrypted and attached to every API call in the session. | Links any second account from the same laptop to you. A fresh account doesn't escape a ban. |
| **L3 Behavioural biometrics** | HUMAN Security (ex-PerimeterX) sensor in a hidden iframe: mouse movement sampled every 200ms, plus keystrokes, scroll and touch. | **This is the big one.** Claude in Chrome clicks through the browser debugger: the cursor jumps to a coordinate with no movement path. Typing most likely arrives without a per-key human rhythm. It often navigates by URL instead of clicking. (Inference from how the tool works. I haven't seen HUMAN's model.) |
| **L4 Velocity/pattern** | Actions per day, uniform timing, profile-view bursts, search volume. | A documented case (Claude Code GitHub issue #80986): 25 profile visits with fixed ~2s waits through Claude in Chrome. A Reddit report: 200 agent profile visits, restricted within 48h. |
| **L5 Social signals** | Acceptance rate, "I don't know this person" reports, pending-invite pile, spam reports on DMs. | Accounts hit by invite limits averaged under 70% acceptance, per vendor data. |
| **L6 Content classifiers** | AI-comment detection and relevance ranking. In Feb 2026 LinkedIn's VP Product said it is acting on comments "posted… through a third party auto-script or a browser plugin without any human oversight or review." | Claude commenting as you is **named policy target #1**. |
| **L7 Legal (ToS 8.2)** | Bans bots and browser plugins used to "add or download contacts, send or redirect messages, create, comment on, like, share" posts. | Even if never detected, it's a breach. The consequence lands on your real identity. |

### How enforcement escalates
Warning / feature cap → temporary restriction + government-ID verification → permanent restriction. Because of L2, a permanent ban on your real name is effectively permanent for *you*, not just the account.

### Risk by action (the account as it is today)
| Action, done by Claude in your logged-in browser | Risk |
|---|---|
| Read your own profile/notifications, a few pages a day | Very low |
| Read a few prospect profiles/posts a day, spaced out | Low, not zero (L1 + L3) |
| Publish one post you wrote and approved | Low–moderate (one action, but L3 + ToS) |
| Like posts | Moderate (volume adds up fast) |
| Comment as you | **High** (L3 + L6 + named policy target) |
| Send connection requests | **High** (L4 + L5, new account) |
| Send DMs | **Highest** (L5 spam reports + L6) |

### Verdict

Vendor anchor for context: about 40% of accounts on non-compliant automation tools got *some* restriction (warnings included) in Q1 2026 (LinkedCamp, vendor claim). LinkedIn banned the HeyReach founder's personal profile on 25 Mar 2026.

---

## 3. Architecture: Claude is the brain, you are the hands

This is your own Master Strategy rule applied to yourself: *"Zone 2: AI generates, human shapes. Never let AI write the final output without human shaping."*

**Claude does (zero account risk, never touches your session):**
- Prospect research from logged-out sources: Bing via Scrapling (the method that already works), company sites, your call logs, the lead CSVs.
- The CRM: who is at which stage, last touch, next touch.
- A **daily LinkedIn session sheet** with:
  - 5 posts to comment on (ICP plus 1–2 bigger voices), each with a draft comment you rewrite in 20 seconds
  - 5–15 people to connect with today, each with why and a note draft if quota allows
  - DM drafts for anyone who accepted or replied
  - today's post draft, if it's a post day
- Weekly post drafts made from *your* brain-dumps and call notes (the brain-dump architecture from your human-vs-AI research).
- Weekly analytics: you export post analytics (a native CSV), Claude reads it and says what to change.

**Posting can be fully automated, legitimately:** LinkedIn's self-serve "Share on LinkedIn" product (scope `w_member_social`, no partner review) lets an app publish to your own profile via `/rest/posts`. Claude drafts → you approve → Claude publishes on schedule via the official API. No browser, no detection question. (Comments, connects and DMs have no self-serve API, so they stay human.)

**You do (20–30 min/day, phone is fine):** open the sheet, edit, post, comment, connect, send.

**Optional middle tier (your call):** Claude reads LinkedIn pages read-only in your session at ≤10–15 page views/day, spaced out, never bursts. This adds the L1/L3 exposure for convenience. Recommendation: skip it until the account has ~200+ real connections and some age.

---

## 4. Strategy: your own Goal → Audience → Platform → Format sequence

Your content research says SMMAs fail by starting at *format* ("what should we post"). "Post Claude Code stuff" is a format-first decision, so here's the sequence run properly:

- **Goal:** discovery calls with Stage-2 Indian recruitment owner-operators (primary). Plus "opportunities": collaborations, white-label, international founders (secondary).
- **Audience:** recruitment owners. Your own research says Indian owners *live on LinkedIn and WhatsApp*. LinkedIn was the one place your ICP research couldn't reach. It's their home ground.
- **The tension:** with 50% of distribution going by interest, pure Claude Code posts go to people interested in Claude Code. That's AI builders, i.e. peers and competitors, not buyers. Good for the "opportunities" goal, useless for the "calls" goal.
- **The bridge:** a single topic fingerprint, **"building AI systems for recruitment agencies, in public, with Claude Code."** Recruiters are among the most AI-curious people on LinkedIn (AI-in-hiring is their hot topic), so the interest graph pushes these posts to them. Builders still see the Claude Code craft. One identity, two audiences, no confusion for the ranker.

**The van der Blom move, adapted:** his authority comes from owning a dataset nobody else has. You're about to have one: hundreds of cold-call conversations with recruitment owners. "I've called 200 recruitment agencies in Delhi. Here's what they told me." Anonymised, specific numbers. Nobody else in the space has that.

### Content pillars
1. **Field notes from the calls.** What owners actually said, objections, numbers. (Proprietary data. Highest-value pillar.)
2. **Build logs.** "Built X for a recruitment desk with Claude Code", shown as a screen recording or carousel. Before/after, minutes saved.
3. **Money-leak teardowns.** One leak per post from your 60-problem list (offer drops, CTC calls, follow-ups) and how it gets fixed.

---

## 5. Posting system

- **3 posts/week** to start (Buffer, 2M+ posts: 2–5/week beats 1/week). Three good ones beat daily filler, and you have no audience yet to burn.
- Weekly mix: 1 carousel/document, 1 screen recording or image, 1 text story.
- **Rules:**
  - The first 2 lines decide the dwell signal: a specific claim or number, never "Excited to share".
  - No link in the body. 0–2 hashtags, or none.
  - No engagement bait. No pods, ever.
  - Before posting: 10–15 min commenting on others' posts (it warms your network into the test audience).
  - **Stay on for 60 min after posting** and reply to every comment within 30 min. Ask a follow-up question in your reply so threads form (2.4x).
- Timing: post when you can sit through the golden hour. For an Indian recruiter audience, test 8–10 am IST against ~1 pm IST.
- Ideas come from you (brain-dump/voice note → Claude structures → you rewrite the hook and the specifics). Your no-em-dash, short-sentence voice applies.

---

## 6. Outreach flow

### Week 0: profile (before any outreach)
- Headline aimed at the buyer, something like "I build AI systems that take screening, CTC calls & offer follow-ups off recruiters' plates | Founder, Blaxify". Final wording is your call.
- About: the June version plus a recruitment-specific paragraph and a soft CTA.
- Featured: the screening demo, plus CHES labelled honestly (delivery proof, different niche).
- Banner in the Blaxify brand kit.

- 5–10 connects/day. Comment on 3–5 posts/day. 1–2 posts/week.

### The sequence for each prospect (~10–14 days)
1. **Day 1:** follow + view their profile (they see your name).
2. **Days 1–7:** a real comment on 1–2 of their posts. Not "Great post!". Add a fact or ask a question.
3. **Days 5–8:** connect. Free accounts reportedly get only ~3–5 personalised notes a month, so save those for top targets. Everyone else gets a no-note request; they'll recognise your name from the comments.
4. **On accept:** no pitch. Thank them plus one question about their desk ("which roles eat most of your screening time?").
5. **3 days later:** value. A 60-sec Loom on *their* agency, or one field-note insight.
6. **Ask:** a 15-min call.

### Call ↔ LinkedIn combo (your edge; nobody else here is running both)
- **After every cold call** (any outcome that isn't hostile): connect the same day with a note like "we spoke today about X". Near-certain acceptance, which also *raises your acceptance rate*, which in turn protects the account.
- **No LinkedIn reply?** Call them: "I'm the one who commented on your post about X."

### Limits for this account
| Period | Connects/day | Connects/week | Other |
|---|---|---|---|
| Weeks 1–2 | 5–10 | ≤40 | people who know you first |
| Weeks 3–6 | 10–15 | ≤70 | acceptance must stay ≥40% |
| Month 2+ | 15–20 | ≤100 (LinkedIn's weekly cap is ~100 anyway) | |
| Always | withdraw invites pending >21 days; keep pending <300 | | new DM conversations ≤20/day |

**Stop rule:** if acceptance drops below 25% or any warning banner appears, stop connecting for 7 days and fix the targeting.

Benchmark (Expandi, 13.2M requests, vendor data): 28.5% average acceptance, 10.4% message reply. Warm-first approaches report 45–65% acceptance and 25–42% reply (smaller studies, vendor-reported).

---

## 7. Metrics

| Layer | Track | Target / meaning |
|---|---|---|
| Account health | acceptance rate, pending invites, warnings | ≥40%, <300, none |
| Content | impressions, members reached, comments/post, saves, profile views/week, follower growth | **comments + saves > likes**; check *who* reacts (ICP share) |
| Pipeline | connects → accepted → conversations → calls booked | weekly funnel |
| North star | **discovery calls booked from LinkedIn per week** | everything else is a means |

Ignore vanity numbers: likes, raw follower count.

---

## 8. First 30 days
- **Days 1–3:** profile rebuild. Claude drafts, you edit and publish.
- **Days 1–14:** warm-up connects with people you know. 3–5 comments/day. 1–2 posts/week (start with the journey + one field note).
- **Days 15–30:** prospect sequence on the 102-agency list + Tier-B. 10–15 connects/day. 3 posts/week. Every cold call gets a same-day connect.
- **Day 30 review:** acceptance %, conversations, calls booked, which pillar got comments and saves from recruiters.

---

## 9. Sources
- van der Blom 2026 report coverage: captureflow.ai/playbooks/richard-van-der-blom ; podcast.creatorscience.com/richard-van-der-blom-2
- Algorithm data: meet-lea.com/en/blog/linkedin-algorithm-explained (cites AuthoredUp 621k posts, LinkedIn eng papers arXiv 2510.14223 / 2402.06859) ; vulse.co/blog/how-linkedin-2026-algorithm-works-and-what-it-means-for-your-content-strategy
- AI comments / Authenticity Update: linkedcamp.com/blog/linkedin-suppresses-automated-comments-engage-first-playbook ; socialday.live/features/linkedin-ranks-comments-by-relevance-as-30-turn-out-to-be-ai-generated
- BrowserGate: bleepingcomputer.com/news/security/linkedin-secretly-scans-for-6-000-plus-chrome-extensions-collects-data/ ; deployblackout.com/investigations/browsergate ; counterpoint: cybernews.com/security/linkedin-browsergate-sensationalism-clickbait-debunking/ ; list: github.com/mdp/linkedin-extension-fingerprinting
- Claude in Chrome on LinkedIn incident: github.com/anthropics/claude-code/issues/80986
- ToS: linkedin.com/help/linkedin/answer/a1341387 (prohibited software)
- Limits/benchmarks: expandi.io/blog/linkedin-outreach-benchmarks-2026/ ; phantombuster.com/blog/linkedin-automation/linkedin-automation-safe-limits-2026/ ; linkedcamp.com/blog/40-percent-flagged-tools-restricted-q1-2026-post-heyreach
- Frequency: buffer.com/resources/how-often-to-post-on-linkedin/
