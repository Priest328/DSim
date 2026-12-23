"""Read-only research-analysis contracts on tiny, controlled input artifacts."""

import csv
import json
import math
import tempfile
import unittest
from pathlib import Path

import analyze_four_tabular_400_30_study as tabular_analysis
import hybrid_medium_acceleration_report as acceleration_report


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def position(pair, episode, step, bot_x=0, drone_x=0, state="Patrol", action=1):
    return {"pair_index": pair, "episode_id": episode, "world_step": step,
            "bot_x": bot_x, "bot_y": 0, "bot_z": 0,
            "drone_x": drone_x, "drone_y": 0, "drone_z": 0,
            "drone_states": state, "bt_node": "MoveTo", "current_action": action}


class ResearchAnalysisContracts(unittest.TestCase):
    def test_physical_comparison_preserves_identity_and_first_divergence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            left, right = root / "paced", root / "uncapped"
            left.mkdir()
            right.mkdir()
            write_rows(left / "step_trace.csv", [position(0, 1, 1), position(0, 1, 2)])
            write_rows(right / "step_trace.csv", [position(0, 1, 1),
                                                   position(0, 1, 2, bot_x=3, drone_x=1,
                                                            state="Attack")])
            comparison = acceleration_report.physical_comparison(left, right)
            self.assertTrue(comparison["aligned"])
            self.assertEqual(comparison["aligned_pair_steps"], 2)
            self.assertEqual(comparison["max_bot_cm"], 3.0)
            self.assertEqual(comparison["max_drone_cm"], 1.0)
            self.assertEqual(comparison["ai_step_mismatches"], 1)
            self.assertEqual(comparison["first_over_2cm"], {
                "pair": 0, "episode": 1, "world_step": 2,
                "actor": "bot", "deviation_cm": 3.0})
            write_rows(right / "step_trace.csv", [position(0, 2, 1)])
            self.assertEqual(acceleration_report.physical_comparison(left, right),
                             {"aligned": False})

    def test_five_repeat_interval_uses_sample_uncertainty(self):
        self.assertEqual(acceleration_report.ci95([10, 10, 10, 10, 10]), 0.0)
        values = [1, 2, 3, 4, 5]
        self.assertAlmostEqual(acceleration_report.ci95(values),
                               2.776445 * math.sqrt(2.5) / math.sqrt(5))

    def test_double_q_checkpoint_combines_tables_by_state_and_action(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            path.write_text(json.dumps({
                "qTableA": [{"key": {"packedKey": 7}, "actions": [
                    {"botAction": "TowardGoal", "qValue": 0.4},
                    {"botAction": "TowardCover", "qValue": 0.2}]}],
                "qTableB": [{"key": {"packedKey": 7}, "actions": [
                    {"botAction": "TowardGoal", "qValue": 0.3}]},
                    {"key": {"packedKey": 8}, "actions": [
                        {"botAction": "RandomMove", "qValue": -0.5}]}],
            }), encoding="utf-8")
            table = tabular_analysis.checkpoint_table(path)
            self.assertAlmostEqual(table[7]["TowardGoal"], 0.7)
            self.assertAlmostEqual(table[7]["TowardCover"], 0.2)
            self.assertEqual(table[7]["RandomMove"], 0)
            self.assertEqual(table[8]["RandomMove"], -0.5)
            self.assertEqual(table[8]["TowardGoal"], 0)

    def test_state_key_exposes_v1_cover_alias_and_rounding_boundary(self):
        values = [0.005, -0.005] + [0.0] * 11
        values[10] = 1.0
        values[12] = 0.0
        exposed = "|".join(map(str, values))
        values[12] = 1.0
        protected = "|".join(map(str, values))
        exposed_key, exposed_protection, available = tabular_analysis.state_key(exposed)
        protected_key, protected_protection, _ = tabular_analysis.state_key(protected)
        self.assertEqual(exposed_key, protected_key)
        self.assertEqual((exposed_protection, protected_protection, available), (0, 1, 1))
        self.assertEqual((exposed_key >> 16) - 16384, 1)
        self.assertEqual(((exposed_key >> 1) & 32767) - 16384, -1)


if __name__ == "__main__":
    unittest.main()
