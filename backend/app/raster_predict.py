from __future__ import annotations

import json
import warnings
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from numpy.lib.stride_tricks import sliding_window_view
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import shapes
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_bounds, transform_geom
from shapely.geometry import shape

from .config import (
    CATEGORICAL_LAYERS,
    CONTINUOUS_LAYERS,
    FACTOR_SPECS,
    GENERATED_DIR,
    HISTORICAL_LANDSLIDE_PATH,
    MAX_AOI_PIXELS,
    REFERENCE_RASTER_PATH,
    TEST_INPUT_DIR,
)
from .model_bundle import LandslidePredictor


def _resampling(name: str) -> Resampling:
    return Resampling.nearest if name == "nearest" else Resampling.bilinear


def get_region_info() -> dict[str, object]:
    with rasterio.open(REFERENCE_RASTER_PATH) as src:
        bounds = src.bounds
        bounds_wgs84 = transform_bounds(src.crs, "EPSG:4326", *bounds, densify_pts=21)
        center = [(bounds_wgs84[0] + bounds_wgs84[2]) / 2.0, (bounds_wgs84[1] + bounds_wgs84[3]) / 2.0]
        return {
            "crs": src.crs.to_string(),
            "bounds_projected": [bounds.left, bounds.bottom, bounds.right, bounds.top],
            "bounds_wgs84": list(bounds_wgs84),
            "center_wgs84": center,
            "resolution": [float(src.res[0]), float(src.res[1])],
            "width": int(src.width),
            "height": int(src.height),
        }


def get_demo_aoi_geojson() -> dict:
    path = TEST_INPUT_DIR / "demo_aoi.geojson"
    return json.loads(path.read_text(encoding="utf-8"))


def get_historical_landslides_geojson() -> dict:
    if not HISTORICAL_LANDSLIDE_PATH.exists():
        # Historical inventory is deliberately not published with this demo.
        # The empty layer keeps the WebGIS contract stable without exposing
        # source data from the original research project.
        return {"type": "FeatureCollection", "features": []}
    gdf = gpd.read_file(HISTORICAL_LANDSLIDE_PATH).to_crs(4326)
    gdf["label"] = "historical_landslide"
    return json.loads(gdf.to_json())


def _read_aligned_factor(bounds_proj: list[float], width: int, height: int) -> tuple[dict[str, np.ndarray], rasterio.crs.CRS, rasterio.Affine]:
    with rasterio.open(REFERENCE_RASTER_PATH) as ref:
        dst_crs = ref.crs
    dst_transform = from_bounds(*bounds_proj, width=width, height=height)

    arrays: dict[str, np.ndarray] = {}
    for key, spec in FACTOR_SPECS.items():
        dest = np.full((height, width), np.nan, dtype=np.float32)
        with rasterio.open(spec.path) as src:
            reproject(
                source=rasterio.band(src, 1),
                destination=dest,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=np.nan,
                resampling=_resampling(spec.resampling),
            )
        arrays[key] = dest

    return arrays, dst_crs, dst_transform


def _context_stats(arr: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    padded = np.pad(arr, 1, mode="edge")
    windows = sliding_window_view(padded, (3, 3))
    # Edges outside an AOI can be all NoData. They remain NaN, while warnings
    # are suppressed because this is an expected raster-boundary condition.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean(windows, axis=(-2, -1))
        std = np.nanstd(windows, axis=(-2, -1))
        amin = np.nanmin(windows, axis=(-2, -1))
        amax = np.nanmax(windows, axis=(-2, -1))
    return mean.astype(np.float32), std.astype(np.float32), amin.astype(np.float32), amax.astype(np.float32)


def _classify_probability(prob: np.ndarray) -> np.ndarray:
    out = np.zeros_like(prob, dtype=np.uint8)
    valid = ~np.isnan(prob)
    bins = np.array([0.30, 0.45, 0.60, 0.75], dtype=np.float32)
    out[valid] = np.digitize(prob[valid], bins, right=False) + 1
    return out


def _risk_class_name(class_value: int) -> str:
    return {
        0: "nodata",
        1: "very_low",
        2: "low",
        3: "moderate",
        4: "high",
        5: "very_high",
    }.get(int(class_value), "unknown")


def _prepare_feature_maps(arrays: dict[str, np.ndarray]) -> tuple[dict[str, np.ndarray], list[str]]:
    aspect = arrays["aspect_raw"].astype(np.float64)
    valid_aspect = aspect[np.isfinite(aspect)]
    if valid_aspect.size and float(valid_aspect.min()) >= 0.0 and float(valid_aspect.max()) <= 1.000001:
        aspect_deg = aspect * 360.0
    else:
        aspect_deg = aspect
    rad = np.deg2rad(aspect_deg)
    arrays["aspect_sin"] = np.sin(rad).astype(np.float32)
    arrays["aspect_cos"] = np.cos(rad).astype(np.float32)

    feature_map: dict[str, np.ndarray] = {}
    for key in CONTINUOUS_LAYERS:
        feature_map[key] = arrays[key]
        mean, std, amin, amax = _context_stats(arrays[key])
        feature_map[f"{key}_ctx_mean"] = mean
        feature_map[f"{key}_ctx_std"] = std
        feature_map[f"{key}_ctx_min"] = amin
        feature_map[f"{key}_ctx_max"] = amax

    for key in CATEGORICAL_LAYERS:
        feature_map[key] = arrays[key]

    feature_map["aspect_sin"] = arrays["aspect_sin"]
    feature_map["aspect_cos"] = arrays["aspect_cos"]

    ordered_cols = CONTINUOUS_LAYERS + CATEGORICAL_LAYERS + ["aspect_sin", "aspect_cos"]
    ctx_cols = sorted(c for c in feature_map if c.endswith(("_ctx_mean", "_ctx_std", "_ctx_min", "_ctx_max")))
    ordered_cols.extend(ctx_cols)
    return feature_map, ordered_cols


def _build_feature_frame(arrays: dict[str, np.ndarray]) -> tuple[pd.DataFrame, np.ndarray]:
    feature_map, ordered_cols = _prepare_feature_maps(arrays)

    valid_mask = np.ones_like(arrays["dem"], dtype=bool)
    for key in CONTINUOUS_LAYERS + CATEGORICAL_LAYERS + ["aspect_sin", "aspect_cos"]:
        valid_mask &= np.isfinite(feature_map[key])

    flat = {}
    for col in ordered_cols:
        flat[col] = feature_map[col][valid_mask].reshape(-1)
    df = pd.DataFrame(flat)
    for col in CATEGORICAL_LAYERS:
        df[col] = np.rint(df[col]).astype("Int64")
    return df, valid_mask


def _save_overlay_png(prob: np.ndarray, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmap = plt.get_cmap("YlOrRd")
    rgba = cmap(np.nan_to_num(prob, nan=0.0))
    rgba[..., 3] = np.where(np.isnan(prob), 0.0, 0.82)
    plt.imsave(out_path, rgba)


def _save_warning_geojson(class_arr: np.ndarray, transform, crs, out_path: Path) -> dict:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    features = []
    for geom, value in shapes(class_arr.astype(np.int16), mask=class_arr >= 4, transform=transform):
        if int(value) < 4:
            continue
        geom_shape = shape(geom)
        area_km2 = float(geom_shape.area) / 1_000_000.0
        if area_km2 < 0.01:
            continue
        geom_wgs84 = transform_geom(crs, "EPSG:4326", geom, precision=6)
        features.append(
            {
                "type": "Feature",
                "geometry": geom_wgs84,
                "properties": {
                    "class_value": int(value),
                    "severity": "very_high" if int(value) == 5 else "high",
                    "area_km2": round(area_km2, 4),
                },
            }
        )
    geojson = {"type": "FeatureCollection", "features": features}
    out_path.write_text(json.dumps(geojson, ensure_ascii=False), encoding="utf-8")
    return geojson


def _summary_from_probability(prob: np.ndarray, class_arr: np.ndarray, pixel_area_m2: float, predictor: LandslidePredictor) -> dict:
    valid = prob[~np.isnan(prob)]
    if valid.size == 0:
        return {
            "valid_pixels": 0,
            "threshold": predictor.threshold,
            "warning_pixels": 0,
            "warning_area_km2": 0.0,
            "mean_probability": None,
            "max_probability": None,
            "class_areas_km2": {},
        }

    warning_mask = prob >= predictor.threshold
    class_areas = {}
    labels = {
        1: "very_low",
        2: "low",
        3: "moderate",
        4: "high",
        5: "very_high",
    }
    for class_value, name in labels.items():
        area = float((class_arr == class_value).sum() * pixel_area_m2 / 1_000_000.0)
        class_areas[name] = round(area, 4)

    return {
        "valid_pixels": int(valid.size),
        "threshold": float(predictor.threshold),
        "warning_pixels": int(warning_mask.sum()),
        "warning_area_km2": round(float(warning_mask.sum() * pixel_area_m2 / 1_000_000.0), 4),
        "mean_probability": round(float(np.nanmean(prob)), 6),
        "max_probability": round(float(np.nanmax(prob)), 6),
        "class_areas_km2": class_areas,
    }


def predict_from_bounds(
    predictor: LandslidePredictor,
    bounds_wgs84: list[float],
    label: str,
    max_pixels: int = MAX_AOI_PIXELS,
) -> dict[str, object]:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    with rasterio.open(REFERENCE_RASTER_PATH) as ref:
        bounds_proj = list(transform_bounds("EPSG:4326", ref.crs, *bounds_wgs84, densify_pts=21))
        bounds_proj[0] = max(bounds_proj[0], ref.bounds.left)
        bounds_proj[1] = max(bounds_proj[1], ref.bounds.bottom)
        bounds_proj[2] = min(bounds_proj[2], ref.bounds.right)
        bounds_proj[3] = min(bounds_proj[3], ref.bounds.top)

        width_native = max(1, int(np.ceil((bounds_proj[2] - bounds_proj[0]) / abs(ref.res[0]))))
        height_native = max(1, int(np.ceil((bounds_proj[3] - bounds_proj[1]) / abs(ref.res[1]))))
        scale = max(width_native / max_pixels, height_native / max_pixels, 1.0)
        width = max(64, int(np.ceil(width_native / scale)))
        height = max(64, int(np.ceil(height_native / scale)))

    arrays, dst_crs, dst_transform = _read_aligned_factor(bounds_proj, width, height)
    frame, valid_mask = _build_feature_frame(arrays)

    prob = np.full((height, width), np.nan, dtype=np.float32)
    if not frame.empty:
        pred = predictor.predict_proba(frame).astype(np.float32)
        prob[valid_mask] = pred

    class_arr = _classify_probability(prob)
    pixel_area_m2 = abs(float(dst_transform.a) * float(dst_transform.e))

    overlay_name = f"{label}_probability.png"
    warning_name = f"{label}_warnings.geojson"
    summary_name = f"{label}_summary.json"
    overlay_path = GENERATED_DIR / overlay_name
    warning_path = GENERATED_DIR / warning_name
    summary_path = GENERATED_DIR / summary_name

    _save_overlay_png(prob, overlay_path)
    warning_geojson = _save_warning_geojson(class_arr, dst_transform, dst_crs, warning_path)
    stats = _summary_from_probability(prob, class_arr, pixel_area_m2, predictor)

    payload = {
        "label": label,
        "bounds_wgs84": bounds_wgs84,
        "bounds_projected": bounds_proj,
        "raster_size": [width, height],
        "threshold": predictor.threshold,
        "stats": stats,
        "files": {
            "overlay_png": overlay_name,
            "warning_geojson": warning_name,
            "summary_json": summary_name,
        },
    }
    summary_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "overlay_path": overlay_path,
        "warning_path": warning_path,
        "summary_path": summary_path,
        "warning_geojson": warning_geojson,
        **payload,
    }


def build_demo_prediction(predictor: LandslidePredictor) -> dict[str, object]:
    demo = get_demo_aoi_geojson()
    coords = demo["features"][0]["geometry"]["coordinates"][0]
    xs = [pt[0] for pt in coords]
    ys = [pt[1] for pt in coords]
    bounds = [min(xs), min(ys), max(xs), max(ys)]
    return predict_from_bounds(predictor=predictor, bounds_wgs84=bounds, label="demo_aoi")


def inspect_point(predictor: LandslidePredictor, lng: float, lat: float) -> dict[str, object]:
    with rasterio.open(REFERENCE_RASTER_PATH) as ref:
        transformer = Transformer.from_crs("EPSG:4326", ref.crs, always_xy=True)
        x_proj, y_proj = transformer.transform(lng, lat)
        if not (ref.bounds.left <= x_proj <= ref.bounds.right and ref.bounds.bottom <= y_proj <= ref.bounds.top):
            raise ValueError("Point outside reference raster extent")

        half_w = abs(float(ref.res[0])) * 1.5
        half_h = abs(float(ref.res[1])) * 1.5
        bounds_proj = [x_proj - half_w, y_proj - half_h, x_proj + half_w, y_proj + half_h]

    arrays, _, _ = _read_aligned_factor(bounds_proj, 3, 3)
    feature_map, ordered_cols = _prepare_feature_maps(arrays)
    center = (1, 1)

    row: dict[str, object] = {}
    for col in ordered_cols:
        value = feature_map[col][center]
        if col in CATEGORICAL_LAYERS:
            if not np.isfinite(value):
                raise ValueError("Missing categorical factor at inspected point")
            row[col] = int(np.rint(float(value)))
        else:
            if not np.isfinite(value):
                raise ValueError("Missing continuous factor at inspected point")
            row[col] = float(value)

    frame = pd.DataFrame([row])
    for col in CATEGORICAL_LAYERS:
        frame[col] = frame[col].astype("Int64")

    probability = float(predictor.predict_proba(frame)[0])
    predicted_label = int(probability >= predictor.threshold)
    risk_class_value = int(_classify_probability(np.array([[probability]], dtype=np.float32))[0, 0])
    factor_values = {
        "dem": round(float(row["dem"]), 6),
        "slope": round(float(row["slope"]), 6),
        "curvature": round(float(row["curvature"]), 6),
        "twi": round(float(row["twi"]), 6),
        "dist_river": round(float(row["dist_river"]), 6),
        "dist_fault": round(float(row["dist_fault"]), 6),
        "dist_road": round(float(row["dist_road"]), 6),
        "rain_total": round(float(row["rain_total"]), 6),
        "rain_duration": round(float(row["rain_duration"]), 6),
        "rain_intensity": round(float(row["rain_intensity"]), 6),
        "geology": int(row["geology"]),
        "soil_type": int(row["soil_type"]),
        "landuse": int(row["landuse"]),
        "subsidence": int(row["subsidence"]),
    }

    return {
        "lng": float(lng),
        "lat": float(lat),
        "x_projected": float(x_proj),
        "y_projected": float(y_proj),
        "probability": probability,
        "threshold": float(predictor.threshold),
        "predicted_label": predicted_label,
        "risk_class": _risk_class_name(risk_class_value),
        "risk_class_value": risk_class_value,
        "factor_values": factor_values,
    }
