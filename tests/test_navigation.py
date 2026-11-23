import tempfile
import unittest
from pathlib import Path

from edu_vision.config import load_config
from edu_vision.logging_setup import setup_logging
from edu_vision.navigation import NavigationGuide, WaypointStore, direction_word, haversine_m, initial_bearing_deg
from edu_vision.sos.models import LocationFix


class FakeProvider:
    name = "fake-gps"

    def __init__(self, fix):
        self.fix = fix

    def get_location(self):
        return self.fix


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = load_config(use_env=False)
        self.cfg["paths"]["data_dir"] = self.tmp.name
        self.cfg["navigation"]["waypoints_file"] = str(Path(self.tmp.name) / "waypoints.json")
        self.log = setup_logging(self.cfg, force_stdout=True)
        self.spoken = []

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, key, **kwargs):
        self.spoken.append(key)
        return True

    def test_geo_helpers(self):
        self.assertAlmostEqual(haversine_m(0, 0, 0, 1), 111195, delta=200)
        self.assertAlmostEqual(initial_bearing_deg(0, 0, 0, 1), 90, delta=1)
        self.assertEqual(direction_word(90, "en"), "east")

    def test_waypoint_store_round_trip(self):
        store = WaypointStore(self.cfg, self.log)
        store.add("Home", 20.0, 77.0, "front door")
        self.assertEqual([w.name for w in store.list()], ["Home"])
        self.assertIsNotNone(store.get("home"))
        self.assertTrue(store.remove("HOME"))
        self.assertEqual(store.list(), [])

    def test_waypoint_store_rejects_bad_coordinates(self):
        store = WaypointStore(self.cfg, self.log)
        with self.assertRaises(ValueError):
            store.add("Nowhere", 95.0, 0.0)

    def test_guidance_and_arrival(self):
        provider = FakeProvider(LocationFix(20.0, 77.0, source="test"))
        guide = NavigationGuide(self.cfg, self.log, say=self.say, location_provider=provider)
        guide.save("Shop", 20.001, 77.001)
        started = guide.go("Shop")
        self.assertEqual(started.state, "set")
        self.assertIsNotNone(started.distance_m)
        self.assertIn("nav_guidance", self.spoken)
        provider.fix = LocationFix(20.001, 77.001, source="test")
        arrived = guide.update()
        self.assertEqual(arrived.state, "arrived")
        self.assertIsNone(guide.destination)

    def test_unknown_location_refuses_guidance(self):
        provider = FakeProvider(LocationFix())
        guide = NavigationGuide(self.cfg, self.log, say=self.say, location_provider=provider)
        guide.save("Home", 20.0, 77.0)
        result = guide.go("Home")
        self.assertEqual(result.state, "location_unknown")
        self.assertIn("nav_location_unknown", self.spoken)

    def test_save_current_requires_location(self):
        guide = NavigationGuide(
            self.cfg, self.log, say=self.say,
            location_provider=FakeProvider(LocationFix()),
        )
        self.assertEqual(guide.save_current("Here").state, "location_unknown")


if __name__ == "__main__":
    unittest.main()
