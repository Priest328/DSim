"""Bounded SB3 PPO integration smoke: 2048 steps, checkpoint, separate evaluation."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import time
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.logger import configure

from gym_env import DSimGymEnv
from valid_ppo import ExecutedActionPPO
from performance_report import PythonProcessSampler, aggregate

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")
class TraceEnv(gym.Wrapper):
    def __init__(self, env: gym.Env, path: Path):
        super().__init__(env)
        self.trace = path.open("w", encoding="utf-8", buffering=1)
        self.steps = 0
        self.episodes = 0

    def reset(self, **kwargs):
        observation, info = self.env.reset(**kwargs)
        self.trace.write(json.dumps({"event": "reset", "info": info,
                                     "observation": observation.tolist()}) + "\n")
        return observation, info

    def step(self, action):
        observation, reward, terminated, truncated, info = self.env.step(int(action))
        self.steps += 1
        event = {"event": "step", "step": self.steps, "action": int(action),
                 "reward": float(reward), "terminated": terminated, "truncated": truncated,
                 "observation": observation.tolist(), "info": info}
        self.trace.write(json.dumps(event) + "\n")
        if terminated or truncated:
            self.episodes += 1
        if self.steps % 100 == 0:
            print(f"PPO steps={self.steps} episodes={self.episodes}", flush=True)
        return observation, reward, terminated, truncated, info

    def close(self):
        try:
            self.trace.close()
        finally:
            super().close()


def open_run(run_id: int, role: str, args):
    out = ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}"
    if out.exists():
        raise RuntimeError(f"Run directory already exists: {out}")
    out.mkdir(parents=True)
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", "-DSimPythonPolicy",
               "-DSimGymControlled", "-DSimPairLimit=1",
               f"-DSimEpisodeLimit={getattr(args, 'natural_episodes', 0) if role == 'train' and getattr(args, 'tactical_medium', False) else args.steps + 20 if role == 'train' else args.eval_episodes + 20}",
               "-DSimExactEpisodeLimit", "-DSimStableCoverPairs=0",
               f"-DSimRunId={run_id}", f"-log=DSim_PPO_{run_id:03d}.log",
               f"-DSimGitSHA={subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()}",
               f"-ExecCmds=slomo {args.time_scale}", "-DSimObservationVersion=2",
               "-DSimRewardSchemaVersion=2", "-DSimRewardPairs=0",
               "-DSimPolicyResponseTimeout=300",
               "-DSimDifficulty=Medium", "-DSimDifficultyPairs=0",
               f"-DSimScenarioSeed={args.train_seed if role == 'train' else args.eval_seed}"]
    if args.goal_only:command.append('-DSimGoalOnlyValidation')
    if getattr(args, 'tactical_medium', False):
        command.extend(("-FORCELOGFLUSH", "-DSimAttackDiveAudit", "-DSimRewardAudit",
            "-DSimBenchmarkArenas=1", "-DSimAllPairsRL", "-DSimFixedSimulationFPS=60",
            "-DSimFixedPacedFPS=60", "-DSimTraceFixedSteps", "-DSimTraceNavigation",
            "-DSimQuantizeNavBlockDetection", "-DSimDeterministicBTService",
            "-DSimQuantizeFixedTimers", "-DSimDronePhysicalCollision",
            "-DSimAutonomousHornbeamProbe", "-DSimDroneLocalAvoidanceProbe",
            "-DSimAutonomousCoverAttackProbe", "-DSimAutonomousExposedRouteProbe",
            "-DSimTacticalCoverPointV2", "-DSimTacticalGoalV2", "-DSimReachableLocalGoalV2",
            "-DSimTacticalGoalDistanceCm=3000", "-DSimTacticalLateralOffsetCm=600",
            "-DSimTacticalBotSpeedCmS=-1", "-DSimTacticalSightAudit", "-DSimAttackDiveV2",
            "-DSimAttackV2Horizon=1.5", "-DSimAttackV2Correction=0.1",
            "-DSimAttackV2TurnRate=180", "-DSimAttackV2Duration=3",
            "-DSimAttackV2AimOffsetZ=-32"))
        if getattr(args, 'timing_ledger', False):
            command.append('-DSimGymPauseTrace')
        if getattr(args, 'active_timer_clock', False):
            command.append('-DSimPPOActiveTimerClock')
        if getattr(args, 'physical_terminal_probe', None):
            command.append(f'-DSimPPOPhysicalTerminalProbe={args.physical_terminal_probe}')
    import zipfile
    with zipfile.ZipFile(out/'source_snapshot.zip','x',zipfile.ZIP_DEFLATED) as snapshot:
        for folder in ('Source','Python','Config'):
            for path in (ROOT/folder).rglob('*'):
                if path.is_file() and path.suffix in ('.cpp','.h','.py','.cs','.json','.ini','.txt') and '__pycache__' not in path.parts:
                    snapshot.write(path,path.relative_to(ROOT).as_posix())
        snapshot.writestr('working_tree.patch',subprocess.check_output(['git','diff','--binary','HEAD'],cwd=ROOT))
    (out / "manifest.json").write_text(json.dumps({
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "run_id": run_id, "pair_limit": 1,
        "git_status": subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip(),
        "map_sha256": hashlib.sha256((ROOT / "Content/Maps/L_TestMap.umap").read_bytes()).hexdigest(),
        "command": command, "role": role, "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sb3_algorithm": "ExecutedActionPPO", "policy": "MlpPolicy", "n_steps": args.n_steps,
        "total_timesteps": args.steps if role == "train" else None,
        "seed": args.train_seed if role == "train" else args.eval_seed,
        "world_time_scale": args.time_scale, "observation_version": 2, "reward_schema_version": 2,
        "stable_cover_pairs": [0],
        "goal_only_validation": args.goal_only,
        "tactical_medium_v2": bool(getattr(args, 'tactical_medium', False)),
        "natural_episode_budget": getattr(args, 'natural_episodes', None),
        "source_snapshot_sha256": hashlib.sha256((out/'source_snapshot.zip').read_bytes()).hexdigest(),
        "checkpoint_every_valid_steps": args.checkpoint_every,
        "config_sha256": args.config_sha256,
        "ue_version": "5.8", "build_target": "DSimEditor Win64 Development"
    }, indent=2), encoding="utf-8")
    env = TraceEnv(DSimGymEnv(timeout=120, observation_version=2,
                             natural_timeout_terminal=bool(getattr(args, 'tactical_medium', False))), out / "python_trace.jsonl")
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    return out, env, process


def close_run(env, process):
    env.close()
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-run", type=int, required=True)
    parser.add_argument("--eval-run", type=int)
    parser.add_argument("--train-only", action="store_true")
    parser.add_argument("--steps", type=int, default=1024)
    parser.add_argument("--n-steps", type=int, default=256)
    parser.add_argument("--time-scale", type=float, default=1.0)
    parser.add_argument("--train-seed", type=int, default=6100)
    parser.add_argument("--eval-seed", type=int, default=9900)
    parser.add_argument("--eval-episodes", type=int, default=2)
    parser.add_argument("--config-sha256")
    parser.add_argument("--checkpoint-every", type=int, default=0)
    parser.add_argument('--goal-only',action='store_true',help='Single-arena no-threat 1500 cm goal control; not comparable with Medium')
    args = parser.parse_args()
    if not args.train_only and args.eval_run is None:
        parser.error("--eval-run is required unless --train-only is set")
    if args.train_run == args.eval_run:
        parser.error("Training and evaluation need different RunIds")
    if args.steps < args.n_steps or args.steps % args.n_steps or args.n_steps < 2:
        parser.error("steps must be a positive multiple of n-steps")
    if args.eval_run is not None and (ROOT / "Saved" / "Experiments" / f"Run_{args.eval_run:03d}").exists():
        parser.error("Evaluation RunId already exists")
    train_started = time.monotonic()
    train_out, train_env, process = open_run(args.train_run, "train", args)
    train_sampler = PythonProcessSampler(train_out / "python_performance_samples.csv")
    train_sampler.start()
    model_path = train_out / "ppo_model"
    model = None
    monitored = train_env
    try:
        monitored = Monitor(train_env, str(train_out / "monitor"))
        model = ExecutedActionPPO("MlpPolicy", monitored, n_steps=args.n_steps, batch_size=64,
                    seed=args.train_seed, verbose=1, device="cpu")
        model.set_logger(configure(str(train_out / "optimizer_metrics"), ["stdout", "csv"]))
        callback = (CheckpointCallback(save_freq=args.checkpoint_every, save_path=str(train_out),
                                       name_prefix="ppo_intermediate") if args.checkpoint_every > 0 else None)
        if args.goal_only:model.save(str(train_out/'initial_model.zip'))
        model.learn(total_timesteps=args.steps, callback=callback)
        for name, parameter in model.policy.named_parameters():
            if not torch.isfinite(parameter).all():
                raise RuntimeError(f"Non-finite PPO parameter: {name}")
        model.save(str(model_path))
        print(f"Saved checkpoint: {model_path}.zip", flush=True)
    finally:
        close_run(monitored, process)
        train_sampler.close()
        aggregate(train_out, json.loads((train_out / "manifest.json").read_text(encoding="utf-8")),
                  time.monotonic() - train_started,
                  complete=bool(model is not None and model.num_timesteps == args.steps and (train_out / "ppo_model.zip").exists()),
                  completion_reason="ValidTransitionBudgetReached" if model is not None and model.num_timesteps == args.steps else "Interrupted",
                  executed_actions_override=model.num_timesteps if model is not None else None)

    with (train_out / "monitor.monitor.csv").open(encoding="utf-8") as file:
        episodes = list(csv.DictReader(row for row in file if not row.startswith("#")))
    with (train_out / "python_trace.jsonl").open(encoding="utf-8") as file:
        steps = [json.loads(row) for row in file if '"event": "step"' in row]
    training_summary = {
        "environment_steps": len(steps), "valid_executed_steps": model.num_timesteps,
        "unexecuted_actions_excluded_by_collector": model.unexecuted_actions_excluded,
        "completed_episodes": len(episodes),
        "early_terminal_steps": sum(step["info"].get("action_executed") is False for step in steps),
        "mean_episode_reward": float(np.mean([float(ep["r"]) for ep in episodes])),
        "mean_episode_length": float(np.mean([int(ep["l"]) for ep in episodes])),
        "observations_and_rewards_finite": all(
            np.isfinite(step["reward"]) and np.isfinite(step["observation"]).all()
            for step in steps),
        "policy_parameters_finite": True,
        "checkpoint": str(model_path) + ".zip",
        "wall_seconds": time.monotonic() - train_started,
        "executed_actions_per_second": model.num_timesteps / (time.monotonic() - train_started),
    }
    (train_out / "training_summary.json").write_text(json.dumps(training_summary, indent=2), encoding="utf-8")
    if model.num_timesteps != args.steps or not training_summary["observations_and_rewards_finite"]:
        raise RuntimeError("Invalid executed transition count or non-finite rollout")
    if args.train_only:
        return

    eval_out, eval_env, process = open_run(args.eval_run, "evaluation", args)
    eval_started = time.monotonic()
    eval_sampler = PythonProcessSampler(eval_out / "python_performance_samples.csv")
    eval_sampler.start()
    try:
        loaded = PPO.load(str(model_path) + ".zip", env=eval_env, device="cpu")
        results = []
        for episode in range(args.eval_episodes):
            observation, _ = eval_env.reset()
            total = 0.0
            length = 0
            while True:
                action, _ = loaded.predict(observation, deterministic=True)
                observation, reward, terminated, truncated, info = eval_env.step(action)
                if not np.isfinite(observation).all() or not np.isfinite(reward):
                    raise RuntimeError("Non-finite evaluation observation or reward")
                total += reward
                length += 1
                if terminated or truncated:
                    results.append({"episode": episode + 1, "reward": total,
                                    "length": length, "reason": info["finish_reason"]})
                    break
        (eval_out / "evaluation.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"Evaluation complete: {results}", flush=True)
    finally:
        close_run(eval_env, process)
        eval_sampler.close()
        aggregate(eval_out, json.loads((eval_out / "manifest.json").read_text(encoding="utf-8")),
                  time.monotonic() - eval_started,
                  complete=(eval_out / "evaluation.json").exists(),
                  completion_reason="EvaluationEpisodesReached" if (eval_out / "evaluation.json").exists() else "Interrupted")


if __name__ == "__main__":
    main()
