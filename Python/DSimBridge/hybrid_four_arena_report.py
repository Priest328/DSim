"""Summarize existing Phase 6C.1 paired runs without modifying raw artifacts."""
import csv
import json
from pathlib import Path
from statistics import mean, stdev

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "Saved" / "Experiments"
OUT = ROOT / "Saved" / "ReliabilityValidation" / "Hybrid" / "FourArena"


def interval(values):
    if len(values) < 2:
        return [mean(values), None, None, None]
    center, sd = mean(values), stdev(values)
    # Student-t two-sided 95% critical value for five independent pairs (df=4).
    if len(values) != 5:
        raise ValueError("CI implementation requires exactly five paired seeds")
    half = 2.7764451051977987 * sd / len(values) ** .5
    return [center, sd, center - half, center + half]


def run_row(run_id):
    root = RUNS / f"Run_{run_id}"
    summary = json.loads((root / "run_summary.json").read_text())
    metrics = json.loads((root / "run_metrics.json").read_text())
    manifest = json.loads((root / "manifest.json").read_text())
    with (root / "shared_q_barriers.csv").open(newline="") as source:
        barriers = list(csv.DictReader(source))
    final = [row for row in barriers if int(row["PolicyVersion"]) == summary["PolicyVersion"]]
    actions = summary["ExecutedActions"]
    wall = summary["WallSeconds"]
    if not summary["Complete"] or summary["ErrorCount"] or actions != summary["GlobalQUpdates"]:
        raise ValueError(f"incomplete run {run_id}")
    return dict(run_id=run_id, seed=manifest["scenario_seed"], mode=manifest["fixed_clock_mode"],
                arenas=summary["ActiveArenaCount"], episodes=summary["CompletedEpisodes"],
                actions=actions, updates=summary["GlobalQUpdates"], world_steps=summary["FixedWorldSteps"],
                simulated_seconds=summary["FixedSimulatedSeconds"], active_wall_seconds=wall,
                end_to_end_wall_seconds=metrics["wall_seconds"], actions_per_active_second=actions / wall,
                simulated_seconds_per_active_second=summary["FixedSimulatedSeconds"] / wall,
                cpu_percent_normalized=summary["AverageCpuPercent"], peak_ue_ram_mb=summary["PeakRamMB"],
                barrier_count=summary["BarrierCount"], barrier_core_seconds=summary["BarrierWallSeconds"],
                pair_actions=json.dumps(summary["SynchronizedQAcceptedActionsByPair"]),
                pair_updates=json.dumps(summary["SynchronizedQCommittedUpdatesByPair"]),
                final_pair_wait_seconds=json.dumps([float(row["PairWaitingWallSeconds"]) for row in final]),
                git_sha=manifest["git_sha"], map_sha256=manifest["sha256"]["Content\\Maps\\L_TestMap.umap"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [run_row(run_id) for run_id in range(8010, 8020)]
    with (OUT / "four_arena_runs.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    paired = []
    for left, right in zip(rows[::2], rows[1::2]):
        if (left["seed"], left["actions"], left["episodes"], left["world_steps"]) != (
                right["seed"], right["actions"], right["episodes"], right["world_steps"]):
            raise ValueError(f"work mismatch {left['run_id']}/{right['run_id']}")
        audit = json.loads((ROOT / "Saved/ReliabilityValidation/Hybrid" /
                            f"numerical_{left['run_id']}_{right['run_id']}.json").read_text())
        if not audit["numerical_policy_equivalence"] or not audit["frozen_evaluation"]["match"]:
            raise ValueError(f"contract failure {left['run_id']}/{right['run_id']}")
        paired.append(dict(seed=left["seed"], paced_run=left["run_id"], uncapped_run=right["run_id"],
                           actions=left["actions"], episodes=left["episodes"],
                           active_wall_ratio=left["active_wall_seconds"] / right["active_wall_seconds"],
                           end_to_end_wall_ratio=left["end_to_end_wall_seconds"] / right["end_to_end_wall_seconds"],
                           max_abs_q_difference=audit["q"]["max_absolute_q_difference"],
                           exact_q_hash_equal=audit["exact_final_hash_equal"],
                           greedy_agreement=audit["q"]["greedy_agreement"],
                           tested_states=audit["q"]["tested_states"]))
    with (OUT / "four_arena_pairs.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, paired[0].keys()); writer.writeheader(); writer.writerows(paired)
    stats = {key: interval([row[key] for row in paired]) for key in
             ("active_wall_ratio", "end_to_end_wall_ratio")}
    (OUT / "four_arena_statistics.json").write_text(json.dumps({
        "pair_count": len(paired), "ratio_mean_sd_ci95": stats,
        "cpu_definition": "UE process CPU percent normalized by logical processors",
        "warning": "Short GoalOnly runs; results do not establish learning gain or scaling speedup."}, indent=2))
    seeds = [row["seed"] for row in paired]
    for field, ylabel, filename in (("actions_per_active_second", "Accepted actions / active wall second", "throughput.png"),
                                    ("cpu_percent_normalized", "UE CPU % / logical processors", "cpu.png"),
                                    ("peak_ue_ram_mb", "Peak UE RAM (MB)", "memory.png")):
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.plot(seeds, [row[field] for row in rows[::2]], "o-", label="paced")
        ax.plot(seeds, [row[field] for row in rows[1::2]], "o-", label="uncapped")
        ax.set(xlabel="Training seed", ylabel=ylabel); ax.legend(); ax.grid(alpha=.3)
        fig.tight_layout(); fig.savefig(OUT / filename, dpi=150); plt.close(fig)
    scripted = []
    for run_id in (8032, 8033, 8034):
        root = RUNS / f"Run_{run_id}"
        summary = json.loads((root / "run_summary.json").read_text())
        metrics = json.loads((root / "run_metrics.json").read_text())
        manifest = json.loads((root / "manifest.json").read_text())
        if not summary["Complete"] or summary["ErrorCount"] or summary["ExecutedActions"] != 120:
            raise ValueError(f"scripted workload incomplete: {run_id}")
        scripted.append(dict(run_id=run_id, arenas=summary["ActiveArenaCount"],
                             git_sha=manifest["git_sha"], actions=summary["ExecutedActions"],
                             completed_episodes=summary["CompletedEpisodes"], goals=summary["GoalReached"],
                             world_steps=summary["FixedWorldSteps"],
                             world_simulated_seconds=summary["FixedSimulatedSeconds"],
                             active_wall_seconds=summary["WallSeconds"],
                             end_to_end_wall_seconds=metrics["wall_seconds"],
                             actions_per_active_second=120 / summary["WallSeconds"],
                             cpu_percent_normalized=summary["AverageCpuPercent"],
                             peak_ue_ram_mb=summary["PeakRamMB"]))
    with (OUT / "scripted_1_2_4.csv").open("w", newline="") as target:
        writer = csv.DictWriter(target, scripted[0].keys()); writer.writeheader(); writer.writerows(scripted)
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.5))
    for ax, field, ylabel in zip(axes, ("actions_per_active_second", "cpu_percent_normalized", "peak_ue_ram_mb"),
                                 ("Actions / active s", "UE CPU % / logical cores", "Peak UE RAM (MB)")):
        ax.plot([row["arenas"] for row in scripted], [row[field] for row in scripted], "o-")
        ax.set(xlabel="Arena count", ylabel=ylabel, xticks=[1, 2, 4]); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "scripted_scaling.png", dpi=150); plt.close(fig)
    print(json.dumps({"output": str(OUT), "pair_count": len(paired), "ratio_stats": stats}, indent=2))


if __name__ == "__main__":
    main()
