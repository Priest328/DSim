"""Read only: independent raw-artifact summary of the 400 cm/s pilot."""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "Saved/FourTabular400PilotV3"
OUT = ROOT / "docs/data"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, items):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=items[0].keys())
        writer.writeheader()
        writer.writerows(items)


def main():
    training = read(SRC / "training.csv")
    evaluation = read(SRC / "evaluation.csv")
    assert len(training) == 12 and len(evaluation) == 60
    protocol = ROOT / "Python/DSimBridge/configs/four_tabular_tactical_400_v3.json"
    config = json.loads(protocol.read_text(encoding="utf-8"))
    protocol_hash = sha(protocol).upper()
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    run_table, episode_table, eval_table, state_table = [], [], [], []
    for row in training:
        rid = int(row["run_id"])
        run = ROOT / f"Saved/Experiments/Run_{rid}"
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
        assert manifest["config_sha256"] == protocol_hash and summary["CompletedEpisodes"] == 10
        assert summary["ExecutedActions"] == summary["TacticalTabularV1Updates"] == int(row["transitions"])
        model = next(run.glob("Arena_00_*/checkpoint_ep_010.json"))
        assert sha(model) == row["model_sha256"]
        q = json.loads(model.read_text(encoding="utf-8-sig"))
        state_count = len(q.get("allStates", q.get("qTableA", [])))
        action_count = sum(len(s.get("actions", [])) for s in q.get("allStates", q.get("qTableA", [])))
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
        label = "TacticalEpisodicV1Transition" if row["algorithm"] == "episodic_discounted_return" else {
            "td_q_learning": "TacticalTDV1Update", "sarsa": "TacticalSarsaV1Update",
            "double_q_learning": "TacticalDoubleQV1Update"}[row["algorithm"]]
        visits = Counter((int(s), int(a)) for s, a in re.findall(
            rf"\[{label}\].*?\bstate=(\d+) action=(\d+)", log))
        assert sum(visits.values()) == int(row["transitions"]), f"Run_{rid}: state-action log coverage"
        def table_values(entries):
            return {int(item["key"]["packedKey"]): {a["botAction"]: a["qValue"] for a in item["actions"]}
                    for item in entries}
        qa = table_values(q.get("allStates", q.get("qTableA", [])))
        qb = table_values(q.get("qTableB", []))
        for state in sorted({s for s, _ in visits}):
            values = {a: qa.get(state, {}).get(a, 0) + qb.get(state, {}).get(a, 0)
                      for a in ("TowardGoal", "TowardCover", "RandomMove")}
            state_table.append(dict(run_id=rid, algorithm=row["algorithm"], train_seed=row["seed"],
                                    state_key=state, visits=sum(visits[(state, a)] for a in (1, 2, 3)),
                                    selected_goal=visits[(state, 1)], selected_cover=visits[(state, 2)],
                                    selected_random=visits[(state, 3)], q_goal=values["TowardGoal"],
                                    q_cover=values["TowardCover"], q_random=values["RandomMove"],
                                    raw_path=str(run.relative_to(ROOT))))
        run_table.append(dict(**row, state_keys=state_count, stored_state_actions=action_count,
                              wall_seconds=summary["WallSeconds"], protocol_sha256=protocol_hash))
        episodes = read(next(run.glob("Arena_00_*/episode_summary.csv")))
        assert len(episodes) == 10
        for episode in episodes:
            episode_table.append(dict(run_id=rid, algorithm=row["algorithm"], train_seed=row["seed"],
                                      episode_id=episode["EpisodeId"], episode_seed=episode["EpisodeSeed"],
                                      terminal=episode["FinishReason"].split("::")[-1],
                                      reward=episode["TotalReward"], duration_sim_s=episode["EpisodeDuration"],
                                      transitions=episode["ExecutedActions"],
                                      toward_goal=episode["TowardGoalCount"], toward_cover=episode["TowardCoverCount"],
                                      random_move=episode["RandomMoveCount"],
                                      raw_path=str(run.relative_to(ROOT))))
    for row in evaluation:
        rid = int(row["run_id"])
        run = ROOT / f"Saved/Experiments/Run_{rid}"
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
        assert manifest["config_sha256"] == protocol_hash and summary["CompletedEpisodes"] == 1
        assert summary["TacticalTabularV1Updates"] == 0
        transitions = read(run / "transition_trace.csv")
        assert len(transitions) == int(row["actions"])
        actions = [int(x["action"]) for x in transitions]
        assert all(x in (1, 2, 3) for x in actions)
        steps = read(run / "step_trace.csv")
        assert steps
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
        sight = re.findall(r"\[TacticalSight\].*?blocked=([01])", log)
        blocked_attacks = len(re.findall(r"\[AttackBlocked\]", log))
        first_goal = actions.index(1) if 1 in actions else -1
        first_cover = actions.index(2) if 2 in actions else -1
        eval_table.append(dict(**row, action_sequence="".join(map(str, actions)),
                               toward_goal=actions.count(1), toward_cover=actions.count(2),
                               random_move=actions.count(3), first_goal_index=first_goal,
                               first_cover_index=first_cover,
                               cover_then_goal=int(first_cover >= 0 and any(x == 1 for x in actions[first_cover + 1:])),
                               cover_reached_samples=sum(int(x["cover_reached"]) for x in transitions),
                               blocked_sight_samples=sight.count("1"), exposed_sight_samples=sight.count("0"),
                               attack_blocked_events=blocked_attacks,
                               start_bot_x=steps[0]["bot_x"], final_bot_x=steps[-1]["bot_x"],
                               wall_seconds=summary["WallSeconds"], protocol_sha256=protocol_hash))
    OUT.mkdir(exist_ok=True)
    write(OUT / "four_tabular_400_training_runs.csv", run_table)
    write(OUT / "four_tabular_400_training_episodes.csv", episode_table)
    write(OUT / "four_tabular_400_frozen_evaluations.csv", eval_table)
    write(OUT / "four_tabular_400_state_actions.csv", state_table)
    for train_id, group in sorted(_groups(eval_table, "training_run_id").items()):
        print(train_id, Counter(x["terminal"].split("::")[-1] for x in group),
              "unique steps", len({x["step_sha256"] for x in group}),
              "unique events", len({x["event_sha256"] for x in group}))
    print("PASS", len(run_table), "training runs,", len(episode_table), "training episodes,", len(eval_table), "frozen evaluations")


def _groups(items, key):
    result = defaultdict(list)
    for item in items:
        result[item[key]].append(item)
    return result


if __name__ == "__main__":
    main()
