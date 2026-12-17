# Finding factory leads: the funnel, the numbers, and where MORE come from

All numbers below were measured on 24 Nov 2026 unless marked estimate. The scripts for the paid reveal and Reoon steps are in `email-tools/lead_build/` (`ches_reveal_run.py`, `ches_batch_lib.py`). The company and people searches were run as one-off calls to the Apollo API; the recipe below is exact enough to repeat.

## 1. The ideal buyer (ICP v1, locked 24 Nov)

Rule that produced it: pick the ideal buyer from the WHOLE market first, then filter. Never pick a segment from a hook.

- A manufacturer in NCR with 50 to 500 workers on site.
- Sector is a tag. All labour-intensive manufacturing is in: garments, textiles, footwear and leather, plastics, rubber, packaging, paper, printing, auto parts, engineering and metal fabrication, electrical, electronics assembly, food processing, furniture and wood, chemicals, paints, pharma.
- NOT required: "someone checks them" or "no in-house safety team". A factory of this size gets inspected or self-inspects anyway, and nobody can know who has a safety team.
- Circles are about how LIKELY the buyer is to buy (not distance, not cost of finding them):
  - Circle 0: every lead already held (old CSR leads). A pile to sort, not a ring. Only 20 of the 1,180 companies in the CSR registry matched this ICP, so it adds almost nothing.
  - Circle 1 (built): NCR manufacturers, 50 to 500 workers. Delhi, Gurugram, Faridabad, Sonipat, Bahadurgarh, Noida, Greater Noida, Ghaziabad.
  - Circle 2: outer NCR (Bhiwadi, Neemrana, Bawal, Dharuhera, Manesar belt, Panipat, Meerut, Rohtak, Kundli, Jhajjar) and the 500 to 1,000 worker band. Move here only when Circle 1 has too few reachable people.
  - Circle 3: non-factory buildings (hospitals, hotels, banquet halls, malls, BPOs, warehouses). Separate campaigns with separate copy. Not started.
  - Parked: channel partners, event medical cover (a different service, not training), staffing, school buses, cab fleets, construction contractors, PGs and hostels.
- Who to email, per company (waterfall, most qualified first, cap 4):
  - 51 to 150 workers: owner / MD / proprietor, then plant or factory manager, HR or admin head, safety / welfare / compliance.
  - 151 to 500 workers: plant head or factory manager, HR head, safety / welfare / EHS officer, then owner / MD / GM operations.
  - A manufacturer can have a founder and a CEO; those titles stay. Companies founded in 2022 or later and anything under 51 employees are dropped as "too small or too new".

## 2. The funnel that produced 845 sendable leads

| Step | What was done | Cost | Result |
|---|---|---|---|
| 1. Company universe | Apollo `POST /mixed_companies/search`, 100 per page. Filters: HQ in the 9 NCR cities, employees 51-100 / 101-200 / 201-500 (one pass per band), keyword tag "manufacturing". 38 pages | about 38 credits (1 per page, not confirmed on the invoice) | 3,707 rows, 3,698 unique companies |
| 2. Keep real factories | Keep NAICS 31-33 or SIC 20-39 (the code is a filter, not proof; consumer brands and a few associations get through). Drop founded 2022 or later | free | 2,633 with a manufacturing code, minus 53 new = 2,580. 2,165 have a website domain |
| 3. People | Free people search by company ID with strict persona titles (owner/founder, plant head, HR/admin, safety/EHS/welfare). Free: does not reveal emails | 0 credits | 7,221 rows, 6,043 qualify by title. 2,090 of 2,580 companies have a qualified person; 1,434 have one with an email held by Apollo; 656 have people but no email; 490 have no qualified person |
| 4. Reveal | One person per company, best qualified first. `people/bulk_match`, work email only. Batches that stop on any anomaly | 1 credit per person | 1,347 revealed |
| 5. Verify | Reoon "power" mode on every revealed email | Reoon credit per email | 845 safe (63 percent), 350 catch-all (parked), 33 colleagues of already-mailed companies (held), the rest unknown, disposable, invalid or spamtrap |
| 6. Clean and load | Dedupe, void list, bad domains, registry, then load to Instantly | free | 845 in `data/ches-training-leads-safe-24nov.csv`; 450 loaded |

Safe rate by batch was 57 to 71 percent (the CSR campaign was 55 percent). About 1.6 credits per sendable person.

Market size measured on the way (Apollo, strict titles, before removing non-factories): owner/founder 2,217 (1,003 with a verified email); plant head / manager 608 (200); HR head / manager / admin 1,935 (708); safety / EHS / welfare / fire officer 406 (only 27 with a verified email). Safety officers almost never have a verified email in Apollo: that role needs other sources. An earlier figure of "5,207 verified" was inflated by loose titles such as "director" and must not be reused.

Traps found:
- The single tag "manufacturing" is noisy (29 percent of companies were consulting, software, staffing, education). Use the NAICS/SIC filter after the pull.
- A page-1 sample was NOT representative (33 percent looked like factories; the full pull showed 71 percent). Pull everything before judging.
- Apollo silently ignores filters it does not understand. Always check `total_entries` against what you expect.
- Apollo's credit balance cannot be read through the API (rate limits only). Reveal in batches that stop on any anomaly, and read the balance on the Apollo screen.
- Names that "look like factories" were real factories 8 of 13 times, and "unclear" names 24 of 76 times. Name-guessing is nearly useless.
- State is unknown for about 75 percent of leads; only 203 of 845 could be placed by state from phone area codes. Use one NCR-wide trigger line, not per-state copy.

## 3. Where MORE leads come from, ranked by what the first build proved

| # | Source | Gives | Cost | Size or yield | Use when |
|---|---|---|---|---|---|
| 1 | Second to fourth contacts at companies already revealed (the shortlist holds about 1,236 more people at the same companies) | A different role at a company already in the campaign | 1 credit each | about 1,236 people; safe rate about 60 percent (estimate) | Only after the first person has had all 4 steps and not replied. If anyone at the company replies, stop the rest |
| 2 | The 395 safe leads built but never loaded | Ready, verified | 0 | 395 | Right now, after the open items in SKILL.md are fixed. Re-verify with Reoon on the day of loading ("safe" goes stale) |
| 3 | Free website scan for the 834 companies where Apollo had no email (run 24 Nov as a pilot) | md@, hr@ and named emails on contact and about pages | Reoon only | pilot of 60: 40 percent show any on-domain email, 13 percent a non-generic one; roughly 70 to 110 usable at best | Generic info@ and sales@ are NOT loaded |
| 4 | Circle 2 with the same Apollo method (wider map and the 500 to 1,000 band) | A fresh pool of the same buyer | about 1 credit per 100 companies; people search free; reveal 1 each | UNSIZED. Size it first with 1 to 2 pages | Round 1 is exhausted and sends are clean |
| 5 | Same sectors with sharper Apollo tags: one industry or keyword per sector (garments, auto components, plastics, packaging, food) and NAICS filters instead of "manufacturing" | Factories the single tag missed | company pages cost credits | UNSIZED. Check `total_entries` | After 4, or when one sector replies well |
| 6 | Public supplier lists of brands that audit their factories (apparel and footwear brands publish factory lists; Open Supply Hub holds factory records with addresses) | Exporters under audit pressure, the exact SMETA hook | free | UNSIZED; to test: how many NCR factories and whether a contact is listed | When the audit hook wins the hook test |
| 7 | Industrial estate and association lists: HSIIDC, DSIIDC, UPSIDA allottee lists; Okhla, Bawana, Narela, Mayapuri, Faridabad, Sonipat, Manesar associations; FIEO, CII, PHDCCI, IEEMA member lists | Company names, sometimes owners and phones | free | UNSIZED | When company names with owner names are needed; pair with the website scan |
| 8 | Trade-fair exhibitor directories (IITF, Plastindia, garment and auto-component fairs) | Names, emails, phones | free | UNSIZED | Sector-specific pushes |
| 9 | Referrals from replies ("not me, talk to X") and promoter groups (one owner, several units) | Warm names, often the real decision-maker | free | small, highest quality | Always, from the first reply |
| 10 | LinkedIn names found through a search engine without logging in (`site:linkedin.com/in "plant head" OR "HR"` plus company), then name plus email pattern, MX check, Reoon | Names where Apollo has none | free | low volume, slow | For the 490 companies with no qualified person in Apollo. Never through a logged-in personal account |
| 11 | Triggers: job posts for safety officer, HR or compliance; posts about mock drills; National Safety Day (4 March) and Fire Service Week (14 to 20 April); a fire in an industrial estate and the neighbours that week | Companies with a live reason to buy | free | small but warm | Timing campaigns |
| 12 | Phone and WhatsApp on the numbers Apollo gave (84 percent had one) | A second channel for the same list | business SIM only | n/a | After email replies stall |
| 13 | Government registries: Udyam by district and NIC, EPFO and ESIC employer lists, factory licence lists, MCA company master (industry code and directors) | Cross-check of the whole market, directors' names | mostly free | UNSIZED | To measure how much of the market Apollo missed |
| 14 | Circle 3, non-factory buildings | Separate campaigns | separate build | UNSIZED | After the factory campaign has data |
| 15 | IndiaMART, TradeIndia, ExportersIndia profile pages (employee band, GST date, year established) | Company facts, not emails | free | listing pages are blocked even for a stealth browser; profile pages work | Only to verify a company, not to find one |

## 4. Gates every new batch must pass (same as 24 Nov)

- Before spending: dedupe by Apollo ID, email and company domain against `lead-registry.csv`, `CHES-ALL-LEADS.csv`, every Instantly archive and probe file; remove the void list and noise names; one person per company first.
- Batches of 100. Stop if credits used exceed people, no-email rate is over 10 percent, Reoon safe rate is under 45 percent, invalid plus disposable is over 15 percent, or any exact duplicate of a known email appears.
- Only Reoon "safe" is loaded. Catch-all is never loaded (tested earlier: bad).
- Every person goes into `lead-registry.csv` with a source tag.
- Free methods that scrape websites keep TLS verification ON.
- Capacity for planning: about 150 sends a day, about 1,000 new people a month at four emails each. Instantly holds 1,000 contacts at most, so archive and delete finished leads first.
- Show the credit number to the decision-maker before any paid reveal. Spend credits as if only 500 remain.
