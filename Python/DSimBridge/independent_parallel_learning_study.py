"""Run the frozen, bounded independent-learner comparison sequentially."""

import csv
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "Python/DSimBridge/configs/independent_parallel_learning_v1.json"
STATUS = ROOT / "Saved/IndependentParallelStudy/status.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def save_status(data):
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    temp = STATUS.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(STATUS)


def jobs(protocol):
    for group in protocol["run_matrix"]:
        for pair, run_id in enumerate(group["sequential_run_ids"]):
            yield group["seed"], run_id, pair
        yield group["seed"], group["parallel_run_id"], None


def command(seed, run_id, pair, episodes, wall_timeout):
    args = [sys.executable, str(ROOT / "Python/DSimBridge/cpp_smoke.py"),
            "--run-id", str(run_id), "--pair-limit", "4", "--episodes", str(episodes),
            "--timeout", str(wall_timeout), "--time-scale", "1", "--scenario-seed", str(seed),
            "--editor-demo-mode", "FourIndependent", "--editor-demo-arena-count", "4",
            "--independent-reference-arena-count", "4", "--editor-demo-clock", "Paced",
            "--save-training", "--insights-trace"]
    if pair is not None:
        args.extend(["--only-pair", str(pair)])
    return args


def validate(run_id, pair, seed, episodes, source_sha, map_sha):
    run = ROOT / f"Saved/Experiments/Run_{run_id}"
    summary = json.loads((run / "run_summary.json").read_text(encoding="utf-8"))
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    expected_pairs = [pair] if pair is not None else list(range(4))
    if (summary["GitSHA"] != source_sha or manifest["git_sha"] != source_sha or
            manifest["sha256"]["Content\\Maps\\L_TestMap.umap"].upper() != map_sha or
            summary["CompletedEpisodes"] != episodes * len(expected_pairs) or
            summary["ActiveArenaCount"] != len(expected_pairs) or
            summary["FixedStepMismatchCount"] != 0 or
            summary["RequestedFixedSimulationFPS"] != 60 or
            summary["FixedClockMode"].lower() != "paced"):
        raise RuntimeError(f"Run_{run_id}: source, clock, arena or episode contract failed")
    rows = []
    for path in run.glob("Arena_*/episode_summary.csv"):
        with path.open(newline="", encoding="utf-8-sig") as stream:
            rows.extend(csv.DictReader(stream))
    if len(rows) != episodes * len(expected_pairs):
        raise RuntimeError(f"Run_{run_id}: missing episode rows")
    for row in rows:
        index, episode = int(row["PairIndex"]), int(row["EpisodeId"])
        expected_seed = seed + ((episode - 1) * 4 + index) * 7919
        if (index not in expected_pairs or int(row["EpisodeSeed"]) != expected_seed or
                row["SaveSucceeded"] != "1" or not Path(row["OutputTrainingFile"]).is_file() or
                row["FinishReason"] not in ("EDSimEpisodeFinishReason::GoalReached",
                                                "EDSimEpisodeFinishReason::BotKilledByDrone",
                                                "EDSimEpisodeFinishReason::DroneCrashed",
                                                "EDSimEpisodeFinishReason::Timeout")):
            raise RuntimeError(f"Run_{run_id}: episode/checkpoint/seed contract failed: {row}")
    trace = run / "profile.utrace"
    if not trace.is_file() or trace.stat().st_size == 0:
        raise RuntimeError(f"Run_{run_id}: missing Unreal Insights trace")
    return {"summary": summary, "rows": rows, "trace_sha256": sha(trace)}


def main():
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    for filename, key in (("Content/Maps/L_TestMap.umap", "map_sha256"),
                          ("Source/DSim/AI/Training/DSimSimulationManager.cpp", "manager_cpp_sha256"),
                          ("Source/DSim/AI/Training/DSimSimulationManager.h", "manager_h_sha256"),
                          ("Python/DSimBridge/cpp_smoke.py", "runner_sha256")):
        if sha(ROOT / filename) != protocol[key]:
            raise RuntimeError(f"Frozen protocol source mismatch: {filename}")
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(ROOT))
    if memory.available < 4 * 1024**3 or disk.free < 10 * 1024**3:
        raise RuntimeError("Insufficient RAM or disk for bounded run")
    if any("unrealeditor" in (p.info["name"] or "").lower() for p in psutil.process_iter(["name"])):
        raise RuntimeError("Another Unreal Editor process is active")
    source_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    state = {"protocol_sha256": sha(PROTOCOL), "source_sha": source_sha, "jobs": []}
    save_status(state)
    for seed, run_id, pair in jobs(protocol):
        run = ROOT / f"Saved/Experiments/Run_{run_id}"
        if run.exists():
            raise RuntimeError(f"Refusing to overwrite {run}")
        if psutil.virtual_memory().available < 4 * 1024**3 or psutil.disk_usage(str(ROOT)).free < 10 * 1024**3:
            raise RuntimeError("Resource stop threshold reached")
        spec = {"run_id": run_id, "seed": seed, "pair": pair, "state": "RUNNING"}
        state["jobs"].append(spec)
        save_status(state)
        start = time.monotonic()
        log = STATUS.parent / f"Run_{run_id}_controller.log"
        last_cpu = 0.0
        peak_rss = 0
        with log.open("w", encoding="utf-8") as output:
            process = subprocess.Popen(command(seed, run_id, pair, protocol["episodes_per_pair"],
                                               protocol["runner_wall_timeout_seconds"]),
                                       cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            parent = psutil.Process(process.pid)
            while process.poll() is None:
                try:
                    children = parent.children(recursive=True)
                except psutil.NoSuchProcess:
                    children = []
                for child in children:
                    try:
                        if "unrealeditor" in child.name().lower():
                            cpu = child.cpu_times()
                            last_cpu = max(last_cpu, cpu.user + cpu.system)
                            peak_rss = max(peak_rss, child.memory_info().rss)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                time.sleep(0.5)
        spec.update({"end_to_end_wall_seconds": time.monotonic() - start,
                     "sampled_ue_cpu_seconds": last_cpu, "sampled_peak_ue_ram_mb": peak_rss / 1024**2,
                     "controller_log": str(log), "exit_code": process.returncode})
        if process.returncode != 0:
            spec["state"] = "FAILED"
            save_status(state)
            raise RuntimeError(f"Run_{run_id} failed; see {log}")
        try:
            result = validate(run_id, pair, seed, protocol["episodes_per_pair"], source_sha,
                              protocol["map_sha256"])
        except Exception:
            spec["state"] = "FAILED_CONTRACT"
            save_status(state)
            raise
        spec.update({"state": "PASS", "episodes": result["summary"]["CompletedEpisodes"],
                     "actions": result["summary"]["ExecutedActions"],
                     "trace_sha256": result["trace_sha256"]})
        save_status(state)
        print(f"Run_{run_id} PASS: {spec['episodes']} episodes; {spec['actions']} actions", flush=True)


if __name__ == "__main__":
    main()
