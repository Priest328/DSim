"""Regression checks for trace comparison and artifact persistence on tiny fixtures."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from final_experiment_control import atomic_json, digest
from final_experiment_control import ROOT
from hybrid_medium_acceleration import first_difference
from hybrid_medium_acceleration import validate as validate_acceleration
from hybrid_medium_30_pilot import validated as validate_pilot
from hybrid_medium_30_report import sampled_episode_observations


def write_rows(path, records):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)


class FinalAnalysisBoundaries(unittest.TestCase):
    def test_trace_comparison_reports_first_semantic_difference(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = Path(directory) / "paced.csv", Path(directory) / "uncapped.csv"
            rows = [dict(PairIndex="0", EpisodeId="1", StepIndex=str(i), State="s",
                         Action="1", Reward="0.0") for i in (1, 2)]
            write_rows(a, rows)
            write_rows(b, list(reversed(rows)))
            keys = ("PairIndex", "EpisodeId", "StepIndex")
            self.assertIsNone(first_difference(a, b, ("State", "Action", "Reward"), keys))
            changed = [dict(row) for row in rows]
            changed[1]["Action"] = "2"
            write_rows(b, changed)
            result = first_difference(a, b, ("State", "Action", "Reward"), keys)
            self.assertEqual((result["key"], result["field"], result["paced"], result["uncapped"]),
                             (("0", "1", "2"), "Action", "1", "2"))
            write_rows(b, changed[:1])
            self.assertEqual(first_difference(a, b, ("State",), keys)["field"], "missing_row")

    def test_atomic_manifest_write_preserves_previous_on_serialization_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "manifest.json"
            atomic_json(path, {"complete": True, "episodes": 2})
            original_hash = digest(path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["episodes"], 2)
            with self.assertRaises(TypeError):
                atomic_json(path, {"invalid": {1, 2}})
            self.assertEqual(digest(path), original_hash)

    def test_decision_sampled_cover_is_not_continuous_time(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            values = [0.0] * 13
            values[0] = 0.3
            rows = [dict(pair_index="0", episode_id="1", observation="|".join(map(str, values)),
                         cover_reached="0")]
            values[0] = 0.2
            values[12] = 1.0
            rows.append(dict(pair_index="0", episode_id="1", observation="|".join(map(str, values)),
                             cover_reached="1"))
            write_rows(run / "transition_trace.csv", rows)
            result = sampled_episode_observations(run)[(0, 1)]
            self.assertEqual((result["decision_samples"], result["protected_samples"],
                              result["cover_reached_samples"]), (2, 1, 1))
            self.assertAlmostEqual(result["initial_goal_distance_cm"] -
                                   result["last_goal_distance_cm"], 1000)
            rows[1]["observation"] = "1|2"
            write_rows(run / "transition_trace.csv", rows)
            with self.assertRaisesRegex(ValueError, "Observation V2 mismatch"):
                sampled_episode_observations(run)

    @unittest.skipUnless((ROOT / "Saved/Experiments/Run_9700/manifest.json").exists(),
                         "Retained UE runtime artifact unavailable")
    def test_retained_acceleration_run_reconciles_real_q_transitions(self):
        job = dict(run_id=9700, version=1, arenas=1, seed=11710,
                   mode="paced", episodes=2)
        result = validate_acceleration(job)
        self.assertTrue(result["pass"])
        self.assertEqual(result["episodes"], 2)
        self.assertEqual(result["actions"], result["collected_transitions"])

    @unittest.skipUnless((ROOT / "Saved/Experiments/Run_9400/manifest.json").exists(),
                         "Retained UE runtime artifact unavailable")
    def test_retained_pilot_checks_natural_budgets_and_reward_accounting(self):
        job = dict(run_id=9400, version=1, arenas=1, seed=11600, budgets=[30])
        result = validate_pilot(job)
        self.assertTrue(result["pass"])
        self.assertEqual(result["episodes"], 30)


if __name__ == "__main__":
    unittest.main()
