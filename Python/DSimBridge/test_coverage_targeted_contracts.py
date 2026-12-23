"""Focused behavior checks for paths missed by the fixed unittest coverage command.

All artifacts are temporary. No UE process, training runner, or historical Run is started.
"""

import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from gymnasium import spaces

import thesis_overnight_controller as controller
from gym_env import DSimBridgeError, DSimGymEnv, FEATURES, GYM_TO_DSIM_ACTION
from shared_q_contract import checkpoint_table_hash


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def make_training_artifacts(root):
    run = root / "Run_1"
    run.mkdir()
    empty_hash = checkpoint_table_hash({"QEntries": []})
    write_json(run / "manifest.json", {"run_id": 1, "git_sha": "test-source", "scenario_seed": 7,
                                       "shared_q_state_version": 1})
    write_json(run / "run_summary.json", {
        "RunId": 1, "GitSHA": "test-source", "SynchronizedQ": True, "Complete": True,
        "ErrorCount": 0, "CompletedEpisodes": 1, "ExecutedActions": 1,
        "GlobalQUpdates": 1, "PolicyVersion": 1, "ActiveArenaCount": 1,
        "InitialQHashSHA1": empty_hash, "FinalQHashSHA1": empty_hash,
    })
    write_csv(run / "Arena_00" / "episode_summary.csv",
              ["RunId", "PairIndex", "EpisodeId", "ExecutedActions", "TotalReward", "FinishReason"],
              [{"RunId": 1, "PairIndex": 0, "EpisodeId": 1, "ExecutedActions": 1,
                "TotalReward": 1.25, "FinishReason": "GoalReached"}])
    write_csv(run / "shared_q_transitions.csv",
              ["PairIndex", "EpisodeId", "StepIndex", "Reward", "PolicyVersion", "Action"],
              [{"PairIndex": 0, "EpisodeId": 1, "StepIndex": 0, "Reward": 1.25,
                "PolicyVersion": 1, "Action": 1}])
    write_csv(run / "shared_q_rewards.csv",
              ["PairIndex", "EpisodeId", "RemainingUnattributedReward"],
              [{"PairIndex": 0, "EpisodeId": 1, "RemainingUnattributedReward": 0}])
    stages = ("ActionRequested", "ActionAccepted", "ActionExecuting",
              "AwaitingOutcome", "Finalized", "Committed")
    write_csv(run / "shared_q_action_lifecycle.csv",
              ["PairIndex", "EpisodeId", "StepIndex", "Stage"],
              [{"PairIndex": 0, "EpisodeId": 1, "StepIndex": 0, "Stage": stage} for stage in stages])
    write_json(run / "shared_q_policy_v0000.json",
               {"QEntries": [], "QHashSHA1": empty_hash, "PolicyVersion": 0})
    final = run / "shared_q_policy_v0001.json"
    write_json(final, {"QEntries": [], "QHashSHA1": empty_hash, "AppliedTransitions": 1,
                       "PolicyVersion": 1, "Collectors": [{"PairIndex": 0, "PolicyVersion": 1,
                                                            "CommittedUpdates": 1, "AcceptedActions": 1}]})
    write_json(run / "checkpoint_episodes.json",
               {"snapshots": [{"completed_episodes": 1, "checkpoint": final.name,
                               "checkpoint_sha256": controller.digest(final)}]})
    return run


def make_fake_gym(final_total=1.25):
    env = object.__new__(DSimGymEnv)
    env.action_space = spaces.Discrete(3)
    env.observation_space = spaces.Box(low=-np.inf, high=np.inf, shape=(7,), dtype=np.float32)
    env.features = FEATURES
    env.observation_version = 1
    env.natural_timeout_terminal = True
    env.reward_schema_version = 2
    env.terminal_rewards = {"goal_reached": 1.0}
    env._run_id, env._pair_index, env._episode_id = 4, 0, 1
    env._episode_reward, env._episode_steps = 0.0, 0
    env._done = False
    observation = [0.0] * 6 + [1.0]
    env._request = {"run_id": 4, "pair_index": 0, "episode_id": 1,
                    "step_index": 0, "observation": observation}
    transition = {"type": "transition", "step_index": 0, "action": {"value": 1},
                  "observation": observation, "next_observation": observation,
                  "reward": 0.25, "terminated": True, "truncated": False, "aborted": False}
    terminal = {"type": "episode_end", "finish_reason": "GoalReached",
                "unassigned_reward": 1.0, "total_reward": final_total, "aborted": False}
    env._send = Mock()
    env._wait = Mock(side_effect=[transition, terminal])
    return env


class FrozenCoverageContractTests(unittest.TestCase):
    def test_protocol_accepts_matching_hashes_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            maps = root / "Content/Maps/L_TestMap.umap"
            single = root / "Python/DSimBridge/configs/tactical_medium_v2.json"
            hybrid = root / "Python/DSimBridge/configs/tactical_medium_hybrid_v1.json"
            for path, data in ((maps, b"map"), (single, b"single"), (hybrid, b"hybrid")):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            config = root / "protocol.json"
            write_json(config, {"map_sha256": controller.digest(maps),
                                "single_arena_scenario_sha256": controller.digest(single),
                                "hybrid_scenario_sha256": controller.digest(hybrid)})
            with patch.object(controller, "ROOT", root), patch.object(controller, "CONFIG", config):
                self.assertEqual(controller.protocol()["map_sha256"], controller.digest(maps))
                maps.write_bytes(b"changed map")
                with self.assertRaisesRegex(RuntimeError, "Frozen map hash changed"):
                    controller.protocol()
                maps.write_bytes(b"map")
                single.write_bytes(b"changed scenario")
                with self.assertRaisesRegex(RuntimeError, "Frozen scenario hash changed"):
                    controller.protocol()

    def test_resume_rejects_changed_source_dirty_tree_and_expired_cutoff(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "original.json"
            config.write_text("{}", encoding="utf-8")
            resume = root / "resume.json"
            settings = {"original_protocol_sha256": controller.digest(config),
                        "original_training_source_sha": "f1dc3bd1045f879749b8c40b71ba2679d048b8f1",
                        "new_run_cutoff_local": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
                        "held_out_episode_seeds": [19900, 29900]}
            write_json(resume, settings)
            with patch.object(controller, "CONFIG", config), patch.object(controller, "RESUME_CONFIG", resume):
                with patch.object(controller.subprocess, "check_output", return_value=""):
                    self.assertEqual(controller.resume_protocol()["held_out_episode_seeds"], [19900, 29900])
                with patch.object(controller.subprocess, "check_output", return_value="Source/DSim/Changed.cpp\n"):
                    with self.assertRaisesRegex(RuntimeError, "Simulator/source changed"):
                        controller.resume_protocol()
                with patch.object(controller.subprocess, "check_output", side_effect=["", "?? unrelated.txt\n"]):
                    with self.assertRaisesRegex(RuntimeError, "clean working tree"):
                        controller.resume_protocol()
                settings["new_run_cutoff_local"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
                write_json(resume, settings)
                with patch.object(controller.subprocess, "check_output", return_value=""):
                    with self.assertRaisesRegex(RuntimeError, "cutoff"):
                        controller.resume_protocol()

    def test_declared_training_commands_remain_paced_and_episode_bounded(self):
        config = controller.protocol()
        jobs = [config["smoke"], *config["primary_queue"]]
        self.assertEqual(len(jobs), len({job["run_id"] for job in jobs}))
        for job in jobs:
            command = controller.job_command(job, config)
            self.assertNotIn("--uncapped", command)
            self.assertEqual(command[command.index("--run-id") + 1], str(job["run_id"]))
            if job["kind"] == "ppo_single":
                self.assertIn("--active-timer-clock", command)
                self.assertEqual(command[command.index("--episodes") + 1], "300")
            else:
                self.assertIn("--fixed-clock-mode", command)
                self.assertIn("--thesis-overnight-300", command)
                if job["kind"].startswith("hybrid_"):
                    self.assertEqual(command[command.index("--total-episodes") + 1], "300")
                    self.assertEqual(command[command.index("--episodes") + 1], "75")
                else:
                    self.assertEqual(command[command.index("--episodes") + 1],
                                     str(job.get("natural_episodes", 300)))

    def test_atomic_status_replaces_complete_json_without_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "batch_status.json"
            controller.atomic(path, {"state": "QUEUED", "run_id": 1})
            controller.atomic(path, {"state": "COMPLETE", "run_id": 1})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["state"], "COMPLETE")
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_complete_run_validates_and_rejects_checkpoint_hash_or_seed_change(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = make_training_artifacts(root)
            job = {"run_id": 1, "kind": "q_v1_single", "training_seed": 7, "natural_episodes": 1}
            config = {"q_checkpoint_minimum_completed_episodes": [0, 1]}
            with patch.object(controller, "EXPERIMENTS", root):
                result = controller.validate(job, config)
                self.assertEqual((result["episodes"], result["actions"], result["updates"]), (1, 1, 1))
                checkpoint = run / "shared_q_policy_v0001.json"
                original = checkpoint.read_bytes()
                checkpoint.write_bytes(original + b"\n")
                with self.assertRaisesRegex(RuntimeError, "checkpoint hash changed"):
                    controller.validate(job, config)
                checkpoint.write_bytes(original)
                manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
                manifest["scenario_seed"] = 8
                write_json(run / "manifest.json", manifest)
                with self.assertRaisesRegex(RuntimeError, "seed"):
                    controller.validate(job, config)

    def test_natural_terminal_reward_must_be_committed_exactly_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = make_training_artifacts(root)
            transition = run / "shared_q_transitions.csv"
            write_csv(transition, ["PairIndex", "EpisodeId", "StepIndex", "Reward", "PolicyVersion", "Action"],
                      [{"PairIndex": 0, "EpisodeId": 1, "StepIndex": 0, "Reward": 0.25,
                        "PolicyVersion": 1, "Action": 1}])
            write_csv(run / "shared_q_rewards.csv",
                      ["PairIndex", "EpisodeId", "RemainingUnattributedReward"],
                      [{"PairIndex": 0, "EpisodeId": 1, "RemainingUnattributedReward": 1.0}])
            with patch.object(controller, "EXPERIMENTS", root):
                with self.assertRaisesRegex(ValueError, "attributable terminal reward"):
                    controller.validate({"run_id": 1, "kind": "q_v1_single", "training_seed": 7,
                                         "natural_episodes": 1}, {"q_checkpoint_minimum_completed_episodes": [0, 1]})

    def test_existing_run_id_cannot_start_another_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Run_1").mkdir()
            with patch.object(controller, "EXPERIMENTS", root), patch.object(controller.subprocess, "Popen") as popen:
                with self.assertRaisesRegex(RuntimeError, "RunId already exists"):
                    controller.run_job({"run_id": 1, "kind": "q_v1_single", "training_seed": 7}, {})
                popen.assert_not_called()

    def test_frozen_ppo_evaluation_rejects_optimizer_update_and_checkpoint_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / "ppo_ep300.zip"
            checkpoint.write_bytes(b"model checkpoint")
            before = controller.digest(checkpoint)
            run = root / "Run_2"
            write_json(run / "evaluation.json", {"complete": True,
                      "episodes": [{"episode_seed": 9, "reason": "GoalReached"}],
                      "optimizer_steps_before": 12, "optimizer_steps_after": 12,
                      "checkpoint_sha256_before": before, "checkpoint_sha256_after": before})
            with patch.object(controller, "EXPERIMENTS", root):
                self.assertEqual(controller.validate_evaluation(2, 9, checkpoint, before, "ppo_single")["reason"], "GoalReached")
                data = json.loads((run / "evaluation.json").read_text(encoding="utf-8"))
                data["optimizer_steps_after"] = 13
                write_json(run / "evaluation.json", data)
                with self.assertRaisesRegex(RuntimeError, "PPO frozen evaluation contract failed"):
                    controller.validate_evaluation(2, 9, checkpoint, before, "ppo_single")
                checkpoint.write_bytes(b"changed checkpoint")
                with self.assertRaisesRegex(RuntimeError, "changed source checkpoint"):
                    controller.validate_evaluation(2, 9, checkpoint, before, "ppo_single")

    def test_frozen_q_evaluation_requires_seed_and_zero_updates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / "trained_policy.json"
            checkpoint.write_text("{}", encoding="utf-8")
            before = controller.digest(checkpoint)
            run = root / "Run_3"
            write_json(run / "manifest.json", {"run_id": 3, "git_sha": "test-source",
                                                "shared_q_evaluation_checkpoint_sha256": before})
            summary = {"RunId": 3, "GitSHA": "test-source", "SynchronizedQ": True,
                       "SynchronizedQEvaluationOnly": True, "Complete": True, "ErrorCount": 0,
                       "CompletedEpisodes": 1, "ExecutedActions": 1, "GlobalQUpdates": 0,
                       "PolicyVersion": 0, "ActiveArenaCount": 1}
            write_json(run / "run_summary.json", summary)
            write_csv(run / "Arena_00" / "episode_summary.csv",
                      ["RunId", "PairIndex", "EpisodeId", "ExecutedActions", "EpisodeSeed"],
                      [{"RunId": 3, "PairIndex": 0, "EpisodeId": 1, "ExecutedActions": 1,
                        "EpisodeSeed": 9}])
            with patch.object(controller, "EXPERIMENTS", root):
                self.assertEqual(controller.validate_evaluation(3, 9, checkpoint, before,
                                                                 "q_v1_single")["EpisodeSeed"], "9")
                with self.assertRaisesRegex(RuntimeError, "Q frozen evaluation contract failed"):
                    controller.validate_evaluation(3, 10, checkpoint, before, "q_v1_single")
                summary["GlobalQUpdates"] = 1
                write_json(run / "run_summary.json", summary)
                with self.assertRaisesRegex(ValueError, "frozen evaluation updated Q"):
                    controller.validate_evaluation(3, 9, checkpoint, before, "q_v1_single")

    def test_resume_queue_skips_verified_existing_ids_without_spawning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Run_1").mkdir()
            (root / "Run_2").mkdir()
            (root / "Run_3").mkdir()
            saved = root / "controller"
            saved.mkdir()
            checkpoint = root / "policy.json"
            checkpoint.write_text("{}", encoding="utf-8")
            config = {"smoke": {"run_id": 1, "kind": "q_v1_single", "training_seed": 1},
                      "primary_queue": [{"run_id": 2, "kind": "q_v1_single", "training_seed": 2}],
                      "development_evaluation_episode_seeds": [9], "evaluation_first_run_id": 3}
            resume = {"new_run_cutoff_local": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
                      "original_training_source_sha": "f1dc3bd1045f879749b8c40b71ba2679d048b8f1"}
            def validate(job, _):
                return {"episodes": 2 if job["run_id"] == 1 else 1,
                        "actions": 1, "updates": 1, "contract": {"pass": True}}
            with patch.object(controller, "EXPERIMENTS", root), patch.object(controller, "SAVED", saved), \
                 patch.object(controller, "STATUS", saved / "batch_status.json"), \
                 patch.object(controller, "LOCK", saved / "controller.lock"), \
                 patch.object(controller, "STOP", saved / "stop.request"), \
                 patch.object(controller, "protocol", return_value=config), \
                 patch.object(controller, "resume_protocol", return_value=resume), \
                 patch.object(controller, "resources", return_value={}), \
                 patch.object(controller, "assert_idle"), \
                 patch.object(controller, "validate", side_effect=validate), \
                 patch.object(controller, "evaluation_command", return_value=([], checkpoint)), \
                 patch.object(controller, "validate_evaluation", return_value={"EpisodeSeed": "9"}) as frozen, \
                 patch.object(controller, "run_job") as run_job, \
                 patch.object(controller, "report"), \
                 patch.object(controller.subprocess, "check_output", return_value="test-head"), \
                 patch.object(controller.sys, "argv", ["controller", "resume"]):
                controller.main()
            run_job.assert_not_called()
            frozen.assert_called_once()
            status = json.loads((saved / "batch_status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["state"], "QUEUE_COMPLETE")
            self.assertTrue(status["completed_runs"][0]["resumed_skip"])
            self.assertFalse((saved / "controller.lock").exists())

    def test_gym_terminal_reward_is_finalized_once_after_executed_action(self):
        env = make_fake_gym()
        _, reward, terminated, truncated, info = env.step(0)
        self.assertEqual((reward, terminated, truncated), (1.25, True, False))
        self.assertEqual(info["unassigned_reward"], 1.0)
        self.assertEqual(info["episode_length"], 1)
        self.assertTrue(info["action_executed"])
        self.assertEqual(env._episode_reward, 1.25)
        self.assertEqual(env._wait.call_count, 2)
        self.assertEqual(env._send.call_args.args[0]["action"]["value"], GYM_TO_DSIM_ACTION[0])
        with self.assertRaisesRegex(DSimBridgeError, "reset"):
            env.step(0)
        self.assertEqual(env._send.call_count, 1)

    def test_gym_rejects_terminal_total_mismatch(self):
        env = make_fake_gym(final_total=1.5)
        with self.assertRaisesRegex(DSimBridgeError, "do not reconcile"):
            env.step(0)


if __name__ == "__main__":
    unittest.main()
