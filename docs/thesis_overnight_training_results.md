# Thesis overnight training protocol

Source protocol: `Python/DSimBridge/configs/thesis_overnight_training_v1.json`.
The detached controller writes live status, process samples, per-run logs and a partial
evidence report to `Saved/ThesisOvernight`. Every RunId is new and never reused.

Primary queue: shared Q v1/v2 on TacticalMediumV2, PPO on TacticalMediumV2,
then shared Q v1/v2 on four TacticalMediumHybridV1 physical arenas. All use
fixed 60 Hz paced simulation. Four-arena 300-episode budgets are 75 per pair.
Single-arena Q checkpoints are initial policy 0 and episode boundaries
10, 25, 50, 100, 150, 200, 250, 300. Hybrid policy publications occur
after equal per-pair natural episode barriers; the requested minimum totals
0, 10, 25, 50, 100, 150, 200, 250, 300 map to observed totals
0, 12, 28, 52, 100, 152, 200, 252, 300. PPO uses natural episode
rollout updates at the stated episode checkpoints. The resulting models support
frozen inference; neither UE/Python process has a verified exact resume path.

An incomplete attempt is retained and stops the queue. No administrative
terminal is counted as a natural episode. CPU and memory samples are stored
per run. The controller does not change Windows power settings: the machine
must remain awake and on power. Use `status`, `stop`, and `report` subcommands
of `thesis_overnight_controller.py` with the project's `uv` environment.

Completed training and evaluation results must be read from the generated
`Saved/ThesisOvernight` report and validated raw `Saved/Experiments/Run_*`
artifacts. Training completion alone establishes no policy improvement.

## Safe continuation

The original `start` command does not skip existing RunIds. After the original
07:00 local cutoff, use only the separately versioned `resume` command with
`thesis_overnight_resume_v1.json`. It independently validates every existing
training and frozen evaluation Run before skipping it, refuses incomplete
artifacts, and stops before starting new work after the resume cutoff. Its
source allowlist permits changes only to this controller, its tests and the
resume authorization; the simulator and original protocol remain frozen.
