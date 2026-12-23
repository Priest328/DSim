"""Read-only summary of the verified four-tabular state study indexes."""

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "Saved/FourTabularStateV1V2_Protocol2"
OUT = ROOT / "docs/data"


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write(path, data):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)


def main():
    training = rows(RAW / "training_index.csv")
    evaluation = rows(RAW / "evaluation_index.csv")
    assert len(training) == 24 and len(evaluation) == 240
    assert {int(r["run_id"]) for r in training} == set(range(12400, 12424))
    assert {int(r["run_id"]) for r in evaluation} == set(range(12500, 12740))
    model_rows = []
    for t in training:
        rid = int(t["run_id"])
        run = ROOT / t["raw_path"]
        checkpoint = next(run.glob("Arena_00_*/checkpoint_ep_010.json"))
        q = json.loads(checkpoint.read_text(encoding="utf-8-sig"))
        table_keys = sorted(k for k in q if k.startswith("qTable"))
        table_entries = sum(len(q[k]) for k in table_keys)
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
        states = [int(s) for s in re.findall(r"\[TacticalDecision\].*? State=(-?\d+)", log)]
        assert len(states) == int(t["transitions"])
        counts = Counter(states)
        decisions = re.findall(r"\[TacticalDecision\].*? State=(-?\d+).*? CoverBetween=([01]).*? Action=([123])", log)
        assert len(decisions) == len(states)
        protection_by_key = defaultdict(set)
        for state, protection, _ in decisions:
            protection_by_key[int(state)].add(int(protection))
        training_episodes = rows(next(run.glob("Arena_00_*/episode_summary.csv")))
        training_actions = {name: sum(int(r[name]) for r in training_episodes)
                            for name in ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount")}
        run_e = [e for e in evaluation if int(e["training_run_id"]) == rid]
        assert len(run_e) == 10
        for checkpoint_episode in (0, 10):
            subset = [e for e in run_e if int(e["checkpoint_episode"]) == checkpoint_episode]
            assert len(subset) == 5
            terminal = Counter(e["terminal"].split("::")[-1] for e in subset)
            model_rows.append({
                "training_run_id": rid, "algorithm": t["algorithm"], "state_version": t["state_version"],
                "training_seed": t["seed"], "checkpoint_episode": checkpoint_episode,
                "training_goals": t["goals"], "training_deaths": t["deaths"],
                "training_crashes": t["crashes"], "training_timeouts": t["timeouts"],
                "training_transitions": t["transitions"], "training_updates": t["updates"],
                "visited_state_keys": len(counts), "state_action_samples": len(states),
                "max_state_visits": max(counts.values()), "final_q_entries": table_entries,
                "protected_decisions": sum(int(p) for _, p, _ in decisions),
                "cover_visibility_aliased_keys": sum(len(v) > 1 for v in protection_by_key.values()),
                "training_goal_actions": training_actions["TowardGoalCount"],
                "training_cover_actions": training_actions["TowardCoverCount"],
                "training_random_actions": training_actions["RandomMoveCount"],
                "frozen_goals_of_5": terminal["GoalReached"],
                "frozen_deaths_of_5": terminal["BotKilledByDrone"],
                "frozen_crashes_of_5": terminal["DroneCrashed"],
                "frozen_timeouts_of_5": terminal["Timeout"],
                "frozen_mean_return": round(sum(float(e["reward"]) for e in subset) / 5, 6),
                "frozen_mean_duration_s": round(sum(float(e["duration_sim_s"]) for e in subset) / 5, 4),
                "frozen_goal_actions": sum(int(e["goal_actions"]) for e in subset),
                "frozen_cover_actions": sum(int(e["cover_actions"]) for e in subset),
                "frozen_random_actions": sum(int(e["random_actions"]) for e in subset),
                "unique_step_trace_hashes_of_5": len({e["step_sha256"] for e in subset}),
                "source_git_sha": t["git_sha"], "training_raw_path": t["raw_path"],
                "frozen_run_ids": "|".join(e["run_id"] for e in subset),
            })
    paired = []
    for algorithm in sorted({r["algorithm"] for r in model_rows}):
        for seed in (16020, 16021, 16022):
            for episode in (0, 10):
                v1 = next(r for r in model_rows if r["algorithm"] == algorithm and int(r["training_seed"]) == seed
                          and int(r["checkpoint_episode"]) == episode and int(r["state_version"]) == 1)
                v2 = next(r for r in model_rows if r["algorithm"] == algorithm and int(r["training_seed"]) == seed
                          and int(r["checkpoint_episode"]) == episode and int(r["state_version"]) == 2)
                paired.append({"algorithm": algorithm, "training_seed": seed, "checkpoint_episode": episode,
                               "v1_run_id": v1["training_run_id"], "v2_run_id": v2["training_run_id"],
                               "v1_goals_of_5": v1["frozen_goals_of_5"],
                               "v2_goals_of_5": v2["frozen_goals_of_5"],
                               "v2_minus_v1_goals": v2["frozen_goals_of_5"] - v1["frozen_goals_of_5"],
                               "v1_mean_return": v1["frozen_mean_return"], "v2_mean_return": v2["frozen_mean_return"],
                               "v2_minus_v1_return": round(v2["frozen_mean_return"] - v1["frozen_mean_return"], 6),
                               "v1_transitions": v1["training_transitions"], "v2_transitions": v2["training_transitions"],
                               "v1_visited_keys": v1["visited_state_keys"], "v2_visited_keys": v2["visited_state_keys"]})
    OUT.mkdir(exist_ok=True)
    write(OUT / "four_tabular_state_training_models.csv", model_rows)
    write(OUT / "four_tabular_state_paired_results.csv", paired)
    write(OUT / "four_tabular_state_training_episodes.csv", rows(RAW / "training_episodes.csv"))
    write(OUT / "four_tabular_state_frozen_episodes.csv", evaluation)
    print("PASS 24 training models, 240 frozen evaluations, 24 paired checkpoint comparisons")


if __name__ == "__main__":
    main()
