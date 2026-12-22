"""Read-only evidence checks for controlled physical tactical terminal runs."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def check(run_id, reason):
    run = ROOT / "Saved" / "Experiments" / f"Run_{run_id}"
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    rows = list(csv.DictReader((run / "transition_trace.csv").open(encoding="utf-8-sig", newline="")))
    episodes = list(csv.DictReader(next(run.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    log = (ROOT / "Saved" / "Logs" / f"DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["CompletedEpisodes"] == len(episodes) == 1
    assert summary["ExecutedActions"] == summary["TacticalTabularV1Updates"] == len(rows) > 0
    assert episodes[0]["FinishReason"].endswith(reason)
    assert sum(int(r["terminated"]) or int(r["truncated"]) for r in rows) == 1
    assert (int(rows[-1]["terminated"]), int(rows[-1]["truncated"])) == ((0, 1) if reason == "Timeout" else (1, 0))
    assert abs(sum(float(r["reward"]) for r in rows) - float(episodes[0]["TotalReward"])) < 0.00015
    assert "unassignedReward=0.0000" in log
    if reason == "DroneCrashed":
        assert manifest["drone_crash_probe"] and summary["DroneCrashed"] == 1 and summary["BotKilledByDrone"] == 0
        assert "source=EnvironmentCollision" in log
        assert "[DroneCrashProbe]" in log and "blocking=1 penetration=0" in log
        assert "Test Completed. Result={Success} Name={RuntimeCrashPath}" in log
        assert log.count("[DroneTerminalNotify] reason=DroneCrashed pair=0 episode=1") == 1
    else:
        assert manifest["tactical_tabular_timeout_probe"] and summary["Timeout"] == 1
        assert "[TacticalTabularTimeoutProbe]" in log
        duration = float(episodes[0]["EpisodeDuration"])
        assert 65.0 <= duration <= 65.0 + 1.0 / 60.0 + 0.02, duration
    print(f"PASS Run_{run_id}: {reason}, actions={len(rows)}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--reason", choices=("DroneCrashed", "Timeout"), required=True)
    p.add_argument("run_ids", nargs="+", type=int)
    a = p.parse_args()
    for run_id in a.run_ids:
        check(run_id, a.reason)
