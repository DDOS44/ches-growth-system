---
name: cold-email-lead-sourcing
description: How CHES finds, verifies and cleans CSR contacts before a cold-email campaign (MCA CSR filings, Apollo free search, paid reveal, Reoon, void and bad-domain filters, lead registry). Use when building a lead list, adding a wave, or checking whether a lead was already contacted.
---

# Lead sourcing

A lead = a **named person with a verified work email at a company with CSR spend in a state CHES serves.** Define it before scaling.

## Sources (free first)

1. **MCA CSR filings** (Ministry of Corporate Affairs): company, state, sector, spend per year. About 12,443 non-PSU companies in the five states (Delhi, Haryana, Uttar Pradesh, Rajasthan, Punjab). Place the CSV where `CHES_MCA_CSV` points. The spend line becomes the personalised opening of the email.
2. **Company websites.** The Clearbit autocomplete finds a domain free; accept it only when the returned name matches the legal name. For the rest, `lead_build/ches_bing_resolve.py` finds the site through a normal search page (never LinkedIn).
3. **Apollo free search** (`mixed_people/api_search`, 0 credits): returns people with `has_email` true or false. Use **domains**, not `q_keywords` (it also matches job titles). Apollo silently ignores invalid filters and returns everyone: always check `total_entries`.
4. Other routes when needed: statutory CSR Committee names in Board's Reports, BSE and NSE filings, company CSR pages, foundation sites.

## Pick people

CSR, sustainability, ESG and foundation titles first (reply 1.4% to 3.1%, but they bounce about 15%). Company secretaries and top executives only as a fallback (reply about 0.5% to 1.2%, bounce 1 to 6%). **At most 5 per company.**

## The only paid step: reveal and verify

`lead_build/ches_reveal_run.py --dry BATCH.json` prints the plan with no network and no credits. `--go` spends Apollo and Reoon credits, 50 people at a time.

- Show the operator the number of people, the credits (Apollo 1 credit per person, up to 9 depending on options; Reoon 1 per address) and the cap. Wait for a yes.
- Reveal only people with `has_email: true`. Revealing a no-email person costs a credit and gives nothing.
- Free gates run **before** Reoon so no verification credit is spent on a lead already dropped: no email, personal domain (gmail and similar), email already known, bad domain, void company.
- Reoon `safe` = final. `unknown` and `catch_all` = hold, never send.
- The Apollo balance cannot be read from the API (only rate limits). Ask the operator to read it on the Apollo screen.

## Clean and de-duplicate

`lead_build/build_all_leads.py` merges every source into one master sheet, applies the rules, and **rejects** bad rows (a row that fails a render check is not shipped). Keep: the lead registry (every search and person), the void list, `data/bad-domains.json`, the master CSV. Check all of them before spending or sending.

## Copy variables per lead

`icebreaker` ("Saw your FY filing: Rs X into <sector> in <state>."; use the amount only if it is at least Rs 10 lakh, otherwise the state's three-year total), `offer`, `offer_short`, `state`, and a cleaned first name (strip parentheticals like "(PART IX)").

## Output

A CSV with the columns the loader expects, a one-page summary (count, source mix, bad rows rejected, credits spent, credits left per the operator), and an entry in the registry. Never write a lead list to a public place: it is third-party personal data.
