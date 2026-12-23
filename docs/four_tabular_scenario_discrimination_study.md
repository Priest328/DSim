# Tactical Medium V2 speed discrimination study

## Decision

**CURRENT V2 HAS A DISCRIMINATIVE OPERATING POINT: 400 cm/s.** In the unchanged Pair 0 TacticalMediumV2_LateralHornbeam scene, a fixed TowardGoal bot is naturally killed by AttackDiveV2, while CoverThenGoal uses real Hornbeam visibility blocking and reaches the goal. The defensive TowardCover reference survives to the 65-second natural Timeout but never completes the goal. The cover route has a measured movement/time cost. These outcomes repeated on all five listed development EpisodeSeeds. **The five traces are identical within each fixed policy**, so this is one reproducible physical operating condition, not five independent threat realizations.

This finding justifies designing a *bounded, source-locked* four-method learning pilot on this deterministic task. It does not justify a 30/300-episode study, a claim of algorithm superiority, or generalization to varied drone threats. No RL training was launched in this task.

## Frozen protocol and provenance

The [versioned diagnostic protocol](../Python/DSimBridge/configs/four_tabular_speed_sweep_v1.json) has SHA-256 `A064B62651E019D13903957706FAF6077E88DA9A05475F591AB389EDED9D2B86`. Its source baseline was Git `3c2c93d377aeee27e0475f6276020b4307d2f7f0`. The CLI guard and stage-1 runner were committed at `e66a790`; Run 11000 used that revision. A read-only validation fix changed the expected `200` string to numeric `200.0` comparison and reused completed Run 11000 without overwriting it; Runs 11001–11020 used `1d523e7`. The predeclared candidate-repeat runner used `e5884cd` for Runs 11100–11111. None of these commits altered C++ gameplay, Blueprint, map, AttackDive V2, rewards, observations or tabular learning equations. Per-run manifests retain source revision, CLI, map hash and source snapshot.

`L_TestMap.umap` SHA-256 remained `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; `tactical_medium_v2.json` remained `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Every run used Pair 0, fixed 60 Hz paced, the same fixed bot/drone spawns and goal, real AttackDive V2 and physical collision, and Reward/Observation v2. UE `[TacticalBotSpeed]` logs independently verified the requested **and effective** speed. The guarded sweep accepted only the declared seven speeds, three scripted policies, one physical arena, one natural episode, fixed source/map/scenario profile and development seed 9720. Stage-2 repeat used the same physical arguments and explicit seed/manifest checks. Holdouts 19900 and 29900 were untouched.

The [stage-1 raw-linked table](data/four_tabular_speed_sweep_stage1.csv) records RunIds 11000–11020, episode outcomes, source-attributed death/crash, simulated time, goal progress, integrated movement distance, sampled ECC_Visibility, blocking event counts and per-run SHA-256 of step/transition/event traces. [Stage-2 table](data/four_tabular_speed_sweep_400_repeats.csv) records Runs 11100–11111. Original logs and step traces are at `Saved/Experiments/Run_<id>` and `Saved/Logs/DSim_Cpp_<id>.log`. An additional frozen empty-TD diagnostic is Run 11200. Historical 200 and 800 cm/s pilots and all raw data remain unchanged.

## Full speed sweep, EpisodeSeed 9720

| Effective speed | TowardGoal | TowardCover | CoverThenGoal |
|---:|---|---|---|
| 200 cm/s | BotKilledByDrone, 2.98 s, progress 264 cm (11000) | BotKilledByDrone, 3.12 s (11001) | BotKilledByDrone, 3.12 s (11002) |
| 300 cm/s | BotKilledByDrone, 3.10 s, progress 368 cm (11003) | DroneCrashed, 3.88 s (11004) | DroneCrashed, 3.88 s (11005) |
| **400 cm/s** | **BotKilledByDrone, 3.23 s, progress 482 cm (11006)** | **Timeout, 65.00 s (11007)** | **GoalReached, 20.27 s (11008)** |
| 500 cm/s | BotKilledByDrone, 3.93 s, progress 924 cm (11009) | Timeout, 65.00 s (11010) | BotKilledByDrone, 7.87 s (11011) |
| 600 cm/s | BotKilledByDrone, 4.93 s, progress 1546 cm (11012) | Timeout, 65.00 s (11013) | BotKilledByDrone, 8.02 s (11014) |
| 700 cm/s | GoalReached, 7.38 s (11015) | Timeout, 65.00 s (11016) | GoalReached, 12.23 s (11017) |
| 800 cm/s | GoalReached, 6.67 s (11018) | Timeout, 65.00 s (11019) | GoalReached, 11.65 s (11020) |

All three 200 cm/s deaths and the 300 cm/s direct death were source-attributed to AttackDiveV2. The 300 cm/s cover-policy endings were **physical EnvironmentCollision → DroneCrashed**, not GoalReached and not evidence that the route was protective; neither had a sampled blocked-LoS interval before termination. Speeds 700/800 have a goal-success ceiling for both complete navigation controls, while 500/600 do not show a cover survival advantage. The non-monotone results at 300–600 were observed, not smoothed into a speed threshold.

## Physical evidence for the 400 cm/s trade-off

| Control | Natural result (five development seeds) | Mean time | Goal progress | Integrated bot movement | Sampled blocked / exposed LoS | Relevant physical event |
|---|---|---:|---:|---:|---:|---|
| TowardGoal | 0/5 GoalReached, 5/5 BotKilledByDrone | 3.2333 s | 482.359 cm | 482.521 cm | 0 / 6 | `AttackHit`, source AttackDiveV2, distance to bot 37.395 cm in Run 11006 |
| TowardCover | 0/5 GoalReached, 5/5 Timeout | 65.0000 s | 492.664 cm | 1074.907 cm | 299 / 5 | ECC_Visibility hit `BP_Cover_C_0` while protected |
| CoverThenGoal | 5/5 GoalReached | 20.2667 s | 2927.106 cm | 3515.750 cm | 21 / 66 | `AttackBlocked` by `BP_Cover_C_0` in Run 11008; later navigation to the goal |

The CoverThenGoal route adds approximately **3033 cm of bot movement** relative to the direct route before its terminal and takes **17.03 more simulated seconds** than the direct-route death. These are costs of the observed paths; a time-to-goal comparison with the dead direct policy is undefined. CoverThenGoal was exposed again after leaving cover but survived the actual attack path in the 400 cm/s control. At 500/600 cm/s it also spent roughly 20–22 sampled intervals behind cover, then was exposed and suffered a genuine AttackDiveV2 hit at 7.87/8.02 s. Thus cover blocks visibility locally, but does not guarantee survival after departure. The 300 cm/s physical crash is a distinct terminal, not a surrogate for goal success. No synthetic attacks, collision callbacks or rewards were injected.

Run 11200 used a newly declared empty TD model, 400 cm/s, EpisodeSeed 9720 and zero learning updates. It naturally ended BotKilledByDrone after six actions at 3.2333 s. Its `step_trace.csv` and `event_trace.csv` hashes match fixed TowardGoal Run 11006 exactly, and the independent tactical TD frozen contract passed. This establishes that an initialized greedy tabular control does **not** already have a goal-success ceiling at this operating point. The scripted backend does not write full RL observation transitions, so exact action-start Observation-v2 vectors for the three scripted controls are unavailable; physical state and action effects are in their per-step and navigation traces.

## Effective seed diversity and limits

Stage 2 repeated the 400 cm/s controls on EpisodeSeeds 9721, 9722, 9730 and 9820. Combined with Stage 1 seed 9720, each policy yielded the outcome counts above and **one unique `step_trace.csv` SHA-256 and one unique `event_trace.csv` SHA-256 across five labels**. The seed values were correctly recorded, but the fixed-policy paths consumed no behavior-changing random choice before terminal. These are reproducibility repeats of one fixed physical condition, not five independent threat samples. The previous 800 cm/s RandomMove probe demonstrated seeded policy variation; it does not supply independent environmental variation for this sweep.

This deterministic setting can test whether a learner discovers a cover-to-goal policy under one reproducible threat. It cannot alone support uncertainty about performance across physical threat conditions. A later **TacticalMediumV3** profile could predeclare a small, physically justified seeded range of drone detection/attack onset or initial drone position while keeping the map, real movement/collision, reward and action semantics unchanged. Such variation must be algorithm-independent, validated against actual LoS/collision and frozen before any learner is evaluated. No V3 parameter was implemented or tuned here.

## Readiness and reproduction

The five scientific gates are met for a **bounded diagnostic four-method pilot in the fixed 400 cm/s V2 regime**: the goal is reachable, policies have distinct natural outcomes, cover gives real LoS and attack-path protection with a movement cost, the environment is source-locked and reproducible, and GoalReached is a nontrivial endpoint against an empty greedy baseline. A future pilot must use a **new versioned training protocol**, not reuse 200/800 cm/s checkpoints; report actual transitions as well as episodes, treat training seed as the learning replicate, and label evaluation as one effective physical condition. Longer studies require additional environmental-diversity evidence or a narrower fixed-scene claim. No RL training was run here.

Run Stage 1 with `uv run --no-project --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/four_tabular_speed_sweep.py` in a fresh workspace with unused RunIds. Stage 2 is `Python/DSimBridge/four_tabular_speed_repeat.py`; both refuse existing RunIds. The Run 11000 validator correction is explicitly documented above. Python regression passed 98/98 after the CLI/runner change. No C++ or Blueprint source changed, so the prior UE 5.8 Development build and Automation status remain applicable; `git diff --check` passed. No historical run, map, scenario JSON or `Exports/` file was modified.
