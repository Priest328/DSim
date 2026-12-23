"""Read-only replay of recorded observations through state encodings A-D."""

import csv
import json
import math
import re
from collections import defaultdict, Counter
from pathlib import Path

from analyze_four_tabular_state_alias import key

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/data/four_tabular_feature_ablation_offline.json"


def recorded():
    action_start = []
    for run_id in range(12400, 12424):
        log = (ROOT / f"Saved/Logs/DSim_Cpp_{run_id}.log").read_text(
            encoding="utf-8-sig", errors="replace")
        for obs in re.findall(r"\[TacticalDecision\].*? Observation=([\d.\-|]+) CoverAvailable=", log):
            action_start.append(tuple(float(v) for v in obs.split("|")))
    finalized = []
    for run in sorted((ROOT / "Saved/Experiments").glob("Run_11[678]*/transition_trace.csv")):
        with run.open(newline="", encoding="utf-8-sig") as handle:
            finalized.extend(tuple(float(v) for v in row["observation"].split("|"))
                             for row in csv.DictReader(handle))
    return action_start, finalized


def analyze_group(values):
    results = {}
    position = [(max(-16384, min(16383, math.floor(v[0] * 100 + 0.5))),
                 max(-16384, min(16383, math.floor(v[1] * 100 + 0.5)))) for v in values]
    for version in (1, 3, 4, 5):
        groups = defaultdict(list)
        outside = 0
        for obs, xy in zip(values, position):
            try:
                packed = key(obs, version)
            except ValueError:
                outside += 1
                continue
            groups[packed].append((obs, xy))
            if version == 3:
                assert packed < 1 << 18
                assert (((packed >> 10) & 255) - 128, ((packed >> 2) & 255) - 128) == xy
            if version == 4:
                assert packed < 1 << 23
                assert (((packed >> 15) & 255) - 128, ((packed >> 7) & 255) - 128) == xy
            if version == 5:
                assert packed < 1 << 24
                assert (((packed >> 16) & 255) - 128, ((packed >> 8) & 255) - 128) == xy
        cover_alias = sum(len({obs[12] > 0.5 for obs, _ in group}) > 1 for group in groups.values())
        drone_alias = sum(len({(key(obs, 4) & 63) for obs, _ in group}) > 1 for group in groups.values())
        results[str(version)] = {
            "observations": len(values), "outside_bounded_domain": outside,
            "distinct_keys": len(groups), "singleton_keys": sum(len(g) == 1 for g in groups.values()),
            "cover_visibility_aliased_keys": cover_alias,
            "v2_quantized_drone_condition_aliased_keys": drone_alias,
            "maximum_key_visits": max(map(len, groups.values()), default=0),
        }
    return results


def main():
    action_start, finalized = recorded()
    assert len(action_start) == 10607
    assert len(finalized) == 6435
    result = {
        "action_start_runs": "12400-12423; exact policy-decision telemetry",
        "older_finalized_runs": "11600-11839; finalized observations only, not reconstructed action starts",
        "action_start": analyze_group(action_start),
        "older_finalized": analyze_group(finalized),
        "key_ranges": {"3": [0, (1 << 18) - 1], "4": [0, (1 << 23) - 1],
                       "5": [0, (1 << 24) - 1]},
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
