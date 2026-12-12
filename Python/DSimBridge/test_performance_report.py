"""Regression checks for the run-level arithmetic and incomplete outputs."""
import csv
import tempfile
import unittest
from pathlib import Path

from performance_report import aggregate


class PerformanceReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for pair in (0, 1):
            path = self.root / f"Arena_{pair:02d}" / "episode_summary.csv"
            path.parent.mkdir()
            with path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=("RunId", "PairIndex", "EpisodeId", "EpisodeWallSeconds",
                                                          "ActionsPerSecond", "ExecutedActions", "FinishReason", "ErrorCount"))
                writer.writeheader()
                writer.writerow(dict(RunId=9, PairIndex=pair, EpisodeId=1, EpisodeWallSeconds=3,
                                     ActionsPerSecond=2, ExecutedActions=6, FinishReason="GoalReached", ErrorCount=0))
        self.manifest = {"run_id": 9, "git_sha": "abc", "pair_limit": 2, "world_time_scale": 1}

    def test_parallel_throughput_uses_run_wall_not_sum_of_episodes(self):
        result = aggregate(self.root, self.manifest, 4, complete=True, completion_reason="Finished")
        self.assertEqual(result["ExecutedActions"], 12)
        self.assertEqual(result["AggregateExecutedActionsPerSecond"], 3)
        self.assertEqual(result["EpisodesPerSecond"], 0.5)
        self.assertIsNone(result["UEProcess"]["average_cpu_percent"])

    def test_early_stop_and_unfinished_actions(self):
        result = aggregate(self.root, self.manifest, 4, complete=False, completion_reason="Interrupted",
                           executed_actions_override=15)
        self.assertFalse(result["Complete"])
        self.assertEqual(result["UnfinishedEpisodeActions"], 3)

    def test_duplicate_episode_rejected(self):
        source = self.root / "Arena_00" / "episode_summary.csv"
        target = self.root / "Arena_01" / "episode_summary.csv"
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate episode identity"):
            aggregate(self.root, self.manifest, 4, complete=True, completion_reason="Finished")

    def test_mixed_run_and_nonfinite_episode_metric_rejected(self):
        source = self.root / "Arena_00" / "episode_summary.csv"
        original = source.read_text(encoding="utf-8")
        source.write_text(original.replace("9,0,1,", "10,0,1,"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Mixed RunIds"):
            aggregate(self.root, self.manifest, 4, complete=True, completion_reason="Finished")
        source.write_text(original.replace("9,0,1,3,", "9,0,1,nan,"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Non-finite episode metric"):
            aggregate(self.root, self.manifest, 4, complete=True, completion_reason="Finished")

    def test_nonfinite_process_sample_rejected(self):
        (self.root / "performance_samples.csv").write_text(
            "ProcessCpuPercent,ProcessRamMB\nnan,100\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Non-finite process sample"):
            aggregate(self.root, self.manifest, 4, complete=True, completion_reason="Finished")

    def test_action_override_cannot_understate_completed_actions(self):
        with self.assertRaisesRegex(ValueError, "below completed episode count"):
            aggregate(self.root, self.manifest, 4, complete=False, completion_reason="Interrupted",
                      executed_actions_override=11)


if __name__ == "__main__":
    unittest.main()
