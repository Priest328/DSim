import unittest

from analyze_four_tabular_state_alias import key
from validate_tactical_state_decisions import key_matches_logged


class DecisionPrecisionTest(unittest.TestCase):
    def test_printed_boundary_accepts_only_adjacent_float_key(self):
        observation = [0.275, 0.083409, 0.0, 0.0, 0.0, 0.0, 1.0,
                       0.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        lower = list(observation)
        lower[0] -= 1e-7
        self.assertNotEqual(key(observation, 1), key(lower, 1))
        self.assertTrue(key_matches_logged(observation, 1, key(lower, 1)))
        other = list(observation)
        other[0] -= 0.03
        self.assertFalse(key_matches_logged(observation, 1, key(other, 1)))


if __name__ == "__main__":
    unittest.main()
