"""Sequential source-locked 24-model tactical feature-ablation pilot."""

import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ROOT, RUNNER, VALIDATORS, common

CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_feature_ablation_v1.json"
OUT = ROOT / "Saved/FourTabularFeatureAblationV1"
METHODS = (("td_q_learning", 1, "--tactical-tabular-td-v1"),
           ("double_q_learning", 3, "--tactical-tabular-double-q-v1"))
VERSIONS = (1, 3, 4, 5)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, records):
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    temp.replace(path)


def execute(run_id, args):
    directory = ROOT / f"Saved/Experiments/Run_{run_id}"
    if directory.exists():
        raise RuntimeError(f"Run_{run_id} already exists; preserve and stop")
    with (OUT / f"Run_{run_id}_runner.log").open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *common(), *args],
                       cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
    return directory


def verify(run, seed, version, config_sha, source_sha, engine_sha, training, model_sha=None):
    rid = int(run.name.removeprefix("Run_"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    episodes = read_csv(next(run.glob("Arena_00_*/episode_summary.csv")))
    transitions = read_csv(run / "transition_trace.csv")
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{rid}.log").read_text(encoding="utf-8-sig", errors="replace")
    speed = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", log)
    assert speed and float(speed[2]) == float(speed[3]) == 400.0
    assert manifest["run_id"] == rid and manifest["scenario_seed"] == seed
    assert manifest["git_sha"] == source_sha
    assert manifest["config_sha256"] == config_sha
    assert manifest["sha256"]["Binaries\\Win64\\UnrealEditor-DSim.dll"].upper() == engine_sha
    assert manifest["tactical_state_encoding_version"] == version
    assert summary["TabularStateEncoding"] == f"ObservationV2_SharedQStateV{version}"
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["CompletedEpisodes"] == len(episodes) == (10 if training else 1)
    assert summary["ExecutedActions"] == len(transitions) > 0
    assert summary["TacticalTabularV1Updates"] == (len(transitions) if training else 0)
    assert all(r["FinishReason"].endswith(("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout"))
               and int(r["ErrorCount"]) == 0 and int(r["SaveSucceeded"]) == 1 for r in episodes)
    if not training:
        metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"] == model_sha
        assert int(episodes[0]["EpisodeSeed"]) == seed
    return manifest, summary, episodes, transitions


def contract(algorithm, training_id, evaluation_id=None):
    script, extra = VALIDATORS[algorithm]
    with (OUT / f"contract_{training_id}_{evaluation_id or 0}.log").open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, str(RUNNER.with_name(script)), *extra,
                        "--training", str(training_id),
                        *([] if evaluation_id is None else ["--frozen", str(evaluation_id)])],
                       cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
    target = evaluation_id or training_id
    with (OUT / f"decision_contract_{target}.log").open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, str(RUNNER.with_name("validate_tactical_state_decisions.py")),
                        str(target)], cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["status"] == "READY_QUALIFIED"
    assert config["training_seeds"] == [16020, 16021, 16022]
    assert config["checkpoint_episodes"] == [0, 10]
    assert config["evaluation_episode_seeds"] == [9720, 9721, 9722, 9730, 9820]
    assert sha(ROOT / config["map"]).upper() == config["map_sha256"]
    assert sha(ROOT / config["scenario_config"]).upper() == config["scenario_sha256"]
    engine_sha = sha(ROOT / "Binaries/Win64/UnrealEditor-DSim.dll").upper()
    assert engine_sha == config["qualified_engine_dll_sha256"]
    config_sha = sha(CONFIG).upper()
    source_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    assert subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0
    reserved = [*range(12900, 12924), *range(13000, 13240)]
    assert all(not (ROOT / f"Saved/Experiments/Run_{rid}").exists() for rid in reserved)
    if "--preflight" in sys.argv:
        print(f"PASS preflight: source={source_sha} config={config_sha} RunIds free")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    training_index, training_episodes, evaluation_index = [], [], []
    for seed_index, seed in enumerate(config["training_seeds"]):
        for algo_index, (algorithm, source, flag) in enumerate(METHODS):
            for version_index, version in enumerate(VERSIONS):
                index = seed_index * 8 + algo_index * 4 + version_index
                training_id = 12900 + index
                args = ["--scenario-seed", str(seed), "--episodes", "10", "--timeout", "1800",
                        "--save-training", "--algorithm-source", str(source), flag,
                        "--tactical-bot-speed", "400", "--tactical-sight-audit",
                        "--tactical-state-encoding-version", str(version), "--tactical-decision-trace",
                        "--four-tabular-feature-ablation-v1", "--config-sha256", config_sha,
                        "--checkpoint-identity", f"FourTabularFeatureAblation_Encoding{version}"]
                train = execute(training_id, args)
                manifest, summary, episodes, transitions = verify(
                    train, seed, version, config_sha, source_sha, engine_sha, True)
                initial = next(train.glob("Arena_00_*/initial_table_ep_000.json"))
                final = next(train.glob("Arena_00_*/checkpoint_ep_010.json"))
                hashes = (sha(initial), sha(final))
                contract(algorithm, training_id)
                training_index.append(dict(run_id=training_id, algorithm=algorithm, seed=seed,
                                           version=version, episodes=10, transitions=len(transitions),
                                           updates=summary["TacticalTabularV1Updates"],
                                           goals=summary["GoalReached"], deaths=summary["BotKilledByDrone"],
                                           crashes=summary["DroneCrashed"], timeouts=summary["Timeout"],
                                           source_sha=manifest["git_sha"], config_sha=config_sha,
                                           raw_path=str(train.relative_to(ROOT))))
                write_csv(OUT / "training_index.csv", training_index)
                training_episodes.extend(dict(run_id=training_id, algorithm=algorithm, seed=seed,
                                              version=version, **row) for row in episodes)
                write_csv(OUT / "training_episodes.csv", training_episodes)
                for checkpoint_index, (checkpoint_episode, model, model_sha) in enumerate(
                        zip((0, 10), (initial, final), hashes)):
                    for offset, episode_seed in enumerate(config["evaluation_episode_seeds"]):
                        evaluation_id = 13000 + index * 10 + checkpoint_index * 5 + offset
                        eval_args = ["--scenario-seed", str(episode_seed), "--episodes", "1",
                                     "--timeout", "150", "--algorithm-source", str(source), flag,
                                     "--tactical-bot-speed", "400", "--tactical-sight-audit",
                                     "--tactical-state-encoding-version", str(version),
                                     "--tactical-decision-trace", "--config-sha256", config_sha,
                                     "--evaluation-table", str(model)]
                        frozen = execute(evaluation_id, eval_args)
                        _, frozen_summary, frozen_episodes, frozen_transitions = verify(
                            frozen, episode_seed, version, config_sha, source_sha, engine_sha,
                            False, model_sha)
                        assert sha(model) == model_sha
                        contract(algorithm, training_id, evaluation_id)
                        row = frozen_episodes[0]
                        evaluation_index.append(dict(run_id=evaluation_id, training_run_id=training_id,
                                                     algorithm=algorithm, training_seed=seed, version=version,
                                                     checkpoint_episode=checkpoint_episode,
                                                     episode_seed=episode_seed, terminal=row["FinishReason"],
                                                     reward=row["TotalReward"], duration_sim_s=row["EpisodeDuration"],
                                                     goal_actions=row["TowardGoalCount"],
                                                     cover_actions=row["TowardCoverCount"],
                                                     random_actions=row["RandomMoveCount"],
                                                     actions=len(frozen_transitions),
                                                     updates=frozen_summary["TacticalTabularV1Updates"],
                                                     model_sha256=model_sha,
                                                     step_sha256=sha(frozen / "step_trace.csv"),
                                                     raw_path=str(frozen.relative_to(ROOT))))
                        write_csv(OUT / "evaluation_index.csv", evaluation_index)
                    print(f"PASS Run_{training_id} checkpoint {checkpoint_episode}: five frozen evaluations", flush=True)
    print("PASS 24 training runs and 240 frozen evaluations", flush=True)


if __name__ == "__main__":
    main()
