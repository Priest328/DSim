# TacticalMediumHybridV1 physical arena audit

## Status

**Four pairs passed the bounded physical route screen and short paced shared-Q contract.** This does not authorize a 30-episode study. The new configuration has a separate ID and effective per-pair world coordinates. The original one-arena scenario and map are unchanged.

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

The bounded route screen qualifies all four pairs for further short paced controls. Repeated resets, rare DroneCrashed events on each pair, source-attributed attack rates, independent seed lists and cross-arena damage isolation need additional explicit checks before a 30-total-episode study. In particular, different trajectories are allowed; no equal-difficulty claim follows from the four route checks. Uncapped v2 state-sector sensitivity and physically diverging drone trajectories are separate clock risks.

The next evidence step is clean-source same-seed paced/uncapped pairing with per-transition and Q audits, followed by bounded multi-episode reset and isolation checks. Only then should a separate 30-total-natural-episode protocol be frozen.
