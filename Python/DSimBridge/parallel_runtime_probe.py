"""Bounded runtime probe of 1/2/4 UE arenas, *not* a substitute for geometry audit.

Useful before enabling the final benchmark. Writes to separate RunIds and reports actual
episode data. It deliberately NEVER creates parallel_runtime_gate.json.

Examples (project root):
  uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_runtime_probe.py plan --arenas 2 --total 4 --run-id 3501
  uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_runtime_probe.py execute --arenas 2 --total 4 --run-id 3501
  uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_runtime_probe.py inspect --arenas 2 --total 4 --run-id 3501
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from final_experiment_control import ROOT, OUTPUT, exclusive_experiment
from benchmark_contract import episode_budgets, validate_time_scale


def plan(args) -> list[str]:
    pairs = ",".join(str(x) for x in range(args.arenas))
    result = [sys.executable, str(Path(__file__).with_name("cpp_smoke.py")),
            "--run-id", str(args.run_id),
            "--pair-limit", str(args.arenas),
            "--benchmark-arenas", str(args.arenas),
            "--episodes", str(max(episode_budgets(args.total,args.arenas))),
            "--total-episodes",str(args.total), "--all-pairs-rl", "--time-scale", str(args.time_scale),
            "--timeout", str(args.timeout),
            "--scenario-seed", str(args.seed),
            "--difficulty", "Medium", "--difficulty-pairs", pairs,
            "--reward-version", "2", "--stable-cover",
            "--seeded-training-rng", "--parallel-seed-interleave", "--exact-episode-limit",
            "--memory-audit", "--memory-headroom-gb", "4", "--process-commit-limit-gb", "10"]
    if args.policy=="learning":result.append("--save-training")
    else:result.extend(["--scripted-policy",args.policy])
    if args.time_scale!=1:result.append("--diagnostic-time-scale")
    if args.insights_trace:result.append('--insights-trace')
    if args.max_fps is not None:result.extend(['--max-fps',str(args.max_fps)])
    return result


def inspect(args) -> dict:
    out = ROOT / "Saved" / "Experiments" / f"Run_{args.run_id}"
    budgets=episode_budgets(args.total,args.arenas)
    manifest_file = out / "manifest.json"
    manifest = json.loads(manifest_file.read_text()) if manifest_file.exists() else {}
    summary_file = out / "run_summary.json"
    run_summary = json.loads(summary_file.read_text()) if summary_file.exists() else {}
    paths = sorted(out.glob("Arena_*/episode_summary.csv"))
    rows = []
    counts = {}
    problems = []
    for path in paths:
        try:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                chunk = list(csv.DictReader(handle))
        except (OSError, csv.Error):
            chunk = []
            problems.append(f"Could not parse {path}")
        pair_values = {int(r["PairIndex"]) for r in chunk if r.get("PairIndex", "").isdigit()}
        if len(pair_values) != 1:
            problems.append(f"Missing or inconsistent pair index: {path}")
        else:
            pair = next(iter(pair_values))
            counts[pair] = len(chunk)
            if len(chunk) != budgets[pair]:
                problems.append(f"Pair {pair} has {len(chunk)} instead of {budgets[pair]} episodes")
        rows.extend(chunk)
    if not manifest:
        problems.append("Missing manifest")
    elif not (manifest.get("all_pairs_rl") and manifest.get("pair_limit") == args.arenas and
              manifest.get("reward_schema_version") == 2 and manifest.get("exact_episode_limit")):
        problems.append("Runtime arguments in manifest do not match requested configuration")
    if not run_summary.get("Complete") or run_summary.get("ErrorCount") != 0:
        problems.append("Run summary missing, incomplete, or reports errors")
    if len(paths) != args.arenas:
        problems.append(f"Only {len(paths)} arena CSV files; expected {args.arenas}")
    if set(counts) != set(range(args.arenas)):
        problems.append(f"Pair coverage {sorted(counts)}; expected {list(range(args.arenas))}")
    if len(rows) != args.total:
        problems.append(f"Only {len(rows)} completed episode rows; expected {args.total}")
    seen = set()
    actions = 0
    durations = 0.0
    for row in rows:
        try:
            ident = (int(row["PairIndex"]), int(row["EpisodeId"]))
            if ident in seen:
                problems.append(f"Duplicate episode key {ident}")
            seen.add(ident)
            if row["SaveSucceeded"] != "1" or row["ErrorCount"] != "0":
                problems.append(f"Unsaved/erroneous episode {ident}")
            actions += int(row["ExecutedActions"])
            durations += float(row["EpisodeDuration"])
        except (ValueError, KeyError, TypeError):
            problems.append("Invalid episode row")
    audit_file = out / 'benchmark_arena_audit.json'
    audit = json.loads(audit_file.read_text()) if audit_file.exists() else {}
    arena_rows = audit.get('pairs', [])
    if len(arena_rows) != args.arenas or not all(
        p['geometry_matches_pair0_2cm'] and p['goal_path'] and p['cover_path'] and p['covers'] > 0 for p in arena_rows):
        problems.append('Missing/failed physical arena audit')
    if len({p[k] for p in arena_rows for k in ('bot','drone','goal')}) != args.arenas * 3:
        problems.append('Actor references missing or shared')
    if sorted(int(r['EpisodeSeed']) for r in rows) != [args.seed+i*7919 for i in range(args.total)]:
        problems.append('Scenario seed budget mismatch')
    if actions != run_summary.get('ExecutedActions') or len(rows) != run_summary.get('CompletedEpisodes'):
        problems.append('Summary counters mismatch')
    for path in paths:
        if len(list(path.parent.glob('telemetry_ep_*.csv'))) != budgets[int(next(csv.DictReader(path.open(encoding='utf-8-sig')))['PairIndex'])]:
            problems.append(f'Telemetry count mismatch: {path.parent}')
    for row in rows:
        qpath = Path(row['OutputTrainingFile'])
        try:
            if args.policy=='learning':json.loads(qpath.read_text())
        except (OSError,ValueError):
            problems.append(f'Missing/invalid Q JSON: {qpath}')
        if not all(math.isfinite(float(row[k])) for k in ('EpisodeDuration','EpisodeWallSeconds','TotalReward')):
            problems.append('Nonfinite episode metrics')
    if len({r['OutputTrainingFile'] for r in rows}) != len(rows):
        problems.append('Shared Q output paths')
    log = ROOT/'Saved/Logs'/f'DSim_Cpp_{args.run_id}.log'
    text = log.read_text(encoding='utf-8',errors='replace') if log.exists() else ''
    effective = re.findall(r'\[EffectiveTrainingConfig\] pair=(\d+) algorithm=(\S+) timeout=([\d.]+) initial_table= parameters=(\{[^\n]+\})',text)
    configs = {int(p):json.loads(c) for p,a,t,c in effective if a=='DSimReinforcementLearningComp' and float(t)==65}
    if set(configs) != set(range(args.arenas)) or any(c != configs.get(0) for c in configs.values()):
        problems.append('Effective algorithm config differs/missing')
    if configs and (configs[0]['numLanes'] != 5 or configs[0]['numSections'] != 100):
        problems.append('Unexpected state dimensions')
    sample_path=out/'performance_samples.csv'
    samples=list(csv.DictReader(sample_path.open())) if sample_path.exists() else []
    if not any(int(s['ActiveArenaCount']) == args.arenas for s in samples):
        problems.append('No simultaneous active-arena performance sample')
    wall = run_summary.get("WallSeconds")
    try:
        wall = float(wall)
        if wall <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        problems.append("Missing wall-clock measurement")
        wall = None
    result = {
        "run_id": args.run_id, "arena_count": args.arenas, "policy":args.policy, "time_scale":args.time_scale, "total_requested_episodes": args.total,
        "completed_episode_rows": len(rows), "episodes_by_pair": counts,
        "executed_actions": actions, "simulated_seconds_sum": durations,
        "wall_seconds": wall,
        "episodes_per_wall_second": len(rows) / wall if wall else None,
        "actions_per_wall_second": actions / wall if wall else None,
        "basic_runtime_probe_passed": not problems,
        "arena_audit": audit, "effective_configs": configs,
        "important_limitation": "Geometry compares cover mesh/collision signatures within 2 cm (actual maximum recorded); physics trajectories are not bitwise deterministic.",
        "problems": problems,
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    file = OUTPUT / f"parallel_runtime_probe_{args.run_id}.json"
    file.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["plan", "execute", "inspect"])
    parser.add_argument("--arenas", type=int, required=True, choices=range(1,17))
    parser.add_argument("--total", type=int, default=4)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--seed", type=int, default=6100)
    parser.add_argument("--timeout", type=int, default=1200)
    parser.add_argument("--policy",choices=["learning","TowardGoal","Cycle"],default="learning")
    parser.add_argument("--time-scale",type=float,default=1)
    parser.add_argument('--insights-trace',action='store_true')
    parser.add_argument('--max-fps',type=int)
    args = parser.parse_args()
    try:episode_budgets(args.total,args.arenas);validate_time_scale(args.time_scale)
    except ValueError as error:parser.error(str(error))
    if args.run_id < 3400:
        parser.error("Use RunId >= 3400 to avoid collisions with planned PPO and final benchmark runs")
    command = plan(args)
    if args.mode == "plan":
        print(json.dumps({"command": command, "warning": "Preliminary runtime smoke only; not final benchmark"}, indent=2))
        return
    if args.mode == "inspect":
        print(json.dumps(inspect(args), indent=2, ensure_ascii=False))
        return
    with exclusive_experiment():
        out = ROOT / "Saved" / "Experiments" / f"Run_{args.run_id}"
        if out.exists():
            raise RuntimeError(f"Existing RunId {args.run_id}; preserve data and select another RunId")
        logs = ROOT / "Saved" / "Logs"
        logs.mkdir(exist_ok=True, parents=True)
        log = logs / f"ParallelProbe_{args.run_id}.log"
        with log.open("x", encoding="utf-8") as handle:
            subprocess.run(command, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
        result = inspect(args)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if not result["basic_runtime_probe_passed"]:
            raise RuntimeError("UE run finished but probe did not validate all requested arenas")


if __name__ == "__main__":
    main()
