"""Read-only snapshot of current DSim runs, safe while PPO evaluation is writing.

Usage (project root):
  uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/thesis_live_snapshot.py

Outputs are explicitly LIVE/INTERIM until an evaluation's run_summary confirms completion.
No Unreal launch, no model changes, no experiment locks, no external dependencies.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAVED = ROOT / "Saved" / "Experiments"
OUT = ROOT / "Saved" / "ThesisFinalResults"
TRAIN_RUN = 2100
EVAL_RUN = 2101


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    # The UE CSV can be appended concurrently. Exclude unfinished/partial rows.
    try:
        with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
            rows = list(csv.DictReader(handle))
    except OSError:
        return []
    clean = []
    for row in rows:
        try:
            if row.get("SaveSucceeded") != "1" or row.get("ErrorCount") != "0":
                continue
            int(row["EpisodeId"])
            float(row["TotalReward"])
            float(row["EpisodeDuration"])
            int(row["ExecutedActions"])
            for field in ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount"):
                int(row[field])
            if not row.get("FinishReason", "").startswith("EDSimEpisodeFinishReason::"):
                continue
        except (ValueError, KeyError, TypeError):
            continue
        clean.append(row)
    return clean


def all_episodes(run: int) -> list[dict]:
    base = SAVED / f"Run_{run}"
    return [row for csv_path in sorted(base.glob("Arena_*/episode_summary.csv"))
            for row in read_csv_rows(csv_path)]


def summary(run: int, expected: int | None = None) -> dict:
    rows = all_episodes(run)
    reasons = Counter(row["FinishReason"].split("::")[-1] for row in rows)
    actions = {field: sum(int(row[field]) for row in rows)
               for field in ("TowardGoalCount", "TowardCoverCount", "RandomMoveCount")}
    data = read_json(SAVED / f"Run_{run}" / "run_summary.json")
    finished = bool(data.get("Complete") and not data.get("ErrorCount") and
                    (expected is None or len(rows) == expected) and
                    len(rows) == int(data.get("CompletedEpisodes", -1)))
    n = len(rows)
    return {
        "run_id": run,
        "status": "COMPLETE" if finished else "INTERIM_OR_INCOMPLETE",
        "valid_finished_episode_rows": n,
        "expected_episode_rows": expected,
        "goal_count": reasons["GoalReached"],
        "killed_count": reasons["BotKilledByDrone"],
        "crash_count": reasons["DroneCrashed"],
        "timeout_count": reasons["Timeout"],
        "goal_rate": reasons["GoalReached"] / n if n else None,
        "mean_episode_reward": round(sum(float(r["TotalReward"]) for r in rows) / n, 6) if n else None,
        "mean_simulated_episode_seconds": round(sum(float(r["EpisodeDuration"]) for r in rows) / n, 4) if n else None,
        "executed_actions": sum(int(row["ExecutedActions"]) for row in rows),
        "action_distribution": actions,
        "wall_seconds_completed_run": data.get("WallSeconds") if finished else None,
    }


def main() -> None:
    training = read_json(SAVED / f"Run_{TRAIN_RUN}" / "training_summary.json")
    train_run = read_json(SAVED / f"Run_{TRAIN_RUN}" / "run_summary.json")
    data = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "interpretation": "Interim snapshot; do not present incomplete evaluation as final outcome",
        "ppo_training": {
            "run_id": TRAIN_RUN,
            "training_complete": bool(train_run.get("Complete") and train_run.get("ErrorCount") == 0 and
                                      training.get("valid_executed_steps") == 2048),
            "valid_executed_steps": training.get("valid_executed_steps"),
            "training_episode_count": training.get("completed_episodes"),
            "mean_training_episode_reward": training.get("mean_episode_reward"),
            "training_wall_seconds": training.get("wall_seconds"),
            "goal_count": train_run.get("GoalReached"),
            "killed_count": train_run.get("BotKilledByDrone"),
            "timeout_count": train_run.get("Timeout"),
            "model_checkpoint_exists": (SAVED / f"Run_{TRAIN_RUN}" / "ppo_model.zip").is_file(),
        },
        "ppo_evaluation": summary(EVAL_RUN, 50),
        "tabular_raw_run_summaries": [summary(1300), summary(1301)],
        "note": "For certified tabular progress use resumable_training.py status (checkpoint ledger), not raw CSV rows.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "THESIS_LIVE_SNAPSHOT.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["run_id", "status", "valid_finished_episode_rows", "expected_episode_rows", "goal_count",
              "killed_count", "crash_count", "timeout_count", "goal_rate", "mean_episode_reward",
              "mean_simulated_episode_seconds", "executed_actions", "wall_seconds_completed_run"]
    with (OUT / "THESIS_LIVE_EPISODES.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for name in ("ppo_evaluation",):
            writer.writerow({k: data[name].get(k) for k in fields})
        for item in data["tabular_raw_run_summaries"]:
            writer.writerow({k: item.get(k) for k in fields})
    print(json.dumps({"snapshot": str(path), "ppo_training": data["ppo_training"],
                      "ppo_evaluation": data["ppo_evaluation"],
                      "tabular_raw_run_summaries": data["tabular_raw_run_summaries"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
