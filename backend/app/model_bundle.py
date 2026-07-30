from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold

from .config import (
    BEST_PARAMS_PATH,
    BEST_RESULTS_PATH,
    BLOCK_SIZE_METERS,
    CATEGORICAL_LAYERS,
    CONTINUOUS_LAYERS,
    CYCLIC_LAYERS,
    GROUP_SPLITS,
    MODEL_BUNDLE_PATH,
    MODEL_METADATA_PATH,
    RANDOM_STATE,
    SPECIFICITY_FLOOR,
    TABLE_B_PATH,
    THRESHOLD_MAX,
    THRESHOLD_MIN,
    THRESHOLD_STEP,
)


@dataclass
class BundleMetrics:
    threshold: float
    oof_roc_auc: float
    oof_pr_auc: float
    oof_accuracy: float
    oof_precision: float
    oof_recall: float
    oof_specificity: float
    oof_f1: float
    oof_risk_objective: float
    oof_constrained_objective: float


def add_aspect_and_blocks(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    aspect = out["aspect_raw"].astype("float64")
    if float(aspect.min()) >= 0.0 and float(aspect.max()) <= 1.000001:
        aspect_deg = aspect * 360.0
    else:
        aspect_deg = aspect
    rad = np.deg2rad(aspect_deg)
    out["aspect_sin"] = np.sin(rad)
    out["aspect_cos"] = np.cos(rad)

    xmin = float(out["x"].min())
    ymin = float(out["y"].min())
    gx = ((out["x"] - xmin) // BLOCK_SIZE_METERS).astype(int)
    gy = ((out["y"] - ymin) // BLOCK_SIZE_METERS).astype(int)
    out["block_id"] = gx.astype(str) + "_" + gy.astype(str)
    return out


def get_feature_columns(df: pd.DataFrame) -> list[str]:
    context_cols = sorted(c for c in df.columns if c.endswith(("_ctx_mean", "_ctx_std", "_ctx_min", "_ctx_max")))
    return CONTINUOUS_LAYERS + CATEGORICAL_LAYERS + CYCLIC_LAYERS + context_cols


def make_native_frame(df: pd.DataFrame, feature_cols: list[str]) -> pd.DataFrame:
    x = df[feature_cols].copy()
    for col in CATEGORICAL_LAYERS:
        x[col] = x[col].astype("Int64").astype("category")
    return x


def constrained_objective(recall: float, specificity: float) -> float:
    risk_objective = 0.7 * recall + 0.3 * specificity
    penalty = max(0.0, SPECIFICITY_FLOOR - specificity)
    return float(risk_objective - 1.5 * penalty)


def metric_bundle(y_true: np.ndarray, y_prob: np.ndarray, threshold: float) -> dict[str, float]:
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    recall = recall_score(y_true, y_pred, zero_division=0)
    precision = precision_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    risk_objective = 0.7 * recall + 0.3 * specificity
    return {
        "roc_auc": float(roc_auc_score(y_true, y_prob)),
        "pr_auc": float(average_precision_score(y_true, y_prob)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision),
        "recall": float(recall),
        "specificity": float(specificity),
        "f1": float(f1),
        "risk_objective": float(risk_objective),
        "constrained_objective": constrained_objective(float(recall), float(specificity)),
    }


def select_threshold(y_true: np.ndarray, probs: np.ndarray) -> tuple[float, dict[str, float]]:
    best: tuple[float, float, dict[str, float]] | None = None
    for threshold in np.arange(THRESHOLD_MIN, THRESHOLD_MAX + 1e-9, THRESHOLD_STEP):
        metrics = metric_bundle(y_true, probs, float(threshold))
        score = metrics["constrained_objective"] + 0.05 * metrics["f1"]
        if best is None or score > best[0]:
            best = (score, float(threshold), metrics)
    assert best is not None
    return best[1], best[2]


def build_estimator(best_params: dict[str, object]) -> LGBMClassifier:
    return LGBMClassifier(
        objective="binary",
        random_state=RANDOM_STATE,
        n_jobs=1,
        verbosity=-1,
        deterministic=True,
        force_col_wise=True,
        **best_params,
    )


def load_training_table() -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_parquet(TABLE_B_PATH)
    df = add_aspect_and_blocks(df)
    feature_cols = get_feature_columns(df)
    return df, feature_cols


def load_solution3_best_params() -> dict[str, object]:
    payload = json.loads(BEST_PARAMS_PATH.read_text(encoding="utf-8"))
    return payload["best_params"]


def compute_oof_threshold_and_metrics(df: pd.DataFrame, feature_cols: list[str], best_params: dict[str, object]) -> BundleMetrics:
    x = make_native_frame(df, feature_cols)
    y = df["label"].astype(int).to_numpy()
    groups = df["block_id"].astype(str).to_numpy()
    cv = GroupKFold(n_splits=GROUP_SPLITS)
    oof_prob = np.zeros(len(df), dtype=float)

    for tr_idx, va_idx in cv.split(x, y, groups):
        model = build_estimator(best_params)
        model.fit(x.iloc[tr_idx], y[tr_idx], categorical_feature=CATEGORICAL_LAYERS)
        oof_prob[va_idx] = model.predict_proba(x.iloc[va_idx])[:, 1]

    threshold, metrics = select_threshold(y, oof_prob)
    return BundleMetrics(
        threshold=float(threshold),
        oof_roc_auc=float(metrics["roc_auc"]),
        oof_pr_auc=float(metrics["pr_auc"]),
        oof_accuracy=float(metrics["accuracy"]),
        oof_precision=float(metrics["precision"]),
        oof_recall=float(metrics["recall"]),
        oof_specificity=float(metrics["specificity"]),
        oof_f1=float(metrics["f1"]),
        oof_risk_objective=float(metrics["risk_objective"]),
        oof_constrained_objective=float(metrics["constrained_objective"]),
    )


def load_solution3_best_row() -> dict[str, object]:
    df = pd.read_csv(BEST_RESULTS_PATH)
    row = df.loc[df["model"] == "LGBM_opt"].iloc[0].to_dict()
    return row


def train_and_save_bundle(bundle_path: Path = MODEL_BUNDLE_PATH, metadata_path: Path = MODEL_METADATA_PATH) -> dict[str, object]:
    df, feature_cols = load_training_table()
    best_params = load_solution3_best_params()
    oof_metrics = compute_oof_threshold_and_metrics(df, feature_cols, best_params)

    x = make_native_frame(df, feature_cols)
    y = df["label"].astype(int).to_numpy()
    model = build_estimator(best_params)
    model.fit(x, y, categorical_feature=CATEGORICAL_LAYERS)

    bundle = {
        "model_name": "LGBM_opt",
        "model": model,
        "threshold": float(oof_metrics.threshold),
        "feature_columns": feature_cols,
        "categorical_layers": CATEGORICAL_LAYERS,
        "continuous_layers": CONTINUOUS_LAYERS,
        "cyclic_layers": CYCLIC_LAYERS,
    }
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, bundle_path)

    best_row = load_solution3_best_row()
    metadata = {
        "model_name": "LGBM_opt",
        "bundle_path": str(bundle_path),
        "feature_count": len(feature_cols),
        "training_rows": int(len(df)),
        "threshold": float(oof_metrics.threshold),
        "oof_metrics": oof_metrics.__dict__,
        "solution3_outer_metrics": {
            "outer_constrained_objective": float(best_row["outer_constrained_objective"]),
            "outer_recall": float(best_row["outer_recall"]),
            "outer_specificity": float(best_row["outer_specificity"]),
            "outer_f1": float(best_row["outer_f1"]),
            "outer_accuracy": float(best_row["outer_accuracy"]),
            "outer_roc_auc": float(best_row["outer_roc_auc"]),
            "outer_pr_auc": float(best_row["outer_pr_auc"]),
        },
        "best_params": best_params,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return metadata


def load_bundle(bundle_path: Path = MODEL_BUNDLE_PATH) -> dict[str, object]:
    return joblib.load(bundle_path)


class LandslidePredictor:
    def __init__(self, bundle: dict[str, object]):
        self.bundle = bundle
        self.model: LGBMClassifier = bundle["model"]
        self.threshold: float = float(bundle["threshold"])
        self.feature_columns: list[str] = list(bundle["feature_columns"])

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        x = make_native_frame(frame, self.feature_columns)
        return self.model.predict_proba(x)[:, 1]

    def predict_label(self, frame: pd.DataFrame) -> np.ndarray:
        return (self.predict_proba(frame) >= self.threshold).astype(np.uint8)
