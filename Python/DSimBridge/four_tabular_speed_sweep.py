"""Run the frozen scripted Tactical Medium V2 speed sweep sequentially."""
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ROOT, RUNNER, common

CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_speed_sweep_v1.json"
OUT = ROOT / "Saved/FourTabularSpeedSweepV1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_one(run_id, speed, policy, seed, protocol_hash, stage1=True):
    run = ROOT / f"Saved/Experiments/Run_{run_id}"
    if run.exists() and run_id != 11000:
        raise RuntimeError(f"Refusing existing Run_{run_id}")
    args = common()
    index = args.index("--only-pair")
    del args[index:index + 2]
    args += ["--all-pairs-rl", "--scripted-policy", policy, "--time-scale", "1", "--tactical-bot-speed", str(speed),
             "--tactical-sight-audit", "--attack-dive-audit",
             "--config-sha256", protocol_hash, "--scenario-seed", str(seed), "--episodes", "1", "--timeout", "150"]
    if stage1:
        args.append("--four-tabular-speed-sweep")
    if not run.exists():
        log_path = OUT / f"Run_{run_id}_runner.log"
        with log_path.open("w", encoding="utf-8") as handle:
            process = subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *args],
                                     cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
        if process.returncode:
            raise RuntimeError(f"Run_{run_id} failed with code {process.returncode}; see {log_path}")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    episode = next(csv.DictReader(next(run.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    ue_log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    match = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", ue_log)
    assert match and float(match[2]) == float(speed) and float(match[3]) == float(speed)
    recorded_speed = next(float(arg.split("=", 1)[1]) for arg in manifest["command"]
                          if arg.startswith("-DSimTacticalBotSpeedCmS="))
    assert recorded_speed == float(speed)
    assert manifest["config_sha256"] == protocol_hash and manifest["scenario_seed"] == seed
    assert f"-DSimScriptedPolicy={policy}" in manifest["command"]
    assert summary["Complete"] and summary["ErrorCount"] == 0 and summary["CompletedEpisodes"] == 1
    assert int(episode["EpisodeSeed"]) == seed
    assert summary["GoalReached"] + summary["BotKilledByDrone"] + summary["DroneCrashed"] + summary["Timeout"] == 1
    steps = list(csv.DictReader((run / "step_trace.csv").open(encoding="utf-8-sig", newline="")))
    events = list(csv.DictReader((run / "event_trace.csv").open(encoding="utf-8-sig", newline="")))
    assert steps
    movement_cm = 0.0
    for before, after in zip(steps, steps[1:]):
        movement_cm += math.dist(tuple(float(before[f"bot_{axis}"]) for axis in "xyz"),
                                 tuple(float(after[f"bot_{axis}"]) for axis in "xyz"))
    goal_x, goal_y, goal_z = 2968.832, 6233.596, -10.0
    initial_distance = math.dist(tuple(float(steps[0][f"bot_{axis}"]) for axis in "xyz"), (goal_x, goal_y, goal_z))
    final_distance = math.dist(tuple(float(steps[-1][f"bot_{axis}"]) for axis in "xyz"), (goal_x, goal_y, goal_z))
    blocked = re.findall(r"\[TacticalSight\].*?blocked=([01])", ue_log)
    terminal_source = re.findall(r"\[DroneTerminalSource\].*?source=([A-Za-z0-9_]+)", ue_log)
    return dict(run_id=run_id, speed_cm_s=speed, policy=policy, episode_seed=seed, git_sha=manifest["git_sha"],
                terminal=episode["FinishReason"].split("::")[-1], terminal_source=terminal_source[-1] if terminal_source else "",
                actions=summary["ExecutedActions"], reward=episode["TotalReward"], duration_sim_s=episode["EpisodeDuration"],
                goal_progress_cm=round(initial_distance - final_distance, 3), movement_distance_cm=round(movement_cm, 3),
                start_bot_x=steps[0]["bot_x"], final_bot_x=steps[-1]["bot_x"],
                blocked_sight_samples=blocked.count("1"), exposed_sight_samples=blocked.count("0"),
                blocking_collision_events=sum(int(event["blocking_hit"]) for event in events),
                toward_goal=episode["TowardGoalCount"], toward_cover=episode["TowardCoverCount"],
                random_move=episode["RandomMoveCount"], step_sha256=sha(run / "step_trace.csv"),
                transition_sha256=sha(run / "transition_trace.csv"), event_sha256=sha(run / "event_trace.csv"),
                raw_path=f"Saved/Experiments/Run_{run_id}")


def write_rows(rows):
    path = OUT / "stage1.csv"
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["status"] == "PREDECLARED_DIAGNOSTIC_ONLY" and config["training_allowed"] is False
    assert config["speeds_cm_s"] == [200, 300, 400, 500, 600, 700, 800]
    assert config["controls"] == ["TowardGoal", "TowardCover", "CoverThenGoal"]
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    protocol_hash = sha(CONFIG).upper()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for speed_index, speed in enumerate(config["speeds_cm_s"]):
        for policy_index, policy in enumerate(config["controls"]):
            run_id = 11000 + speed_index * 3 + policy_index
            rows.append(run_one(run_id, speed, policy, config["stage1_episode_seed"], protocol_hash))
            write_rows(rows)
            print(f"PASS Run_{run_id}: {speed} cm/s {policy} -> {rows[-1]['terminal']}", flush=True)
    print(f"PASS stage 1: {len(rows)} physical controls; protocol SHA-256 {protocol_hash}", flush=True)


if __name__ == "__main__":
    main()
