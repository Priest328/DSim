"""Run the frozen ten-natural-episode four-method pilot; stop on first failed contract."""
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "Python/DSimBridge/configs/four_tabular_tactical_v1.json"
RUNNER = ROOT / "Python/DSimBridge/cpp_smoke.py"
OUT = ROOT / "Saved/FourTabularPilotV1"
RESUME_VERIFIED = {10400, 10500}  # Completed before the read-only metrics-location fix.
ALGOS = (("episodic_discounted_return", 0, "--tactical-tabular-episodic-v1"),
         ("td_q_learning", 1, "--tactical-tabular-td-v1"),
         ("sarsa", 2, "--tactical-tabular-sarsa-v1"),
         ("double_q_learning", 3, "--tactical-tabular-double-q-v1"))
VALIDATORS = {"episodic_discounted_return": ("validate_tactical_tabular_return_double_v1.py", ["--algorithm", "episodic"]),
              "td_q_learning": ("validate_tactical_tabular_td_v1.py", []),
              "sarsa": ("validate_tactical_tabular_sarsa_v1.py", []),
              "double_q_learning": ("validate_tactical_tabular_return_double_v1.py", ["--algorithm", "double"])}


def common():
    return ["--pair-limit", "1", "--difficulty", "Medium", "--difficulty-pairs", "0",
            "--time-scale", "1", "--only-pair", "0", "--reward-version", "2",
            "--observation-version", "2", "--stable-cover", "--benchmark-arenas", "1",
            "--fixed-simulation-fps", "60", "--fixed-clock-mode", "paced",
            "--trace-fixed-steps", "--trace-navigation", "--quantize-nav-block-detection",
            "--deterministic-bt-service", "--quantize-fixed-timers", "--drone-physical-collision",
            "--autonomous-hornbeam-probe", "--drone-local-avoidance-probe",
            "--autonomous-cover-attack-probe", "--autonomous-exposed-route-probe",
            "--tactical-goal-v2", "--tactical-goal-distance-cm", "3000",
            "--tactical-lateral-offset-cm", "600", "--attack-dive-version", "2",
            "--seeded-training-rng", "--exact-episode-limit"]


def launch(run_id, args):
    directory = ROOT / f"Saved/Experiments/Run_{run_id}"
    if directory.exists() and run_id not in RESUME_VERIFIED:
        raise RuntimeError(f"Refusing existing Run_{run_id}")
    if not directory.exists():
        log = OUT / f"Run_{run_id}_runner.log"
        with log.open("w", encoding="utf-8") as handle:
            result = subprocess.run([sys.executable, str(RUNNER), "--run-id", str(run_id), *common(), *args],
                                    cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError(f"Run_{run_id} failed with code {result.returncode}; see {log}")
    summary = json.loads((directory / "run_summary.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8-sig"))
    assert manifest["run_id"] == run_id and manifest["scenario_seed"] == int(args[args.index("--scenario-seed") + 1])
    assert manifest["episodes"] == int(args[args.index("--episodes") + 1])
    episodes = list(csv.DictReader(next(directory.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    transitions = list(csv.DictReader((directory / "transition_trace.csv").open(encoding="utf-8-sig", newline="")))
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["CompletedEpisodes"] == len(episodes)
    assert summary["ExecutedActions"] == len(transitions) > 0
    assert all(r["FinishReason"].endswith(("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout")) for r in episodes)
    assert summary["TacticalTabularV1Updates"] == (0 if manifest.get("evaluation_table") else len(transitions))
    return directory, summary, manifest, episodes, transitions


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert config["status"] == "RUNTIME_CONTRACTS_PASS_TEN_EPISODE_PILOT_READY"
    assert config["pilot"]["paired_training_seeds"] == [16020, 16021, 16022]
    assert config["pilot"]["development_episode_seeds"] == [9720, 9721, 9722, 9730, 9820]
    checksum = hashlib.sha256(CONFIG.read_bytes()).hexdigest().upper()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for seed_index, seed in enumerate(config["pilot"]["paired_training_seeds"]):
        for algo_index, (algorithm, source, flag) in enumerate(ALGOS):
            index = seed_index * 4 + algo_index
            training_id = 10400 + index
            args = ["--scenario-seed", str(seed), "--episodes", "10", "--timeout", "900",
                    "--save-training", "--algorithm-source", str(source), flag,
                    "--four-tabular-tactical-pilot", "--config-sha256", checksum,
                    "--checkpoint-identity", "FourTabularTacticalPilotV1"]
            directory, summary, manifest, episodes, transitions = launch(training_id, args)
            assert summary["CompletedEpisodes"] == 10 and manifest["config_sha256"] == checksum
            model = next(directory.glob("Arena_00_*/checkpoint_ep_010.json"))
            assert next(directory.glob("Arena_00_*/initial_table_ep_000.json"))
            model_hash = hashlib.sha256(model.read_bytes()).hexdigest()
            validate(algorithm, training_id)
            rows.append(dict(kind="training", run_id=training_id, algorithm=algorithm, train_seed=seed,
                             eval_seed="", episodes=10, transitions=len(transitions), updates=summary["TacticalTabularV1Updates"],
                             goals=summary["GoalReached"], deaths=summary["BotKilledByDrone"],
                             crashes=summary["DroneCrashed"], timeouts=summary["Timeout"], model_sha256=model_hash))
            write_rows(rows)
            for evaluation_index, episode_seed in enumerate(config["pilot"]["development_episode_seeds"]):
                evaluation_id = 10500 + index * 5 + evaluation_index
                args = ["--scenario-seed", str(episode_seed), "--episodes", "1", "--timeout", "150",
                        "--algorithm-source", str(source), flag, "--evaluation-table", str(model)]
                _, eval_summary, eval_manifest, eval_episodes, eval_transitions = launch(evaluation_id, args)
                assert eval_summary["CompletedEpisodes"] == 1 and eval_summary["TacticalTabularV1Updates"] == 0
                assert eval_manifest["evaluation_table_sha256_before"] == model_hash
                metrics = json.loads((ROOT / f"Saved/Experiments/Run_{evaluation_id}/run_metrics.json").read_text(encoding="utf-8-sig"))
                assert metrics["evaluation_table_sha256_after"] == model_hash
                assert hashlib.sha256(model.read_bytes()).hexdigest() == model_hash
                assert int(eval_episodes[0]["EpisodeSeed"]) == episode_seed
                validate(algorithm, training_id, evaluation_id)
                rows.append(dict(kind="evaluation", run_id=evaluation_id, algorithm=algorithm, train_seed=seed,
                                 eval_seed=episode_seed, episodes=1, transitions=len(eval_transitions), updates=0,
                                 goals=eval_summary["GoalReached"], deaths=eval_summary["BotKilledByDrone"],
                                 crashes=eval_summary["DroneCrashed"], timeouts=eval_summary["Timeout"], model_sha256=model_hash))
                write_rows(rows)
            print(f"PASS training Run_{training_id} and five frozen evaluations", flush=True)


def write_rows(rows):
    path = OUT / "results.csv"
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def validate(algorithm, training_id, frozen_id=None):
    script, extra = VALIDATORS[algorithm]
    command = [sys.executable, str(RUNNER.with_name(script)), *extra, "--training", str(training_id)]
    if frozen_id is not None:
        command.extend(("--frozen", str(frozen_id)))
    subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
