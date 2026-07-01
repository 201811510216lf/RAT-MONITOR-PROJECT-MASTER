from __future__ import annotations

import argparse
from pathlib import Path

import gpytorch
import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

from rat_monitor.model.gp_model import GPRegressionModel


def train_once(x_np, y_np, iterations: int = 80):
    scaler_x = StandardScaler()
    scaler_y = StandardScaler()
    x = torch.tensor(scaler_x.fit_transform(x_np), dtype=torch.float32)
    y = torch.tensor(scaler_y.fit_transform(y_np.reshape(-1, 1)).flatten(), dtype=torch.float32)

    likelihood = gpytorch.likelihoods.GaussianLikelihood()
    model = GPRegressionModel(x, y, likelihood, 1.0)
    model.train()
    likelihood.train()

    optimizer = torch.optim.Adam(model.parameters(), lr=0.1)
    mll = gpytorch.mlls.ExactMarginalLogLikelihood(likelihood, model)
    for _ in range(iterations):
        optimizer.zero_grad()
        loss = -mll(model(x), y)
        loss.backward()
        optimizer.step()
    return model, likelihood, scaler_x, scaler_y, x, y


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--mode", choices=["10d_existing", "12d_paper"], default="10d_existing")
    args = parser.parse_args()

    columns_10 = [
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
    ]
    columns = columns_10 if args.mode == "10d_existing" else columns_10 + [
        "averageAll",
        "environmentTemperature",
    ]

    df = pd.read_csv(args.csv).dropna(subset=columns + ["inTemper"])
    x_np = df[columns].values.astype(float)
    y_np = df["inTemper"].values.astype(float)

    model, likelihood, scaler_x, scaler_y, _, _ = train_once(x_np, y_np)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state_dict": model.state_dict(),
            "likelihood_state_dict": likelihood.state_dict(),
            "scaler_X": scaler_x,
            "scaler_y": scaler_y,
            "feature_columns": columns,
        },
        out / "final_model.pth",
    )
    df.to_csv(out / "train_all.csv", index=False)
    joblib.dump({"feature_columns": columns, "label_column": "inTemper"}, out / "model_meta.joblib")

    # quick in-sample metric for smoke test; full CV can be expensive on Pi 3
    model.eval()
    likelihood.eval()
    x = torch.tensor(scaler_x.transform(x_np), dtype=torch.float32)
    with torch.no_grad(), gpytorch.settings.fast_pred_var():
        pred = likelihood(model(x)).mean.numpy().reshape(-1, 1)
    y_pred = scaler_y.inverse_transform(pred).flatten()
    print({
        "R2": float(r2_score(y_np, y_pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y_np, y_pred))),
        "MAE": float(mean_absolute_error(y_np, y_pred)),
        "samples": int(len(df)),
    })


if __name__ == "__main__":
    main()

