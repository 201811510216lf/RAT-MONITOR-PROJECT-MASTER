import time
from smbus2 import SMBus


class HTU21D:
    def __init__(self, bus_number: int = 3, address: int = 0x40):
        self.bus = SMBus(bus_number)
        self.address = address

    def reset_sensor(self) -> None:
        self.bus.write_byte(self.address, 0xFE)
        time.sleep(0.5)

    def read_temperature(self) -> float:
        raw = self.bus.read_word_data(self.address, 0xE3)
        raw = ((raw << 8) & 0xFF00) + (raw >> 8)
        return -46.85 + (175.72 * raw / 65536.0)

    def read_humidity(self) -> float:
        raw = self.bus.read_word_data(self.address, 0xE5)
        raw = ((raw << 8) & 0xFF00) + (raw >> 8)
        return -6.0 + (125.0 * raw / 65536.0)

