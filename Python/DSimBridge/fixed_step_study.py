"""Summarize paired fixed-step diagnostic Runs without changing raw data."""
import argparse
import json
import math
import statistics
from pathlib import Path

from fixed_step_compare import compare


T95_DF4 = 2.7764451051977987


def interval(values):
    if len(values) != 5 or not all(math.isfinite(value) for value in values):
        raise ValueError("Exactly five finite paired repetitions are required")
    mean = statistics.mean(values)
    sd = statistics.stdev(values)
    margin = T95_DF4 * sd / math.sqrt(5)
    return {"mean": mean, "sd": sd, "ci95": [mean - margin, mean + margin], "values": values}


def summarize(root: Path, pairs):
    runs = []
    for paced_id, uncapped_id in pairs:
        paced = root / f"Run_{paced_id}"
        uncapped = root / f"Run_{uncapped_id}"
        manifests = [json.loads((folder / "manifest.json").read_text()) for folder in (paced, uncapped)]
        summaries = [json.loads((folder / "run_summary.json").read_text()) for folder in (paced, uncapped)]
        metrics = [json.loads((folder / "run_metrics.json").read_text()) for folder in (paced, uncapped)]
        if any(not summary["Complete"] or summary["FixedStepMismatchCount"] or
               summary["ExecutedActions"] != summaries[0]["ExecutedActions"] for summary in summaries):
            raise ValueError(f"Incomplete or mismatched pair {paced_id}/{uncapped_id}")
        if (manifests[0]["scenario_seed"] != manifests[1]["scenario_seed"] or
            manifests[0].get("fixed_clock_mode") != "paced" or
            manifests[1].get("fixed_clock_mode") != "uncapped" or
            manifests[0].get("fixed_simulation_fps") != manifests[1].get("fixed_simulation_fps") or
            manifests[0].get("scripted_policy") != manifests[1].get("scripted_policy") or
            manifests[0]["sha256"]["Content\\Maps\\L_TestMap.umap"] != manifests[1]["sha256"]["Content\\Maps\\L_TestMap.umap"] or
            manifests[0]["sha256"]["Binaries\\Win64\\UnrealEditor-DSim.dll"] != manifests[1]["sha256"]["Binaries\\Win64\\UnrealEditor-DSim.dll"]):
            raise ValueError(f"Unmatched seed/map/binary pair {paced_id}/{uncapped_id}")
        comparison = compare(paced, uncapped)
        runs.append({"paced_run": paced_id, "uncapped_run": uncapped_id,
                     "seed": manifests[0]["scenario_seed"], "comparison": comparison,
                     "paced": {**summaries[0], "end_to_end_wall_seconds": metrics[0]["wall_seconds"]},
                     "uncapped": {**summaries[1], "end_to_end_wall_seconds": metrics[1]["wall_seconds"]}})
    metrics = {}
    for mode in ("paced", "uncapped"):
        for label, fn in {
            "active_wall_seconds": lambda r: r[mode]["WallSeconds"],
            "end_to_end_wall_seconds": lambda r: r[mode]["end_to_end_wall_seconds"],
            "actions_per_active_second": lambda r: r[mode]["ExecutedActions"] / r[mode]["WallSeconds"],
            "sim_seconds_per_active_second": lambda r: r[mode]["FixedSimulatedSeconds"] / r[mode]["WallSeconds"],
            "world_steps_per_active_second": lambda r: r[mode]["FixedWorldSteps"] / r[mode]["WallSeconds"],
            "average_cpu_percent": lambda r: r[mode]["AverageCpuPercent"],
            "peak_ram_mb": lambda r: r[mode]["PeakRamMB"],
        }.items():
            metrics[f"{mode}_{label}"] = interval([fn(r) for r in runs])
    metrics["paired_active_wall_speed_ratio"] = interval(
        [r["paced"]["WallSeconds"] / r["uncapped"]["WallSeconds"] for r in runs])
    return {"pairs": runs, "metrics": metrics}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("Saved/Experiments"))
    parser.add_argument("--pairs", required=True, help="Five paced:uncapped RunId pairs, comma separated")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    pairs = [tuple(map(int, pair.split(":"))) for pair in args.pairs.split(",")]
    result = summarize(args.root, pairs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Summarized {len(pairs)} paired Runs in {args.output}")


if __name__ == "__main__":
    main()
