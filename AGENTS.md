# 项目协作规则

1. 主线系统优先稳定：WiFi、采集、MQTT、Web、模型预测先跑通。
2. 不直接修改 Buildroot 官方 `board/` 目录。
3. 自定义 Buildroot 内容全部放在 `src/buildroot/br2-external-rat-monitor/`。
4. U-Boot 只作为可选增强，不进入主线交付。
5. 模型输入特征顺序必须和训练时完全一致。
6. 现有 `final_model.pth` 是 10 维模型；若使用论文 12 维特征，必须重新训练模型。

