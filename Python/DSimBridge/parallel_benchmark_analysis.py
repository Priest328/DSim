"""Validate paired 1/2-arena raw runs and draw throughput/resource charts."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "Saved" / "Experiments"


def load_run(run_id: int) -> dict:
    folder = RUNS / f"Run_{run_id:03d}"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    summary = json.loads((folder / "run_summary.json").read_text(encoding="utf-8"))
    pairs = sorted(folder.glob("Arena_*/episode_summary.csv"))
    rows = []
    q_hashes = []
    seeds = []
    for path in pairs:
        with path.open(newline="", encoding="utf-8-sig") as file:
            pair_rows = list(csv.DictReader(file))
        rows.extend(pair_rows)
        seeds.extend(int(row["EpisodeSeed"]) for row in pair_rows)
        for q in sorted(path.parent.glob("training_ep_*.json")):
            parsed = json.loads(q.read_text(encoding="utf-8"))
            if not parsed.get("allStates"):
                raise ValueError(f"Empty or unreadable Q data: {q}")
            q_hashes.append((path.parent.name, hashlib.sha256(q.read_bytes()).hexdigest()))
        if len(list(path.parent.glob("training_ep_*.json"))) != len(pair_rows):
            raise ValueError(f"Q count differs from episode count: {path.parent}")
        if len(list(path.parent.glob("telemetry_ep_*.csv"))) != len(pair_rows):
            raise ValueError(f"Telemetry count differs from episode count: {path.parent}")
    keys = [(int(r["RunId"]), int(r["PairIndex"]), int(r["EpisodeId"])) for r in rows]
    if len(keys) != len(set(keys)) or any(key[0] != run_id for key in keys):
        raise ValueError(f"Duplicate/mixed episode identity: {run_id}")
    actions = sum(int(r["ExecutedActions"]) for r in rows)
    if len(rows) != summary["CompletedEpisodes"] or actions != summary["ExecutedActions"]:
        raise ValueError(f"Run summary mismatch: {run_id}")
    if not summary["Complete"] or summary["ErrorCount"]:
        raise ValueError(f"Incomplete/error run: {run_id}")
    if len(pairs) != manifest["pair_limit"] or len(rows) != 10:
        raise ValueError(f"Pair or budget mismatch: {run_id}")
    if manifest["git_sha"] != summary["GitSHA"]:
        raise ValueError(f"Git SHA mismatch: {run_id}")
    return {"run_id": run_id, "manifest": manifest, "summary": summary, "rows": rows,
            "seeds": sorted(seeds), "q_hashes": q_hashes,
            "startup_seconds": json.loads((folder / "run_metrics.json").read_text(encoding="utf-8"))["wall_seconds"] - summary["WallSeconds"]}


def analyze(first_run: int = 760, repeats: int = 5) -> dict:
    paired = [(load_run(first_run + 2 * i), load_run(first_run + 2 * i + 1)) for i in range(repeats)]
    sha = paired[0][0]["manifest"]["git_sha"]
    map_hash = paired[0][0]["manifest"]["sha256"]["Content\\Maps\\L_TestMap.umap"]
    for a, b in paired:
        if a["seeds"] != b["seeds"]:
            raise ValueError(f"Scenario seed sets differ: {a['run_id']}/{b['run_id']}")
        for run in (a, b):
            m = run["manifest"]
            if m["git_sha"] != sha or m["sha256"]["Content\\Maps\\L_TestMap.umap"] != map_hash:
                raise ValueError("Code or map differs across repeats")
            if not (m["all_pairs_rl"] and m["seeded_training_rng"] and m["parallel_seed_interleave"]
                    and m["time_scale"] == 1 and m["reward_schema_version"] == 2):
                raise ValueError(f"Configuration mismatch: {run['run_id']}")
    records = []
    for index, (a, b) in enumerate(paired, 1):
        for run, arenas in ((a, 1), (b, 2)):
            s = run["summary"]
            records.append({"repeat": index, "run_id": run["run_id"], "arenas": arenas,
                            "wall_seconds": s["WallSeconds"], "startup_seconds": run["startup_seconds"],
                            "actions_per_second": s["AggregateExecutedActionsPerSecond"],
                            "episodes_per_second": s["EpisodesPerSecond"],
                            "cpu_average": s["AverageCpuPercent"], "cpu_peak": s["PeakCpuPercent"],
                            "ram_average_mb": s["AverageRamMB"], "ram_peak_mb": s["PeakRamMB"],
                            "actions": s["ExecutedActions"], "episodes": s["CompletedEpisodes"],
                            "errors": s["ErrorCount"], "goals": s["GoalReached"],
                            "kills": s["BotKilledByDrone"], "crashes": s["DroneCrashed"],
                            "timeouts": s["Timeout"]})
    speedups = [a["summary"]["WallSeconds"] / b["summary"]["WallSeconds"] for a, b in paired]
    result = {"git_sha": sha, "map_sha256": map_hash, "records": records,
              "paired_speedups": speedups, "mean_speedup": statistics.mean(speedups),
              "speedup_sd": statistics.stdev(speedups), "mean_parallel_efficiency": statistics.mean(speedups) / 2}
    return result


def write(result: dict, out: Path) -> None:
    if out.exists():
        raise FileExistsError(out)
    out.mkdir(parents=True)
    (out / "analysis.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (out / "measurements.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(result["records"][0]))
        writer.writeheader()
        writer.writerows(result["records"])
    for field, ylabel, name in (("actions_per_second", "Executed actions/s", "throughput.png"),
                                ("cpu_average", "UE process CPU %", "cpu.png"),
                                ("ram_average_mb", "UE process RAM MiB", "ram.png")):
        fig, ax = plt.subplots(figsize=(6, 4))
        for arenas in (1, 2):
            records = [r for r in result["records"] if r["arenas"] == arenas]
            ax.plot([r["repeat"] for r in records], [r[field] for r in records], marker="o", label=f"{arenas} arena(s)")
        ax.set(xlabel="Paired repeat", ylabel=ylabel)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / name, dpi=160)
        plt.close(fig)


def write_ablation(out: Path, first_run: int = 770) -> dict:
    records = []
    for run_id in range(first_run, first_run + 4):
        folder = RUNS / f"Run_{run_id:03d}"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        summary = json.loads((folder / "run_summary.json").read_text(encoding="utf-8"))
        if not summary["Complete"] or summary["CompletedEpisodes"] != 5 or summary["ErrorCount"]:
            raise ValueError(f"Invalid ablation run: {run_id}")
        records.append({"run_id": run_id, "seed_base": manifest["scenario_seed"],
                        "monitoring": manifest["performance_monitoring"],
                        "wall_seconds": summary["WallSeconds"],
                        "actions": summary["ExecutedActions"],
                        "actions_per_second": summary["AggregateExecutedActionsPerSecond"],
                        "sample_count": summary["SampleCount"]})
    if records[0]["seed_base"] != records[1]["seed_base"] or records[2]["seed_base"] != records[3]["seed_base"]:
        raise ValueError("A/B seed mismatch")
    on = [r for r in records if r["monitoring"]]
    off = [r for r in records if not r["monitoring"]]
    result = {"records": records,
              "mean_wall_on": statistics.mean(r["wall_seconds"] for r in on),
              "mean_wall_off": statistics.mean(r["wall_seconds"] for r in off),
              "mean_actions_per_second_on": statistics.mean(r["actions_per_second"] for r in on),
              "mean_actions_per_second_off": statistics.mean(r["actions_per_second"] for r in off)}
    (out / "telemetry_ablation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-run", type=int, default=760)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=RUNS / "ParallelBenchmark_760_769")
    args = parser.parse_args()
    summary = analyze(args.first_run, args.repeats)
    write(summary, args.output)
    write_ablation(args.output)
    print(json.dumps({key: value for key, value in summary.items() if key != "records"}, indent=2))
