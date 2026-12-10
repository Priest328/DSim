"""Evaluate four policies on paired, explicitly seeded single-arena UE runs."""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import statistics
import subprocess
import time
from collections import Counter
from pathlib import Path

import numpy as np
from stable_baselines3 import PPO

from gym_env import DSimGymEnv
from performance_report import PythonProcessSampler, aggregate

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")
POLICIES = ("random", "toward_goal", "untrained_ppo", "trained_ppo", "toward_cover", "cover_heuristic", "cover_then_goal")


def run_policy(name: str, run_id: int, episodes: int, scenario_seed: int, slomo: float,
               checkpoint: Path, policy_seed: int, jitter: float, difficulty: str | None = None,
               drone_offset_x: float | None = None, observation_version: int = 1,
               reward_audit: bool = False, reward_version: int = 1,
               stable_cover: bool = False, config_sha256: str | None = None) -> dict:
    out = ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}"
    if out.exists():
        raise RuntimeError(f"Existing run directory: {out}")
    out.mkdir(parents=True)
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", "-DSimPythonPolicy",
               "-DSimGymControlled", "-DSimPairLimit=1", f"-DSimEpisodeLimit={episodes}",
               f"-DSimRunId={run_id}", f"-DSimScenarioSeed={scenario_seed}",
               f"-DSimGitSHA={subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()}",
               f"-DSimScenarioJitter={jitter}", "-DSimPolicyResponseTimeout=300",
               f"-DSimObservationVersion={observation_version}",
               "-DSimCoverAudit",
               f"-ExecCmds=slomo {slomo}", f"-log=DSim_Benchmark_{run_id:03d}.log"]
    if difficulty:
        command.append(f"-DSimDifficulty={difficulty}")
        command.append("-DSimDifficultyPairs=0")
    if drone_offset_x is not None:
        command.append(f"-DSimDifficultyDroneOffsetX={drone_offset_x}")
    if reward_audit:
        command.append("-DSimRewardAudit")
    if reward_version != 1:
        command.extend((f"-DSimRewardSchemaVersion={reward_version}", "-DSimRewardPairs=0"))
    if stable_cover:
        command.append("-DSimStableCoverPairs=0")
    (out / "manifest.json").write_text(json.dumps({
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "run_id": run_id, "pair_limit": 1, "world_time_scale": slomo,
        "command": command, "policy": name, "episodes": episodes,
        "scenario_seed_base": scenario_seed, "scenario_jitter_cm": jitter,
        "episode_seed_formula": "base + (episode_id - 1) * 7919",
        "policy_seed": policy_seed, "difficulty": difficulty or "legacy",
        "difficulty_drone_offset_x_cm": drone_offset_x,
        "observation_version": observation_version,
        "reward_schema_version": reward_version,
        "stable_cover": stable_cover or difficulty == "CoverTest",
        "config_sha256": config_sha256,
        "reward_audit": reward_audit,
        "deterministic_policy": name in ("toward_goal", "toward_cover", "cover_heuristic", "cover_then_goal", "trained_ppo"),
        "cover_heuristic_threshold_cm": 1200 if name == "cover_heuristic" else None,
        "checkpoint": str(checkpoint) if name == "trained_ppo" else None,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }, indent=2), encoding="utf-8")
    env = DSimGymEnv(timeout=120, observation_version=observation_version)
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    rng = np.random.default_rng(policy_seed)
    model = None
    if name == "untrained_ppo":
        model = PPO("MlpPolicy", env, seed=policy_seed, device="cpu", verbose=0)
    elif name == "trained_ppo":
        model = PPO.load(str(checkpoint), device="cpu")
    started = time.monotonic()
    sampler = PythonProcessSampler(out / "python_performance_samples.csv")
    sampler.start()
    try:
        with (out / "python_trace.jsonl").open("w", encoding="utf-8", buffering=1) as trace:
            for episode in range(episodes):
                observation, info = env.reset()
                episode_started = time.monotonic()
                reached_cover = False
                trace.write(json.dumps({"event": "reset", "episode": episode + 1,
                                        "observation": observation.tolist(), "info": info}) + "\n")
                while True:
                    if name == "random":
                        action = int(rng.integers(0, 3))
                    elif name == "toward_goal":
                        action = 0
                    elif name == "toward_cover":
                        action = 1
                    elif name == "cover_then_goal":
                        action = 0 if reached_cover else 1
                    elif name == "cover_heuristic":
                        action = 1 if math.hypot(float(observation[2]), float(observation[3])) < 0.12 else 0
                    else:
                        action = int(model.predict(observation, deterministic=name == "trained_ppo")[0])
                    observation, reward, terminated, truncated, info = env.step(action)
                    reached_cover = reached_cover or bool(info.get("cover_reached", False))
                    trace.write(json.dumps({"event": "step", "episode": episode + 1,
                                            "action": action, "observation": observation.tolist(),
                                            "reward": reward, "terminated": terminated,
                                            "truncated": truncated, "info": info,
                                            "wall_seconds_since_reset": time.monotonic() - episode_started}) + "\n")
                    if terminated or truncated:
                        if (episode + 1) % 10 == 0:
                            print(f"{name}: {episode + 1}/{episodes}", flush=True)
                        break
    finally:
        env.close()
        # UE writes the terminal Gym message before flushing its summary CSV.
        # Let the final episode's output finish before stopping the process.
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            summaries = list(out.rglob("episode_summary.csv"))
            if summaries:
                with summaries[0].open(encoding="utf-8") as file:
                    if len(list(csv.DictReader(file))) >= episodes:
                        break
            time.sleep(0.1)
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    wall = time.monotonic() - started
    ue_log = ROOT / "Saved" / "Logs" / f"DSim_Benchmark_{run_id:03d}.log"
    shutil.copy2(ue_log, out / "unreal.log")
    if "[ScenarioDifficulty] Rejected" in ue_log.read_text(encoding="utf-8", errors="replace"):
        raise RuntimeError(f"Invalid scenario placement in {ue_log}")
    summary_file = next(out.rglob("episode_summary.csv"))
    with summary_file.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if len(rows) != episodes:
        raise RuntimeError(f"Expected {episodes} UE summary rows, got {len(rows)}")
    reasons = Counter(row["FinishReason"].split("::")[-1] for row in rows)
    actions = [sum(int(row[column]) for column in ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount"))
               for row in rows]
    distribution = {key: sum(int(row[column]) for row in rows) for key, column in (
        ("TowardGoal", "TowardGoalCount"), ("TowardCover", "TowardCoverCount"),
        ("RandomMove", "RandomMoveCount"))}
    result = {"policy": name, "run_id": run_id, "episodes": episodes, "wall_seconds": wall,
              "steps_per_second": sum(actions) / wall,
              **{reason + "Rate": reasons[reason] / episodes for reason in
                 ("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout")},
              "MeanReward": sum(float(row["TotalReward"]) for row in rows) / episodes,
              "MedianReward": statistics.median(float(row["TotalReward"]) for row in rows),
              "EpisodeLength": sum(actions) / episodes, "action_distribution": distribution}
    audit_text = ue_log.read_text(encoding="utf-8", errors="replace")
    # Other map arenas keep ticking even with DSimPairLimit=1; count arena-0 bot only.
    result["cover_target_selections_pair0"] = audit_text.count("[CoverDecision] bot=BP_ThirdPersonCharacter_C_1 ")
    result["cover_unavailable_count_pair0"] = audit_text.count(
        "[CoverDecision] no overlapping cover bot=BP_ThirdPersonCharacter_C_1")
    trace_rows = [json.loads(line) for line in (out / "python_trace.jsonl").read_text(encoding="utf-8").splitlines()]
    arrivals = [row for row in trace_rows if row["event"] == "step" and row["info"].get("cover_reached")]
    result["cover_reached_count"] = len(arrivals)
    result["mean_wall_seconds_to_first_cover"] = (statistics.mean(min(row["wall_seconds_since_reset"] for row in arrivals
        if row["episode"] == episode) for episode in {row["episode"] for row in arrivals}) if arrivals else None)
    targets = [line.split("target=", 1)[1].split()[0] for line in audit_text.splitlines() if "[CoverTarget] pair=0 " in line]
    result["cover_target_changes"] = sum(left != right for left, right in zip(targets, targets[1:]))
    result["cover_reward_events"] = audit_text.count("[CoverReward] pair=0 ")
    result["repeated_cover_reward_events"] = max(0, result["cover_reward_events"] - len({row["episode"] for row in arrivals}))
    los = []
    for telemetry in out.rglob("telemetry_ep_*.csv"):
        with telemetry.open(encoding="utf-8") as file:
            los.extend(int(row["has_los"]) for row in csv.DictReader(file) if row["has_los"] in ("0", "1"))
    result["drone_los_fraction"] = statistics.mean(los) if los else None
    if not all(math.isfinite(value) for value in (result["MeanReward"], result["EpisodeLength"])):
        raise RuntimeError("Non-finite benchmark result")
    (out / "benchmark_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    sampler.close()
    aggregate(out, json.loads((out / "manifest.json").read_text(encoding="utf-8")), wall,
              complete=True, completion_reason="EvaluationEpisodesReached")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-run", type=int, required=True)
    parser.add_argument("--episodes", type=int, default=50)
    parser.add_argument("--scenario-seed", type=int, required=True)
    parser.add_argument("--policy-seed", type=int, default=7001)
    parser.add_argument("--slomo", type=float, default=10.0)
    parser.add_argument("--jitter", type=float, default=0.0)
    parser.add_argument("--difficulty", choices=("Easy", "Medium", "Hard", "CoverTest"))
    parser.add_argument("--drone-offset-x", type=float)
    parser.add_argument("--observation-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--reward-audit", action="store_true")
    parser.add_argument("--reward-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--stable-cover", action="store_true")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "Saved/Experiments/PPO_Pilot_170/final_model.zip")
    parser.add_argument("--policies", nargs="+", choices=POLICIES, default=POLICIES)
    args = parser.parse_args()
    results = []
    for name in args.policies:
        results.append(run_policy(name, args.first_run + POLICIES.index(name), args.episodes,
                                  args.scenario_seed, args.slomo, args.checkpoint, args.policy_seed,
                                  args.jitter, args.difficulty, args.drone_offset_x,
                                  args.observation_version, args.reward_audit, args.reward_version,
                                  args.stable_cover))
    print(json.dumps(results, indent=2), flush=True)


if __name__ == "__main__":
    main()
