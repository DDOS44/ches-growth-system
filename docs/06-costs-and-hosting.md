# Costs and hosting

Prices were read on **16 Dec 2026** and change. Re-check before buying. Figures marked NOT VERIFIED are estimates or unchecked.

## What has to run

The radar is a once-a-day job that fetches web pages, reads PDFs, and makes about 21 to 29 AI calls (seen on normal days, 1 to 10 Dec 2026). It needs a machine that is **on every day**. The old setup ran on a laptop and stopped on 10 Dec when the battery died; a laptop that sleeps will miss days. So: a small always-on Linux server.

The radar's AI calls go through the `claude` command (`RADAR_LLM=claude`). Everything else is free software.

## 1. The AI: Claude

| Route | Cost | Notes |
|---|---|---|
| Claude subscription (Pro) | about ₹2,000 a month bought through an iPhone; about ₹2,399 a month bought on a PC (monthly, not annual) | These are the monthly prices the Blaxify team actually pays. The official USD price is $20 a month. |
| Claude subscription (Max) | about ₹11,999 a month, reported but NOT VERIFIED | Only needed if Pro's usage limits stop the radar. |
| Claude API (pay as you go) | Sonnet 5.5: $2 per million input tokens, $10 per million output. Haiku 5.5: $0.10 and $0.50 | No subscription; you pay for what the radar uses. Set `ANTHROPIC_API_KEY` on the server. |

**Which to use.** For a server running unattended every day, the **API key** is the clean route: it has no 5-hour message window and no personal login to keep alive. Whether a personal Pro or Max subscription may be used for unattended server jobs is **NOT VERIFIED**; read Anthropic's current terms before relying on it. If you use a subscription, the radar treats "usage limit reached" as "try again later" and keeps the day's items pending.

**How much the radar will use is unmeasured.** The radar logs how many AI calls it makes, not how many tokens. One call on a developer's laptop loaded about 64,600 tokens of context because of that laptop's settings; a clean server should be far lower. As an illustration only (my assumption, not a measurement): 29 calls a day at about 20,000 tokens in and 2,000 out per call is about 580,000 in and 58,000 out a day, which at Sonnet prices is about $1.74 a day, about $52 a month; the radar uses the cheaper Haiku for its simplest steps, so it would be lower. **Measure for the first week** (the radar writes `data/runs/<date>/calls.jsonl`) and replace this paragraph with the real number.

## 2. The server

Hostinger sells KVM virtual servers with an **India data centre** (one of 10 locations; the order page defaults to Malaysia, so change it). Monthly prices from the cart on 16 Dec 2026, **excluding 18% GST**:

| Plan | Spec | First month | Renews at (monthly) |
|---|---|---|---|
| KVM 1 | 1 vCPU, 4 GB RAM, 50 GB NVMe | ₹999 | ₹1,649 a month |
| KVM 2 | 2 vCPU, 8 GB RAM, 100 GB NVMe | ₹1,199 | ₹2,099 a month |

With GST, KVM 1 for one month was ₹1,178.82 and KVM 2 ₹1,414.82. A 24-month plan is cheaper per month (KVM 1 ₹599, KVM 2 ₹799, renewing at ₹999 and ₹1,199) but is paid upfront for two years. Start with the one-month plan. There is a 30-day money-back guarantee on the plans.

**Which size.** KVM 1 should be enough (the radar runs one headless browser at a time) but this is NOT VERIFIED on a real box; move to KVM 2 if you see out-of-memory errors.

**Why India, why not the others.** Some Indian government portals are slow or block foreign IP addresses; an India data centre avoids that (NOT VERIFIED which portals; check on the first run). Hetzner (about €5.99 a month) has no India data centre. DigitalOcean has Bangalore but a comparable 2 vCPU, 4 GB droplet is $24 a month. Blaxify looked at both and set them aside.

## 3. Other running costs (not part of the radar)

| Item | Cost |
|---|---|
| Instantly (cold email) | monthly plan, NOT VERIFIED here; see the Instantly invoice |
| Apollo (lead data) | credits; search is free, reveals cost credits |
| Reoon (email check) | 1 credit per address |
| Google Workspace | per mailbox; 6 mailboxes on 3 domains |
| Domains | per year, GoDaddy |
| Website hosting | Netlify (free tier was used) |

Run the cold-email engine only when CHES wants a campaign; the radar does not need any of these.

## 4. A realistic monthly bill for the radar alone

| Line | Amount |
|---|---|
| Server (KVM 1 after the first month) | about ₹1,649 + 18% GST = about ₹1,946 |
| Claude (API, usage-based) or Claude Pro subscription | API: about $50 a month by the illustration above (about ₹4,500 at an assumed ₹90 to the dollar), to be measured; Pro: about ₹2,000 to ₹2,399 |
| **Total** | **about ₹4,000 to ₹6,500 a month, depending on the Claude route** |

Treat this as a planning range, not a quote. Fix it after the first week of real runs.
