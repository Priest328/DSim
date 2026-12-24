"""Small artifact fixtures for the physical-workload validator; never starts Unreal."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import hybrid_medium_fixed_workload as workload


def write_csv(path, records):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


class FixedWorkloadContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.job = dict(run_id=12345, seed=11810, arenas=2, mode="paced", actions=4)
        self.run = self.root / "Run_12345"
        self.run.mkdir()
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({"map_sha256": "a" * 64}), encoding="utf-8")
        self.summary = dict(Complete=True, ErrorCount=0, FixedActionBudgetMode=True,
                            ExecutedActions=4, FixedWorldSteps=120,
                            FixedSimulatedSeconds=2.0, WallSeconds=3.0,
                            AverageCpuPercent=5.0, PeakRamMB=100.0)
        self.manifest = dict(fixed_action_budgets=[2, 2], fixed_clock_mode="paced",
                             scenario_seed=11810, benchmark_arenas=2,
                             tactical_hybrid_v1_fixed_workload=True, git_status="",
                             sha256={"Content\\Maps\\L_TestMap.umap": "a" * 64},
                             git_sha="commit", source_snapshot_sha256="source")
        self.metrics = {"wall_seconds": 4.0}
        self.episodes = [dict(PairIndex=str(i), EpisodeId="1", ExecutedActions="2",
                              FinishReason="StoppedManually") for i in range(2)]
        self.steps = [dict(pair_index=str(i), delta_seconds="0.0166666667")
                      for i in range(2)]
        self.flush()

    def flush(self):
        for name, value in (("run_summary.json", self.summary),
                            ("manifest.json", self.manifest),
                            ("run_metrics.json", self.metrics)):
            (self.run / name).write_text(json.dumps(value), encoding="utf-8")
        write_csv(self.run / "episode_summary.csv", self.episodes)
        write_csv(self.run / "step_trace.csv", self.steps)

    def validate(self):
        with patch.object(workload, "CONFIG", self.config), patch.object(workload, "run_dir", return_value=self.run):
            return workload.validate(self.job)

    def test_accepts_complete_artifact_and_reports_separate_work_units(self):
        result = self.validate()
        self.assertEqual(result["per_pair_actions"], [2, 2])
        self.assertEqual(result["per_pair_world_steps"], [1, 1])
        self.assertEqual(result["completed_episodes"], 2)
        self.assertAlmostEqual(result["actions_per_active_second"], 4 / 3)
        self.assertEqual(result["outcomes"]["StoppedManually"], 2)

    def test_rejects_incomplete_or_wrong_provenance(self):
        for field, invalid in (("Complete", False), ("ExecutedActions", 3)):
            with self.subTest(field=field):
                original = self.summary[field]
                self.summary[field] = invalid
                self.flush()
                with self.assertRaisesRegex(ValueError, "fixed-workload contract"):
                    self.validate()
                self.summary[field] = original
        self.manifest["sha256"]["Content\\Maps\\L_TestMap.umap"] = "b" * 64
        self.flush()
        with self.assertRaisesRegex(ValueError, "fixed-workload contract"):
            self.validate()

    def test_rejects_duplicate_episode_and_unknown_terminal(self):
        self.episodes.append(dict(self.episodes[0], ExecutedActions="0"))
        self.flush()
        with self.assertRaisesRegex(ValueError, "repeats an episode identity"):
            self.validate()
        self.episodes.pop()
        self.episodes[1]["FinishReason"] = "Unexpected"
        self.flush()
        with self.assertRaisesRegex(ValueError, "unexpected terminal"):
            self.validate()

    def test_rejects_missing_time_evidence_and_unbalanced_actions(self):
        self.summary["FixedWorldSteps"] = 0
        self.flush()
        with self.assertRaisesRegex(ValueError, "lacks world-step"):
            self.validate()
        self.summary["FixedWorldSteps"] = 120
        self.episodes[0]["ExecutedActions"] = "1"
        self.flush()
        with self.assertRaisesRegex(ValueError, "fixed-workload contract"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
