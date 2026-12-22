"""Read raw UE pilot artifacts and write source-linked episode tables."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "Saved/FourTabularPilotV1/results.csv"
OUT = ROOT / "docs/data"


def write(path, records):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def main():
    index = list(csv.DictReader(INDEX.open(encoding="utf-8", newline="")))
    assert len(index) == 72
    training = [r for r in index if r["kind"] == "training"]
    evaluation = [r for r in index if r["kind"] == "evaluation"]
    assert len(training) == 12 and len(evaluation) == 60
    episodes = []
    run_summaries = []
    for row in index:
        run_id = int(row["run_id"])
        run = ROOT / f"Saved/Experiments/Run_{run_id}"
        summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
        assert summary["Complete"] and summary["ErrorCount"] == 0
        assert summary["ExecutedActions"] == int(row["transitions"])
        assert summary["TacticalTabularV1Updates"] == int(row["updates"])
        run_summaries.append(dict(kind=row["kind"], run_id=run_id, algorithm=row["algorithm"],
                                  train_seed=row["train_seed"], eval_seed=row["eval_seed"],
                                  git_sha=manifest["git_sha"], episodes=summary["CompletedEpisodes"],
                                  transitions=summary["ExecutedActions"], updates=summary["TacticalTabularV1Updates"],
                                  goals=summary["GoalReached"], deaths=summary["BotKilledByDrone"],
                                  crashes=summary["DroneCrashed"], timeouts=summary["Timeout"],
                                  wall_seconds=summary["WallSeconds"], model_sha256=row["model_sha256"],
                                  raw_path=f"Saved/Experiments/Run_{run_id}"))
        episode_file = next(run.glob("Arena_00_*/episode_summary.csv"))
        for episode in csv.DictReader(episode_file.open(encoding="utf-8-sig", newline="")):
            episodes.append(dict(kind=row["kind"], run_id=run_id, algorithm=row["algorithm"],
                                 train_seed=row["train_seed"], eval_seed=row["eval_seed"],
                                 episode_id=episode["EpisodeId"], episode_seed=episode["EpisodeSeed"],
                                 finish_reason=episode["FinishReason"].split("::")[-1],
                                 reward=episode["TotalReward"], duration_sim_s=episode["EpisodeDuration"],
                                 actions=episode["ExecutedActions"], toward_goal=episode["TowardGoalCount"],
                                 toward_cover=episode["TowardCoverCount"], random_move=episode["RandomMoveCount"],
                                 raw_path=f"Saved/Experiments/Run_{run_id}/{episode_file.parent.name}/episode_summary.csv"))
    assert len(episodes) == 180
    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "four_tabular_pilot_runs.csv", run_summaries)
    write(OUT / "four_tabular_pilot_episodes.csv", episodes)
    print(f"PASS: {len(training)} training runs, {len(evaluation)} frozen runs, {len(episodes)} natural episodes")


if __name__ == "__main__":
    main()
