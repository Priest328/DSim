"""Read-only aggregation of the predeclared independent-arena performance Runs."""

import csv
import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path

from final_insights_extract import summarize

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
FIG = OUT / "Figures/independent_parallel_learning"
STATUS = ROOT / "Saved/IndependentParallelStudy/status.json"
PROTOCOL = ROOT / "Python/DSimBridge/configs/independent_parallel_learning_v1.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def write(path, rows):
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def episode_rows(run):
    result = []
    for path in sorted(run.glob("Arena_*/episode_summary.csv")):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            result.extend(csv.DictReader(stream))
    return result


def q_stats(model):
    data = json.loads(model.read_text(encoding="utf-8"))
    tables = [data[key] for key in ("allStates", "qTableA", "qTableB") if key in data]
    return (len(tables), sum(len(table) for table in tables),
            sum(value.get("qValue", 0) != 0 for table in tables for state in table
                for value in state.get("actions", [])))


def make_plots(pairs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = "DejaVu Sans"
    plots = [
        ("total_time", "Повний час серії: послідовно й одночасно", "Час, с",
         "SequentialEndToEndSeconds", "ParallelEndToEndSeconds"),
        ("useful_throughput", "Пропускна здатність незалежних алгоритмів", "Дій / активну с",
         "SequentialActionsPerActiveSecond", "ParallelActionsPerActiveSecond"),
        ("cpu_time", "Процесорний час UE за парними повторами", "Вибірковий CPU-час, с",
         "SequentialSampledUECpuSeconds", "ParallelSampledUECpuSeconds"),
        ("peak_ram", "Пікове споживання RAM UE", "Пікова RAM, МБ",
         "SequentialPeakRamMB", "ParallelPeakRamMB"),
    ]
    for name, title, ylabel, left, right in plots:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        x = range(len(pairs))
        ax.bar([i - .18 for i in x], [float(p[left]) for p in pairs], width=.36,
               label="4 послідовні запуски")
        ax.bar([i + .18 for i in x], [float(p[right]) for p in pairs], width=.36,
               label="4 арени одночасно")
        ax.set_xticks(list(x), [str(p["TrainingSeed"]) for p in pairs])
        ax.set_xlabel("Парний seed навчання")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.legend()
        ax.grid(axis="y", alpha=.25)
        fig.tight_layout()
        for ext in ("png", "svg"):
            fig.savefig(FIG / f"{name}.{ext}", dpi=180)
        plt.close(fig)


def make_timer_plot(timers, pairs):
    import matplotlib.pyplot as plt
    names = ("UWorld_Tick", "DSim_Tick", "BehaviorTreeComponent",
             "FStateTreeExecutionContext::Tick", "Chaos.PF")
    by_run = {(int(r["RunId"]), r["Timer"]): r for r in timers}
    rows = []
    for timer in names:
        for mode in ("sequential", "parallel"):
            ids = ([int(x) for p in pairs for x in p["SequentialRunIds"].split(";")]
                   if mode == "sequential" else [int(p["ParallelRunId"]) for p in pairs])
            total = sum(float(by_run[i, timer]["InclusiveTotalMs"]) for i in ids)
            calls = sum(int(by_run[i, timer]["Calls"]) for i in ids)
            rows.append({"Timer": timer, "Mode": mode, "Calls": calls,
                         "InclusiveMsPerCall": total / calls if calls else None})
    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = range(len(names))
    for offset, mode, label in ((-.18, "sequential", "Послідовно"), (.18, "parallel", "Одночасно")):
        values = [next(r["InclusiveMsPerCall"] for r in rows
                       if r["Timer"] == name and r["Mode"] == mode) for name in names]
        ax.bar([i + offset for i in x], values, width=.36, label=label)
    ax.set_xticks(list(x), names, rotation=20, ha="right")
    ax.set_ylabel("Inclusive тривалість виклику, мс")
    ax.set_title("Доступні таймери Unreal Insights")
    ax.legend()
    ax.grid(axis="y", alpha=.25)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(FIG / f"insights_timers.{ext}", dpi=180)
    plt.close(fig)
    return rows


def main():
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    if status["protocol_sha256"] != sha(PROTOCOL) or len(status["jobs"]) != 15 or any(
            job["state"] != "PASS" for job in status["jobs"]):
        raise RuntimeError("The complete frozen matrix has not passed")
    runs, episodes, checkpoints, timer_rows, frame_rows = [], [], [], [], []
    for job in status["jobs"]:
        run_id = job["run_id"]
        run = ROOT / f"Saved/Experiments/Run_{run_id}"
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
        rows = episode_rows(run)
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(
            encoding="utf-8", errors="replace")
        notifications = re.findall(r"\[BotAgent\] Episode run=(\d+) pair=(\d+) id=(\d+).*?unassignedReward=([-\d.]+)", log)
        logged_keys = [(int(pair), int(episode)) for rid, pair, episode, reward in notifications]
        row_keys = {(int(row["PairIndex"]), int(row["EpisodeId"])) for row in rows}
        if (len(row_keys) != len(rows) or len(logged_keys) != len(set(logged_keys)) or
                not set(logged_keys).issubset(row_keys) or
                any(int(rid) != run_id or abs(float(reward)) > 1e-4
                    for rid, _, _, reward in notifications)):
            raise RuntimeError(f"Run_{run_id}: duplicate, alien or unattributed terminal log")
        missing_terminal_logs = len(row_keys - set(logged_keys))
        outcome = Counter(row["FinishReason"].split("::")[-1] for row in rows)
        models = sorted(run.glob("Arena_*/training_ep_005.json"))
        if len(models) != summary["ActiveArenaCount"]:
            raise RuntimeError(f"Run_{run_id}: incomplete final models")
        all_models = sorted(run.glob("Arena_*/training_ep_*.json"))
        if len(all_models) != len(rows):
            raise RuntimeError(f"Run_{run_id}: incomplete episode checkpoints")
        for model in all_models:
            table_count, states, nonzero = q_stats(model)
            checkpoints.append(dict(RunId=run_id, PairIndex=int(model.parent.name.split("_")[1]),
                                    Episode=int(model.stem.split("_")[-1]), Final=(model in models),
                                    ModelPath=str(model.relative_to(ROOT)), SHA256=sha(model),
                                    Tables=table_count, StateEntries=states, NonzeroQValues=nonzero))
        for row in rows:
            episodes.append({**row, "Mode": "sequential" if job["pair"] is not None else "parallel",
                             "TrainingSeed": job["seed"]})
        active_steps = sum(summary["FixedActiveWorldStepsByPair"])
        runs.append(dict(RunId=run_id, Mode="sequential" if job["pair"] is not None else "parallel",
                         TrainingSeed=job["seed"], PairIndex=job["pair"] if job["pair"] is not None else "all",
                         ActiveArenas=summary["ActiveArenaCount"], NaturalEpisodes=summary["CompletedEpisodes"],
                         ExecutedActions=summary["ExecutedActions"],
                         ActiveWallSeconds=summary["WallSeconds"],
                         EndToEndWallSeconds=job["end_to_end_wall_seconds"],
                         SampledUECpuSeconds=job["sampled_ue_cpu_seconds"],
                         AverageProcessCpuPercent=summary["AverageCpuPercent"],
                         PeakProcessCpuPercent=summary["PeakCpuPercent"],
                         AverageRamMB=summary["AverageRamMB"], PeakRamMB=summary["PeakRamMB"],
                         FixedWorldSteps=summary["FixedWorldSteps"], ActiveArenaSteps=active_steps,
                         SimulatedWorldSeconds=summary["FixedSimulatedSeconds"],
                         GoalReached=outcome["GoalReached"], BotKilledByDrone=outcome["BotKilledByDrone"],
                         DroneCrashed=outcome["DroneCrashed"], Timeout=outcome["Timeout"],
                         EpisodeReturnSum=sum(float(row["TotalReward"]) for row in rows),
                         TerminalLogMissingCount=missing_terminal_logs,
                         SourceGitSHA=summary["GitSHA"], TraceSHA256=job["trace_sha256"],
                         RunSummaryPath=str((run / "run_summary.json").relative_to(ROOT))))
        # DSim_Tick continues briefly after StopExperiment; cap the trace window
        # to the manager's recorded experiment world-step count.
        timers, frame = summarize(run_id, "independent", summary["ActiveArenaCount"],
                                  100, max(1, summary["FixedWorldSteps"] - 100))
        timer_rows.extend(timers)
        frame_rows.append(frame)
    pairs = []
    for group in protocol["run_matrix"]:
        seed = group["seed"]
        sequential = [r for r in runs if r["TrainingSeed"] == seed and r["Mode"] == "sequential"]
        parallel = next(r for r in runs if r["TrainingSeed"] == seed and r["Mode"] == "parallel")
        def total(key):
            return sum(float(r[key]) for r in sequential)
        seq_wall, par_wall = total("EndToEndWallSeconds"), float(parallel["EndToEndWallSeconds"])
        seq_active, par_active = total("ActiveWallSeconds"), float(parallel["ActiveWallSeconds"])
        seq_actions, par_actions = total("ExecutedActions"), float(parallel["ExecutedActions"])
        pairs.append(dict(TrainingSeed=seed,
                          SequentialRunIds=";".join(str(r["RunId"]) for r in sequential),
                          ParallelRunId=parallel["RunId"], NaturalEpisodesEach=20,
                          SequentialEndToEndSeconds=seq_wall, ParallelEndToEndSeconds=par_wall,
                          EndToEndTimeRatio=seq_wall / par_wall,
                          SequentialActiveSeconds=seq_active, ParallelActiveSeconds=par_active,
                          ActiveTimeRatio=seq_active / par_active,
                          SequentialActions=int(seq_actions), ParallelActions=int(par_actions),
                          SequentialActionsPerActiveSecond=seq_actions / seq_active,
                          ParallelActionsPerActiveSecond=par_actions / par_active,
                          SequentialSampledUECpuSeconds=total("SampledUECpuSeconds"),
                          ParallelSampledUECpuSeconds=parallel["SampledUECpuSeconds"],
                          SequentialPeakRamMB=max(r["PeakRamMB"] for r in sequential),
                          ParallelPeakRamMB=parallel["PeakRamMB"],
                          SequentialWorldSteps=int(total("FixedWorldSteps")),
                          ParallelWorldSteps=parallel["FixedWorldSteps"],
                          SequentialArenaSteps=int(total("ActiveArenaSteps")),
                          ParallelArenaSteps=parallel["ActiveArenaSteps"],
                          SequentialGoalReached=int(total("GoalReached")),
                          ParallelGoalReached=parallel["GoalReached"]))
    write(OUT / "INDEPENDENT_PARALLEL_RUNS.csv", runs)
    write(OUT / "SEQUENTIAL_VS_PARALLEL_RESULTS.csv", pairs)
    write(OUT / "INDEPENDENT_PARALLEL_EPISODES.csv", episodes)
    write(OUT / "INDEPENDENT_PARALLEL_CHECKPOINTS.csv", checkpoints)
    write(OUT / "INDEPENDENT_PARALLEL_INSIGHTS_TIMERS.csv", timer_rows)
    write(OUT / "INDEPENDENT_PARALLEL_INSIGHTS_FRAMES.csv", frame_rows)
    make_plots(pairs)
    write(OUT / "INDEPENDENT_PARALLEL_TIMER_COMPARISON.csv", make_timer_plot(timer_rows, pairs))
    ratios = [r["EndToEndTimeRatio"] for r in pairs]
    print(json.dumps({"paired_runs": len(pairs), "run_count": len(runs), "episodes": len(episodes),
                      "mean_time_ratio": statistics.mean(ratios), "range": [min(ratios), max(ratios)]}, indent=2))


if __name__ == "__main__":
    main()
