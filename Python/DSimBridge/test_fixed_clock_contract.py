"""CLI guards for the opt-in fixed simulation clock."""
import subprocess
import sys
import unittest
from pathlib import Path
from simulation_clock_contract import validate_fixed_clock_summary


SCRIPT = Path(__file__).with_name("cpp_smoke.py")


class FixedClockContractTests(unittest.TestCase):
    def _rejects(self, *args):
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--run-id", "99999999", *args],
            capture_output=True, text=True, timeout=10,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("error:", completed.stderr)

    def test_requires_exact_action_budget(self):
        self._rejects("--fixed-simulation-fps", "60", "--time-scale", "1")

    def test_rejects_time_dilation(self):
        self._rejects("--fixed-simulation-fps", "60", "--time-scale", "2",
                      "--fixed-actions", "8")

    def test_rejects_frame_cap(self):
        self._rejects("--fixed-simulation-fps", "60", "--time-scale", "1",
                      "--fixed-actions", "8", "--max-fps", "30")

    def test_rejects_nonpositive_rate(self):
        self._rejects("--fixed-simulation-fps", "0", "--time-scale", "1",
                      "--fixed-actions", "8")

    def test_world_step_and_action_accounting(self):
        valid = {"Complete": True, "ExecutedActions": 8,
                 "RequestedFixedSimulationFPS": 60, "FixedStepMismatchCount": 0,
                 "FixedWorldSteps": 360, "FixedSimulatedSeconds": 6.0}
        validate_fixed_clock_summary(valid, 8, 60)
        for change in ({"ExecutedActions": 7}, {"FixedStepMismatchCount": 1},
                       {"FixedSimulatedSeconds": 5.0}, {"Complete": False}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_fixed_clock_summary({**valid, **change}, 8, 60)

    def test_paced_mode_requires_fixed_clock(self):
        self._rejects("--fixed-clock-mode", "paced", "--time-scale", "1")

    def test_step_trace_requires_one_fixed_arena(self):
        self._rejects("--trace-fixed-steps", "--time-scale", "1")

    def test_deterministic_bt_requires_fixed_clock(self):
        self._rejects("--deterministic-bt-service", "--time-scale", "1")

    def test_timer_quantization_requires_fixed_clock(self):
        self._rejects("--quantize-fixed-timers", "--time-scale", "1")

    def test_nav_block_quantization_requires_fixed_clock(self):
        self._rejects("--quantize-nav-block-detection", "--time-scale", "1")

    def test_timeout_probe_requires_goal_only_fixed_clock(self):
        self._rejects("--fixed-timeout-probe", "--time-scale", "1")

    def test_training_pilot_requires_explicit_fixed_clock(self):
        self._rejects("--fixed-training-pilot", "--time-scale", "1")

    def test_local_avoidance_requires_controlled_hornbeam_probe(self):
        self._rejects("--drone-local-avoidance-probe", "--time-scale", "1")

    def test_hornbeam_probe_requires_physical_collision(self):
        self._rejects("--autonomous-hornbeam-probe", "--time-scale", "1")

    def test_cover_attack_probe_requires_hornbeam_context(self):
        self._rejects("--autonomous-cover-attack-probe", "--time-scale", "1")


if __name__ == "__main__":
    unittest.main()
