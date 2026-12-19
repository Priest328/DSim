# Tactical Goal V2 — qualification and bounded learning pilot

## Decision

**Navigation contract: PASS for the tested Hornbeam route. Learning qualification: FAIL.** This is a useful diagnostic scene, but it does not yet support a defensible claim of adaptive tactical learning. The initial frozen shared-Q v1 policy reached the goal in 3/3 development evaluation episodes; a 60-transition training pilot reduced success to 1/3 on the same episode seeds. In the sampled autonomous runs, the drone attempted attacks but produced no confirmed hit. No long training, threat-aware v2 pilot or final holdout evaluation was started.

## Provenance and frozen diagnostic configuration

Branch `experiment/reliability-validation`, initial clean HEAD `14898c917a595d95dc8d447c774a2b9f6a094c13`; implementation commit `446020011108533aee83d2234eb63bdaabe7db51`. UE 5.8 Development Editor. `/Game/Maps/L_TestMap` SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Versioned configuration: `Python/DSimBridge/configs/tactical_goal_v2_diagnostic.json`, SHA-256 `118BC635BB78261A69DAC2AF4801E88AAE8DB5D35794D224852698A14D2F808E`. The config is explicitly `diagnostic_only_not_learning_qualified`; it is not a frozen final training profile.

The diagnostic uses one real arena, `BP_Cover_C_0`, bot offset X −400 cm and drone X −700 cm from the trunk, final goal X +3000 cm, bot max walk speed 200 cm/s, physical drone collision, local drone avoidance, Reward v2, Observation v2, stable cover and `slomo 1`. The ordinary simulated timeout is 65 seconds. `CoverThenGoal` selects 12 cover actions followed by goal actions. No map, asset, RL formula, reward, default clock or legacy route was changed. Scenario seed controls the policy RNG but this diagnostic keeps the physical bot/drone/goal start fixed; separate seed values are **not independent map layouts**. The attempted 100 cm drone jitter Runs 8292–8295 failed spawn-overlap validation and were retained as failed diagnostics; jitter was removed from the profile.

Runs 8290–8314 were generated while the implementation worktree was dirty. Each manifest includes its actual source snapshot, per-file hashes, patch and UE DLL hash; the `GitSHA` names the base HEAD, not the complete runtime source. They must not be relabeled as clean-commit trials. New results should use clean commit `4460200` or later and retain the same map/config hashes. Historical and intermediate-threat Runs remain separate.

## Navigation correction and runtime contract

The legacy `TowardGoal` BT task creates a straight 200 cm local waypoint. The Phase 7A.6 exposed route proved this waypoint could lie inside the Hornbeam even when the final goal had a complete NavMesh path. Opt-in `DSimReachableLocalGoalV2` follows the complete NavMesh path to select a local waypoint, projects it onto NavMesh, rejects a point overlapping WorldStatic at bot waist height and requires a complete local path before writing the blackboard. On failure it returns `Failed` with an explicit `[ReachableLocalGoalV2] rejected` log; it does not issue an invalid `MoveTo`. The branch applies only to an active episode agent. Opt-in `DSimTacticalCoverPointV2` independently checks a path and actual `ECC_Visibility` cover blocking before issuing `TowardCover`.

Runtime Run_8288 reached the 1200 cm test goal with fixed `TowardGoal` in 24 actions. At the 3000 cm development goal, Run_8290 reached it in 61 actions; Run_8291 reached it after 12 cover and 47 goal actions. Run_8311 confirmed ordinary-clock fixed `TowardGoal` reached it in 60 actions; Run_8310 confirmed ordinary-clock `CoverThenGoal` reached it in 58. No active-pair local target was rejected in Run_8291. Run_8309's fixed `TowardCover` timed out as expected for a policy that never pursues the final goal. These are actual BT/MoveTo and StateTree runs, not teleports or injected terminal events.

## Development baselines and attack evidence

Raw per-run CSV/JSON: `Saved/Experiments/Run_8290`, `Run_8291`, `Run_8304`–`Run_8314`. Consolidated source-linked table: `Saved/phase7a7_baseline_summary.csv` (SHA-256 `60825138B01A93A17FAFCAA328EA6743D3F3305DFFA484E70AF5525F3DF38A2E`). The table is derived from, and does not replace, raw data.

| Policy and clock | Runs | GoalReached | Timeout | Limit of inference |
| --- | --- | ---: | ---: | --- |
| Fixed TowardGoal, ordinary | 8311 | 1/1 | 0/1 | Reachability control only |
| Fixed TowardCover, ordinary | 8309 | 0/1 | 1/1 | Cover-only does not finish |
| CoverThenGoal, ordinary | 8310 | 1/1 | 0/1 | One deterministic rule-based control |
| Seeded Random, ordinary | 8304–8308 | 2/5 | 3/5 | Policy RNG seeds differ; physical start is fixed; broad uncertainty |
| Empty frozen shared-Q v1, ordinary | 8313 | 3/3 | 0/3 | Same development evaluation seed base 9900; zero Q updates |
| Trained frozen shared-Q v1, ordinary | 8314 | 1/3 | 2/3 | Same episodes as 8313; one training seed/60 transitions |

Across these thirteen runtime Runs, the logs contain **18** autonomous `[AttackAttempt]` events, **17** `[AttackMiss]`, **zero** `[AttackHit]`; one attack remained unresolved at the episode boundary. Visibility telemetry includes protected intervals, but cover effectiveness against *damage* cannot be estimated from zero hits. The runs observed natural GoalReached and Timeout, but no natural BotKilledByDrone or DroneCrashed on this route. This is an attack-effectiveness limitation, not permission to fabricate terminal events or alter attack outcomes.

## Bounded shared-Q pilot and failure analysis

Run_8312: shared-Q v1, ordinary clock, one arena, seed base 7100, 60 accepted/finalized/committed transitions, one natural GoalReached, one policy publication, 60 global Q updates, zero unattributed reward. `shared_q_contract.py` PASS. The initial checkpoint `shared_q_policy_v0000.json` contains zero Q entries and was used for Run_8313 evaluation; the trained checkpoint `shared_q_policy_v0001.json` contains 31 state entries and was used for Run_8314. Both frozen evaluations used episode seeds **9900, 17819, 25738**, made zero Q updates and preserved their respective Q hashes. Per-episode paired table: `Saved/phase7a7_pilot_comparison.csv` (SHA-256 `A459441F87CC7C2E1C6CAA2047B166B5D09EA86B01A916ADB0143238213E6665`). Both independent shared-Q artifact contracts PASS.

Run_8314's two failures selected `TowardCover` **118/129** and **119/129** times, leaving the bot behind cover until timeout; the successful episode selected `TowardGoal` 53/53 times. This is a direct action-collapse observation. The learned Q table has two sampled states in which cover slightly exceeds goal; for state `1075478531`, Q(goal)=`0.0001884503` and Q(cover)=`0.0002357913`. A single 60-transition run cannot establish the general cause, but these narrow margins plus 100 cm state discretization and self-looping cover actions are a concrete state-aliasing/credit-assignment hypothesis. The goal terminal reward was attributed once in the training reward log; the shared-Q contract found no lost reward. No reward rebalance or RL formula change was made.

This pilot **does not demonstrate improvement**: untrained 3/3 versus trained 1/3, one independent training seed, tiny and reused development evaluation set. No claim of statistical significance or convergence is made. Reserved future holdout seed bases 19900 and 29900 have not been used.

## Verification and separate gates

- UE build: PASS, `Saved/Logs/DSim_TacticalGoalV2_Build6.log`.
- UE Automation: 15/15 DSim PASS, zero StateTree startup errors, `Saved/Logs/DSim_TacticalGoalV2_Automation.log`.
- Python regression: 76/76 PASS, `Saved/Logs/DSim_TacticalGoalV2_PythonTests.log`.
- Independent shared-Q contracts: Runs 8312, 8313, 8314 PASS; the last two are frozen with zero Q updates.
- `git diff --check`: PASS before the implementation commit. All new Runs have distinct RunIds; historical raw data and map assets were preserved.

| Gate | Decision |
| --- | --- |
| Controlled ordinary Medium RL | **NOT READY for learning-quality comparison**: the empty greedy policy already reaches 3/3, trained v1 falls to 1/3, and threat attempts do not produce hits in this sample. The navigation scenario remains valid for bounded diagnostics. |
| Accelerated Medium RL | **NOT READY**: this new 3000 cm scenario has no paired paced/uncapped natural-terminal equivalence test. |
| Multi-arena Medium Hybrid | **NOT READY**: this versioned scenario has not passed multi-arena synchronization or natural terminal accounting. |
| Medium PPO | **NOT READY**: no PPO training/evaluation was performed on this versioned scenario. |

The immediate technical investigation is why autonomous dive attempts miss despite an exposed bot. Any later learning study needs a predeclared scenario with a non-ceiling *untrained shared-Q* baseline, multiple independent training seeds and unused holdout seeds. Increasing episode budgets in this current scene would not answer the adaptive-learning question.
