"""Stable SQL and summaries for the two demo questions."""

RECENT_QUESTION = "What are the five most recent New Building filings in Manhattan? Show the address, filing number, filing date, and reported status. Use distinct filing IDs."
TOP_QUESTION = "List the top five Manhattan parcels in each use scenario (residential, commercial, and community facility) ranked by positive FAR-gap area proxy (FAR gap × lot area). Show use type, rank, address, BBL, primary zoning, lot area, built FAR, reference FAR, FAR gap, and gap area in square feet. Return 15 rows, ordered by use type and rank."

RECENT_SQL = """
WITH filings AS (
    SELECT job_filing_number,
           string_agg(DISTINCT dob_address, ' / ' ORDER BY dob_address) AS address,
           min(filing_date) AS first_filed_at,
           CASE WHEN count(DISTINCT filing_status) > 1
                THEN 'Conflicting source statuses: ' ||
                     string_agg(DISTINCT filing_status, '; ' ORDER BY filing_status)
                ELSE max(filing_status)
           END AS reported_status
    FROM course.main.manhattan_dob_new_buildings
    WHERE NULLIF(trim(job_filing_number), '') IS NOT NULL
    GROUP BY job_filing_number
)
SELECT address, job_filing_number, CAST(first_filed_at AS DATE) AS first_filing_date,
       reported_status
FROM filings
WHERE first_filed_at IS NOT NULL
ORDER BY first_filed_at DESC, job_filing_number
LIMIT 5
""".strip()

TOP_SQL = """
SELECT use_type, screening_rank, address, bbl, zonedist1 AS primary_zoning,
       lotarea AS lot_area_sqft, builtfar AS built_far, reference_far, far_gap,
       positive_gap_area_proxy_sqft AS gap_area_sqft
FROM course.main.manhattan_far_ranking
WHERE screening_rank <= 5 AND positive_gap_area_proxy_sqft > 0
ORDER BY use_type, screening_rank, bbl
""".strip()


def _normalized(text):
    return " ".join(text.casefold().split())


QUERIES = {
    _normalized(RECENT_QUESTION): (RECENT_SQL, "recent"),
    _normalized(TOP_QUESTION): (TOP_SQL, "top"),
}


def fixed_query(question):
    return QUERIES.get(_normalized(question))


def fixed_summary(kind, count):
    if not count:
        return "No matching records were found in the published dataset."
    if kind == "recent":
        return (f"Showing {count} distinct DOB NOW New Building filing IDs, newest first by "
                "first observed filing date. The reported status is from DOB NOW; a filing does not "
                "confirm construction.")
    return (f"Showing {count} ranked parcel rows, up to five per use scenario. The ranking uses "
            "positive FAR gap × lot area as a screening estimate, not as verified buildable area.")
