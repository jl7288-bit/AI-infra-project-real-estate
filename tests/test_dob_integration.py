"""Regression checks for parcel filters, DOB joining, and complete downloads."""
import copy
import tomllib
import unittest
from unittest.mock import patch
import duckdb
import pandas as pd
import pipeline

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        with open("project.toml", "rb") as f:
            self.cfg = tomllib.load(f)
        self.con = duckdb.connect()
        base = dict(borough="MN", address="TEST", landuse="01", bldgclass="A1",
                    plutomapid="1", latitude="40.75", longitude="-73.98", zonedist1="R8", lotarea="1000", bldgarea="1000",
                    builtfar="1", residfar="6", commfar="2", facilfar="6",
                    landmark=None, histdist=None, version="test")
        lots = []
        for i in range(1, 8):
            lots.append(dict(base, bbl=f"100001000{i}"))
        lots[1]["landuse"] = "10"
        lots[2]["bldgclass"] = "Z6"
        lots[3]["plutomapid"] = "4"
        lots[4].update(landuse=None, bldgclass=None, plutomapid=None, latitude="0", longitude="0")
        lots[5].update(landuse="09", bldgclass="Q1")
        lots[6]["address"] = "BODY OF WATER"
        pipeline.load(self.con, pd.DataFrame(lots))
        dob = dict(borough="Manhattan", block="00001", lot="0001",
                   bin="1000001", job_type="New Building", house_no="1",
                   street_name="TEST", job_description="TEST")
        filings = [
            dict(dob, job_filing_number="M1-I1", filing_status="Approved", filing_date="2025-01-01"),
            dict(dob, job_filing_number="M1-P1", filing_status="Objections", filing_date="2025-02-01"),
            dict(dob, job_filing_number="M2-I1", filing_status="Submitted", filing_date="2025-03-01"),
            dict(dob, lot="2", job_filing_number="M3-I1", filing_status="Approved", filing_date=None),
            dict(dob, lot="9", job_filing_number="M4-I1", filing_status="Approved", filing_date=None),
            dict(dob, lot="1.5", job_filing_number="M5-I1", filing_status=None, filing_date=None),
        ]
        pipeline.load(self.con, pd.DataFrame(filings), "raw_dob")

    def tearDown(self):
        self.con.close()

    def test_filters_and_noninflating_join(self):
        pipeline.transform(self.con, self.cfg["tables"])
        pipeline.validate(self.con, self.cfg["post_checks"], require_raw=False)
        self.assertEqual(self.con.sql("SELECT count(*) FROM manhattan_parcels_clean").fetchone()[0], 3)
        self.assertEqual(self.con.sql("SELECT count(*) FROM manhattan_parcel_exclusions").fetchone()[0], 4)
        self.assertEqual(self.con.sql("SELECT nb_filing_count,nb_job_count,latest_nb_filing_status FROM manhattan_parcels_with_dob WHERE bbl='1000010001'").fetchone(), (3,2,"Submitted"))
        self.assertEqual(self.con.sql("SELECT count(*) FROM manhattan_far_comparison").fetchone()[0], 9)
        self.assertEqual(self.con.sql("SELECT sum(positive_gap_area_proxy_sqft) FROM manhattan_far_comparison WHERE use_type='residential'").fetchone()[0], 15000)
        self.assertEqual(dict(self.con.sql("SELECT match_status,count(*) FROM manhattan_dob_nb_match_audit GROUP BY 1").fetchall()), {"matched":3,"excluded_parcel":1,"not_in_current_pluto":1,"invalid_bbl":1})
        self.assertEqual(self.con.sql("SELECT has_nb_filing,nb_job_count,latest_nb_filing_status FROM manhattan_parcels_with_dob WHERE bbl='1000010005'").fetchone(), (False,0,None))
        self.assertEqual(self.con.sql("SELECT latitude,longitude FROM manhattan_parcels_clean WHERE bbl='1000010005'").fetchone(), (None,None))
        self.assertEqual(self.con.sql("SELECT latitude,longitude FROM manhattan_far_ranking WHERE bbl='1000010001' LIMIT 1").fetchone(), (40.75,-73.98))
        # Query examples in the app and report must remain executable.
        for q in self.cfg.get("report", []):
            self.con.sql(q["sql"]).fetchall()

    def test_empty_dob_fails(self):
        self.con.sql("DELETE FROM raw_dob")
        checks = [c for c in self.cfg["checks"] if c["name"].startswith("DOB")]
        with self.assertRaises(pipeline.ValidationError):
            pipeline.validate(self.con, checks)

    def test_duplicate_records_and_conflicting_statuses(self):
        self.con.sql("INSERT INTO raw_dob SELECT * FROM raw_dob WHERE job_filing_number='M2-I1'")
        self.con.sql("INSERT INTO raw_dob SELECT * REPLACE ('Filing Withdrawn' AS filing_status) FROM raw_dob WHERE job_filing_number='M2-I1' LIMIT 1")
        checks = [c for c in self.cfg["checks"] if c["name"].startswith("DOB")]
        pipeline.validate(self.con, checks)
        pipeline.transform(self.con, self.cfg["tables"])
        pipeline.validate(self.con, self.cfg["post_checks"], require_raw=False)
        self.assertEqual(self.con.sql("SELECT nb_filing_count,nb_job_count,latest_nb_filing_status FROM manhattan_parcels_with_dob WHERE bbl='1000010001'").fetchone(),
                         (3, 2, "Conflicting source statuses: Filing Withdrawn; Submitted"))
        self.assertEqual(self.con.sql("SELECT count(*) FROM manhattan_dob_nb_match_audit").fetchone()[0], 8)

    def test_truncation_is_rejected(self):
        with patch("pipeline.get_json", side_effect=[[{"x":"1"},{"x":"2"}],[{"x":"3"}]]), patch("pipeline.time.sleep"):
            with self.assertRaises(ValueError):
                pipeline.extract_socrata(dict(url="fixture", max_rows=2, require_complete=True))

    def test_exact_cap_and_short_page(self):
        for responses in ([[{"x":"1"},{"x":"2"}],[]], [[{"x":"1"}]]):
            with patch("pipeline.get_json", side_effect=copy.deepcopy(responses)), patch("pipeline.time.sleep"):
                df = pipeline.extract_socrata(dict(url="fixture", max_rows=2, require_complete=True))
                self.assertEqual(len(df), len(responses[0]))

if __name__ == "__main__":
    unittest.main()
