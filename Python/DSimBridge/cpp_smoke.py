"""Run unchanged C++ policy episodes and verify explicit difficulty pair scope."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--pair-limit", type=int, default=1)
    parser.add_argument("--difficulty", choices=("Easy", "Medium", "Hard", "CoverTest"))
    parser.add_argument("--difficulty-pairs", default="0")
    parser.add_argument("--scenario-seed", type=int, default=5000)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--nav-audit", action="store_true")
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--time-scale", type=float, default=10.0)
    parser.add_argument("--save-training", action="store_true")
    parser.add_argument("--double-q", action="store_true")
    parser.add_argument("--algorithm-source", type=int, choices=(0, 1, 2, 3))
    parser.add_argument("--memory-audit", action="store_true")
    parser.add_argument("--suspend-output-log-history", action="store_true")
    parser.add_argument("--memory-headroom-gb", type=float, default=0)
    parser.add_argument("--process-commit-limit-gb", type=float, default=0)
    parser.add_argument("--only-pair", type=int)
    parser.add_argument("--reward-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--stable-cover", action="store_true")
    parser.add_argument("--config-sha256")
    parser.add_argument("--checkpoint-identity")
    parser.add_argument("--resume-checkpoint", type=Path)
    parser.add_argument("--evaluation-table", type=Path)
    parser.add_argument("--all-pairs-rl", action="store_true")
    parser.add_argument("--benchmark-arenas", type=int, choices=(1, 2, 4))
    parser.add_argument("--seeded-training-rng", action="store_true")
    parser.add_argument("--parallel-seed-interleave", action="store_true")
    parser.add_argument("--disable-performance-monitoring", action="store_true")
    parser.add_argument("--exact-episode-limit", action="store_true")
    args = parser.parse_args()
    if args.benchmark_arenas and (not args.all_pairs_rl or args.pair_limit != args.benchmark_arenas or args.only_pair is not None):
        parser.error("Benchmark arenas require matching pair-limit, all-pairs-rl, and no only-pair")
    if args.benchmark_arenas and (args.difficulty != 'Medium' or args.time_scale != 1 or args.reward_version != 2 or not args.stable_cover):
        parser.error("Validated benchmark profile requires Medium, slomo 1, reward v2 and stable-cover")
    if args.resume_checkpoint and (not args.resume_checkpoint.is_file() or not args.checkpoint_identity):
        parser.error("Resume requires an existing full checkpoint and identity")
    if args.checkpoint_identity and (args.only_pair is None or not args.seeded_training_rng or not args.save_training):
        parser.error("Full checkpoints require one explicit pair, seeded RNG and training saves")
    if any(not math.isfinite(v) or v < 0 for v in (args.memory_headroom_gb, args.process_commit_limit_gb)):
        parser.error("Memory limits must be finite and nonnegative")
    if args.disable_performance_monitoring and (args.memory_headroom_gb or args.process_commit_limit_gb):
        parser.error("Memory guard requires performance monitoring")
    if args.evaluation_table and (args.only_pair is None or args.save_training):
        parser.error("Frozen evaluation requires --only-pair and disables Q saving")
    table_hash = hashlib.sha256(args.evaluation_table.read_bytes()).hexdigest() if args.evaluation_table else None
    expected_pairs = 1 if args.only_pair is not None else args.pair_limit
    out = ROOT / "Saved" / "Experiments" / f"Run_{args.run_id:03d}"
    if out.exists():
        parser.error(f"Existing run directory: {out}")
    out.mkdir(parents=True)
    command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
               "-game", "-nullrhi", "-unattended", "-nosplash", f"-DSimPairLimit={args.pair_limit}",
               f"-DSimEpisodeLimit={args.episodes}", f"-DSimRunId={args.run_id}",
               f"-DSimScenarioSeed={args.scenario_seed}",
               f"-DSimGitSHA={subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()}",
               f"-ExecCmds=slomo {args.time_scale}", f"-log=DSim_Cpp_{args.run_id:03d}.log"]
    if args.evaluation_table:
        command.extend(("-DSimEvaluationOnly", f"-DSimEvaluationTable={args.evaluation_table.resolve()}"))
    else:
        command.append("-DSimFreshTraining")
    if args.difficulty:
        command.extend((f"-DSimDifficulty={args.difficulty}",
                        f"-DSimDifficultyPairs={args.difficulty_pairs}"))
    if args.nav_audit:
        command.append("-DSimDroneNavAudit")
    if not args.save_training:
        command.append("-DSimSkipTrainingSave")
    if args.double_q:
        command.append("-DSimPair0DoubleQ")
    if args.algorithm_source is not None:
        command.append(f"-DSimPair0AlgorithmSource={args.algorithm_source}")
    if args.memory_audit:
        command.append("-DSimMemoryAudit")
    if args.checkpoint_identity:
        command.append(f"-DSimCheckpointIdentity={args.checkpoint_identity}")
    if args.resume_checkpoint:
        command.append(f"-DSimResumeCheckpoint={args.resume_checkpoint.resolve()}")
    if args.suspend_output_log_history:
        command.append("-DSimSuspendOutputLogHistory")
    command.extend((f"-DSimMemoryHeadroomGB={args.memory_headroom_gb}",
                    f"-DSimProcessCommitLimitGB={args.process_commit_limit_gb}"))
    if args.all_pairs_rl:
        command.append("-DSimAllPairsRL")
    if args.benchmark_arenas:
        command.append(f"-DSimBenchmarkArenas={args.benchmark_arenas}")
    if args.seeded_training_rng:
        command.append("-DSimSeedTrainingRng")
    if args.parallel_seed_interleave:
        command.append("-DSimParallelSeedInterleave")
    if args.disable_performance_monitoring:
        command.append("-DSimDisablePerformanceMonitoring")
    if args.exact_episode_limit:
        command.append("-DSimExactEpisodeLimit")
    if args.only_pair is not None:
        command.append(f"-DSimOnlyPair={args.only_pair}")
    if args.reward_version == 2:
        command.extend(("-DSimRewardSchemaVersion=2", f"-DSimRewardPairs={args.difficulty_pairs}"))
    if args.stable_cover:
        command.append(f"-DSimStableCoverPairs={args.difficulty_pairs}")
    tracked = [ROOT / "Content/Maps/L_TestMap.umap",
               ROOT / "Source/DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.cpp",
               ROOT / "Source/DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h",
               ROOT / "Source/DSim/Character/Drone/DSimDronePawn.cpp"]
    if args.benchmark_arenas:
        tracked += [ROOT / p for p in (
            "Source/DSim/AI/Training/DSimSimulationManager.cpp",
            "Source/DSim/AI/Training/DSimSimulationManager.h",
            "Source/DSim/AI/Training/DSimBenchmarkArenas.cpp",
            "Binaries/Win64/UnrealEditor-DSim.dll")]
    (out / "manifest.json").write_text(json.dumps({
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "git_status": subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip(),
        "sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in tracked},
        "ue_version": "5.8", "build_target": "DSimEditor Win64 Development",
        "run_id": args.run_id, "scenario_seed": args.scenario_seed,
        "difficulty": args.difficulty or "legacy", "time_scale": args.time_scale,
        "episodes": args.episodes,
        "observation_version": 1,
        "nav_audit": args.nav_audit, "pair_limit": args.pair_limit,
        "save_training": args.save_training, "pair0_double_q": args.double_q,
        "only_pair": args.only_pair,
        "algorithm_source": args.algorithm_source,
        "memory_audit": args.memory_audit,
        "suspend_output_log_history": args.suspend_output_log_history,
        "memory_headroom_gb": args.memory_headroom_gb,
        "process_commit_limit_gb": args.process_commit_limit_gb,
        "all_pairs_rl": args.all_pairs_rl,
        "benchmark_arenas": args.benchmark_arenas,
        "seeded_training_rng": args.seeded_training_rng,
        "parallel_seed_interleave": args.parallel_seed_interleave,
        "performance_monitoring": not args.disable_performance_monitoring,
        "exact_episode_limit": args.exact_episode_limit,
        "reward_schema_version": args.reward_version,
        "stable_cover": args.stable_cover,
        "config_sha256": args.config_sha256,
        "checkpoint_identity": args.checkpoint_identity,
        "resume_checkpoint": str(args.resume_checkpoint.resolve()) if args.resume_checkpoint else None,
        "resume_checkpoint_sha256": hashlib.sha256(args.resume_checkpoint.read_bytes()).hexdigest() if args.resume_checkpoint else None,
        "evaluation_table": str(args.evaluation_table.resolve()) if args.evaluation_table else None,
        "evaluation_table_sha256_before": table_hash,
        "command": command, "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }, indent=2), encoding="utf-8")
    started = time.monotonic()
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            summaries = list(out.rglob("episode_summary.csv"))
            finished = 0
            for path in summaries:
                with path.open(encoding="utf-8") as file:
                    finished += len(list(csv.DictReader(file))) >= args.episodes
            if finished >= expected_pairs:
                summary_path = out / 'run_summary.json'
                if summary_path.exists():
                    summary = json.loads(summary_path.read_text())
                    if not summary.get('Complete'):
                        raise RuntimeError(f"Incomplete run: {summary.get('Status')}")
                    break
            if process.poll() is not None:
                raise RuntimeError(f"Unreal exited early: {process.returncode}")
            summary_path = out / 'run_summary.json'
            if summary_path.exists():
                summary = json.loads(summary_path.read_text())
                if summary.get('ActiveArenaCount') != expected_pairs:
                    raise RuntimeError(f"Completed run has {summary.get('ActiveArenaCount')} arenas, expected {expected_pairs}")
            time.sleep(1)
        else:
            raise TimeoutError(f"C++ smoke produced {finished}/{expected_pairs} pair summaries")
    except Exception as error:
        log_path = ROOT / "Saved/Logs" / f"DSim_Cpp_{args.run_id:03d}.log"
        tail = ""
        if log_path.exists():
            with log_path.open('rb') as file:
                file.seek(max(0, log_path.stat().st_size - 262144))
                tail = file.read().decode('utf-8', errors='replace')
        status = 'FAILED_OOM' if 'Ran out of memory' in tail else 'FAILED'
        summary_path = out / 'run_summary.json'
        if summary_path.exists():
            status = json.loads(summary_path.read_text()).get('Status', status)
        (out / 'failure_status.json').write_text(json.dumps({
            'status': status, 'complete': False, 'error': repr(error),
            'wall_seconds': time.monotonic() - started}, indent=2), encoding='utf-8')
        raise
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    log = ROOT / "Saved" / "Logs" / f"DSim_Cpp_{args.run_id:03d}.log"
    wall_seconds = time.monotonic() - started
    all_rows = []
    for path in out.rglob("episode_summary.csv"):
        with path.open(encoding="utf-8") as file:
            all_rows.extend(csv.DictReader(file))
    actions = sum(sum(int(row[key]) for key in ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount")) for row in all_rows)
    (out / "run_metrics.json").write_text(json.dumps({"wall_seconds": wall_seconds,
        "episodes": len(all_rows), "executed_actions": actions,
        "actions_per_second": actions / wall_seconds, "episodes_per_second": len(all_rows) / wall_seconds,
        "evaluation_table_sha256_after": hashlib.sha256(args.evaluation_table.read_bytes()).hexdigest() if args.evaluation_table else None}, indent=2), encoding="utf-8")
    if args.evaluation_table and hashlib.sha256(args.evaluation_table.read_bytes()).hexdigest() != table_hash:
        raise RuntimeError("Evaluation modified the input Q table")
    if args.difficulty:
        with log.open(encoding="utf-8", errors="replace") as file:
            actual = [line.strip() for line in file if "[ScenarioDifficulty] run=" in line]
        targets = {int(value) for value in args.difficulty_pairs.split(",")}
        if {int(line.split("pair=")[1].split()[0]) for line in actual} != targets:
            raise RuntimeError(f"Difficulty applied to unexpected pairs: {actual}")
    print(f"C++ smoke completed: {finished} pair summaries; profile pairs verified", flush=True)


if __name__ == "__main__":
    main()
