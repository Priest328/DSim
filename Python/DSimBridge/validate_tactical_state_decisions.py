"""Independent read-only identity check for opt-in tactical decision telemetry."""

import argparse
import csv
import json
import re
from pathlib import Path

from analyze_four_tabular_state_alias import key

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ("Run", "Pair", "Episode", "Step")


def events(text, marker):
    result = {}
    for line in text.splitlines():
        if f"[{marker}]" not in line:
            continue
        values = dict(re.findall(r"(\w+)=([^ ]+)", line.split(f"[{marker}]", 1)[1]))
        identity = tuple(int(values[field]) for field in FIELDS)
        assert identity not in result, (marker, identity)
        result[identity] = values
    return result


def validate(run_id):
    root = ROOT / f"Saved/Experiments/Run_{run_id}"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8-sig"))
    assert manifest["tactical_decision_trace"] and summary["Complete"] and summary["ErrorCount"] == 0
    version = manifest["tactical_state_encoding_version"]
    text = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(encoding="utf-8-sig", errors="replace")
    decision = events(text, "TacticalDecision")
    accepted = events(text, "TacticalDecisionAccepted")
    finalized = events(text, "TacticalDecisionFinalized")
    terminal = events(text, "TacticalDecisionTerminal")
    with (root / "transition_trace.csv").open(newline="", encoding="utf-8-sig") as handle:
        transitions = list(csv.DictReader(handle))
    assert len(decision) == len(accepted) == len(finalized) == len(transitions) == summary["ExecutedActions"]
    for row in transitions:
        identity = (run_id, int(row["pair_index"]), int(row["episode_id"]), int(row["step_index"]))
        d, a, f = decision[identity], accepted[identity], finalized[identity]
        action = int(row["action"])
        assert int(d["Action"]) == int(a["Action"]) == int(f["Action"]) == action
        assert int(d["Encoding"]) == version
        observation = tuple(float(part) for part in d["Observation"].split("|"))
        assert len(observation) == 13 and key(observation, version) == int(d["State"])
        assert int(d["CoverAvailable"]) == int(observation[10] > 0.5)
        assert int(d["CoverBetween"]) == int(observation[12] > 0.5)
        if identity in terminal:
            assert int(terminal[identity]["Action"]) == action
            assert abs(float(terminal[identity]["Reward"]) - float(row["reward"])) < 1e-5
        else:
            assert abs(float(f["Reward"]) - float(row["reward"])) < 1e-5
    assert len(terminal) == summary["CompletedEpisodes"]
    return len(transitions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id", type=int)
    args = parser.parse_args()
    print(f"PASS Run_{args.run_id}: {validate(args.run_id)} decision/transition identities")
