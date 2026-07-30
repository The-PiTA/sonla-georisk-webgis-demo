from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BBoxPredictRequest(BaseModel):
    min_lng: float = Field(..., description="Minimum longitude in EPSG:4326")
    min_lat: float = Field(..., description="Minimum latitude in EPSG:4326")
    max_lng: float = Field(..., description="Maximum longitude in EPSG:4326")
    max_lat: float = Field(..., description="Maximum latitude in EPSG:4326")
    max_pixels: int = Field(512, ge=128, le=1024)
    label: str = Field("user_aoi", description="Output name prefix")


class PredictionResponse(BaseModel):
    status: Literal["ok"]
    label: str
    threshold: float
    bounds_wgs84: list[float]
    raster_size: list[int]
    overlay_url: str
    warning_geojson_url: str
    summary_url: str
    stats: dict


class PointInspectResponse(BaseModel):
    status: Literal["ok"]
    lng: float
    lat: float
    x_projected: float
    y_projected: float
    probability: float
    threshold: float
    predicted_label: int
    risk_class: str
    risk_class_value: int
    factor_values: dict
