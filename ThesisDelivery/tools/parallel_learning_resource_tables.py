"""Read-only tables for the final bounded Hybrid profiler and coverage review."""

import csv
import hashlib
import json
import sys
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
sys.path.insert(0, str(ROOT / "Python/DSimBridge"))
from shared_q_contract import validate_run


def write(name, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


records = []
contracts = []
for run_id in (12120, 12121, 12122, 12123):
    run = ROOT / "Saved/Experiments" / f"Run_{run_id}"
    contracts.append(validate_run(run))
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    trace = run / "profile.utrace"
    assert summary["Complete"] and summary["ErrorCount"] == 0
    assert summary["ExecutedActions"] == summary["GlobalQUpdates"]
    assert summary["UnattributedRewardTotal"] == 0 and trace.is_file()
    records.append(dict(RunId=run_id, ArenaCount=summary["ActiveArenaCount"],
                        CompletedNaturalEpisodes=summary["CompletedEpisodes"],
                        AcceptedActions=summary["ExecutedActions"],
                        CommittedQUpdates=summary["GlobalQUpdates"],
                        ActionsPerActiveSecond=f"{summary['ExecutedActions']/summary['WallSeconds']:.6f}",
                        ActiveWallSeconds=summary["WallSeconds"],
                        WorldSteps=summary["FixedWorldSteps"],
                        SumActiveArenaSteps=sum(summary["FixedActiveWorldStepsByPair"]),
                        AverageCpuPercentNormalized=summary["AverageCpuPercent"],
                        PeakCpuPercentNormalized=summary["PeakCpuPercent"],
                        PeakRamMB=summary["PeakRamMB"],
                        BarrierCount=summary["BarrierCount"],
                        CoreBarrierWallSeconds=summary["BarrierWallSeconds"],
                        GitSHA=manifest["git_sha"],
                        UE_DLL_SHA256=manifest["sha256"]["Binaries\\Win64\\UnrealEditor-DSim.dll"],
                        MapSHA256=manifest["sha256"]["Content\\Maps\\L_TestMap.umap"],
                        TraceBytes=trace.stat().st_size,
                        TraceSHA256=hashlib.sha256(trace.read_bytes()).hexdigest(),
                        TracePath=str(trace.relative_to(ROOT)).replace("\\", "/"),
                        ManifestPath=str((run / "manifest.json").relative_to(ROOT)).replace("\\", "/"),
                        ProvenanceWarning="test/report workspace edits during series" if run_id >= 12122 else
                        "untracked evidence files only"))
write("PARALLEL_LEARNING_RUNS.csv", records)
(OUT / "PARALLEL_SHARED_Q_CONTRACT_LOG.json").write_text(
    json.dumps(contracts, indent=2), encoding="utf-8")


def scope(path):
    files = json.loads(path.read_text(encoding="utf-8"))["files"]
    selected = [value["summary"] for name, value in files.items()
                if not PureWindowsPath(name).name.startswith("test_")]
    return dict(ProductionFiles=len(selected), CoveredLines=sum(v["covered_lines"] for v in selected),
                TotalLines=sum(v["num_statements"] for v in selected),
                CoveredBranches=sum(v["covered_branches"] for v in selected),
                TotalBranches=sum(v["num_branches"] for v in selected),
                ZeroCoveredFiles=sum(v["covered_lines"] == 0 for v in selected))


coverage = []
for label, name in (("previous_final", "FINAL_OPTIMIZATION_COVERAGE.json"),
                    ("parallel_extension", "PARALLEL_FINAL_COVERAGE.json")):
    item = scope(OUT / name)
    item.update(Snapshot=label, SourceJSON=name)
    item["LinePercent"] = f"{item['CoveredLines']/item['TotalLines']*100:.2f}"
    item["BranchPercent"] = f"{item['CoveredBranches']/item['TotalBranches']*100:.2f}"
    coverage.append(item)
assert all(row["ProductionFiles"] == 91 and row["TotalLines"] == 8642 and
           row["TotalBranches"] == 3026 for row in coverage)
write("PARALLEL_FINAL_COVERAGE_COMPARISON.csv", coverage)
print("wrote", len(records), "runtime rows and", len(coverage), "coverage rows")
