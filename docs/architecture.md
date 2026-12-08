# Manhattan Property Screening

**Jiayi Liu · PLANA 6923 · Columbia GSAPP**

**App:** https://ai-infra-project-real-estate-qwbhnmjjzhwhcntwfccv4o.streamlit.app/  
**Repository:** https://github.com/jl7288-bit/AI-infra-project-real-estate

This app helps planners and real estate analysts decide which Manhattan tax lots to investigate first without starting from a known address.

## The system

```mermaid
flowchart LR
    A["NYC Open Data<br/>PLUTO + DOB NOW"] --> B["GitHub Actions<br/>Python + DuckDB"]
    B -->|Checks pass| C["MotherDuck<br/>9 published data tables"]
    B -->|Check fails| X["Stop before publishing"]
    C --> D["Streamlit<br/>queries, maps, SQL and rows"]
    D <-->|Free-text questions| E["Gemini"]
```

GitHub Actions pulls Manhattan PLUTO lots and DOB NOW New Building filings daily at 11:17 UTC. Python and DuckDB apply nine input checks and five checks after transformation, including lot-ID uniqueness and row-count reconciliation. MotherDuck holds the clean parcel and filing tables, the FAR comparison and rankings, and records that explain matches and exclusions. In Streamlit's **Ask the data** view, Gemini drafts SQL from the table descriptions, the app checks it before running it, and Gemini summarizes the returned rows. Users can inspect the SQL and rows. **Site screening** uses fixed SQL for ranking and distance instead.

## Three decisions and tradeoffs

1. **Rank each use separately.** For residential, commercial, and community facility uses, I subtract built FAR from the PLUTO reference FAR, then multiply a positive gap by lot area. This makes rankings comparable within each scenario. The same lot can appear in more than one scenario, so their results cannot be added.
2. **Join on the tax-lot ID.** Matching by borough, block and lot avoids ambiguous addresses. I count distinct filing IDs and retain unlinked source rows for review. Exact matching can miss filings for lots whose identifiers changed.
3. **Treat nearby filings as context.** The shortlist defaults to lots without a matched New Building filing. Once a target is selected, the app searches other lots within 500 meters over the past 24 months. These defaults make the results easy to review, but a missing match does not mean a lot has no development plans.

## What it does well and where it stops

The app can show the five highest-ranked lots in each FAR scenario and help look up nearby applications. The gap area is a screening estimate. Buildable area, transferable rights, and conversion eligibility require separate due diligence. The map uses approximate PLUTO locations and straight-line distances. A filing does not confirm a permit or a construction start.

## What leaves my control

The chat sends the question and table descriptions to Gemini to draft SQL, then sends selected result rows for the explanation. These are public city records. I would keep private questions and rows out of this flow until approved privacy controls were in place.

## AI use

I used ChatGPT to help implement and test the app, troubleshoot deployment, and draft and revise the presentation and documentation.
