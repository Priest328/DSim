"""Small explicit entry point over the existing DSim runners.

No mode is selected implicitly. A RunId is never reused.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Saved" / "Experiments"
PAIR = {"episodic_q": 0, "td_q": 1, "sarsa": 2, "double_q": 0}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("preflight", "train", "evaluate", "analyze"))
    parser.add_argument("--algorithm", choices=(*PAIR, "ppo"), required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--eval-run-id", type=int)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--episodes", type=int, default=3)
    parser.add_argument("--steps", type=int, default=1024)
    parser.add_argument("--pairs", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--scenario", choices=("Easy", "Medium", "Hard", "CoverTest"), default="Medium")
    parser.add_argument("--seed", type=int, default=6100)
    parser.add_argument("--time-scale", type=float, default=1.0)
    args = parser.parse_args()
    target = OUT / f"Run_{args.run_id:03d}"
    if args.mode != "analyze" and target.exists():
        parser.error(f"RunId exists: {target}")
    if args.mode in ("preflight", "train"):
        if args.algorithm == "ppo":
            if args.eval_run_id is None or (OUT / f"Run_{args.eval_run_id:03d}").exists():
                parser.error("PPO requires an unused --eval-run-id")
            if args.pairs != 1:
                parser.error("ExecutedActionPPO supports one pair")
            command = [sys.executable, str(Path(__file__).with_name("ppo_smoke.py")),
                       "--train-run", str(args.run_id), "--eval-run", str(args.eval_run_id),
                       "--steps", str(args.steps), "--time-scale", str(args.time_scale),
                       "--train-seed", str(args.seed), "--eval-seed", str(args.seed + 100000)]
        else:
            pair = PAIR[args.algorithm]
            if args.pairs != 1:
                parser.error("Algorithm-specific runs use one pair; use cpp_smoke --all-pairs-rl for throughput")
            command = [sys.executable, str(Path(__file__).with_name("cpp_smoke.py")),
                       "--run-id", str(args.run_id), "--pair-limit", str(pair + 1),
                       "--only-pair", str(pair), "--difficulty", args.scenario,
                       "--difficulty-pairs", str(pair), "--scenario-seed", str(args.seed),
                       "--episodes", str(args.episodes), "--time-scale", str(args.time_scale),
                       "--reward-version", "2", "--save-training",
                       "--timeout", str(max(240, args.episodes * 90))]
            if args.mode == "train":
                command.append("--exact-episode-limit")
            if args.algorithm == "double_q":
                command.append("--double-q")
        subprocess.run(command, cwd=ROOT, check=True)
    elif args.mode == "evaluate":
        if args.algorithm != "ppo" or not args.checkpoint or not args.checkpoint.is_file():
            parser.error("Evaluation currently requires --algorithm ppo and an existing --checkpoint; tabular frozen evaluation is not implemented")
        from benchmark_policies import run_policy
        run_policy("trained_ppo", args.run_id, args.episodes, args.seed, args.time_scale,
                   args.checkpoint, args.seed + 1, 0.0, args.scenario,
                   observation_version=2, reward_version=2)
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
