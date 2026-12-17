# Costs and hosting

Prices were read on **16 Dec 2026** and change. Re-check before buying. Figures marked NOT VERIFIED are estimates or unchecked.

## What has to run

The radar is a once-a-day job that fetches web pages, reads PDFs, and makes about 21 to 29 AI calls (seen on normal days, 1 to 10 Dec 2026). It needs a machine that is **on every day**. The old setup ran on a laptop and was live until 14 Dec 2026, but its last full run was 10 Dec (the battery died, and the 14 Dec run was skipped because the Mac was asleep); a laptop that sleeps will miss days. So: a small always-on Linux server.

The radar's AI calls go through the `claude` command (`RADAR_LLM=claude`). Everything else is free software.

## 1. The AI: Claude

| Route | Cost | Notes |
|---|---|---|
| **Claude subscription (Pro), bought through an iPhone** | about ₹2,000 a month (monthly, not annual) | **The decision: the radar runs on a subscription only, no API.** Buy it in the Claude app on an iPhone, not on a Mac or in a browser: the same plan costs about ₹2,399 a month there. This is the price the Blaxify team actually pays. |
| Claude subscription (Max) | about ₹11,999 a month, reported but NOT VERIFIED | Only if Pro's usage limits stop the radar. |

**No API.** The radar calls the `claude` command-line tool, and that tool is logged in with a Claude subscription, so there is **no API key** and no pay-per-use bill. If CHES already has a subscription that can be used for this (Raghav Bhaiya's Claude presumably runs on one; not confirmed), the AI step costs nothing extra. Three things to know before relying on it:

1. **Allowed or not is NOT VERIFIED.** Whether Anthropic's terms let a personal Pro or Max subscription run unattended on a server every day has not been checked. Read the current terms, or ask Anthropic, before committing.
2. **It shares limits.** A subscription has a 5-hour usage window and a weekly cap. The radar runs for 33 minutes to 2 h 22 min and makes 21 to 29 calls, so on a shared subscription it eats into whatever Raghav Bhaiya's own Claude chats can use. If the radar hits the limit it treats "usage limit reached" as "try again later" and keeps the day's items pending. A separate subscription only for the radar avoids this.
3. **One login on the server.** The operator signs in once (`claude`, then follow the prompt). Nothing is stored in the repository.


**How much the radar will use is unmeasured.** The radar logs how many AI calls it makes, not how many tokens. One call on a developer's laptop loaded about 64,600 tokens of context because of that laptop's settings; a clean server should be far lower. Measure for the first week (the radar writes `data/runs/<date>/calls.jsonl`) and write the real number here. If a Pro subscription's limits turn out too tight, the options are a second Pro for the radar alone or Max.

## 2. The server

Four options were read on 16 Dec 2026. All are paid month by month with no long contract. Dollar prices are converted at about ₹92.08 to the dollar (the rate on 16 Dec 2026), which moves daily.

| Option | Where | Spec | Monthly price | What to know |
|---|---|---|---|---|
| **Hostinger KVM 2** (recommended) | India data centre | 2 vCPU, 8 GB RAM, 100 GB | ₹1,199 first month, then ₹2,099, plus 18% GST (about ₹2,477) | Billed in rupees. Most memory for the money |
| Hostinger KVM 1 | India data centre | 1 vCPU, 4 GB RAM, 50 GB | ₹999 first month, then ₹1,649, plus 18% GST (about ₹1,946) | Cheapest that probably works; NOT VERIFIED on a real box |
| AWS Lightsail | Mumbai | 2 vCPU, 4 GB RAM, 80 GB (the 2 GB, 2 vCPU plan is $12, about ₹1,105) | $24 (about ₹2,210) | USD price shown before any Indian tax or card fee, neither of which was confirmed |
| DigitalOcean Droplet | Bangalore | 2 vCPU, 4 GiB RAM, 80 GB (the 2 GiB, 2 vCPU plan is $18, about ₹1,657) | $24 (about ₹2,210) | Same note on tax and card fee |

Not checked: Vultr and Akamai (Linode) refused my page fetch, and E2E Networks' public page showed only GPU prices. Hetzner (about €5.99 a month) has no India data centre.

**Why Hostinger KVM 2.** For about the same money as a 4 GB server at the two dollar-billed options it gives double the memory and is billed in rupees, and the radar's risk is running out of memory (a headless browser plus the `claude` tool), not speed. A missed day costs more than ₹500 a month. If, after a week, memory use stays well under 3 GB, KVM 1 is enough.

**Hostinger details.** The order page defaults to Malaysia; change the location to India. Monthly prices from the cart on 16 Dec 2026, **excluding 18% GST**:

| Plan | Spec | First month | Renews at (monthly) |
|---|---|---|---|
| KVM 1 | 1 vCPU, 4 GB RAM, 50 GB NVMe | ₹999 | ₹1,649 a month |
| KVM 2 | 2 vCPU, 8 GB RAM, 100 GB NVMe | ₹1,199 | ₹2,099 a month |

With GST, KVM 1 for one month was ₹1,178.82 and KVM 2 ₹1,414.82. A 24-month plan is cheaper per month (KVM 1 ₹599, KVM 2 ₹799, renewing at ₹999 and ₹1,199) but is paid upfront for two years. Start with the one-month plan. There is a 30-day money-back guarantee on the plans.

**Which size.** The radar runs one headless browser at a time. 4 GB should be enough but this is NOT VERIFIED on a real box; 8 GB is the safe default until it has been measured.

**Why an India data centre.** Some Indian government portals are slow or block foreign IP addresses; an Indian address avoids that (NOT VERIFIED which portals; check on the first run).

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
| Server: Hostinger KVM 2 after the first month | about ₹2,099 + 18% GST = about ₹2,477 (KVM 1: about ₹1,946) |
| Claude Pro, bought through an iPhone | about ₹2,000 (already paid if CHES's existing subscription is used) |
| **Total** | **about ₹4,500 a month on KVM 2 (₹2,000 + about ₹2,477); about ₹3,950 on KVM 1 (₹2,000 + about ₹1,946)** |

Treat this as a planning range, not a quote. Fix it after the first week of real runs.

## 5. How the daily message reaches the operator

The operator chooses at setup (`ONBOARDING.md`, Phase 5): email, Telegram, WhatsApp, or any mix. Email and Telegram cost nothing and need no extra program. WhatsApp needs a bridge program on the server and a paired phone number; that program is not in this repository yet. Nothing in this section changes the bill.
