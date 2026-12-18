"""Independent paired contract for the narrow one-arena GoalOnly hybrid pilot."""
import argparse
import csv
import json
from pathlib import Path

from fixed_step_contract import validate_pair
from shared_q_contract import validate_run


def same_hybrid_source_and_scenario(left: dict, right: dict) -> bool:
    keys = ("git_sha", "scenario_seed", "difficulty", "reward_schema_version", "observation_version",
            "stable_cover", "shared_q_hyperparameters", "synchronization_interval")
    hashes = ("Content\\Maps\\L_TestMap.umap", "Binaries\\Win64\\UnrealEditor-DSim.dll")
    return (not left.get("git_status") and not right.get("git_status") and
            all(left.get(key) == right.get(key) for key in keys) and
            all(left.get("sha256", {}).get(key) and left["sha256"][key] == right.get("sha256", {}).get(key)
                for key in hashes))


def policy_history(run: Path) -> tuple[list[tuple[int, int]], bool]:
    with (run / "shared_q_barriers.csv").open(newline="", encoding="utf-8") as source:
        barriers = [(int(row["PolicyVersion"]), int(row["AppliedTransitions"]))
                    for row in csv.DictReader(source)]
    with (run / "shared_q_transitions.csv").open(newline="", encoding="utf-8") as source:
        transitions = list(csv.DictReader(source))
    safe_decisions = all(int(row["PolicyVersion"]) == int(row["EpisodeId"]) - 1
                         for row in transitions)
    return barriers, safe_decisions


def pair_checks(paced: Path, uncapped: Path) -> dict:
    roots = (paced, uncapped)
    summaries = [json.loads((root / "run_summary.json").read_text(encoding="utf-8")) for root in roots]
    manifests = [json.loads((root / "manifest.json").read_text(encoding="utf-8")) for root in roots]
    contracts = [validate_run(root) for root in roots]
    actions = summaries[0]["ExecutedActions"]
    trace = validate_pair(paced, uncapped, actions)
    histories = [policy_history(root) for root in roots]
    checks = {
        "narrow_mode": all((m.get("hybrid_goalonly_pilot") and m.get("benchmark_arenas") == 1 or
                            m.get("hybrid_goalonly_two_arena_pilot") and m.get("benchmark_arenas") == 2 or
                            m.get("hybrid_goalonly_four_arena_pilot") and m.get("benchmark_arenas") == 4) and
                           m.get("goal_only_validation") and m.get("fixed_simulation_fps") == 60 and
                           m.get("synchronization_interval", {}).get("episodes_per_arena") == 1
                           for m in manifests),
        "clock_modes": [m.get("fixed_clock_mode") for m in manifests] == ["paced", "uncapped"],
        "same_source_map_seed": same_hybrid_source_and_scenario(*manifests),
        "same_actions_updates": all(s["ExecutedActions"] == s["GlobalQUpdates"] == actions for s in summaries),
        "same_policy": (summaries[0]["PolicyVersion"] == summaries[1]["PolicyVersion"] and
                        summaries[0]["FinalQHashSHA1"] == summaries[1]["FinalQHashSHA1"]),
        "policy_history": (histories[0][0] == histories[1][0] and
                           all(safe for _, safe in histories)),
        "no_lost_reward": all(abs(s["UnattributedRewardTotal"]) <= 1e-5 for s in summaries),
        "fixed_step_contract": trace["transition_contract_pass"],
    }
    return {"runs": [str(root) for root in roots], "checks": checks, "pass": all(checks.values()),
            "accepted_actions": actions, "shared_q_contracts": contracts, "fixed_step": trace}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("paced", type=Path)
    parser.add_argument("uncapped", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = pair_checks(args.paced, args.uncapped)
    encoded = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)
    if not result["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
