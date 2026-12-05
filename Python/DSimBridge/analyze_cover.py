"""Derive a cover benchmark chart from immutable per-run outputs."""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
POLICIES = ("toward_goal", "toward_cover", "random", "cover_then_goal")
OFFSETS = {"toward_goal": 1, "toward_cover": 4, "random": 0, "cover_then_goal": 6}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-run", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    runs = {}
    for policy in POLICIES:
        run = ROOT / "Saved" / "Experiments" / f"Run_{args.first_run + OFFSETS[policy]:03d}"
        with next(run.rglob("episode_summary.csv")).open(encoding="utf-8") as file:
            episodes = list(csv.DictReader(file))
        with (run / "benchmark_result.json").open(encoding="utf-8") as file:
            result = json.load(file)
        trace = [json.loads(line) for line in (run / "python_trace.jsonl").read_text(encoding="utf-8").splitlines()]
        cover_steps = set()
        episode_steps = Counter()
        for row in trace:
            if row["event"] == "step":
                key = row["episode"]
                if row["action"] == 1:
                    cover_steps.add((key, episode_steps[key]))
                episode_steps[key] += 1
        switches = 0
        prior = {}
        for line in (run / "unreal.log").read_text(encoding="utf-8", errors="replace").splitlines():
            match = re.search(r"\[CoverTarget\] pair=0 episode=(\d+) step=(\d+) target=(\S+)", line)
            if match:
                episode, step, target = int(match[1]), int(match[2]), match[3]
                if episode in prior and prior[episode] != target and (episode, step) in cover_steps:
                    switches += 1
                prior[episode] = target
        result["target_switches_during_cover_action"] = switches
        runs[policy] = {"run_id": result["run_id"], "result": result, "episodes": episodes,
                        "finish_counts": dict(Counter(row["FinishReason"].split("::")[-1] for row in episodes))}
    (args.output / "analysis.json").write_text(json.dumps(runs, indent=2), encoding="utf-8")

    labels = ["Goal", "Cover", "Random", "Cover→Goal"]
    x = np.arange(len(labels))
    fig, axes = plt.subplots(2, 2, figsize=(11, 8), layout="constrained")
    bottom = np.zeros(4)
    for reason, color in (("GoalReached", "#318a63"), ("BotKilledByDrone", "#c95b5b"),
                          ("Timeout", "#d4a84e"), ("DroneCrashed", "#6488b1")):
        counts = np.array([runs[p]["finish_counts"].get(reason, 0) for p in POLICIES])
        axes[0, 0].bar(x, counts, bottom=bottom, label=reason, color=color)
        bottom += counts
    axes[0, 0].set_title("Episode outcomes")
    axes[0, 0].set_ylabel("Episodes")
    axes[0, 0].legend(fontsize=8)
    axes[0, 1].boxplot([[float(row["TotalReward"]) for row in runs[p]["episodes"]]
                         for p in POLICIES], tick_labels=labels)
    axes[0, 1].set_title("Episode rewards, schema v2")
    axes[0, 1].set_ylabel("Reward")
    axes[1, 0].bar(x, [runs[p]["result"]["drone_los_fraction"] for p in POLICIES], color="#6688aa")
    axes[1, 0].set_title("Drone line of sight, sampled frames")
    axes[1, 0].set_ylabel("Fraction")
    axes[1, 0].set_ylim(0, 1)
    axes[1, 1].bar(x, [runs[p]["result"]["cover_reached_count"] for p in POLICIES], color="#9b78a8")
    axes[1, 1].set_title("Cover arrivals")
    axes[1, 1].set_ylabel("Events")
    for ax in axes.flat:
        ax.set_xticks(x, labels)
        ax.tick_params(axis="x", labelrotation=15)
        ax.grid(axis="y", alpha=0.2)
    fig.savefig(args.output / "cover_benchmark.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
