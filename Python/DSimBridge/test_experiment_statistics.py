import unittest
from experiment_statistics import wilson, seed_summary

class ExperimentStatisticsTests(unittest.TestCase):
    def test_wilson_extremes_and_invalid(self):
        self.assertAlmostEqual(wilson(0,100)[0],0)
        self.assertAlmostEqual(wilson(100,100)[1],1)
        self.assertTrue(wilson(60,100)[0] < .6 < wilson(60,100)[1])
        with self.assertRaises(ValueError): wilson(3,2)
    def test_seed_level_summary_requires_repeats(self):
        self.assertEqual(seed_summary([.2,.4])['n_seeds'],2)
        with self.assertRaises(ValueError): seed_summary([.2])
if __name__=='__main__': unittest.main()
