from __future__ import annotations

import csv
from pathlib import Path


FEATURE_COLUMNS = [
    "Time",
    "averageOutTemperThan",
    "averageOutTemperLow",
    "medianOutTemperThan",
    "medianOutTemperAll",
    "outTemperMax",
    "stdAll",
    "stdThan",
    "distance",
    "numOutTemperThan",
    "numOutTemperLow",
    "averageAll",
    "environmentTemperature",
    "relativeHumidity",
    "threshold",
    "frameValid",
    "predictedTemperature",
]


class DataStorage:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.feature_dir = self.data_dir / "features"
        self.raw_dir = self.data_dir / "raw_frames"
        self.feature_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def feature_csv_path(self, timestamp: str) -> Path:
        return self.feature_dir / f"FeatureData{timestamp[:8]}.csv"

    def save_feature_row(self, timestamp: str, values: dict, humidity: float | None, predicted: float | None, valid: bool) -> Path:
        path = self.feature_csv_path(timestamp)
        exists = path.exists()
        row = {
            "Time": timestamp,
            **values,
            "relativeHumidity": humidity if humidity is not None else "",
            "frameValid": int(valid),
            "predictedTemperature": predicted if predicted is not None else "",
        }
        with path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FEATURE_COLUMNS)
            if not exists:
                writer.writeheader()
            writer.writerow({k: row.get(k, "") for k in FEATURE_COLUMNS})
        return path

