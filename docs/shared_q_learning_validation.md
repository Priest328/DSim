# Shared Q-learning validation (Phase 6B.1)

## Phase 6B.4 action-boundary decision

The transition-based barrier remains behavior-changing: fixed TowardGoal Runs 7401/7402/7404/7408 (48 actions each; 24/12/6/3 complete barriers) produced different action durations, movement progress and 10/10/12/12 completed episodes. The safe opt-in alternative is episode-boundary synchronization. The manager now schedules the next training episode only after policy publication; Run 7302 had zero repeated boundary stops versus ten in pre-fix Run 7301. Frozen evaluation scheduling was separately restored and Run 7503 completed 3/3 without Q updates. See [hybrid readiness](hybrid_readiness.md) for raw paths, the incomplete Run 7500 diagnostic, and remaining gates.

Two-seed Medium pilots (24 training transitions per Run) and common three-episode frozen evaluations completed for 1/2/4 arenas. Five trained evaluations were 0/3 GoalReached; one was 1/3. The untrained baseline was 0/3. All completed training and evaluation Run contracts passed, but this sample cannot establish quality improvement or a scaling rank. UE 5.8 build: `Saved/Logs/Phase6B4_BuildEvalFix.log` (PASS); final UE Automation: `Saved/Logs/Phase6B4_AutomationFinal.log` (14/14 DSim PASS); Python: `Saved/Logs/Phase6B4_PythonTestsFinal.log` (63/63 PASS). A post-fix DroneCrashed and current-source Timeout runtime case are still missing.

## Phase 6B.3 update

The short interval study (Runs 7100/7102/7104/7108) passed exact accepted/finalized/committed accounting but showed that barrier spacing changes action duration, movement progress and reward. Current-source active-drone Medium Runs 7201/7202/7204 passed the strict contract at 1/2/4 arenas with no StateTree errors; Run 7201 observed BotKilledByDrone. Runtime coverage of post-fix DroneCrashed and ExternalPolicyError, meaningful Medium frozen-policy learning controls, and hybrid fixed-step equivalence remain open. See [hybrid readiness](hybrid_readiness.md) for measurements and the **NOT READY** decision. This update does not supersede the Phase 6B.2 historical evidence below.

## Phase 6B.2 readiness decision

| Gate | Decision | Evidence / limit |
| --- | --- | --- |
| Shared learner Bellman math and exact-once accounting | PASS in toy MDP and short paced runs | UE automation terminal-barrier test; 12/12 strict study contracts. Not a proof for every environment event ordering. |
| Multi-arena behavior at TimeScale 1 | PASS for short 1/2/4 GoalOnly probes | Two seed bases, exact 12 accepted actions per training Run; episode-based 2-arena Run 7030; StateTree startup errors 0. |
| Accelerated multi-arena equivalence | NOT VALIDATED | No shared-Q fixed-step uncapped run in this phase. |
| Medium RL quality and all terminal modes | NOT VALIDATED | One active-drone death smoke passed; no broad holdout, crash case or independent learning-quality evidence. |
| Phase 6C hybrid readiness | **NOT READY** | Multi-arena clock equivalence and broader terminal-mode validation remain. |

The **current** Phase 6B.2 source stops the AI route and CharacterMovement velocity at a rejected barrier decision, while a final action-budget boundary retains the pending action. This implements the chosen action-effect interval: an executed action spans acceptance until the next successful decision boundary or natural episode termination. Any event after a genuinely completed action and stopped movement is an episode-level event, not retroactively attached to an arbitrary action. The strict contract treats a natural terminal reward outside a learned transition as a failure, pending a case-specific review. The previous Phase 6B.1 decision below is retained as historical context.

## Phase 6B.2 transition-finalization investigation

Run 6810 was reproduced from its raw action IDs and UE log before editing code: pair 1, episode 1, action steps 0–3 were finalized with nonterminal rewards; the final step was committed in barrier 2 before `GoalReached` delivered +1.0 at a later world tick. The Behavior Tree service calls `CompleteTransition()` then `RequestAction()` in one tick. When the request is rejected at a barrier, the old Blackboard action and movement could continue. A first stop attempt failed in Run 6860: the new lifecycle trace showed step 3 committed, then GoalReached and +1.0 outside Q. Run 6862 with an interval of one exposed two distinct rejection causes: a barrier wait and an administrative final-action quota were conflated, allowing residual movement despite `StopMovement()`.

The opt-in shared-Q path now distinguishes these causes. At a *barrier* rejection it clears the Blackboard action, cancels AI MoveTo and zeroes CharacterMovement velocity, defining the decision boundary at that BT service tick. At a *final action-budget* rejection it leaves the last action pending so a natural terminal outcome can still attach. The independent contract checker rejects any natural terminal reward left outside a learned transition; Runs 6860 and 6862 are preserved failed diagnostics. Run 6863, the same seed with transition interval one, passed: 12 accepted/finalized/committed, zero unattributed reward, five logged movement stops, zero StateTree errors. This correction intentionally changes only the opt-in shared-Q action-effect boundary; it is not evidence that arbitrary late asynchronous damage is impossible. A broader terminal-mode test remains required before full readiness.

New `shared_q_action_lifecycle.csv` logs `ActionRequested`, `ActionAccepted`, `ActionExecuting`, `AwaitingOutcome`, `Finalized` and `Committed` against `(PairIndex, EpisodeId, StepIndex)`. The run summary and policy checkpoint separately record accepted, finalized and committed counts per collector. `shared_q_contract.py` verifies stage order, exact-once finalization/commit and Q hash, and fails if a natural terminal reward remains unattributed. The agent's `FinishEpisode()` suppresses duplicate terminal handling; the core rejects duplicate transition IDs. Manual aborts are logged as `Aborted` and cannot become natural successes.

### Controlled GoalOnly study and Medium smoke

`Saved/ReliabilityValidation/SynchronizedQ/study_6900.csv` indexes six separate training Runs (6900–6902, 6910–6912) and six separate frozen evaluations (7000–7002, 7010–7012). Training used seed bases 8100 and 9100, 12 accepted actions per Run, 1/2/4 arenas, a transition barrier of two per arena, TimeScale 1 and 60 FPS pacing. Each trained table was evaluated for three GoalOnly episodes on one arena with holdout seed base 9900; evaluation made zero Q updates. All 12 Runs passed `shared_q_contract.py`; training accepted/finalized/committed counts were 12/12/12, checkpoint hashes matched and `UnattributedRewardTotal=0` throughout. No StateTree initialization errors appeared in their logs. These runs used the source snapshot recorded in each manifest; source edits were in progress before the final code commit, so the manifest dirty status must be retained for provenance.

Final code revision after the source/test commits: `c69fd6f4283458f4d380ca22d6ca345ba189ee55`. The last source change centralized the already-used terminal constants and strengthened the independent checkpoint checker; it did not alter their numeric values. The map SHA-256 remains `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Build log: `Saved/Logs/DSim_Phase6B2_BuildTerminalTests.log`; automation: `Saved/Logs/DSim_Phase6B2_AutomationFinal.log` (15/15); Python: `Saved/Logs/DSim_Phase6B2_PythonTestsFinal.log` (62/62). Historical failed and successful Runs were not rewritten.

After the documentation commit, a clean-worktree final-source Run 7040 (`dfbc5b1d3c175223586e9ba0e4681662ef4367de`) repeated the two-arena barrier-every-transition case: complete, 12 accepted/finalized/committed, policy version 6, zero unattributed reward, zero StateTree errors and strict contract PASS. The manifest has empty `git_status`. It is a correctness probe, not a new quality or throughput result.

| Training seed | Arenas | Train Run | Train goals / timeouts | Active wall s | Frozen eval Run | Eval goals / 3 | Eval actions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8100 | 1 | 6900 | 3 / 0 | 10.215 | 7000 | 3 | 13 |
| 8100 | 2 | 6901 | 3 / 0 | 6.744 | 7001 | 3 | 13 |
| 8100 | 4 | 6902 | 4 / 0 | 5.227 | 7002 | 3 | 14 |
| 9100 | 1 | 6910 | 2 / 0 | 10.293 | 7010 | 3 | 13 |
| 9100 | 2 | 6911 | 3 / 0 | 7.758 | 7011 | 3 | 29 |
| 9100 | 4 | 6912 | 2 / 2 | 65.204 | 7012 | 3 | 13 |

An **untrained** frozen v0000 checkpoint from Run 6900 was evaluated on the *same* three holdout seeds in Run 7020: **3/3 goals, 13 actions**. Thus 3/3 trained-policy results do not demonstrate improvement. The 9100 four-arena training Run required 65.204 active wall seconds because two episodes timed out; equal action counts did not equalize simulated workload. No learning convergence, sample-efficiency advantage, parallel CPU execution or scaling speedup is claimed.

Episode-based barrier Run 7030 passed with 33 accepted/finalized/committed transitions, four completed episodes, policy version 2 and zero unattributed reward. Active-drone Medium Run 7031 passed with one `BotKilledByDrone` and its −1.0 terminal penalty assigned to the final transition; Run 7032 reached the goal and assigned +1.0 once. Both had zero StateTree initialization errors. The crash reward is unit-tested but a post-fix runtime `DroneCrashed` case was not observed. Historical failed diagnostics 6860/6862 are preserved; their strict contract failures prove the checker detects the earlier bug.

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
