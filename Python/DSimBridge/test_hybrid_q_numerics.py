import unittest

from hybrid_q_numerics import compare_tables, greedy_action, frozen_outcomes_match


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

    def test_frozen_evaluation_requires_same_outcomes_and_unchanged_hash(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp:
            roots = [Path(temp) / name for name in ("paced", "uncapped")]
            for root in roots:
                root.mkdir()
                (root / "run_summary.json").write_text(json.dumps({"Complete": True, "GlobalQUpdates": 0,
                    "InitialQHashSHA1": "hash", "FinalQHashSHA1": "hash"}))
                (root / "episode_summary.csv").write_text("EpisodeSeed,FinishReason\n9900,GoalReached\n")
            self.assertTrue(frozen_outcomes_match(*roots, "hash", "hash")["match"])
            self.assertFalse(frozen_outcomes_match(*roots, "other", "hash")["match"])
