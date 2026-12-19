"""Check the opt-in Hornbeam exposed/cover/exposed runtime route from raw UE artifacts."""

import argparse
import csv
import json
from pathlib import Path


def check_run(run_dir: Path, ue_log: Path) -> dict:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    pair_dir = run_dir / "Arena_00_Benchmark_00"
    with (pair_dir / "episode_summary.csv").open(newline="", encoding="utf-8-sig") as stream:
        episodes = list(csv.DictReader(stream))
    with (pair_dir / "telemetry_ep_001.csv").open(newline="", encoding="utf-8-sig") as stream:
        telemetry = list(csv.DictReader(stream))
    with (run_dir / "transition_trace.csv").open(newline="", encoding="utf-8-sig") as stream:
        transitions = list(csv.DictReader(stream))
    log = ue_log.read_text(encoding="utf-8", errors="replace")
    visibility = [row["has_los"] for row in telemetry]
    first_block = visibility.index("0") if "0" in visibility else -1
    checks = {
        "versioned_route": "-DSimAutonomousExposedRouteProbe" in manifest["command"]
        and "-DSimTacticalCoverPointV2" in manifest["command"],
        "one_complete_diagnostic_episode": len(episodes) == 1 and episodes[0]["FinishReason"].endswith("StoppedManually")
        and int(episodes[0]["ErrorCount"]) == 0,
        "exact_action_count": len(transitions) == int(episodes[0]["ExecutedActions"]) == 40,
        "cover_action_then_goal_action": [int(row["action"]) for row in transitions[:12]] == [2] * 12
        and all(int(row["action"]) == 1 for row in transitions[12:]),
        "real_nav_and_cover_trace": "[TacticalCoverPoint] accepted" in log and "path_points=5" in log,
        "visibility_exposed_blocked_reacquired": first_block > 0 and "1" in visibility[first_block + 1 :],
        "natural_attack_decision": "[AttackAttempt]" in log,
        "no_state_tree_startup_error": "Failed to select initial state" not in log,
    }
    return {
        "run_id": manifest["run_id"],
        "source_sha": manifest["git_sha"],
        "map_sha256": manifest["sha256"]["Content\\Maps\\L_TestMap.umap"],
        "checks": checks,
        "pass": all(checks.values()),
        "visibility_samples": len(visibility),
        "blocked_visibility_samples": visibility.count("0"),
        "attack_attempts": log.count("[AttackAttempt]"),
        "damage_not_inferred": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("ue_log", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = check_run(args.run_dir, args.ue_log)
    payload = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    if not result["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
