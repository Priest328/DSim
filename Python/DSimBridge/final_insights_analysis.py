"""Summarize the frozen, independently checked Insights study without editing Runs."""

import csv
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
CONFIG = ROOT / "Python/DSimBridge/configs/unreal_insights_final_parallel_v2.json"


def read(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    timers = read(OUT / "UNREAL_INSIGHTS_FINAL_TIMERS.csv")
    frames = {int(r["RunId"]): r for r in read(OUT / "UNREAL_INSIGHTS_FINAL_FRAMES.csv")}
    by_timer = {(int(r["RunId"]), r["Timer"]): r for r in timers}
    jobs = []
    for group in ("a", "b"):
        spec = config["benchmark_" + group]
        for seed, ids in zip(spec["paired_seeds"], spec["run_ids_by_seed_and_arena"], strict=True):
            for n, id_ in zip((1, 2, 4), ids, strict=True):
                jobs.append((group, seed, n, id_))
    rows = []
    for group, seed, n, id_ in jobs:
        root = ROOT / f"Saved/Experiments/Run_{id_}"
        s = json.loads((root / "run_summary.json").read_text())
        m = json.loads((root / "manifest.json").read_text())
        f = frames[id_]
        steps = int(f["WorldSteps"])
        get = lambda name: float(by_timer[(id_, name)]["InclusiveTotalMs"])
        action_count = int(s["ExecutedActions"])
        row = dict(RunId=id_, Group=group, Seed=seed, Arenas=n, SourceGitSHA=m["git_sha"],
                   SourceSnapshotSHA256=m["source_snapshot_sha256"],
                   TraceSHA256=hashlib.sha256((root/"profile.utrace").read_bytes()).hexdigest(),
                   WorldStepsTotal=s["FixedWorldSteps"], ProfiledWorldSteps=steps,
                   ArenaActiveSteps=sum(s["FixedActiveWorldStepsByPair"]),
                   NaturalEpisodes=s["CompletedEpisodes"] if group == "b" else "NA_scripted_action_boundary",
                   AcceptedActions=action_count, QUpdates=s.get("GlobalQUpdates", 0),
                   PolicyVersions=s.get("PolicyVersion", ""),
                   ActiveWallSeconds=s["WallSeconds"],
                   ActionsPerActiveWallSecond=action_count/s["WallSeconds"],
                   WorldStepsPerActiveWallSecond=s["FixedWorldSteps"]/s["WallSeconds"],
                   PeakRAMMB=s["PeakRamMB"], AverageCPUPercent=s["AverageCpuPercent"],
                   FrameMeanMs=float(by_timer[(id_, "Frame")]["MeanMs"]),
                   FrameP95Ms=float(by_timer[(id_, "Frame")]["P95Ms"]),
                   TimeUpdateAndLimiterMsPerStep=get("FEngineLoop_UpdateTimeAndHandleMaxTickRate")/steps,
                   NonlimiterFrameMsPerStep=float(f["FrameNonlimiterUpperBoundMs"])/steps,
                   WorldTickInclusiveMsPerStep=get("UWorld_Tick")/steps,
                   DSimTickInclusiveMsPerStep=get("DSim_Tick")/steps,
                   StateTreeInclusiveMsPerStep=get("DroneStateTreeComp")/steps,
                   BehaviorTreeInclusiveMsPerStep=get("BehaviorTreeComponent")/steps,
                   ChaosPFTimerPartialMsPerStep=get("Chaos.PF")/steps,
                   NavActorTickPartialMsPerStep=get("RecastNavMesh-Default")/steps,
                   SharedQSyncInclusiveTotalMs=get("DSim_SharedQ_Synchronize"),
                   SharedQApplyInclusiveTotalMs=get("DSim_SharedQ_ApplyUpdates"),
                   SharedQPublishInclusiveTotalMs=get("DSim_SharedQ_PublishPolicy"),
                   SharedQBarrierInclusiveTotalMs=get("DSim_SharedQ_BarrierPhase"),
                   CheckpointInclusiveTotalMs=get("DSim_SharedQ_WriteCheckpoint"))
        rows.append(row)
    write(OUT/"UNREAL_INSIGHTS_FINAL_RUNS.csv", rows)
    overhead = []
    for n, traced, plain in zip((1,2,4), (12200,12201,12202), (12240,12241,12242), strict=True):
        a = next(r for r in rows if r["RunId"] == traced)
        b = json.loads((ROOT/f"Saved/Experiments/Run_{plain}/run_summary.json").read_text())
        same = (a["WorldStepsTotal"] == b["FixedWorldSteps"] and
                a["AcceptedActions"] == b["ExecutedActions"] and
                a["ArenaActiveSteps"] == sum(b["FixedActiveWorldStepsByPair"]))
        digest=lambda id_:hashlib.sha256((ROOT/f"Saved/Experiments/Run_{id_}/step_trace.csv").read_bytes()).hexdigest()
        trace_hash=digest(traced)
        plain_hash=digest(plain)
        overhead.append(dict(Arenas=n, TracedRunId=traced, PlainRunId=plain,
                             SameActionsAndStepCounts=same,
                             TracedStepTraceSHA256=trace_hash, PlainStepTraceSHA256=plain_hash,
                             SamePhysicalStepTrace=trace_hash==plain_hash,
                             TracedActiveWallSeconds=a["ActiveWallSeconds"],
                             PlainActiveWallSeconds=b["WallSeconds"],
                             WallDeltaPercent=100*(a["ActiveWallSeconds"]/b["WallSeconds"]-1),
                             Interpretation="one pair only; noisy, not CPU instrumentation cost"))
    write(OUT/"UNREAL_INSIGHTS_FINAL_OVERHEAD.csv", overhead)
    efficiency=[]
    for group in ("a","b"):
        for n in (1,2,4):
            sample=[r for r in rows if r["Group"]==group and r["Arenas"]==n]
            mean=lambda key:statistics.mean(float(r[key]) for r in sample)
            efficiency.append(dict(Group=group,Arenas=n,IndependentRuns=len(sample),
                MeanActionsPerActiveWallSecond=mean("ActionsPerActiveWallSecond"),
                MinActionsPerActiveWallSecond=min(float(r["ActionsPerActiveWallSecond"]) for r in sample),
                MaxActionsPerActiveWallSecond=max(float(r["ActionsPerActiveWallSecond"]) for r in sample),
                MeanProfiledFrameMs=mean("FrameMeanMs"),MeanNonlimiterFrameMsPerStep=mean("NonlimiterFrameMsPerStep"),
                MeanStateTreeInclusiveMsPerStep=mean("StateTreeInclusiveMsPerStep"),
                MeanBehaviorTreeInclusiveMsPerStep=mean("BehaviorTreeInclusiveMsPerStep"),
                MeanPeakRAMMB=mean("PeakRAMMB"),
                CPUSecondsPerWorldStep="UNAVAILABLE_no_thread_CPU_time",
                TransitionsPerCPUSecond="UNAVAILABLE_no_process_CPU_seconds"))
    write(OUT/"UNREAL_INSIGHTS_FINAL_RESOURCE_EFFICIENCY.csv", efficiency)


if __name__ == "__main__":
    main()
