# Copy for the factory training emails: method, decisions, and the four complete options

Written 19 to 25 Nov 2026. These are the decisions reached in review and the drafts that survived. Show any new draft complete (every email, every step), never as a diff.

## 1. Method used

- Skeleton: a published cold-email copywriting course (subject, opener / icebreaker, who am I, offer, small ask, follow-ups). One element at a time: draft about 30 options, review, record the review, combine into two complete emails, test.
- Hooks came from "reasons not to buy, inverted": list every reason a factory would say no, turn each into a logic line, add ONE trigger fact. One trigger line plus one logic line per email.
- Reasons not to buy and the inversion: the extinguisher vendor trains for free (that covers extinguishers only; no first aid, no doctor, no file); never had a fire (the first time costs lives, a police case and a summoned owner; do not use as a threat); no law forces us (the buyer's audit does, SMETA 7.0); no budget (price scales with headcount); takes people off production (batches of 25, half-day blocks, fit the shift); workers leave (train supervisors and long-serving staff first; refreshers for joiners); unknown trainer (doctor-led, NGO with first-aid work since 1987, trainer's registration number on the certificate); will the certificate count (audits ask for "adequately trained"); too busy (one yes from you, we run the rest); did it last year (new joiners are untrained; drills repeat annually); looks like a donation ask (say plainly it is paid); wrong person (ask who looks after safety); cannot judge quality (sample drill report on request).
- Hook roots to test one at a time: audit logic (SMETA, first-aid people on every shift, annual drills); the night-shift question ("who is first-aid trained on your night shift?"); the paper-trail question ("after an accident, can you show the training record?"); a verified local incident; a free 15-minute site walk-through by a doctor and trainer as the small ask; wrong-person routing.
- Trigger-fact rules: the newest incident that can be verified in the SAME state, under 12 months old, say the month; one custom variable per state segment in Instantly (`incident_line`); refresh only after verifying; plain text, no link or image; factual tone, no gore, no blame on a named company. State is unknown for most leads, so the first send used NCR-wide wording.

## 2. Rules fixed in review (do not relitigate without a reason)

- "I", not "we". Plain text, no links, no images. No price in the cold email. No "complete compliance" and no "certified body". No sample-before-booking offer.
- Organisation to organisation: six inboxes, sender name per inbox set in Instantly (`sendingAccountName`, `sendingAccountFirstName`). One campaign, role kept as a tag.
- Short wins: the CSR campaign's short first email got 14 of 243 replies (5.8 percent) against 0.8 percent for a long personalised one. Every word must earn its place. Talk like a person.
- Safe and professional, nothing negative or fear-based, honest NGO framing (paid, not a donation request).
- Journalist test: would the client be comfortable if this subject line were forwarded to a journalist? Fail also: a threat aimed at their company, clickbait-newsletter tone, an unverified claim, a line that cannot stand alone.
- Open tracking is off, so subject lines are judged by replies only.
- The figure "39 years of work and 2,00,000+ people reached" stays in the copy; it was approved and is not to be queried again.

## 3. Subject lines

Principle: a subject line must make sense to a stranger on its own. No internal labels, no jargon, no assuming the reader knows a place name.

Safe set after the review of 25 Nov (13 lines; two more were removed for sounding negative, and every line that states deaths, police or blame was removed):
- did you hear about the factory fire in delhi on 30 october?
- does anyone at {{casual_company}} have first aid training?
- how many of your workers know first aid?
- is anyone at {{casual_company}} trained to treat a burn?
- {{first_name}}, who looks after worker safety at {{casual_company}}?
- wrong person for worker safety?
- who should i talk to about safety training at {{casual_company}}?
- is this for you or your safety head, {{first_name}}?
- first aid training for {{casual_company}}'s workers
- fire safety training at your factory in ncr
- doctor-led first aid and fire training for factories in ncr
- do your workers have first aid certificates?
- {{first_name}}, a question about your factory

Removed on purpose: lines that state deaths or police action ("a factory fire in delhi killed 4 workers"), "never had a fire at {{casual_company}}?" and "if a worker gets badly hurt on your floor, who steps in?" (negative), "not a donation request, a training offer", "already trained by your extinguisher vendor?", "paid training, from a delhi health society", "what most ncr factories skip" (clickbait), "the day after an accident at ..." (tone), "what happens to a company after a fatal factory accident" (fear), and company-name-only or first-name-only lines. Reserve only: "if there's a fire at {{casual_company}} tonight, who takes charge?" and "{{casual_company}}'s safety blind spot". Role-only: "a question for the owner of {{casual_company}}" (only where the role tag is owner).

Reasons recorded for why the news line survived without the deaths: it names the fire, not the dead, and uses "delhi" because a plant in Noida or Faridabad is not near Mangolpuri.

## 4. Openers

An opener is the icebreaker: one or two sentences, a statement, never a question, never sells. It proves the email was written for the reader and buys about 30 seconds. It gives the reason for the subject, and the subject and opener never repeat each other. Our data is only company name, role, size band and the shared local context (Delhi NCR), so the opener rests on those and an honest reason for writing. Say "manufacturers in Delhi NCR", never "a few factories". An opener must not ask the reader to do work ("how many workers do you have? a rough number is enough" failed that test).

## 5. The four complete options (25 Nov, after a density pass)

Send gaps: email 2 after 3 days, email 3 after 4 more days (Instantly `steps[0].delay = 3`, `steps[1].delay = 4`). Variables: `first_name`, `casual_company` (needs the casualised company-name field), `sendingAccountFirstName`, `sendingAccountName`. Instantly bodies must be HTML with a `<div>` per line (see `skills/cold-email-campaign-build`).

### Option A (plain: reply "yes")

Email 1. Subject: does anyone at {{casual_company}} have first aid training?

Hi {{first_name}},

I'm asking because I'm writing to manufacturers in Delhi NCR about worker first aid.

I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a Delhi health NGO with 39 years of work and 2,00,000+ people reached.

You can commission us to train your workers at your plant: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice, and a mock drill. You keep the full file: attendance, photos, certificates and the drill report.

Reply "yes" and I'll send the details.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 2. Subject: training for {{casual_company}}'s workers

Hi {{first_name}},

Following up on my note below. In one line: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice and a mock drill, at your plant. Reply "yes" and I'll send the details.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 3. Subject: last note on worker training

Hi {{first_name}},

Last note from me. If this is useful, reply "yes" and I'll send the details. If it isn't for you, please pass it to whoever looks after worker safety.

Regards,
{{sendingAccountName}}

### Option B (news opener)

Email 1. Subject: did you hear about the factory fire in delhi on 30 october?

Hi {{first_name}},

It was at a shoe factory in Mangolpuri, Delhi, and it's why I'm writing to manufacturers in NCR.

I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a Delhi health NGO with 39 years of work and 2,00,000+ people reached.

You can commission us to train your workers at your plant: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice, and a mock drill. You keep the full file: attendance, photos, certificates and the drill report.

Reply "yes" and I'll send the details.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 2. Subject: training for {{casual_company}}'s workers

Hi {{first_name}},

Following up on my note below. In one line: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice and a mock drill, at your plant. Reply "yes" and I'll send the details.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 3. Subject: last note on worker training

Hi {{first_name}},

Last note from me. If this is useful, reply "yes" and I'll send the details. If it isn't for you, please pass it to whoever looks after worker safety.

Regards,
{{sendingAccountName}}

### Option C (routing: find the right person)

Email 1. Subject: wrong person for worker safety?

Hi {{first_name}},

I'm trying to reach whoever looks after worker safety at {{casual_company}}, and I'm not sure that's you.

I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a Delhi health NGO with 39 years of work and 2,00,000+ people reached.

You can commission us to train your workers at your plant: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice, and a mock drill. You keep the full file: attendance, photos, certificates and the drill report.

If it's relevant, I'm happy to send more details.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 2. Subject: worker safety at {{casual_company}}

Hi {{first_name}},

Following up on my note below. I'm still looking for whoever handles worker safety at {{casual_company}}. If that's you, I'm happy to send the details of our first aid and fire safety training.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 3. Subject: last note, {{first_name}}

Hi {{first_name}},

Last note. If worker safety sits with someone else at {{casual_company}}, a name or a forward is all I need. I won't write again after this.

Regards,
{{sendingAccountName}}

### Option D (shortest: "just say yes")

Email 1. Subject: first aid training for {{casual_company}}'s workers

Hi {{first_name}},

I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a Delhi health NGO with 39 years of work and 2,00,000+ people reached.

You can commission us to train your workers at your plant: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice, and a mock drill. You keep the full file: attendance, photos, certificates and the drill report.

Happy to send the overview. Just say yes.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 2. Subject: training for {{casual_company}}'s workers

Hi {{first_name}},

Following up on my note below. In one line: first aid led by a doctor or certified trainer, fire safety with live extinguisher practice and a mock drill, at your plant. Happy to send the overview. Just say yes.

Regards,
{{sendingAccountName}}

P.S. If worker safety sits with someone else, a name or a forward is all I need.

Email 3. Subject: last note on worker training

Hi {{first_name}},

Last note from me. If this is useful, reply "yes" and I'll send the details. If it isn't for you, please pass it to whoever looks after worker safety.

Regards,
{{sendingAccountName}}

## 6. What was actually loaded

The live T1 campaign in Instantly is the source of truth for the copy that was sent (4 steps). Open it and compare against the options above before changing anything; do not assume it equals one option. Test one change per Sunday round, and call a winner only at 95 percent or more (`skills/campaign-analysis`).

## 7. Replies and what comes after a "yes"

A "yes" asks for the outline and price sheet. That kit must exist first (one-page outline with price, sample certificate with trainer name, qualification, registration number, date, hours and topics, sample drill report). Then a call is booked by Raghav Bhaiya or the named coordinator. Never promise a date or trainer that has not been confirmed. Reply desk rules: `skills/cold-email-reply-and-bounce-ops`.
