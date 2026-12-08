import unittest

import duckdb

from site_screen import candidate_rows, nearby_rows


class SiteScreenTest(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect()
        self.addCleanup(self.con.close)
        self.con.execute("ATTACH ':memory:' AS course")
        self.con.execute("""
            CREATE TABLE course.main.manhattan_parcels_clean AS
            SELECT '' AS bbl, '' AS address, 40.75::DOUBLE AS latitude, -74.0::DOUBLE AS longitude
            WHERE FALSE;
            INSERT INTO course.main.manhattan_parcels_clean VALUES
            ('1000000001', 'Target', 40.7500, -74.0),
            ('1000000002', 'Near', 40.7510, -74.0),
            ('1000000003', 'Far', 40.7600, -74.0),
            ('1000000004', 'No coordinates', NULL, NULL),
            ('1000000005', 'Old filing', 40.7505, -74.0),
            ('1000000006', 'Second neighbor', 40.7515, -74.0);
            CREATE TABLE course.main.manhattan_dob_new_buildings
              (job_filing_number VARCHAR, filing_date TIMESTAMP, filing_status VARCHAR,
               bbl VARCHAR, dob_address VARCHAR);
            INSERT INTO course.main.manhattan_dob_new_buildings VALUES
            ('near-1', current_date - 20, 'Submitted', '1000000002', 'Near'),
            ('near-1', current_date - 20, 'Submitted', '1000000002', 'Near'),
            ('near-1', current_date - 10, 'On Hold', '1000000002', 'Near'),
            ('target', current_date - 2, 'Submitted', '1000000001', 'Target'),
            ('outside', current_date - 2, 'Submitted', '1000000003', 'Far'),
            ('missing', current_date - 2, 'Submitted', '1000000004', NULL),
            ('old-first', current_date - INTERVAL 50 MONTH, 'Submitted', '1000000005', 'Old'),
            ('old-first', current_date - 2, 'Submitted', '1000000005', 'Old'),
            ('second', current_date - 2, 'Submitted', '1000000006', NULL),
            ('future', current_date + 2, 'Submitted', '1000000006', NULL);
            CREATE TABLE course.main.manhattan_far_comparison AS
            SELECT p.*, 'C6' AS zonedist1, 5 AS landuse, 'O4' AS bldgclass,
                   2000 AS lotarea, 2000 AS bldgarea, 1.0 AS builtfar, 5.0 AS reference_far,
                   4.0 AS far_gap, x.area AS positive_gap_area_proxy_sqft,
                   NULL::VARCHAR AS landmark, NULL::VARCHAR AS histdist, 'test' AS version,
                   x.has_nb AS has_nb_filing, x.has_nb::INT AS nb_filing_count,
                   NULL::VARCHAR AS latest_nb_filing_number, NULL::DATE AS latest_nb_filing_date,
                   NULL::VARCHAR AS latest_nb_filing_status, x.scenario AS use_type
            FROM (VALUES ('1000000001','commercial',8000,false),
                         ('1000000002','commercial',10000,true),
                         ('1000000004','residential',2000,false),
                         ('1000000006','commercial',0,false))
                 x(bbl,scenario,area,has_nb)
            JOIN course.main.manhattan_parcels_clean p ON p.bbl = x.bbl;
        """)

    def test_target_selection_and_far_fields(self):
        rows = candidate_rows(self.con, "commercial", True)
        self.assertEqual(rows.bbl.tolist(), ["1000000001"])
        row = rows.iloc[0]
        self.assertEqual((row.address, row.zonedist1, row.lotarea), ("Target", "C6", 2000))
        self.assertEqual((row.builtfar, row.reference_far, row.far_gap), (1.0, 5.0, 4.0))
        self.assertEqual(row.positive_gap_area_proxy_sqft, 8000)
        self.assertEqual(candidate_rows(self.con, "commercial", False).bbl.tolist(),
                         ["1000000002", "1000000001"])
        self.assertEqual(candidate_rows(self.con, "residential", True).bbl.tolist(),
                         ["1000000004"])

    def test_nearby_filings_use_other_lots_distance_and_first_date(self):
        rows = nearby_rows(self.con, "1000000001", 500, 24)
        self.assertEqual(rows.job_filing_number.tolist(), ["near-1", "second"])
        self.assertAlmostEqual(rows.iloc[0].distance_m, 111.2, places=1)
        self.assertEqual(rows.iloc[0].reported_status, "Conflicting source statuses: On Hold; Submitted")
        self.assertEqual(rows.iloc[1].address, "Second neighbor")
        self.assertTrue(nearby_rows(self.con, "1000000001", 100, 24).empty)
        self.assertTrue(nearby_rows(self.con, "1000000004", 500, 24).empty)
