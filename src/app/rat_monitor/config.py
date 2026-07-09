from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class MqttConfig:
    broker: str = "127.0.0.1"
    port: int = 1883
    topic_temperature: str = "sensor/temperature"
    topic_display: str = "sensor/display"
    topic_save_control: str = "sensor/save_control"
    topic_save_status: str = "sensor/save_status"


@dataclass
class SensorConfig:
    mlx_device: str = "/dev/mlx90640"
    mlx_refresh_rate_code: int = 2
    mlx_calibration_library: Path = Path("src/native/build/libmlx90640_calibration.so")
    mlx_emissivity: float = 0.95
    mlx_reflected_temperature_shift_c: float = 8.0
    htu21d_bus: int = 3
    htu21d_address: int = 0x40
    led_gpio: int = 17
    frame_rows: int = 24
    frame_cols: int = 32


@dataclass
class ModelConfig:
    feature_mode: str = "10d_existing"
    model_dir: Path = Path("src/app/models/current")
    model_file: str = "final_model.pth"
    train_csv: str = "train_all.csv"

    @property
    def feature_columns(self) -> list[str]:
        base = [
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
        if self.feature_mode == "12d_paper":
            return base + ["averageAll", "environmentTemperature"]
        return base


@dataclass
class RuntimeConfig:
    base_dir: Path = Path("/home/yanglab/Mlx90640Data")
    data_dir: Path = Path("/home/yanglab/Mlx90640Data/data")
    log_dir: Path = Path("/home/yanglab/Mlx90640Data/log")
    device_id: str = "rpi3-rat-monitor-01"
    sample_interval_s: float = 5.0
    save_raw_frames: bool = False


@dataclass
class AppConfig:
    mqtt: MqttConfig = field(default_factory=MqttConfig)
    sensor: SensorConfig = field(default_factory=SensorConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
