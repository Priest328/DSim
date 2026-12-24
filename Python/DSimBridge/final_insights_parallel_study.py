"""Frozen, sequential final CPU profiling matrix; never reuses a RunId."""

import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path

from final_experiment_control import ROOT, active_unreal, exclusive_experiment
from hybrid_medium_fixed_workload import command as scripted_command, validate as validate_scripted
from hybrid_medium_30_pilot import command as learning_command
from shared_q_contract import validate_run

PROTOCOL = ROOT / "Python/DSimBridge/configs/unreal_insights_final_parallel_v2.json"
SCENARIO = ROOT / "Python/DSimBridge/configs/tactical_medium_hybrid_v1.json"
LOGS = ROOT / "Saved/ThesisInsightsFinal"


def jobs(config, group):
    if group == "a":
        spec = config["benchmark_a"]
        for seed, ids in zip(spec["paired_seeds"], spec["run_ids_by_seed_and_arena"], strict=True):
            for arenas, run_id in zip(config["arena_counts"], ids, strict=True):
                yield dict(group=group, run_id=run_id, seed=seed, arenas=arenas,
                           mode="uncapped", actions=spec["accepted_actions_total"])
    elif group == "b":
        spec = config["benchmark_b"]
        for seed, ids in zip(spec["paired_seeds"], spec["run_ids_by_seed_and_arena"], strict=True):
            for arenas, run_id in zip(config["arena_counts"], ids, strict=True):
                yield dict(group=group, run_id=run_id, seed=seed, arenas=arenas,
                           budgets=spec["episode_budgets_by_arena_count"][str(arenas)])
    elif group == "overhead":
        spec = config["overhead_controls"]
        for arenas, run_id in zip(config["arena_counts"], spec["benchmark_a_trace_off_run_ids"], strict=True):
            yield dict(group=group, run_id=run_id, seed=spec["match_seed"], arenas=arenas,
                       mode="uncapped", actions=config["benchmark_a"]["accepted_actions_total"])
    else:
        raise ValueError(group)


def command(job):
    if job["group"] != "b":
        args = scripted_command(job)
    else:
        args = learning_command(dict(run_id=job["run_id"], version=1, arenas=job["arenas"],
                                     seed=job["seed"], budgets=job["budgets"]))
        args.remove("--tactical-hybrid-v1-30-pilot")
        args[args.index("--total-episodes") + 1] = "8"
        args[args.index("--episodes") + 1] = str(max(job["budgets"]))
        args[args.index("--shared-q-episode-checkpoints") + 1] = str(max(job["budgets"]))
        args.append("--final-insights-eight")
    if job["group"] != "overhead":
        args.append("--insights-trace")
    return args


def validate(job):
    run = ROOT / "Saved/Experiments" / f"Run_{job['run_id']}"
    if not run.exists():
        return None
    if job["group"] != "b":
        # The thesis export and this study's analysis folder are pre-existing
        # untracked evidence. Historical validation still requires empty status.
        manifest_status = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))['git_status']
        permitted = {'?? Exports/', '?? ThesisDelivery/InsightsFinal/',
                     '?? ThesisDelivery/UNREAL_INSIGHTS_FINAL_FRAMES.csv',
                     '?? ThesisDelivery/UNREAL_INSIGHTS_FINAL_TIMERS.csv'}
        if set(manifest_status.splitlines()) - permitted:
            raise ValueError(f"Run_{job['run_id']} has unexpected source status: {manifest_status}")
        result = validate_scripted(dict(job, allow_known_untracked_export_status=True))
    else:
        result = validate_run(run)
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
        rows = []
        for path in run.rglob("episode_summary.csv"):
            with path.open(newline="", encoding="utf-8") as handle:
                rows.extend(csv.DictReader(handle))
        per_pair = [sum(int(row["PairIndex"]) == pair for row in rows) for pair in range(job["arenas"])]
        if (result["episodes"] != 8 or per_pair != job["budgets"] or
                manifest["episode_budgets"] != job["budgets"] or
                not manifest["final_insights_eight"] or summary["UnattributedRewardTotal"] != 0 or
                summary["GlobalQUpdates"] != result["actions"] or
                summary["BarrierCount"] != max(job["budgets"])):
            raise ValueError(f"Run_{job['run_id']} violates eight-natural-episode contract")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["sha256"]["Content\\Maps\\L_TestMap.umap"].lower() !=
            json.loads(PROTOCOL.read_text(encoding="utf-8"))["map_sha256"] or
            manifest["config_sha256"].lower() != hashlib.sha256(SCENARIO.read_bytes()).hexdigest()):
        raise ValueError(f"Run_{job['run_id']} provenance mismatch")
    if job["group"] != "overhead" and not (run / "profile.utrace").is_file():
        raise ValueError(f"Run_{job['run_id']} lacks Insights trace")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("plan", "status", "execute"))
    parser.add_argument("--group", choices=("a", "b", "overhead"), required=True)
    parser.add_argument("--max-runs", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.max_runs <= 9:
        parser.error("--max-runs must be 1..9")
    config = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    if (hashlib.sha256((ROOT / "Content/Maps/L_TestMap.umap").read_bytes()).hexdigest() != config["map_sha256"] or
            hashlib.sha256(SCENARIO.read_bytes()).hexdigest() != config["scenario_sha256"]):
        raise RuntimeError("Frozen map or scenario hash changed")
    planned = list(jobs(config, args.group))
    if args.action == "plan":
        print(json.dumps([dict(job, command=command(job)) for job in planned], indent=2))
        return
    if args.action == "status":
        print(json.dumps({"group": args.group, "complete": sum(validate(job) is not None for job in planned),
                          "planned": len(planned)}, indent=2))
        return
    if active_unreal():
        raise RuntimeError("Another Unreal process is active")
    if subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode or subprocess.run(
            ["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode:
        raise RuntimeError("Tracked source must be committed before profiler Runs")
    LOGS.mkdir(parents=True, exist_ok=True)
    with exclusive_experiment():
        count = 0
        for job in planned:
            if validate(job) is not None:
                continue
            if count >= args.max_runs:
                break
            log = LOGS / f"Run_{job['run_id']}_runner.log"
            with log.open("x", encoding="utf-8") as handle:
                subprocess.run(command(job), cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
            result = validate(job)
            if not result:
                raise RuntimeError(f"Run_{job['run_id']} did not produce validated artifacts")
            print(json.dumps(dict(job, validation=result), default=str), flush=True)
            count += 1


if __name__ == "__main__":
    main()
