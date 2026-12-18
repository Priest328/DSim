# Shared Q-learning validation (Phase 6B.1)

## Phase 6B.2 transition-finalization investigation

Run 6810 was reproduced from its raw action IDs and UE log before editing code: pair 1, episode 1, action steps 0–3 were finalized with nonterminal rewards; the final step was committed in barrier 2 before `GoalReached` delivered +1.0 at a later world tick. The Behavior Tree service calls `CompleteTransition()` then `RequestAction()` in one tick. When the request is rejected at a barrier, the old Blackboard action and movement could continue. A first stop attempt failed in Run 6860: the new lifecycle trace showed step 3 committed, then GoalReached and +1.0 outside Q. Run 6862 with an interval of one exposed two distinct rejection causes: a barrier wait and an administrative final-action quota were conflated, allowing residual movement despite `StopMovement()`.

The opt-in shared-Q path now distinguishes these causes. At a *barrier* rejection it clears the Blackboard action, cancels AI MoveTo and zeroes CharacterMovement velocity, defining the decision boundary at that BT service tick. At a *final action-budget* rejection it leaves the last action pending so a natural terminal outcome can still attach. The independent contract checker rejects any natural terminal reward left outside a learned transition; Runs 6860 and 6862 are preserved failed diagnostics. Run 6863, the same seed with transition interval one, passed: 12 accepted/finalized/committed, zero unattributed reward, five logged movement stops, zero StateTree errors. This correction intentionally changes only the opt-in shared-Q action-effect boundary; it is not evidence that arbitrary late asynchronous damage is impossible. A broader terminal-mode test remains required before full readiness.

New `shared_q_action_lifecycle.csv` logs `ActionRequested`, `ActionAccepted`, `ActionExecuting`, `AwaitingOutcome`, `Finalized` and `Committed` against `(PairIndex, EpisodeId, StepIndex)`. The run summary and policy checkpoint separately record accepted, finalized and committed counts per collector. `shared_q_contract.py` verifies stage order, exact-once finalization/commit and Q hash, and fails if a natural terminal reward remains unattributed. The agent's `FinishEpisode()` suppresses duplicate terminal handling; the core rejects duplicate transition IDs. Manual aborts are logged as `Aborted` and cannot become natural successes.

## Decision

**Not ready for Phase 6C or full Medium training.** The opt-in learner passes its central-table and short GoalOnly contracts, but a natural terminal event can occur after the Behavior Tree service has completed and flushed the last action at a transition barrier. The episode reward is then preserved as a separately reported event, while that Q transition cannot be retroactively changed without altering the policy that may already have been distributed. This needs an explicit action/terminal boundary contract before learning-quality claims. Full drone-threat evaluation is also pending.

## Root-cause and code audit

`BTService_SelectPPOAction` calls `CompleteTransition()` and then `RequestAction()` in one service tick. The synchronized backend had held the completed action until that next request; it flushed the pending transition **before** knowing whether the requested next action could be accepted. A quota or barrier could block that request, leaving no pending action when `GoalReached` or `Timeout` arrived later. Run 6601 recorded 2.0 terminal reward outside transitions. The new quota check retains that last transition until natural episode completion, and manual/bridge aborts are explicitly excluded from learning. This reduces loss without fabricating an action. Run 6810 still had 1.0 post-action terminal reward when a non-quota transition barrier preceded GoalReached. That is a confirmed unresolved boundary case.

The manager finalizes an episode on the Game Thread, calls the agent backend before collector completion, then tests the barrier; this prevents a concurrent UE thread race. The remaining ordering issue is **semantic**, between BT action completion, later movement/terminal event and barrier commit. When a terminal event has an active pending transition, its `UnassignedReward` is added once to that transition. When no pending transition exists, it stays in the episode total and `shared_q_rewards.csv` / `UnattributedRewardTotal`; it is not silently discarded or attached to a synthetic action. `StoppedManually` and `ExternalPolicyError` are aborts, never natural success. Incomplete/aborted Runs must not be used as complete learning data.

The Q updater uses `Q(s,a) <- Q(s,a) + alpha [r + gamma max Q(s',.) - Q(s,a)]`, with zero bootstrap on terminal actions. The toy two-arena automation test verifies a known terminal-boundary update (0.5 and 1.0 from rewards 1 and 2 at alpha 0.5), exactly two updates and no second barrier. Actions map to C++ enum values 1/2/3. Greedy ties choose TowardGoal; epsilon-greedy uses a separate seeded `FRandomStream` per pair. Initial Q is zero. Policy snapshots are copied at the completed barrier; updates are sorted by `(EpisodeId, StepIndex, PairIndex)`, independent of callback order. Partial final buffers are flushed. Frozen checkpoint evaluation uses epsilon zero and records zero Q updates. The new state key quantizes relative goal X/Y from Observation v2 to 100 cm bins and a cover-availability bit; it omits drone position and is **not comparable** to the legacy TwoD state table. Full tactical learning would need a representation adequacy study.

## StateTree initialization

UE 5.8 `UStateTreeComponent` defaults `bStartLogicAutomatically=true` and calls `StartLogic()` in its own `BeginPlay`. The previous map logs showed `BP_DronePawn_C_2` through `_5` failing initial state selection before the manager had assigned scenario targets. In shared-Q runs only, `ADSimDronePawn::PreInitializeComponents()` now disables this automatic start. The manager still starts configured participating drones at the normal episode point. This is a confirmed startup-order cause for those messages; no StateTree asset was changed. Runs 6810–6812 showed zero `LogStateTree: Error`; GoalOnly has no active drone pursuit, so a separate Medium drone-threat smoke is still required.

## Verification

Source fix commit: `d865c30354037dd875f6a3bfc048100049809618`. Map SHA-256: `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. UE 5.8 Development build PASS (`Saved/Logs/DSim_Phase6B1_BuildFinal.log`); Automation 15/15 PASS (`Saved/Logs/DSim_Phase6B1_Automation.log`); Python 61/61 PASS (`Saved/Logs/DSim_Phase6B1_PythonTests.log`); `git diff --check` PASS before source commit.

| Run | Source status | Mode | Arenas | Episodes | Accepted actions / Q updates | Unattributed reward | StateTree errors | Contract |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 6810 | dirty pre-commit | transitions/2 | 2 | 4 | 12 / 12 | 1.0 | 0 | PASS, attribution gap |
| 6811 | dirty pre-commit | transitions/2 | 4 | 4 | 12 / 12 | 0.0 | 0 | PASS |
| 6812 | dirty pre-commit | episodes/1 | 2 | 4 | 32 / 32 | 0.0 | 0 | PASS |
| 6820 | clean `d865c30` | transitions/2 | 2 | 4 | 12 / 12 | 0.0 | 0 | PASS |
| 6821 | clean `d865c30` | transitions/2 | 4 | 4 | 12 / 12 | 0.0 | 0 | PASS |
| 6822 | clean `d865c30` | transitions/2 | 1 | 3 | 12 / 12 | 0.0 | 0 | PASS |
| 6830 | clean `d865c30` | transitions/2 | 1 | 2 | 12 / 12 | 0.0 | 0 | PASS |
| 6831 | `d865c30`, docs dirty | transitions/2 | 2 | 3 | 12 / 12 | 0.0 | 0 | PASS |
| 6832 | `d865c30`, docs dirty | transitions/2 | 4 | 4 | 12 / 12 | 0.0 | 0 | PASS |

The independent `shared_q_contract.py` validated exact budgets, unique IDs, hashes, per-pair versions and reward reconciliation on these runs. The second seed's four-arena run completed only 2 goals and 2 timeouts in 65.192 active wall seconds, versus 2 goals in 9.736 seconds with one arena and 3 goals in 6.629 seconds with two arenas; the summed simulated work and terminal mix differ, so no throughput speedup is inferred. Runs 6831/6832 started after documentation edits and their manifests truthfully record a dirty worktree; executable/source SHA remained `d865c30` and the run snapshots preserve that state. These are tiny correctness probes, not repeated learning-quality or scaling experiments. Historical Runs 6500–6712 remain unchanged. The source change is opt-in; ordinary RL and the Phase 6A clock are unaffected by the new logic.

A separate clean-code Medium smoke, Run 6840 (one arena, 4 accepted actions/4 Q updates, one `DroneCrashed`, complete), exercised an active drone. Its log contains **zero StateTree initialization errors**. Three `LogTemp: Error` lines are emitted by UE's `UnifiedErrorTest` startup diagnostic rather than the drone; they are retained in the raw log and are not represented by DSim's `ErrorCount=0`. This is one episode and does not validate multi-arena Medium learning or all drone terminal modes.

## Next safety gates

1. Define whether movement after BT `CompleteTransition()` still belongs to the last action, then delay transition finalization or redesign the decision boundary accordingly. Prove zero attributable terminal reward loss for goal, death, crash and timeout at both barrier types. Do not repair by adding a fictitious action or replaying an already distributed policy without an explicit algorithm definition.
2. Run a real Medium drone-threat smoke with the corrected StateTree start and verify attack/terminal telemetry and zero engine errors.
3. Only then run untrained, single-arena and 2/4-arena learning baselines on multiple training seeds, with frozen holdout evaluation and equivalent accepted-transition budgets. Report learning quality separately from wall-clock throughput. Several arenas in one UWorld still share the Game Thread.
4. Validate multi-arena fixed-step equivalence before combining the clock with shared learning in Phase 6C. No hybrid experiment was run here.

Reproduce a clean short probe from the integrated project root with a **fresh** RunId:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/cpp_smoke.py --run-id 6900 --pair-limit 2 --benchmark-arenas 2 --all-pairs-rl --episodes 1 --time-scale 1 --max-fps 60 --difficulty Medium --difficulty-pairs 0,1 --goal-only --scenario-seed 8100 --reward-version 2 --observation-version 2 --stable-cover --seeded-training-rng --parallel-seed-interleave --exact-episode-limit --shared-q --sync-transitions 2 --timeout 180 --shared-q-total-actions 12
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/shared_q_contract.py Saved/Experiments/Run_6900
```
