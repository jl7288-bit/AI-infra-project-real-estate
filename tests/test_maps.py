import unittest
import pandas as pd
from app_visuals import map_points

class MapTests(unittest.TestCase):
    def test_invalid_and_repeated_locations(self):
        df = pd.DataFrame({"latitude":["40.75","40.75",None,"bad","0","-73.9","inf"],
                           "longitude":["-73.98","-73.98","-74","-74","0","40.7","-74"]})
        points = map_points(df)
        self.assertEqual(points.to_dict("records"), [{"latitude":40.75,"longitude":-73.98}])
        self.assertEqual(len(df), 7)

    def test_no_location_or_empty_results(self):
        self.assertIsNone(map_points(pd.DataFrame({"count":[3]})))
        self.assertTrue(map_points(pd.DataFrame({"latitude":[],"longitude":[]})).empty)
        self.assertTrue(map_points(pd.DataFrame({"lat":[0],"lon":[0]})).empty)

    def test_aliases_and_single_point(self):
        points = map_points(pd.DataFrame({"LAT":[40.8],"LON":[-73.95]}))
        self.assertEqual(len(points), 1)

if __name__ == "__main__":
    unittest.main()
