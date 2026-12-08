"""Fixed, parameterized queries for parcel screening and nearby filings."""

USE_SCENARIOS = {
    "residential": "Residential",
    "commercial": "Commercial",
    "community_facility": "Community Facility",
}

CANDIDATES_SQL = """
SELECT bbl, address, zonedist1, landuse, bldgclass, lotarea, bldgarea,
       builtfar, reference_far, far_gap, positive_gap_area_proxy_sqft,
       landmark, histdist, latitude, longitude, version, has_nb_filing,
       nb_filing_count, latest_nb_filing_number, latest_nb_filing_date,
       latest_nb_filing_status
FROM course.main.manhattan_far_comparison
WHERE use_type = ?
  AND positive_gap_area_proxy_sqft > 0
  AND isfinite(positive_gap_area_proxy_sqft)
  AND (NOT ? OR has_nb_filing IS FALSE)
ORDER BY positive_gap_area_proxy_sqft DESC, far_gap DESC, bbl
LIMIT 25
""".strip()

NEARBY_SQL = """
WITH subject AS (
    SELECT bbl, latitude, longitude
    FROM course.main.manhattan_parcels_clean
    WHERE bbl = ? AND latitude IS NOT NULL AND longitude IS NOT NULL
),
located_filings AS (
    SELECT d.job_filing_number, d.filing_date, d.filing_status, p.bbl,
           p.latitude, p.longitude,
           coalesce(d.dob_address, p.address) AS address,
           -- Great-circle distance in meters between approximate PLUTO points.
           12742017.6 * asin(sqrt(least(1.0,
               pow(sin(radians(p.latitude - s.latitude) / 2), 2)
               + cos(radians(s.latitude)) * cos(radians(p.latitude))
               * pow(sin(radians(p.longitude - s.longitude) / 2), 2)
           ))) AS distance_m
    FROM course.main.manhattan_dob_new_buildings d
    JOIN course.main.manhattan_parcels_clean p ON p.bbl = d.bbl
    CROSS JOIN subject s
    WHERE p.bbl <> s.bbl
      AND p.latitude IS NOT NULL AND p.longitude IS NOT NULL
),
recent_filings AS (
    SELECT bbl, job_filing_number, latitude, longitude, distance_m,
           max(address) AS address,
           min(filing_date) AS first_filing_date,
           CASE WHEN count(DISTINCT filing_status) > 1
                THEN 'Conflicting source statuses: ' ||
                     string_agg(DISTINCT filing_status, '; ' ORDER BY filing_status)
                ELSE max(filing_status) END AS reported_status
    FROM located_filings
    WHERE distance_m <= ?
    GROUP BY bbl, job_filing_number, latitude, longitude, distance_m
)
SELECT job_filing_number, address, bbl, CAST(first_filing_date AS DATE) AS filing_date,
       reported_status, distance_m, latitude, longitude
FROM recent_filings
WHERE first_filing_date >= current_date - to_months(CAST(? AS INTEGER))
  AND first_filing_date < current_date + INTERVAL 1 DAY
ORDER BY distance_m, first_filing_date DESC, job_filing_number, bbl
LIMIT 10
""".strip()


def candidate_rows(con, scenario, no_match_only):
    if scenario not in USE_SCENARIOS:
        raise ValueError("Unknown use scenario")
    return con.execute(CANDIDATES_SQL, [scenario, no_match_only]).fetchdf()


def nearby_rows(con, bbl, radius_m, months_back):
    return con.execute(NEARBY_SQL, [bbl, radius_m, months_back]).fetchdf()
