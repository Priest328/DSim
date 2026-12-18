"""Validate opt-in fixed-clock 65 s timeout probes from UE raw logs and CSV."""
import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path

EVENT = re.compile(r"\[TimeoutProbe\] phase=(scheduled|fired) pair=(\d+) episode=(\d+) "
                   r"world=([\d.]+) manager_start=([\d.]+) fixed_steps=(\d+)")


def validate(run: Path, log: Path, expected_episodes: int, fps: int = 60) -> dict:
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
    with next(run.rglob("episode_summary.csv")).open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    with (run / "event_trace.csv").open(newline="", encoding="utf-8") as source:
        events = Counter((int(r["episode_id"]), r["event"]) for r in csv.DictReader(source)
                         if r["event"] == "start" or r["event"].startswith("terminal_"))
    timeline = {}
    for match in EVENT.finditer(log.read_text(encoding="utf-8", errors="replace")):
        phase, pair, episode, world, started, steps = match.groups()
        if int(pair) != 0:
            continue
        key = int(episode), phase
        if key in timeline:
            raise ValueError(f"duplicate timeout log event {key}")
        timeline[key] = {"world_seconds": float(world), "episode_started_seconds": float(started),
                         "manager_tick_count": int(steps)}
    checks = {
        "complete": summary["Complete"] and summary["ErrorCount"] == 0,
        "episode_count": summary["CompletedEpisodes"] == summary["Timeout"] == len(rows) == expected_episodes,
        "no_actions": summary["ExecutedActions"] == 0 and all(int(row["ExecutedActions"]) == 0 for row in rows),
        "unique_episodes": sorted(int(row["EpisodeId"]) for row in rows) == list(range(1, expected_episodes + 1)),
        "one_terminal": all(events[episode, "start"] == events[episode, "terminal_4"] == 1
                            for episode in range(1, expected_episodes + 1)),
        "duration_65": all(abs(float(row["EpisodeDuration"]) - 65.0) <= 0.0002 for row in rows),
        "timeout_reward_once": all(row["FinishReason"].endswith("::Timeout") and
                                   abs(float(row["TotalReward"]) + 0.2) <= 0.0002 for row in rows),
        "deadline_world_time": all((episode, "scheduled") in timeline and (episode, "fired") in timeline and
            abs(timeline[episode, "fired"]["world_seconds"] -
                timeline[episode, "fired"]["episode_started_seconds"] - 65.0) <= 0.0002
            for episode in range(1, expected_episodes + 1)),
        "deadline_logical_step": all((episode, "fired") in timeline and
            round((timeline[episode, "fired"]["world_seconds"] -
                   timeline[episode, "fired"]["episode_started_seconds"]) * fps) == 65 * fps
            for episode in range(1, expected_episodes + 1)),
        "finite": all(math.isfinite(float(row["EpisodeDuration"])) and
                      math.isfinite(float(row["TotalReward"])) for row in rows),
    }
    if expected_episodes > 1:
        checks["reset_gap"] = all(abs(timeline[episode + 1, "scheduled"]["world_seconds"] -
                timeline[episode, "fired"]["world_seconds"] - 1.0) <= 0.0002
                for episode in range(1, expected_episodes))
    return {"run": str(run), "checks": checks, "pass": all(checks.values()),
            "episodes": [{"id": int(row["EpisodeId"]), "seed": int(row["EpisodeSeed"]),
                          "duration_seconds": float(row["EpisodeDuration"]),
                          "reward": float(row["TotalReward"]),
                          "fired": timeline.get((int(row["EpisodeId"]), "fired"))} for row in rows],
            "manager_world_ticks_at_end": summary["FixedWorldSteps"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", required=True, help="RunId:episode_count,...")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = [validate(Path(f"Saved/Experiments/Run_{run}"),
                        Path(f"Saved/Logs/DSim_Cpp_{run}.log"), int(count))
               for run, count in (item.split(":") for item in args.runs.split(","))]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"runs": results, "all_pass": all(r["pass"] for r in results)},
                                      indent=2), encoding="utf-8")
    print(f"Timeout contract PASS {sum(r['pass'] for r in results)}/{len(results)} Runs")


if __name__ == "__main__":
    main()
