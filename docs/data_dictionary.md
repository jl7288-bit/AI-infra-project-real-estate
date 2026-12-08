

# Data dictionary

## Source and refresh

The parcel and FAR tables use NYC PLUTO data from the Socrata API, filtered to `borough = 'MN'`.
API documentation: https://dev.socrata.com/foundry/data.cityofnewyork.us/64uk-42ks
The `version` column records the PLUTO release returned by each run. GitHub Actions is configured to run daily at 11:17 UTC and supports manual runs.
Each successful run downloads a full Manhattan snapshot and replaces the published tables. Failed validation stops publication. Historical snapshots are not retained.
Column types below describe the transformation SQL. Examples illustrate individual values, not one complete parcel record.

## 1. manhattan_parcels_clean

**Table name on MotherDuck:** `course.main.manhattan_parcels_clean`
**One row is:** One Manhattan tax lot identified by its normalized BBL.
**Source:** The filtered PLUTO API snapshot described above.
**Removed on purpose:** Other boroughs are excluded. Water lots (`BldgClass = Z6`, `PLUTOMapID = 4`, or normalized address exactly `BODY OF WATER`) and parking facilities (`LandUse = 10`) are removed. Parks, small lots, and high-built-FAR parcels remain. Missing classification alone does not exclude a parcel. This does not clip water portions from partially submerged lots. Blank text and unsuccessful numeric conversions become NULL.

| Column | Type | What it means | Units or allowed values | Example |
|---|---|---|---|---|
| bbl | VARCHAR | Normalized borough-block-lot identifier | Ten-digit text identifier | 1011870003 |
| borough | VARCHAR | Borough abbreviation | MN | MN |
| address | VARCHAR | Parcel address or descriptive label | Text or NULL | RIVERSIDE PARK |
| landuse | INTEGER | PLUTO land-use category | Source code or NULL | 9 |
| zonedist1 | VARCHAR | First recorded zoning district | Uppercase text or NULL | R10A |
| lotarea | DOUBLE | Source tax-lot area | Square feet or NULL | 10000 |
| bldgarea | DOUBLE | Source total building floor area | Square feet or NULL | 20000 |
| builtfar | DOUBLE | Existing total built floor area ratio | Ratio or NULL | 2.0 |
| residfar | DOUBLE | PLUTO residential reference FAR | Ratio or NULL | 3.44 |
| commfar | DOUBLE | PLUTO commercial reference FAR | Ratio or NULL | 10.0 |
| facilfar | DOUBLE | PLUTO community-facility reference FAR | Ratio or NULL | 6.5 |
| landmark | VARCHAR | Landmark designation information | Text or NULL | NULL |
| histdist | VARCHAR | Historic-district designation information | Text or NULL | NULL |
| version | VARCHAR | PLUTO release identifier | One nonempty version per snapshot | 26v2 |
| retrieved_at | TIMESTAMP WITH TIME ZONE | Clean-table transformation time | Timestamp, not the source update date | 2026-11-23 11:17:00+00 |

**Limits:** Manhattan only; one snapshot cannot show historical changes. Reference FAR values do not establish complete parcel-specific development rights.
**Example questions:** How many parcels are included? What zoning and FAR values are recorded for a given BBL?

## 2. manhattan_far_comparison

**Table name on MotherDuck:** `course.main.manhattan_far_comparison`
**One row is:** One parcel under one of three use scenarios.
**Source:** `manhattan_parcels_with_dob`. All clean parcel columns and the DOB enrichment columns from `manhattan_parcels_with_dob` are retained, with four additional columns below. Source is the one-row-per-parcel enrichment.
**Removed on purpose:** No parcel-scenario rows are removed. Invalid comparisons receive NULL calculated values.

| Column | Type | What it means | Units or allowed values | Example |
|---|---|---|---|---|
| use_type | VARCHAR | Use scenario | residential, commercial, community_facility | residential |
| reference_far | DOUBLE | residfar, commfar, or facilfar for the scenario | Ratio or NULL | 3.44 |
| far_gap | DOUBLE | reference_far minus builtfar | Positive, zero, negative, or NULL | 2.31 |
| positive_gap_area_proxy_sqft | DOUBLE | Positive far_gap multiplied by valid positive lotarea | Square feet or NULL | 23100 |

**Calculation rules:** far_gap requires finite reference_far > 0 and finite builtfar >= 0. The area proxy additionally requires far_gap > 0 and finite lotarea > 0. Otherwise the calculated value is NULL.
**Limits:** Each scenario uses the same total built FAR, not existing floor area for that individual use. Scenarios overlap and cannot be added as independent capacity. The proxy is not verified buildable floor area.
**Example questions:** How do the three reference FAR values compare with existing built FAR for a parcel? Which comparisons have positive gaps?

## 3. manhattan_far_summary

**Table name on MotherDuck:** `course.main.manhattan_far_summary`
**One row is:** One combination of zonedist1, use_type, and version.
**Source:** `manhattan_far_comparison`. No comparison rows are removed from group counts; missing zoning remains a NULL group.

| Column | Type | What it means | Units or allowed values | Example |
|---|---|---|---|---|
| zonedist1 | VARCHAR | First zoning district defining the group | Zoning label or NULL | R10A |
| use_type | VARCHAR | Use scenario defining the group | Same three scenarios as above | residential |
| version | VARCHAR | Source release defining the group | Version text | 26v2 |
| parcel_count | BIGINT | Number of parcel-scenario rows in the group | Count | 100 |
| comparable_parcels | BIGINT | Number with non-NULL far_gap | Count | 90 |
| not_comparable_parcels | BIGINT | parcel_count minus comparable_parcels | Count | 10 |
| positive_gap_parcels | BIGINT | Number with far_gap > 0 | Count | 60 |
| avg_far_gap | DOUBLE | Mean of non-NULL gaps, including zero and negative gaps; rounded to 3 decimals | Ratio or NULL | 1.25 |
| parcels_with_positive_area_proxy | BIGINT | Number with non-NULL area proxy | Count | 55 |
| positive_gap_area_proxy_sqft | DOUBLE | Sum of non-NULL area proxies; rounded to 2 decimals | Square feet or NULL | 500000 |

**Limits:** Counts can be summed across zoning groups within one scenario and version, but summing across scenarios counts parcels repeatedly. Groups without valid area proxies have NULL sums. Proxy totals are not confirmed development capacity.
**Example questions:** Which scenario has the most positive-gap parcels? How do average gaps vary across zoning districts?

## 4. manhattan_far_ranking

**Table name on MotherDuck:** `course.main.manhattan_far_ranking`
**One row is:** One parcel-scenario combination with far_gap > 0.
**Source:** `manhattan_far_comparison`. Zero, negative, and NULL gaps are excluded. Positive-gap rows with NULL area proxies remain.
**Columns:** bbl, address, landuse, zonedist1, use_type, lotarea, builtfar, reference_far, far_gap, positive_gap_area_proxy_sqft, landmark, histdist, version, and retrieved_at retain the types, meanings, and units defined above.
**Additional column:** screening_rank (BIGINT): row number starting at 1 within each use_type and version. Sort order is area proxy descending with NULL last, then far_gap descending, then bbl ascending.
**Limits:** All qualifying rows are retained, not just the top three. Parks remain; identified water lots and parking facilities are excluded. Rankings do not establish ownership, availability, legal buildability, or financial feasibility. ZAP is not integrated.
**Example questions:** Which three parcels rank highest in each scenario? Which leading records need further investigation because of their land use or address label?

## Additional sources, exclusions and DOB NOW

DOB NOW source: https://data.cityofnewyork.us/Housing-Development/DOB-NOW-Build-Job-Application-Filings/w9ak-ipjd
API: https://data.cityofnewyork.us/resource/w9ak-ipjd.json
Scope: Manhattan, job_type = 'New Building', all available filing dates and statuses.
PLUTO classification reference: https://s-media.nyc.gov/agencies/dcp/assets/files/pdf/data-tools/bytes/pluto_datadictionary.pdf
Building class Z6 means land under water; PLUTOMapID 4 identifies wholly underwater lots absent from the shoreline-clipped MapPLUTO. LandUse 10 means parking facilities (including garages). This is a lot-classification filter, not a geometric shoreline clip. Parks are not excluded.

The pipeline fetches both complete snapshots before validation. A download exceeding its cap or an empty DOB snapshot fails rather than claiming there are no applications. Dates and identifiers that cannot be normalized are retained for audit. No historical snapshots are retained.

### Added PLUTO columns
- bldgclass (VARCHAR): normalized source building class.
- plutomapid (INTEGER): source PLUTO/MapPLUTO coverage indicator.

### manhattan_parcel_exclusions
One row per excluded PLUTO BBL. Columns: bbl, address, landuse, bldgclass, plutomapid, exclusion_reason, version.
exclusion_reason is parking_facility, water, or both separated by '; '. These rows do not enter clean parcels, comparison, summary, or ranking.

### manhattan_dob_new_buildings
One row per downloaded source record. Filing identifiers are not unique in the source: all records, including exact duplicates and conflicting statuses, are retained for audit. Count DISTINCT job_filing_number for filings; do not count raw rows as applications.
- job_filing_number (VARCHAR): full filing ID including suffix.
- job_number (VARCHAR): filing ID before the first hyphen; used to count distinct jobs without counting each amendment as a separate job.
- filing_status (VARCHAR): source status, not recoded as active/inactive.
- dob_address (VARCHAR): source house number and street.
- borough, block, lot, bin, job_type (VARCHAR): source identifying fields.
- filing_date (TIMESTAMP): source filing date, not a status-update date.
- job_description (VARCHAR): reported work description.
- bbl (VARCHAR): '1' + five-digit block + four-digit lot. Invalid or missing components become NULL, never rounded or truncated.
- retrieved_at (TIMESTAMP WITH TIME ZONE): pipeline transformation time.

### manhattan_dob_nb_by_parcel
One row per non-NULL DOB BBL.
- nb_filing_count (BIGINT): distinct job_filing_number count for this BBL.
- nb_job_count (BIGINT): distinct job_number count.
- latest_nb_filing_date (TIMESTAMP): maximum filing date.
- latest_nb_filing_number, latest_nb_filing_status (VARCHAR): record with latest filing date, ties broken by filing ID descending; NULL dates last. All source statuses for the selected filing ID and BBL are compared. Multiple statuses are listed with the prefix 'Conflicting source statuses:' rather than choosing one arbitrarily. This is NOT a consolidated current project status.

### manhattan_parcels_with_dob
LEFT JOIN of clean parcels to manhattan_dob_nb_by_parcel. Exactly one row per retained BBL.
All clean columns plus nb_filing_count, nb_job_count (zero when unmatched), has_nb_filing (BOOLEAN), latest_nb_filing_date, latest_nb_filing_number, latest_nb_filing_status (NULL when unmatched).
These DOB columns also appear in manhattan_far_comparison and manhattan_far_ranking.

### manhattan_dob_nb_match_audit
One row per downloaded source record, all DOB detail columns plus match_status:
matched = matches retained PLUTO; excluded_parcel = matches excluded water/parking lot; invalid_bbl = invalid components; not_in_current_pluto = no current PLUTO match.
Use this table to assess match coverage. Do not drop or silently reassign unmatched filings. Tax lot changes and condominium billing lots can prevent a match. No address fuzzy matching or historical BBL crosswalk is applied.

### Interpretation and example questions
No match means no matching record in this DOB NOW snapshot, NOT no planned development.
Legacy BIS, pre-filing drafts, permit records, zoning diagrams, and air-rights agreements are not included. A New Building filing does not establish construction commencement, current permit validity, ownership, buildability, or transferable air rights. Proposed floors or areas are not subtracted from the PLUTO FAR proxy.
Examples: Which screened parcels have NB filings? What statuses are reported for a given BBL? How many distinct NB jobs match retained parcels? Why was a parcel excluded?

The exact normalized address BODY OF WATER is also excluded because the live PLUTO snapshot contains a water-labeled lot not captured by the two classification codes. This rule does not match ordinary street names containing WATER.

## Maps and charts
The clean, enriched, FAR comparison, and ranking tables include latitude and longitude (DOUBLE): WGS84 approximate tax-lot location from PLUTO. Coordinates outside the broad NYC envelope (40.45–40.95 latitude, -74.30–-73.65 longitude), missing values, and failed numeric conversions become NULL as a pair; the parcel is retained. This is a point map, not a parcel-boundary map.
For map questions return latitude, longitude, bbl and address, one row per parcel. Maps show only returned rows (at most 200), omit invalid coordinates and combine identical coordinate pairs into one point. Always retain SQL, result table and explanation. No coordinates are inferred from address text.
Bar charts compare returned categories and line charts use returned date measures. For distinct filing trends, first group by job_filing_number using MIN(filing_date), then aggregate by month; this counts each filing ID once using its first observed source filing date, not a status update or construction date. PLUTO is a single snapshot and cannot support historical FAR changes.

## Site screening in the app

The Site screening view queries the existing MotherDuck tables directly. Choose one of residential, commercial, or community facility. The shortlist shows up to 25 parcels with a positive and finite gap area proxy, sorted by that proxy descending, then FAR gap descending and BBL. The default optional filter uses `has_nb_filing IS FALSE`: no matching New Building filing in this snapshot. It does not exclude projects in other feeds or prove no plans exist.

The selected lot's address, BBL, primary zoning, lot and building areas, built and reference FAR, FAR gap, and area proxy come from `manhattan_far_comparison`. The nearby view looks for New Building filings on other BBLs joined to `manhattan_parcels_clean`. The approximate distance is great-circle distance between PLUTO point coordinates, not parcel boundary or walking distance. Matches lacking usable coordinates are outside this search.

The results use the earliest observed filing date for each filing ID and BBL, apply the selected radius and date window, and show up to 10 filings ordered by distance, then newest filing date. Duplicate source rows do not inflate the list, and conflicting reported statuses are shown together. The target parcel remains visible even when no nearby results are found. Nearby activity is context for due diligence, not a determination of buildable area, approval, or transferable rights.
