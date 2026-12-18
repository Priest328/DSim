import unittest
from cpu_accounting import normalized_cpu_percent
class CpuAccountingTests(unittest.TestCase):
    def test_normalization_and_reset(self):
        self.assertAlmostEqual(normalized_cpu_percent(1,2,1,32),3.125)
        self.assertIsNone(normalized_cpu_percent(2,1,1,32))
        self.assertIsNone(normalized_cpu_percent(1,2,0,32))
if __name__=='__main__':unittest.main()
