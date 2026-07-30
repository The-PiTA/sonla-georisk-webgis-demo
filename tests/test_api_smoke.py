from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.main import app  # noqa: E402


class ApiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.region = cls.client.get("/api/map/region").json()

    def test_health(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["bundle_ready"])

    def test_frontend_entry(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("GeoRisk Sơn La", response.text)

    def test_model_info(self) -> None:
        response = self.client.get("/api/model/info")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["model_name"], "GeoRisk Demo Bundle")

    def test_demo_prediction(self) -> None:
        response = self.client.get("/api/demo/prediction")
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json()["stats"]["valid_pixels"], 0)

    def test_bbox_prediction_and_point_inspection(self) -> None:
        min_lng, min_lat, max_lng, max_lat = self.region["bounds_wgs84"]
        response = self.client.post(
            "/api/predict/bbox",
            json={
                "min_lng": min_lng,
                "min_lat": min_lat,
                "max_lng": max_lng,
                "max_lat": max_lat,
                "max_pixels": 128,
                "label": "pytest_bbox",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json()["raster_size"][0], 0)

        lng, lat = self.region["center_wgs84"]
        point = self.client.get(f"/api/inspect/point?lng={lng}&lat={lat}")
        self.assertEqual(point.status_code, 200)
        self.assertIn("probability", point.json())
