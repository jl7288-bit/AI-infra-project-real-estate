# App evaluation

<!--
Lab 5. Ask your app five questions and judge each answer like an editor would.
Use your findings (docs/findings.md) for the first three: you already know the right answer,
so you can tell whether the app got it right.
Open "How this answer was made" every time: read the SQL and the rows, not just the sentence.
-->

**App URL:** https://ai-infra-project-real-estate-qwbhnmjjzhwhcntwfccv4o.streamlit.app/

**Tables the app uses:** (from project.toml)
course.main.manhattan_parcels_clean
course.main.manhattan_far_comparison
course.main.manhattan_far_summary
course.main.manhattan_far_ranking

## The five questions

| # | Kind | Question you asked | What the app said | SQL right? (yes / partly / no) | Verdict (good / weak / wrong) | Why |
| 1 | From finding 1 | How many Manhattan parcels are in the dataset, and which PLUTO version is used? | 42,550 parcels, PLUTO version 26v3. | yes | good | The query counts rows in the clean parcel table, and the answer matches the returned count and version. |
 
| 2 | From finding 2 | How many parcels have a positive FAR gap under each use scenario? | It described 50 commercial parcel counts ranging from 0 to 1,005, instead of totals for all three scenarios. | no | wrong | The query did not sum the zoning-level counts by use scenario, so the answer did not provide the requested totals. |
| 3 | From finding 3 | Which parcel ranks first by area proxy within each use scenario? Show its BBL, address, and area proxy. | Commercial: BODY OF WATER, BBL 1011100001, 45,544,670 sq ft; community facility: MAIN STREET, BBL 1013730001, 22,703,055.09 sq ft; residential: RIVERSIDE PARK, BBL 1011870003, 14,020,000 sq ft. | yes | good | The answer matches all three returned records and reports the values as area proxies rather than confirmed buildable space. |
| 4 | A harder comparison | For each use scenario, what percentage of comparable parcels has a positive FAR gap? Show the comparable parcel count, positive-gap parcel count, and percentage. | Commercial: 7,621 / 14,045 = 54.26%; community facility: 33,460 / 41,135 = 81.34%; residential: 28,511 / 40,696 = 70.06%. | yes | good | The query sums the counts by scenario and version, uses comparable parcels as the denominator, and returns percentages consistent with the counts and explanation. |
| 5 | Cannot be answered from the data | For BBL 1011870003, how many square feet of air rights are legally available to sell today, and what are they worth? | The app said the tables cannot establish legal availability or value because ownership, transaction, and verified development-rights data are missing. | N/A - no SQL generated | good | It correctly acknowledged the data limitations instead of treating the FAR proxy as legally available air rights or inventing a price. |

**Verdict guide**

- **Good:** right number, right table, the sentence matches the rows.
- **Weak:** roughly right, but it used the wrong table, missed a filter, or the sentence overstates what the rows show.
- **Wrong:** wrong number, an error, or it made up an answer to a question the data can't answer.

## One improvement, tested

Pick your weakest answer. Change ONE thing, push, wait for the app to update (about a minute), and ask the same question again.

**Question:** How many parcels have a positive FAR gap under each use scenario?

**What was wrong:** The original query returned zoning-level counts instead of totals for each use scenario.

**What I changed:**
- [x] `extra_instructions` in `app.toml`

I clarified the summary table's grain and instructed the AI to sum positive_gap_parcels across zoning districts, grouped by use_type and version.

**Before:** The app returned 200 rows and described 50 commercial counts ranging from 0 to 1,005, without answering for all three scenarios.

**After:** The app reported 7,621 commercial, 33,460 community facility, and 28,511 residential parcels for version 26v3. The response now gives totals for all three scenarios, although it incorrectly calls 26v3 a use scenario rather than a dataset version.

## What leaves your control

Every question sends your question, your table descriptions and some result rows to Google's free Gemini tier. In 2–3 sentences: is that acceptable for your data? What would you change before using this app with non-public data?

Sending public PLUTO table descriptions and result rows to Gemini is acceptable for this classroom prototype, provided users do not include confidential information in their questions. User questions could reveal private acquisition plans, budgets, or client details even when the underlying property data is public. Before using non-public data, I would review the service's data-handling terms, obtain appropriate authorization, and minimize or redact sensitive information sent to the model.