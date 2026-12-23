"""Short UE qualification for tactical encodings B/C/D on all four learners."""

import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from four_tabular_tactical_pilot import ROOT, RUNNER, ALGOS, VALIDATORS, common

OUT = ROOT / "Saved/FourTabularFeatureAblationQualification"
SEED = 17010


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(run_id, args):
    directory = ROOT / f"Saved/Experiments/Run_{run_id}"
    if directory.exists():
        if "--verify-existing" in sys.argv and (directory / "run_summary.json").is_file():
            return directory
        raise RuntimeError(f"Run_{run_id} already exists; preserve it")
    with (OUT / f"Run_{run_id}_runner.log").open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *common(), *args],
                       cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=True)
    return directory


def check(run, version, updates, model_hash=None):
    run_id = int(run.name.removeprefix("Run_"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    episodes = list(csv.DictReader(next(run.glob("Arena_00_*/episode_summary.csv")).open(
        newline="", encoding="utf-8-sig")))
    transitions = list(csv.DictReader((run / "transition_trace.csv").open(newline="", encoding="utf-8-sig")))
    log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    speed = re.search(r"\[TacticalBotSpeed\] original=([\d.]+) requested=([\d.-]+) effective=([\d.]+)", log)
    assert speed and float(speed[2]) == float(speed[3]) == 400.0
    assert manifest["tactical_state_encoding_version"] == version
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["CompletedEpisodes"] == len(episodes) == 1
    assert len(transitions) == summary["ExecutedActions"] > 0
    assert summary["TacticalTabularV1Updates"] == (len(transitions) if updates else 0)
    assert episodes[0]["FinishReason"].endswith(("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout"))
    if model_hash is not None:
        metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"] == model_hash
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
    assert subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0
    reserved = [*range(12840, 12853), *range(12860, 12872)]
    if "--verify-existing" in sys.argv:
        assert all((ROOT / f"Saved/Experiments/Run_{rid}").exists() for rid in reserved)
    else:
        assert all(not (ROOT / f"Saved/Experiments/Run_{rid}").exists() for rid in reserved)
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    for version in (3, 4, 5):
        for algo_index, (algorithm, source, flag) in enumerate(ALGOS):
            index = (version - 3) * 4 + algo_index
            training_id, evaluation_id = 12840 + index, 12860 + index
            base = ["--scenario-seed", str(SEED), "--episodes", "1", "--timeout", "180",
                    "--algorithm-source", str(source), flag, "--tactical-bot-speed", "400",
                    "--tactical-state-encoding-version", str(version), "--tactical-decision-trace",
                    "--tactical-sight-audit"]
            train = run(training_id, [*base, "--save-training", "--checkpoint-identity",
                                      f"FeatureAblation_Encoding{version}"])
            manifest, _, _, transitions = check(train, version, True)
            checkpoint = next(train.glob("Arena_00_*/checkpoint_ep_001.json"))
            model_hash = sha(checkpoint)
            contract(algorithm, training_id)
            frozen = run(evaluation_id, [*base, "--evaluation-table", str(checkpoint)])
            check(frozen, version, False, model_hash)
            assert sha(checkpoint) == model_hash
            contract(algorithm, training_id, evaluation_id)
            records.append(dict(version=version, algorithm=algorithm, training_run_id=training_id,
                                evaluation_run_id=evaluation_id, transitions=len(transitions),
                                model_sha256=model_hash, source_git_sha=manifest["git_sha"]))
            print(f"PASS {algorithm} encoding {version}: Runs {training_id}/{evaluation_id}", flush=True)
    replay_id = 12852
    td_source, td_flag = ALGOS[1][1:]
    replay = run(replay_id, ["--scenario-seed", str(SEED), "--episodes", "1", "--timeout", "180",
                             "--algorithm-source", str(td_source), td_flag, "--tactical-bot-speed", "400",
                             "--tactical-state-encoding-version", "3", "--tactical-decision-trace",
                             "--tactical-sight-audit", "--save-training",
                             "--checkpoint-identity", "FeatureAblation_Encoding3"])
    check(replay, 3, True)
    for name in ("transition_trace.csv", "step_trace.csv", "event_trace.csv"):
        assert sha(replay / name) == sha(ROOT / "Saved/Experiments/Run_12841" / name)
    original_model = json.loads(next((ROOT / "Saved/Experiments/Run_12841").glob(
        "Arena_00_*/checkpoint_ep_001.json")).read_text(encoding="utf-8-sig"))
    replay_model = json.loads(next(replay.glob("Arena_00_*/checkpoint_ep_001.json")).read_text(
        encoding="utf-8-sig"))
    # Full-resume checkpoints embed the Run-specific episode CSV and wall time.
    # The learned table, RNG and every other continuation field must match.
    assert original_model["allStates"] == replay_model["allStates"]
    for model in (original_model, replay_model):
        model["resume_state"].pop("committed_episode_csv")
    assert original_model == replay_model
    contract("td_q_learning", replay_id)
    (OUT / "qualification_index.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print("PASS 12 training/frozen contracts and TD B same-seed replay", flush=True)


if __name__ == "__main__":
    main()
