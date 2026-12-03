"""Bounded SB3 PPO integration smoke: 2048 steps, checkpoint, separate evaluation."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.monitor import Monitor

from gym_env import DSimGymEnv
from valid_ppo import ExecutedActionPPO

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


def open_run(run_id: int, role: str):
    out = ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}"
    if out.exists():
        raise RuntimeError(f"Run directory already exists: {out}")
    out.mkdir(parents=True)
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", "-DSimPythonPolicy",
               "-DSimGymControlled", "-DSimPairLimit=1", "-DSimEpisodeLimit=500",
               f"-DSimRunId={run_id}", f"-log=DSim_PPO_{run_id:03d}.log",
               "-ExecCmds=slomo 10"]
    (out / "manifest.json").write_text(json.dumps({
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "command": command, "role": role, "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sb3_algorithm": "PPO", "policy": "MlpPolicy", "n_steps": 512,
        "total_timesteps": 2048 if role == "train" else None, "seed": 42,
        "world_time_scale": 10.0
    }, indent=2), encoding="utf-8")
    env = TraceEnv(DSimGymEnv(timeout=120), out / "python_trace.jsonl")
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
    parser.add_argument("--eval-run", type=int, required=True)
    args = parser.parse_args()
    if args.train_run == args.eval_run:
        parser.error("Training and evaluation need different RunIds")
    train_out, train_env, process = open_run(args.train_run, "train")
    model_path = train_out / "ppo_model"
    try:
        monitored = Monitor(train_env, str(train_out / "monitor"))
        model = ExecutedActionPPO("MlpPolicy", monitored, n_steps=512, batch_size=64,
                    seed=42, verbose=1, device="cpu")
        model.learn(total_timesteps=2048)
        for name, parameter in model.policy.named_parameters():
            if not torch.isfinite(parameter).all():
                raise RuntimeError(f"Non-finite PPO parameter: {name}")
        model.save(str(model_path))
        print(f"Saved checkpoint: {model_path}.zip", flush=True)
    finally:
        close_run(monitored, process)

    with (train_out / "monitor.monitor.csv").open(encoding="utf-8") as file:
        episodes = list(csv.DictReader(row for row in file if not row.startswith("#")))
    with (train_out / "python_trace.jsonl").open(encoding="utf-8") as file:
        steps = [json.loads(row) for row in file if '"event": "step"' in row]
    training_summary = {
        "environment_steps": len(steps), "completed_episodes": len(episodes),
        "early_terminal_steps": sum(step["info"].get("action_executed") is False for step in steps),
        "mean_episode_reward": float(np.mean([float(ep["r"]) for ep in episodes])),
        "mean_episode_length": float(np.mean([int(ep["l"]) for ep in episodes])),
        "observations_and_rewards_finite": all(
            np.isfinite(step["reward"]) and np.isfinite(step["observation"]).all()
            for step in steps),
        "policy_parameters_finite": True,
        "checkpoint": str(model_path) + ".zip",
    }
    (train_out / "training_summary.json").write_text(json.dumps(training_summary, indent=2), encoding="utf-8")

    eval_out, eval_env, process = open_run(args.eval_run, "evaluation")
    try:
        loaded = PPO.load(str(model_path) + ".zip", env=eval_env, device="cpu")
        results = []
        for episode in range(5):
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


if __name__ == "__main__":
    main()
