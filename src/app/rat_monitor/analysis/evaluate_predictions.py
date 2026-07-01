from __future__ import annotations

import argparse
import json
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True)
    parser.add_argument("--label", default="inTemper")
    parser.add_argument("--pred", default="predictedTemperature")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    df = pd.read_csv(args.csv).dropna(subset=[args.label, args.pred])
    y = df[args.label].astype(float)
    p = df[args.pred].astype(float)
    metrics = {
        "R2": float(r2_score(y, p)),
        "RMSE": float(np.sqrt(mean_squared_error(y, p))),
        "MAE": float(mean_absolute_error(y, p)),
        "samples": int(len(df)),
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print(metrics)


if __name__ == "__main__":
    main()

