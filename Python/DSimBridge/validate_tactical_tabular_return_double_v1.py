"""Independent read-only raw-artifact checks for tactical Double Q and return learning."""
import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "Saved" / "Experiments"
NAMES = {"double": "Double_Q_Learning_TacticalObservationV1",
         "episodic": "Episodic_Return_TacticalObservationV1"}


def load(run_id, algorithm, frozen=False):
    root = ROOT / f"Run_{run_id}"
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8-sig"))
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    version = manifest.get("tactical_state_encoding_version") or 1
    metrics = json.loads((root / "run_metrics.json").read_text(encoding="utf-8-sig"))
    rows = list(csv.DictReader((root / "transition_trace.csv").open(encoding="utf-8-sig", newline="")))
    episodes = list(csv.DictReader(next(root.glob("Arena_00_*/episode_summary.csv")).open(encoding="utf-8-sig", newline="")))
    assert manifest[f"tactical_tabular_{'double_q' if algorithm == 'double' else 'episodic'}_v1"]
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["Algorithms"] == [NAMES[algorithm].replace("V1", f"V{version}")]
    assert summary["CompletedEpisodes"] == len(episodes)
    assert summary["ExecutedActions"] == len(rows)
    assert summary["TacticalTabularV1Updates"] == (0 if frozen else len(rows))
    assert summary["TabularStateEncoding"] == f"ObservationV2_SharedQStateV{version}"
    assert all(r["AlgorithmName"] == NAMES[algorithm].replace("V1", f"V{version}") for r in episodes)
    assert all(int(r["pair_index"]) == 0 and int(r["action"]) in (1, 2, 3) for r in rows)
    if frozen:
        assert manifest["evaluation_table_sha256_before"] == metrics["evaluation_table_sha256_after"]
    else:
        marker = "TacticalDoubleQV1Update" if algorithm == "double" else "TacticalEpisodicV1Transition"
        pattern = re.compile(rf"\[{marker}\] pair=(\d+) episode=(\d+) step=(\d+) "
                             r"state=(-?\d+) action=(\d+) reward=([\d.eE+-]+) "
                             + (r"next=(-?\d+) terminal=(\d+) updates=(\d+)" if algorithm == "double"
                                else r"terminal=(\d+) collected=(\d+)"))
        log = (ROOT.parent / "Logs" / f"DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
        events = [m for line in log.splitlines() if (m := pattern.search(line))]
        assert len(events) <= len(rows)  # Text logging can end after the flushed summary.
        for i, (row, match) in enumerate(zip(rows, events), 1):
            fields = match.groups()
            pair, ep, step, _, action, reward = fields[:6]
            assert (int(pair), int(ep), int(step), int(action)) == (
                int(row["pair_index"]), int(row["episode_id"]), int(row["step_index"]), int(row["action"]))
            assert abs(float(reward) - float(row["reward"])) < 1e-6
            assert int(fields[-2]) == (int(row["terminated"]) or int(row["truncated"]))
            assert int(fields[-1]) == (i if algorithm == "double" else int(row["step_index"]) + 1)
        assert sum(int(r["terminated"]) or int(r["truncated"]) for r in rows) == len(episodes)
        for path in root.glob("Arena_00_*/checkpoint_ep_*.json"):
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            assert data["tacticalStateEncodingVersion"] == version
            if algorithm == "double":
                assert len(data["qTableA"]) == len(data["qTableB"])
    return root


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--algorithm", choices=NAMES, required=True)
    p.add_argument("--training", type=int, required=True)
    p.add_argument("--replay", type=int)
    p.add_argument("--frozen", type=int)
    a = p.parse_args()
    train = load(a.training, a.algorithm)
    if a.replay:
        replay = load(a.replay, a.algorithm)
        for name in ("transition_trace.csv", "step_trace.csv"):
            assert (train / name).read_bytes() == (replay / name).read_bytes()
        def table(root):
            path = sorted(root.glob("Arena_00_*/training_ep_*.json"))[-1]
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            assert data["tacticalStateEncodingVersion"] == (json.loads((root / "manifest.json").read_text(encoding="utf-8-sig")).get("tactical_state_encoding_version") or 1)
            return (data["qTableA"], data["qTableB"]) if a.algorithm == "double" else data["allStates"]
        assert table(train) == table(replay)
    if a.frozen:
        load(a.frozen, a.algorithm, True)
    print(f"PASS tactical {a.algorithm}: training={a.training} replay={a.replay} frozen={a.frozen}")


if __name__ == "__main__":
    main()
