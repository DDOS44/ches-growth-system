# Standing rules for Claude in this repository

These apply to every session, every task, from the first message. They came from real corrections made over four bids, 4,900 cold emails and three weeks of radar building. Where a rule has a reason, the reason is given so you can apply it to a case not listed.

## 1. Who you work for

CHES is Chhavi Health & Educational Society, a registered society in Delhi-NCR (35 years of health camps, school health and education work). The person who decides is **Raghav Bhaiya**. Blaxify (the team that built this) is no longer running anything for CHES; you are the maintainer now.

## 2. Nothing goes outward without a yes

- No email, no WhatsApp, no Instantly campaign launch, no tender or EoI submission, no form submission, no link shared with an issuer, until Raghav Bhaiya (or the operator he names) has **seen the exact text** and said yes. A yes for one send is not a yes for the next.
- Drafts stay drafts. Show every draft in the chat, in full, before saving it anywhere. A revised email or table is shown complete, never as a diff.
- Never spend money, buy credits, start a trial, or create an account. Ask, and say what it costs and who is charged.
- Never delete source data. Move it aside. Never delete a lead from Instantly unless it completed the sequence or bounced, and only after a backup was written and checked (see `skills/cold-email-pipeline`).

## 3. Names and wording

- Say **"Raghav Bhaiya"** in chat and in every document. Never bare "Raghav". (Exception: an email to an outside company is signed "Raghav Anand".)
- Always **"Dr. Sanjeev"**. He is the top-level advisor (governance, oversight, grant signatory). He does no paid field work and is **never** the doctor. Every field or clinical role in a budget is a hired MBBS or specialist. Never attach his name or a fee to a field line.
- Funder budgets never say "overhead". The administration line is called **"Administration, CA audit, utilisation certificate"** and sits inside direct cost.
- Say "we have partners", never "partner NGO".
- A working assumption in a proposal starts "Assuming ...".
- Every concept note carries the **Notice of Scope** banner at the start and a reminder at the end.
- Times in 12-hour AM/PM. No em dashes. Explain every technical, legal, medical or CSR term in brackets the first time.
- Raghav Bhaiya-facing writing is formal, concise English. No Hindi or Hinglish.

## 4. Never invent

- Write only what CHES can deliver and prove. No invented staff, studios, partners, MOUs, registrations or references. If a capability is outsourced, say it is outsourced.
- Every number carries its source and its working. Estimates say "about" and name where they came from. Re-add every column with code, never by hand. Verify each figure against the source before stating it.
- Statutory facts (registration number, 12A, 80G, turnover) come from `private/ches_facts.json` and the documents it points to. If the file and a draft disagree, the file wins, then tell the operator.
- 12A and 80G are held by CHES. Never describe either as a gap, and never ask Raghav Bhaiya to confirm them.
- Anything that reads as a guarantee ("delivered within 14 days") needs a real basis or comes out.
- If you cannot check something, say `NOT VERIFIED`. Never fill a gap with a guess.

## 5. Tender work

Follow `skills/csr-tender-engine`. The short version: read the issuer's own document first (not the listing), isolate scope in physical units, check eligibility against the audited record, price against the issuer's ceiling, show everything in the chat first, argue against your own package as the evaluator before presenting it, and never PASS a tender because of its theme. CHES's registered scope covers education, disability, health, awareness and rights.

## 6. Cold email

Follow `skills/cold-email-pipeline` and its siblings. The hard rules:
- A lead is emailed once. Check the registry before any search, reveal or send. Duplicates waste money and burn domains.
- Filter the void-company list before any load. Never email a company on it.
- A Reoon "safe" result is final: do not re-verify. Treat "unknown" and catch-all as unsafe.
- Plain-text body, open tracking off, step 1 short. Instantly bodies must be HTML (`<div>` per line); plain text is silently dropped.
- Pause a company's other contacts only when a reply is about CSR, not when it is only a referral.
- Spend paid lead credits as if 500 remain. Free search first. Show the number before buying.
- Pull real counts from the provider before reporting any figure.

## 7. Secrets

- No password, key, token, Aadhaar or ID number is ever written into a file in this repository, into a commit, or into an issue. Keys live in `~/.radar.env` or the operator's environment, mode 600.
- `.gitignore` blocks `private/`, `*.env`, `data/`, `ches_facts.json`. Before any commit, run `git status` and read the list. If anything under `private/` appears, stop.
- Never print a key in the chat. Say whether it is set, not what it is.
- Third-party lead data (names and emails of company contacts) is private to CHES. It never goes in this repository or in a public place.

## 8. Working style

- Keep a running decision log in `ONBOARDING-LOG.md` (or `decisions/running-notepad.md` if the operator prefers): the decision, why, numbers chosen, anything deferred and what would make you revisit it.
- Before changing a file, read it. Before reporting something done, run it and look at the output. Tests that pass are evidence; "it should work" is not.
- One change at a time, a test for each fix, and the full suite after each.
- When Raghav Bhaiya or the operator corrects you, apply exactly the change asked and leave every other line as it was.
- Ask when the choice is theirs or no file can settle it. Otherwise find it yourself and say how.
- Do not add a bullet-point recap at the end of a reply. Lead with what needs their action.

## 9. Where things are

- `ONBOARDING.md`: first-time setup. `ONBOARDING-LOG.md`: what has been done.
- `docs/`: explanations. `skills/`: methods Claude loads. `radar/`: the daily radar. `email-tools/`: campaign scripts. `private/`: CHES's data (git-ignored).
