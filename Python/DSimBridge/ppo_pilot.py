"""Bounded 10,240-step PPO pilot with separate seeded evaluations."""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import torch
from stable_baselines3.common.monitor import Monitor

from gym_env import DSimGymEnv
from valid_ppo import ExecutedActionPPO

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")
SEGMENT_STEPS = 2048
SEGMENTS = 5


class LoggedPPO(ExecutedActionPPO):
    metrics_path: Path | None = None

    def train(self):
        super().train()
        gradients = [p.grad for p in self.policy.parameters() if p.grad is not None]
        if not all(torch.isfinite(p).all() for p in self.policy.parameters()) or not all(
            torch.isfinite(g).all() for g in gradients
        ):
            raise RuntimeError("Non-finite PPO parameter or gradient")
        metrics = {key: float(value) for key, value in self.logger.name_to_value.items()
                   if key.startswith("train/") and isinstance(value, (int, float, np.number))}
        metrics.update(environment_steps=self.num_timesteps,
                       gradient_abs_max=max((float(g.abs().max()) for g in gradients), default=0.0),
                       unexecuted_actions_excluded=self.unexecuted_actions_excluded)
        if not all(math.isfinite(value) for value in metrics.values()):
            raise RuntimeError("Non-finite PPO training metric")
        if self.metrics_path:
            with self.metrics_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(metrics) + "\n")


def open_run(run_id: int, role: str, seed: int, jitter: float):
    out = ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}"
    if out.exists():
        raise RuntimeError(f"Existing run directory: {out}")
    out.mkdir(parents=True)
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", "-DSimPythonPolicy",
               "-DSimGymControlled", "-DSimPairLimit=1", "-DSimEpisodeLimit=500",
               f"-DSimRunId={run_id}", f"-DSimScenarioSeed={seed}",
               f"-DSimScenarioJitter={jitter}", "-ExecCmds=slomo 10",
               f"-log=DSim_Pilot_{run_id:03d}.log"]
    (out / "manifest.json").write_text(json.dumps({
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "command": command, "role": role, "scenario_seed_base": seed,
        "episode_seed_formula": "base + (episode_id - 1) * 7919", "jitter_cm": jitter,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }, indent=2), encoding="utf-8")
    env = DSimGymEnv(timeout=120)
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


def evaluate(model, env, out: Path, episodes: int):
    results = []
    with (out / "python_trace.jsonl").open("w", encoding="utf-8", buffering=1) as trace:
        for episode in range(episodes):
            observation, info = env.reset()
            trace.write(json.dumps({"event": "reset", "episode": episode + 1,
                                    "observation": observation.tolist(), "info": info}) + "\n")
            reward_total = 0.0
            while True:
                action = int(model.predict(observation, deterministic=True)[0])
                observation, reward, terminated, truncated, info = env.step(action)
                reward_total += reward
                trace.write(json.dumps({"event": "step", "episode": episode + 1,
                                        "action": action, "observation": observation.tolist(),
                                        "reward": reward, "terminated": terminated,
                                        "truncated": truncated, "info": info}) + "\n")
                if terminated or truncated:
                    results.append({"episode": episode + 1, "reward": reward_total,
                                    "length": info["episode_length"], "reason": info["finish_reason"]})
                    break
    (out / "evaluation.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def plot_results(pilot: Path, monitors: list[Path], metrics_path: Path):
    episodes = []
    for path in monitors:
        with path.open(encoding="utf-8") as file:
            episodes.extend(csv.DictReader(row for row in file if not row.startswith("#")))
    rewards = np.array([float(ep["r"]) for ep in episodes])
    lengths = np.array([float(ep["l"]) for ep in episodes])
    window = min(20, len(rewards))
    fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    axes[0].plot(rewards, alpha=0.3, label="Episode reward")
    axes[0].plot(np.convolve(rewards, np.ones(window) / window, mode="valid"), label=f"{window}-episode mean")
    axes[0].legend()
    axes[1].plot(lengths, alpha=0.6)
    axes[1].set(xlabel="Completed training episode", ylabel="Episode length")
    fig.tight_layout()
    fig.savefig(pilot / "learning_curve.png", dpi=150)
    plt.close(fig)
    metrics = [json.loads(row) for row in metrics_path.read_text(encoding="utf-8").splitlines()]
    keys = ["train/policy_gradient_loss", "train/value_loss", "train/entropy_loss",
            "train/approx_kl", "train/explained_variance", "gradient_abs_max"]
    fig, axes = plt.subplots(3, 2, figsize=(10, 9), sharex=True)
    for axis, key in zip(axes.flat, keys):
        axis.plot([m["environment_steps"] for m in metrics], [m.get(key, float("nan")) for m in metrics])
        axis.set(title=key)
    fig.tight_layout()
    fig.savefig(pilot / "training_diagnostics.png", dpi=150)
    plt.close(fig)
    history = json.loads((pilot / "evaluation_history.json").read_text(encoding="utf-8"))
    fig, axis = plt.subplots(figsize=(8, 4))
    axis.plot([row["training_steps"] for row in history],
              [row["goal_rate"] for row in history], marker="o", label="GoalReached rate")
    axis.set(xlabel="Valid training steps", ylabel="GoalReached rate", ylim=(0, 1.05))
    axis.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(pilot / "evaluation_goal_rate.png", dpi=150)
    plt.close(fig)
    return episodes, metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-run", type=int, required=True)
    parser.add_argument("--train-seed", type=int, default=8000)
    parser.add_argument("--eval-seed", type=int, default=18000)
    parser.add_argument("--jitter", type=float, default=150.0)
    parser.add_argument("--eval-episodes", type=int, default=10)
    parser.add_argument("--resume-step", type=int, choices=(2048, 4096, 6144, 8192))
    parser.add_argument("--replacement-eval-run", type=int)
    args = parser.parse_args()
    pilot = ROOT / "Saved" / "Experiments" / f"PPO_Pilot_{args.first_run:03d}"
    if args.resume_step is None:
        if pilot.exists():
            parser.error(f"Existing pilot directory: {pilot}")
        pilot.mkdir(parents=True)
    elif not pilot.exists():
        parser.error(f"Missing pilot directory: {pilot}")
    parameters = {"algorithm": "ExecutedActionPPO", "policy": "MlpPolicy", "total_steps": 10240,
                  "segment_steps": SEGMENT_STEPS, "segments": SEGMENTS, "n_steps": 512,
                  "batch_size": 64, "n_epochs": 10, "learning_rate": 0.0003,
                  "gamma": 0.99, "gae_lambda": 0.95, "clip_range": 0.2,
                  "ent_coef": 0.0, "vf_coef": 0.5, "max_grad_norm": 0.5,
                  "policy_seed": 42, "train_seed": args.train_seed, "eval_seed": args.eval_seed,
                  "jitter_cm": args.jitter, "slomo": 10.0, "eval_episodes": args.eval_episodes}
    if args.resume_step is None:
        (pilot / "parameters.json").write_text(json.dumps(parameters, indent=2), encoding="utf-8")
    metrics_path = pilot / "train_metrics.jsonl"
    model = None
    start_segment = 0 if args.resume_step is None else args.resume_step // SEGMENT_STEPS
    monitors = [ROOT / "Saved" / "Experiments" / f"Run_{args.first_run + i * 2:03d}" / "monitor.monitor.csv"
                for i in range(start_segment)]
    history_path = pilot / "evaluation_history.json"
    eval_history = json.loads(history_path.read_text(encoding="utf-8")) if args.resume_step else []
    best_mean = max((row["mean_reward"] for row in eval_history), default=float("-inf"))
    if args.resume_step:
        checkpoint = pilot / f"checkpoint_{args.resume_step:05d}"
        model = LoggedPPO.load(str(checkpoint) + ".zip", device="cpu")
        model.metrics_path = metrics_path
        if args.replacement_eval_run is not None:
            eval_out, eval_env, eval_process = open_run(args.replacement_eval_run, "replacement evaluation", args.eval_seed, args.jitter)
            try:
                results = evaluate(model, eval_env, eval_out, args.eval_episodes)
            finally:
                close_run(eval_env, eval_process)
            mean_reward = float(np.mean([row["reward"] for row in results]))
            record = {"training_steps": args.resume_step, "run_id": args.replacement_eval_run,
                      "mean_reward": mean_reward,
                      "goal_rate": sum(r["reason"] == "GoalReached" for r in results) / len(results)}
            eval_history.append(record)
            history_path.write_text(json.dumps(eval_history, indent=2), encoding="utf-8")
            if mean_reward > best_mean:
                best_mean = mean_reward
                shutil.copy2(str(checkpoint) + ".zip", pilot / "best_model.zip")
            print(f"Replacement evaluation after {args.resume_step}: {record}", flush=True)
    for segment in range(start_segment, SEGMENTS):
        train_id = args.first_run + segment * 2
        eval_id = train_id + 1
        out, env, process = open_run(train_id, "training", args.train_seed + segment * 5000, args.jitter)
        trace = (out / "python_trace.jsonl").open("w", encoding="utf-8", buffering=1)

        class TrainingTraceEnv(__import__("gymnasium").Wrapper):
            def reset(self, **kwargs):
                observation, info = self.env.reset(**kwargs)
                trace.write(json.dumps({"event": "reset", "observation": observation.tolist(), "info": info}) + "\n")
                return observation, info

            def step(self, action):
                observation, reward, terminated, truncated, info = self.env.step(int(action))
                trace.write(json.dumps({"event": "step", "action": int(action), "reward": reward,
                                        "observation": observation.tolist(), "terminated": terminated,
                                        "truncated": truncated, "info": info}) + "\n")
                return observation, reward, terminated, truncated, info

        monitored = Monitor(TrainingTraceEnv(env), str(out / "monitor"))
        try:
            if model is None:
                model = LoggedPPO("MlpPolicy", monitored, n_steps=512, batch_size=64,
                                  n_epochs=10, seed=42, device="cpu", verbose=1)
                model.metrics_path = metrics_path
            else:
                model.set_env(monitored, force_reset=True)
            model.learn(total_timesteps=SEGMENT_STEPS, reset_num_timesteps=False)
            checkpoint = pilot / f"checkpoint_{model.num_timesteps:05d}"
            model.save(str(checkpoint))
            print(f"Training segment {segment + 1}/{SEGMENTS}: {model.num_timesteps} valid steps", flush=True)
        finally:
            trace.close()
            close_run(monitored, process)
        monitors.append(out / "monitor.monitor.csv")
        eval_out, eval_env, eval_process = open_run(eval_id, "evaluation", args.eval_seed, args.jitter)
        try:
            results = evaluate(model, eval_env, eval_out, args.eval_episodes)
        finally:
            close_run(eval_env, eval_process)
        mean_reward = float(np.mean([row["reward"] for row in results]))
        record = {"training_steps": model.num_timesteps, "run_id": eval_id,
                  "mean_reward": mean_reward, "goal_rate": sum(r["reason"] == "GoalReached" for r in results) / len(results)}
        eval_history.append(record)
        (pilot / "evaluation_history.json").write_text(json.dumps(eval_history, indent=2), encoding="utf-8")
        if mean_reward > best_mean:
            best_mean = mean_reward
            shutil.copy2(str(checkpoint) + ".zip", pilot / "best_model.zip")
        print(f"Evaluation after {model.num_timesteps}: {record}", flush=True)
    shutil.copy2(str(checkpoint) + ".zip", pilot / "final_model.zip")
    episodes, metrics = plot_results(pilot, monitors, metrics_path)
    (pilot / "summary.json").write_text(json.dumps({
        "valid_training_steps": model.num_timesteps,
        "completed_training_episodes": len(episodes),
        "mean_episode_reward": float(np.mean([float(ep["r"]) for ep in episodes])),
        "mean_episode_length": float(np.mean([float(ep["l"]) for ep in episodes])),
        "unexecuted_actions_excluded": model.unexecuted_actions_excluded,
        "metric_updates": len(metrics), "best_evaluation_reward": best_mean
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
