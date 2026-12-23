"""Read-only raw-artifact analysis of the predeclared 30-episode study."""
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "Saved/FourTabular400ThirtyV1"
OUT = ROOT / "docs/data"
CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_tactical_400_30_v1.json"
LABELS = {"episodic_discounted_return": "TacticalEpisodicV1Transition",
          "td_q_learning": "TacticalTDV1Update", "sarsa": "TacticalSarsaV1Update",
          "double_q_learning": "TacticalDoubleQV1Update"}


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


def checkpoint_table(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    def values(items):
        return {int(s["key"]["packedKey"]): {a["botAction"]: float(a["qValue"]) for a in s["actions"]}
                for s in items}
    a = values(data.get("allStates", data.get("qTableA", [])))
    b = values(data.get("qTableB", []))
    return {key: {action: a.get(key, {}).get(action, 0) + b.get(key, {}).get(action, 0)
                  for action in ("TowardGoal", "TowardCover", "RandomMove")}
            for key in a.keys() | b.keys()}


def state_key(observation):
    values = [float(v) for v in observation.split("|")]
    assert len(values) == 13
    def ue_round(x):
        return math.floor(x + 0.5) if x >= 0 else math.ceil(x - 0.5)
    x = max(-16384, min(16383, ue_round(values[0] * 100))) + 16384
    y = max(-16384, min(16383, ue_round(values[1] * 100))) + 16384
    cover = int(values[10] > 0.5)
    return ((x << 16) | (y << 1) | cover), int(values[12] > 0.5), cover


def write_curve_svg(items):
    names = ("episodic_discounted_return", "td_q_learning", "sarsa", "double_q_learning")
    colors = {16020: "#2674b8", 16021: "#cf6c27", 16022: "#288b5b"}
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="920" height="590" viewBox="0 0 920 590">',
           '<rect width="920" height="590" fill="white"/>',
           '<text x="24" y="27" font-family="sans-serif" font-size="18">Frozen GoalReached / 5 by natural training episode</text>']
    for i, name in enumerate(names):
        left, top = 40 + (i % 2) * 450, 55 + (i // 2) * 255
        svg += [f'<text x="{left}" y="{top}" font-family="sans-serif" font-size="14">{name}</text>',
                f'<path d="M {left+35} {top+15} V {top+200} H {left+390}" fill="none" stroke="#555"/>']
        for value in (0, 5):
            y = top + 200 - value * 37
            svg.append(f'<text x="{left+13}" y="{y+4}" font-family="sans-serif" font-size="12">{value}</text>')
        for seed, color in colors.items():
            points = sorted((int(r["checkpoint_episode"]), int(r["goal_reached"])) for r in items
                            if r["algorithm"] == name and int(r["train_seed"]) == seed)
            assert len(points) == 4
            coords = [(left+35+x*11.83, top+200-y*37) for x, y in points]
            path = " ".join(("M" if j == 0 else "L") + f" {x:.1f} {y:.1f}" for j, (x, y) in enumerate(coords))
            svg.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2"/>')
            svg += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>' for x, y in coords]
        for x in (0, 10, 20, 30):
            svg.append(f'<text x="{left+30+x*11.83:.1f}" y="{top+218}" font-family="sans-serif" font-size="11">{x}</text>')
    for j, (seed, color) in enumerate(colors.items()):
        x = 40 + j*140
        svg.append(f'<path d="M {x} 567 H {x+26}" stroke="{color}" stroke-width="3"/>')
        svg.append(f'<text x="{x+32}" y="572" font-family="sans-serif" font-size="12">seed {seed}</text>')
    svg.append('</svg>')
    figures = ROOT / "docs/figures"
    figures.mkdir(exist_ok=True)
    (figures / "four_tabular_400_30_success.svg").write_text("\n".join(svg), encoding="utf-8")


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    protocol_hash = sha(CONFIG).upper()
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    training = read(SRC / "training_index.csv")
    evaluation = read(SRC / "evaluation_index.csv")
    assert len(training) == 12 and len(evaluation) == 240
    episode_rows, checkpoint_rows, frozen_rows, state_rows, alias_rows = [], [], [], [], []
    by_checkpoint = defaultdict(list)
    for row in evaluation:
        rid, tid, episode = int(row["run_id"]), int(row["training_run_id"]), int(row["checkpoint_episode"])
        run = ROOT / f"Saved/Experiments/Run_{rid}"
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
        ep = read(next(run.glob("Arena_00_*/episode_summary.csv")))
        transitions = read(run / "transition_trace.csv")
        steps = read(run / "step_trace.csv")
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
        metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
        assert manifest["config_sha256"] == protocol_hash and summary["Complete"] and summary["ErrorCount"] == 0
        assert summary["CompletedEpisodes"] == len(ep) == 1 and summary["TacticalTabularV1Updates"] == 0
        assert summary["ExecutedActions"] == len(transitions) == int(row["actions"])
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"] == row["model_sha256"]
        assert int(ep[0]["EpisodeSeed"]) == int(row["episode_seed"])
        assert sha(run / "step_trace.csv") == row["step_sha256"]
        actions = [int(t["action"]) for t in transitions]
        sight = re.findall(r"\[TacticalSight\].*?blocked=([01])", log)
        alias = defaultdict(lambda: {0: Counter(), 1: Counter()})
        for before, after in zip(transitions, transitions[1:]):
            if before["episode_id"] != after["episode_id"] or before["terminated"] == "1":
                continue
            key, protected, available = state_key(before["observation"])
            alias[(key, available)][protected][int(after["action"])] += 1
        for (key, available), exposure in alias.items():
            alias_rows.append(dict(run_id=rid, training_run_id=tid, checkpoint_episode=episode,
                                   state_key=key, cover_available=available,
                                   exposed_decisions=sum(exposure[0].values()), protected_decisions=sum(exposure[1].values()),
                                   exposed_goal=exposure[0][1], exposed_cover=exposure[0][2],
                                   protected_goal=exposure[1][1], protected_cover=exposure[1][2],
                                   raw_path=str(run.relative_to(ROOT))))
        goal_distance = math.hypot(float(steps[-1]["bot_x"]) - 2968.832,
                                   float(steps[-1]["bot_y"]) - 6233.596)
        frozen_rows.append(dict(**row, action_sequence="".join(map(str, actions)),
                                toward_goal=actions.count(1), toward_cover=actions.count(2), random_move=actions.count(3),
                                cover_reached_samples=sum(int(t["cover_reached"]) for t in transitions),
                                blocked_sight_samples=sight.count("1"), exposed_sight_samples=sight.count("0"),
                                attack_blocked_events=log.count("[AttackBlocked]"),
                                hornbeam_attack_blocked_events=len(re.findall(r"\[AttackBlocked\][^\n]*actor=BP_Cover_C_0", log)),
                                final_goal_distance_2d_cm=round(goal_distance, 3),
                                wall_seconds=summary["WallSeconds"], protocol_sha256=protocol_hash))
        by_checkpoint[(tid, episode)].append(frozen_rows[-1])
    for row in training:
        rid = int(row["run_id"])
        run = ROOT / f"Saved/Experiments/Run_{rid}"
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
        episodes = read(next(run.glob("Arena_00_*/episode_summary.csv")))
        transitions = read(run / "transition_trace.csv")
        assert manifest["config_sha256"] == protocol_hash and summary["Complete"] and summary["ErrorCount"] == 0
        assert summary["CompletedEpisodes"] == len(episodes) == 30
        assert summary["ExecutedActions"] == summary["TacticalTabularV1Updates"] == len(transitions) == int(row["transitions"])
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
        # UE logs exact action-start state and executed action for every finalized transition.
        logged = {(int(e), int(step)): (int(s), int(a)) for e, step, s, a in re.findall(
            rf"\[{LABELS[row['algorithm']]}\].*?episode=(\d+) step=(\d+) state=(\d+) action=(\d+)", log)}
        assert len(logged) <= len(transitions)
        events = []
        missing_log_episodes = []
        previous = None
        for transition in transitions:
            episode_id, step = int(transition["episode_id"]), int(transition["step_index"])
            action = int(transition["action"])
            if (episode_id, step) in logged:
                state, logged_action = logged[(episode_id, step)]
                assert action == logged_action
            else:
                # The final terminal update can be present in CSV/checkpoint/summary while
                # UE shutdown omits its display log line. Reconstruct only from its actual
                # previous finalized next observation; retain an explicit provenance count.
                assert transition["terminated"] == "1" and previous is not None
                assert previous["episode_id"] == transition["episode_id"]
                state = state_key(previous["observation"])[0]
                missing_log_episodes.append(episode_id)
            events.append((episode_id, state, action))
            previous = transition
        assert len(events) == len(transitions), f"Run_{rid}: transition coverage"
        for ep in episodes:
            episode_rows.append(dict(run_id=rid, algorithm=row["algorithm"], train_seed=row["seed"],
                                     episode_id=ep["EpisodeId"], episode_seed=ep["EpisodeSeed"],
                                     terminal=ep["FinishReason"].split("::")[-1], return_value=ep["TotalReward"],
                                     duration_sim_s=ep["EpisodeDuration"], transitions=ep["ExecutedActions"],
                                     toward_goal=ep["TowardGoalCount"], toward_cover=ep["TowardCoverCount"],
                                     random_move=ep["RandomMoveCount"], raw_path=str(run.relative_to(ROOT))))
        for checkpoint_episode in (0, 10, 20, 30):
            model = next(run.glob("Arena_00_*/initial_table_ep_000.json")) if checkpoint_episode == 0 else next(
                run.glob(f"Arena_00_*/checkpoint_ep_{checkpoint_episode:03d}.json"))
            model_hash = sha(model)
            frozen = by_checkpoint[(rid, checkpoint_episode)]
            assert len(frozen) == 5 and all(x["model_sha256"] == model_hash for x in frozen)
            q = checkpoint_table(model)
            visits = Counter((s, a) for e, s, a in events if e <= checkpoint_episode)
            actual_updates = sum(visits.values())
            expected_updates = sum(int(e["ExecutedActions"]) for e in episodes[:checkpoint_episode])
            assert actual_updates == expected_updates
            terminals = Counter(x["terminal"].split("::")[-1] for x in frozen)
            returns = [float(x["reward"]) for x in frozen]
            checkpoint_rows.append(dict(training_run_id=rid, algorithm=row["algorithm"], train_seed=row["seed"],
                                        checkpoint_episode=checkpoint_episode, cumulative_transitions=actual_updates,
                                        cumulative_updates=actual_updates, visited_state_keys=len({s for s, _ in visits}),
                                        visited_state_actions=len(visits), q_table_state_keys=len(q),
                                        goal_reached=terminals["GoalReached"], bot_killed=terminals["BotKilledByDrone"],
                                        drone_crashed=terminals["DroneCrashed"], timeout=terminals["Timeout"],
                                        mean_return=sum(returns) / 5,
                                        population_return_variance=sum((v-sum(returns)/5)**2 for v in returns)/5,
                                        toward_goal=sum(int(x["toward_goal"]) for x in frozen),
                                        toward_cover=sum(int(x["toward_cover"]) for x in frozen),
                                        random_move=sum(int(x["random_move"]) for x in frozen),
                                        blocked_sight_samples=sum(int(x["blocked_sight_samples"]) for x in frozen),
                                        attack_blocked_events=sum(int(x["attack_blocked_events"]) for x in frozen),
                                        hornbeam_attack_blocked_events=sum(int(x["hornbeam_attack_blocked_events"]) for x in frozen),
                                        unique_step_sha=len({x["step_sha256"] for x in frozen}),
                                        unique_event_sha=len({x["event_sha256"] for x in frozen}),
                                        missing_update_log_lines=sum(e <= checkpoint_episode for e in missing_log_episodes),
                                        model_sha256=model_hash, raw_path=str(run.relative_to(ROOT))))
            for state in {s for s, _ in visits}:
                vals = q.get(state, {})
                state_rows.append(dict(training_run_id=rid, algorithm=row["algorithm"], train_seed=row["seed"],
                                       checkpoint_episode=checkpoint_episode, state_key=state,
                                       visits=sum(visits[(state, a)] for a in (1, 2, 3)),
                                       selected_goal=visits[(state, 1)], selected_cover=visits[(state, 2)],
                                       selected_random=visits[(state, 3)], q_goal=vals.get("TowardGoal", 0),
                                       q_cover=vals.get("TowardCover", 0), q_random=vals.get("RandomMove", 0),
                                       raw_path=str(run.relative_to(ROOT))))
    assert len(episode_rows) == 360 and len(checkpoint_rows) == 48 and len(frozen_rows) == 240
    OUT.mkdir(exist_ok=True)
    write(OUT / "four_tabular_400_30_training_episodes.csv", episode_rows)
    write(OUT / "four_tabular_400_30_checkpoint_curves.csv", checkpoint_rows)
    write(OUT / "four_tabular_400_30_frozen_evaluations.csv", frozen_rows)
    write(OUT / "four_tabular_400_30_state_actions.csv", state_rows)
    write(OUT / "four_tabular_400_30_cover_alias.csv", alias_rows)
    write_curve_svg(checkpoint_rows)
    print("PASS", len(episode_rows), "natural training episodes,", len(checkpoint_rows),
          "checkpoints,", len(frozen_rows), "frozen evaluations; protocol", protocol_hash)


if __name__ == "__main__":
    main()
