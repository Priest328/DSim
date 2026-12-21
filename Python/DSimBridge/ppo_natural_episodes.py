"""Opt-in PPO training to natural episode boundaries on frozen Tactical Medium V2.

Models are evaluation checkpoints, not exact UE/Python process-resume checkpoints.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import psutil
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv
from copy import deepcopy
from stable_baselines3.common.logger import configure
from stable_baselines3.common.monitor import Monitor

from ppo_smoke import ROOT, close_run, open_run
from valid_ppo import ExecutedActionPPO

MAP_SHA = "7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772"
SCENARIO_SHA = "2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def ensure_idle():
    for process in psutil.process_iter(['name']):
        if (process.info['name'] or '').lower() in {'unrealeditor.exe', 'unrealeditor-cmd.exe'}:
            raise RuntimeError(f'Unreal process already active: {process.pid}')


def write_json(path: Path, data: dict):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, indent=2), encoding='utf-8')
    temporary.replace(path)


def optimizer_steps(model) -> int:
    steps = [int(state['step']) for state in model.policy.optimizer.state.values() if 'step' in state]
    if steps and len(set(steps)) != 1:
        raise RuntimeError('PPO optimizer parameter step counters disagree')
    return steps[0] if steps else 0


def save_rng_audit(out: Path, episode: int) -> tuple[str, str]:
    path = out/f'rng_ep{episode:03d}.json'
    numpy_state = np.random.get_state()
    write_json(path, dict(python_random_state=random.getstate(),
        numpy_bit_generator=numpy_state[0], numpy_key=numpy_state[1].tolist(),
        numpy_position=numpy_state[2], numpy_has_gauss=numpy_state[3],
        numpy_cached_gaussian=numpy_state[4],
        torch_cpu_state=torch.get_rng_state().tolist(),
        exact_ue_resume=False))
    return path.name, sha(path)


class FinalEpisodeVecEnv(DummyVecEnv):
    """Avoid SB3's implicit reset after the exact final natural UE episode."""

    def __init__(self, env, episode_budget: int):
        super().__init__([lambda: env])
        self.episode_budget = episode_budget
        self.completed_episodes = 0

    def step_wait(self):
        obs, self.buf_rews[0], terminated, truncated, info = self.envs[0].step(self.actions[0])
        self.buf_infos[0] = info
        self.buf_dones[0] = terminated or truncated
        info['TimeLimit.truncated'] = truncated and not terminated
        if self.buf_dones[0]:
            self.completed_episodes += 1
            info['terminal_observation'] = obs
            if self.completed_episodes < self.episode_budget:
                obs, self.reset_infos[0] = self.envs[0].reset()
        self._save_obs(0, obs)
        return (self._obs_from_buf(), np.copy(self.buf_rews),
                np.copy(self.buf_dones), deepcopy(self.buf_infos))


def train(run_id: int, seed: int, episodes: int, checkpoints: tuple[int, ...], probe_action: str | None = None,
          timing_ledger: bool = False, active_timer_clock: bool = False,
          physical_terminal_probe: str | None = None):
    if sha(ROOT/'Content/Maps/L_TestMap.umap') != MAP_SHA or sha(ROOT/'Python/DSimBridge/configs/tactical_medium_v2.json') != SCENARIO_SHA:
        raise RuntimeError('Frozen map or scenario changed')
    if episodes < 1 or checkpoints[-1] != episodes or tuple(sorted(set(checkpoints))) != checkpoints:
        raise ValueError('Checkpoints must be increasing and end at episode budget')
    if physical_terminal_probe and (episodes > 2 or probe_action is None or
            seed in {13023, 13021, 13022, 19900, 29900}):
        raise ValueError('Physical terminal probes require at most two diagnostic episodes, a declared probe policy, and a non-pilot seed')
    ensure_idle()
    args = SimpleNamespace(steps=episodes*256, n_steps=256, eval_episodes=5,
        time_scale=1.0, train_seed=seed, eval_seed=seed, goal_only=False,
        config_sha256=SCENARIO_SHA, checkpoint_every=0, tactical_medium=True,
        natural_episodes=episodes, timing_ledger=timing_ledger, active_timer_clock=active_timer_clock,
        physical_terminal_probe=physical_terminal_probe)
    started = time.monotonic()
    out, env, process = open_run(run_id, 'train', args)
    model = None
    completed = False
    monitored = Monitor(env, str(out/'monitor'))
    vectorized = FinalEpisodeVecEnv(monitored, episodes)
    try:
        model = ExecutedActionPPO('MlpPolicy', vectorized, n_steps=256, batch_size=64,
            seed=seed, verbose=0, device='cpu')
        model.enable_natural_episode_rollouts()
        if probe_action is not None:
            if probe_action not in {'TowardGoal','TowardCover','RandomMove'}:
                raise ValueError('Unknown diagnostic PPO action')
            selected = {'TowardGoal':0,'TowardCover':1,'RandomMove':2}[probe_action]
            with torch.no_grad():
                model.policy.action_net.weight.zero_()
                model.policy.action_net.bias.fill_(-20)
                model.policy.action_net.bias[selected] = 20
            write_json(out/'diagnostic_policy.json',dict(probe_action=probe_action,
                mechanism='categorical policy logits -20/+20; normal action execution and collector',
                excluded_from_learning_comparison=True))
        model.set_logger(configure(str(out/'optimizer_metrics'), ['csv']))
        model.save(out/'ppo_ep000.zip')
        rng_name, rng_hash = save_rng_audit(out, 0)
        records = [dict(episode=0, accepted_transitions=0, rollout_samples=0,
            ppo_epochs=0, optimizer_steps=0, checkpoint='ppo_ep000.zip', sha256=sha(out/'ppo_ep000.zip'),
            rng_audit=rng_name, rng_audit_sha256=rng_hash)]
        for target in checkpoints:
            model.learn_natural_episodes(target, reset_num_timesteps=target == checkpoints[0])
            if model.natural_episodes_completed != target or model.rollout_buffer.pos < 1:
                raise RuntimeError('PPO stopped outside requested natural episode boundary')
            path = out/f'ppo_ep{target:03d}.zip'
            model.save(path)
            rng_name, rng_hash = save_rng_audit(out, target)
            records.append(dict(episode=target, accepted_transitions=model.num_timesteps,
                rollout_samples=model.num_timesteps, ppo_epochs=model._n_updates,
                optimizer_steps=optimizer_steps(model),
                checkpoint=path.name, sha256=sha(path), rng_audit=rng_name,
                rng_audit_sha256=rng_hash))
            write_json(out/'checkpoint_episodes.json', dict(protocol='natural_episode_rollout_v1',
                exact_process_resume=False, checkpoint_records=records,
                episode_timeout_bootstrap=False,
                pending_rollout_samples=0, git_sha=subprocess.check_output(
                    ['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()))
        completed = True
        time.sleep(2)  # allow UE to write its final summary and timing artifacts
    finally:
        close_run(monitored, process)
    if completed:
        with (out/'python_trace.jsonl').open(encoding='utf-8') as file:
            events = [json.loads(line) for line in file]
        steps = [e for e in events if e['event']=='step']
        accepted = [e for e in steps if e['info'].get('action_executed') is not False]
        natural = [e for e in steps if e['terminated'] or e['truncated']]
        if len(accepted) != model.num_timesteps or len(natural) != episodes or any(
            e['info'].get('finish_reason') not in {'GoalReached','BotKilledByDrone','DroneCrashed','Timeout'}
            for e in natural):
            raise RuntimeError('Raw transition/episode counts do not match PPO checkpoint')
        if any(not np.isfinite(e['reward']) or not np.isfinite(e['observation']).all() for e in steps):
            raise RuntimeError('Nonfinite PPO transition')
        write_json(out/'training_summary.json', dict(protocol='natural_episode_rollout_v1',
            complete=True, completed_natural_episodes=len(natural),
            accepted_transitions=len(accepted), finalized_transitions=len(accepted),
            rollout_samples=model.num_timesteps, attempted_requests=len(steps),
            excluded_unexecuted=model.unexecuted_actions_excluded,
            ppo_epochs=model._n_updates, optimizer_steps=optimizer_steps(model),
            wall_seconds=time.monotonic()-started,
            checkpoint_records=records, finish_reasons={reason:sum(
                e['info']['finish_reason']==reason for e in natural)
                for reason in ('GoalReached','BotKilledByDrone','DroneCrashed','Timeout')}))
    return out


def evaluate(run_id: int, seed: int, checkpoint: Path, episodes: int,
             active_timer_clock: bool = False):
    if sha(ROOT/'Content/Maps/L_TestMap.umap') != MAP_SHA or sha(ROOT/'Python/DSimBridge/configs/tactical_medium_v2.json') != SCENARIO_SHA:
        raise RuntimeError('Frozen map or scenario changed')
    if episodes < 1 or not checkpoint.is_file():
        raise ValueError('Valid checkpoint and positive episode count required')
    ensure_idle()
    before = sha(checkpoint)
    args = SimpleNamespace(steps=1, n_steps=256, eval_episodes=episodes,
        time_scale=1.0, train_seed=seed, eval_seed=seed, goal_only=False,
        config_sha256=SCENARIO_SHA, checkpoint_every=0, tactical_medium=True,
        natural_episodes=episodes, active_timer_clock=active_timer_clock)
    out, env, process = open_run(run_id, 'evaluation', args)
    try:
        model = PPO.load(checkpoint, device='cpu')
        initial_steps = optimizer_steps(model)
        results = []
        for episode in range(episodes):
            observation, _ = env.reset()
            reward_total = 0.0
            while True:
                action, _ = model.predict(observation, deterministic=True)
                observation, reward, terminated, truncated, info = env.step(action)
                reward_total += float(reward)
                if terminated or truncated:
                    results.append(dict(episode=episode+1, episode_seed=seed+(episode*7919),
                        reason=info['finish_reason'], return_value=reward_total,
                        executed_actions=info['episode_length']))
                    break
        if optimizer_steps(model) != initial_steps or sha(checkpoint) != before:
            raise RuntimeError('Frozen evaluation changed optimizer or checkpoint')
        write_json(out/'evaluation.json',dict(complete=True, checkpoint=str(checkpoint),
            checkpoint_sha256_before=before, checkpoint_sha256_after=sha(checkpoint),
            optimizer_steps_before=initial_steps, optimizer_steps_after=optimizer_steps(model),
            episodes=results))
        # UE has sent episode_end; allow its asynchronous file logger to flush
        # source-attribution lines before stopping the otherwise idle process.
        time.sleep(2)
    finally:
        close_run(env, process)
    return out


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode', choices=('train','evaluate','dry-run'))
    parser.add_argument('--run-id',type=int,required=True)
    parser.add_argument('--seed',type=int,required=True)
    parser.add_argument('--episodes',type=int,default=30)
    parser.add_argument('--checkpoints',type=int,nargs='+',default=(10,30))
    parser.add_argument('--checkpoint',type=Path)
    parser.add_argument('--probe-action',choices=('TowardGoal','TowardCover','RandomMove'))
    parser.add_argument('--timing-ledger',action='store_true')
    parser.add_argument('--active-timer-clock',action='store_true')
    parser.add_argument('--physical-terminal-probe',choices=('Crash','Passive'),help='Isolated UE physics-to-PPO diagnostic, never policy-quality data')
    args=parser.parse_args()
    if args.mode=='dry-run':
        print(json.dumps(vars(args),indent=2)); return
    if args.mode=='evaluate':
        print(evaluate(args.run_id,args.seed,args.checkpoint,args.episodes,args.active_timer_clock))
    else:
        print(train(args.run_id,args.seed,args.episodes,tuple(args.checkpoints),args.probe_action,
                    args.timing_ledger,args.active_timer_clock,args.physical_terminal_probe))


if __name__=='__main__': main()
