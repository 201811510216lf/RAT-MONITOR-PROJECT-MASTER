from __future__ import annotations

import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import select
import struct
import time

import numpy as np


RAT_MLX90640_MAGIC = 0x524D4C58
RAT_MLX90640_ABI_VERSION = 2
RAT_MLX90640_FRAME_WORDS = 834
RAT_MLX90640_EEPROM_WORDS = 832

FRAME_STRUCT = struct.Struct("<IIIIQiHHHH834H")
EEPROM_STRUCT = struct.Struct("<IIHH832H")

_IOC_NRBITS = 8
_IOC_TYPEBITS = 8
_IOC_SIZEBITS = 14
_IOC_NRSHIFT = 0
_IOC_TYPESHIFT = _IOC_NRSHIFT + _IOC_NRBITS
_IOC_SIZESHIFT = _IOC_TYPESHIFT + _IOC_TYPEBITS
_IOC_DIRSHIFT = _IOC_SIZESHIFT + _IOC_SIZEBITS
_IOC_WRITE = 1
_IOC_READ = 2


def _ioc(direction: int, ioctl_type: int, number: int, size: int) -> int:
    return (
        (direction << _IOC_DIRSHIFT)
        | (ioctl_type << _IOC_TYPESHIFT)
        | (number << _IOC_NRSHIFT)
        | (size << _IOC_SIZESHIFT)
    )


IOCTL_TYPE = ord("M")
IOCTL_GET_EEPROM = _ioc(_IOC_READ, IOCTL_TYPE, 1, EEPROM_STRUCT.size)
IOCTL_SET_REFRESH_RATE = _ioc(_IOC_WRITE, IOCTL_TYPE, 2, 1)


@dataclass(frozen=True)
class RawFrame:
    sequence: int
    timestamp_ns: int
    status: int
    status_register: int
    control_register: int
    subpage: int
    flags: int
    words: tuple[int, ...]


class LinuxMLX90640Device:
    """read()/poll()/ioctl client for the /dev/mlx90640 kernel ABI."""

    def __init__(self, path: str = "/dev/mlx90640", refresh_rate_code: int = 2):
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.poller = select.poll()
        self.poller.register(self.fd, select.POLLIN | select.POLLERR | select.POLLHUP)
        self.set_refresh_rate(refresh_rate_code)

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def get_eeprom(self) -> tuple[int, ...]:
        import fcntl

        buffer = bytearray(EEPROM_STRUCT.size)
        fcntl.ioctl(self.fd, IOCTL_GET_EEPROM, buffer, True)
        unpacked = EEPROM_STRUCT.unpack(buffer)
        magic, version, count, _reserved = unpacked[:4]
        if magic != RAT_MLX90640_MAGIC or version != RAT_MLX90640_ABI_VERSION:
            raise RuntimeError(f"unsupported MLX90640 ABI: magic={magic:#x}, version={version}")
        if count != RAT_MLX90640_EEPROM_WORDS:
            raise RuntimeError(f"invalid EEPROM word count: {count}")
        return tuple(unpacked[4:])

    def set_refresh_rate(self, code: int) -> None:
        import fcntl

        if not 0 <= code <= 7:
            raise ValueError("refresh rate code must be 0..7")
        data = bytearray(struct.pack("B", code))
        fcntl.ioctl(self.fd, IOCTL_SET_REFRESH_RATE, data, True)

    def read_raw_frame(self, timeout_ms: int = 2000) -> RawFrame:
        events = self.poller.poll(timeout_ms)
        if not events:
            raise TimeoutError(f"timeout waiting for {self.path}")
        if events[0][1] & (select.POLLERR | select.POLLHUP):
            raise OSError(f"device error while polling {self.path}")

        data = os.read(self.fd, FRAME_STRUCT.size)
        if len(data) != FRAME_STRUCT.size:
            raise OSError(f"short MLX90640 frame: {len(data)}/{FRAME_STRUCT.size}")

        unpacked = FRAME_STRUCT.unpack(data)
        magic, version, sequence, count = unpacked[:4]
        if magic != RAT_MLX90640_MAGIC or version != RAT_MLX90640_ABI_VERSION:
            raise RuntimeError(f"unsupported frame ABI: magic={magic:#x}, version={version}")
        if count != RAT_MLX90640_FRAME_WORDS:
            raise RuntimeError(f"invalid frame word count: {count}")

        return RawFrame(
            sequence=sequence,
            timestamp_ns=unpacked[4],
            status=unpacked[5],
            status_register=unpacked[6],
            control_register=unpacked[7],
            subpage=unpacked[8],
            flags=unpacked[9],
            words=tuple(unpacked[10:]),
        )


class MelexisCalibration:
    """ctypes wrapper around the official Melexis MLX90640 API bridge."""

    def __init__(self, library_path: str | Path, eeprom: tuple[int, ...]):
        self.library_path = Path(library_path)
        if not self.library_path.exists():
            raise FileNotFoundError(
                f"calibration library not found: {self.library_path}; "
                "run scripts/fetch_melexis_library.sh and make -C src/native"
            )

        self.lib = ctypes.CDLL(str(self.library_path))
        self.lib.rm_mlx90640_create.argtypes = [ctypes.POINTER(ctypes.c_uint16)]
        self.lib.rm_mlx90640_create.restype = ctypes.c_void_p
        self.lib.rm_mlx90640_destroy.argtypes = [ctypes.c_void_p]
        self.lib.rm_mlx90640_calculate.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.c_float,
            ctypes.c_float,
            ctypes.POINTER(ctypes.c_float),
            ctypes.POINTER(ctypes.c_float),
        ]
        self.lib.rm_mlx90640_calculate.restype = ctypes.c_int

        ee_array = (ctypes.c_uint16 * RAT_MLX90640_EEPROM_WORDS)(*eeprom)
        self.ctx = self.lib.rm_mlx90640_create(ee_array)
        if not self.ctx:
            raise RuntimeError("MLX90640_ExtractParameters rejected EEPROM data")

    def close(self) -> None:
        if self.ctx:
            self.lib.rm_mlx90640_destroy(self.ctx)
            self.ctx = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def calculate(
        self,
        raw: RawFrame,
        emissivity: float = 0.95,
        reflected_temperature_shift_c: float = 8.0,
    ) -> tuple[np.ndarray | None, float]:
        frame = (ctypes.c_uint16 * RAT_MLX90640_FRAME_WORDS)(*raw.words)
        temperatures = (ctypes.c_float * 768)()
        ambient = ctypes.c_float()
        result = self.lib.rm_mlx90640_calculate(
            self.ctx,
            frame,
            ctypes.c_float(emissivity),
            ctypes.c_float(reflected_temperature_shift_c),
            temperatures,
            ctypes.byref(ambient),
        )
        if result < 0:
            raise RuntimeError(f"Melexis temperature conversion failed: {result}")
        if result == 1:
            return None, float(ambient.value)  # waiting for the second subpage
        return np.ctypeslib.as_array(temperatures).copy().reshape(24, 32), float(ambient.value)


class MLX90640Reader:
    """Default production reader: /dev -> raw frame -> Melexis calibration -> Celsius."""

    def __init__(
        self,
        device: str = "/dev/mlx90640",
        calibration_library: str | Path = "src/native/build/libmlx90640_calibration.so",
        refresh_rate_code: int = 2,
        emissivity: float = 0.95,
        reflected_temperature_shift_c: float = 8.0,
    ):
        self.device = LinuxMLX90640Device(device, refresh_rate_code)
        self.calibration = MelexisCalibration(calibration_library, self.device.get_eeprom())
        self.emissivity = emissivity
        self.reflected_temperature_shift_c = reflected_temperature_shift_c
        self.last_raw_frame: RawFrame | None = None
        self.last_ambient_temperature: float | None = None

    def read_frame(self, timeout_ms: int = 2500) -> np.ndarray:
        deadline = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < deadline:
            raw = self.device.read_raw_frame(max(1, int((deadline - time.monotonic()) * 1000)))
            self.last_raw_frame = raw
            frame, ambient = self.calibration.calculate(
                raw, self.emissivity, self.reflected_temperature_shift_c
            )
            self.last_ambient_temperature = ambient
            if frame is not None:
                return frame
        raise TimeoutError("did not receive both MLX90640 subpages before timeout")


class FakeMLX90640Reader:
    """Development reader for PC-side tests without hardware."""

    def __init__(self):
        self.seq = 0
        self.last_raw_frame = None
        self.last_ambient_temperature = 25.0

    def read_frame(self) -> np.ndarray:
        self.seq += 1
        base = np.full((24, 32), 24.5)
        rr, cc = np.ogrid[:24, :32]
        hot = 8.0 * np.exp(-((rr - 12) ** 2 + (cc - 16) ** 2) / 35.0)
        noise = np.random.normal(0, 0.08, size=(24, 32))
        return base + hot + noise
