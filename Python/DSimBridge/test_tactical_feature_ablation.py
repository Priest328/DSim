import unittest

from analyze_four_tabular_state_alias import key


class TacticalFeatureAblationTest(unittest.TestCase):
    def setUp(self):
        self.exposed = [0.318331, 0.049825, -0.051669, 0.049825, 0.159528,
                        -0.366812, 1.0, 0.019448, -0.010534, 0.022117, 1.0,
                        0.071779, 0.0]
        self.protected = [0.320599, 0.053831, 0.078066, -0.009855, -0.213408,
                          -0.056037, 1.0, 0.110715, -0.066528, 0.129166, 1.0,
                          0.078686, 1.0]

    def test_recorded_cover_alias_and_position_bins(self):
        self.assertEqual(key(self.exposed, 1), key(self.protected, 1))
        for version in (3, 5):
            self.assertNotEqual(key(self.exposed, version), key(self.protected, version))
        x_bin, y_bin = 32, 5
        self.assertEqual((key(self.exposed, 3) >> 10) & 255, x_bin + 128)
        self.assertEqual((key(self.exposed, 4) >> 7) & 255, y_bin + 128)
        self.assertEqual((key(self.exposed, 5) >> 16) & 255, x_bin + 128)

    def test_drone_and_cover_are_independent_features(self):
        changed = list(self.exposed)
        changed[2] = 0.12
        self.assertEqual(key(self.exposed, 3), key(changed, 3))
        self.assertNotEqual(key(self.exposed, 4), key(changed, 4))
        self.assertNotEqual(key(self.exposed, 5), key(changed, 5))
        changed = list(self.exposed)
        changed[12] = 1.0
        self.assertEqual(key(self.exposed, 4), key(changed, 4))
        self.assertNotEqual(key(self.exposed, 3), key(changed, 3))

    def test_bounded_domain_rejects_outside(self):
        outside = list(self.exposed)
        outside[0] = 1.29
        with self.assertRaises(ValueError):
            key(outside, 5)
        self.assertLess(key(self.exposed, 3), 1 << 18)
        self.assertLess(key(self.exposed, 4), 1 << 23)
        self.assertLess(key(self.exposed, 5), 1 << 24)


if __name__ == "__main__":
    unittest.main()
