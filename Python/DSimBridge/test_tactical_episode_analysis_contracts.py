"""Synthetic artifact checks for the episode-aligned research analysis."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tactical_episode_analysis as analysis
import hybrid_medium_30_report as hybrid_report
import parallel_benchmark_analysis as benchmark_analysis


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def make_run(root, *, run_id=700, seed=9720):
    run = root / "Saved" / "Experiments" / f"Run_{run_id}"
    write_json(run / "run_summary.json", {"Complete": True, "ErrorCount": 0,
                                          "CompletedEpisodes": 1, "ExecutedActions": 1})
    write_json(run / "manifest.json", {"git_status": "", "sha256": {
        "Content\\Maps\\L_TestMap.umap": "MAP-HASH"},
        "fixed_simulation_fps": 60, "fixed_clock_mode": "paced"})
    write_csv(run / "Arena_00" / "episode_summary.csv", [{
        "RunId": run_id, "PairIndex": 0, "EpisodeId": 1, "EpisodeSeed": seed,
        "ExecutedActions": 1, "TotalReward": 1.25, "EpisodeDuration": 2.0,
        "EpisodeWallSeconds": 3.0, "ActionsPerSecond": 0.5,
        "FinishReason": "GoalReached", "TowardGoalCount": 1,
        "TowardCoverCount": 0, "RandomMoveCount": 0,
    }])
    write_csv(run / "step_trace.csv", [{"episode_id": 1, "bot_x": 60, "bot_y": 0}])
    log = root / "Saved" / "Logs" / f"DSim_Cpp_{run_id}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "[AutonomousHornbeamProbe] episode=1 bot_start=X=0 Y=0 goal=X=100 Y=0\n"
        "[TacticalSight] episode=1 arena=0 world=1.0 blocked=1 hit_actor=BP_Cover_C_0\n"
        "[TacticalSight] episode=1 arena=0 world=1.2 blocked=1 hit_actor=BP_Cover_C_0\n"
        "[TacticalSight] episode=1 arena=0 world=1.5 blocked=0 hit_actor=None\n",
        encoding="utf-8")
    return run


class TacticalEpisodeAnalysisContracts(unittest.TestCase):
    def test_artifact_geometry_and_summary_are_source_linked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = make_run(root)
            with patch.object(analysis, "ROOT", root):
                path, summary, manifest, rows = analysis.run_files(700)
                self.assertEqual(path, run)
                self.assertEqual((summary["CompletedEpisodes"], len(rows)), (1, 1))
                self.assertEqual(manifest["fixed_clock_mode"], "paced")
                starts, cover = analysis.episode_geometry(700)
                self.assertEqual(starts[1], (0.0, 0.0, 100.0, 0.0))
                self.assertAlmostEqual(cover[1], 0.5)
                episodes = analysis.episode_metrics(700, [9720], {"map_sha256": "MAP-HASH"})
                self.assertEqual(episodes[0]["GoalProgressCm"], 60.0)
                self.assertAlmostEqual(episodes[0]["SampledCoverBlockedSeconds"], 0.5)
                aggregate = analysis.summarize(episodes, Policy="control")
                self.assertEqual((aggregate["GoalReached"], aggregate["GoalRate"]), (1, 1.0))
                self.assertEqual(aggregate["TowardGoalCount"], 1)

    def test_run_rejects_duplicate_identity_and_action_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = make_run(root)
            path = run / "Arena_00" / "episode_summary.csv"
            rows = analysis.read_csv(path)
            rows.append(dict(rows[0]))
            write_csv(path, rows)
            summary_path = run / "run_summary.json"
            write_json(summary_path, {"Complete": True, "ErrorCount": 0,
                                      "CompletedEpisodes": 2, "ExecutedActions": 2})
            with patch.object(analysis, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "duplicate or mixed episode identity"):
                    analysis.run_files(700)
                write_csv(path, rows[:1])
                write_json(summary_path, {"Complete": True, "ErrorCount": 0,
                                          "CompletedEpisodes": 1, "ExecutedActions": 2})
                with self.assertRaisesRegex(ValueError, "executed-action mismatch"):
                    analysis.run_files(700)

    def test_episode_metrics_rejects_provenance_seed_and_missing_trace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = make_run(root)
            study = {"map_sha256": "MAP-HASH"}
            with patch.object(analysis, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "unexpected episode seeds"):
                    analysis.episode_metrics(700, [9721], study)
                manifest_path = run / "manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["fixed_clock_mode"] = "uncapped"
                write_json(manifest_path, manifest)
                with self.assertRaisesRegex(ValueError, "wrong clock"):
                    analysis.episode_metrics(700, [9720], study)
                manifest["fixed_clock_mode"] = "paced"
                write_json(manifest_path, manifest)
                (run / "step_trace.csv").unlink()
                with self.assertRaisesRegex(ValueError, "missing step trace"):
                    analysis.episode_metrics(700, [9720], study)

    def test_write_csv_rejects_empty_derived_table(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.csv"
            with self.assertRaisesRegex(ValueError, "No rows"):
                analysis.write_csv(path, [])
            self.assertFalse(path.exists())
            analysis.write_csv(path, [{"name": "x", "count": 2}])
            self.assertEqual(analysis.read_csv(path), [{"name": "x", "count": "2"}])

    def test_hybrid_observation_samples_are_counted_by_arena_episode(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            self.assertEqual(hybrid_report.sampled_episode_observations(run), {})
            base = [0.0] * 13
            base[0], base[1] = 0.1, 0.0
            protected = list(base)
            protected[0], protected[12] = 0.05, 1.0
            write_csv(run / "transition_trace.csv", [
                {"pair_index": 0, "episode_id": 1, "observation": "|".join(map(str, base)), "cover_reached": 0},
                {"pair_index": 0, "episode_id": 1, "observation": "|".join(map(str, protected)), "cover_reached": 1},
                {"pair_index": 1, "episode_id": 1, "observation": "|".join(map(str, base)), "cover_reached": 0},
            ])
            result = hybrid_report.sampled_episode_observations(run)
            self.assertEqual(result[(0, 1)]["protected_samples"], 1)
            self.assertEqual(result[(0, 1)]["cover_reached_samples"], 1)
            self.assertEqual(result[(0, 1)]["initial_goal_distance_cm"], 1000.0)
            self.assertEqual(result[(0, 1)]["last_goal_distance_cm"], 500.0)
            self.assertEqual(result[(1, 1)]["protected_samples"], 0)
            write_csv(run / "transition_trace.csv", [
                {"pair_index": 0, "episode_id": 1, "observation": "0|1", "cover_reached": 0},
            ])
            with self.assertRaisesRegex(ValueError, "Observation V2 mismatch"):
                hybrid_report.sampled_episode_observations(run)

    def test_parallel_benchmark_rejects_incomplete_or_duplicate_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / "Run_760"
            write_json(run / "manifest.json", {"pair_limit": 1, "git_sha": "source"})
            write_json(run / "run_summary.json", {"Complete": False, "ErrorCount": 0,
                                                   "CompletedEpisodes": 1, "ExecutedActions": 1, "GitSHA": "source"})
            write_csv(run / "Arena_00" / "episode_summary.csv", [{
                "RunId": 760, "PairIndex": 0, "EpisodeId": 1, "EpisodeSeed": 7,
                "ExecutedActions": 1,
            }])
            write_json(run / "Arena_00" / "training_ep_1.json", {"allStates": [1]})
            write_csv(run / "Arena_00" / "telemetry_ep_1.csv", [{"step": 0}])
            with patch.object(benchmark_analysis, "RUNS", root):
                with self.assertRaisesRegex(ValueError, "Incomplete/error run"):
                    benchmark_analysis.load_run(760)
                summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
                summary["Complete"] = True
                write_json(run / "run_summary.json", summary)
                (run / "Arena_00" / "training_ep_1.json").unlink()
                with self.assertRaisesRegex(ValueError, "Q count differs"):
                    benchmark_analysis.load_run(760)


if __name__ == "__main__":
    unittest.main()
