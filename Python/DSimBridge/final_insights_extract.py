"""Read-only export and summary of CPU events in DSim Insights traces."""

import argparse
import bisect
import csv
import json
import statistics
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INSIGHTS = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealInsights.exe")
RAW = ROOT / "Saved/ThesisInsightsFinal/InsightsExports"
OUT = ROOT / "ThesisDelivery"
SELECT = (
    "Frame", "FEngineLoop_UpdateTimeAndHandleMaxTickRate", "Tick_Engine", "UWorld_Tick",
    "DSim_Tick", "DSim_Observe", "DSim_RequestAction", "DSim_SubmitAction",
    "DSim_PublishTransition", "DSim_CompleteTransition", "DSim_GetCoverTarget",
    "DSim_CoverPathQuery", "DSim_SharedQ_ManagerSelect", "DSim_SharedQ_CollectTransition",
    "DSim_SharedQ_BarrierPhase", "DSim_SharedQ_SelectAction", "DSim_SharedQ_Record",
    "DSim_SharedQ_Synchronize", "DSim_SharedQ_ApplyUpdates", "DSim_SharedQ_PublishPolicy",
    "DSim_SharedQ_WriteCheckpoint", "DroneStateTreeComp", "BehaviorTreeComponent",
    "FStateTreeExecutionContext::Tick", "Chaos.PF", "RecastNavMesh-Default",
)


def export(run_id):
    source = ROOT / f"Saved/Experiments/Run_{run_id}/profile.utrace"
    if not source.is_file():
        raise FileNotFoundError(source)
    dest = RAW / f"Run_{run_id}"
    dest.mkdir(parents=True, exist_ok=True)
    if all((dest / name).is_file() for name in ("timers.csv", "events.csv", "threads.csv")):
        return dest
    lines = [f"TimingInsights.ExportThreads {dest.as_posix()}/threads.csv",
             f"TimingInsights.ExportTimers {dest.as_posix()}/timers.csv",
             f"TimingInsights.ExportTimingEvents {dest.as_posix()}/events.csv -threads=GameThread -timers=*"]
    rsp = dest / "export.rsp"
    rsp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # UnrealInsights is a Windows GUI executable; PowerShell waits for completion.
    command = (f"$p=Start-Process -FilePath '{INSIGHTS}' -ArgumentList "
               f"@('-OpenTraceFile={source}','-AutoQuit','-NoUI',"
               f"'-ExecOnAnalysisCompleteCmd=@={rsp}') -WindowStyle Hidden -Wait -PassThru; exit $p.ExitCode")
    subprocess.run(["powershell", "-NoProfile", "-Command", command], check=True,
                   stdout=(dest / "export.log").open("w"), stderr=subprocess.STDOUT)
    for name in ("timers.csv", "events.csv", "threads.csv"):
        if not (dest / name).is_file():
            raise RuntimeError(f"Insights did not export {name} for Run_{run_id}")
    return dest


def percentile(values, fraction):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s)-1, int((len(s)-1)*fraction))]


def summarize(run_id, group, arenas, warmup=0, measured=None):
    dest = export(run_id)
    with (dest / "timers.csv").open(newline="", encoding="utf-8-sig") as f:
        names = {int(r["Id"]): r["Name"] for r in csv.DictReader(f)}
    with (dest / "threads.csv").open(newline="", encoding="utf-8-sig") as f:
        game = {int(r["Id"]) for r in csv.DictReader(f) if r["Name"] == "GameThread"}
    if not game:
        raise RuntimeError("No GameThread")
    events = defaultdict(list)
    with (dest / "events.csv").open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if int(r["ThreadId"]) not in game:
                continue
            name = names.get(int(r["TimerId"]))
            if name in SELECT:
                start, end = float(r["StartTime"]), float(r["EndTime"])
                events[name].append((start, max(0.0, end-start)))
    ticks = sorted(events["DSim_Tick"])
    if not ticks:
        raise RuntimeError("No DSim_Tick")
    chosen = ticks[warmup:warmup+measured if measured else None]
    if not chosen:
        raise RuntimeError("Empty window")
    low, high = chosen[0][0], chosen[-1][0] + chosen[-1][1]
    rows = []
    for name in SELECT:
        samples = [duration*1000 for start, duration in events[name] if low <= start <= high]
        rows.append(dict(RunId=run_id, Group=group, Arenas=arenas, Timer=name,
                         Calls=len(samples), InclusiveTotalMs=sum(samples),
                         MeanMs=statistics.mean(samples) if samples else None,
                         MedianMs=statistics.median(samples) if samples else None,
                         P95Ms=percentile(samples, .95),
                         Status="PRESENT_AND_USABLE" if samples else "MISSING"))
    frame = next(r for r in rows if r["Timer"] == "Frame")
    limiter = next(r for r in rows if r["Timer"] == "FEngineLoop_UpdateTimeAndHandleMaxTickRate")
    return rows, dict(RunId=run_id, Group=group, Arenas=arenas, WorldSteps=len(chosen),
                      TraceWindowSeconds=high-low, GameThreadFrameTotalMs=frame["InclusiveTotalMs"],
                      EngineTimeAndLimiterTotalMs=limiter["InclusiveTotalMs"],
                      FrameNonlimiterUpperBoundMs=max(0, frame["InclusiveTotalMs"]-limiter["InclusiveTotalMs"]),
                      TraceBytes=(ROOT/f"Saved/Experiments/Run_{run_id}/profile.utrace").stat().st_size)


def write(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def previous(path, run_ids):
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if int(r["RunId"]) not in run_ids]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--group", choices=("a", "b"), required=True)
    p.add_argument("--run-ids", nargs="+", type=int, required=True)
    args = p.parse_args()
    config = json.loads((ROOT/"Python/DSimBridge/configs/unreal_insights_final_parallel_v2.json").read_text(encoding="utf-8-sig"))
    all_rows, frame_rows = [], []
    spec = config["benchmark_"+args.group]
    lookup = {id_: n for ids in spec["run_ids_by_seed_and_arena"] for n, id_ in zip((1,2,4), ids)}
    for id_ in args.run_ids:
        rows, frame = summarize(id_, args.group, lookup[id_],
                                spec.get("warmup_world_steps", 0), spec.get("measured_world_steps"))
        all_rows.extend(rows)
        frame_rows.append(frame)
        print(f"Run_{id_}: {frame['WorldSteps']} selected DSim ticks", flush=True)
    OUT.mkdir(exist_ok=True)
    ids = set(args.run_ids)
    timers_path = OUT/"UNREAL_INSIGHTS_FINAL_TIMERS.csv"
    frames_path = OUT/"UNREAL_INSIGHTS_FINAL_FRAMES.csv"
    write(timers_path, previous(timers_path, ids) + all_rows)
    write(frames_path, previous(frames_path, ids) + frame_rows)


if __name__ == "__main__":
    main()
