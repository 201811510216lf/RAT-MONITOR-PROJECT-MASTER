from __future__ import annotations

from pathlib import Path
import pandas as pd
import torch
import gpytorch


class RationalQuadraticKernel(gpytorch.kernels.Kernel):
    def __init__(self, alpha=0.5, **kwargs):
        super().__init__(has_lengthscale=True, **kwargs)
        self.register_parameter("raw_alpha", torch.nn.Parameter(torch.tensor(alpha)))
        self.register_constraint("raw_alpha", gpytorch.constraints.Positive())

    @property
    def alpha(self):
        return self.raw_alpha_constraint.transform(self.raw_alpha)

    @alpha.setter
    def alpha(self, value):
        self.raw_alpha = self.raw_alpha_constraint.inverse_transform(value)

    def forward(self, x1, x2, diag=False, **params):
        distance = self.covar_dist(x1, x2, diag=diag, **params)
        return (1 + distance.pow(2) / (2 * self.alpha)).pow(-self.alpha)


class GPRegressionModel(gpytorch.models.ExactGP):
    def __init__(self, train_x, train_y, likelihood, alpha=0.5):
        super().__init__(train_x, train_y, likelihood)
        self.mean_module = gpytorch.means.ConstantMean()
        self.covar_module = gpytorch.kernels.ScaleKernel(RationalQuadraticKernel(alpha=alpha))

    def forward(self, x):
        mean_x = self.mean_module(x)
        covar_x = self.covar_module(x)
        return gpytorch.distributions.MultivariateNormal(mean_x, covar_x)


class GprPredictor:
    def __init__(self, model_dir: Path, feature_columns: list[str]):
        self.model_dir = Path(model_dir)
        self.feature_columns = feature_columns
        self.model = None
        self.likelihood = None
        self.scaler_X = None
        self.scaler_y = None

    def load(self) -> None:
        checkpoint = torch.load(self.model_dir / "final_model.pth", weights_only=False, map_location="cpu")
        self.scaler_X = checkpoint["scaler_X"]
        self.scaler_y = checkpoint["scaler_y"]

        train_data = pd.read_csv(self.model_dir / "train_all.csv")
        train_x = torch.tensor(
            self.scaler_X.transform(train_data[self.feature_columns].values),
            dtype=torch.float32,
        )
        train_y = torch.tensor(
            self.scaler_y.transform(train_data["inTemper"].values.reshape(-1, 1)).flatten(),
            dtype=torch.float32,
        )

        self.likelihood = gpytorch.likelihoods.GaussianLikelihood()
        self.model = GPRegressionModel(train_x, train_y, self.likelihood, 1.0)
        self.model.load_state_dict(checkpoint["model_state_dict"])
        self.likelihood.load_state_dict(checkpoint["likelihood_state_dict"])
        self.model.eval()
        self.likelihood.eval()

    def predict(self, features: list[float]) -> float:
        if self.model is None:
            self.load()
        x = torch.tensor(self.scaler_X.transform([features]), dtype=torch.float32).view(1, -1)
        with torch.no_grad(), gpytorch.settings.fast_pred_var():
            pred = self.likelihood(self.model(x)).mean
        return float(self.scaler_y.inverse_transform(pred.numpy().reshape(-1, 1)).flatten()[0])

