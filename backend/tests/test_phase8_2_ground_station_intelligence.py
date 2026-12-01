from __future__ import annotations

import math
import os
import tempfile
import unittest

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from astroguard_api.space_intelligence import ground_station_intelligence as ground


class GroundStationGeometryTests(unittest.TestCase):
    def test_equatorial_station_ecef_is_finite(self):
        result = ground._station_ecef_km(0.0, 0.0, 0.0)

        self.assertEqual(len(result), 3)
        self.assertTrue(all(math.isfinite(value) for value in result))
        self.assertAlmostEqual(result[0], 6378.137, places=3)
        self.assertAlmostEqual(result[1], 0.0, places=6)
        self.assertAlmostEqual(result[2], 0.0, places=6)

    def test_north_pole_station_ecef_is_finite(self):
        result = ground._station_ecef_km(90.0, 0.0, 0.0)

        self.assertTrue(all(math.isfinite(value) for value in result))
        self.assertAlmostEqual(result[0], 0.0, places=5)
        self.assertAlmostEqual(result[1], 0.0, places=5)
        self.assertAlmostEqual(result[2], 6356.752, places=2)

    def test_longitude_rotation_changes_ecef_position(self):
        first = ground._station_ecef_km(0.0, 0.0, 0.0)
        second = ground._station_ecef_km(0.0, 90.0, 0.0)

        self.assertNotAlmostEqual(first[0], second[0], places=2)
        self.assertNotAlmostEqual(first[1], second[1], places=2)

    def test_invalid_latitude_is_rejected(self):
        with self.assertRaises(ValueError):
            ground._station_ecef_km(91.0, 0.0, 0.0)

    def test_invalid_longitude_is_rejected(self):
        with self.assertRaises(ValueError):
            ground._station_ecef_km(0.0, 181.0, 0.0)

    def test_station_directly_above_has_high_elevation(self):
        station = {
            "latitude": 0.0,
            "longitude": 0.0,
            "altitude_m": 0.0,
        }

        station_ecef = ground._station_ecef_km(0.0, 0.0, 0.0)

        satellite_ecef = (
            station_ecef[0] + 500.0,
            station_ecef[1],
            station_ecef[2],
        )

        angles = ground._look_angles(satellite_ecef, station)

        self.assertAlmostEqual(angles["elevation_deg"], 90.0, places=5)
        self.assertGreater(angles["range_km"], 0.0)

    def test_satellite_on_horizon_has_zero_elevation(self):
        station = {
            "latitude": 0.0,
            "longitude": 0.0,
            "altitude_m": 0.0,
        }

        station_ecef = ground._station_ecef_km(0.0, 0.0, 0.0)

        # At the equator, positive Y is locally east.
        satellite_ecef = (
            station_ecef[0],
            station_ecef[1] + 500.0,
            station_ecef[2],
        )

        angles = ground._look_angles(satellite_ecef, station)

        self.assertAlmostEqual(angles["elevation_deg"], 0.0, places=5)
        self.assertAlmostEqual(angles["azimuth_deg"], 90.0, places=5)

    def test_gmst_is_bounded(self):
        jd, fraction = ground._julian_date(
            datetime(2026, 1, 1, tzinfo=timezone.utc)
        )

        angle = ground._gmst_radians(jd, fraction)

        self.assertTrue(math.isfinite(angle))
        self.assertGreaterEqual(angle, 0.0)
        self.assertLess(angle, 2.0 * math.pi)

    def test_teme_to_ecef_preserves_vector_norm(self):
        vector = (7000.0, 1000.0, 2000.0)

        transformed = ground._teme_to_ecef(
            vector,
            datetime(2026, 1, 1, tzinfo=timezone.utc),
        )

        before = math.sqrt(sum(value * value for value in vector))
        after = math.sqrt(sum(value * value for value in transformed))

        self.assertAlmostEqual(before, after, places=7)


class GroundStationPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "stations.sqlite3"

        self.env_patch = patch.dict(
            os.environ,
            {"ASTROGUARD_GROUND_STATION_DB": str(self.db_path)},
        )
        self.env_patch.start()

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_create_and_read_station(self):
        created = ground.create_ground_station(
            {
                "name": "Test Station",
                "latitude": 28.6139,
                "longitude": 77.2090,
                "altitude_m": 216.0,
                "minimum_elevation_deg": 10.0,
                "description": "Deterministic test station",
            }
        )

        loaded = ground.get_ground_station(created["station_id"])

        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["name"], "Test Station")
        self.assertAlmostEqual(loaded["latitude"], 28.6139)
        self.assertAlmostEqual(loaded["longitude"], 77.2090)

    def test_list_stations(self):
        ground.create_ground_station(
            {
                "name": "Station Alpha",
                "latitude": 10.0,
                "longitude": 20.0,
            }
        )
        ground.create_ground_station(
            {
                "name": "Station Beta",
                "latitude": -10.0,
                "longitude": -20.0,
            }
        )

        stations = ground.list_ground_stations()

        self.assertEqual(len(stations), 2)
        self.assertEqual(
            [item["name"] for item in stations],
            ["Station Alpha", "Station Beta"],
        )

    def test_update_station(self):
        created = ground.create_ground_station(
            {
                "name": "Old Name",
                "latitude": 1.0,
                "longitude": 2.0,
            }
        )

        updated = ground.update_ground_station(
            created["station_id"],
            {
                "name": "New Name",
                "latitude": 3.0,
            },
        )

        self.assertIsNotNone(updated)
        self.assertEqual(updated["name"], "New Name")
        self.assertAlmostEqual(updated["latitude"], 3.0)
        self.assertAlmostEqual(updated["longitude"], 2.0)

    def test_update_missing_station_returns_none(self):
        result = ground.update_ground_station(
            "missing-station",
            {"name": "New Name"},
        )

        self.assertIsNone(result)

    def test_delete_station(self):
        created = ground.create_ground_station(
            {
                "name": "Delete Me",
                "latitude": 1.0,
                "longitude": 2.0,
            }
        )

        self.assertTrue(
            ground.delete_ground_station(created["station_id"])
        )
        self.assertIsNone(
            ground.get_ground_station(created["station_id"])
        )

    def test_delete_missing_station_returns_false(self):
        self.assertFalse(
            ground.delete_ground_station("missing-station")
        )

    def test_invalid_coordinates_are_rejected(self):
        with self.assertRaises(ValueError):
            ground.create_ground_station(
                {
                    "name": "Invalid Latitude",
                    "latitude": 91.0,
                    "longitude": 0.0,
                }
            )

    def test_non_finite_coordinates_are_rejected(self):
        with self.assertRaises(ValueError):
            ground.create_ground_station(
                {
                    "name": "Invalid Number",
                    "latitude": float("nan"),
                    "longitude": 0.0,
                }
            )


class PassPredictionValidationTests(unittest.TestCase):
    def setUp(self):
        self.station = {
            "station_id": "test-station",
            "name": "Test Station",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "altitude_m": 216.0,
            "minimum_elevation_deg": 10.0,
        }

    def test_invalid_tle_line_one_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "invalid",
                "2 25544  51.6416",
                self.station,
            )

    def test_invalid_tle_line_two_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "1 25544U 98067A   26001.00000000",
                "invalid",
                self.station,
            )

    def test_zero_horizon_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "1 invalid",
                "2 invalid",
                self.station,
                hours=0.0,
            )

    def test_horizon_above_24_hours_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "1 invalid",
                "2 invalid",
                self.station,
                hours=25.0,
            )

    def test_too_small_step_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "1 invalid",
                "2 invalid",
                self.station,
                step_seconds=1,
            )

    def test_too_large_step_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "1 invalid",
                "2 invalid",
                self.station,
                step_seconds=301,
            )

    def test_invalid_threshold_is_rejected(self):
        with self.assertRaises(ValueError):
            ground.predict_station_passes(
                "1 invalid",
                "2 invalid",
                self.station,
                minimum_elevation_deg=90.0,
            )


if __name__ == "__main__":
    unittest.main()
