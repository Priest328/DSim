"""Collect unmodified research tables from live files and historical ZIPs.

Run only after build_inventory.py. This program never writes to the source trees.
"""

import csv
import hashlib
import io
import json
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
ARCHIVES = OUT / "Archives"
ARCHIVE = ARCHIVES / "DSim_Thesis_ALL_CSV_AND_TABLES.zip"
PREFIX = "DSim_Thesis_ALL_CSV_AND_TABLES"
EXTS = {".csv", ".tsv", ".xlsx", ".xls", ".ods"}
EXCLUDE_DIRS = {"Intermediate", "Binaries", "DerivedDataCache", ".git", ".venv", "ThesisDelivery", "node_modules", "__pycache__"}
HISTORICAL_ZIPS = [
    ROOT / "DSim_Thesis_Functional_Validation.zip",
    ROOT / "DSim_Thesis_Functional_Validation_Closure.zip",
    ROOT / "Exports" / "DSim_Thesis_300Episode_FinalResults.zip",
    ROOT / "Exports" / "DSim_Thesis_Historical_Experiments.zip",
    ROOT / "Saved" / "ReliabilityValidation" / "Hybrid" / "FourArena.zip",
    ROOT / "Saved" / "ReliabilityValidation" / "Hybrid" / "Scaling.zip",
    ROOT / "Saved" / "ThesisFinalResults" / "DSim_Thesis_Final_Experiments.zip",
]
INDEX_FIELDS = ["archive_relative_path", "original_path", "study_run_id", "category", "raw_or_derived", "algorithm", "scenario_regime", "format", "file_size", "row_count", "columns", "sha256", "report_reference", "data_quality_warnings"]
RUN_META = {}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def category(path):
    s = str(path).lower().replace("\\", "/")
    match = re.search(r"run_(\d+)", s)
    if match:
        rid = int(match.group(1))
        if 12900 <= rid <= 13239:
            return "08_feature_ablation"
        if 12400 <= rid <= 12739:
            return "07_state_representation"
        if 10400 <= rid <= 11839:
            return "03_four_tabular_algorithms" if not 11000 <= rid <= 11200 else "06_tactical_scenarios"
        if 10101 <= rid <= 10224:
            if rid == 10103 or 10210 <= rid <= 10214:
                return "04_ppo"
            return "05_shared_q_hybrid"
        if 8000 <= rid < 8500:
            return "09_benchmark_performance"
    if "feature_ablation" in s:
        return "08_feature_ablation"
    if "state_representation" in s or "state_alias" in s or "state_v1_v2" in s:
        return "07_state_representation"
    if "four_tabular" in s or "tactical_tabular" in s:
        return "03_four_tabular_algorithms"
    if "ppo" in s or "rollout" in s:
        return "04_ppo"
    if "shared_q" in s or "hybrid" in s or "arena" in s:
        return "05_shared_q_hybrid"
    if "speed_sweep" in s or "tactical" in s or "cover" in s or "attack" in s:
        return "06_tactical_scenarios"
    if "benchmark" in s or "scaling" in s or "performance" in s or "profil" in s:
        return "09_benchmark_performance"
    if "test" in s or "contract" in s or "repro" in s:
        return "10_tests_reproducibility"
    if "thesis" in s or "summary" in s or "comparison" in s:
        return "11_final_thesis_tables"
    if "2d" in s or "twod" in s:
        return "02_2d_representations"
    return "01_original_q_learning"


def study(path):
    m = re.search(r"Run_(\d+)", str(path), re.I)
    return m.group(0) if m else ""


def run_metadata(path):
    m = re.search(r"Run_(\d+)", str(path), re.I)
    if not m:
        return "", ""
    rid = int(m.group(1))
    if rid not in RUN_META:
        manifest = ROOT / "Saved" / "Experiments" / f"Run_{rid}" / "manifest.json"
        summary = ROOT / "Saved" / "Experiments" / f"Run_{rid}" / "run_summary.json"
        try:
            mdata = json.loads(manifest.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            mdata = {}
        try:
            sdata = json.loads(summary.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            sdata = {}
        algos = sdata.get("Algorithms") or [mdata.get("algorithm", "")]
        algo = ";".join(map(str, algos)) if isinstance(algos, list) else str(algos)
        speed = mdata.get("tactical_bot_speed_cm_s")
        mode = mdata.get("fixed_clock_mode", "")
        scenario = mdata.get("scenario_id") or mdata.get("difficulty") or ""
        regime = f"{scenario}; speed_request={speed if speed is not None else 'unspecified'} cm/s; clock={mode}"
        RUN_META[rid] = (algo, regime)
    return RUN_META[rid]


def table_info(data, ext):
    if ext not in {".csv", ".tsv"}:
        return "", "", "binary spreadsheet; rows not parsed"
    for enc in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return "", "", "unreadable text encoding"
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter="\t" if ext == ".tsv" else ",")
        cols = next(reader, [])
        count = sum(1 for _ in reader)
        return count, " | ".join(cols)[:1000], ""
    except csv.Error as exc:
        return "", "", f"CSV parse error: {exc}"


def add(zout, members, index, arcpath, data, original, ext, warning=""):
    if arcpath in members:
        raise RuntimeError(f"duplicate archive path: {arcpath}")
    digest = sha(data)
    rows, cols, parse_warning = table_info(data, ext)
    zout.writestr(arcpath, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=3)
    members[arcpath] = {"sha256": digest, "size": len(data), "source": original}
    cat = category(original)
    algorithm, regime = run_metadata(original)
    index.append(dict(zip(INDEX_FIELDS, [
        arcpath.removeprefix(PREFIX + "/"), original, study(original), cat,
        "derived" if original.startswith("docs/") or original.startswith("ThesisDelivery/") else "raw",
        algorithm, regime, ext.lstrip("."), len(data), rows, cols, digest, "", "; ".join(x for x in (warning, parse_warning) if x),
    ])))


def csv_bytes(rows, fields):
    output = io.StringIO(newline="")
    w = csv.DictWriter(output, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def main():
    ARCHIVES.mkdir(parents=True, exist_ok=True)
    if ARCHIVE.exists():
        raise RuntimeError(f"Refusing to overwrite {ARCHIVE}")
    members = {}
    index = []
    missing = []
    zip_sources = []
    with zipfile.ZipFile(ARCHIVE, "w", allowZip64=True) as zout:
        for root, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            for name in sorted(files):
                path = Path(root) / name
                if path.suffix.lower() not in EXTS:
                    continue
                rel = path.relative_to(ROOT).as_posix()
                cat = category(rel)
                arc = f"{PREFIX}/{cat}/{rel}"
                try:
                    add(zout, members, index, arc, path.read_bytes(), rel, path.suffix.lower())
                except (OSError, PermissionError) as exc:
                    missing.append(f"{rel}: {exc}")
        # Include every newly derived thesis table as a separately identified source.
        for path in sorted((OUT / "Tables").rglob("*.csv")):
            rel = path.relative_to(ROOT).as_posix()
            add(zout, members, index, f"{PREFIX}/11_final_thesis_tables/{rel}", path.read_bytes(), rel, ".csv")
        inventory = OUT / "COMPLETE_RESEARCH_INVENTORY.csv"
        if inventory.exists():
            rel = inventory.relative_to(ROOT).as_posix()
            add(zout, members, index, f"{PREFIX}/11_final_thesis_tables/{rel}", inventory.read_bytes(), rel, ".csv")
        for source in HISTORICAL_ZIPS:
            if not source.exists():
                missing.append(f"archive absent: {source.relative_to(ROOT).as_posix()}")
                continue
            zip_sources.append(source.relative_to(ROOT).as_posix())
            try:
                with zipfile.ZipFile(source) as zin:
                    for entry in zin.infolist():
                        if entry.is_dir() or Path(entry.filename).suffix.lower() not in EXTS:
                            continue
                        safe = Path(entry.filename.replace("\\", "/"))
                        if ".." in safe.parts or safe.is_absolute():
                            missing.append(f"unsafe archive path {source.name}!{entry.filename}")
                            continue
                        origin = f"{source.relative_to(ROOT).as_posix()}!/{entry.filename}"
                        arc = f"{PREFIX}/historical_archives/{source.stem}/{safe.as_posix()}"
                        try:
                            add(zout, members, index, arc, zin.read(entry), origin, safe.suffix.lower(), "archived copy; may duplicate live source")
                        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                            missing.append(f"{origin}: {exc}")
            except (OSError, zipfile.BadZipFile) as exc:
                missing.append(f"unreadable archive {source}: {exc}")
        for path in sorted((ROOT / "docs").rglob("*.md")):
            # Retain original source of substantive report tables.
            data = path.read_bytes()
            if b"|---" not in data and b"| ---" not in data:
                continue
            rel = path.relative_to(ROOT).as_posix()
            arc = f"{PREFIX}/report_tables/{rel}"
            if arc in members:
                continue
            zout.writestr(arc, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=3)
            members[arc] = {"sha256": sha(data), "size": len(data), "source": rel}
        index.sort(key=lambda r: r["archive_relative_path"])
        master = csv_bytes(index, INDEX_FIELDS)
        master_path = f"{PREFIX}/MASTER_TABLE_INDEX.csv"
        zout.writestr(master_path, master)
        members[master_path] = {"sha256": sha(master), "size": len(master), "source": "generated index"}
        readme = ("# DSim thesis tables archive\n\n"
                  "Original table bytes and paths are preserved. `MASTER_TABLE_INDEX.csv` lists every table, "
                  "including historical ZIP members. Reports with Markdown tables are in `report_tables/`. "
                  "A source reference ending in `!/` denotes an entry in an existing ZIP. "
                  "Run completeness is established by the original manifest and independent contract, "
                  "not inclusion here. Duplicate content may occur at different provenance paths.\n")
        readme_bytes = readme.encode("utf-8")
        readme_path = f"{PREFIX}/README.md"
        zout.writestr(readme_path, readme_bytes)
        members[readme_path] = {"sha256": sha(readme_bytes), "size": len(readme_bytes), "source": "generated"}
        checksums = "".join(f"{v['sha256']}  {k}\n" for k, v in sorted(members.items())).encode()
        zout.writestr(f"{PREFIX}/checksums.sha256", checksums)
        manifest = {
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "project": str(ROOT), "branch": "experiment/reliability-validation",
            "frozen_source_git_sha": "2f58cb4f2415c5aac02fb2a55d4bf91075453b1a",
            "table_count": len(index), "csv_count": sum(r["format"] == "csv" for r in index),
            "historical_archives_read": zip_sources, "missing_or_unreadable": missing,
            "files": members,
        }
        zout.writestr(f"{PREFIX}/archive_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    # Read every entry, validating CRC and exact hashes, including generated metadata.
    with zipfile.ZipFile(ARCHIVE) as zin:
        bad = zin.testzip()
        if bad:
            raise RuntimeError(f"CRC failure: {bad}")
        for arc, expected in members.items():
            data = zin.read(arc)
            if sha(data) != expected["sha256"]:
                raise RuntimeError(f"hash mismatch: {arc}")
        if len(zin.namelist()) != len(set(zin.namelist())):
            raise RuntimeError("ambiguous duplicate archive path")
    digest = hashlib.sha256()
    with ARCHIVE.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            digest.update(block)
    sidecar = ARCHIVE.with_name(ARCHIVE.name + ".sha256")
    sidecar.write_text(f"{digest.hexdigest()}  {ARCHIVE.name}\n", encoding="ascii")
    result = {"tables": len(index), "csv": manifest["csv_count"], "bytes": ARCHIVE.stat().st_size,
              "zip_sha256": digest.hexdigest(), "missing_or_unreadable": missing, "historical_archives": zip_sources}
    (OUT / "table_archive_verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "missing_or_unreadable"}))
    print(f"missing/unreadable: {len(missing)}")


if __name__ == "__main__":
    main()
