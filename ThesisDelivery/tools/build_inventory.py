"""Read-only inventory of DSim runs and historical research material."""

import csv
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
RUNS = ROOT / "Saved" / "Experiments"

FIELDS = [
    "study_id", "experiment_name", "original_run_id", "date", "algorithm",
    "engine_version", "source_git_sha", "scenario_and_speed", "training_episodes",
    "frozen_evaluations", "actual_transitions", "protocol_configuration",
    "original_artifact_path", "data_availability", "completeness_verification_status",
    "thesis_relevance", "known_methodological_limitations",
]


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError):
        return {}


def infer_study(run_id, m):
    rules = [
        (10100, 10224, "overnight_300_episode"),
        (10400, 10629, "four_tabular_200_speed_diagnostic"),
        (11500, 11839, "four_tabular_400_30_stability"),
        (12400, 12739, "four_tabular_state_v1_v2"),
        (12800, 12871, "feature_ablation_qualification"),
        (12900, 13239, "feature_ablation_A_B_C_D"),
    ]
    for lo, hi, name in rules:
        if lo <= run_id <= hi:
            return name
    for flag, name in [
        ("four_tabular_tactical_400_v3", "four_tabular_400_pilot"),
        ("four_tabular_speed_sweep", "four_tabular_speed_sweep"),
        ("shared_q", "shared_q_hybrid"),
        ("tactical_tabular_td_v1", "four_tabular_td"),
        ("tactical_tabular_sarsa_v1", "four_tabular_sarsa"),
        ("tactical_tabular_double_q_v1", "four_tabular_double_q"),
        ("tactical_tabular_episodic_v1", "four_tabular_episodic"),
    ]:
        if m.get(flag):
            return name
    return "historical_diagnostic_or_study"


def main():
    OUT.mkdir(exist_ok=True)
    rows = []
    ids = set()
    for path in sorted(RUNS.glob("Run_*")):
        if not path.is_dir():
            continue
        match = re.fullmatch(r"Run_(\d+)", path.name)
        if not match:
            continue
        run_id = int(match.group(1))
        ids.add(run_id)
        manifest = load_json(path / "manifest.json")
        summary = load_json(path / "run_summary.json")
        metrics = load_json(path / "run_metrics.json")
        algo = summary.get("Algorithms") or manifest.get("algorithm") or []
        if isinstance(algo, list):
            algo = ";".join(map(str, algo))
        command = manifest.get("command") or []
        speed = manifest.get("tactical_bot_speed_cm_s")
        if speed is None:
            speed = next((x.split("=", 1)[1] for x in command if x.startswith("-DSimTacticalBotSpeedCmS=")), "")
        scenario = manifest.get("scenario_id") or manifest.get("scenario") or manifest.get("difficulty") or ""
        status = summary.get("Status") or metrics.get("status") or ""
        complete = summary.get("Complete")
        if complete is True and status == "COMPLETED":
            verification = "summary-reported complete; independent contract not inferred"
        elif complete is False or status and status != "COMPLETED":
            verification = f"incomplete/diagnostic: {status or 'Complete=false'}"
        else:
            verification = "raw artifacts present; completeness unverified"
        if not manifest and not summary:
            availability = "partial raw data"
        else:
            availability = "complete raw data" if complete is True and (path / "manifest.json").exists() else "partial raw data"
        frozen = bool(manifest.get("evaluate_only") or manifest.get("shared_q_frozen_eval") or manifest.get("tactical_tabular_frozen_eval") or (manifest.get("save_training") is False and (manifest.get("shared_q") or manifest.get("tactical_tabular_td_v1") or manifest.get("tactical_tabular_sarsa_v1") or manifest.get("tactical_tabular_double_q_v1") or manifest.get("tactical_tabular_episodic_v1"))))
        episodes = summary.get("CompletedEpisodes", "")
        transitions = summary.get("ExecutedActions", summary.get("AcceptedTransitions", ""))
        rows.append({
            "study_id": infer_study(run_id, manifest),
            "experiment_name": manifest.get("study_id") or manifest.get("experiment_name") or path.name,
            "original_run_id": run_id,
            "date": manifest.get("created_utc") or manifest.get("start_time_utc") or "",
            "algorithm": algo,
            "engine_version": manifest.get("ue_version") or "",
            "source_git_sha": manifest.get("git_sha") or summary.get("GitSHA") or "",
            "scenario_and_speed": f"{scenario}; requested bot speed={speed} cm/s" if speed != "" else str(scenario),
            "training_episodes": "" if frozen else episodes,
            "frozen_evaluations": episodes if frozen else "",
            "actual_transitions": transitions,
            "protocol_configuration": manifest.get("protocol_path") or manifest.get("config_path") or "",
            "original_artifact_path": path.relative_to(ROOT).as_posix(),
            "data_availability": availability,
            "completeness_verification_status": verification,
            "thesis_relevance": "core" if run_id in range(10100, 10225) or 11500 <= run_id <= 13239 else "supporting/diagnostic; see study report",
            "known_methodological_limitations": "episode count is not equal experience; check source, scene, seed diversity and terminal distribution",
        })

    # Reports and preexisting archives are explicit evidence even when no live Run directory survives.
    for folder, pattern, kind in [(ROOT / "docs", "*.md", "report-only"), (ROOT / "Exports", "*.zip", "archived-only"), (ROOT / "Saved" / "ThesisFinalResults", "*.zip", "archived-only")]:
        if not folder.exists():
            continue
        for path in sorted(folder.rglob(pattern)):
            rows.append({
                "study_id": path.stem,
                "experiment_name": path.stem.replace("_", " "),
                "original_run_id": "",
                "date": "", "algorithm": "", "engine_version": "", "source_git_sha": "",
                "scenario_and_speed": "", "training_episodes": "", "frozen_evaluations": "",
                "actual_transitions": "", "protocol_configuration": "",
                "original_artifact_path": path.relative_to(ROOT).as_posix(),
                "data_availability": kind,
                "completeness_verification_status": "source indexed; underlying claims require per-study verification",
                "thesis_relevance": "historical or core report",
                "known_methodological_limitations": "report text is not raw measurement" if kind == "report-only" else "archive contents catalogued separately",
            })

    archive_paths = [ROOT / "DSim_Thesis_Functional_Validation.zip", ROOT / "DSim_Thesis_Functional_Validation_Closure.zip"]
    archive_paths += list((ROOT / "Exports").glob("*.zip"))
    archive_paths += list((ROOT / "Saved" / "ThesisFinalResults").glob("*.zip"))
    archive_paths += list((ROOT / "Saved" / "ReliabilityValidation" / "Hybrid").glob("*.zip"))
    archived_only = set()
    for path in archive_paths:
        try:
            with zipfile.ZipFile(path) as z:
                for member in z.namelist():
                    for found in re.findall(r"Run_(\d+)", member):
                        rid = int(found)
                        if rid in ids or rid in archived_only:
                            continue
                        archived_only.add(rid)
                        rows.append({
                            "study_id": "historical_archive_only", "experiment_name": f"Run_{rid}",
                            "original_run_id": rid, "date": "", "algorithm": "", "engine_version": "",
                            "source_git_sha": "", "scenario_and_speed": "", "training_episodes": "",
                            "frozen_evaluations": "", "actual_transitions": "", "protocol_configuration": "",
                            "original_artifact_path": f"{path.relative_to(ROOT).as_posix()}!/{member}",
                            "data_availability": "archived-only",
                            "completeness_verification_status": "archive member indexed; run contract not independently checked",
                            "thesis_relevance": "historical; inspect archive member",
                            "known_methodological_limitations": "original run directory unavailable in live tree",
                        })
        except (OSError, zipfile.BadZipFile):
            pass

    with (OUT / "COMPLETE_RESEARCH_INVENTORY.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "inventory_stats.json").write_text(json.dumps({
        "live_run_count": len(ids), "archived_only_run_count": len(archived_only), "indexed_evidence_rows": len(rows),
        "summary_reported_complete_runs": sum("summary-reported complete" in r["completeness_verification_status"] for r in rows),
        "report_or_archive_rows": len(rows) - len(ids),
    }, indent=2), encoding="utf-8")
    print(json.dumps({"runs": len(ids), "rows": len(rows)}))


if __name__ == "__main__":
    main()
