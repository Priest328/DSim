# TacticalMediumHybridV1 physical arena audit

## Status

**Actor inventory complete; runtime qualification incomplete.** No new Hybrid Medium training or benchmark run has been executed. The candidate configuration is intentionally marked `routing_enabled=false` and cannot be treated as a validated scenario.

The current map hash is `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; the unchanged original scenario hash is `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Source audited from clean commit `6aa7d87a1355c3ea2f1582cc525f1e28b5560a45`.

## Physical actor inventory

Read-only `Saved/ThesisFinalResults/arena_layout_runtime_audit.json` lists the following actors from `L_TestMap`. Candidate covers were identified by the same measured X/Y relationship to each bot as Pair 0's `BP_Cover_C_0`; this is **not** evidence of equivalent collision or navigation.

| Pair | Bot actor | Drone actor | Candidate cover | Bot map XY cm | Drone map XY cm | Cover map XY cm |
|---|---|---|---|---|---|---|
| 0 | BP_ThirdPersonCharacter_C_1 | BP_DronePawn_C_2 | BP_Cover_C_0 | (-2298, 3482) | (-3977, 3611) | (-20, 5630) |
| 1 | BP_ThirdPersonCharacter_C_7 | BP_DronePawn_C_3 | BP_Cover_C_177 | (-2299, -18012) | (-3977, -17883) | (-21, -15864) |
| 2 | BP_ThirdPersonCharacter_C_9 | BP_DronePawn_C_4 | BP_Cover_C_213 | (-2299, -41052) | (-3977, -40923) | (-21, -38904) |
| 3 | BP_ThirdPersonCharacter_C_11 | BP_DronePawn_C_5 | BP_Cover_C_259 | (-2299, -62566) | (-3977, -62437) | (-21, -60418) |

Pair 3 is disabled in the Blueprint by default; benchmark runtime overrides can activate it, but that does not validate tactical geometry. The original C++ tactical branch explicitly rejects `PairIndex != 0` and uses only `BP_Cover_C_0`. The existing C++/Python Medium Hybrid guards likewise require exactly one arena.

## Missing physical gates

For pairs 1–3, the actual trunk `BodySetup` center, proposed bot/drone/goal positions, NavMesh direct and protected paths, spawn overlap, exposed and protected ECC_Visibility, real swept drone collision, StateTree lifecycle and AttackDive V2 outcomes have not been measured. Therefore the map's supported tactical Hybrid pair count is presently **one**, not four. The four candidate actors remain unqualified. No per-pair seed or reward-isolation claim is made from this inventory.

The next code change must add an opt-in per-pair scenario branch with explicit validated locations and retain the existing Pair 0 path untouched. Runtime validation must fail closed for any pair without a qualified local cover and route. Only then can short v1/v2 shared-Q and paced/uncapped probes determine whether a 2/4-arena 30-total-episode pilot is permissible.
