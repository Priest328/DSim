"""Build and independently verify the compact thesis evidence handoff ZIP."""

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
ARCHIVE = OUT / "Archives" / "DSim_Thesis_Essential_Evidence.zip"
PREFIX = "DSim_Thesis_Essential_Evidence"
RUNS = list(range(10101, 10106)) + list(range(10200, 10225)) + list(range(11500, 11512)) + list(range(12400, 12424)) + list(range(12900, 12924))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def files():
    for path in OUT.glob("*.md"):
        yield path
    for path in OUT.glob("*.csv"):
        yield path
    for folder in (OUT / "Tables", OUT / "Figures"):
        if folder.exists():
            yield from folder.rglob("*")
    yield from (OUT / "tools").glob("*.py")
    for folder in (ROOT / "docs", ROOT / "Python" / "DSimBridge" / "configs"):
        if folder.exists():
            yield from (p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in {".md", ".csv", ".json", ".svg", ".png"})
    for name in ("requirements.txt", "uv.lock", "pyproject.toml"):
        for path in (ROOT / name, ROOT / "Python" / "DSimBridge" / name):
            if path.exists():
                yield path
    bridge = ROOT / "Python" / "DSimBridge"
    for pattern in ("analyze_*.py", "summarize_*.py", "*_report.py", "thesis_overnight_controller.py"):
        yield from bridge.glob(pattern)
    for rid in RUNS:
        for name in ("manifest.json", "run_summary.json", "run_metrics.json"):
            path = ROOT / "Saved" / "Experiments" / f"Run_{rid}" / name
            if path.exists():
                yield path
    for path in [ROOT / "Saved" / "ThesisOvernight" / "morning_report.json",
                 ROOT / "Saved" / "ThesisOvernight" / "training_runs.csv",
                 ROOT / "Saved" / "ThesisOvernight" / "evaluation_runs.csv",
                 ROOT / "Saved" / "Logs" / "DSim_FeatureAblation_Automation.log",
                 ROOT / "Saved" / "Logs" / "DSim_StateV1V2_Automation_Final.log"]:
        if path.exists():
            yield path


def main():
    if ARCHIVE.exists():
        raise RuntimeError(f"Refusing to overwrite {ARCHIVE}")
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    records = {}
    with zipfile.ZipFile(ARCHIVE, "w", allowZip64=True) as zout:
        for path in sorted(set(p for p in files() if p.is_file())):
            rel = path.relative_to(ROOT).as_posix()
            arc = f"{PREFIX}/{rel}"
            data = path.read_bytes()
            zout.writestr(arc, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=3)
            records[arc] = {"source": rel, "size": len(data), "sha256": sha(data)}
        readme = ("# Essential DSim thesis evidence\n\n"
                  "Frozen source: 2f58cb4f2415c5aac02fb2a55d4bf91075453b1a. "
                  "Includes thesis handoff, study reports, configurations, figures, "
                  "selected run manifests/summaries and verification evidence. "
                  "All raw trace CSV files are in the separate ALL_CSV_AND_TABLES archive; "
                  "large original checkpoints remain in Saved/Experiments and preexisting Exports archives. "
                  "A manifest's `Complete` flag is not an independent research-quality verdict.\n")
        b = readme.encode("utf-8")
        arc = f"{PREFIX}/README.md"
        zout.writestr(arc, b)
        records[arc] = {"source": "generated", "size": len(b), "sha256": sha(b)}
        checksums = "".join(f"{v['sha256']}  {k}\n" for k, v in sorted(records.items())).encode()
        zout.writestr(f"{PREFIX}/checksums.sha256", checksums)
        manifest = {"created_utc": datetime.now(timezone.utc).isoformat(), "branch": "experiment/reliability-validation",
                    "frozen_source_git_sha": "2f58cb4f2415c5aac02fb2a55d4bf91075453b1a",
                    "file_count": len(records), "files": records,
                    "omitted": ["full UE installation", "DerivedDataCache/Intermediate/Binaries", "full raw step traces and checkpoints (separate archives/original Runs)"]}
        zout.writestr(f"{PREFIX}/archive_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode())
    with zipfile.ZipFile(ARCHIVE) as zin:
        bad = zin.testzip()
        if bad:
            raise RuntimeError(f"CRC failure: {bad}")
        if len(zin.namelist()) != len(set(zin.namelist())):
            raise RuntimeError("duplicate path")
        for arc, item in records.items():
            if sha(zin.read(arc)) != item["sha256"]:
                raise RuntimeError(f"hash mismatch {arc}")
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    (ARCHIVE.parent / (ARCHIVE.name + ".sha256")).write_text(f"{digest}  {ARCHIVE.name}\n", encoding="ascii")
    (OUT / "essential_archive_verification.json").write_text(json.dumps({"files": len(records), "bytes": ARCHIVE.stat().st_size, "sha256": digest, "crc_pass": True}, indent=2), encoding="utf-8")
    print(json.dumps({"files": len(records), "bytes": ARCHIVE.stat().st_size, "sha256": digest}))


if __name__ == "__main__":
    main()
