"""PPO rollout collector that excludes Unreal actions that never executed."""
from __future__ import annotations

import numpy as np
import torch as th
from gymnasium import spaces
from stable_baselines3 import PPO
from stable_baselines3.common.utils import obs_as_tensor


class ExecutedActionPPO(PPO):
    unexecuted_actions_excluded = 0

    def collect_rollouts(self, env, callback, rollout_buffer, n_rollout_steps):
        assert self._last_obs is not None
        if env.num_envs != 1:
            raise ValueError("ExecutedActionPPO currently supports one Unreal arena")
        self.policy.set_training_mode(False)
        rollout_buffer.reset()
        n_steps = 0
        valid_steps_in_episode = 0
        if self.use_sde:
            self.policy.reset_noise(env.num_envs)
        callback.on_rollout_start()
        while n_steps < n_rollout_steps:
            if self.use_sde and self.sde_sample_freq > 0 and n_steps % self.sde_sample_freq == 0:
                self.policy.reset_noise(env.num_envs)
            with th.no_grad():
                actions, values, log_probs = self.policy(obs_as_tensor(self._last_obs, self.device))
            actions = actions.cpu().numpy()
            clipped_actions = actions
            if isinstance(self.action_space, spaces.Box):
                if self.policy.squash_output:
                    clipped_actions = self.policy.unscale_action(clipped_actions)
                else:
                    clipped_actions = np.clip(actions, self.action_space.low, self.action_space.high)
            new_obs, rewards, dones, infos = env.step(clipped_actions)
            invalid = infos[0].get("action_executed") is False
            self._update_info_buffer(infos, dones)
            if invalid:
                if not dones[0] or valid_steps_in_episode == 0:
                    raise RuntimeError("Cannot attribute Unreal terminal reward to an executed action in this rollout")
                correction = float(rewards[0])
                if infos[0].get("TimeLimit.truncated", False):
                    terminal_obs = self.policy.obs_to_tensor(infos[0]["terminal_observation"])[0]
                    with th.no_grad():
                        correction += self.gamma * float(self.policy.predict_values(terminal_obs)[0])
                rollout_buffer.rewards[rollout_buffer.pos - 1, 0] += correction
                self.unexecuted_actions_excluded += 1
                self._last_obs = new_obs
                self._last_episode_starts = dones
                valid_steps_in_episode = 0
                self.logger.record("rollout/unexecuted_actions_excluded", self.unexecuted_actions_excluded)
                continue
            self.num_timesteps += env.num_envs
            callback.update_locals(locals())
            if not callback.on_step():
                return False
            n_steps += 1
            if isinstance(self.action_space, spaces.Discrete):
                actions = actions.reshape(-1, 1)
            for idx, done in enumerate(dones):
                if done and infos[idx].get("terminal_observation") is not None and infos[idx].get("TimeLimit.truncated", False):
                    terminal_obs = self.policy.obs_to_tensor(infos[idx]["terminal_observation"])[0]
                    with th.no_grad():
                        rewards[idx] += self.gamma * float(self.policy.predict_values(terminal_obs)[0])
            rollout_buffer.add(self._last_obs, actions, rewards, self._last_episode_starts, values, log_probs)
            self._last_obs = new_obs
            self._last_episode_starts = dones
            valid_steps_in_episode = 0 if dones[0] else valid_steps_in_episode + 1
        with th.no_grad():
            values = self.policy.predict_values(obs_as_tensor(new_obs, self.device))
        rollout_buffer.compute_returns_and_advantage(last_values=values, dones=dones)
        callback.update_locals(locals())
        callback.on_rollout_end()
        return True
