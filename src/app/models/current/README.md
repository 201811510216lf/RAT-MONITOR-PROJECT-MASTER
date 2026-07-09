# 当前 10 维 GPyTorch 模型目录

这里放置当前可直接用于实时预测的旧模型：

- `final_model.pth`
- `train_all.csv`

该模型来自旧代码，输入为 10 维热成像特征，标签列为 `inTemper`。当前工程默认配置 `feature_mode = "10d_existing"`，会加载本目录中的模型并输出 `predictedTemperature`。

10 个输入特征为：

```text
averageOutTemperThan
averageOutTemperLow
medianOutTemperThan
medianOutTemperAll
outTemperMax
stdAll
stdThan
distance
numOutTemperThan
numOutTemperLow
```

运行该模型需要 Python 环境安装：

```text
torch
gpytorch
pandas
scikit-learn
```

注意：这不是论文严格 12 维模型。若后续要使用 `averageAll` 和 `environmentTemperature` 组成论文 12 维输入，需要采集新的真实核心体温标签并重新训练。
