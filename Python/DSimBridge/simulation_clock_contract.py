"""Validate opt-in fixed-clock run accounting before accepting measurements."""
import math


def validate_fixed_clock_summary(summary: dict, expected_actions: int, fps: int) -> None:
    if not summary.get("Complete") or summary.get("ExecutedActions") != expected_actions:
        raise ValueError("Fixed clock action budget incomplete")
    if summary.get("RequestedFixedSimulationFPS") != fps or summary.get("FixedStepMismatchCount") != 0:
        raise ValueError("Fixed clock rate or world-step mismatch")
    steps = summary.get("FixedWorldSteps", 0)
    simulated = summary.get("FixedSimulatedSeconds", float("nan"))
    if steps <= 0 or not math.isfinite(simulated) or abs(simulated - steps / fps) > max(0.001, steps * 1e-5):
        raise ValueError("World-step/simulated-time accounting mismatch")
