# Tactical Medium V2: route qualification and bounded shared-Q pilot

## Decision

**Qualified for bounded ordinary-clock Medium learning diagnostics; not qualified for a claim that learning improved the policy.** The lateral Hornbeam route has a reachable goal, an exposed short route, a physically protected detour, and a real autonomous threat. Five paired development seeds yielded 2/5 GoalReached for fixed TowardGoal and 5/5 for CoverThenGoal. The frozen empty shared-Q v1 policy reached 2/3 on the common development evaluation set, so a success ceiling was not demonstrated. Two 60-transition training seeds per state representation produced highly variable frozen results; neither representation showed consistent improvement over the empty policy. Do not start a long learning series from these data.

| Experiment gate | Decision |
| --- | --- |
| Controlled ordinary Medium RL | **PASS for bounded pilots only.** Both routes and cover geometry work, and failure and success occur naturally. Learning benefit remains unproven. |
| Accelerated Medium RL | **NOT READY.** No paced/uncapped fixed-step pair has been run for this frozen scenario with shared-Q transitions. |
| Multi-arena Medium Hybrid | **NOT READY.** This scenario has not passed multi-arena synchronization and terminal-accounting checks. |
| Medium PPO | **NOT READY.** No PPO training or frozen evaluation on this scenario. |

## Provenance and scenario

Branch `experiment/reliability-validation`, run-time base HEAD `476bb820c4c7449e7dc6d4caf41844722c6a8425`; sight-audit implementation commit `1ccecc9`. UE 5.8 Development Editor; map `/Game/Maps/L_TestMap`, SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Scenario definition: `Python/DSimBridge/configs/tactical_medium_v2.json`, SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. The raw runs were made before the local commit, with opt-in sight-audit source changes in the dirty tree. Every manifest records the base SHA, dirty status, source snapshot and UE DLL hash. The scenario JSON was added during screening but does not change runtime behavior; command lines in the individual manifests are authoritative. Historical map, AttackDive V2 parameters, RL mathematics and rewards were untouched.

One physical arena, Medium, Reward v2, Observation v2, stable cover, 65 simulated-second timeout, `slomo 1`, seeded training RNG, opt-in physical drone collision/local avoidance, AttackDive V2, reachable local goal and cover-point V2. The bot and drone start on the same side of `BP_Cover_C_0` at X offsets -400 and -700 cm. Both start Y positions are shifted 600 cm laterally from the Hornbeam center; the final goal is X +3000 cm at that same Y. The 600 cm shift avoids the tree field that unintentionally shielded the old nominally direct route. The fixed `CoverThenGoal` control takes 12 TowardCover actions, then TowardGoal. Scenario seeds affect RNG streams; the physical spawn geometry is fixed, so these are not independent map layouts. Training seeds 10720/10721 and development seeds 9720–9724 are separate. Reserved holdout bases 19900/29900 remain unused.

`Run_8420` logged `[TacticalSpawnVisibility] blocked=0`. Its first local TowardGoal target had a complete two-point NavMesh path. `Run_8421` logged a valid three-point path to the Hornbeam protection point near `(208.7, 5435.9, 71.7)` and an `ECC_Visibility` hit on its mesh. No teleport or injected terminal was used. Successful direct routes took 9.36–9.52 simulated seconds; CoverThenGoal took 13.97–14.38 seconds. The detour therefore has an observed time cost. The single fixed TowardCover control (Run_8429) stayed protected but reached no goal and timed out at 65.0008 simulated seconds. Earlier Run_8424 was **incomplete** because the smoke runner's 65-second *wall* timeout expired before the 65-second *simulated* episode ended; it was rerun as 8429 with a 180-second wall limit and is never counted as a completed trial.

## Runtime visibility and attack evidence

The new opt-in `-DSimTacticalSightAudit` logs an actual `ECC_Visibility` trace from the drone to the bot with hit actor/component and impact point at each drone telemetry sample. Protected and exposed time below sum the intervals between samples, classified by the first sample in each interval; the approximately first two simulated seconds before telemetry starts are **not classified**. These are trajectory measurements, not independent outcome trials.

| Seed | TowardGoal run/result | Direct exposed / protected s | CoverThenGoal run/result | Detour exposed / protected s |
| ---: | --- | ---: | --- | ---: |
| 9720 | 8420 BotKilledByDrone | 5.41 / 0.00 | 8421 GoalReached | 7.22 / 4.81 |
| 9721 | 8422 BotKilledByDrone | 2.41 / 0.00 | 8423 GoalReached | 7.02 / 5.01 |
| 9722 | 8426 GoalReached | 7.42 / 0.00 | 8427 GoalReached | 7.42 / 4.41 |
| 9723 | 8430 GoalReached | 7.22 / 0.00 | 8431 GoalReached | 7.62 / 4.61 |
| 9724 | 8432 BotKilledByDrone | 5.41 / 0.00 | 8433 GoalReached | 7.01 / 5.21 |

Every blocked detour trace in these paired runs identified `BP_Cover_C_0`; every sampled direct trace was unblocked. Direct deaths were source-attributed: Runs 8420 and 8432 `PassiveBotOverlap`, Run 8422 `AttackDiveV2`. Passive contact is **not** counted as an AttackDive hit. Run 8434's random policy caused a natural `DroneCrashed` with `EnvironmentCollision` source. The V2 attack made real attempts, including one natural hit in Run 8422; other attempts missed or were blocked, so no guaranteed-hit claim is made. The detour also changes the bot's position relative to the drone. The observed survival difference cannot be assigned solely to line-of-sight protection from five episodes.

Fixed TowardGoal: 2/5 GoalReached (95% Wilson interval 0.118–0.769). CoverThenGoal: 5/5 (0.566–1.000). Seeded Random: Run_8425 GoalReached, Run_8434 DroneCrashed, 1/2 goal (0.095–0.905). Fixed TowardCover: Run_8429 Timeout, 0/1 goal. Frozen empty shared-Q v1: Runs 8462, 8428, 8463 on common seeds 9720–9722, 2/3 goal (0.208–0.939). All intervals are wide; this screening establishes a possible choice and threat, not statistical superiority. The empty checkpoint is the unchanged zero-entry `Run_8413/shared_q_policy_v0000.json` (SHA-256 `EA7A5184B768B4694C0E0E523F20365B27149273BC24AC33869839031CC89BBC`).

## Bounded training and frozen development evaluation

Runs 8440–8443 used two independent training seeds, state versions 1 and 2, the same **60 accepted-transition** budget, alpha 0.3, gamma 0.95 and epsilon 0.2. All four have 60 accepted/finalized/committed updates, complete summaries and passing independent `shared_q_contract.py` checks. Version 1 visited 49 and 41 state keys; threat-aware version 2 visited 27 and 19. **Correction from the original report:** `EBotAction::TowardGoal=1`, `TowardCover=2`, `RandomMove=3`. The actual per-run action counts were 47–53 goal, 2–6 cover and 5–7 random. Consecutive cover choices never exceeded two, and cover-state self-loops numbered 2, 3, 0 and 1, respectively. The earlier statement that 47–53 actions were TowardCover was a decoding error, not evidence of cover collapse. No reward or state formula was changed.

| Training run | State version | Seed | Training episodes | Training outcomes | Final Q entries |
| ---: | ---: | ---: | ---: | --- | ---: |
| 8440 | 1 | 10720 | 2 | Goal, Timeout | 49 |
| 8441 | 2 | 10720 | 2 | Goal, Timeout | 27 |
| 8442 | 1 | 10721 | 3 | Goal, Goal, Goal | 41 |
| 8443 | 2 | 10721 | 3 | Goal, Goal, Goal | 19 |

Frozen policies were evaluated on the *same* development episode seeds 9720–9722, with epsilon zero and **zero Q updates**. Each evaluation passed the independent shared-Q artifact contract. The source checkpoint and per-episode outcome are in each run manifest and CSV; holdout seeds were not used.

| Frozen source | Evaluation Runs | GoalReached | Mean episode reward | Mean duration, simulated s |
| --- | --- | ---: | ---: | ---: |
| Empty Q v1 | 8462, 8428, 8463 | 2/3 | 0.3902 | 9.02 |
| v1 seed 10720, Run_8440 | 8450–8452 | 2/3 | 0.3894 | 15.32 |
| v2 seed 10720, Run_8441 | 8453–8455 | 3/3 | 1.0591 | 9.68 |
| v1 seed 10721, Run_8442 | 8456–8458 | 3/3 | 1.0586 | 10.13 |
| v2 seed 10721, Run_8443 | 8459–8461 | 0/3 | -0.9475 | 8.56 |

The v2 result ranges from 3/3 to 0/3 across just two training seeds; no representation advantage, convergence, or sample-efficiency gain is established. The development set was used for scenario screening and is **not** a final independent holdout. The next defensible step is additional predeclared training seeds and frozen evaluation on untouched holdout seeds, only after deciding that this particular threat geometry matches the thesis claim. Do not combine these data with historical Run_016 or the earlier unshifted tactical route.

## Verification and reproduction

- UE build: PASS (`Saved/Logs/TacticalV2_Build_1.log`).
- UE Automation: 17/17 DSim tests PASS, no StateTree errors (`Saved/Logs/TacticalV2_Automation.log`). The engine emitted two `LogAutomationTest: Error: Condition failed` lines during startup *before* Engine initialization; neither belongs to a failed DSim test. They remain visible in the raw log.
- Python regression: 76/76 PASS (`Saved/Logs/TacticalV2_PythonTests.log`).
- Independent shared-Q contracts: all four training and twelve trained frozen evaluation Runs PASS; empty-Q Runs 8428, 8462 and 8463 PASS. `git diff --check` PASS.
- Run_8424 and the first rejected command attempts for 8428/8429 are diagnostics, not completed data. All completed Runs have distinct RunIds and complete raw `manifest.json`, `episode_summary.csv`, `run_summary.json` and telemetry under `Saved/Experiments/`.

Reproduce one paired development seed from the project root (use **new** RunIds):

```powershell
$base = @('run','--with-requirements','Python/DSimBridge/requirements.txt','python','Python/DSimBridge/cpp_smoke.py','--pair-limit','1','--difficulty','Medium','--difficulty-pairs','0','--episodes','1','--timeout','180','--time-scale','1','--all-pairs-rl','--benchmark-arenas','1','--seeded-training-rng','--reward-version','2','--observation-version','2','--stable-cover','--drone-physical-collision','--autonomous-hornbeam-probe','--drone-local-avoidance-probe','--autonomous-cover-attack-probe','--autonomous-exposed-route-probe','--trace-navigation','--tactical-goal-v2','--tactical-goal-distance-cm','3000','--tactical-lateral-offset-cm','600','--tactical-bot-speed','-1','--tactical-sight-audit','--attack-dive-version','2')
uv @base --run-id <new-id> --scenario-seed 9720 --scripted-policy TowardGoal
uv @base --run-id <another-new-id> --scenario-seed 9720 --scripted-policy CoverThenGoal
```

No fixed-step Medium equivalence or PPO test was run in this task. No historical run, map, attack parameter, reward or RL algorithm was changed.
