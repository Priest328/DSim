"""Run-end aggregation for Python-controlled UE experiments; episode rows remain UE-owned."""
from __future__ import annotations

import csv
import json
import math
import os
import threading
import time
from collections import Counter
from pathlib import Path

import psutil


class PythonProcessSampler:
    """One-second process-only samples; CPU% uses all logical cores as 100%."""

    def __init__(self, path: Path):
        self.path = path
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)
        self.started = time.monotonic()

    def start(self):
        self.thread.start()

    def close(self):
        self.stop_event.set()
        self.thread.join(timeout=3)

    def _sample(self):
        process = psutil.Process(os.getpid())
        process.cpu_percent(None)
        logical = psutil.cpu_count(logical=True) or 1
        with self.path.open("x", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(("ElapsedWallSeconds", "ProcessCpuPercent", "ProcessRamMB"))
            while not self.stop_event.wait(1.0):
                writer.writerow((time.monotonic() - self.started,
                                 process.cpu_percent(None) / logical,
                                 process.memory_info().rss / 1048576))
                file.flush()


def _rows(path: Path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def aggregate(out: Path, manifest: dict, wall_seconds: float, *, complete: bool,
              completion_reason: str, executed_actions_override: int | None = None) -> dict:
    """Validate episode identity/counts and summarize over one common run wall interval."""
    if not math.isfinite(wall_seconds) or wall_seconds <= 0:
        raise ValueError("Invalid run wall seconds")
    episodes = [row for path in out.rglob("episode_summary.csv") for row in _rows(path)]
    identities = [(int(r["RunId"]), int(r["PairIndex"]), int(r["EpisodeId"])) for r in episodes]
    if len(identities) != len(set(identities)):
        raise ValueError("Duplicate episode identity")
    if any(key[0] != manifest["run_id"] for key in identities):
        raise ValueError("Mixed RunIds")
    for row in episodes:
        if not math.isfinite(float(row["EpisodeWallSeconds"])) or not math.isfinite(float(row["ActionsPerSecond"])):
            raise ValueError("Non-finite episode metric")
    completed_episode_actions = sum(int(r["ExecutedActions"]) for r in episodes)
    actions = completed_episode_actions if executed_actions_override is None else executed_actions_override
    if actions < completed_episode_actions:
        raise ValueError("Executed action count is below completed episode count")
    reasons = Counter(r["FinishReason"].split("::")[-1] for r in episodes)
    ue_samples = _rows(out / "performance_samples.csv")
    py_samples = _rows(out / "python_performance_samples.csv")
    def stats(rows):
        if not rows:
            return {"sample_count": 0, "average_cpu_percent": None, "peak_cpu_percent": None,
                    "average_ram_mb": None, "peak_ram_mb": None}
        cpu = [float(r["ProcessCpuPercent"]) for r in rows]
        ram = [float(r["ProcessRamMB"]) for r in rows]
        if not all(map(math.isfinite, cpu + ram)):
            raise ValueError("Non-finite process sample")
        return {"sample_count": len(rows), "average_cpu_percent": sum(cpu) / len(cpu),
                "peak_cpu_percent": max(cpu), "average_ram_mb": sum(ram) / len(ram),
                "peak_ram_mb": max(ram)}
    summary = {"RunId": manifest["run_id"], "GitSHA": manifest["git_sha"],
               "ActiveArenaCount": manifest.get("pair_limit", 1),
               "Algorithms": [manifest.get("sb3_algorithm", manifest.get("policy", "PythonBridge"))],
               "TimeScale": manifest.get("world_time_scale", manifest.get("time_scale")),
               "WallSeconds": wall_seconds, "CompletedEpisodes": len(episodes),
               "ExecutedActions": actions, "CompletedEpisodeActions": completed_episode_actions,
               "UnfinishedEpisodeActions": actions - completed_episode_actions,
               "AggregateExecutedActionsPerSecond": actions / wall_seconds,
               "EpisodesPerSecond": len(episodes) / wall_seconds,
               "UEProcess": stats(ue_samples), "PythonProcess": stats(py_samples),
               "ErrorCount": sum(int(r["ErrorCount"]) for r in episodes),
               "GoalReached": reasons["GoalReached"], "BotKilledByDrone": reasons["BotKilledByDrone"],
               "DroneCrashed": reasons["DroneCrashed"], "Timeout": reasons["Timeout"],
               "Complete": complete, "CompletionReason": completion_reason,
               "UEManagerReachedEpisodeLimit": (out / "run_summary.json").exists()}
    (out / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
