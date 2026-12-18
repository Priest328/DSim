"""Sequential, opt-in 1/2/4 collector study. Never reuses a RunId."""
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import psutil

from shared_q_contract import validate_run

ROOT = Path(__file__).resolve().parents[2]
SMOKE = Path(__file__).with_name("cpp_smoke.py")


def command(run_id: int, arenas: int, seed: int, budget: int, timeout: int,
            checkpoint: Path | None = None, eval_episodes: int = 3) -> list[str]:
    args = [sys.executable, str(SMOKE), "--run-id", str(run_id), "--pair-limit", str(arenas),
            "--benchmark-arenas", str(arenas), "--all-pairs-rl", "--episodes", str(eval_episodes if checkpoint else 1),
            "--time-scale", "1", "--max-fps", "60", "--difficulty", "Medium",
            "--difficulty-pairs", ",".join(map(str, range(arenas))), "--goal-only",
            "--scenario-seed", str(seed), "--reward-version", "2", "--observation-version", "2",
            "--stable-cover", "--seeded-training-rng", "--parallel-seed-interleave",
            "--exact-episode-limit", "--shared-q", "--sync-transitions", "2", "--timeout", str(timeout)]
    if checkpoint:
        args += ["--shared-q-evaluation-checkpoint", str(checkpoint)]
    else:
        args += ["--shared-q-total-actions", str(budget)]
    return args


def ensure_no_unreal() -> None:
    for process in psutil.process_iter(["name"]):
        if (process.info["name"] or "").lower() in ("unrealeditor-cmd.exe", "unrealeditor.exe"):
            raise RuntimeError(f"Another Unreal process is active (PID {process.pid})")


def result_row(run: Path, seed: int, arenas: int, repeat: int, kind: str) -> dict:
    check = validate_run(run)
    summary = json.loads((run / "run_summary.json").read_text())
    metrics = json.loads((run / "run_metrics.json").read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    return {"RunId": check["run_id"], "Kind": kind, "Repeat": repeat, "Seed": seed, "Arenas": arenas,
            "GitSHA": manifest["git_sha"], "MapSHA256": manifest["sha256"]["Content\\Maps\\L_TestMap.umap"],
            "CompletedEpisodes": check["episodes"], "ExecutedActions": check["actions"],
            "ActiveWallSeconds": summary["WallSeconds"], "EndToEndWallSeconds": metrics["wall_seconds"],
            "ActionsPerActiveSecond": summary["AggregateExecutedActionsPerSecond"],
            "EpisodesPerActiveSecond": summary["EpisodesPerSecond"],
            "SumArenaSimulatedSeconds": summary.get("SynchronizedQSumArenaSimulationSeconds"),
            "PolicyVersion": check["policy_version"], "GlobalQUpdates": summary["GlobalQUpdates"],
            "BarrierWallSeconds": summary["BarrierWallSeconds"], "UnattributedRewardTotal": summary.get("UnattributedRewardTotal"),
            "MeanCpuPercent": summary["AverageCpuPercent"], "PeakRamMB": summary["PeakRamMB"],
            "Goals": summary["GoalReached"], "BotKilled": summary["BotKilledByDrone"],
            "Timeout": summary["Timeout"], "Complete": summary["Complete"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id-base", type=int, required=True)
    parser.add_argument("--seeds", default="8100,9100,10100")
    parser.add_argument("--total-actions", type=int, default=12)
    parser.add_argument("--eval-episodes", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--execute", action="store_true", help="Without this flag, print commands only")
    parser.add_argument("--resume-completed", action="store_true", help="Reuse only already validated, complete Runs")
    args = parser.parse_args()
    seeds = [int(value) for value in args.seeds.split(",")]
    if len(seeds) < 2 or len(set(seeds)) != len(seeds) or args.total_actions < 4 or args.total_actions % 4:
        parser.error("Require at least two unique seeds and an action budget divisible by four")
    jobs = [(args.run_id_base + repeat * 10 + mode_index, arenas, seed, repeat)
            for repeat, seed in enumerate(seeds) for mode_index, arenas in enumerate((1, 2, 4))]
    ids = {run_id for run_id, *_ in jobs} | {run_id + 100 for run_id, *_ in jobs}
    if not args.resume_completed and any((ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}").exists() for run_id in ids):
        parser.error("One or more reserved RunIds already exist; choose a fresh base")
    rows = []
    for run_id, arenas, seed, repeat in jobs:
        for kind in ("train", "evaluate"):
            current_id = run_id if kind == "train" else run_id + 100
            checkpoint = None if kind == "train" else ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}" / "shared_q_policy_vFINAL.json"
            if kind == "evaluate":
                previous = ROOT / "Saved" / "Experiments" / f"Run_{run_id:03d}" / "run_summary.json"
                if args.execute:
                    version = json.loads(previous.read_text())["PolicyVersion"]
                    checkpoint = checkpoint.with_name(f"shared_q_policy_v{version:04d}.json")
            cmd = command(current_id, 1 if kind == "evaluate" else arenas,
                          9900 if kind == "evaluate" else seed, args.total_actions,
                          args.timeout, checkpoint, args.eval_episodes)
            print(" ".join(map(str, cmd)), flush=True)
            if not args.execute:
                continue
            existing = ROOT / "Saved" / "Experiments" / f"Run_{current_id:03d}"
            if existing.exists():
                if not args.resume_completed:
                    raise RuntimeError(f"Existing RunId: {current_id}")
                rows.append(result_row(existing, seed, arenas, repeat, kind))
                continue
            ensure_no_unreal()
            subprocess.run(cmd, cwd=ROOT, check=True)
            rows.append(result_row(ROOT / "Saved" / "Experiments" / f"Run_{current_id:03d}",
                                   seed, arenas, repeat, kind))
    if args.execute:
        out = ROOT / "Saved" / "ReliabilityValidation" / "SynchronizedQ"
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"study_{args.run_id_base}.csv"
        if path.exists():
            raise RuntimeError(f"Refusing to overwrite {path}")
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Validated {len(rows)} separate Runs; summary: {path}")


if __name__ == "__main__":
    main()
