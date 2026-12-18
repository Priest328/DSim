"""Numerical Q-policy audit; exact checkpoint hashes remain separate evidence."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from hybrid_pilot_contract import pair_checks
from shared_q_contract import checkpoint_table_hash


def read_table(path: Path) -> tuple[dict[int, tuple[float, float, float]], dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if checkpoint_table_hash(raw) != raw["QHashSHA1"]:
        raise ValueError(f"checkpoint hash mismatch: {path}")
    table = {int(row["State"]): tuple(float(q) for q in row["Q"]) for row in raw["QEntries"]}
    if len(table) != len(raw["QEntries"]) or not all(math.isfinite(q) for values in table.values() for q in values):
        raise ValueError("duplicate or nonfinite Q values")
    return table, raw


def greedy_action(values: tuple[float, float, float]) -> int:
    # C++ selects TowardGoal on equal Q values, then Cover and Random by strict >.
    return max(range(3), key=lambda slot: values[slot]) + 1


def compare_tables(left: dict, right: dict, states: set[int], tolerance: float = 1e-8) -> dict:
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("invalid Q tolerance")
    same_keys = left.keys() == right.keys()
    diffs = [(state, slot, abs(left[state][slot] - right[state][slot]),
              abs(left[state][slot] - right[state][slot]) /
              max(abs(left[state][slot]), abs(right[state][slot])) if max(abs(left[state][slot]), abs(right[state][slot])) else 0.0)
             for state in left.keys() & right.keys() for slot in range(3)]
    max_abs = max((item[2] for item in diffs), default=0.0)
    max_rel = max((item[3] for item in diffs), default=0.0)
    differing = sum(item[2] > 0 for item in diffs)
    agreement = 0
    min_positive_margin = math.inf
    unstable = []
    for state in states:
        a = left.get(state, (0.0, 0.0, 0.0))
        b = right.get(state, (0.0, 0.0, 0.0))
        agreement += greedy_action(a) == greedy_action(b)
        changed_slots = [slot for slot in range(3) if a[slot] != b[slot]]
        for values in (a, b):
            ordered = sorted(values, reverse=True)
            margin = ordered[0] - ordered[1]
            if margin > 0:
                min_positive_margin = min(min_positive_margin, margin)
            best = greedy_action(values) - 1
            for slot in changed_slots:
                # A tie between *unchanged* best actions cannot be flipped by
                # the observed Q difference in a far-below-best action.
                competitor = max(values[i] for i in range(3) if i != best) if slot == best else values[slot]
                if values[best] - competitor <= 2 * tolerance:
                    unstable.append(state)
    return {"same_state_keys": same_keys, "state_key_count": len(left), "differing_q_values": differing,
            "max_absolute_q_difference": max_abs, "max_relative_q_difference": max_rel,
            "q_within_tolerance": same_keys and max_abs <= tolerance,
            "tested_states": len(states), "greedy_agreement": agreement,
            "minimum_positive_greedy_margin": None if math.isinf(min_positive_margin) else min_positive_margin,
            "unstable_differing_states": sorted(set(unstable)),
            "policy_agreement": agreement == len(states) and not unstable}


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def frozen_outcomes_match(paced_eval: Path, uncapped_eval: Path, paced_training_hash: str,
                          uncapped_training_hash: str) -> dict:
    summaries = [json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
                 for root in (paced_eval, uncapped_eval)]
    episodes = []
    for root in (paced_eval, uncapped_eval):
        rows = [row for path in root.rglob("episode_summary.csv") for row in _rows(path)]
        episodes.append(sorted((int(row["EpisodeSeed"]), row["FinishReason"]) for row in rows))
    valid = (episodes[0] == episodes[1] and bool(episodes[0]) and
             all(s["Complete"] and s["GlobalQUpdates"] == 0 and
                 s["InitialQHashSHA1"] == s["FinalQHashSHA1"] == training_hash
                 for s, training_hash in zip(summaries, (paced_training_hash, uncapped_training_hash))))
    return {"match": valid, "paced_outcomes": episodes[0], "uncapped_outcomes": episodes[1]}


def numerical_pair(paced: Path, uncapped: Path, holdout: Path, tolerance: float = 1e-8,
                   paced_eval: Path | None = None, uncapped_eval: Path | None = None) -> dict:
    base = pair_checks(paced, uncapped)
    paths = [sorted(root.glob("shared_q_policy_v*.json")) for root in (paced, uncapped)]
    if len(paths[0]) != len(paths[1]):
        raise ValueError("checkpoint version count differs")
    left, left_raw = read_table(paths[0][-1])
    right, right_raw = read_table(paths[1][-1])
    transitions = [sorted(_rows(root / "shared_q_transitions.csv"),
                          key=lambda row: (int(row["PolicyVersion"]), int(row["EpisodeId"]),
                                           int(row["StepIndex"]), int(row["PairIndex"])))
                   for root in (paced, uncapped)]
    committed = [[(int(row["EpisodeId"]), int(row["StepIndex"]), int(row["PairIndex"]))
                  for row in _rows(root / "shared_q_action_lifecycle.csv") if row["Stage"] == "Committed"]
                 for root in (paced, uncapped)]
    canonical_update_order = all(seq == [(int(row["EpisodeId"]), int(row["StepIndex"]),
                                          int(row["PairIndex"])) for row in rows]
                                 for seq, rows in zip(committed, transitions))
    keys = [(int(row["EpisodeId"]), int(row["StepIndex"]), int(row["PairIndex"]),
             int(row["State"]), int(row["Action"]), int(row["NextState"]),
             int(row["Terminal"]), int(row["PolicyVersion"])) for row in transitions[0]]
    other_keys = [(int(row["EpisodeId"]), int(row["StepIndex"]), int(row["PairIndex"]),
                   int(row["State"]), int(row["Action"]), int(row["NextState"]),
                   int(row["Terminal"]), int(row["PolicyVersion"])) for row in transitions[1]]
    observed = {int(row[field]) for rows in transitions for row in rows for field in ("State", "NextState")}
    holdout_rows = _rows(holdout / "shared_q_transitions.csv")
    holdout_states = {int(row[field]) for row in holdout_rows for field in ("State", "NextState")}
    table = compare_tables(left, right, observed | holdout_states, tolerance)
    if (paced_eval is None) != (uncapped_eval is None):
        raise ValueError("both frozen evaluation runs are required")
    frozen = frozen_outcomes_match(paced_eval, uncapped_eval, left_raw["QHashSHA1"], right_raw["QHashSHA1"]) \
        if paced_eval is not None else None
    first_reward = next(({"update_index": i + 1, "episode": int(a["EpisodeId"]),
                          "step": int(a["StepIndex"]), "state": int(a["State"]),
                          "action": int(a["Action"]), "paced_reward": float(a["Reward"]),
                          "uncapped_reward": float(b["Reward"])}
                         for i, (a, b) in enumerate(zip(*transitions)) if a["Reward"] != b["Reward"]), None)
    first_checkpoint = None
    for path_a, path_b in zip(*paths):
        _, qa = read_table(path_a)
        _, qb = read_table(path_b)
        if qa["QHashSHA1"] != qb["QHashSHA1"]:
            first_checkpoint = {"policy_version": qa["PolicyVersion"],
                                "applied_transitions": qa["AppliedTransitions"],
                                "paced_hash": qa["QHashSHA1"], "uncapped_hash": qb["QHashSHA1"]}
            break
    return {"paced_run": str(paced), "uncapped_run": str(uncapped), "holdout_state_run": str(holdout),
            "absolute_q_tolerance": tolerance, "exact_final_hash_equal": left_raw["QHashSHA1"] == right_raw["QHashSHA1"],
            "final_checkpoint_sha256": [hashlib.sha256(paths[0][-1].read_bytes()).hexdigest(),
                                        hashlib.sha256(paths[1][-1].read_bytes()).hexdigest()],
            "transition_identity": keys == other_keys, "canonical_update_order": canonical_update_order,
            "first_rounded_reward_difference": first_reward,
            "first_differing_checkpoint": first_checkpoint, "q": table, "frozen_evaluation": frozen,
            "numerical_policy_equivalence": (base["checks"]["fixed_step_contract"] and
                                             base["checks"]["same_source_map_seed"] and
                                             base["checks"]["policy_history"] and
                                             base["checks"]["same_actions_updates"] and
                                             base["checks"]["no_lost_reward"] and keys == other_keys and
                                             canonical_update_order and
                                             table["q_within_tolerance"] and table["policy_agreement"] and
                                             (frozen is None or frozen["match"])),
            "strict_pair": base["pass"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("paced", type=Path)
    parser.add_argument("uncapped", type=Path)
    parser.add_argument("--holdout-states-run", required=True, type=Path)
    parser.add_argument("--q-absolute-tolerance", type=float, default=1e-8)
    parser.add_argument("--paced-evaluation", type=Path)
    parser.add_argument("--uncapped-evaluation", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = numerical_pair(args.paced, args.uncapped, args.holdout_states_run, args.q_absolute_tolerance,
                            args.paced_evaluation, args.uncapped_evaluation)
    encoded = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)
    if not result["numerical_policy_equivalence"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
