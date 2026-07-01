from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass
class FeatureResult:
    values: dict[str, float]
    frame_valid: bool
    invalid_reason: str | None = None


def interpolate_outliers(frame: np.ndarray, low: float = -50.0, high: float = 50.0) -> np.ndarray:
    """Replace physically impossible pixels with neighbor mean."""
    arr = np.asarray(frame, dtype=float)
    processed = arr.copy()
    outliers = (arr < low) | (arr > high)
    if not np.any(outliers):
        return processed

    rows, cols = arr.shape
    for row, col in zip(*np.where(outliers)):
        r0, r1 = max(0, row - 1), min(rows, row + 2)
        c0, c1 = max(0, col - 1), min(cols, col + 2)
        patch = arr[r0:r1, c0:c1]
        valid = patch[(patch >= low) & (patch <= high)]
        processed[row, col] = float(np.mean(valid)) if valid.size else 25.0
    return processed


def max_point_inside(frame: np.ndarray, border: int = 2) -> tuple[bool, tuple[int, int]]:
    """论文规则：最高温点不能落在外围 2 像素边界。"""
    row, col = np.unravel_index(np.argmax(frame), frame.shape)
    rows, cols = frame.shape
    ok = border <= row < rows - border and border <= col < cols - border
    return ok, (int(row), int(col))


def extract_thermal_features(frame: np.ndarray, environment_temperature: float) -> FeatureResult:
    """Extract the 12 paper features from a 24x32 MLX90640 frame."""
    arr = interpolate_outliers(np.asarray(frame, dtype=float))
    valid, max_pos = max_point_inside(arr)
    threshold = float(environment_temperature) + 4.0

    high_region = arr[arr > threshold]
    low_region = arr[arr <= threshold]

    def safe_mean(x: np.ndarray) -> float:
        return float(np.mean(x)) if x.size else 0.0

    def safe_median(x: np.ndarray) -> float:
        return float(np.median(x)) if x.size else 0.0

    def safe_std(x: np.ndarray) -> float:
        return float(np.std(x, ddof=0)) if x.size else 0.0

    rows, cols = arr.shape
    center = (rows // 2, cols // 2)
    distance = float(np.sqrt((max_pos[0] - center[0]) ** 2 + (max_pos[1] - center[1]) ** 2))

    values = {
        "averageOutTemperThan": safe_mean(high_region),
        "averageOutTemperLow": safe_mean(low_region),
        "medianOutTemperThan": safe_median(high_region),
        "medianOutTemperAll": safe_median(arr),
        "outTemperMax": float(np.max(arr)),
        "stdAll": safe_std(arr),
        "stdThan": safe_std(high_region),
        "distance": distance,
        "numOutTemperThan": float(high_region.size),
        "numOutTemperLow": float(low_region.size),
        "averageAll": safe_mean(arr),
        "environmentTemperature": float(environment_temperature),
        "threshold": threshold,
        "maxRow": float(max_pos[0]),
        "maxCol": float(max_pos[1]),
    }

    return FeatureResult(
        values=values,
        frame_valid=valid,
        invalid_reason=None if valid else "max_temperature_on_outer_2px_border",
    )


def feature_vector(feature_values: dict[str, float], columns: list[str]) -> list[float]:
    return [float(feature_values[name]) for name in columns]

