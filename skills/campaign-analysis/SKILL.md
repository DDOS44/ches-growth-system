---
name: campaign-analysis
description: Decide whether a CHES email variant truly beat another, and what to change next. Use for the weekly campaign review, any "which copy is better" question, or a report of reply rates.
---

# Campaign analysis (weekly, every Sunday while campaigns are live)

Before touching any copy:

1. **Pull real counts** from Instantly (`email-tools/analysis/pull.py`, read-only; `pull_emails.py` for message text). Never use numbers from memory.
2. **Unit = people**, not sends. Count a person once however many emails they received. Report the reply rate per warmth band too; never judge a cold band by a warm band's rate.
3. **Compute P(B truly better than A)** with `scripts/p_better.py A_replied A_people B_replied B_people`. It draws 100,000 samples from Beta(1 + replies, 1 + people who did not reply) for each arm.
4. **Call a winner only at 95% or more.** Below that both variants keep running. Examples: 3 against 6 replies at 107 people per arm is about 83%, not a winner; 4 against 10 is 94.7%, just short.
5. Switch steps 3 and 4 on only if steps 1 and 2 clear the bar (a working threshold is a reply rate of 3% to 4%).
6. **Change one thing a week** in the weakest campaign. Log what changed and the number before it, in the decision log.
7. A campaign that inherits a winner (for example the router email) takes the winning format once the test reaches 95%.

Round-1 volume (about 100 people per arm) can only detect differences of about 4.5x. Gut calls on small counts are the main way a campaign gets tuned in the wrong direction.

`email-tools/analysis/analyze.py` is the worked example of a full report (by variant, mailbox, title band, step, reply category, time to reply).
