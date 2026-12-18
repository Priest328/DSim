# Phase 6A: accelerated simulation clock (one arena)

**Phase 6A.2 update:** A cover-navigation divergence was traced to UE path-following block detection sampling on a strict 0.5 s world-time boundary. The opt-in `-DSimQuantizeNavBlockDetection` aligns the blocked-move callback without disabling collision or navigation. Five paced/uncapped seed pairs each in GoalOnly, Medium and cover collision now match scripted actions, episode outcomes and sampled actor trajectories; same-mode controls also match. Some cross-mode `OnActorHit` callback counts differ, and no accelerated learner experiment has been run. Thus general accelerated RL remains unvalidated. See [fixed_step_equivalence_validation.md](fixed_step_equivalence_validation.md) and [navigation_determinism_root_cause.md](navigation_determinism_root_cause.md).

The 0.0001 s boundary adjustment is a limited float-tie workaround, not a general integer simulation clock. It was checked at 30, 60 and 120 fixed Hz on GoalOnly and over 84.5 simulated seconds at 60 Hz. It did not change the observed 30-frame BT service cadence at 60 Hz. It has not been validated for single-episode 65 s timeout semantics, arbitrary long runs or all physics contacts. If accelerated RL is pursued, replace these boundary assumptions with an explicit integer-step decision/timer contract and verify callback-level collision behavior first; keep that separate from future policy synchronization.

## Scope and provenance

UE 5.8, branch `experiment/reliability-validation`, HEAD `b7b5ea11d757b93635e9a34aa1cb65f26e14eac9`, dirty worktree. Each Run manifest contains Git status, a source snapshot and its SHA-256, command line, hardware, and map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Historical Runs are unchanged. This is a diagnostic prototype, not a validated training clock.

## Time dependency audit

| Subsystem | Clock / scheduling | Relevant source and caveat |
|---|---|---|
| Episode start, timeout, reset and rewards | World seconds / World TimerManager | `DSimSimulationManager.cpp` starts timeout with `SetTimer`; episode duration subtracts paused world seconds. Reward is transition/event based, not wall based. The configured 65 s timeout is simulated seconds. |
| Bot movement, BT and CharacterMovement | Tick delta, world timers | `DSimCharacterAIController.cpp` uses World TimerManager; CharacterMovement and BT scheduling depend on world ticks. No project wide fixed tick override was found in `Config`. BT assets remain binary and require runtime trace for detailed task cadence. |
| Drone autopilot, attack and StateTree | Tick delta, World seconds, World TimerManager | `DSimDronePawn.cpp`, `DSimDroneStateTreeTasks.cpp`, `DSimDroneFlightNavigationComponent.cpp`. Drone telemetry timestamps use world seconds. Actor custom dilation zero is used while Python decision is pending; this does not prove all StateTree timers stop. |
| Physics, gravity and collision | Chaos world stepping | `AddActorWorldOffset(..., true)` uses sweep; CharacterMovement uses tick delta. No explicit project substepping settings were found. One world tick is **not** evidence of exactly one Chaos substep. No C++ projectile class was found; Blueprint assets may contain projectile logic and were not exhaustively inspected. |
| RL decisions and observations | World tick, decision/BT completion | `DSimBotAgentComponent.cpp`; fixed-action accounting counts accepted executed transitions, not requests. Observation timing profiler uses `FPlatformTime`. Decision intervals can change in frame count when world delta changes. |
| Python Bridge | Wall/monotonic time | `DSimPythonPolicyBackend.cpp` uses `FPlatformTime::Seconds()` for response timeout; Python `gym_env.py` uses queue/future wall timeouts. They remain independent from 65 simulated episode seconds. |
| Experiment telemetry and CPU/RAM | Monotonic wall time | `DSimSimulationManager.cpp` samples every ~1 real second. Python launcher uses `time.monotonic()` for process timeout. This is separate from simulated episode duration. |
| Frame pacing | Engine wall time | Historical `t.MaxFPS` cap; `slomo` changes effective world delta. No project `VSync`, fixed-frame-rate or custom timestep override found in text Config. Runtime Blueprint and engine defaults still need explicit inspection. |

Hardcoded assumptions include 65 simulated seconds for episode timeout in the current Blueprint/config, fixed world-timer delays in bot/drone/controller code, Python wall timeouts (120 s in Gym adapter), and 1 s wall CPU sampling. These must retain their clock domains.

## Strategy

Global time dilation changes world delta per rendered frame. Prior `slomo 10` data and Run 6282 below show that this changes tick/physics workload and trajectories. The selected opt-in prototype uses UE's `-UseFixedTimeStep -FPS=60` with `slomo 1`, no `t.MaxFPS` pacing, and an exact scripted-action quota. Engine source `LaunchEngineLoop.cpp` accepts these flags; `UnrealEngine.cpp::UpdateTimeAndHandleMaxTickRate` assigns a fixed logical delta in this branch. Normal RL defaults are untouched. A custom `UEngine::SetCustomTimeStep` implementation would add scheduling complexity and has not been justified yet.

The runner rejects simultaneous time dilation or FPS cap with fixed mode. The manager records min/max observed world delta, mismatch count, world ticks and simulated seconds; mismatch makes the Run incomplete. These are world ticks, **not Chaos substep counts**. The runner's `run_metrics.json` includes process startup, while `run_summary.json::WallSeconds` measures the active experiment. Do not mix the denominators.

Epic references: [Physics Sub-Stepping](https://dev.epicgames.com/documentation/unreal-engine/physics-sub-stepping-in-unreal-engine), [UEngine::SetCustomTimeStep](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/Engine/UEngine/SetCustomTimeStep).

## Short one-arena measurements

Same map, seed base 6100, Medium/reward v2/stable-cover, scripted TowardGoal, exact 8 executed actions. GoalOnly disables the drone; Medium retains it. Source/config details and raw summaries are in each `Saved/Experiments/Run_628x/manifest.json` and `run_summary.json`.

| Run | Scenario / clock | Run wall s | Sim s | World ticks | Actions | Terminal episode 1 | Reward episodes 1/2 |
|---|---|---:|---:|---:|---:|---|---|
| 6281 | GoalOnly, `t.MaxFPS 60`, variable delta | 6.240 | 6.061 | 363 | 8 | GoalReached | 1.0212 / 0.0158 |
| 6280 | GoalOnly, fixed 1/60 s, uncapped | 0.885 | 6.050 | 363 | 8 | GoalReached | 1.0212 / 0.0154 |
| 6282 | GoalOnly, `slomo 2`, `t.MaxFPS 60` | 3.292 | 6.213 | 186 | 8 | GoalReached | 1.0213 / 0.0136 |
| 6284 | Medium, `t.MaxFPS 60`, variable delta | 6.322 | 6.127 | 367 | 8 | BotKilledByDrone | -0.9944 / 0.0309 |
| 6283 | Medium, fixed 1/60 s, uncapped | 0.528 | 6.067 | 364 | 8 | BotKilledByDrone | -0.9928 / 0.0313 |

Run 6280 reports min=max world delta 0.016666668 s, mismatch count 0. Its measured simulated/wall ratio is 6.84; Run 6283 yields 11.48. These are **single short runs**, not reproducible 2x/5x performance claims. Startup overhead was ~39 s for Run 6280 and is excluded from active-Run ratio. CPU samples numbered only one in 6280, so no robust utilization comparison is possible. The fixed-action contract reconciled all 8 actions in every run.

The 2x dilation probe halved the number of world ticks (186 vs 363) for the same action quota. We therefore stopped before a 5x dilation probe or parallel scaling. Fixed-step and reference runs also differ in simulated duration, reward, and in Medium the drone telemetry trajectory. Equal actions and even equal world ticks do not establish equal collision or physics histories. The GoalOnly telemetry cannot establish drone behavior. Physics substep counts and bot-position trajectories were not captured; no physics-equivalence claim is made. Until full trajectory/Chaos trace comparisons pass, accelerated runs should remain diagnostic and must not be mixed with historical training results.

## Tests and next validation gate

UE 5.8 `DSimEditor Win64 Development` build: PASS. Python suite: 50/50 PASS, including fixed-clock CLI and accounting contracts. The five short Runs above completed with exact action quotas and zero reported errors. No new long training or multi-arena run was started.

Before enabling accelerated RL training: instrument per-frame bot/drone positions and Chaos substep counts, compare collisions, StateTree/BT decisions, reward components and reset boundaries at equal simulated times across repeated seeds; validate Python wait/timeout under acceleration; record any clamped/omitted physics steps. Use a one-arena 60 Hz reference with a controlled pacing mechanism if true fixed-delta equivalence is required. `t.MaxFPS` does not pace the UE fixed-timestep branch, so requested 2x and 5x must be measured and controlled separately. Do not multiply movement speed or gravity.

## Future parallel learner interface (design only)

Each arena should publish `{arena_id, episode_id, completed_episodes, executed_transitions, simulation_seconds, policy_version, seed}` at episode/transition boundaries. A future Phase 6B learner can synchronize Q values at a configurable executed-transition or episode interval and increment `policy_version` atomically. Phase 6C can cross the independent axes of clock mode and policy synchronization. This phase implements **no shared Q-table synchronization**; acceleration controls and run manifests remain independent of policy versioning.

## Phase 6A.3 readiness boundary

The opt-in fixed-clock timeout probe exposed a one-step delay only for the first 65 s episode. First-deadline compensation now yields 65.0000 simulated seconds on both paced and uncapped 60 Hz modes (Runs 6455–6458); the default RL timer is unchanged. Fifteen scripted paired runs pass the explicit transition contract, and a five-episode fresh GoalOnly tabular Q pilot plus frozen evaluation matched exactly across modes (Runs 6460–6463). See [accelerated RL readiness](accelerated_rl_readiness.md).

This changes the recommendation only for controlled **single-arena GoalOnly tabular** experiments at 60 Hz. Other scenarios, collision-mediated drone damage, multi-arena synchronization and PPO remain outside validation. The fixed clock remains an independent opt-in axis; no shared-policy synchronization or Phase 6B implementation was added.
