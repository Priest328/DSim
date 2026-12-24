"""Physical multi-arena gate on temporary raw artifacts, without launching UE."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import parallel_runtime_probe as probe


def csv_file(path, records):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)


class ParallelRuntimeArtifactGate(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = self.root / "Saved/Experiments/Run_12345"
        self.arena = self.run / "Arena_0"
        self.arena.mkdir(parents=True)
        self.args = SimpleNamespace(run_id=12345, arenas=1, total=1,
                                    seed=4000, policy="TowardGoal", time_scale=1)
        self.manifest = dict(all_pairs_rl=True, pair_limit=1,
                             reward_schema_version=2, exact_episode_limit=True)
        self.summary = dict(Complete=True, ErrorCount=0, ExecutedActions=2,
                            CompletedEpisodes=1, WallSeconds=5.0)
        self.episode = dict(PairIndex="0", EpisodeId="1", SaveSucceeded="1", ErrorCount="0",
                            ExecutedActions="2", EpisodeDuration="2.0", EpisodeWallSeconds="5.0",
                            TotalReward="0.2", EpisodeSeed="4000",
                            OutputTrainingFile=str(self.root / "unused.json"))
        self.audit = {"pairs": [dict(bot="b0", drone="d0", goal="g0",
                                      geometry_matches_pair0_2cm=True, goal_path=True,
                                      cover_path=True, covers=1)]}
        self.flush()

    def flush(self):
        for name, value in (("manifest.json", self.manifest),
                            ("run_summary.json", self.summary),
                            ("benchmark_arena_audit.json", self.audit)):
            (self.run / name).write_text(json.dumps(value), encoding="utf-8")
        csv_file(self.arena / "episode_summary.csv", [self.episode])
        csv_file(self.arena / "telemetry_ep_1.csv", [dict(bot_x="1")])
        csv_file(self.run / "performance_samples.csv", [dict(ActiveArenaCount="1")])
        log = self.root / "Saved/Logs/DSim_Cpp_12345.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("[EffectiveTrainingConfig] pair=0 algorithm=DSimReinforcementLearningComp "
                       "timeout=65 initial_table= parameters=" +
                       json.dumps(dict(numLanes=5, numSections=100)) + "\n", encoding="utf-8")

    def inspect(self):
        with patch.object(probe, "ROOT", self.root), patch.object(probe, "OUTPUT", self.root / "audit"):
            return probe.inspect(self.args)

    def test_accepts_complete_physical_and_artifact_gate(self):
        result = self.inspect()
        self.assertTrue(result["basic_runtime_probe_passed"], result["problems"])
        self.assertEqual(result["executed_actions"], 2)
        self.assertEqual(result["episodes_by_pair"], {0: 1})
        self.assertAlmostEqual(result["actions_per_wall_second"], 0.4)
        self.assertTrue((self.root / "audit/parallel_runtime_probe_12345.json").exists())

    def test_rejects_bad_seed_and_missing_physical_audit(self):
        self.episode["EpisodeSeed"] = "4001"
        self.audit["pairs"][0]["cover_path"] = False
        self.flush()
        result = self.inspect()
        self.assertFalse(result["basic_runtime_probe_passed"])
        self.assertIn("Scenario seed budget mismatch", result["problems"])
        self.assertIn("Missing/failed physical arena audit", result["problems"])

    def test_rejects_incomplete_manifest_and_invalid_episode(self):
        self.manifest["pair_limit"] = 2
        self.summary["Complete"] = False
        self.episode["TotalReward"] = "nan"
        self.flush()
        result = self.inspect()
        self.assertFalse(result["basic_runtime_probe_passed"])
        self.assertTrue(any("Runtime arguments" in item for item in result["problems"]))
        self.assertTrue(any("incomplete" in item for item in result["problems"]))
        self.assertIn("Nonfinite episode metrics", result["problems"])


if __name__ == "__main__":
    unittest.main()
