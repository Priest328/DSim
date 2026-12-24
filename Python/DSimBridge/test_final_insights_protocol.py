"""Frozen profiler matrix and eight-episode guard command contracts."""

import json
import unittest

from final_insights_parallel_study import PROTOCOL, command, jobs


class FinalInsightsProtocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads(PROTOCOL.read_text(encoding="utf-8"))

    def test_run_ids_are_unique_and_holdouts_unused(self):
        planned = [job for group in ("a", "b", "overhead") for job in jobs(self.config, group)]
        self.assertEqual(len(planned), 21)
        self.assertEqual(len({job["run_id"] for job in planned}), len(planned))
        self.assertTrue(all(job["seed"] not in self.config["reserved_holdout_episode_seeds"]
                            for job in planned))

    def test_learning_commands_use_equal_natural_episode_totals_and_opt_in_guard(self):
        expected = {1: [8], 2: [4, 4], 4: [2, 2, 2, 2]}
        for job in jobs(self.config, "b"):
            with self.subTest(job=job["run_id"]):
                self.assertEqual(job["budgets"], expected[job["arenas"]])
                self.assertEqual(sum(job["budgets"]), 8)
                args = command(job)
                self.assertIn("--final-insights-eight", args)
                self.assertIn("--insights-trace", args)
                self.assertNotIn("--tactical-hybrid-v1-30-pilot", args)
                self.assertEqual(args[args.index("--total-episodes") + 1], "8")
                self.assertEqual(args[args.index("--shared-q-episode-checkpoints") + 1],
                                 str(max(job["budgets"])))

    def test_scripted_and_overhead_conditions_differ_only_in_trace_flag(self):
        traced = next(jobs(self.config, "a"))
        untraced = next(jobs(self.config, "overhead"))
        self.assertEqual((traced["seed"], traced["arenas"], traced["actions"]),
                         (untraced["seed"], untraced["arenas"], untraced["actions"]))
        self.assertIn("--insights-trace", command(traced))
        self.assertNotIn("--insights-trace", command(untraced))


if __name__ == "__main__":
    unittest.main()
