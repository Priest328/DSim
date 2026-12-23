"""Sequential source-locked 400 cm/s pilot. Refuses all existing RunIds."""
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ROOT, RUNNER, ALGOS, VALIDATORS, common

CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_tactical_400_v3.json"
OUT = ROOT / "Saved/FourTabular400PilotV3"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def verify(run_id, seed, speed, training, protocol_hash, expected_model_hash=None):
    run = ROOT / f"Saved/Experiments/Run_{run_id}"
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    episode_rows = rows(next(run.glob("Arena_00_*/episode_summary.csv")))
    transitions = rows(run / "transition_trace.csv")
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    match = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", log)
    assert match and float(match[2]) == speed and float(match[3]) == speed, f"Run_{run_id}: effective speed"
    assert manifest["run_id"] == run_id and manifest["scenario_seed"] == seed
    assert manifest["config_sha256"] == protocol_hash
    assert f"-DSimTacticalBotSpeedCmS={speed}" in " ".join(manifest["command"])
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert len(episode_rows) == summary["CompletedEpisodes"] == (10 if training else 1)
    assert len(transitions) == summary["ExecutedActions"] > 0
    assert summary["TacticalTabularV1Updates"] == (len(transitions) if training else 0)
    assert all(r["FinishReason"].endswith(("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout")) for r in episode_rows)
    if not training:
        metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"] == expected_model_hash
        assert int(episode_rows[0]["EpisodeSeed"]) == seed
    return run, summary, episode_rows, transitions


def launch(run_id, args):
    run = ROOT / f"Saved/Experiments/Run_{run_id}"
    if run.exists():
        raise RuntimeError(f"Refusing existing Run_{run_id}; preserve raw evidence")
    with (OUT / f"Run_{run_id}_runner.log").open("w", encoding="utf-8") as handle:
        result = subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *common(), *args],
                                cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"Run_{run_id} failed ({result.returncode}); see runner log")


def contract(algorithm, training_id, evaluation_id=None):
    script, extra = VALIDATORS[algorithm]
    args = [sys.executable, str(RUNNER.with_name(script)), *extra, "--training", str(training_id)]
    if evaluation_id is not None:
        args += ["--frozen", str(evaluation_id)]
    with (OUT / f"contract_{training_id}_{evaluation_id or 0}.log").open("w", encoding="utf-8") as handle:
        subprocess.run(args, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)


def save(table, name):
    path = OUT / name
    with path.with_suffix(".tmp").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=table[0].keys())
        writer.writeheader()
        writer.writerows(table)
    path.with_suffix(".tmp").replace(path)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    assert config["training_seeds"] == [16020, 16021, 16022]
    assert config["evaluation_episode_seeds"] == [9720, 9721, 9722, 9730, 9820]
    protocol_hash = sha(CONFIG).upper()
    OUT.mkdir(parents=True, exist_ok=True)
    training_table, evaluation_table, episodes_table = [], [], []
    for seed_index, seed in enumerate(config["training_seeds"]):
        for algo_index, (algorithm, source, flag) in enumerate(ALGOS):
            index = seed_index * 4 + algo_index
            training_id = 11300 + index
            args = ["--scenario-seed", str(seed), "--episodes", "10", "--timeout", "900",
                    "--save-training", "--algorithm-source", str(source), flag,
                    "--tactical-bot-speed", "400", "--tactical-sight-audit",
                    "--four-tabular-tactical-400-v3", "--config-sha256", protocol_hash,
                    "--checkpoint-identity", "FourTabularTactical400V3"]
            launch(training_id, args)
            run, summary, episode_rows, transitions = verify(training_id, seed, 400, True, protocol_hash)
            initial = next(run.glob("Arena_00_*/initial_table_ep_000.json"))
            model = next(run.glob("Arena_00_*/checkpoint_ep_010.json"))
            initial_hash, model_hash = sha(initial), sha(model)
            contract(algorithm, training_id)
            training_table.append(dict(run_id=training_id, algorithm=algorithm, seed=seed, episodes=10,
                                       transitions=len(transitions), updates=summary["TacticalTabularV1Updates"],
                                       goals=summary["GoalReached"], deaths=summary["BotKilledByDrone"],
                                       crashes=summary["DroneCrashed"], timeouts=summary["Timeout"],
                                       initial_sha256=initial_hash, model_sha256=model_hash,
                                       git_sha=json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))["git_sha"],
                                       raw_path=str(run.relative_to(ROOT))))
            save(training_table, "training.csv")
            for episode in episode_rows:
                episodes_table.append(dict(run_id=training_id, algorithm=algorithm, seed=seed, **episode))
            save(episodes_table, "episodes.csv")
            for evaluation_index, episode_seed in enumerate(config["evaluation_episode_seeds"]):
                evaluation_id = 11400 + index * 5 + evaluation_index
                eval_args = ["--scenario-seed", str(episode_seed), "--episodes", "1", "--timeout", "150",
                             "--algorithm-source", str(source), flag, "--tactical-bot-speed", "400",
                             "--tactical-sight-audit", "--config-sha256", protocol_hash,
                             "--evaluation-table", str(model)]
                launch(evaluation_id, eval_args)
                eval_run, eval_summary, eval_episodes, eval_transitions = verify(
                    evaluation_id, episode_seed, 400, False, protocol_hash, model_hash)
                assert sha(model) == model_hash
                contract(algorithm, training_id, evaluation_id)
                evaluation_table.append(dict(run_id=evaluation_id, training_run_id=training_id,
                                             algorithm=algorithm, train_seed=seed, episode_seed=episode_seed,
                                             terminal=eval_episodes[0]["FinishReason"],
                                             reward=eval_episodes[0]["TotalReward"],
                                             duration_sim_s=eval_episodes[0]["EpisodeDuration"],
                                             actions=len(eval_transitions), updates=0, model_sha256=model_hash,
                                             step_sha256=sha(eval_run / "step_trace.csv"),
                                             event_sha256=sha(eval_run / "event_trace.csv"),
                                             raw_path=str(eval_run.relative_to(ROOT))))
                save(evaluation_table, "evaluation.csv")
            print(f"PASS Run_{training_id} and five frozen evaluations", flush=True)


if __name__ == "__main__":
    main()
