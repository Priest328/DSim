"""PPO rollout collector that excludes Unreal actions that never executed."""
from __future__ import annotations

import numpy as np
import torch as th
from gymnasium import spaces
from stable_baselines3 import PPO
from stable_baselines3.common.utils import obs_as_tensor


class ExecutedActionPPO(PPO):
    unexecuted_actions_excluded = 0

    def enable_natural_episode_rollouts(self):
        """Opt-in: close a rollout only at a resolved natural episode boundary."""
        self.natural_episode_rollouts = True
        self.natural_episodes_completed = 0

    def learn_natural_episodes(self, target_episodes, reset_num_timesteps=True):
        """Train through an exact natural-episode boundary, with a valid partial rollout.

        Each call ends after training on all samples collected through target_episodes.
        Calling again with reset_num_timesteps=False preserves the live policy and RNG.
        """
        if not getattr(self, "natural_episode_rollouts", False):
            raise RuntimeError("Enable natural episode rollouts first")
        if target_episodes <= self.natural_episodes_completed:
            raise ValueError("Episode target must increase")
        assert self.env is not None
        _, callback = self._setup_learn(1_000_000_000, reset_num_timesteps=reset_num_timesteps)
        callback.on_training_start(locals(), globals())
        try:
            while self.natural_episodes_completed < target_episodes:
                self._natural_episode_target = target_episodes
                if not self.collect_rollouts(self.env, callback, self.rollout_buffer, self.n_steps):
                    raise RuntimeError("Natural-episode PPO rollout interrupted")
                self._update_current_progress_remaining(self.num_timesteps, 1_000_000_000)
                self.train()
        finally:
            callback.on_training_end()
            self._natural_episode_target = None
        return self

    def collect_rollouts(self, env, callback, rollout_buffer, n_rollout_steps):
        assert self._last_obs is not None
        if env.num_envs != 1:
            raise ValueError("ExecutedActionPPO currently supports one Unreal arena")
        self.policy.set_training_mode(False)
        episode_aligned = getattr(self, "natural_episode_rollouts", False)
        # SB3's buffer must be full before GAE/train(). Reserve room for the
        # complete final episode, then shrink to the actual accepted sample count.
        if episode_aligned:
            rollout_buffer.buffer_size = max(self.n_steps, 8192)
        rollout_buffer.reset()
        n_steps = 0
        valid_steps_in_episode = 0
        if self.use_sde:
            self.policy.reset_noise(env.num_envs)
        callback.on_rollout_start()
        while n_steps < n_rollout_steps or (episode_aligned and valid_steps_in_episode):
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
                if episode_aligned:
                    self.natural_episodes_completed += 1
                self.logger.record("rollout/unexecuted_actions_excluded", self.unexecuted_actions_excluded)
                if episode_aligned and (n_steps >= n_rollout_steps or
                    self.natural_episodes_completed >= getattr(self, "_natural_episode_target", float("inf"))):
                    break
                continue
            self.num_timesteps += env.num_envs
            callback.update_locals(locals())
            if not callback.on_step():
                return False
            n_steps += 1
            if n_steps > rollout_buffer.buffer_size:
                raise RuntimeError("Natural episode exceeds PPO rollout buffer capacity")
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
            if episode_aligned and dones[0]:
                self.natural_episodes_completed += 1
                if n_steps >= n_rollout_steps or self.natural_episodes_completed >= getattr(self, "_natural_episode_target", float("inf")):
                    break
        if episode_aligned:
            if not dones[0] or n_steps == 0:
                raise RuntimeError("Natural-episode rollout ended before a resolved terminal transition")
            rollout_buffer.buffer_size = rollout_buffer.pos
            rollout_buffer.full = True
        with th.no_grad():
            values = self.policy.predict_values(obs_as_tensor(new_obs, self.device))
        rollout_buffer.compute_returns_and_advantage(last_values=values, dones=dones)
        callback.update_locals(locals())
        callback.on_rollout_end()
        return True
