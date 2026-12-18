import csv
import tempfile
import unittest
from pathlib import Path

from fixed_step_compare import compare


class FixedStepCompareTests(unittest.TestCase):
    def test_alignment_is_episode_local_and_detects_first_divergence(self):
        header = ["world_step", "pair_index", "episode_id", "delta_seconds", "bot_x", "bot_y", "bot_z",
                  "drone_x", "drone_y", "drone_z", "bot_vx", "bot_vy", "bot_vz",
                  "drone_vx", "drone_vy", "drone_vz", "bot_movement_mode",
                  "drone_pitch", "drone_yaw", "drone_roll",
                  "drone_states", "bt_node", "current_action"]
        rows = [dict.fromkeys(header, "0") for _ in range(2)]
        for row in rows:
            row["delta_seconds"] = "0.016666667"
        rows[0].update(world_step="10", episode_id="1", bot_x="0")
        rows[1].update(world_step="11", episode_id="1", bot_x="1")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, shift, changed in (("a", 0, False), ("b", 50, True)):
                folder = root / name
                folder.mkdir()
                with (folder / "step_trace.csv").open("w", newline="") as output:
                    writer = csv.DictWriter(output, fieldnames=header)
                    writer.writeheader()
                    for row in rows:
                        copy = {**row, "world_step": str(int(row["world_step"]) + shift)}
                        if changed and row is rows[1]:
                            copy["bot_x"] = "2"
                        writer.writerow(copy)
                with (folder / "transition_trace.csv").open("w", newline="") as output:
                    writer = csv.DictWriter(output, fieldnames=["pair_index", "episode_id", "step_index",
                                                               "action", "reward", "observation", "terminated", "truncated"])
                    writer.writeheader()
                    writer.writerow(dict(pair_index=0, episode_id=1, step_index=1,
                                         action=1, reward=0, observation="0|1", terminated=0, truncated=0))
            result = compare(root / "a", root / "b")
            self.assertEqual(result["aligned_steps"], 2)
            self.assertEqual(result["first_divergence"]["episode_local_step"], (0, 1, 1))
            self.assertEqual(result["deviations"]["bot_position_cm"]["max"], 1)
            self.assertTrue(result["transition_order_agreement"])
            self.assertEqual(result["terminal_flag_agreement"], 1)
            self.assertEqual(result["observation_shape_agreement"], 1)
            self.assertTrue(result["all_transition_values_finite"])


if __name__ == "__main__":
    unittest.main()
