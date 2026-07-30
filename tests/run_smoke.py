from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.main import app  # noqa: E402


def main() -> None:
    client = TestClient(app)

    checks = []

    response = client.get("/api/health")
    assert response.status_code == 200
    checks.append(("health", response.json()))

    response = client.get("/api/model/info")
    assert response.status_code == 200
    checks.append(("model_info", {"model_name": response.json()["model_name"], "bundle_exists": response.json()["bundle_exists"]}))

    response = client.get("/api/demo/prediction")
    assert response.status_code == 200
    demo = response.json()
    checks.append(("demo_prediction", {"warning_area_km2": demo["stats"]["warning_area_km2"], "valid_pixels": demo["stats"]["valid_pixels"]}))

    response = client.post(
        "/api/predict/bbox",
        json={
            "min_lng": client.get("/api/map/region").json()["bounds_wgs84"][0],
            "min_lat": client.get("/api/map/region").json()["bounds_wgs84"][1],
            "max_lng": client.get("/api/map/region").json()["bounds_wgs84"][2],
            "max_lat": client.get("/api/map/region").json()["bounds_wgs84"][3],
            "max_pixels": 256,
            "label": "smoke_runner_bbox",
        },
    )
    assert response.status_code == 200
    bbox = response.json()
    checks.append(("bbox_prediction", {"warning_area_km2": bbox["stats"]["warning_area_km2"], "raster_size": bbox["raster_size"]}))

    region = client.get("/api/map/region").json()
    lng, lat = region["center_wgs84"]
    response = client.get(f"/api/inspect/point?lng={lng}&lat={lat}")
    assert response.status_code == 200
    point = response.json()
    checks.append(("inspect_point", {"probability": point["probability"], "risk_class": point["risk_class"]}))

    print("SMOKE_OK")
    for name, payload in checks:
        print(name, payload)


if __name__ == "__main__":
    main()
