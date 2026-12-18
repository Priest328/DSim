import csv
import json
import tempfile
import unittest
from pathlib import Path

from shared_q_contract import checkpoint_table_hash, validate_run, validate_scripted_actions


class SharedQContractTests(unittest.TestCase):
    def test_scripted_control_action_mapping(self):
        validate_scripted_actions([{"Action": "1"}, {"Action": "1"}])
        with self.assertRaisesRegex(ValueError, "another action"):
            validate_scripted_actions([{"Action": "1"}, {"Action": "2"}])
    def test_hash_and_duplicate_state(self):
        self.assertEqual(checkpoint_table_hash({"QEntries": []}),
                         "DA39A3EE5E6B4B0D3255BFEF95601890AFD80709")
        with self.assertRaisesRegex(ValueError, "duplicate Q state"):
            checkpoint_table_hash({"QEntries": [{"State": 1, "Q": [0, 0, 0]}] * 2})

    def test_missing_and_duplicate_transitions_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp)
            (run / "manifest.json").write_text(json.dumps({"run_id": 1, "git_sha": "abc"}))
            (run / "run_summary.json").write_text(json.dumps({
                "RunId": 1, "GitSHA": "abc", "SynchronizedQ": True, "Complete": True,
                "ErrorCount": 0, "CompletedEpisodes": 1, "ExecutedActions": 1,
                "GlobalQUpdates": 1, "PolicyVersion": 1, "ActiveArenaCount": 1}))
            pair = run / "Arena_00"
            pair.mkdir()
            with (pair / "episode_summary.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["RunId", "PairIndex", "EpisodeId", "ExecutedActions"])
                writer.writeheader()
                writer.writerow(dict(RunId=1, PairIndex=0, EpisodeId=1, ExecutedActions=1))
            with self.assertRaisesRegex(ValueError, "lost or applied twice"):
                validate_run(run)
            with (run / "shared_q_transitions.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["PairIndex", "EpisodeId", "StepIndex"])
                writer.writeheader()
                writer.writerow(dict(PairIndex=0, EpisodeId=1, StepIndex=0))
                writer.writerow(dict(PairIndex=0, EpisodeId=1, StepIndex=0))
            with self.assertRaisesRegex(ValueError, "duplicate collected transition"):
                validate_run(run)

    def test_natural_terminal_reward_outside_finalized_action_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp)
            (run / "manifest.json").write_text(json.dumps({"run_id": 2, "git_sha": "abc"}))
            (run / "run_summary.json").write_text(json.dumps({
                "RunId": 2, "GitSHA": "abc", "SynchronizedQ": True, "Complete": True,
                "ErrorCount": 0, "CompletedEpisodes": 1, "ExecutedActions": 1,
                "GlobalQUpdates": 1, "PolicyVersion": 1, "ActiveArenaCount": 1}))
            pair = run / "Arena_00"
            pair.mkdir()
            with (pair / "episode_summary.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["RunId", "PairIndex", "EpisodeId",
                                                          "ExecutedActions", "TotalReward", "FinishReason"])
                writer.writeheader()
                writer.writerow(dict(RunId=2, PairIndex=0, EpisodeId=1, ExecutedActions=1,
                                     TotalReward=1.0, FinishReason="GoalReached"))
            with (run / "shared_q_transitions.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["PairIndex", "EpisodeId", "StepIndex",
                                                          "Reward", "PolicyVersion"])
                writer.writeheader()
                writer.writerow(dict(PairIndex=0, EpisodeId=1, StepIndex=0, Reward=0,
                                     PolicyVersion=0))
            with (run / "shared_q_rewards.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["PairIndex", "EpisodeId",
                                                          "RemainingUnattributedReward"])
                writer.writeheader()
                writer.writerow(dict(PairIndex=0, EpisodeId=1, RemainingUnattributedReward=1))
            with self.assertRaisesRegex(ValueError, "attributable terminal reward"):
                validate_run(run)


if __name__ == "__main__":
    unittest.main()
