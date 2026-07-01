from __future__ import annotations

import argparse
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description="Align feature rows with implanted core temperature labels.")
    parser.add_argument("--features", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--window-s", type=float, default=7.0)
    args = parser.parse_args()

    features = pd.read_csv(args.features)
    labels = pd.read_csv(args.labels)
    features["Time_dt"] = pd.to_datetime(features["Time"], format="%Y%m%d_%H_%M_%S_%f")
    labels["inTime_dt"] = pd.to_datetime(labels["inTime"])

    rows = []
    numeric_cols = [c for c in features.columns if c not in {"Time", "Time_dt", "predictedTemperature"}]
    for _, label in labels.iterrows():
        dt = (features["Time_dt"] - label["inTime_dt"]).abs().dt.total_seconds()
        window = features[dt <= args.window_s]
        if window.empty:
            continue
        row = {"inTime": label["inTime"], "inTemper": label["inTemper"]}
        row.update(window[numeric_cols].mean(numeric_only=True).to_dict())
        rows.append(row)

    pd.DataFrame(rows).to_csv(args.out, index=False)
    print(f"saved {args.out}, rows={len(rows)}")


if __name__ == "__main__":
    main()

