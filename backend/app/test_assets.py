from __future__ import annotations

from pathlib import Path

from fastapi import UploadFile

from .config import EXTERNAL_DROP_DIR, FACTOR_SPECS, TEST_FACTOR_DIR, TEST_INPUT_DIR


PREVIEW_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
RASTER_EXTS = {".tif", ".tiff"}
AOI_EXTS = {".geojson", ".json"}
ALLOWED_UPLOAD_EXTS = PREVIEW_EXTS | RASTER_EXTS | AOI_EXTS


def _asset_info(path: Path, root_label: str, prefix: str, mount_root: Path) -> dict[str, object]:
    suffix = path.suffix.lower()
    is_preview = suffix in PREVIEW_EXTS
    is_raster = suffix in RASTER_EXTS
    is_aoi = suffix in AOI_EXTS

    factor_key = None
    for key in FACTOR_SPECS:
        if path.stem.lower() == key.lower():
            factor_key = key
            break

    predict_mode = "preview_only"
    predict_message = "Ảnh JPG/PNG chỉ dùng để xem tham chiếu."
    if is_raster and root_label == "factor_pack":
        predict_mode = "factor_component"
        predict_message = "Raster yếu tố đầu vào hợp lệ, nhưng cần đủ factor pack để suy luận."
    elif is_raster:
        predict_mode = "geo_raster_only"
        predict_message = "Một GeoTIFF riêng lẻ chưa đủ để dự báo với model hiện tại."
    elif is_aoi:
        predict_mode = "aoi_reference"
        predict_message = "AOI tham chiếu; có thể dùng để xác định vùng chạy dự báo."

    return {
        "name": path.name,
        "source_group": root_label,
        "size_bytes": path.stat().st_size,
        "suffix": suffix,
        "relative_path": str(path.relative_to(mount_root)).replace("\\", "/"),
        "url": f"/{prefix}/{path.relative_to(mount_root).as_posix()}",
        "previewable": bool(is_preview),
        "factor_key": factor_key,
        "predict_mode": predict_mode,
        "predict_message": predict_message,
    }


def list_test_assets() -> dict[str, object]:
    assets: list[dict[str, object]] = []

    if TEST_FACTOR_DIR.exists():
        for path in sorted(TEST_FACTOR_DIR.iterdir()):
            if path.is_file():
                assets.append(_asset_info(path, "factor_pack", "test-inputs", TEST_INPUT_DIR))

    demo_aoi = TEST_INPUT_DIR / "demo_aoi.geojson"
    if demo_aoi.exists():
        assets.append(_asset_info(demo_aoi, "input", "test-inputs", TEST_INPUT_DIR))

    EXTERNAL_DROP_DIR.mkdir(parents=True, exist_ok=True)
    for path in sorted(EXTERNAL_DROP_DIR.iterdir()):
        if path.is_file():
            assets.append(_asset_info(path, "external_drop", "external-drop", EXTERNAL_DROP_DIR))

    return {
        "status": "ok",
        "items": assets,
        "notes": {
            "plain_image": "Ảnh JPG/PNG chỉ dùng để xem tham chiếu; model hiện tại không dự báo trực tiếp từ ảnh đơn lẻ.",
            "single_raster": "Một GeoTIFF riêng lẻ chưa đủ để dự báo; cần đủ factor pack phù hợp với feature set của model.",
        },
    }


async def save_uploaded_asset(upload: UploadFile) -> dict[str, object]:
    EXTERNAL_DROP_DIR.mkdir(parents=True, exist_ok=True)
    name = Path(upload.filename or "uploaded_file").name
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_EXTS:
        raise ValueError(f"Unsupported file type: {suffix}")

    out_path = EXTERNAL_DROP_DIR / name
    content = await upload.read()
    out_path.write_bytes(content)
    return _asset_info(out_path, "external_drop", "external-drop", EXTERNAL_DROP_DIR)
