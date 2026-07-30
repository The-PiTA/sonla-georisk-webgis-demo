from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

MODEL_BUNDLE_PATH = PROJECT_ROOT / "models" / "georisk_demo_bundle.joblib"
MODEL_METADATA_PATH = PROJECT_ROOT / "models" / "georisk_demo_bundle.metadata.json"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
GENERATED_DIR = PROJECT_ROOT / "data_test" / "output"
TEST_INPUT_DIR = PROJECT_ROOT / "data_test" / "input"
EXTERNAL_DROP_DIR = PROJECT_ROOT / "data_test" / "external_drop"
TEST_FACTOR_DIR = TEST_INPUT_DIR / "factor_pack"

# Training-only paths are retained for module compatibility but point to an
# intentionally absent private area.  The public demo never calls training.
PRIVATE_TRAINING_DIR = PROJECT_ROOT / "data_private_not_included"
TABLE_B_PATH = PRIVATE_TRAINING_DIR / "table_B.parquet"
BEST_PARAMS_PATH = PRIVATE_TRAINING_DIR / "best_params.json"
BEST_RESULTS_PATH = PRIVATE_TRAINING_DIR / "benchmark.csv"

# Public repository only ships a compact, self-contained factor pack.  It is
# intentionally isolated from the original project's private/raw inputs.
REFERENCE_RASTER_PATH = TEST_FACTOR_DIR / "dem.tif"
HISTORICAL_LANDSLIDE_PATH = TEST_INPUT_DIR / "historical_landslides.geojson"


@dataclass(frozen=True)
class FactorSpec:
    key: str
    path: Path
    categorical: bool = False
    resampling: str = "bilinear"
    label: str = ""


FACTOR_SPECS = {
    "dem": FactorSpec("dem", REFERENCE_RASTER_PATH, False, "bilinear", "DEM"),
    "slope": FactorSpec("slope", TEST_FACTOR_DIR / "slope.tif", False, "bilinear", "Slope"),
    "aspect_raw": FactorSpec("aspect_raw", TEST_FACTOR_DIR / "aspect_raw.tif", False, "bilinear", "Aspect"),
    "curvature": FactorSpec("curvature", TEST_FACTOR_DIR / "curvature.tif", False, "bilinear", "Curvature"),
    "twi": FactorSpec("twi", TEST_FACTOR_DIR / "twi.tif", False, "bilinear", "TWI"),
    "dist_river": FactorSpec("dist_river", TEST_FACTOR_DIR / "dist_river.tif", False, "bilinear", "Distance to river"),
    "geology": FactorSpec("geology", TEST_FACTOR_DIR / "geology.tif", True, "nearest", "Geology"),
    "dist_fault": FactorSpec("dist_fault", TEST_FACTOR_DIR / "dist_fault.tif", False, "bilinear", "Distance to fault"),
    "soil_type": FactorSpec("soil_type", TEST_FACTOR_DIR / "soil_type.tif", True, "nearest", "Soil type"),
    "landuse": FactorSpec("landuse", TEST_FACTOR_DIR / "landuse.tif", True, "nearest", "Landuse"),
    "dist_road": FactorSpec("dist_road", TEST_FACTOR_DIR / "dist_road.tif", False, "bilinear", "Distance to road"),
    "rain_total": FactorSpec("rain_total", TEST_FACTOR_DIR / "rain_total.tif", False, "bilinear", "Total rainfall"),
    "rain_duration": FactorSpec("rain_duration", TEST_FACTOR_DIR / "rain_duration.tif", False, "bilinear", "Rain duration"),
    "rain_intensity": FactorSpec("rain_intensity", TEST_FACTOR_DIR / "rain_intensity.tif", False, "bilinear", "Rain intensity"),
    "subsidence": FactorSpec("subsidence", TEST_FACTOR_DIR / "subsidence.tif", True, "nearest", "Subsidence"),
}

CONTINUOUS_LAYERS = [
    "dem",
    "slope",
    "curvature",
    "twi",
    "dist_river",
    "dist_fault",
    "dist_road",
    "rain_total",
    "rain_duration",
    "rain_intensity",
]
CATEGORICAL_LAYERS = ["geology", "soil_type", "landuse", "subsidence"]
CYCLIC_LAYERS = ["aspect_sin", "aspect_cos"]

BLOCK_SIZE_METERS = 10_000
SPECIFICITY_FLOOR = 0.85
THRESHOLD_MIN = 0.15
THRESHOLD_MAX = 0.85
THRESHOLD_STEP = 0.005
GROUP_SPLITS = 5
RANDOM_STATE = 42
MAX_AOI_PIXELS = 512
