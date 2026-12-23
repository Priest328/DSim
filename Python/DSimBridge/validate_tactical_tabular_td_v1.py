"""Independent read-only contract for opt-in tactical TD raw UE runs."""
import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UPDATE = re.compile(
    r"\[TacticalTDV1Update\] pair=(\d+) episode=(\d+) step=(\d+) "
    r"state=(-?\d+) action=(\d+) reward=([\d.eE+-]+) next=(-?\d+) terminal=(\d+) updates=(\d+)"
)


def files(run_id: int):
    run = ROOT / "Saved" / "Experiments" / f"Run_{run_id}"
    if not run.is_dir():
        raise ValueError(f"Missing Run_{run_id}")
    return run, ROOT / "Saved" / "Logs" / f"DSim_Cpp_{run_id}.log"


def check_run(run_id: int, frozen: bool):
    run, log = files(run_id)
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8-sig"))
    version = manifest.get("tactical_state_encoding_version") or 1
    metrics = json.loads((run / "run_metrics.json").read_text(encoding="utf-8-sig"))
    rows = list(csv.DictReader((run / "transition_trace.csv").open(encoding="utf-8-sig", newline="")))
    episodes = list(csv.DictReader(next(run.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    updates = [m for line in log.read_text(encoding="utf-8-sig", errors="replace").splitlines()
               if (m := UPDATE.search(line))]
    assert manifest["tactical_tabular_td_v1"] is True
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["ExecutedActions"] == len(rows)
    assert summary["CompletedEpisodes"] == len(episodes)
    assert summary["TabularStateEncoding"] == f"ObservationV2_SharedQStateV{version}"
    assert summary["TacticalTDV1Updates"] == (0 if frozen else len(rows))
    assert all(int(r["pair_index"]) == 0 and int(r["action"]) in (1, 2, 3) for r in rows)
    assert all(r["FinishReason"].endswith(("GoalReached", "BotKilledByDrone", "DroneCrashed", "Timeout"))
               and r["AlgorithmName"] == f"TD_Q_Learning_TacticalObservationV{version}" for r in episodes)
    if frozen:
        assert not updates
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"]
    else:
        initial = next(run.glob("Arena_00_*/initial_table_ep_000.json"), None)
        if initial is not None:
            data = json.loads(initial.read_text(encoding="utf-8-sig"))
            assert data["tacticalStateEncodingVersion"] == version and not data["allStates"]
        # UE may exit after flushing the run summary but before flushing its text log.
        # The persisted run-summary counter is the authoritative update count.
        assert len(updates) <= len(rows)
        for i, (row, match) in enumerate(zip(rows, updates), 1):
            pair, episode, step, _, action, reward, _, terminal, update_count = match.groups()
            assert (int(pair), int(episode), int(step), int(action)) == (
                int(row["pair_index"]), int(row["episode_id"]), int(row["step_index"]), int(row["action"]))
            assert abs(float(reward) - float(row["reward"])) < 1e-6
            assert int(terminal) == (int(row["terminated"]) or int(row["truncated"]))
            assert int(update_count) == i
        assert sum(int(r["terminated"]) or int(r["truncated"]) for r in rows) == len(episodes)
        for checkpoint in run.glob("Arena_00_*/checkpoint_ep_*.json"):
            assert json.loads(checkpoint.read_text(encoding="utf-8-sig"))["tacticalStateEncodingVersion"] == version
    return run, rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--training", type=int, required=True)
    parser.add_argument("--replay", type=int)
    parser.add_argument("--frozen", type=int)
    args = parser.parse_args()
    training, rows = check_run(args.training, False)
    if args.replay is not None:
        replay, replay_rows = check_run(args.replay, False)
        assert (training / "transition_trace.csv").read_bytes() == (replay / "transition_trace.csv").read_bytes()
        assert (training / "step_trace.csv").read_bytes() == (replay / "step_trace.csv").read_bytes()
        def qtable(run):
            path = sorted(run.glob("Arena_00_*/training_ep_*.json"))[-1]
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            assert data["tacticalStateEncodingVersion"] == (json.loads((run / "manifest.json").read_text(encoding="utf-8-sig")).get("tactical_state_encoding_version") or 1)
            return data["allStates"]
        assert qtable(training) == qtable(replay)
    if args.frozen is not None:
        check_run(args.frozen, True)
    print(f"PASS tactical TD: training={args.training} actions={len(rows)} replay={args.replay} frozen={args.frozen}")


if __name__ == "__main__":
    main()
