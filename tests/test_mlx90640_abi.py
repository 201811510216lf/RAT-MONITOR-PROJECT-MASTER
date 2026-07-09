import struct
import unittest

from rat_monitor.sensors.mlx90640 import (
    EEPROM_STRUCT,
    FRAME_STRUCT,
    RAT_MLX90640_EEPROM_WORDS,
    RAT_MLX90640_FRAME_WORDS,
    RAT_MLX90640_MAGIC,
)


class TestMlx90640Abi(unittest.TestCase):
    def test_frame_size_and_fields(self):
        self.assertEqual(FRAME_STRUCT.size, 1704)
        words = tuple(range(RAT_MLX90640_FRAME_WORDS))
        packed = FRAME_STRUCT.pack(
            RAT_MLX90640_MAGIC, 2, 7, RAT_MLX90640_FRAME_WORDS,
            123456789, 0, 0x0009, 0x1900, 1, 3, *words
        )
        unpacked = FRAME_STRUCT.unpack(packed)
        self.assertEqual(unpacked[2], 7)
        self.assertEqual(unpacked[8], 1)
        self.assertEqual(unpacked[10:], words)

    def test_eeprom_size(self):
        self.assertEqual(EEPROM_STRUCT.size, 1676)
        self.assertEqual(RAT_MLX90640_EEPROM_WORDS, 832)


if __name__ == "__main__":
    unittest.main()

