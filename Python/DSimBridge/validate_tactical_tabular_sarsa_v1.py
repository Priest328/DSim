"""Read-only contract for raw opt-in tactical SARSA Unreal runs."""
import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UPDATE = re.compile(r"\[TacticalSarsaV1Update\] pair=(\d+) episode=(\d+) step=(\d+) "
                    r"state=(-?\d+) action=(\d+) reward=([\d.eE+-]+) next=(-?\d+) "
                    r"next_action=(\d+) terminal=(\d+) updates=(\d+)")


def load(run_id, frozen=False):
    root = ROOT / "Saved" / "Experiments" / f"Run_{run_id}"
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    version = manifest.get("tactical_state_encoding_version") or 1
    metrics = json.loads((root / "run_metrics.json").read_text(encoding="utf-8-sig"))
    rows = list(csv.DictReader((root / "transition_trace.csv").open(encoding="utf-8-sig", newline="")))
    episodes = list(csv.DictReader(next(root.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    log = (ROOT / "Saved" / "Logs" / f"DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    updates = [m for line in log.splitlines() if (m := UPDATE.search(line))]
    assert manifest["tactical_tabular_sarsa_v1"] is True
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["ExecutedActions"] == len(rows)
    assert summary["CompletedEpisodes"] == len(episodes)
    assert summary["TabularStateEncoding"] == f"ObservationV2_SharedQStateV{version}"
    assert summary["TacticalTabularV1Updates"] == (0 if frozen else len(rows))
    assert all(int(r["pair_index"]) == 0 and int(r["action"]) in (1, 2, 3) for r in rows)
    assert all(r["AlgorithmName"] == f"SARSA_TacticalObservationV{version}" for r in episodes)
    if frozen:
        assert not updates
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"]
    else:
        assert len(updates) <= len(rows)  # Text log can end after the flushed summary.
        for i, (row, match) in enumerate(zip(rows, updates), 1):
            pair, ep, step, _, action, reward, _, next_action, terminal, count = match.groups()
            assert (int(pair), int(ep), int(step), int(action)) == (
                int(row["pair_index"]), int(row["episode_id"]), int(row["step_index"]), int(row["action"]))
            assert abs(float(reward) - float(row["reward"])) < 1e-6
            assert int(terminal) == (int(row["terminated"]) or int(row["truncated"]))
            assert int(count) == i
            if not int(terminal) and i < len(rows):
                assert int(next_action) == int(rows[i]["action"])
        assert sum(int(r["terminated"]) or int(r["truncated"]) for r in rows) == len(episodes)
        for path in root.glob("Arena_00_*/checkpoint_ep_*.json"):
            assert json.loads(path.read_text(encoding="utf-8-sig"))["tacticalStateEncodingVersion"] == version
    return root


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--training", type=int, required=True)
    p.add_argument("--replay", type=int)
    p.add_argument("--frozen", type=int)
    a = p.parse_args()
    train = load(a.training)
    if a.replay:
        replay = load(a.replay)
        for filename in ("transition_trace.csv", "step_trace.csv"):
            assert (train / filename).read_bytes() == (replay / filename).read_bytes()
        def table(root):
            path = sorted(root.glob("Arena_00_*/training_ep_*.json"))[-1]
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            assert data["tacticalStateEncodingVersion"] == (json.loads((root / "manifest.json").read_text(encoding="utf-8-sig")).get("tactical_state_encoding_version") or 1)
            return data["allStates"]
        assert table(train) == table(replay)
    if a.frozen:
        load(a.frozen, True)
    print(f"PASS tactical SARSA: training={a.training} replay={a.replay} frozen={a.frozen}")


if __name__ == "__main__":
    main()
