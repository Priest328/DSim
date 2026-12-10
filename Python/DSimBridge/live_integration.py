"""Run one Gym-controlled UE process and preserve a JSONL trace beside its outputs."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from gym_env import DSimBridgeError, DSimGymEnv

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--episodes", type=int, default=10)
    parser.add_argument("--check-env", action="store_true")
    parser.add_argument("--time-scale", type=float, default=1.0)
    parser.add_argument("--scenario-seed", type=int)
    parser.add_argument("--fixed-fps", type=int)
    parser.add_argument("--jitter", type=float, default=0.0)
    parser.add_argument("--difficulty", choices=("Easy", "Medium", "Hard", "CoverTest"))
    parser.add_argument("--observation-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--reward-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--stable-cover", action="store_true")
    args = parser.parse_args()
    out = ROOT / "Saved" / "Experiments" / f"Run_{args.run_id:03d}"
    if out.exists():
        parser.error(f"Run directory already exists: {out}")
    if not EDITOR.exists():
        parser.error(f"Unreal editor missing: {EDITOR}")
    out.mkdir(parents=True)
    log_name = f"DSim_Gym_{args.run_id:03d}.log"
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", "-DSimPythonPolicy",
               "-DSimGymControlled", "-DSimGymPauseTrace", "-DSimPairLimit=1",
               f"-DSimEpisodeLimit={max(args.episodes + 20, 40)}",
               f"-DSimRunId={args.run_id}", f"-log={log_name}"]
    command.extend((f"-DSimObservationVersion={args.observation_version}",
                    "-DSimPolicyResponseTimeout=300"))
    if args.difficulty:
        command.extend((f"-DSimDifficulty={args.difficulty}", "-DSimDifficultyPairs=0"))
    if args.reward_version != 1:
        command.extend((f"-DSimRewardSchemaVersion={args.reward_version}", "-DSimRewardPairs=0"))
    if args.stable_cover:
        command.append("-DSimStableCoverPairs=0")
    if args.time_scale != 1.0:
        command.append(f"-ExecCmds=slomo {args.time_scale}")
    if args.scenario_seed is not None:
        command.append(f"-DSimScenarioSeed={args.scenario_seed}")
        if args.jitter:
            command.append(f"-DSimScenarioJitter={args.jitter}")
    if args.fixed_fps is not None:
        command.extend(["-Deterministic", f"-FPS={args.fixed_fps}"])
    with (out / "manifest.json").open("w", encoding="utf-8") as file:
        json.dump({"git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                   "command": command, "episodes": args.episodes, "check_env": args.check_env,
                   "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "world_time_scale": args.time_scale,
                   "scenario_seed_base": args.scenario_seed,
                   "scenario_jitter_cm": args.jitter,
                   "difficulty": args.difficulty, "observation_version": args.observation_version,
                   "reward_schema_version": args.reward_version,
                   "stable_cover": args.stable_cover,
                   "fixed_fps": args.fixed_fps,
                   "episode_seed_formula": "base + (episode_id - 1) * 7919 + pair_index"}, file, indent=2)
    env = DSimGymEnv(timeout=120, observation_version=args.observation_version)
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    try:
        with (out / "python_trace.jsonl").open("w", encoding="utf-8", buffering=1) as trace:
            def record(**fields):
                trace.write(json.dumps({"time": time.time(), **fields}) + "\n")

            if args.check_env:
                from stable_baselines3.common.env_checker import check_env
                check_env(env, warn=True, skip_render_check=True)
                record(event="check_env_passed")
            for episode in range(args.episodes):
                observation, info = env.reset()
                record(event="reset", observation=observation.tolist(), info=info)
                step = 0
                while True:
                    action = step % 3
                    delay = (0.1, 0.5, 2.0)[episode] if episode < 3 and step == 0 else 0.0
                    if delay:
                        time.sleep(delay)
                    observation, reward, terminated, truncated, info = env.step(action)
                    record(event="step", episode=episode + 1, step=step, action=action,
                           observation=observation.tolist(), reward=reward,
                           terminated=terminated, truncated=truncated, info=info, delay=delay)
                    step += 1
                    if terminated or truncated:
                        record(event="episode_end", episode=episode + 1, steps=step,
                               reason=info["finish_reason"], total_reward=info["total_reward"])
                        try:
                            env.step(0)
                        except DSimBridgeError:
                            record(event="post_terminal_step_rejected", episode=episode + 1)
                        else:
                            raise AssertionError("step() accepted an action after episode completion")
                        break
            print(f"Completed {args.episodes} episodes; trace: {out / 'python_trace.jsonl'}", flush=True)
    finally:
        env.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Live integration failed: {exc}", file=sys.stderr)
        raise
