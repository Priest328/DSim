"""Derive cover, pursuit, and reward diagnostics without modifying raw UE runs."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN_OFFSETS = {"toward_goal": 1, "toward_cover": 4, "random": 0,
               "cover_heuristic": 5, "trained_ppo": 3}
START = re.compile(r"\[ScenarioSeed\] run=(\d+) pair=0 episode=(\d+)")
COVER = re.compile(r"\[CoverDecision\] bot=BP_ThirdPersonCharacter_C_1 cover=(\S+).*?"
                   r"cover_location=X=([\d.\-]+) Y=([\d.\-]+).*?"
                   r"distance_to_cover=([\d.\-]+) distance_to_drone=([\d.\-]+)")


def load_run(policy: str, run_id: int) -> dict:
    folder = ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}"
    benchmark = json.loads((folder / "benchmark_result.json").read_text(encoding="utf-8"))
    summary = next(folder.rglob("episode_summary.csv"))
    with summary.open(encoding="utf-8") as file:
        episodes = list(csv.DictReader(file))
    trace = [json.loads(row) for row in (folder / "python_trace.jsonl").read_text(encoding="utf-8").splitlines()]
    resets = [row["observation"] for row in trace if row["event"] == "reset"]
    log = ROOT / "Saved" / "Logs" / f"DSim_Benchmark_{run_id:03d}.log"
    selected = defaultdict(list)
    unavailable = Counter()
    current_episode = None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        start = START.search(line)
        if start and int(start.group(1)) == run_id:
            current_episode = int(start.group(2))
        if current_episode is None:
            continue
        match = COVER.search(line)
        if match:
            selected[current_episode].append({"name": match.group(1),
                "xy": (float(match.group(2)), float(match.group(3))),
                "cover_cm": float(match.group(4)), "drone_cm": float(match.group(5))})
        elif "[CoverDecision] no overlapping cover bot=BP_ThirdPersonCharacter_C_1" in line:
            unavailable[current_episode] += 1
    telemetry = {}
    for row in episodes:
        episode = int(row["EpisodeId"])
        path = next(folder.rglob(f"telemetry_ep_{episode:03d}.csv"))
        with path.open(encoding="utf-8") as file:
            telemetry[episode] = list(csv.DictReader(file))
    selected_rows = [item for values in selected.values() for item in values]
    reached = {}
    first_reached = {}
    first_min_distance = {}
    los = []
    closest = []
    for episode, frames in telemetry.items():
        points = [(float(frame["target_x"]), float(frame["target_y"])) for frame in frames]
        targets = {tuple(item["xy"]) for item in selected[episode]}
        reached[episode] = sum(min(math.dist(point, target) for point in points) <= 300
                               for target in targets)
        if selected[episode]:
            first_target = selected[episode][0]["xy"]
            first_min_distance[episode] = min(math.dist(point, first_target) for point in points)
            first_reached[episode] = first_min_distance[episode] <= 300
        los.extend(int(frame["has_los"]) for frame in frames)
        closest.append(min(float(frame["distance_to_target"]) for frame in frames))
    drone_changes = []
    goal_changes = []
    reward_positive = 0
    prior = None
    for row in trace:
        if row["event"] == "reset":
            prior = row["observation"]
        else:
            if row["action"] == 1 and row["info"].get("action_executed", True):
                before = math.hypot(prior[2], prior[3]) * 10000
                after = math.hypot(row["observation"][2], row["observation"][3]) * 10000
                drone_changes.append(after - before)
                goal_changes.append((math.hypot(row["observation"][0], row["observation"][1]) -
                                     math.hypot(prior[0], prior[1])) * 10000)
            reward_positive += row["reward"] > 0.1
            prior = row["observation"]
    totals = [float(row["TotalReward"]) for row in episodes]
    return {"policy": policy, "run_id": run_id, "benchmark": benchmark, "reset_observations": resets,
            "cover_selections_pair0": len(selected_rows), "cover_unavailable_pair0": sum(unavailable.values()),
            "selection_distance_cm_mean": mean([item["cover_cm"] for item in selected_rows]) if selected_rows else None,
            "selection_distance_cm_max": max([item["cover_cm"] for item in selected_rows], default=None),
            "selection_drone_distance_cm_mean": mean([item["drone_cm"] for item in selected_rows]) if selected_rows else None,
            "cover_target_switches_pair0": sum(sum(a["name"] != b["name"] for a, b in zip(items, items[1:]))
                                               for items in selected.values()),
            "unique_targets_per_episode_mean": mean([len({item["name"] for item in selected[n]})
                                                     for n in range(1, len(episodes) + 1)]),
            "selected_targets_reached_within_300cm": sum(reached.values()),
            "episodes_reaching_selected_target": sum(value > 0 for value in reached.values()),
            "first_selected_target_reached_episodes": sum(first_reached.values()),
            "first_selected_target_min_distance_cm_mean": mean(first_min_distance.values()) if first_min_distance else None,
            "los_frame_fraction": mean(los), "mean_min_drone_distance_cm": mean(closest),
            "cover_action_drone_distance_delta_cm_median": median(drone_changes) if drone_changes else None,
            "cover_action_drone_distance_delta_cm_mean": mean(drone_changes) if drone_changes else None,
            "cover_action_goal_distance_delta_cm_mean": mean(goal_changes) if goal_changes else None,
            "cover_actions_increasing_goal_distance_fraction":
                mean(change > 0 for change in goal_changes) if goal_changes else None,
            "positive_step_rewards_over_0_1": reward_positive,
            "episode_rewards": totals,
            "episode_reasons": [row["FinishReason"].split("::")[-1] for row in episodes],
            "episode_lengths": [sum(int(row[key]) for key in
                                    ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount")) for row in episodes],
            "selected_targets_by_episode": {str(key): [item["name"] for item in value]
                                            for key, value in selected.items()}}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-run", type=int, default=300)
    parser.add_argument("--output", type=Path, default=ROOT / "Saved/Experiments/Medium_300_Analysis")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    args.output.mkdir(parents=True)
    data = {policy: load_run(policy, args.first_run + offset) for policy, offset in RUN_OFFSETS.items()}
    first = data["toward_goal"]["reset_observations"]
    if len(first) != 20 or any(item["reset_observations"] != first for item in data.values()):
        raise RuntimeError("Policies did not start from matching observations")
    for item in data.values():
        if not np.isfinite(np.asarray(item["reset_observations"], dtype=np.float32)).all():
            raise RuntimeError("Non-finite reset observation")
        item["paired_reset_observations_match"] = True
        del item["reset_observations"]
    (args.output / "analysis.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    names = list(data)
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    x = np.arange(len(names))
    axes[0, 0].bar(x, [data[n]["benchmark"]["GoalReachedRate"] for n in names], label="Goal")
    axes[0, 0].bar(x, [data[n]["benchmark"]["BotKilledByDroneRate"] for n in names],
                   bottom=[data[n]["benchmark"]["GoalReachedRate"] for n in names], label="Killed")
    axes[0, 0].bar(x, [data[n]["benchmark"]["TimeoutRate"] for n in names],
                   bottom=[data[n]["benchmark"]["GoalReachedRate"] + data[n]["benchmark"]["BotKilledByDroneRate"]
                           for n in names], label="Timeout")
    axes[0, 0].set(title="Terminal outcomes, 20 episodes", ylabel="Fraction", ylim=(0, 1.05))
    axes[0, 0].legend()
    axes[0, 1].boxplot([data[n]["episode_rewards"] for n in names], tick_labels=names)
    axes[0, 1].set(title="Episode reward (outliers retained)", ylabel="Reward")
    axes[1, 0].bar(x, [data[n]["episodes_reaching_selected_target"] for n in names])
    axes[1, 0].set(title="Episodes approaching a selected cover center within 300 cm", ylabel="Episodes")
    axes[1, 1].bar(x, [data[n]["los_frame_fraction"] for n in names])
    axes[1, 1].set(title="Drone line-of-sight fraction of telemetry frames", ylabel="Fraction", ylim=(0, 1.05))
    for axis in axes.flat:
        axis.set_xticks(x, names, rotation=25, ha="right")
    fig.tight_layout()
    fig.savefig(args.output / "medium_policy_diagnostics.png", dpi=160)
    plt.close(fig)
    print(json.dumps({key: {k: v for k, v in item.items() if k not in
                               ("episode_rewards", "episode_reasons", "episode_lengths", "selected_targets_by_episode")}
                      for key, item in data.items()}, indent=2))


if __name__ == "__main__":
    main()
