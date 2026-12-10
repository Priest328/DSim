"""Regression: PPO must never store an unexecuted Unreal action."""
import unittest

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from valid_ppo import ExecutedActionPPO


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


class ValidPPOTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
