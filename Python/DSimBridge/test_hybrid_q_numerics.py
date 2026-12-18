import unittest

from hybrid_q_numerics import compare_tables, greedy_action


class HybridQNumericsTests(unittest.TestCase):
    def test_strict_cpp_tie_break_and_margin(self):
        self.assertEqual(greedy_action((0, 0, 0)), 1)
        self.assertEqual(greedy_action((0.2, 0.2, 0.1)), 1)
        self.assertEqual(greedy_action((0.1, 0.2, 0.2)), 2)
        result = compare_tables({7: (0.1, 0.2, 0.0)}, {7: (0.1, 0.2 + 1e-9, 0.0)}, {7, 8})
        self.assertTrue(result["q_within_tolerance"])
        self.assertTrue(result["policy_agreement"])

    def test_small_difference_can_change_policy(self):
        result = compare_tables({7: (0, 0, 0)}, {7: (0, 1e-9, 0)}, {7})
        self.assertTrue(result["q_within_tolerance"])
        self.assertFalse(result["policy_agreement"])
        self.assertEqual(result["unstable_differing_states"], [7])

    def test_change_in_losing_action_does_not_invalidate_unchanged_tie(self):
        result = compare_tables({7: (0, 0, -0.002)}, {7: (0, 0, -0.002000001)}, {7})
        self.assertTrue(result["policy_agreement"])

    def test_missing_state_or_excessive_difference_fails(self):
        self.assertFalse(compare_tables({7: (0, 0, 0)}, {}, {7})["q_within_tolerance"])
        self.assertFalse(compare_tables({7: (0, 0, 0)}, {7: (1e-7, 0, 0)}, {7})["q_within_tolerance"])
