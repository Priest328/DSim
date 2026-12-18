# Synchronized multi-arena Q-Learning (Phase 6B)

**Phase 6B.4 contract:** transition barriers synchronize finalized transitions but can interrupt MoveTo at the next BT decision tick; interval choice therefore changes the environment. For experiments requiring a natural movement boundary, use `--sync-episodes K`. In this mode, the next training episode is not scheduled until the completed-episode barrier publishes the policy; frozen evaluation continues its normal scheduler. `--shared-q-scripted-control` fixes action choice to TowardGoal while retaining real Q updates/barriers for diagnostic isolation. It is not a learning-quality policy. See [measured evidence and limits](hybrid_readiness.md).

Phase 6B.4 Medium two-seed, common-holdout pilots did not establish a quality gain. Their short training/evaluation Runs and unchanged frozen-table hashes are documented in the linked report. The CLI continues to reject shared-Q with fixed-step acceleration. Phase 6C remains blocked.

Phase 6B.3 adds start/next relative goal offsets to new `shared_q_transitions.csv` files, allowing action-effect diagnostics without changing the learner. Eight-action two-arena probes at intervals 1/2/4/8 confirm exact transition accounting but different action durations and trajectories. The interval-eight case only reached a final partial barrier. The fixed-clock/shared-Q combination remains explicitly rejected by the runner. [Current gate and raw evidence](hybrid_readiness.md).

## Scope and implementation

This is an opt-in, Game Thread central learner. The ordinary independent tabular backends and the Phase 6A fixed-step clock are unchanged. `-DSimSharedQLearner` selects one authoritative Q table for 1–4 *physically configured* arenas. Each collector has its own seeded action RNG, episode/step identity, simulation-time progress, accepted-action count, buffered transitions, policy snapshot and version. The observation-v2 state key is a documented quantization of relative goal X/Y in 100 cm bins plus cover availability. Actions remain the existing three bot actions. This representation is not the legacy TwoD tabular representation.

Use exactly one barrier option: `-DSimSyncTransitions=N` (recommended) or `-DSimSyncEpisodes=K`, both per collector. A collector stops accepting decisions when its interval is complete. At a barrier the learner sorts buffered transitions by `(EpisodeId, StepIndex, PairIndex)`, applies each Q update exactly once on the Game Thread, increments the policy version, writes a policy checkpoint, distributes the same Q snapshot to all collectors, then releases the barrier. A finished collector participates in the final partial flush. There is no Q-table averaging and no cross-thread UObject access.

The update is `Q(s,a) += alpha * (r + gamma * max_a' Q(s',a') - Q(s,a))`, omitting the bootstrap at terminal transitions. This is a new opt-in learning backend; the established Q-Learning, SARSA, Double Q-Learning and PPO math are untouched. Exploration uses an independent seeded stream per collector and fixed epsilon (default 0.2); no epsilon decay. Training requires fresh tables, Reward v2, Observation v2 and stable-cover selection. Frozen evaluation loads a checkpoint, uses greedy actions and performs zero updates.

The episode terminal bonus is assigned to the final pending executed transition when possible. Phase 6B.1 retained a completed action at an administrative action-budget boundary until natural termination. Before Phase 6B.2, a terminal event after a *non-quota* transition barrier could leave no pending action: the episode reward was preserved in `RemainingUnattributedReward` but did not update Q. Historical examples remain in Runs 6810, 6860 and 6862. No fabricated transition was inserted. Shared-Q runs defer StateTree automatic start until the manager starts configured participating drones. See `shared_q_learning_validation.md` for evidence and remaining safety gates.

Phase 6B.2 makes the rejected-decision boundary explicit: if a shared-Q barrier rejects a follow-up action, the BT clears the old action, cancels MoveTo and zeroes CharacterMovement velocity. The final accepted-action budget is handled separately, leaving that action pending for a natural terminal event. `shared_q_action_lifecycle.csv` records the six action stages against stable pair/episode/step IDs; run summaries separate accepted actions, finalized transitions and committed Q updates. The independent contract checker now fails a run with a natural terminal reward outside its transition. This changes only the opt-in shared-Q regime. Runs 6860 and 6862 are preserved failed diagnostics; Run 6863 passed the same strict checker with five measured barrier stops. Wider death/crash/timeout and accelerated-clock validation remains necessary before a general Phase 6C claim.

## Artifacts and integrity

Each new Run has the existing `manifest.json`, episode/arena summaries and performance samples, plus `shared_q_transitions.csv`, `shared_q_barriers.csv`, `shared_q_rewards.csv` and versioned `shared_q_policy_vNNNN.json` (including v0000). Checkpoints contain the authoritative Q table/hash, policy version, update count, collector metadata and RNG seeds/state. They can be loaded for **frozen evaluation**. Exact interrupted-training resume is **not implemented**: buffered transitions and the full runtime episode state are not reconstructed. Use fresh RunIds. `shared_q_contract.py` independently verifies completed counts, exact action budgets, unique transition IDs, reward reconciliation, versions and checkpoint hashes.

Runs record Git SHA/dirty state and source snapshot via the existing smoke runner, map/config hashes, seeds, UE build, arena count and timing mode. The test runner refuses existing RunIds. Action-budget mode requires the total to divide evenly among active arenas and counts accepted actions only. It stops each collector at its quota; incomplete current episodes are not counted as complete.

## Reproduction

From the integrated project root:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/synchronized_q_study.py --run-id-base 6600 --seeds 8100,9100 --total-actions 12
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/synchronized_q_study.py --run-id-base <fresh-id> --seeds 8100,9100 --total-actions 12 --execute
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/shared_q_contract.py Saved/Experiments/Run_<id>
uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py'
```

The study runs training sequentially for 1/2/4 arenas and separate 1-arena frozen holdout evaluation (seed base 9900) per model. The same total accepted-transition budget controls training. Episode counts, summed arena simulation seconds and reset work may differ, so equal transitions alone are not pure equal-compute scaling. Multiple arenas share one UWorld and Game Thread; this measures concurrent experience collection, not parallel CPU execution. The tiny pilot cannot establish convergence, sample efficiency or a globally optimal arena count.

## Phase 6C interface

Collector metadata exposes `PairIndex`, `EpisodeId`, `PolicyVersion`, `ExecutedActions` and `SimulationSeconds`; barrier telemetry exposes waiting and update time. The synchronization core does not read or set the fixed-step clock. A later hybrid study can pair the clock mode with the same collector contract after separate multi-arena equivalence validation. No shared-policy accelerated training is enabled here.

## Verification status

UE 5.8 Development build passed (`Saved/Logs/DSim_Phase6B_CommitBuild.log`). Python regression passed 61/61 (`Saved/Logs/DSim_Phase6B_PythonTestsCommit.log`). Post-commit UE Automation passed 14/14 (`Saved/Logs/DSim_Phase6B_AutomationPostCommit.log`). The central-core test covers ordering, versioning, duplicate rejection, reset-buffer persistence, partial flush, episode barrier, snapshot restoration and independent RNG. Short diagnostic Runs 6502–6508 preceded commit `07b4423` and remain dirty-source evidence only.

## Clean-source pilot (commit `07b4423`)

Raw data: `Saved/Experiments/Run_6600`–`Run_6712`; independently validated 12-run index: `Saved/ReliabilityValidation/SynchronizedQ/study_6600.csv`. Training used two independent seed bases, 8100 and 9100, 12 accepted actions total for each of 1/2/4 arenas, 60 FPS pacing and TimeScale 1. Each trained policy was evaluated separately on one arena, three GoalOnly episodes from holdout seed base 9900, with zero Q updates. The training condition uses `-DSimDifficulty=Medium` with the GoalOnly control enabled; it is **not** a Medium drone-threat result.

Source revision: `07b4423c3068b3f68c1fffac94988a8f5c326f14`, clean during the pilot; map `Content/Maps/L_TestMap.umap` SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Each Run manifest records the engine/build, seed and CLI parameters. The documentation commit is later than the source used for those runs.

| Seed | Arenas | Training episodes | Accepted actions / Q updates | Active wall s | Sum arena sim s | Goal / timeout | Holdout goal / episodes | Unattributed terminal reward |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8100 | 1 | 3 | 12 / 12 | 10.227 | 8.044 | 3 / 0 | 3 / 3 | 1.0 |
| 8100 | 2 | 4 | 12 / 12 | 6.680 | 10.749 | 4 / 0 | 3 / 3 | 2.0 |
| 8100 | 4 | 4 | 12 / 12 | 3.409 | 11.875 | 4 / 0 | 3 / 3 | 4.0 |
| 9100 | 1 | 3 | 12 / 12 | 16.447 | 14.257 | 3 / 0 | 3 / 3 | 1.0 |
| 9100 | 2 | 3 | 12 / 12 | 6.624 | 11.678 | 3 / 0 | 3 / 3 | 2.0 |
| 9100 | 4 | 4 | 12 / 12 | 65.209 | 135.687 | 2 / 2 | 3 / 3 | 1.6 |

The contract checker found 12/12 complete Runs, exact 12 training actions and 12 updates per training Run, consistent checkpoint versions/hashes, and frozen evaluation with zero updates. All holdout Runs reached the goal in this easy control; with only three episodes each this cannot establish learning or sample-efficiency advantage over an untrained policy. Barrier update time was sub-millisecond in these small runs; startup and episode trajectory length dominate observed time. End-to-end wall time, process CPU, RAM and per-run wait time are in the raw index and summaries. The 9100 four-arena run demonstrates that equal accepted-action budgets do not hold physics/simulation work constant: two long timeouts produced 135.687 summed arena simulated seconds. Therefore no speedup, parallel efficiency or optimal arena count is claimed from this pilot.

The current map emits `LogStateTree: Error: Failed to select initial state` for some drone Blueprints, including GoalOnly runs before those drones are disabled. The run summaries show `ErrorCount=0` for DSim performance errors; that value does not cover these engine log messages. Full drone-threat evaluation requires resolving and retesting this state initialization separately.

An ordinary independent-backend regression smoke (`Run_6800`, 1 arena, 2/2 completed episodes, 22 actions, `ErrorCount=0`) passed without the shared-Q flag. The new core has not been validated for accelerated multi-arena execution, exact training resume, long-horizon learning, or full Medium holdout evaluation. Terminal-reward attribution across a barrier must be resolved before claiming a correct shared-policy learning comparison. This phase establishes the central-policy/barrier contract and a reproducible short pilot, not adaptive-learning superiority.
