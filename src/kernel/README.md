# Kernel Driver

`mlx90640_i2c.c` 是 MLX90640 原始数据接口驱动骨架。

设计目标：

- 设备树匹配 `melexis,mlx90640`；
- 注册 `/dev/mlx90640`；
- 通过 ioctl 返回原始帧；
- 不在内核中做浮点温度换算、MQTT、模型预测。

温度换算、特征提取、GPR 模型和 MQTT 发布都在用户态完成。

