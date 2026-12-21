"""Regression: PPO must never store an unexecuted Unreal action."""
import unittest
import tempfile
from pathlib import Path

import torch

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from valid_ppo import ExecutedActionPPO
from ppo_natural_episodes import FinalEpisodeVecEnv, train


class EarlyEndEnv(gym.Env):
    observation_space = spaces.Box(-1, 1, shape=(1,), dtype=np.float32)
    action_space = spaces.Discrete(3)

    def __init__(self):
        super().__init__()
        self.episode = 0
        self.step_number = 0

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.episode += 1
        self.step_number = 0
        return np.array([0.0], dtype=np.float32), {}

    def step(self, action):
        self.step_number += 1
        if self.episode == 1 and self.step_number == 1:
            return np.array([0.5], dtype=np.float32), 0.5, False, False, {"action_executed": True}
        if self.episode == 1:
            return np.array([0.5], dtype=np.float32), 1.0, True, False, {"action_executed": False}
        return np.array([0.0], dtype=np.float32), 0.0, True, False, {"action_executed": True}


class BoundaryEndEnv(EarlyEndEnv):
    def step(self, action):
        self.step_number += 1
        if self.episode == 1 and self.step_number <= 2:
            return np.array([0.5], dtype=np.float32), 0.5, False, False, {"action_executed": True}
        if self.episode == 1:
            return np.array([0.5], dtype=np.float32), 1.0, True, False, {"action_executed": False}
        return np.array([0.0], dtype=np.float32), 0.0, True, False, {"action_executed": True}


class ZeroActionTerminalEnv(EarlyEndEnv):
    def step(self, action):
        return (np.array([0.0], dtype=np.float32), -1.0, True, False,
                {"action_executed": False})


class ValidPPOTests(unittest.TestCase):
    def test_physical_terminal_probe_cannot_enter_pilot_budget_or_seed(self):
        with self.assertRaisesRegex(ValueError, 'Physical terminal probes'):
            train(9999, 9703, 30, (10, 30), 'RandomMove', physical_terminal_probe='Passive')
        with self.assertRaisesRegex(ValueError, 'Physical terminal probes'):
            train(9999, 13023, 1, (1,), 'RandomMove', physical_terminal_probe='Crash')

    def test_optimizer_updates_and_checkpoint_reloads_deterministically(self):
        model = ExecutedActionPPO("MlpPolicy", EarlyEndEnv(), n_steps=2, batch_size=2,
                                  n_epochs=1, seed=3, device="cpu", verbose=0)
        before = {name: value.detach().clone() for name, value in model.policy.named_parameters()}
        model.learn(total_timesteps=4)
        self.assertEqual(model.num_timesteps, 4)
        self.assertGreater(model._n_updates, 0)
        self.assertTrue(any(not torch.equal(before[name], value)
                            for name, value in model.policy.named_parameters()))
        observation = np.array([0.25], dtype=np.float32)
        action, _ = model.predict(observation, deterministic=True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ppo.zip"
            model.save(path)
            loaded = ExecutedActionPPO.load(path, device="cpu")
            self.assertEqual(loaded.num_timesteps, model.num_timesteps)
            for name, value in model.policy.state_dict().items():
                self.assertTrue(torch.equal(value, loaded.policy.state_dict()[name]))
            self.assertEqual(int(action), int(loaded.predict(observation, deterministic=True)[0]))
            self.assertEqual(loaded._n_updates, model._n_updates)

    def test_unexecuted_action_excluded_and_reward_attributed(self):
        model = ExecutedActionPPO("MlpPolicy", EarlyEndEnv(), n_steps=2, batch_size=2,
                                  n_epochs=1, seed=3, device="cpu", verbose=0)
        model.learn(total_timesteps=2)
        self.assertEqual(model.num_timesteps, 2)
        self.assertEqual(model.rollout_buffer.pos, 2)
        self.assertAlmostEqual(float(model.rollout_buffer.rewards[0, 0]), 1.5)
        self.assertAlmostEqual(float(model.rollout_buffer.rewards[1, 0]), 0.0)
        self.assertTrue(bool(model.rollout_buffer.episode_starts[1, 0]))

    def test_unexecuted_terminal_at_rollout_boundary_fails_explicitly(self):
        model = ExecutedActionPPO("MlpPolicy", BoundaryEndEnv(), n_steps=2, batch_size=2,
                                  n_epochs=1, seed=3, device="cpu", verbose=0)
        with self.assertRaisesRegex(RuntimeError, "Cannot attribute Unreal terminal reward"):
            model.learn(total_timesteps=4)
        self.assertEqual(model.num_timesteps, 2)
        self.assertEqual(model.unexecuted_actions_excluded, 0)

    def test_natural_episode_rollout_attributes_terminal_at_full_boundary(self):
        model = ExecutedActionPPO("MlpPolicy", BoundaryEndEnv(), n_steps=2, batch_size=2,
                                  n_epochs=1, seed=3, device="cpu", verbose=0)
        model.enable_natural_episode_rollouts()
        model.learn_natural_episodes(1)
        self.assertEqual(model.natural_episodes_completed, 1)
        self.assertEqual(model.num_timesteps, 2)
        self.assertEqual(model.rollout_buffer.buffer_size, 2)
        self.assertEqual(model.unexecuted_actions_excluded, 1)
        self.assertAlmostEqual(float(model.rollout_buffer.rewards[1, 0]), 1.5)
        self.assertTrue(model.rollout_buffer.full)
        self.assertGreater(model._n_updates, 0)

    def test_natural_episode_checkpoint_does_not_change_continuation(self):
        def make():
            result = ExecutedActionPPO("MlpPolicy", EarlyEndEnv(), n_steps=4, batch_size=2,
                                       n_epochs=1, seed=11, device="cpu", verbose=0)
            result.enable_natural_episode_rollouts()
            return result
        baseline = make()
        baseline.learn_natural_episodes(1)
        baseline.learn_natural_episodes(3, reset_num_timesteps=False)
        checked = make()
        checked.learn_natural_episodes(1)
        with tempfile.TemporaryDirectory() as directory:
            checked.save(Path(directory) / "boundary.zip")
        checked.learn_natural_episodes(3, reset_num_timesteps=False)
        self.assertEqual(checked.num_timesteps, baseline.num_timesteps)
        self.assertEqual(checked._n_updates, baseline._n_updates)
        for name, value in baseline.policy.state_dict().items():
            self.assertTrue(torch.equal(value, checked.policy.state_dict()[name]))

    def test_terminal_without_executed_action_cannot_invent_transition(self):
        model = ExecutedActionPPO("MlpPolicy", ZeroActionTerminalEnv(), n_steps=2, batch_size=2,
                                  n_epochs=1, seed=3, device="cpu", verbose=0)
        model.enable_natural_episode_rollouts()
        with self.assertRaisesRegex(RuntimeError, "Cannot attribute Unreal terminal reward"):
            model.learn_natural_episodes(1)
        self.assertEqual(model.num_timesteps, 0)

    def test_exact_episode_vec_env_does_not_create_extra_reset(self):
        source = EarlyEndEnv()
        env = FinalEpisodeVecEnv(source, 2)
        model = ExecutedActionPPO("MlpPolicy", env, n_steps=2, batch_size=2,
                                  n_epochs=1, seed=3, device="cpu", verbose=0)
        model.enable_natural_episode_rollouts()
        model.learn_natural_episodes(2)
        self.assertEqual(env.completed_episodes, 2)
        self.assertEqual(source.episode, 2)


if __name__ == "__main__":
    unittest.main()
