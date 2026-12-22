"""Frozen initialized-table and scripted tactical controls for the pilot seeds."""
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ALGOS, ROOT, RUNNER, common

OUT = ROOT / "Saved/FourTabularPilotV1/controls.csv"
SEEDS = (9720, 9721, 9722, 9730, 9820)
POLICIES = ("TowardGoal", "CoverThenGoal")


def run(run_id, args):
    path = ROOT / f"Saved/Experiments/Run_{run_id}"
    if path.exists():
        raise RuntimeError(f"Refusing existing Run_{run_id}")
    log = ROOT / f"Saved/FourTabularPilotV1/Run_{run_id}_runner.log"
    with log.open("w", encoding="utf-8") as handle:
        result = subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *args],
                                cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"Run_{run_id} failed; see {log}")
    summary = json.loads((path / "run_summary.json").read_text(encoding="utf-8-sig"))
    episode = next(csv.DictReader(next(path.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    assert summary["Complete"] and summary["ErrorCount"] == 0 and summary["CompletedEpisodes"] == 1
    assert summary["ExecutedActions"] == int(episode["ExecutedActions"])
    assert int(episode["EpisodeSeed"]) == int(args[args.index("--scenario-seed") + 1])
    return summary, episode


def main():
    rows = []
    for algo_index, (algorithm, source, flag) in enumerate(ALGOS):
        initialized = ROOT / f"Saved/Experiments/Run_{10400 + algo_index}/Arena_00_Benchmark_00/initial_table_ep_000.json"
        model_hash = hashlib.sha256(initialized.read_bytes()).hexdigest()
        for seed_index, seed in enumerate(SEEDS):
            run_id = 10600 + algo_index * 5 + seed_index
            args = [*common(), "--scenario-seed", str(seed), "--episodes", "1", "--timeout", "150",
                    "--algorithm-source", str(source), flag, "--evaluation-table", str(initialized)]
            summary, episode = run(run_id, args)
            metrics = json.loads((ROOT / f"Saved/Experiments/Run_{run_id}/run_metrics.json").read_text(encoding="utf-8-sig"))
            assert summary["TacticalTabularV1Updates"] == 0
            assert metrics["evaluation_table_sha256_after"] == model_hash
            rows.append(record(run_id, f"empty_{algorithm}", seed, summary, episode, model_hash))
            write(rows)
    scripted_common = common()
    position = scripted_common.index("--only-pair")
    del scripted_common[position:position + 2]
    for policy_index, policy in enumerate(POLICIES):
        for seed_index, seed in enumerate(SEEDS):
            run_id = 10620 + policy_index * 5 + seed_index
            args = [*scripted_common, "--all-pairs-rl", "--scenario-seed", str(seed), "--episodes", "1",
                    "--timeout", "150", "--scripted-policy", policy]
            summary, episode = run(run_id, args)
            rows.append(record(run_id, policy, seed, summary, episode, ""))
            write(rows)
    print("PASS: 20 frozen initialized-table and 10 scripted controls", flush=True)


def record(run_id, policy, seed, summary, episode, model_hash):
    return dict(run_id=run_id, policy=policy, episode_seed=seed, finish_reason=episode["FinishReason"].split("::")[-1],
                reward=episode["TotalReward"], duration_sim_s=episode["EpisodeDuration"],
                transitions=summary["ExecutedActions"], updates=summary.get("TacticalTabularV1Updates", 0),
                toward_goal=episode["TowardGoalCount"], toward_cover=episode["TowardCoverCount"],
                random_move=episode["RandomMoveCount"], model_sha256=model_hash,
                raw_path=f"Saved/Experiments/Run_{run_id}")


def write(rows):
    temporary = OUT.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(OUT)


if __name__ == "__main__":
    main()
