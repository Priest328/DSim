"""Validate and summarize immutable fixed-action 1/2/4 arena runs."""
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean, stdev

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "Saved/Experiments"
OUT = ROOT / "Saved/ReliabilityValidation/Hybrid/Scaling"
REPEATS = [(9400 + i * 1000, [8103 + i * 3, 8104 + i * 3, 8105 + i * 3]) for i in range(4)]
REPEATS.append((13400, [8115, 8116, 8117]))
T95_DF4 = 2.7764451051977987


def ci95(values):
    if len(values) != 5:
        raise ValueError("Five independent seed-level repetitions required")
    center, sd = mean(values), stdev(values)
    half = T95_DF4 * sd / len(values) ** .5
    return dict(mean=center, sd=sd, ci95_low=center-half, ci95_high=center+half)


def rows(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def read_run(run_id, expected_seed, expected_arenas):
    root = RUNS / f"Run_{run_id}"
    s = json.loads((root / "run_summary.json").read_text())
    m = json.loads((root / "run_metrics.json").read_text())
    cfg = json.loads((root / "manifest.json").read_text())
    if (not s["Complete"] or s["ErrorCount"] or s["ExecutedActions"] != 120 or
            s["FixedStepMismatchCount"] or s["ActiveArenaCount"] != expected_arenas or
            cfg["scenario_seed"] != expected_seed or cfg["git_status"] or
            cfg["fixed_clock_mode"] != "uncapped" or cfg["scripted_policy"] != "TowardGoal" or
            cfg["fixed_action_budgets"] != [120 // expected_arenas] * expected_arenas):
        raise ValueError(f"invalid workload/manifest: {run_id}")
    ticks = s["FixedActiveWorldStepsByPair"]
    sim = s["FixedActiveSimulatedSecondsByPair"]
    episodes = [rows(path) for path in sorted(root.glob("Arena_*/episode_summary.csv"))]
    if len(ticks) != expected_arenas or len(sim) != expected_arenas or len(episodes) != expected_arenas:
        raise ValueError(f"missing arena data: {run_id}")
    outcome = Counter(row["FinishReason"].split("::")[-1] for part in episodes for row in part)
    action_counts = [sum(int(row["ExecutedActions"]) for row in part) for part in episodes]
    episode_seeds = [[int(row["EpisodeSeed"]) for row in part] for part in episodes]
    if sum(map(len, episodes)) != s["CompletedEpisodes"]:
        raise ValueError(f"episode count mismatch: {run_id}")
    return dict(run_id=run_id, seed=expected_seed, arenas=expected_arenas,
                git_sha=cfg["git_sha"], map_sha256=cfg["sha256"]["Content\\Maps\\L_TestMap.umap"],
                actions=120, completed_episodes=s["CompletedEpisodes"], goals=s["GoalReached"],
                bot_killed=s["BotKilledByDrone"], drone_crashed=s["DroneCrashed"], timeouts=s["Timeout"],
                other_terminal_events=s["CompletedEpisodes"]-sum(outcome.values())+sum(
                    count for name, count in outcome.items() if name not in
                    ("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout")),
                world_ticks=s["FixedWorldSteps"], total_arena_ticks=sum(ticks),
                per_arena_ticks=json.dumps(ticks), total_arena_sim_seconds=sum(sim),
                per_arena_sim_seconds=json.dumps(sim),
                per_arena_completed_actions=json.dumps(action_counts),
                per_arena_episode_seeds=json.dumps(episode_seeds),
                active_wall_seconds=s["WallSeconds"], end_to_end_wall_seconds=m["wall_seconds"],
                actions_per_active_second=120/s["WallSeconds"],
                actions_per_end_to_end_second=120/m["wall_seconds"],
                arena_ticks_per_active_second=sum(ticks)/s["WallSeconds"],
                cpu_percent_normalized=s["AverageCpuPercent"], cpu_sample_count=s["SampleCount"],
                average_ue_ram_mb=s["AverageRamMB"], peak_ue_ram_mb=s["PeakRamMB"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data = [read_run(run_id, seed, arenas) for seed, ids in REPEATS
            for arenas, run_id in zip((1, 2, 4), ids)]
    if len({row["git_sha"] for row in data}) != 1 or len({row["map_sha256"] for row in data}) != 1:
        raise ValueError("mixed source or map")
    with (OUT / "scaling_runs.csv").open("w", newline="") as target:
        writer=csv.DictWriter(target, data[0].keys()); writer.writeheader(); writer.writerows(data)
    by_seed = [data[i:i+3] for i in range(0, len(data), 3)]
    paired=[]
    for group in by_seed:
        base=group[0]
        for row in group:
            paired.append(dict(seed=row["seed"], arenas=row["arenas"], run_id=row["run_id"],
                               active_wall_ratio=base["active_wall_seconds"]/row["active_wall_seconds"],
                               end_to_end_wall_ratio=base["end_to_end_wall_seconds"]/row["end_to_end_wall_seconds"],
                               active_parallel_efficiency=base["active_wall_seconds"]/
                                   row["active_wall_seconds"]/row["arenas"]))
    with (OUT / "paired_scaling.csv").open("w", newline="") as target:
        writer=csv.DictWriter(target, paired[0].keys()); writer.writeheader(); writer.writerows(paired)
    statistics={str(n): {field:ci95([row[field] for row in data if row["arenas"]==n]) for field in
                           ("actions_per_active_second", "actions_per_end_to_end_second",
                            "arena_ticks_per_active_second", "cpu_percent_normalized", "peak_ue_ram_mb",
                            "total_arena_ticks", "completed_episodes")} |
                   {field:ci95([row[field] for row in paired if row["arenas"]==n]) for field in
                    ("active_wall_ratio", "end_to_end_wall_ratio", "active_parallel_efficiency")}
                for n in (1,2,4)}
    (OUT / "scaling_statistics.json").write_text(json.dumps({
        "source_sha":data[0]["git_sha"], "map_sha256":data[0]["map_sha256"],
        "repeat_count_per_arena":5,"warmup_run_ids":[8100,8101,8102],
        "cpu_definition":"UE process CPU percent normalized across logical processors",
        "statistics":statistics,
        "warning":"Arena-ticks approximate activity, not equal physics work; outcome mix varies."},indent=2))
    for field,ylabel,filename in (("actions_per_active_second","Accepted actions / active wall second","throughput.png"),
                                   ("active_wall_ratio","Paired active wall ratio T1/TN","speedup.png"),
                                   ("active_parallel_efficiency","Paired ratio / N","efficiency.png"),
                                   ("cpu_percent_normalized","UE CPU % / logical cores","cpu.png"),
                                   ("peak_ue_ram_mb","Peak UE RAM (MB)","memory.png")):
        source=paired if field in paired[0] else data
        fig,ax=plt.subplots(figsize=(6,4))
        for n in (1,2,4):
            y=[row[field] for row in source if row["arenas"]==n]
            ax.scatter([n]*len(y),y,alpha=.5)
            ax.errorbar(n,mean(y),yerr=T95_DF4*stdev(y)/5**.5,fmt="ko",capsize=4)
        ax.set(xlabel="Arena count",ylabel=ylabel,xticks=[1,2,4]);ax.grid(alpha=.3)
        fig.tight_layout();fig.savefig(OUT/filename,dpi=150);plt.close(fig)
    overhead=[]
    for run_id in range(8120,8126):
        root=RUNS/f"Run_{run_id}"
        s=json.loads((root/"run_summary.json").read_text())
        cfg=json.loads((root/"manifest.json").read_text())
        phases=rows(root/"shared_q_barrier_phases.csv")
        waits=rows(root/"shared_q_barriers.csv")
        if not s["Complete"] or s["ErrorCount"] or len(phases)!=s["BarrierCount"]:
            raise ValueError(f"invalid barrier accounting: {run_id}")
        final_version=max(int(row["PolicyVersion"]) for row in waits)
        overhead.append(dict(run_id=run_id,arenas=s["ActiveArenaCount"],mode=cfg["fixed_clock_mode"],
                             episodes=s["CompletedEpisodes"],actions=s["ExecutedActions"],
                             barriers=s["BarrierCount"],active_wall_seconds=s["WallSeconds"],
                             core_update_seconds=sum(float(p["CoreUpdateSeconds"]) for p in phases),
                             lifecycle_log_seconds=sum(float(p["CommitLifecycleLogSeconds"]) for p in phases),
                             checkpoint_write_seconds=sum(float(p["CheckpointWriteSeconds"]) for p in phases),
                             distribution_schedule_seconds=sum(float(p["PolicyDistributionAndSchedulingSeconds"]) for p in phases),
                             total_barrier_seconds=sum(float(p["TotalBarrierSeconds"]) for p in phases),
                             cumulative_pair_wait_seconds=sum(float(p["PairWaitingWallSeconds"]) for p in waits if int(p["PolicyVersion"])==final_version)))
    with (OUT/"shared_q_overhead.csv").open("w",newline="") as target:
        writer=csv.DictWriter(target,overhead[0].keys());writer.writeheader();writer.writerows(overhead)
    fig,ax=plt.subplots(figsize=(7,4))
    for n in (1,2,4):
        for row in overhead:
            if row["arenas"]==n:
                ax.scatter(n,row["total_barrier_seconds"]*1000,
                           marker="o" if row["mode"]=="paced" else "x",
                           color="tab:blue" if row["mode"]=="paced" else "tab:orange")
    ax.set(xlabel="Arena count",ylabel="Total measured barrier phases (ms)",xticks=[1,2,4])
    ax.grid(alpha=.3);fig.tight_layout();fig.savefig(OUT/"barrier_overhead.png",dpi=150);plt.close(fig)
    learning=[]
    for run_id in (8143,8144,8145):
        root=RUNS/f"Run_{run_id}"
        s=json.loads((root/"run_summary.json").read_text())
        cfg=json.loads((root/"manifest.json").read_text())
        if not s["Complete"] or s["ErrorCount"] or s["GlobalQUpdates"]!=s["ExecutedActions"]:
            raise ValueError(f"training incomplete: {run_id}")
        episode_rows=rows(next(root.glob("Arena_*/episode_summary.csv")))
        for row in episode_rows:
            learning.append(dict(run_id=run_id,training_seed=cfg["scenario_seed"],
                                 episode=int(row["EpisodeId"]),episode_seed=int(row["EpisodeSeed"]),
                                 outcome=row["FinishReason"].split("::")[-1],reward=float(row["TotalReward"]),
                                 simulated_duration_seconds=float(row["EpisodeDuration"]),
                                 executed_actions=int(row["ExecutedActions"])))
    with (OUT/"medium_learning_pilot.csv").open("w",newline="") as target:
        writer=csv.DictWriter(target,learning[0].keys());writer.writeheader();writer.writerows(learning)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for run_id in (8143,8144,8145):
        segment=[row for row in learning if row["run_id"]==run_id]
        for ax,field in zip(axes,("reward","simulated_duration_seconds")):
            ax.plot([row["episode"] for row in segment],[row[field] for row in segment],"o-",label=str(run_id))
    axes[0].set(xlabel="Training episode",ylabel="Episode reward")
    axes[1].set(xlabel="Training episode",ylabel="Simulated duration (s)")
    for ax in axes:ax.grid(alpha=.3);ax.legend()
    fig.tight_layout();fig.savefig(OUT/"medium_learning_pilot.png",dpi=150);plt.close(fig)
    evaluations=[]
    for run_id,model in ((8150,"untrained"),(8151,"8143"),(8152,"8144"),(8153,"8145")):
        root=RUNS/f"Run_{run_id}"
        s=json.loads((root/"run_summary.json").read_text())
        episode_rows=rows(next(root.glob("Arena_*/episode_summary.csv")))
        if (not s["Complete"] or s["ErrorCount"] or s["GlobalQUpdates"]!=0 or
                s["InitialQHashSHA1"]!=s["FinalQHashSHA1"] or len(episode_rows)!=5):
            raise ValueError(f"frozen evaluation invalid: {run_id}")
        evaluations.append(dict(run_id=run_id,model=model,episodes=5,
                                episode_seeds=json.dumps([int(row["EpisodeSeed"]) for row in episode_rows]),
                                goals=s["GoalReached"],deaths=s["BotKilledByDrone"],
                                mean_reward=mean(float(row["TotalReward"]) for row in episode_rows),
                                mean_simulated_duration=mean(float(row["EpisodeDuration"]) for row in episode_rows),
                                executed_actions=s["ExecutedActions"],
                                toward_goal=sum(int(row["TowardGoalCount"]) for row in episode_rows),
                                toward_cover=sum(int(row["TowardCoverCount"]) for row in episode_rows),
                                random_move=sum(int(row["RandomMoveCount"]) for row in episode_rows),
                                q_hash=s["FinalQHashSHA1"]))
    if len({row["episode_seeds"] for row in evaluations})!=1:
        raise ValueError("holdout seed mismatch")
    with (OUT/"medium_frozen_evaluation.csv").open("w",newline="") as target:
        writer=csv.DictWriter(target,evaluations[0].keys());writer.writeheader();writer.writerows(evaluations)
    print(OUT)


if __name__ == "__main__":
    main()
