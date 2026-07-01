from __future__ import annotations

import numpy as np


class MLX90640Reader:
    """Hardware reader for MLX90640 via Adafruit Blinka."""

    def __init__(self, frequency: int = 800_000, refresh_hz: int = 2):
        import adafruit_mlx90640
        import board
        import busio

        self._adafruit_mlx90640 = adafruit_mlx90640
        i2c = busio.I2C(board.SCL, board.SDA, frequency=frequency)
        self.mlx = adafruit_mlx90640.MLX90640(i2c)
        if refresh_hz <= 2:
            self.mlx.refresh_rate = adafruit_mlx90640.RefreshRate.REFRESH_2_HZ
        else:
            self.mlx.refresh_rate = adafruit_mlx90640.RefreshRate.REFRESH_4_HZ
        self.frame = [0.0] * 768

    def read_frame(self) -> np.ndarray:
        self.mlx.getFrame(self.frame)
        return np.array(self.frame, dtype=float).reshape(24, 32)


class FakeMLX90640Reader:
    """Development reader for PC-side testing without hardware."""

    def __init__(self):
        self.seq = 0

    def read_frame(self) -> np.ndarray:
        self.seq += 1
        base = np.full((24, 32), 24.5)
        rr, cc = np.ogrid[:24, :32]
        hot = 8.0 * np.exp(-((rr - 12) ** 2 + (cc - 16) ** 2) / 35.0)
        noise = np.random.normal(0, 0.08, size=(24, 32))
        return base + hot + noise

