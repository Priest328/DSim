import csv
import json
import tempfile
import unittest
from pathlib import Path

from timeout_probe_analysis import validate


class TimeoutProbeAnalysisTests(unittest.TestCase):
    def test_exact_boundary_and_duplicate_terminal_detection(self):
        with tempfile.TemporaryDirectory() as temporary:
            run = Path(temporary)
            (run / "run_summary.json").write_text(json.dumps({
                "Complete": True, "ErrorCount": 0, "CompletedEpisodes": 1,
                "Timeout": 1, "ExecutedActions": 0, "FixedWorldSteps": 3899}), encoding="utf-8")
            with (run / "episode_summary.csv").open("w", newline="", encoding="utf-8") as target:
                writer = csv.DictWriter(target, fieldnames=["EpisodeId", "ExecutedActions", "EpisodeDuration",
                                                             "TotalReward", "FinishReason", "EpisodeSeed"])
                writer.writeheader()
                writer.writerow(dict(EpisodeId=1, ExecutedActions=0, EpisodeDuration=65,
                                     TotalReward=-0.2, FinishReason="EDSimEpisodeFinishReason::Timeout",
                                     EpisodeSeed=6100))
            events = run / "event_trace.csv"
            events.write_text("episode_id,event\n1,start\n1,terminal_4\n", encoding="utf-8")
            log = run / "ue.log"
            log.write_text("[TimeoutProbe] phase=scheduled pair=0 episode=1 world=0.000000000 "
                           "manager_start=0.000000000 fixed_steps=0\n"
                           "[TimeoutProbe] phase=fired pair=0 episode=1 world=65.000000000 "
                           "manager_start=0.000000000 fixed_steps=3899\n", encoding="utf-8")
            self.assertTrue(validate(run, log, 1)["pass"])
            events.write_text(events.read_text(encoding="utf-8") + "1,terminal_4\n", encoding="utf-8")
            self.assertFalse(validate(run, log, 1)["checks"]["one_terminal"])
            events.write_text("episode_id,event\n1,start\n1,terminal_4\n", encoding="utf-8")
            log.write_text(log.read_text(encoding="utf-8").replace("world=65.000000000", "world=64.983333333"),
                           encoding="utf-8")
            self.assertFalse(validate(run, log, 1)["checks"]["deadline_logical_step"])


if __name__ == "__main__":
    unittest.main()
