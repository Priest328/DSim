"""Read-only contract for the measured Tactical Medium bot-speed discrepancy."""
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/data/four_tabular_speed_diagnostic.json"
RUNS = (10200, 10505, 10620, 10700, 10701, 10702)
TRACE_NAMES = ("step_trace.csv", "transition_trace.csv", "event_trace.csv")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(run_id):
    root = ROOT / f"Saved/Experiments/Run_{run_id}"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8-sig"))
    episode = next(csv.DictReader(next(root.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    speed = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", log)
    assert speed and summary["Complete"] and summary["ErrorCount"] == 0
    assert int(episode["EpisodeSeed"]) == 9720
    return dict(run_id=run_id, git_sha=manifest["git_sha"], command=manifest["command"],
                original_speed_cm_s=float(speed[1]), requested_speed_cm_s=float(speed[2]),
                effective_speed_cm_s=float(speed[3]), goal=summary["GoalReached"],
                death=summary["BotKilledByDrone"], episode_duration_sim_s=float(episode["EpisodeDuration"]),
                actions=summary["ExecutedActions"], trace_sha256={name: sha(root / name) for name in TRACE_NAMES})


def first_divergence(left_id, right_id):
    left = csv.DictReader((ROOT / f"Saved/Experiments/Run_{left_id}/step_trace.csv").open(encoding="utf-8-sig", newline=""))
    right = csv.DictReader((ROOT / f"Saved/Experiments/Run_{right_id}/step_trace.csv").open(encoding="utf-8-sig", newline=""))
    for a, b in zip(left, right):
        if any(a[field] != b[field] for field in ("bot_x", "bot_y", "bot_z", "drone_x", "drone_y", "drone_z", "current_action")):
            return dict(world_step=int(a["world_step"]), left_bot_x_cm=float(a["bot_x"]),
                        right_bot_x_cm=float(b["bot_x"]), left_action=int(a["current_action"]),
                        right_action=int(b["current_action"]))
    raise AssertionError("Expected physical trajectory divergence")


def main():
    runs = {run_id: read(run_id) for run_id in RUNS}
    for a, b in ((10700, 10701), (10505, 10702)):
        assert all(runs[a]["trace_sha256"][name] == runs[b]["trace_sha256"][name] for name in TRACE_NAMES)
    assert runs[10700]["goal"] == runs[10701]["goal"] == 1
    assert runs[10505]["death"] == runs[10702]["death"] == 1
    assert runs[10700]["effective_speed_cm_s"] == runs[10701]["effective_speed_cm_s"] == 800
    assert runs[10505]["effective_speed_cm_s"] == runs[10702]["effective_speed_cm_s"] == 200
    divergence = first_divergence(10701, 10702)
    assert divergence["world_step"] == 39 and divergence["left_action"] == divergence["right_action"] == 1
    seed_hashes = {run_id: sha(ROOT / f"Saved/Experiments/Run_{run_id}/step_trace.csv") for run_id in range(10620, 10625)}
    assert len(set(seed_hashes.values())) == 1
    payload = dict(source_revision=runs[10700]["git_sha"], map_sha256=sha(ROOT / "Content/Maps/L_TestMap.umap"),
                   tactical_scenario_sha256=sha(ROOT / "Python/DSimBridge/configs/tactical_medium_v2.json"),
                   runs=list(runs.values()), first_divergence_800_vs_200=divergence,
                   scripted_seed_trace_sha256=seed_hashes)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: same-speed backend traces identical; first speed divergence at step {divergence['world_step']}")


if __name__ == "__main__":
    main()
