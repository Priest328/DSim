"""Rebuild the final read-only scaling and coverage tables from retained evidence."""

import csv
import json
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
SOURCE = ROOT / "docs/data/hybrid_medium_acceleration/fixed_workload_statistics.csv"


def write_table(name, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


with SOURCE.open(encoding="utf-8", newline="") as handle:
    source = list(csv.DictReader(handle))
assert len(source) == 6 and {(r["Clock"], r["ArenaCount"]) for r in source} == {
    (clock, arenas) for clock in ("paced", "uncapped") for arenas in ("1", "2", "4")}
assert all(r["Repetitions"] == "5" for r in source)

scaling = []
resources = []
for row in source:
    scaling.append({key: row[key] for key in (
        "Clock", "ArenaCount", "Repetitions", "MeanActionsPerActiveSecond",
        "ActionsPerSecondCI95HalfWidth", "MeanActionsPerEndToEndSecond",
        "PairedActiveTimeRatio", "PairedRatioCI95HalfWidth", "MeanWorldSteps",
        "MeanArenaTicks", "SourceRunIds")})
    resources.append({key: row[key] for key in (
        "Clock", "ArenaCount", "Repetitions", "MeanActiveWallSeconds",
        "MeanEndToEndWallSeconds", "MeanCPUPercentNormalized", "MeanPeakRamMB",
        "MeanWorldSteps", "MeanArenaTicks", "SourceRunIds")})
write_table("FINAL_SCALING_TABLE.csv", scaling)
write_table("FINAL_RESOURCE_PROFILE.csv", resources)

def coverage(path):
    report = json.loads(path.read_text(encoding="utf-8"))["files"]
    production = [v["summary"] for name, v in report.items()
                  if not PureWindowsPath(name).name.startswith("test_")]
    return (len(production), sum(v["num_statements"] for v in production),
            sum(v["covered_lines"] for v in production),
            sum(v["num_branches"] for v in production),
            sum(v["covered_branches"] for v in production),
            sum(v["covered_lines"] == 0 for v in production))

before = coverage(OUT / "COVERAGE_EXTENSION_V2_PYTHON.json")
after = coverage(OUT / "FINAL_OPTIMIZATION_COVERAGE.json")
assert before[0] == after[0] == 91 and before[1] == after[1] == 8642
assert before[3] == after[3] == 3026
write_table("FINAL_COVERAGE_COMPARISON.csv", [
    dict(Snapshot=label, ProductionFiles=values[0], CoveredLines=values[2],
         TotalLines=values[1], LinePercent=f"{100*values[2]/values[1]:.2f}",
         CoveredBranches=values[4], TotalBranches=values[3],
         BranchPercent=f"{100*values[4]/values[3]:.2f}",
         ZeroCoveredProductionFiles=values[5], SourceJSON=filename)
    for label, values, filename in (
        ("previous", before, "COVERAGE_EXTENSION_V2_PYTHON.json"),
        ("final", after, "FINAL_OPTIMIZATION_COVERAGE.json"))])
print("previous", before, "final", after)
