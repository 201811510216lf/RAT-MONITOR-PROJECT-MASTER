# RAT-MONITOR-PROJECT-MASTER

面向 Raspberry Pi 3 的大鼠术后温湿度/热成像实时监测项目。

本项目把现有论文代码整理成一个真实工程：

- MLX90640 采集 24×32 热成像矩阵；
- HTU21D 采集环境温湿度；
- GPIO17 LED 表示系统状态；
- 树莓派本机提取热学特征并加载/训练 RQ-GPR 模型；
- Mosquitto MQTT + WebSocket 实时推送到电脑/手机网页；
- 保留 Linux 驱动、设备树、Buildroot、可选 U-Boot 的工程化目录。

主线目标是先做出完整可用系统，再逐步驱动化。

## 推荐运行顺序

1. Raspberry Pi OS Lite 验证 WiFi、I2C、LED。
2. 部署 `src/app`，运行 Python 完整系统。
3. 用 MQTT/Web 实时查看热图、环境温湿度、预测核心体温。
4. 采集特征与植入式体温标签，生成训练集。
5. 树莓派本机训练或加载 RQ-GPR 模型。
6. 再进入 `src/kernel`、`src/buildroot` 做驱动化。

详细步骤见 [Plan/01_项目总览.md](Plan/01_项目总览.md)。

