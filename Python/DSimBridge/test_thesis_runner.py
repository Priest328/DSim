"""Validate command construction without launching training or Unreal."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import thesis_experiments as runner


class ThesisRunnerTests(unittest.TestCase):
    def invoke(self, arguments, mutate=None, existing=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = json.loads(runner.DEFAULT_CONFIG.read_text(encoding="utf-8"))
            config["status"] = "frozen"
            if mutate:
                mutate(config)
            path = root / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            if existing:
                (root / "Run_999").mkdir()
            with patch.object(runner, "OUT", root), patch.object(runner.sys, "argv",
                    ["runner", *arguments, "--run-id", "999", "--config", str(path)]), \
                    patch.object(runner.subprocess, "run") as execute:
                execute.return_value.returncode = 0
                runner.main()
                return execute.call_args_list

    def test_double_q_uses_verified_pair_and_independent_rng(self):
        command = self.invoke(["train", "--algorithm", "double_q"])[-1].args[0]
        self.assertIn("--double-q", command)
        self.assertEqual(command[command.index("--only-pair") + 1], "0")
        self.assertIn("--seeded-training-rng", command)
        self.assertIn("--parallel-seed-interleave", command)
        self.assertIn("--exact-episode-limit", command)

    def test_ppo_train_does_not_evaluate(self):
        command = self.invoke(["train", "--algorithm", "ppo"])[-1].args[0]
        self.assertIn("--train-only", command)
        self.assertNotIn("--eval-run", command)
        self.assertEqual(command[command.index("--checkpoint-every") + 1], "2048")

    def test_wrong_timeout_rejected(self):
        with self.assertRaises(SystemExit):
            self.invoke(["preflight", "--algorithm", "td_q"],
                        lambda c: c.update(episode_timeout_seconds=30))

    def test_v2_all_algorithms_use_pair_zero_with_mapped_config(self):
        for index, algorithm in enumerate(runner.PAIR):
            calls = self.invoke(["train", "--algorithm", algorithm], lambda c: c.update(
                config_version="thesis_final_v2",
                algorithm_pair_indices={key: 0 for key in (*runner.PAIR, "ppo")}))
            command = calls[-1].args[0]
            self.assertEqual(command[command.index("--only-pair") + 1], "0")
            self.assertEqual(command[command.index("--algorithm-source") + 1], str(index))

    def test_existing_run_rejected(self):
        with self.assertRaises(SystemExit):
            self.invoke(["preflight", "--algorithm", "sarsa"], existing=True)

    def test_final_matrix_budget_and_run_isolation(self):
        from thesis_training_batch import matrix
        runs = matrix()
        self.assertEqual(len({r['run_id'] for r in runs}), 14)
        self.assertEqual(sum(r['episodes'] for r in runs), 3600)
        self.assertEqual(sum(r['steps'] for r in runs), 20480)
        self.assertFalse({r['run_id'] for r in runs} & set(range(930, 935)))
        for algorithm in runner.PAIR:
            self.assertEqual([r['seed'] for r in runs if r['algorithm'] == algorithm],
                             [6100, 16100, 26100])


if __name__ == "__main__":
    unittest.main()
