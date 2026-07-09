# RAT-MONITOR-PROJECT-MASTER

面向 Raspberry Pi 3 的大鼠术后温湿度/热成像实时监测项目。

本项目把现有论文代码整理成一个真实工程：

- 内核驱动按 MLX90640 16 位寄存器协议连续采集 EEPROM、RAM、状态和子页；
- Python 通过 `/dev/mlx90640` 的 `poll()/read()/ioctl()`读取，不再通过 Adafruit Blinka 访问 I2C；
- Melexis 官方校准 API 把 EEPROM + 834-word 原始帧转换为 24×32 摄氏温度矩阵；
- HTU21D 采集环境温湿度；
- GPIO17 LED 表示系统状态；
- 树莓派本机提取热学特征并加载/训练 RQ-GPR 模型；
- Mosquitto MQTT + WebSocket 实时推送到电脑/手机网页；
- 保留 Linux 驱动、设备树、Buildroot、可选 U-Boot 的工程化目录。

主线目标是先做出完整可用系统，再逐步驱动化。

## 推荐运行顺序

1. Raspberry Pi OS Lite 验证 WiFi、I2C、LED。
2. 编译安装 `src/kernel/mlx90640_i2c.ko`，确认 `/dev/mlx90640`。
3. 执行 `scripts/fetch_melexis_library.sh` 和 `make -C src/native`。
4. 部署 `src/app`，运行 Python 完整系统。
5. 使用 `src/app/models/current/final_model.pth` 中已有的 10 维 GPyTorch RQ-GPR 模型，先跑通实时预测。
6. 用 MQTT/Web 实时查看热图、环境温湿度、预测核心体温。
7. 采集特征 CSV；如后续需要严格论文 12 维模型，再补充植入式体温标签并重新训练。

## 数据链路

```text
MLX90640
  -> kernel 16-bit I2C transfers
  -> delayed_work + kfifo
  -> /dev/mlx90640 poll/read
  -> Python raw frame parser
  -> Melexis ExtractParameters/CalculateTo
  -> 24x32 Celsius matrix
  -> feature extraction + GPR
  -> MQTT/Web
```

## 测试

```bash
make test
```

详细步骤见 [完整系统复现手册.md](完整系统复现手册.md) 和 [Plan/01_项目总览.md](Plan/01_项目总览.md)。
