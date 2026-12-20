# AttackDive V2 qualification and tactical learning gate

## Decision

**AttackDive V2 remains opt-in and is not qualified for a long Medium RL study.** The current-source checks establish a natural V2 hit against a stationary exposed bot and a 200 cm/s bot, with real blocking visibility from the Hornbeam. They do not establish reliable tactical counterplay or a nontrivial learning task: three held-out route seeds gave GoalReached for both direct and cover-then-goal policies. A cover-entry fixed-step pair also differs in attack correction timing and drone trajectory. No shared-Q training pilot was launched because the scenario-qualification gate failed. This decision does not invalidate previously validated GoalOnly work.

## Provenance and controls

All new Runs 8360–8383 use **clean** source HEAD `abcd620c515fe49f88a32c37595d359507092782`, UE 5.8, `L_TestMap` SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`, Reward v2, Observation v2, one physical Medium arena, seeded RNG, TimeScale 1 and the unchanged V2 defaults (1.5 s prediction horizon, 0.1 s correction interval, 180 degrees/s turn limit, 3 s attack deadline, -32 cm vertical aim offset). Each raw manifest records its full command, clean Git status, map/source checksums and effective flags. No Blueprint, map, reward or algorithm was changed. Seeds 9701–9708 were unused in the V2 development Runs 8319–8350. They are **qualification seeds** now; they must not be reused as final holdout seeds. Development evidence is separately documented in `docs/attack_dive_v2_validation.md`.

The stationary and 200 cm/s exposed routes use lateral offset +600 cm; the normal-speed and cover routes use the corresponding manifest settings. `-1` bot speed means the Blueprint speed (800 cm/s); zero sets both walk and minimum analog walk speed to zero. A fixed scripted policy drives the bot, while the drone uses its real StateTree and collision. The V1/V2 comparisons are paired by seed and route. Episode outcomes come from `run_summary.json`; attempt classifications come from `Saved/Logs/DSim_Cpp_<RunId>.log`; visibility samples come from `Arena_00_Benchmark_00/telemetry_ep_001.csv`. A bot death without `AttackHit` is **not** counted as a V2 AttackDive hit.

## Independent attack observations

| Condition | V1 | V2 | Source-based interpretation |
|---|---|---|---|
| Stationary exposed, 9701 | Run 8361: **incomplete**, 28 logged attempts, runner wall timeout at 65.1 s before an episode summary | Run 8360: 1 attempt, 1 physical hit, BotKilledByDrone, impact distance 44.53 cm, 5 actions | V2 can hit; the V1 run is not a completed simulated Timeout or a valid outcome comparison. |
| Exposed 200 cm/s, 9702 | Run 8362: 1 attempt, 1 miss, GoalReached, 59 actions | Run 8363: 1 attempt, 1 hit, BotKilledByDrone, 5 actions | One paired seed supports improved interception, not a population hit rate. |
| Blueprint speed, 9703 | Run 8364: 1 attempt, 1 miss, GoalReached | Run 8365: 3 attempted dives, 3 path blocks, BotKilledByDrone but **no `AttackHit`** | The source of lethal damage is unclassified in current logs; this is not evidence that a V2 dive hit. `AutoPilotMoveTowardsTarget()` can separately call `DroneExplode()` after physical LoS, so the two attack channels are confounded. |
| Normal speed, 9704, direct versus cover | Runs 8366/8367: V2 only, both GoalReached | 3 versus 2 attempts; no hits in either | Route comparison, not V1/V2. |
| Normal speed, 9707, direct versus cover | Runs 8380/8381: V2 only, both GoalReached | 3 versus 2 attempts; no hits | Independent route seed. |
| Normal speed, 9708, direct versus cover | Runs 8382/8383: V2 only, both GoalReached | 3 versus 2 attempts; no hits | Independent route seed. |

The one observed V2 hit from one 200 cm/s validation seed has a 95% Wilson hit-rate interval of **20.65%–100%** when treated as one independent trial; the interval is too wide to claim reliability. The paired V1 miss is likewise one trial. Repeated attack attempts within an episode are correlated and are **not** independent samples for confidence intervals. The incomplete Run 8361 is excluded from all denominators.

Across the six completed normal-speed route episodes (8366/8367/8380/8381/8382/8383), the logs contain **15** dive attempts: **0** `AttackHit`, **5** `AttackMiss`, **7** `AttackBlocked`, and **3** `AttackAborted`; run summaries report **0** drone crashes. These event totals are descriptive because attempts share trajectories. At the independent-episode level, the observed frequency of any physical `AttackHit` and of any crash is 0/6, each with a 95% Wilson interval of **0%–39.03%**. The mixed attack/abort causes and small sample preclude a reliability claim.

## Cover and tactical counterplay

For seeds 9704, 9707 and 9708, fixed `TowardGoal` and `CoverThenGoal` each achieved **3/3 GoalReached** (each success-rate 95% Wilson interval **43.85%–100%**). Episode durations were direct 9.6653/9.4794/9.5625 simulated s and cover 12.8928/13.3403/13.1602 s. The drone telemetry marked LoS blocked on direct 5/39, 4/38 and 5/38 sampled rows, versus cover 22/55, 27/57 and 25/56. These within-episode samples confirm more *measured occlusion* along the cover route, but they are correlated samples, not independent survival trials. Both policies survived in all three seeds, so **no protective survival benefit was measurable**. Different episode durations, paths and rewards prevent treating the 0.1 cover-reward increment as a survival improvement.

Run 8377 begins behind real Hornbeam: the controlled spawn `ECC_Visibility` trace reports `blocked=1 actor=BP_Cover_C_0`; ten stationary `TowardCover` decisions produced no attack hit before an administrative `StoppedManually`. That is a valid physical occlusion check, not a completed natural outcome. Run 8376, with a different exposed-route setup, was *not* protected and ended in a natural hit; it must not be used as evidence against Hornbeam protection. Runs 8378/8379 share seed 9706 and a 20-action budget, but direct movement was stopped administratively after one episode while repeated TowardCover actions produced four natural bot deaths across four episodes. The different episode counts and seed progression make them unsuitable for an unbiased policy-quality comparison. They show that merely selecting TowardCover does not guarantee occupancy of a safe position.

`CoverThenGoal` changes bot direction, but also changes navigation target and exposure; it does not isolate a sudden evasive turn. No separate controlled direction-change A/B exists. Attack visibility and damage after cover exit need a more discriminating, frozen episode-level control before this scenario can be called learnable.

## Fixed 60 Hz paced versus uncapped

The independent pairs used identical source, seed, fixed DeltaTime and deterministic BT/timer/navigation flags. The `fixed_step_compare.py` outputs are retained under `Saved/attack_v2_compare_*.json`.

| Scenario | Paired Runs | World steps | Outcome/action agreement | Max drone-position difference | First material difference |
|---|---|---:|---|---:|---|
| Moving 200 cm/s | 8368/8369 | 178/178 | Both BotKilledByDrone, 5/5 actions | 0.0042 cm | None above 0.1 cm; AI state agrees. |
| Cover entry/exit | 8370/8371 | 673/673 | Both GoalReached, 22/22 actions | **12.09 cm** | Episode-local step 581; 26 AI-state rows disagree. |
| Stationary exposed | 8372/8373 | 160/160 | Both BotKilledByDrone, 5/5 actions | 0 cm | None. |
| Blueprint speed exposed | 8374/8375 | 398/398 | Both GoalReached, 13/13 actions | 0.001 cm | None above 0.1 cm. |

The first cover-route difference follows a V2 correction at world time 9.599999 in paced Run 8370 and 9.616667 in uncapped Run 8371. Source uses `CurrentTime - AttackV2LastCorrectionSeconds >= 0.1f`; the one-step boundary difference is consistent with the float comparison. It changes drone position and subsequent AI trace despite equal final outcome. No source correction was made without a fresh contract test. The scripted probe's `transition_trace.csv` is empty: observation vectors, reward components and RL transition ordering **were not established as equivalent** by these comparisons. Equal terminal outcomes alone are insufficient to enable accelerated Medium learning.

## Verification and next decision

- UE 5.8 `DSimEditor Win64 Development` build: **PASS**, `Saved/Logs/AttackV2Qualification_Build.log`.
- UE Automation `DSim.*`: **16/16 PASS**, `Saved/Logs/AttackV2Qualification_Automation.log`.
- Python regression: **76/76 PASS**, `Saved/Logs/AttackV2Qualification_PythonTests.log`.
- Independent shared-Q historical contract: **PASS** for Run 8312, `Saved/Logs/AttackV2Qualification_SharedQ_8312.log`. This does not validate new V2 shared-Q training.
- New Runs 8360, 8362–8383 cited above are retained; Run 8361 is explicitly failed/incomplete. No old dataset was edited.

**Readiness:** bounded ordinary-clock V2 attack diagnostics **PASS** for stationary and slow exposed targets; **ordinary Medium learning NOT READY** because the current complete route has a direct-policy success ceiling in 3/3 seeds and no measured cover survival advantage. **Accelerated Medium NOT READY** because the cover route has a material paced/uncapped trajectory divergence and no RL-transition comparison. **Multi-arena Hybrid NOT READY** because the one-arena tactical contract is not qualified. **PPO NOT READY** under V2 because the environment gate and independent PPO transition/evaluation contract have not been tested. Therefore no shared-Q v1/v2 pilot or long training was run. A narrowly bounded next study should first isolate the autopilot explosion versus AttackDive damage source, test actual protective occupancy and controlled direction changes, and use fresh development seeds before reserving a new untouched final holdout set.

Reproduce the exposed 200 cm/s V2 check with a fresh RunId by taking the command array in `Saved/Experiments/Run_8363/manifest.json` and changing only RunId and seed. Compare a paced/uncapped pair with `uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/fixed_step_compare.py Saved/Experiments/Run_<paced> Saved/Experiments/Run_<uncapped> --output Saved/<new-comparison>.json`. Do not reuse the qualification RunIds.
