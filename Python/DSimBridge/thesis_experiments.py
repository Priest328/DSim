"""Small explicit entry point over the existing DSim runners.

No mode is selected implicitly. A RunId is never reused.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Saved" / "Experiments"
DEFAULT_CONFIG = Path(__file__).with_name("configs") / "thesis_final_v1.json"
PAIR = {"episodic_q": 0, "td_q": 1, "sarsa": 2, "double_q": 0}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("preflight", "train", "evaluate", "analyze"))
    parser.add_argument("--algorithm", choices=(*PAIR, "ppo"), required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--eval-run-id", type=int)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--q-table", type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--episodes", type=int)
    parser.add_argument("--steps", type=int)
    parser.add_argument("--pairs", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--scenario", choices=("Easy", "Medium", "Hard", "CoverTest"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--time-scale", type=float)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    version2 = config["config_version"] == "thesis_final_v2"
    pair_map = {key: 0 for key in PAIR} if version2 else PAIR
    if config["config_version"] not in ("thesis_final_v1", "thesis_final_v2") or config["ue_version"] != "5.8":
        parser.error("Unsupported experiment config")
    if config["reward_schema_version"] != 2 or config["ppo_observation_version"] != 2 or config["stable_cover_pairs"] != [0]:
        parser.error("Runner requires Reward v2, Observation v2 and stable cover on pair 0")
    if not config.get("seeded_training_rng") or not config.get("parallel_seed_interleave"):
        parser.error("Final experiments require independent training RNG and interleaved scenario seeds")
    if config.get("algorithm_pair_indices") != {**pair_map, "ppo": 0} or config.get("tabular_settings") != {
        "learning_rate": 0.3, "discount_factor": 0.95, "epsilon_start": 0.2,
        "epsilon_min": 0.05, "epsilon_decay": 0.99, "sections": 100, "lanes": 25,
        "lane_half_width_cm": 8000, "state_representation": "TwoD"
    }:
        parser.error("Tabular settings differ from the audited map configuration")
    if config["episode_timeout_seconds"] != 65 or config["ppo_settings"] != {
        "policy": "MlpPolicy", "n_steps": 256, "batch_size": 64, "device": "cpu", "collector": "ExecutedActionPPO"
    }:
        parser.error("Runner does not implement the requested timeout or PPO settings")
    if config["ppo_checkpoint_interval_valid_steps"] < 256 or config["ppo_checkpoint_interval_valid_steps"] % 256:
        parser.error("Checkpoint interval must align with 256-step PPO rollouts")
    if args.mode == "train" and config["status"] != "frozen":
        parser.error("Final training requires a frozen, validated config")
    actual_map_hash = hashlib.sha256((ROOT / "Content/Maps/L_TestMap.umap").read_bytes()).hexdigest()
    config_hash = hashlib.sha256(args.config.read_bytes()).hexdigest()
    if actual_map_hash != config["map_sha256"]:
        parser.error("Map hash differs from frozen config")
    base = config["base_implementation_git_sha"]
    if subprocess.run(["git", "merge-base", "--is-ancestor", base, "HEAD"], cwd=ROOT).returncode:
        parser.error("Current code is not based on the configured implementation")
    args.scenario = args.scenario or config["scenario"]
    args.time_scale = config["time_scale"] if args.time_scale is None else args.time_scale
    args.seed = (config["evaluation_seed_bases"] if args.mode == "evaluate" else
                 config["tabular_training_seeds"] if args.algorithm != "ppo" else
                 config["ppo_training_seeds"])[0] if args.seed is None else args.seed
    args.episodes = args.episodes if args.episodes is not None else (
        config["planned_budgets"]["tabular_episodes_per_seed"] if args.mode == "train" and args.algorithm != "ppo" else
        config["planned_budgets"]["evaluation_episodes_per_policy"] if args.mode == "evaluate" else 3)
    args.steps = args.steps if args.steps is not None else (
        config["planned_budgets"]["ppo_valid_transitions_per_seed"] if args.mode == "train" else 1024)
    if args.episodes < 1 or args.steps < 1:
        parser.error("Episodes and steps must be positive")
    if args.mode in ("train", "evaluate") and (args.scenario != config["scenario"] or args.time_scale != config["time_scale"]):
        parser.error("Training/evaluation scenario and time scale must match frozen config")
    if args.mode == "train" and args.seed not in config["tabular_training_seeds" if args.algorithm != "ppo" else "ppo_training_seeds"]:
        parser.error("Training seed is outside frozen config")
    if args.mode == "evaluate" and args.seed not in config["evaluation_seed_bases"]:
        parser.error("Evaluation seed is outside frozen config")
    target = OUT / f"Run_{args.run_id:03d}"
    if args.mode != "analyze" and target.exists():
        parser.error(f"RunId exists: {target}")
    if args.mode in ("preflight", "train"):
        if args.algorithm == "ppo":
            if args.mode == "preflight" and (args.eval_run_id is None or (OUT / f"Run_{args.eval_run_id:03d}").exists()):
                parser.error("PPO preflight requires an unused --eval-run-id")
            if args.pairs != 1:
                parser.error("ExecutedActionPPO supports one pair")
            command = [sys.executable, str(Path(__file__).with_name("ppo_smoke.py")),
                       "--train-run", str(args.run_id),
                       "--steps", str(args.steps), "--time-scale", str(args.time_scale),
                       "--train-seed", str(args.seed), "--eval-seed", str(config["evaluation_seed_bases"][0]),
                       "--config-sha256", config_hash,
                       "--checkpoint-every", str(config["ppo_checkpoint_interval_valid_steps"])]
            command.extend(("--train-only",) if args.mode == "train" else ("--eval-run", str(args.eval_run_id)))
        else:
            pair = pair_map[args.algorithm]
            if args.pairs != 1:
                parser.error("Algorithm-specific runs use one pair; use cpp_smoke --all-pairs-rl for throughput")
            command = [sys.executable, str(Path(__file__).with_name("cpp_smoke.py")),
                       "--run-id", str(args.run_id), "--pair-limit", str(pair + 1),
                       "--only-pair", str(pair), "--difficulty", args.scenario,
                       "--difficulty-pairs", str(pair), "--scenario-seed", str(args.seed),
                       "--episodes", str(args.episodes), "--time-scale", str(args.time_scale),
                       "--reward-version", "2", "--save-training",
                       "--stable-cover", "--seeded-training-rng", "--parallel-seed-interleave", "--config-sha256", config_hash,
                       "--timeout", str(max(240, args.episodes * 90))]
            if args.mode == "train":
                command.append("--exact-episode-limit")
            if version2:
                command.extend(("--algorithm-source", str(list(PAIR).index(args.algorithm))))
            elif args.algorithm == "double_q":
                command.append("--double-q")
        subprocess.run(command, cwd=ROOT, check=True)
    elif args.mode == "evaluate":
        if args.algorithm == "ppo":
            if not args.checkpoint or not args.checkpoint.is_file():
                parser.error("PPO evaluation requires an existing --checkpoint")
            from benchmark_policies import run_policy
            run_policy("trained_ppo", args.run_id, args.episodes, args.seed, args.time_scale,
                       args.checkpoint, args.seed + 1, 0.0, args.scenario,
                       observation_version=2, reward_version=2, stable_cover=True,
                       config_sha256=config_hash)
        else:
            if not args.q_table or not args.q_table.is_file():
                parser.error("Tabular evaluation requires an existing --q-table")
            pair = pair_map[args.algorithm]
            command = [sys.executable, str(Path(__file__).with_name("cpp_smoke.py")),
                       "--run-id", str(args.run_id), "--pair-limit", str(pair + 1),
                       "--only-pair", str(pair), "--difficulty", args.scenario,
                       "--difficulty-pairs", str(pair), "--scenario-seed", str(args.seed),
                       "--episodes", str(args.episodes), "--time-scale", str(args.time_scale),
                       "--reward-version", "2", "--stable-cover", "--seeded-training-rng",
                       "--parallel-seed-interleave", "--exact-episode-limit", "--config-sha256", config_hash,
                       "--evaluation-table", str(args.q_table.resolve()),
                       "--timeout", str(max(240, args.episodes * 90))]
            if version2:
                command.extend(("--algorithm-source", str(list(PAIR).index(args.algorithm))))
            elif args.algorithm == "double_q":
                command.append("--double-q")
            subprocess.run(command, cwd=ROOT, check=True)
    else:
        rows = []
        for path in target.rglob("episode_summary.csv"):
            with path.open(encoding="utf-8") as file:
                rows.extend(csv.DictReader(file))
        if not rows:
            parser.error(f"No episode summaries in {target}")
        counts = {}
        for row in rows:
            counts[row["FinishReason"]] = counts.get(row["FinishReason"], 0) + 1
        print(json.dumps({"run_id": args.run_id, "episodes": len(rows), "finish_reasons": counts}, indent=2))


if __name__ == "__main__":
    main()
