# Four tabular methods on Tactical Medium V2: integration gate

Status: **TD V1 opt-in adapter implemented and short runtime contract passed; SARSA, Double Q and Episodic remain blocked.** Design baseline: `e21ce6a`; branch `experiment/reliability-validation`. The existing map, tactical scenario, rewards, AttackDive V2 and historical experiment artifacts were not altered.

## Common contract

The intended primary state is the existing shared-Q v1 encoding of the **actual Observation v2** at action start and outcome, implemented by [`FDSimSynchronizedQCore::StateFromObservation`](../Source/DSim/AI/Training/DSimSynchronizedQCore.cpp). It quantizes the relative goal X/Y coordinates at 100 cm and includes cover availability. The frozen scenario and map hashes, actions, clock, paired seeds and stop rules are in [`four_tabular_tactical_v1.json`](../Python/DSimBridge/configs/four_tabular_tactical_v1.json). State v2 would be a separate representation experiment. The encoding must be recorded with a source hash in every future run; the current source revision alone does not qualify an adapter.

| Requirement | Source finding | Status |
|---|---|---|
| Same state semantics | Legacy components still use actor-position grids by default. The opt-in TD path uses the recorded action-start/outcome Observation v2 with `StateFromObservation(..., 1)` and stores encoding version 1 in its JSON table. | **PASS for TD V1 only**; no SARSA/Double/Episodic adapter. |
| Frozen tactical scenario | `DSimHybridTacticalMediumPilot` still guards shared-Q. A separate `-DSimTacticalTabularTDV1` guard allows only Pair 0 TD, fixed paced 60 Hz and the required tactical controls. | **PASS for short TD V1 runtime**; other legacy learners remain rejected. |
| Episodic mathematical rule | [`DSimReinforcementLearningComp.cpp`](../Source/DSim/AI/ML/DSimReinforcementLearningComp.cpp) applies complete-episode discounted returns and clamps Q to [-1,1]. Replay episodes are retained, but this update does not sample the replay buffer. | Opt-in tactical adapter implemented; short real-runtime and mathematical contracts passed. Clipping is an explicit algorithm difference. |
| TD rule | [`DSimTDQLearningAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimTDQLearningAlgorithmComponent.cpp) uses max-next-Q and zero terminal bootstrap. | Opt-in tactical adapter implemented; short real-runtime and mathematical contracts passed. |
| SARSA rule | [`DSimSarsaAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimSarsaAlgorithmComponent.cpp) chooses the behavior next action before updating. | Implemented historically; adapter must preserve the *actual* selected `a′`, including policy/version order. |
| Double Q rule | [`DSimDoubleQLearningAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimDoubleQLearningAlgorithmComponent.cpp) randomly picks a table, selects argmax from it and evaluates with the other; action policy reads both. | Implemented historically; adapter and checkpoint must preserve both tables and RNG state. |
| Natural terminal attribution | TD backend retains the final executed transition until the next decision or natural `OnEpisodeCompleted`, then adds its unassigned terminal reward exactly once. Run summary enforces accepted/finalized/update counts. | **TD observed GoalReached and BotKilledByDrone**; Timeout and DroneCrashed remain runtime untested. |
| Checkpoint and frozen policy | TD V1 saves `initial_table_ep_000.json` as an initialized model snapshot and natural episode `checkpoint_ep_NNN.json` through the existing full checkpoint. Evaluation rejects an unversioned/legacy table. | TD short load/frozen zero-update check passed; other learners untested. Episode-0 table is not a full-process resume checkpoint. |

## Implemented TD V1 path and evidence

[`DSimPolicyBackend.cpp`](../Source/DSim/AI/Training/DSimPolicyBackend.cpp) binds selected Observation v2, action and stable step ID to the executed result. [`DSimTDQLearningAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimTDQLearningAlgorithmComponent.cpp) reuses the historical `ApplyTDUpdate` rule with state keys from the shared encoder. Legacy behavior is unchanged without the flag. [`DSimSimulationManager.cpp`](../Source/DSim/AI/Training/DSimSimulationManager.cpp) narrows activation and persists `TacticalTDV1Updates`; a complete training run requires updates equal to executed actions. [`cpp_smoke.py`](../Python/DSimBridge/cpp_smoke.py) exposes the guarded CLI. [`validate_tactical_tabular_td_v1.py`](../Python/DSimBridge/validate_tactical_tabular_td_v1.py) checks raw transition IDs/rewards, update count, replay equality, checkpoint encoding and frozen model SHA.

The focused C++ toy transition test compares terminal TD Q with `FDSimSynchronizedQCore` at `1e-7` tolerance. UE Development build PASS; DSim Automation **19/19 PASS** (including `TacticalTDV1`) in `Saved/Logs/FourTabularTD_FinalAutomation.log`; Python regression **98/98 PASS** under Python 3.12 with `requirements.txt`. Runtime evidence: failed guard diagnostic `Run_10300`; successful exploratory `Run_10301`–`10309`; final source short smoke `Run_10311` (30 actions/30 TD updates, episode 0 table and episode 1 full checkpoint), `Run_10312` (30/30 under stronger identity checks). `Run_10307/10308` have identical raw step/transition traces and Q values after two episodes; `Run_10309` frozen evaluation has zero updates and identical source-table SHA before/after. The independent contract passed for `10307/10308/10309` and `10311/10312`. Raw files and dirty-source snapshots remain under `Saved/Experiments/Run_<id>`; these are diagnostics, **not** predeclared pilot evidence.

The runtime has not yet exercised natural Timeout or DroneCrashed through the TD adapter. These and a longer natural-episode checkpoint test are required before labeling TD fully qualified for a 30-episode comparison. The development episodes observed here do not establish learning quality.

## Minimal implementation path

1. Add a **versioned opt-in** observation-driven training interface at the policy backend/algorithm boundary. Feed each executed action's `StartObservation` and finalized `Observation`/reward/terminal once, using stable step IDs. Do not infer the next state from a later actor transform or commit at an administrative action limit. Keep the legacy `RequestTrainingAction()` path untouched when the new flag is absent.
2. Share only the state encoder and action IDs. Keep the four update rules distinct. For SARSA, select and retain the actual next behavior action before updating. For Episodic, retain the complete episode then propagate discounted returns. For Double Q, maintain and serialize both tables and seeded table-choice state. Version any common exploration or clipping normalization explicitly; the present Episodic clamp cannot be silently removed.
3. Add a narrowly guarded Pair 0 `TacticalMediumV2_LateralHornbeam` path for each method, with the exact geometry, fixed-clock and AttackDive V2 checks already used by shared-Q. Reject all other unvalidated combinations. Do not change the frozen scenario or historical flags.
4. Verify mathematical toy trajectories, then real UE GoalReached, bot death, drone crash and timeout contracts. Require accepted/finalized/update counts, no unmatched natural terminal reward, checkpoint reload, frozen zero-update replay, and same-seed paced reproduction. Physical terminal probes may be separate from the study route.
5. Only after all four pass, commit the versioned pilot configuration and allocate fresh RunIds. Run the predeclared 12-run, 10-natural-episode matrix sequentially; stop on the first confirmed integrity failure. Report actual transitions as well as episodes. Do not treat the five development evaluation episodes as independent training replicates.

## Readiness

| Method | Historical mathematical implementation | Exact Tactical Medium V2 integration | 10-episode pilot | 30/300-episode comparison |
|---|---|---|---|---|
| Episodic return | Present | Blocked by state/route/outcome qualification | Not authorized | Not ready |
| TD Q | Present | Opt-in adapter works in short UE runs; Timeout and DroneCrashed remain unverified | Not authorized for four-method pilot | Not yet ready |
| SARSA | Present | Blocked by state/route/next-action qualification | Not authorized | Not ready |
| Double Q | Present | Blocked by state/route/dual-table qualification | Not authorized | Not ready |

Shared-Q v1/v2 results remain valid for their own protocol; they cannot substitute for these four methods. The added TD math test and short UE runs establish a narrow implemented path. They do not close the four-method runtime gate.
