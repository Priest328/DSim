"""Run source-locked 800 cm/s tactical controls; never overwrite a RunId."""
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ROOT, RUNNER, common

CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_tactical_800_v2.json"
EMPTY = ROOT / "Python/DSimBridge/configs/four_tabular_800_empty_td.json"
OUT = ROOT / "Saved/FourTabular800ControlsV2"
CONTROLS = ("empty_td_q_learning", "TowardGoal", "TowardCover", "CoverThenGoal")
TRACE_NAMES = ("step_trace.csv", "transition_trace.csv", "event_trace.csv")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def one(run_id, name, seed, config_hash):
    run = ROOT / f"Saved/Experiments/Run_{run_id}"
    if run.exists():
        raise RuntimeError(f"Refusing existing Run_{run_id}")
    args = common()
    args += ["--tactical-bot-speed", "-1", "--tactical-sight-audit", "--config-sha256", config_hash,
             "--scenario-seed", str(seed), "--episodes", "1", "--timeout", "150"]
    if name == "empty_td_q_learning":
        args += ["--algorithm-source", "1", "--tactical-tabular-td-v1", "--evaluation-table", str(EMPTY)]
    else:
        index = args.index("--only-pair")
        del args[index:index + 2]
        args += ["--all-pairs-rl", "--scripted-policy", name]
    with (OUT / f"Run_{run_id}_runner.log").open("w", encoding="utf-8") as handle:
        result = subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *args],
                                cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"Run_{run_id} failed; see runner log")
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    episode = next(csv.DictReader(next(run.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    speed = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", log)
    assert speed and float(speed[2]) == -1 and float(speed[3]) == 800
    assert "-DSimTacticalBotSpeedCmS=-1" in " ".join(manifest["command"])
    assert manifest["config_sha256"] == config_hash and manifest["scenario_seed"] == seed
    assert summary["Complete"] and summary["ErrorCount"] == 0 and summary["CompletedEpisodes"] == 1
    assert int(episode["EpisodeSeed"]) == seed
    assert summary["GoalReached"] + summary["BotKilledByDrone"] + summary["DroneCrashed"] + summary["Timeout"] == 1
    assert summary.get("TacticalTabularV1Updates", 0) == 0
    if name == "empty_td_q_learning":
        metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"] == sha(EMPTY)
    steps = list(csv.DictReader((run / "step_trace.csv").open(encoding="utf-8-sig", newline="")))
    assert steps and int(steps[-1]["world_step"]) >= int(steps[0]["world_step"])
    sight = re.findall(r"\[TacticalSight\].*?blocked=([01])", log)
    return dict(run_id=run_id, control=name, episode_seed=seed, git_sha=manifest["git_sha"],
                terminal=episode["FinishReason"].split("::")[-1], actions=summary["ExecutedActions"],
                reward=episode["TotalReward"], duration_sim_s=episode["EpisodeDuration"],
                toward_goal=episode["TowardGoalCount"], toward_cover=episode["TowardCoverCount"],
                random_move=episode["RandomMoveCount"], start_bot_x=steps[0]["bot_x"],
                final_bot_x=steps[-1]["bot_x"], start_drone_x=steps[0]["drone_x"],
                final_drone_x=steps[-1]["drone_x"], visibility_blocked_samples=sight.count("1"),
                visibility_exposed_samples=sight.count("0"),
                step_sha256=sha(run / "step_trace.csv"), transition_sha256=sha(run / "transition_trace.csv"),
                event_sha256=sha(run / "event_trace.csv"), raw_path=f"Saved/Experiments/Run_{run_id}")


def write(rows):
    path = OUT / "controls.csv"
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["status"] == "CONTROLS_PENDING_DISCRIMINATION_GATE"
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    assert config["controls"] == list(CONTROLS)
    assert config["development_episode_seeds"] == [9720, 9721, 9722, 9730, 9820]
    config_hash = sha(CONFIG).upper()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for control_index, name in enumerate(CONTROLS):
        for seed_index, seed in enumerate(config["development_episode_seeds"]):
            run_id = 10800 + 5 * control_index + seed_index
            rows.append(one(run_id, name, seed, config_hash))
            write(rows)
            print(f"PASS Run_{run_id}: {name} seed={seed} {rows[-1]['terminal']}", flush=True)
    print(f"PASS {len(rows)} 800 cm/s controls; protocol SHA-256 {config_hash}", flush=True)


if __name__ == "__main__":
    main()
