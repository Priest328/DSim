"""Sequential, resumable-by-verification paired v1/v2 10-episode state study.

Existing complete Runs are verified and reused; incomplete Runs are never overwritten.
"""
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ROOT, RUNNER, ALGOS, VALIDATORS, common

CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_state_v1_v2_400_v2.json"
OUT = ROOT / "Saved/FourTabularStateV1V2_Protocol2"
BASE_SOURCE_SHA = "ec2e4d6d2d491e8b98d9af5f24115a53e078e85f"
ENGINE_DLL_SHA = "1a0896e1936f7df623fe495dc9601ee5187dcad305b1b29aeee61fe531b437dd"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def save_csv(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def run_or_verify(run_id, args):
    run = ROOT / f"Saved/Experiments/Run_{run_id}"
    if run.exists():
        # An interrupted Run cannot be retried under the same identity.
        if not (run / "manifest.json").is_file() or not (run / "run_summary.json").is_file():
            raise RuntimeError(f"Incomplete existing Run_{run_id}; preserve and stop")
        return run
    with (OUT / f"Run_{run_id}_runner.log").open("w", encoding="utf-8") as handle:
        result = subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *common(), *args],
                                cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"Run_{run_id} failed ({result.returncode}); see runner log")
    return run


def verify(run, seed, training, config_hash, state_version, model_hash=None):
    rid = int(run.name.removeprefix("Run_"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    episode_rows = read_csv(next(run.glob("Arena_00_*/episode_summary.csv")))
    transition_rows = read_csv(run / "transition_trace.csv")
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
    speed = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", log)
    assert speed and float(speed[2]) == float(speed[3]) == 400.0, f"Run_{rid}: speed"
    assert manifest["run_id"] == rid and manifest["scenario_seed"] == seed
    assert manifest["config_sha256"] == config_hash
    assert manifest["tactical_state_encoding_version"] == state_version
    assert summary["TabularStateEncoding"] == f"ObservationV2_SharedQStateV{state_version}"
    assert "-DSimTacticalBotSpeedCmS=400.0" in manifest["command"] or "-DSimTacticalBotSpeedCmS=400" in manifest["command"]
    assert summary["Complete"] and summary["ErrorCount"] == 0
    # A read-only validator precision correction was committed after the first
    # eight complete models. The engine DLL and scenario remain byte-identical;
    # retain both exact Git revisions in the result table.
    assert manifest["git_sha"] in (BASE_SOURCE_SHA, SOURCE_SHA), f"Run_{rid}: source revision"
    assert manifest["sha256"]["Binaries\\Win64\\UnrealEditor-DSim.dll"] == ENGINE_DLL_SHA
    assert summary["CompletedEpisodes"] == len(episode_rows) == (10 if training else 1)
    assert summary["ExecutedActions"] == len(transition_rows) > 0
    assert summary["TacticalTabularV1Updates"] == (len(transition_rows) if training else 0)
    assert all(r["FinishReason"].endswith(("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout")) and
               int(r["ErrorCount"]) == 0 and int(r["SaveSucceeded"]) == 1 for r in episode_rows)
    if not training:
        metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"] == model_hash
        assert int(episode_rows[0]["EpisodeSeed"]) == seed
    return summary, manifest, episode_rows, transition_rows


def contract(algorithm, training_id, evaluation_id=None):
    script, extra = VALIDATORS[algorithm]
    command = [sys.executable, str(RUNNER.with_name(script)), *extra, "--training", str(training_id)]
    if evaluation_id is not None:
        command += ["--frozen", str(evaluation_id)]
    with (OUT / f"contract_{training_id}_{evaluation_id or 0}.log").open("w", encoding="utf-8") as handle:
        subprocess.run(command, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
    target_id = evaluation_id or training_id
    with (OUT / f"decision_contract_{target_id}.log").open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, str(RUNNER.with_name("validate_tactical_state_decisions.py")),
                        str(target_id)], cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["status"] == "READY_QUALIFIED", "Runtime gate has not authorized the pilot"
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    assert config["training_seeds"] == [16020, 16021, 16022]
    assert config["checkpoint_episodes"] == [0, 10]
    assert config["state_encoding_versions"] == [1, 2]
    assert config["evaluation_episode_seeds"] == [9720, 9721, 9722, 9730, 9820]
    config_hash = sha(CONFIG).upper()
    global SOURCE_SHA
    SOURCE_SHA = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    assert sha(ROOT / "Binaries/Win64/UnrealEditor-DSim.dll") == ENGINE_DLL_SHA
    assert subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0
    if "--preflight" in sys.argv:
        conflicts = [rid for rid in [*range(12400, 12424), *range(12500, 12740)]
                     if (ROOT / f"Saved/Experiments/Run_{rid}").exists()]
        assert not conflicts, f"Reserved RunIds already exist: {conflicts}"
        print(f"PASS preflight: source={SOURCE_SHA} protocol={config_hash} 24 training and 240 evaluation RunIds free")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    training_index, training_episode_index, evaluation_index = [], [], []
    for seed_index, seed in enumerate(config["training_seeds"]):
        for algo_index, (algorithm, source, flag) in enumerate(ALGOS):
          for state_version in (1, 2):
            index = seed_index * 8 + algo_index * 2 + state_version - 1
            training_id = 12400 + index
            args = ["--scenario-seed", str(seed), "--episodes", "10", "--timeout", "1800",
                    "--save-training", "--algorithm-source", str(source), flag,
                    "--tactical-bot-speed", "400", "--tactical-sight-audit",
                    "--tactical-state-encoding-version", str(state_version), "--tactical-decision-trace",
                    "--four-tabular-state-v1-v2-protocol2", "--config-sha256", config_hash,
                    "--checkpoint-identity", f"FourTabularStateV1V2_Encoding{state_version}"]
            run = run_or_verify(training_id, args)
            summary, manifest, episodes, transitions = verify(run, seed, True, config_hash, state_version)
            paths = [next(run.glob("Arena_00_*/initial_table_ep_000.json"))] + [
                next(run.glob(f"Arena_00_*/checkpoint_ep_{n:03d}.json")) for n in (10,)]
            hashes = [sha(path) for path in paths]
            contract(algorithm, training_id)
            training_index.append(dict(run_id=training_id, algorithm=algorithm, seed=seed,
                                       episodes=10, state_version=state_version, transitions=len(transitions), updates=summary["TacticalTabularV1Updates"],
                                       goals=summary["GoalReached"], deaths=summary["BotKilledByDrone"],
                                       crashes=summary["DroneCrashed"], timeouts=summary["Timeout"],
                                       git_sha=manifest["git_sha"], config_sha256=config_hash,
                                       raw_path=str(run.relative_to(ROOT))))
            save_csv(OUT / "training_index.csv", training_index)
            for episode_row in episodes:
                training_episode_index.append(dict(run_id=training_id, algorithm=algorithm, seed=seed,
                                                   state_version=state_version, **episode_row))
            save_csv(OUT / "training_episodes.csv", training_episode_index)
            for checkpoint_index, (episode, model, model_sha) in enumerate(zip((0, 10), paths, hashes)):
                for evaluation_offset, episode_seed in enumerate(config["evaluation_episode_seeds"]):
                    evaluation_id = 12500 + index * 10 + checkpoint_index * 5 + evaluation_offset
                    eval_args = ["--scenario-seed", str(episode_seed), "--episodes", "1", "--timeout", "150",
                                 "--algorithm-source", str(source), flag, "--tactical-bot-speed", "400",
                                 "--tactical-sight-audit", "--tactical-state-encoding-version", str(state_version),
                                 "--tactical-decision-trace", "--config-sha256", config_hash,
                                 "--evaluation-table", str(model)]
                    eval_run = run_or_verify(evaluation_id, eval_args)
                    eval_summary, _, eval_episodes, eval_transitions = verify(
                        eval_run, episode_seed, False, config_hash, state_version, model_sha)
                    assert sha(model) == model_sha, f"Run_{evaluation_id}: model mutated"
                    contract(algorithm, training_id, evaluation_id)
                    evaluation_index.append(dict(run_id=evaluation_id, training_run_id=training_id,
                                                 algorithm=algorithm, train_seed=seed, state_version=state_version, checkpoint_episode=episode,
                                                 episode_seed=episode_seed, terminal=eval_episodes[0]["FinishReason"],
                                                 reward=eval_episodes[0]["TotalReward"],
                                                 duration_sim_s=eval_episodes[0]["EpisodeDuration"],
                                                 goal_actions=eval_episodes[0]["TowardGoalCount"],
                                                 cover_actions=eval_episodes[0]["TowardCoverCount"],
                                                 random_actions=eval_episodes[0]["RandomMoveCount"],
                                                 actions=len(eval_transitions), updates=eval_summary["TacticalTabularV1Updates"],
                                                 model_sha256=model_sha, step_sha256=sha(eval_run / "step_trace.csv"),
                                                 event_sha256=sha(eval_run / "event_trace.csv"),
                                                 raw_path=str(eval_run.relative_to(ROOT))))
                    save_csv(OUT / "evaluation_index.csv", evaluation_index)
                print(f"PASS Run_{training_id} checkpoint {episode}: five frozen evaluations", flush=True)
    print("PASS 24 training runs and 240 frozen evaluations", flush=True)


if __name__ == "__main__":
    main()
