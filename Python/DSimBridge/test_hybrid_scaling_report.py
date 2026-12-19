import unittest

from hybrid_scaling_report import ci95


class HybridScalingStatisticsTests(unittest.TestCase):
    def test_seed_level_interval(self):
        result = ci95([1, 2, 3, 4, 5])
        self.assertEqual(result["mean"], 3)
        self.assertAlmostEqual(result["sd"], 2.5 ** .5)
        self.assertLess(result["ci95_low"], 3)
        self.assertGreater(result["ci95_high"], 3)

    def test_requires_five_independent_repetitions(self):
        with self.assertRaises(ValueError):
            ci95([1, 2, 3, 4])
