"""Read-only, source-linked summary of the verified tactical feature ablation."""

import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from analyze_four_tabular_state_alias import key

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "Saved/FourTabularFeatureAblationV1"
OUT = ROOT / "docs/data"
DECISION = re.compile(
    r"\[TacticalDecision\] Run=(\d+) Pair=(\d+) Episode=(\d+) Step=(\d+) "
    r"Encoding=(\d+) State=(-?\d+) Observation=([^ ]+) .*?CoverBetween=([01]) "
    r".*?Action=([123]) QGoal=([^\s]+) QCover=([^\s]+) QRandom=([^\s]+)")
SIGHT = re.compile(r"\[TacticalSight\] episode=(\d+) arena=(\d+) world=([\d.]+) blocked=([01]) hit_actor=([^ ]+)")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write(path, data):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)


def decisions(run_id):
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(
        encoding="utf-8-sig", errors="replace")
    parsed = []
    for match in DECISION.finditer(log):
        run, pair, episode, step, version, state, obs, protected, action, qg, qc, qr = match.groups()
        assert int(run) == run_id and int(pair) == 0
        parsed.append(dict(episode=int(episode), step=int(step), version=int(version),
                           state=int(state), obs=tuple(float(v) for v in obs.split("|")),
                           protected=int(protected), action=int(action),
                           q=(float(qg), float(qc), float(qr))))
    return log, parsed


def state_table(model):
    data = json.loads(model.read_text(encoding="utf-8-sig"))
    version = data["tacticalStateEncodingVersion"]
    tables = [data[k] for k in ("allStates", "qTableA", "qTableB") if k in data]
    q = defaultdict(lambda: [0.0, 0.0, 0.0])
    visited = set()
    for table in tables:
        for state in table:
            packed = int(state["key"]["packedKey"])
            visited.add(packed)
            for action in state["actions"]:
                slot = {"TowardGoal": 0, "TowardCover": 1, "RandomMove": 2}[action["botAction"]]
                q[packed][slot] += float(action["qValue"])
    return version, q, visited, sum(len(t) for t in tables)


def greedy(obs, version, q):
    values = q.get(key(obs, version), (0.0, 0.0, 0.0))
    return max(range(3), key=lambda i: values[i]) + 1


def sampled_cover_seconds(log):
    samples = defaultdict(list)
    for episode, arena, world, blocked, actor in SIGHT.findall(log):
        if int(arena) == 0:
            samples[int(episode)].append((float(world), int(blocked), actor))
    blocked_seconds = cover_seconds = 0.0
    for group in samples.values():
        for (start, blocked, actor), (end, _, _) in zip(group, group[1:]):
            if blocked:
                interval = max(0.0, min(0.25, end - start))
                blocked_seconds += interval
                if actor.startswith("BP_Cover") or "Hornbeam" in actor:
                    cover_seconds += interval
    return blocked_seconds, cover_seconds, sum(len(group) for group in samples.values())


def main():
    training = rows(RAW / "training_index.csv")
    frozen = rows(RAW / "evaluation_index.csv")
    assert len(training) == 24 and len(frozen) == 240
    assert {int(r["run_id"]) for r in training} == set(range(12900, 12924))
    assert {int(r["run_id"]) for r in frozen} == set(range(13000, 13240))
    model_rows, frozen_rows, paired, policy_rows = [], [], [], []
    models = {}
    for tr in training:
        run_id = int(tr["run_id"])
        version = int(tr["version"])
        run = ROOT / tr["raw_path"]
        log, train_decisions = decisions(run_id)
        assert len(train_decisions) == int(tr["transitions"])
        model = next(run.glob("Arena_00_*/checkpoint_ep_010.json"))
        stored_version, q, visited, entries = state_table(model)
        assert stored_version == version
        models[run_id] = (version, q, visited)
        by_key = defaultdict(set)
        for d in train_decisions:
            by_key[d["state"]].add(d["protected"])
        related = [r for r in frozen if int(r["training_run_id"]) == run_id]
        assert len(related) == 10
        for checkpoint_episode in (0, 10):
            batch = [r for r in related if int(r["checkpoint_episode"]) == checkpoint_episode]
            assert len(batch) == 5
            outcomes = Counter(r["terminal"].split("::")[-1] for r in batch)
            model_rows.append(dict(training_run_id=run_id, algorithm=tr["algorithm"],
                                   training_seed=tr["seed"], encoding=version,
                                   checkpoint_episode=checkpoint_episode,
                                   training_goals=tr["goals"], training_deaths=tr["deaths"],
                                   training_crashes=tr["crashes"], training_timeouts=tr["timeouts"],
                                   training_transitions=tr["transitions"], training_updates=tr["updates"],
                                   training_distinct_decision_keys=len(by_key),
                                   training_cover_alias_keys=sum(len(v) > 1 for v in by_key.values()),
                                   final_checkpoint_table_entries=entries,
                                   frozen_goals_of_5=outcomes["GoalReached"],
                                   frozen_deaths_of_5=outcomes["BotKilledByDrone"],
                                   frozen_crashes_of_5=outcomes["DroneCrashed"],
                                   frozen_timeouts_of_5=outcomes["Timeout"],
                                   frozen_mean_return=round(sum(float(r["reward"]) for r in batch) / 5, 6),
                                   frozen_unique_step_hashes_of_5=len({r["step_sha256"] for r in batch}),
                                   frozen_run_ids="|".join(r["run_id"] for r in batch),
                                   source_sha=tr["source_sha"], raw_path=tr["raw_path"]))
    for fr in frozen:
        run_id = int(fr["run_id"])
        run = ROOT / fr["raw_path"]
        log, ds = decisions(run_id)
        assert len(ds) == int(fr["actions"])
        assert all(d["version"] == int(fr["version"]) for d in ds)
        sight_seconds, cover_seconds, sight_samples = sampled_cover_seconds(log)
        transitions = rows(run / "transition_trace.csv")
        initial = math.hypot(*ds[0]["obs"][:2]) * 10000
        final_obs = tuple(float(v) for v in transitions[-1]["observation"].split("|"))
        final = math.hypot(*final_obs[:2]) * 10000
        protected = [d for d in ds if d["protected"]]
        leave_attempts = sum(d["protected"] and d["action"] == 1 for d in ds)
        source = re.findall(r"\[AttackBlocked\][^\n]*", log)
        cover_hit = sum("actor=BP_Cover" in line or "Hornbeam" in line for line in source)
        fr = dict(fr, cover_reached_transitions=sum(int(r["cover_reached"]) for r in transitions),
                  attack_blocked_events=len(source), attack_blocked_cover_actor_events=cover_hit,
                  sight_samples=sight_samples, sampled_protected_seconds=round(sight_seconds, 3),
                  sampled_cover_actor_seconds=round(cover_seconds, 3),
                  protected_decisions=len(protected),
                  protected_goal_actions=sum(d["action"] == 1 for d in protected),
                  protected_cover_actions=sum(d["action"] == 2 for d in protected),
                  protected_random_actions=sum(d["action"] == 3 for d in protected),
                  leave_cover_goal_decisions=leave_attempts,
                  goal_progress_cm=round(initial - final, 3))
        frozen_rows.append(fr)
    for algorithm in ("td_q_learning", "double_q_learning"):
        for seed in (16020, 16021, 16022):
            items = [r for r in model_rows if r["algorithm"] == algorithm and int(r["training_seed"]) == seed]
            for checkpoint in (0, 10):
                by_version = {int(r["encoding"]): r for r in items if int(r["checkpoint_episode"]) == checkpoint}
                assert set(by_version) == {1, 3, 4, 5}
                a = by_version[1]
                for version in (3, 4, 5):
                    b = by_version[version]
                    paired.append(dict(algorithm=algorithm, training_seed=seed, checkpoint_episode=checkpoint,
                                       contrast=f"{version}-1", a_run_id=a["training_run_id"],
                                       other_run_id=b["training_run_id"],
                                       a_goals_of_5=a["frozen_goals_of_5"],
                                       other_goals_of_5=b["frozen_goals_of_5"],
                                       goal_difference=b["frozen_goals_of_5"] - a["frozen_goals_of_5"],
                                       a_mean_return=a["frozen_mean_return"],
                                       other_mean_return=b["frozen_mean_return"],
                                       a_transitions=a["training_transitions"],
                                       other_transitions=b["training_transitions"],
                                       a_visited_keys=a["training_distinct_decision_keys"],
                                       other_visited_keys=b["training_distinct_decision_keys"]))
            # Compare A and B on the same recorded, physically protected
            # decision observations pooled from all four final frozen policies.
            a_run = int(by_version[1]["training_run_id"])
            b_run = int(by_version[3]["training_run_id"])
            evaluation_ids = [13000 + (int(item["training_run_id"]) - 12900) * 10 + 5 + offset
                              for item in by_version.values() for offset in range(5)]
            for evaluation_id in evaluation_ids:
                _, ds = decisions(evaluation_id)
                for d in ds:
                    if not d["protected"]:
                        continue
                    a_version, a_q, a_visited = models[a_run]
                    b_version, b_q, b_visited = models[b_run]
                    policy_rows.append(dict(algorithm=algorithm, training_seed=seed,
                                            observation_run_id=evaluation_id,
                                            observation_step=d["step"], a_state=key(d["obs"], a_version),
                                            b_state=key(d["obs"], b_version),
                                            a_seen=int(key(d["obs"], a_version) in a_visited),
                                            b_seen=int(key(d["obs"], b_version) in b_visited),
                                            a_greedy_action=greedy(d["obs"], a_version, a_q),
                                            b_greedy_action=greedy(d["obs"], b_version, b_q),
                                            protected=1))
    OUT.mkdir(exist_ok=True)
    write(OUT / "four_tabular_feature_ablation_training_models.csv", model_rows)
    write(OUT / "four_tabular_feature_ablation_training_episodes.csv", rows(RAW / "training_episodes.csv"))
    write(OUT / "four_tabular_feature_ablation_frozen_episodes.csv", frozen_rows)
    write(OUT / "four_tabular_feature_ablation_paired.csv", paired)
    if policy_rows:
        write(OUT / "four_tabular_feature_ablation_protected_policy.csv", policy_rows)
    print(f"PASS {len(training)} training, {len(frozen)} frozen, {len(policy_rows)} common protected observations")


if __name__ == "__main__":
    main()
