import tomllib
import unittest
from collections import Counter

import duckdb

from demo_queries import RECENT_QUESTION, TOP_QUESTION, fixed_query, fixed_summary


class DemoQueryTests(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect()
        self.addCleanup(self.con.close)
        self.con.execute("ATTACH ':memory:' AS course")

    def test_configuration_matches_the_fixed_demo_questions(self):
        with open("app.toml", "rb") as f:
            examples = tomllib.load(f)["examples"]
        self.assertIn(RECENT_QUESTION, examples)
        self.assertIn(TOP_QUESTION, examples)
        self.assertIsNotNone(fixed_query(TOP_QUESTION.lower()))
        self.assertIsNone(fixed_query("List only commercial parcels in Chelsea."))

    def test_distinct_filing_ids_and_first_observed_date(self):
        self.con.execute("""
            CREATE TABLE course.main.manhattan_dob_new_buildings
              (job_filing_number VARCHAR, dob_address VARCHAR, filing_date DATE, filing_status VARCHAR);
            INSERT INTO course.main.manhattan_dob_new_buildings VALUES
            ('A', '1 First St', '2026-12-01', 'Approved'),
            ('A', '1 First St', '2026-12-07', 'Withdrawn'),
            ('B', '2 First St', '2026-12-05', 'Submitted'),
            ('C', '3 First St', NULL, 'Submitted');
        """)
        rows = self.con.execute(fixed_query(RECENT_QUESTION)[0]).fetchall()
        self.assertEqual([r[1] for r in rows], ["B", "A"])
        self.assertEqual(str(rows[1][2]), "2026-12-01")
        self.assertEqual(rows[1][3], "Conflicting source statuses: Approved; Withdrawn")

    def test_five_rows_per_use(self):
        self.con.execute("""
            CREATE TABLE course.main.manhattan_far_ranking AS
            SELECT use_type, r AS screening_rank, 'Mock address' AS address,
                   ('1' || r::VARCHAR) AS bbl, 'R8' AS zonedist1,
                   1000 AS lotarea, 1 AS builtfar, 5 AS reference_far, 4 AS far_gap,
                   4000 AS positive_gap_area_proxy_sqft
            FROM (VALUES ('residential'), ('commercial'), ('community_facility')) types(use_type)
            CROSS JOIN range(1, 8) ranks(r);
        """)
        rows = self.con.execute(fixed_query(TOP_QUESTION)[0]).fetchall()
        self.assertEqual(Counter(r[0] for r in rows), dict.fromkeys(
            ["commercial", "residential", "community_facility"], 5))
        self.assertIn("15 ranked parcel rows", fixed_summary("top", len(rows)))
