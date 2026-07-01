# MQTT 主题

兼容现有网页的主题：

```text
sensor/temperature    24×32 热矩阵
sensor/display        环境温度、湿度、阈值、预测体温、帧状态
sensor/save_control   前端开始/停止保存
sensor/save_status    保存状态反馈
```

`sensor/display` 示例：

```json
{
  "time": "20260624_103000_123",
  "sequence": 123,
  "environmentTemperature": 24.2,
  "relativeHumidity": 56.1,
  "threshold": 28.2,
  "predictedTemperature": 37.3,
  "frameValid": true
}
```

