from __future__ import annotations

import json
from functools import lru_cache

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import EXTERNAL_DROP_DIR, FRONTEND_DIR, GENERATED_DIR, MODEL_BUNDLE_PATH, MODEL_METADATA_PATH, TEST_INPUT_DIR
from .model_bundle import LandslidePredictor, load_bundle
from .raster_predict import (
    build_demo_prediction,
    get_demo_aoi_geojson,
    get_historical_landslides_geojson,
    get_region_info,
    inspect_point,
    predict_from_bounds,
)
from .schemas import BBoxPredictRequest, PointInspectResponse, PredictionResponse
from .test_assets import list_test_assets, save_uploaded_asset


app = FastAPI(title="GeoRisk Sơn La - WebGIS Demo", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_ASSETS = FRONTEND_DIR / "assets"
GENERATED_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/assets", StaticFiles(directory=FRONTEND_ASSETS), name="assets")
app.mount("/generated", StaticFiles(directory=GENERATED_DIR), name="generated")
TEST_INPUT_DIR.mkdir(parents=True, exist_ok=True)
EXTERNAL_DROP_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/test-inputs", StaticFiles(directory=TEST_INPUT_DIR), name="test-inputs")
app.mount("/external-drop", StaticFiles(directory=EXTERNAL_DROP_DIR), name="external-drop")


@lru_cache(maxsize=1)
def get_predictor() -> LandslidePredictor:
    if not MODEL_BUNDLE_PATH.exists():
        raise RuntimeError(f"Missing model bundle: {MODEL_BUNDLE_PATH}")
    return LandslidePredictor(load_bundle(MODEL_BUNDLE_PATH))


@lru_cache(maxsize=1)
def get_model_metadata() -> dict:
    if not MODEL_METADATA_PATH.exists():
        return {}
    return json.loads(MODEL_METADATA_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def get_demo_prediction_cached() -> dict:
    return build_demo_prediction(get_predictor())


@app.get("/")
def index():
    html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html, media_type="text/html; charset=utf-8")


@app.get("/api/health")
def health():
    return {"status": "ok", "bundle_ready": MODEL_BUNDLE_PATH.exists()}


@app.get("/api/model/info")
def model_info():
    metadata = get_model_metadata()
    metadata["bundle_exists"] = MODEL_BUNDLE_PATH.exists()
    metadata["data_status"] = {
        "prediction_inputs": "sample_factor_pack",
        "historical_inventory": "not_published",
        "public_imagery_layer": "visual_reference_only",
    }
    return metadata


@app.get("/api/map/region")
def map_region():
    return get_region_info()


@app.get("/api/layers/historical-landslides")
def historical_landslides():
    return get_historical_landslides_geojson()


@app.get("/api/demo/aoi")
def demo_aoi():
    return get_demo_aoi_geojson()


@app.get("/api/demo/prediction", response_model=PredictionResponse)
def demo_prediction():
    try:
        result = get_demo_prediction_cached()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return PredictionResponse(
        status="ok",
        label=result["label"],
        threshold=result["threshold"],
        bounds_wgs84=result["bounds_wgs84"],
        raster_size=result["raster_size"],
        overlay_url=f"/generated/{result['files']['overlay_png']}",
        warning_geojson_url=f"/generated/{result['files']['warning_geojson']}",
        summary_url=f"/generated/{result['files']['summary_json']}",
        stats=result["stats"],
    )


@app.post("/api/predict/bbox", response_model=PredictionResponse)
def predict_bbox(payload: BBoxPredictRequest):
    try:
        predictor = get_predictor()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    result = predict_from_bounds(
        predictor=predictor,
        bounds_wgs84=[payload.min_lng, payload.min_lat, payload.max_lng, payload.max_lat],
        label=payload.label,
        max_pixels=payload.max_pixels,
    )
    return PredictionResponse(
        status="ok",
        label=result["label"],
        threshold=result["threshold"],
        bounds_wgs84=result["bounds_wgs84"],
        raster_size=result["raster_size"],
        overlay_url=f"/generated/{result['files']['overlay_png']}",
        warning_geojson_url=f"/generated/{result['files']['warning_geojson']}",
        summary_url=f"/generated/{result['files']['summary_json']}",
        stats=result["stats"],
    )


@app.get("/api/inspect/point", response_model=PointInspectResponse)
def inspect_map_point(lng: float, lat: float):
    try:
        predictor = get_predictor()
        result = inspect_point(predictor=predictor, lng=lng, lat=lat)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return PointInspectResponse(status="ok", **result)


@app.get("/api/test-assets")
def get_test_assets():
    return list_test_assets()


@app.post("/api/test-assets/upload")
async def upload_test_asset(file: UploadFile = File(...)):
    try:
        item = await save_uploaded_asset(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "item": item}
