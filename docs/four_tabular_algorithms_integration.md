# Four tabular methods on Tactical Medium V2: integration gate

Status: **blocked before runtime qualification**. Source baseline: `f91228f2d3c89f8ec61bdedad8bf092df3f12a09`, branch `experiment/reliability-validation`. This report records a verified source-level integration gap. No tactical training or evaluation was run, and no existing map, scenario, reward, attack, learner or experiment artifact was altered.

## Common contract

The intended primary state is the existing shared-Q v1 encoding of the **actual Observation v2** at action start and outcome, implemented by [`FDSimSynchronizedQCore::StateFromObservation`](../Source/DSim/AI/Training/DSimSynchronizedQCore.cpp). It quantizes the relative goal X/Y coordinates at 100 cm and includes cover availability. The frozen scenario and map hashes, actions, clock, paired seeds and stop rules are in [`four_tabular_tactical_v1.json`](../Python/DSimBridge/configs/four_tabular_tactical_v1.json). State v2 would be a separate representation experiment. The encoding must be recorded with a source hash in every future run; the current source revision alone does not qualify an adapter.

| Requirement | Source finding | Status |
|---|---|---|
| Same state semantics | The four legacy components call their own actor-position progress/lane discretizers; `TwoDThreatAware` still takes that 2D branch. Their base `RequestTrainingAction()` receives no observation. Shared-Q encodes `FDSimObservation` in the manager. | **FAIL**: no common opt-in observation adapter. |
| Frozen tactical scenario | `DSimHybridTacticalMediumPilot` guard in [`DSimSimulationManager.cpp`](../Source/DSim/AI/Training/DSimSimulationManager.cpp) requires `bSharedQLearner`, and [`cpp_smoke.py`](../Python/DSimBridge/cpp_smoke.py) requires `--shared-q`. | **FAIL**: historical algorithms are rejected on the exact frozen profile. |
| Episodic mathematical rule | [`DSimReinforcementLearningComp.cpp`](../Source/DSim/AI/ML/DSimReinforcementLearningComp.cpp) applies complete-episode discounted returns and clamps Q to [-1,1]. Replay episodes are retained, but this update does not sample the replay buffer. | Implemented historically; tactical observation/outcome contract untested. Clipping is an explicit algorithm difference. |
| TD rule | [`DSimTDQLearningAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimTDQLearningAlgorithmComponent.cpp) uses max-next-Q and zero terminal bootstrap. | Implemented historically; tactical observation/outcome contract untested. |
| SARSA rule | [`DSimSarsaAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimSarsaAlgorithmComponent.cpp) chooses the behavior next action before updating. | Implemented historically; adapter must preserve the *actual* selected `a′`, including policy/version order. |
| Double Q rule | [`DSimDoubleQLearningAlgorithmComponent.cpp`](../Source/DSim/AI/ML/DSimDoubleQLearningAlgorithmComponent.cpp) randomly picks a table, selects argmax from it and evaluates with the other; action policy reads both. | Implemented historically; adapter and checkpoint must preserve both tables and RNG state. |
| Natural terminal attribution | [`DSimBotAgentComponent.cpp`](../Source/DSim/AI/Training/DSimBotAgentComponent.cpp) finalizes step results and calls `EndEpisode` for terminal reward. Shared-Q has separate exact-accounting checks. | **Unverified for the four legacy learners on tactical runtime.** |
| Checkpoint and frozen policy | Base component supports full episode-boundary checkpoint and legacy table save/load; evaluation-only disables learning. | Existing generic support; must verify dual-table/replay/RNG and zero updates on this profile. |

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
| TD Q | Present | Blocked by state/route/outcome qualification | Not authorized | Not ready |
| SARSA | Present | Blocked by state/route/next-action qualification | Not authorized | Not ready |
| Double Q | Present | Blocked by state/route/dual-table qualification | Not authorized | Not ready |

Shared-Q v1/v2 results remain valid for their own protocol; they cannot substitute for these four methods. No UE build or Automation claim is made for new integration code because no integration code was added. The existing math tests in [`DSimLearningUpdateTests.cpp`](../Source/DSim/AI/Training/Tests/DSimLearningUpdateTests.cpp) do not close this runtime gate.
