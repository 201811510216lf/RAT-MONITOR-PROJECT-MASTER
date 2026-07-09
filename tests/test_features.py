import unittest

import numpy as np

from rat_monitor.features import extract_thermal_features, feature_vector


FEATURES_12 = [
    "averageOutTemperThan", "averageOutTemperLow",
    "medianOutTemperThan", "medianOutTemperAll",
    "outTemperMax", "stdAll", "stdThan", "distance",
    "numOutTemperThan", "numOutTemperLow",
    "averageAll", "environmentTemperature",
]


class TestFeatures(unittest.TestCase):
    def test_center_hotspot_is_valid(self):
        frame = np.full((24, 32), 24.0)
        frame[12, 16] = 35.0
        result = extract_thermal_features(frame, 23.0)
        self.assertTrue(result.frame_valid)
        self.assertEqual(result.values["threshold"], 27.0)
        self.assertEqual(len(feature_vector(result.values, FEATURES_12)), 12)

    def test_outer_two_pixels_are_invalid(self):
        frame = np.full((24, 32), 24.0)
        frame[1, 10] = 35.0
        result = extract_thermal_features(frame, 23.0)
        self.assertFalse(result.frame_valid)


if __name__ == "__main__":
    unittest.main()

