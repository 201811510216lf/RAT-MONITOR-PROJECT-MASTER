from __future__ import annotations

import argparse
import time
from datetime import datetime

import numpy as np

from .config import AppConfig
from .features import extract_thermal_features, feature_vector
from .model.gp_model import GprPredictor
from .mqtt_bus import MqttBus
from .sensors.htu21d import HTU21D
from .sensors.mlx90640 import MLX90640Reader, FakeMLX90640Reader
from .storage import DataStorage


def now_text() -> str:
    return datetime.now().strftime("%Y%m%d_%H_%M_%S_%f")[:-3]


def run(simulate: bool = False) -> None:
    cfg = AppConfig()
    cfg.runtime.log_dir.mkdir(parents=True, exist_ok=True)

    bus = MqttBus(cfg.mqtt)
    bus.start()
    storage = DataStorage(cfg.runtime.data_dir)

    mlx = FakeMLX90640Reader() if simulate else MLX90640Reader(
        device=cfg.sensor.mlx_device,
        calibration_library=cfg.sensor.mlx_calibration_library,
        refresh_rate_code=cfg.sensor.mlx_refresh_rate_code,
        emissivity=cfg.sensor.mlx_emissivity,
        reflected_temperature_shift_c=cfg.sensor.mlx_reflected_temperature_shift_c,
    )
    htu = None if simulate else HTU21D(cfg.sensor.htu21d_bus, cfg.sensor.htu21d_address)
    if htu is not None:
        htu.reset_sensor()

    predictor = GprPredictor(cfg.model.model_dir, cfg.model.feature_columns)

    sequence = 0
    while True:
        timestamp = now_text()
        sequence += 1
        start = time.time()

        try:
            if simulate:
                environment_temperature = 24.0
                relative_humidity = 55.0
            else:
                environment_temperature = float(htu.read_temperature())
                relative_humidity = float(htu.read_humidity())

            frame = np.round(mlx.read_frame(), 2)
        except (OSError, TimeoutError, ValueError, RuntimeError) as exc:
            bus.publish_status("sensor_error", str(exc))
            time.sleep(1.0)
            continue

        result = extract_thermal_features(frame, environment_temperature)

        predicted = None
        if result.frame_valid:
            try:
                vec = feature_vector(result.values, cfg.model.feature_columns)
                predicted = predictor.predict(vec)
            except Exception as exc:
                bus.publish_status("model_error", str(exc))

        raw = getattr(mlx, "last_raw_frame", None)
        display = {
            "time": timestamp,
            "sequence": raw.sequence if raw is not None else sequence,
            "subpage": raw.subpage if raw is not None else None,
            "driverFlags": raw.flags if raw is not None else None,
            "environmentTemperature": round(environment_temperature, 2),
            "relativeHumidity": round(relative_humidity, 2),
            "sensorAmbientTemperature": getattr(mlx, "last_ambient_temperature", None),
            "threshold": round(result.values["threshold"], 2),
            "predictedTemperature": None if predicted is None else round(predicted, 4),
            "frameValid": result.frame_valid,
            "invalidReason": result.invalid_reason,
        }
        bus.publish_json(cfg.mqtt.topic_temperature, frame.tolist())
        bus.publish_json(cfg.mqtt.topic_display, display)

        if bus.saving_enabled():
            path = storage.save_feature_row(
                timestamp, result.values, relative_humidity, predicted, result.frame_valid
            )
            bus.publish_status("success", f"saved {path}")

        elapsed = time.time() - start
        time.sleep(max(0.0, cfg.runtime.sample_interval_s - elapsed))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--simulate", action="store_true", help="run without hardware")
    args = parser.parse_args()
    run(simulate=args.simulate)


if __name__ == "__main__":
    main()
