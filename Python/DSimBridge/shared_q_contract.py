"""Independent checks of opt-in synchronized-Q raw run artifacts."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def checkpoint_table_hash(data: dict) -> str:
    entries = sorted(data["QEntries"], key=lambda item: item["State"])
    if len({item["State"] for item in entries}) != len(entries):
        raise ValueError("duplicate Q state")
    if any(len(item["Q"]) != 3 for item in entries):
        raise ValueError("Q state must contain three actions")
    canonical = "".join("".join(f"{value:.9g}," for value in item["Q"]) + f"{item['State']};" for item in entries)
    return hashlib.sha1(canonical.encode()).hexdigest().upper()


def validate_scripted_actions(transitions: list[dict]) -> None:
    if any(int(row["Action"]) != 1 for row in transitions):
        raise ValueError("scripted TowardGoal control selected another action")


def validate_run(run: Path) -> dict:
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if not summary.get("SynchronizedQ") or not summary.get("Complete") or summary.get("ErrorCount"):
        raise ValueError("incomplete or erroneous synchronized-Q run")
    if summary["RunId"] != manifest["run_id"] or summary["GitSHA"] != manifest["git_sha"]:
        raise ValueError("run or source identity mismatch")
    episode_rows = []
    for path in run.rglob("episode_summary.csv"):
        with path.open(newline="", encoding="utf-8") as handle:
            episode_rows.extend(csv.DictReader(handle))
    keys = [(int(row["RunId"]), int(row["PairIndex"]), int(row["EpisodeId"])) for row in episode_rows]
    if len(keys) != len(set(keys)) or len(keys) != summary["CompletedEpisodes"]:
        raise ValueError("duplicate or missing completed episode")
    actions = sum(int(row["ExecutedActions"]) for row in episode_rows)
    if actions != summary["ExecutedActions"]:
        raise ValueError("executed-action count mismatch")
    budgets = summary.get("SynchronizedQActionBudgets")
    if budgets is not None:
        actual = [sum(int(row["ExecutedActions"]) for row in episode_rows if int(row["PairIndex"]) == pair)
                  for pair in range(len(budgets))]
        if actual != budgets or manifest.get("shared_q_action_budgets") != budgets:
            raise ValueError("exact shared-Q action budgets not met")
    evaluation = bool(summary.get("SynchronizedQEvaluationOnly"))
    transitions = []
    path = run / "shared_q_transitions.csv"
    if path.exists():
        with path.open(newline="", encoding="utf-8") as handle:
            transitions = list(csv.DictReader(handle))
    ids = [(int(row["PairIndex"]), int(row["EpisodeId"]), int(row["StepIndex"])) for row in transitions]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate collected transition")
    if manifest.get("shared_q_scripted_control"):
        validate_scripted_actions(transitions)
    if not evaluation and (len(transitions) != actions or summary["GlobalQUpdates"] != actions):
        raise ValueError("accepted transitions were lost or applied twice")
    accepted_by_pair = summary.get("SynchronizedQAcceptedActionsByPair")
    committed_by_pair = summary.get("SynchronizedQCommittedUpdatesByPair")
    if not evaluation and accepted_by_pair is not None:
        actual_by_pair = [sum(1 for row in transitions if int(row["PairIndex"]) == pair)
                          for pair in range(len(accepted_by_pair))]
        if actual_by_pair != accepted_by_pair or actual_by_pair != committed_by_pair:
            raise ValueError("accepted, finalized and committed counts differ")
    lifecycle_path = run / "shared_q_action_lifecycle.csv"
    if not evaluation and lifecycle_path.exists():
        with lifecycle_path.open(newline="", encoding="utf-8") as handle:
            lifecycle = list(csv.DictReader(handle))
        by_action = {}
        for row in lifecycle:
            key = (int(row["PairIndex"]), int(row["EpisodeId"]), int(row["StepIndex"]))
            by_action.setdefault(key, []).append(row["Stage"])
        for key in ids:
            stages = by_action.get(key, [])
            required = ("ActionRequested", "ActionAccepted", "ActionExecuting",
                        "AwaitingOutcome", "Finalized", "Committed")
            if any(stages.count(stage) != 1 for stage in required[1:]) or required[0] not in stages:
                raise ValueError(f"missing or duplicate lifecycle stage for {key}")
            if any(stages.index(a) >= stages.index(b) for a, b in zip(required, required[1:])):
                raise ValueError(f"out-of-order lifecycle stage for {key}")
    if not evaluation:
        by_episode = {}
        by_pair_versions = {}
        for row in transitions:
            key = (int(row["PairIndex"]), int(row["EpisodeId"]))
            by_episode[key] = by_episode.get(key, 0.0) + float(row["Reward"])
            by_pair_versions.setdefault(key[0], []).append(int(row["PolicyVersion"]))
        reward_path = run / "shared_q_rewards.csv"
        if reward_path.exists():
            with reward_path.open(newline="", encoding="utf-8") as handle:
                reward_rows = list(csv.DictReader(handle))
            remaining = {(int(row["PairIndex"]), int(row["EpisodeId"])): float(row["RemainingUnattributedReward"])
                         for row in reward_rows}
            if len(remaining) != len(episode_rows):
                raise ValueError("missing or duplicate reward attribution row")
            for row in episode_rows:
                key = (int(row["PairIndex"]), int(row["EpisodeId"]))
                if abs(by_episode.get(key, 0.0) - (float(row["TotalReward"]) - remaining[key])) > 0.001:
                    raise ValueError(f"reward components do not reconcile for pair/episode {key}")
                if ("FinishReason" in row and
                        any(reason in row["FinishReason"] for reason in
                            ("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout")) and
                        abs(remaining[key]) > 0.001 and key in by_episode):
                    raise ValueError(f"attributable terminal reward was not learned for {key}")
        if any(versions != sorted(versions) for versions in by_pair_versions.values()):
            raise ValueError("policy version moved backward")
    if evaluation and summary["GlobalQUpdates"] != 0:
        raise ValueError("frozen evaluation updated Q")
    checkpoints = sorted(run.glob("shared_q_policy_v*.json"))
    if not evaluation:
        has_initial = bool(checkpoints and checkpoints[0].stem == "shared_q_policy_v0000")
        if not checkpoints or len(checkpoints) != summary["PolicyVersion"] + int(has_initial):
            raise ValueError("missing policy checkpoint")
        if has_initial:
            initial = json.loads(checkpoints[0].read_text(encoding="utf-8"))
            if initial["QHashSHA1"] != checkpoint_table_hash(initial) or initial["QHashSHA1"] != summary.get("InitialQHashSHA1"):
                raise ValueError("initial Q checkpoint corrupt")
        last = json.loads(checkpoints[-1].read_text(encoding="utf-8"))
        if (last["QHashSHA1"] != checkpoint_table_hash(last) or
                last["AppliedTransitions"] != actions or
                last["PolicyVersion"] != summary["PolicyVersion"] or
                (summary.get("FinalQHashSHA1") and last["QHashSHA1"] != summary["FinalQHashSHA1"])):
            raise ValueError("final Q checkpoint corrupt or stale")
        collectors = last["Collectors"]
        if len(collectors) != summary["ActiveArenaCount"] or any(c["PolicyVersion"] != last["PolicyVersion"] for c in collectors):
            raise ValueError("collector snapshot version mismatch")
        for collector in collectors:
            pair = int(collector["PairIndex"])
            finalized = sum(1 for row in transitions if int(row["PairIndex"]) == pair)
            if ("CommittedUpdates" in collector and collector["CommittedUpdates"] != finalized or
                    "AcceptedActions" in collector and collector["AcceptedActions"] != finalized):
                raise ValueError(f"checkpoint action lifecycle count mismatch for pair {pair}")
    return {"run_id": summary["RunId"], "evaluation": evaluation,
            "episodes": len(keys), "actions": actions, "collected_transitions": len(transitions),
            "policy_version": summary["PolicyVersion"], "checkpoint_count": len(checkpoints), "pass": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate_run(args.run), indent=2))


if __name__ == "__main__":
    main()
