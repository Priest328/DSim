"""Compare opt-in UE fixed-step traces by episode-local simulation step."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path


def _read(path: Path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def _step_index(rows):
    first = {}
    indexed = {}
    for row in rows:
        episode = (int(row["pair_index"]), int(row["episode_id"]))
        world_step = int(row["world_step"])
        first.setdefault(episode, world_step)
        key = (*episode, world_step - first[episode])
        if key in indexed:
            raise ValueError(f"duplicate world step {key}")
        indexed[key] = row
    return indexed


def _distance(left, right, prefix):
    separator = "" if prefix.endswith("_v") else "_"
    return math.dist([float(left[f"{prefix}{separator}{axis}"]) for axis in "xyz"],
                     [float(right[f"{prefix}{separator}{axis}"]) for axis in "xyz"])


def compare(reference: Path, candidate: Path):
    left = _step_index(_read(reference / "step_trace.csv"))
    right = _step_index(_read(candidate / "step_trace.csv"))
    common = sorted(left.keys() & right.keys())
    if not common:
        raise ValueError("no matching episode-local world steps")
    deviations = {"bot_position_cm": [], "drone_position_cm": [],
                  "bot_velocity_cm_s": [], "drone_actor_velocity_cm_s": [],
                  "drone_effective_velocity_cm_s": []}
    first_divergence = None
    state_disagreements = 0
    orientations = []
    for key in common:
        a, b = left[key], right[key]
        values = {"bot_position_cm": _distance(a, b, "bot"),
                  "drone_position_cm": _distance(a, b, "drone"),
                  "bot_velocity_cm_s": _distance(a, b, "bot_v"),
                  "drone_actor_velocity_cm_s": _distance(a, b, "drone_v")}
        prior_key = (key[0], key[1], key[2] - 1)
        if prior_key in left and prior_key in right:
            previous_a, previous_b = left[prior_key], right[prior_key]
            seconds_a, seconds_b = float(a["delta_seconds"]), float(b["delta_seconds"])
            if seconds_a > 0 and seconds_b > 0:
                effective_a = [(float(a[f"drone_{axis}"]) - float(previous_a[f"drone_{axis}"])) / seconds_a for axis in "xyz"]
                effective_b = [(float(b[f"drone_{axis}"]) - float(previous_b[f"drone_{axis}"])) / seconds_b for axis in "xyz"]
                deviations["drone_effective_velocity_cm_s"].append(math.dist(effective_a, effective_b))
        for name, value in values.items():
            deviations[name].append(value)
        angles = [abs((float(a[f"drone_{axis}"]) - float(b[f"drone_{axis}"]) + 180) % 360 - 180)
                  for axis in ("pitch", "yaw", "roll")]
        orientations.append(math.sqrt(sum(angle * angle for angle in angles)))
        different_state = any(a[field] != b[field] for field in
                              ("bot_movement_mode", "drone_states", "bt_node", "current_action"))
        state_disagreements += different_state
        if first_divergence is None and (values["bot_position_cm"] > 0.1 or
                                         values["drone_position_cm"] > 0.1 or different_state):
            first_divergence = {"episode_local_step": key, "reference_world_step": a["world_step"],
                                "candidate_world_step": b["world_step"], **values,
                                "reference_ai": [a["drone_states"], a["bt_node"], a["current_action"]],
                                "candidate_ai": [b["drone_states"], b["bt_node"], b["current_action"]]}
    transitions_a = _read(reference / "transition_trace.csv")
    transitions_b = _read(candidate / "transition_trace.csv")
    def by_action(rows):
        indexed = {}
        for row in rows:
            key = int(row["pair_index"]), int(row["episode_id"]), int(row["step_index"])
            if key in indexed:
                raise ValueError(f"duplicate executed transition {key}")
            indexed[key] = row
        return indexed
    actions_a, actions_b = by_action(transitions_a), by_action(transitions_b)
    shared_actions = actions_a.keys() & actions_b.keys()
    reward_differences = [abs(float(actions_a[k]["reward"]) - float(actions_b[k]["reward"])) for k in shared_actions]
    observation_differences = []
    observation_shape_agreement = 0
    all_transition_values_finite = True
    for key in shared_actions:
        av = [float(v) for v in actions_a[key]["observation"].split("|") if v]
        bv = [float(v) for v in actions_b[key]["observation"].split("|") if v]
        if len(av) == len(bv):
            observation_shape_agreement += 1
            observation_differences.extend(abs(x - y) for x, y in zip(av, bv))
        all_transition_values_finite &= all(math.isfinite(v) for v in (*av, *bv,
            float(actions_a[key]["reward"]), float(actions_b[key]["reward"])))
    def outcomes(root):
        rows = []
        for path in root.rglob("episode_summary.csv"):
            rows.extend(_read(path))
        return {(int(row["PairIndex"]), int(row["EpisodeId"])): row["FinishReason"] for row in rows}
    outcome_a, outcome_b = outcomes(reference), outcomes(candidate)
    shared_episodes = outcome_a.keys() & outcome_b.keys()
    def collisions(root, indexed):
        path = root / "event_trace.csv"
        if not path.exists():
            return None
        first = {}
        for pair, episode, local_step in indexed:
            key = pair, episode
            world_step = int(indexed[pair, episode, local_step]["world_step"])
            first[key] = min(first.get(key, world_step), world_step)
        result = Counter()
        for row in _read(path):
            if row["event"] != "collision":
                continue
            key = int(row["pair_index"]), int(row["episode_id"])
            result[(*key, int(row["world_step"]) - first.get(key, 0),
                    row["actor"], row["other_actor"], row["blocking_hit"])] += 1
        return result
    collision_a, collision_b = collisions(reference, left), collisions(candidate, right)
    return {"reference": str(reference), "candidate": str(candidate),
            "reference_steps": len(left), "candidate_steps": len(right), "aligned_steps": len(common),
            "first_divergence": first_divergence, "ai_state_disagreements": state_disagreements,
            "deviations": {name: {"mean": sum(v) / len(v), "max": max(v)} for name, v in deviations.items() if v},
            "drone_orientation_degrees": {"mean": sum(orientations) / len(orientations), "max": max(orientations)},
            "reference_transitions": len(actions_a), "candidate_transitions": len(actions_b),
            "aligned_transitions": len(shared_actions),
            "transition_order_agreement": list(actions_a) == list(actions_b),
            "transition_key_agreement": actions_a.keys() == actions_b.keys(),
            "terminal_flag_agreement": sum(all(actions_a[k][field] == actions_b[k][field]
                for field in ("terminated", "truncated")) for k in shared_actions),
            "observation_shape_agreement": observation_shape_agreement,
            "all_transition_values_finite": all_transition_values_finite,
            "action_agreement": sum(actions_a[k]["action"] == actions_b[k]["action"] for k in shared_actions),
            "max_reward_difference": max(reward_differences, default=None),
            "max_observation_difference": max(observation_differences, default=None),
            "matched_episode_outcomes": sum(outcome_a[k] == outcome_b[k] for k in shared_episodes),
            "shared_episodes": len(shared_episodes),
            "reference_collision_events": sum(collision_a.values()) if collision_a is not None else None,
            "candidate_collision_events": sum(collision_b.values()) if collision_b is not None else None,
            "matched_collision_events": sum((collision_a & collision_b).values()) if collision_a is not None and collision_b is not None else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = compare(args.reference, args.candidate)
    encoded = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
