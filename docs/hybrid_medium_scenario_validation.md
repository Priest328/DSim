# TacticalMediumHybridV1 physical arena audit

## Status

**Four pairs passed the bounded physical route screen and short paced shared-Q contract.** They are eligible for a separately predeclared **paced** 30-total-natural-episode pilot; that pilot has not been started. The new configuration has a separate ID and effective per-pair world coordinates. The original one-arena scenario and map are unchanged.

The map hash is `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; the unchanged original scenario hash is `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Candidate names came from a read-only audit at clean commit `6aa7d87`; Runs 9200–9220 used a dirty, evolving source tree and remain development diagnostics. Clean-source confirmation is still required.

## Physical actor inventory

Read-only `Saved/ThesisFinalResults/arena_layout_runtime_audit.json` lists the following actors from `L_TestMap`. Candidate covers were identified by the same measured X/Y relationship to each bot as Pair 0's `BP_Cover_C_0`; this is **not** evidence of equivalent collision or navigation.

| Pair | Bot actor | Drone actor | Candidate cover | Bot map XY cm | Drone map XY cm | Cover map XY cm |
|---|---|---|---|---|---|---|
| 0 | BP_ThirdPersonCharacter_C_1 | BP_DronePawn_C_2 | BP_Cover_C_0 | (-2298, 3482) | (-3977, 3611) | (-20, 5630) |
| 1 | BP_ThirdPersonCharacter_C_7 | BP_DronePawn_C_3 | BP_Cover_C_177 | (-2299, -18012) | (-3977, -17883) | (-21, -15864) |
| 2 | BP_ThirdPersonCharacter_C_9 | BP_DronePawn_C_4 | BP_Cover_C_213 | (-2299, -41052) | (-3977, -40923) | (-21, -38904) |
| 3 | BP_ThirdPersonCharacter_C_11 | BP_DronePawn_C_5 | BP_Cover_C_259 | (-2299, -62566) | (-3977, -62437) | (-21, -60418) |

Pair 3 is disabled in the Blueprint by default; benchmark runtime overrides activate it only for opt-in runs. The historical tactical branch still uses `BP_Cover_C_0` when the new flag is absent. New `DSimTacticalHybridMediumV1` selects a configured cover name per pair, derives local spawn/goal from its transformed BodySetup trunk center, and fails closed on spawn penetration, exposed initial LoS, incomplete NavMesh direct/cover/exit paths or missing physical cover visibility. Python and C++ allow only 1/2/4 pairs in this opt-in path.

## Development runtime evidence

| Run | Control | Actual result |
|---|---|---|
| 9200 | Initial 4-pair direct diagnostic with `OnlyPair=0` | Rejected by the existing benchmark arena validator because it requires every enabled pair; retained as a failed diagnostic. |
| 9201 | Four pairs, TowardGoal, one episode each | Four geometry gates passed, 4/4 natural episodes, 56 actions, three BotKilledByDrone with attributed sources and one GoalReached, zero run errors. |
| 9202 | Four pairs, TowardCover | Four BT cover destinations accepted with NavMesh and Hornbeam ECC_Visibility hits. All four bots were physically protected in sampled late telemetry; four natural 65 s Timeouts, 512 actions, zero errors. |
| 9203 | Four pairs, CoverThenGoal | Four natural GoalReached, 104 actions, 12 cover actions on each pair, zero errors. This verifies cover-to-goal movement in this seed, not equal difficulty. |
| 9204, 9210, 9211 | Shared-Q v1 paced 60 Hz, 1/2/4 arenas | One natural episode per arena, 32/65/130 actions and equal Q updates, zero unattributed reward, independent shared-Q contract PASS. Run 9210's UE contract passed but the Python runner initially failed its single-arena-only checkpoint-index postprocessing; the runner was corrected before 9211. |
| 9212–9214 | Shared-Q v2 paced 60 Hz, 1/2/4 arenas | One natural episode per arena, independent shared-Q contracts PASS. |
| 9215–9220 | Shared-Q v1/v2 uncapped 60 Hz, 1/2/4 arenas | All short accounting contracts PASS. These are diagnostic clock comparisons, not evidence of trajectory equivalence. |

All four `TacticalHybridV1Geometry` rows in Run 9201 record `projected=1`, `cover_path=1`, `exit_path=1` and the selected local Hornbeam as `sight_hit`. Exact bot/drone/goal/cover coordinates measured there are in the versioned JSON. Run 9202 sampled physical cover blocking on all four pairs; Run 9203 confirms actual BT navigation through cover and to goal. Run 9201 naturally exercised AttackDiveV2 damage on pair 2 and PassiveBotOverlap deaths on pairs 0/1. This small set does not establish per-pair rates or every rare natural terminal category.

## Remaining physical gates

The bounded route screen qualifies all four pairs for short paced controls. Different trajectories are allowed; no equal-difficulty claim follows from the four route checks. Rare DroneCrashed events on each pair, source-attributed attack rates and exhaustive cross-arena damage isolation are not established by this sample. Uncapped v2 state-sector sensitivity and physically diverging drone trajectories are separate clock risks.

## Clean-source reset and RNG gate

Runs 9228–9231 used clean committed source `7e9878ad4117f952b8237dd59203444684033e91`, scenario SHA-256 `6A2C8EFC70444C7E8ED0147DFB9F92EE557546CD60C7C52E9063BBBBD68FFCE3C`, one global learner, four pairs, two natural episodes per pair, and `DSimParallelSeedInterleave`. Run 9228 (v1 paced) has 8/8 complete episodes, 233 accepted/finalized/committed Q updates, policy version 2, two barriers, zero unattributed reward and eight unique EpisodeSeeds. Run 9230 (v2 paced) has 8/8 episodes, 276 exact updates and the same barrier/reward integrity. Their uncapped counterparts 9229/9231 also passed the independent shared-Q contract. No unexpected StateTree initialization error was logged.

The earlier clean Runs 9226/9227 exposed a protocol defect: without `DSimParallelSeedInterleave`, Pair 0 episode 2 and Pair 1 episode 1 had the same EpisodeSeed. The new opt-in scenario now requires interleaving in both Python and C++ while preserving the historical seed behavior elsewhere. The verified formula is `base + ((EpisodeId - 1) * ArenaCount + PairIndex) * 7919`. The raw per-pair EpisodeSeed rows in Runs 9228–9231 are unique within each run. Runs 9226/9227 remain diagnostic and are excluded from the final seed contract.

Run 9225 completed all eight UE episodes with two barriers and passed the independent Q contract, but its Python runner initially expected only four geometry rows. The runner now checks one geometry row per pair per episode; a regression test covers missing and failed reset rows. Run 9225 is retained as a postprocessing-failure diagnostic, not counted as a clean complete control.

### Readiness by pair and mode

| Scope | Decision | Evidence and limit |
|---|---|---|
| Pair 0 | PASS, bounded paced Hybrid pilot | Physical routes 9201–9203; clean reset/shared-Q 9228/9230. |
| Pair 1 | PASS, bounded paced Hybrid pilot | Local Hornbeam 177, route and protection; two natural resets and disjoint seeds in 9228/9230. |
| Pair 2 | PASS, bounded paced Hybrid pilot | Local Hornbeam 213, natural AttackDiveV2 death in 9201, route and resets. |
| Pair 3 | PASS, bounded paced Hybrid pilot | Runtime-activated pair, local Hornbeam 259, route and resets; Blueprint default remains disabled. |
| One/two/four arenas | PASS for bounded **paced 60 Hz** Hybrid training | The subsequently predeclared pilot completed 18 runs (9400–9417), 30 total natural episodes per run, with exact Q accounting. See [pilot results](hybrid_medium_30_pilot_results.md). |
| Uncapped fixed step | DIAGNOSTIC ONLY | Same-source v2 trace diverged at Pair 1 episode 2 local step 360; 13 cm maximum drone difference despite equal actions/outcomes. |

Natural DroneCrashed was not observed on every pair. Cross-arena damage isolation has source and existing automation support, but this eight-episode sample cannot prove its absence under every contact geometry. Future pilot reports must retain source-attributed terminal logs and stop on a mismatched arena/target identity.

## Verification and provenance

- UE 5.8 Development build PASS after the final seed-routing source edit: `Saved/Logs/TacticalHybridV1_SeedBuild.log`.
- UE DSim Automation 17/17 PASS on that build: `Saved/Logs/TacticalHybridV1_AutomationFinal.log`. Two engine startup `LogAutomationTest: Error: Condition failed` lines occur before test initialization; no DSim test failed.
- Python regression 91/91 PASS: `Saved/Logs/TacticalHybridV1_SeedPython.log` and `...ResetPython.log`. The second log includes the geometry-row regression test.
- Independent `shared_q_contract.py` PASS for Runs 9228–9231; per-run outputs: `Saved/Logs/TacticalHybridV1_<RunId>.contract.log`. Complete UE summaries and raw transition, lifecycle, barrier, step, navigation and performance traces remain under `Saved/Experiments/Run_<RunId>/`.
- Each clean manifest records Git SHA `7e9878ad4117f952b8237dd59203444684033e91`, empty dirty status, the frozen map hash, new config SHA-256 `6A2C8EFC70444C7E8ED0147DFB9F92EE557546CD60C7C52E9063BBBBD68FFCE3C`, hardware, command and source snapshot hash. `git diff --check` passed before the source commits. No merge or push was performed.

The clean-source paired trace audit is in [performance and clock analysis](hybrid_medium_performance.md). Freeze the 30-total-natural-episode matrix and evaluation seeds in a new protocol before any pilot; use paced 60 Hz as the reference and keep uncapped training gated.

## Subsequent 30-episode qualification

The protocol was committed before training, and the bounded pilot is now complete. Runs 9400–9417 passed the independent shared-Q contract with 540 natural episodes and 23,658 exact committed updates; 90 frozen episodes and 15 controls were also completed. [Pilot results](hybrid_medium_30_pilot_results.md) supersede the earlier statement that no 30-episode run existed. The outcome supports technical paced-mode readiness but does not show learned-policy superiority over the 5/5 empty-Q and scripted controls. Uncapped Medium remains a separate gate.
