"""Check the executed-transition contract independently of hit-callback multiplicity."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

from fixed_step_compare import compare


def _terminal_counts(run: Path) -> Counter:
    with (run / "event_trace.csv").open(newline="", encoding="utf-8") as source:
        return Counter((int(row["pair_index"]), int(row["episode_id"]))
                       for row in csv.DictReader(source) if row["event"].startswith("terminal_"))


def validate_pair(left: Path, right: Path, expected_actions: int) -> dict:
    result = compare(left, right)
    summaries = [json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
                 for run in (left, right)]
    terminals = [_terminal_counts(run) for run in (left, right)]
    checks = {
        "complete": all(s.get("Complete") and s.get("ErrorCount") == 0 for s in summaries),
        "world_steps": result["reference_steps"] == result["candidate_steps"] == result["aligned_steps"],
        "sampled_trajectory": result["first_divergence"] is None and
            result["deviations"]["bot_position_cm"]["max"] <= 0.01 and
            result["deviations"]["drone_position_cm"]["max"] <= 0.01,
        "executed_actions": result["reference_transitions"] == result["candidate_transitions"] ==
            result["aligned_transitions"] == result["action_agreement"] == expected_actions,
        # Independent collectors can finalize on a different callback order.
        # The shared learner separately sorts committed updates by episode/step/pair.
        "transition_order": result["transition_key_agreement"] and
            (result["transition_order_agreement"] or
             all(s.get("ActiveArenaCount", 0) > 1 for s in summaries)),
        "terminal_flags": result["terminal_flag_agreement"] == expected_actions,
        "observations": result["observation_shape_agreement"] == expected_actions and
            result["max_observation_difference"] is not None and
            result["max_observation_difference"] <= 1e-5,
        "rewards": result["max_reward_difference"] is not None and
            result["max_reward_difference"] <= 1e-5,
        "finite": result["all_transition_values_finite"] and all(
            math.isfinite(s["FixedSimulatedSeconds"]) for s in summaries),
        "episode_outcomes": result["matched_episode_outcomes"] == result["shared_episodes"] and
            summaries[0]["CompletedEpisodes"] == summaries[1]["CompletedEpisodes"] == result["shared_episodes"],
        "one_terminal_per_episode": all(len(counts) == result["shared_episodes"] and
            all(value == 1 for value in counts.values()) for counts in terminals),
    }
    return {"paced_run": str(left), "uncapped_run": str(right), "checks": checks,
            "transition_contract_pass": all(checks.values()),
            "collision_callbacks_equal": result["reference_collision_events"] == result["candidate_collision_events"],
            "comparison": result}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("Saved/Experiments"))
    parser.add_argument("--pairs", required=True, help="Comma-separated paced:uncapped RunIds")
    parser.add_argument("--actions", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    pairs = [tuple(map(int, item.split(":"))) for item in args.pairs.split(",")]
    results = [validate_pair(args.root / f"Run_{paced}", args.root / f"Run_{uncapped}", args.actions)
               for paced, uncapped in pairs]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"pairs": results, "all_transition_contracts_pass":
        all(r["transition_contract_pass"] for r in results)}, indent=2), encoding="utf-8")
    print(f"Validated {sum(r['transition_contract_pass'] for r in results)}/{len(results)} transition contracts; "
          f"collision callback counts matched in {sum(r['collision_callbacks_equal'] for r in results)}/{len(results)}")


if __name__ == "__main__":
    main()
