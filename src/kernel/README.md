# Kernel Driver

`mlx90640_i2c.c` 是 MLX90640 原始数据流驱动。

设计目标：

- 设备树匹配 `melexis,mlx90640`；
- 注册 `/dev/mlx90640`；
- 使用 raw `i2c_transfer()`发送 16 位大端寄存器地址；
- 从 `0x2400` 分块读取 832-word EEPROM并缓存；
- 检查 `0x8000` data-ready位，连续读取`0x0400`开始的832 words；
- 将`0x800D`控制寄存器和子页组成Melexis 834-word frame；
- 使用延迟工作队列采集，使用16帧`kfifo`缓冲；
- 实现阻塞/非阻塞`read()`和`poll()`；
- ioctl提供EEPROM、刷新率、统计和FIFO清空；
- I2C传输包含重试，帧包含基本完整性检查；
- 不在内核中做浮点温度换算、MQTT、模型预测。

温度换算由`src/native`中的Melexis官方API桥完成；特征提取、GPR模型和MQTT发布在Python用户态完成。

## 用户态验证

```bash
cc -I../../include ../../lib/rat_mlx90640_read.c -o rat_mlx90640_read
sudo ./rat_mlx90640_read /dev/mlx90640
```
