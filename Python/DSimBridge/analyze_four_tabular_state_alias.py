"""Read-only replay of synchronized-Q state keys on recorded Observation V2 rows.

This is a diagnostic of observed observations, not a replacement for the UE
Automation test of the C++ encoder. No experiment artifacts are modified.
"""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def key(values, version):
    if version not in (1, 2, 3, 4, 5):
        raise ValueError("unsupported state encoding version")
    if version in (3, 4, 5):
        x_bin = math.floor(values[0] * 100 + 0.5)
        y_bin = math.floor(values[1] * 100 + 0.5)
        if not (-128 <= x_bin <= 127 and -128 <= y_bin <= 127):
            raise ValueError("ablation positional bin outside declared [-128,127] domain")
        packed = (((x_bin + 128) << 8) | (y_bin + 128)) * 2 + int(values[10] > 0.5)
        if version in (3, 5):
            packed = packed * 2 + int(values[12] > 0.5)
        if version in (4, 5):
            goal_x, goal_y, drone_x, drone_y = values[:4]
            drone_distance_cm = math.hypot(drone_x, drone_y) * 10000
            drone_distance = 0 if values[6] <= 0.5 else next(
                (i + 1 for i, threshold in enumerate((500, 1000, 2000, 3000, 5000, 8000))
                 if drone_distance_cm < threshold), 7)
            def sector(y, x):
                return min(7, math.floor((math.atan2(y, x) + math.pi) * 8 / (2 * math.pi)))
            goal_sector = sector(goal_y, goal_x)
            drone_sector = sector(drone_y, drone_x) if values[6] > 0.5 else goal_sector
            packed = packed * 64 + drone_distance * 8 + (drone_sector - goal_sector + 8) % 8
        return packed
    if version == 1:
        def rounded_bin(value):
            return max(-16384, min(16383, math.floor(value * 100 + 0.5))) + 16384

        raw = (rounded_bin(values[0]) << 16) | (rounded_bin(values[1]) << 1) | int(values[10] > 0.5)
        return raw if raw < 2**31 else raw - 2**32

    goal_x, goal_y, drone_x, drone_y = values[:4]
    goal_distance = min(7, math.floor(math.hypot(goal_x, goal_y) * 10000 / 2000))
    drone_distance_cm = math.hypot(drone_x, drone_y) * 10000
    drone_distance = 0 if values[6] <= 0.5 else next(
        (i + 1 for i, threshold in enumerate((500, 1000, 2000, 3000, 5000, 8000))
         if drone_distance_cm < threshold), 7)

    def sector(y, x):
        return min(7, math.floor((math.atan2(y, x) + math.pi) * 8 / (2 * math.pi)))

    goal_sector = sector(goal_y, goal_x)
    drone_sector = sector(drone_y, drone_x) if values[6] > 0.5 else goal_sector
    relative_sector = (drone_sector - goal_sector + 8) % 8
    return (((((goal_distance * 8 + goal_sector) * 8 + drone_distance) * 8 + relative_sector) * 2
             + int(values[10] > 0.5)) * 2 + int(values[12] > 0.5))


def analyze():
    rows = []
    for path in sorted((ROOT / "Saved/Experiments").glob("Run_11[678]*/transition_trace.csv")):
        with path.open(newline="", encoding="utf-8-sig") as handle:
            for record in csv.DictReader(handle):
                values = tuple(float(part) for part in record["observation"].split("|"))
                if len(values) == 13:
                    rows.append((path.relative_to(ROOT).as_posix(), int(record["episode_id"]),
                                 int(record["step_index"]), values))
    by_v1 = defaultdict(list)
    by_v2 = defaultdict(list)
    for row in rows:
        by_v1[key(row[3], 1)].append(row)
        by_v2[key(row[3], 2)].append(row)
    alias = {k: group for k, group in by_v1.items()
             if {row[3][12] > 0.5 for row in group} == {False, True}}
    separated = sum(1 for group in alias.values() if
                    {key(row[3], 2) for row in group if row[3][12] > 0.5}.isdisjoint(
                        {key(row[3], 2) for row in group if row[3][12] <= 0.5}))
    cross_condition_pairs = sum(sum(row[3][12] > 0.5 for row in group) *
                                sum(row[3][12] <= 0.5 for row in group) for group in alias.values())
    example = None
    if alias:
        old_key, group = next(iter(alias.items()))
        example = {"v1_key": old_key, "exposed": None, "protected": None}
        for label, protection in (("exposed", False), ("protected", True)):
            path, episode, step, values = next(row for row in group if (row[3][12] > 0.5) == protection)
            example[label] = {"path": path, "episode": episode, "step": step,
                              "v2_key": key(values, 2), "observation": values}
    return {"observation_rows": len(rows), "v1_distinct_keys": len(by_v1),
            "v2_distinct_keys": len(by_v2), "v1_cover_alias_keys": len(alias),
            "v1_exposed_protected_row_pairs": cross_condition_pairs,
            "v2_separated_cover_alias_keys": separated, "example": example,
            "scope": "Recorded finalized observations in Runs 11600-11839; not independent physical trials."}


if __name__ == "__main__":
    print(json.dumps(analyze(), indent=2))
