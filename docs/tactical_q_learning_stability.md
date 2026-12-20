# Tactical Medium V2: shared-Q learning stability

## Decision

**Do not begin a larger ordinary-clock training series on the evidence available.** The fixed `TacticalMediumV2_LateralHornbeam` scene remains suitable for bounded policy diagnostics: the goal is reachable, cover blocks a real visibility trace, and the drone can cause natural death. However, frozen shared-Q quality varies strongly across training seeds. Increasing the accepted-transition budget from 60 to 120 did not produce a consistent improvement. The poor frozen policies in this study did **not** enter persistent TowardCover loops; they usually selected TowardGoal and died from real drone damage. There is no confirmed Q-update, action-index, terminal-reward, or checkpoint defect to correct in this phase.

This study does not clear accelerated Medium, multi-arena Hybrid, or PPO. Those remain separate validation gates.

## Immutable conditions and provenance

- Branch `experiment/reliability-validation`. Initial HEAD `9b2bbf39d7ae82bf4eef078db96ec2a149ef51e3`; new study matrix was committed **before execution** at `fdcba5fd30758e4476954d608d3906d199b2f200`.
- UE 5.8 Development Editor; one physical arena; ordinary `slomo 1`; 65 simulated-second timeout; Medium, Reward v2, Observation v2, stable cover, physical drone collision, AttackDive V2 unchanged.
- Map `Content/Maps/L_TestMap.umap` SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772` before and after. Scenario config `Python/DSimBridge/configs/tactical_medium_v2.json` SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A` before and after. No geometry, spawn, goal, cover, drone parameter, scenario, reward, or RL-algorithm edit.
- Predeclared study config `Python/DSimBridge/configs/tactical_q_stability_v1.json` SHA-256 `EAAFADB689B6E06E3668949D29824A93D67BD4E3AD6B54A6C9B6A9542A0453E5`: training seed bases 10720/10721/10722; 60 and 120 accepted transitions; state versions 1/2; frozen development evaluation seeds 9720/9721/9722. Reserved holdout bases 19900/29900 were **not used**.
- The prior 60-transition Runs 8440–8443 were captured at base HEAD `476bb82` with the opt-in sight audit in a dirty source snapshot. New Runs 8480–8487 and 8490–8517 were captured at clean `fdcba5f`. Gameplay/learning source was unchanged between those cohorts; only the audit test, corrected documentation and study declaration changed. The raw manifests and DLL/source hashes remain authoritative. Do not silently combine these cohorts as an identical binary build.
- Derived, source-linked audit files: `Saved/TacticalQStability/training_runs.csv` (SHA-256 `8093605B3C957EBB874677FF1E2B1609D6D9B3C5156F2D6318F8740EFC23BCAC`) and `frozen_evaluations.csv` (`741BD115084F276DFB862A9C275653C20E7186FB0B93EAD4065B8EA5B16974DA`). Original CSV/JSON/telemetry/checkpoints under each `Saved/Experiments/Run_*` were not altered.

## Audit of the first pilot: action and state accounting

The original `docs/tactical_scenario_qualification_v2.md` mistakenly decoded numeric `action=1` as TowardCover. The source enum is `TowardGoal=1`, `TowardCover=2`, `RandomMove=3`; that report has been corrected. The following counts are from `shared_q_transitions.csv`, not from a label inferred from the policy name.

| Training Run | State version | Seed | Goal / Cover / Random actions | Longest Cover streak | Distinct states | Distinct state-action pairs | Q entries |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8440 | 1 | 10720 | 50 / 5 / 5 | 1 | 49 | 53 | 49 |
| 8441 | 2 | 10720 | 47 / 6 / 7 | 2 | 27 | 34 | 27 |
| 8442 | 1 | 10721 | 51 / 4 / 5 | 1 | 41 | 45 | 41 |
| 8443 | 2 | 10721 | 53 / 2 / 5 | 1 | 19 | 24 | 19 |

The 60-transition v2 model from seed 10721 failed all three frozen evaluation episodes (Runs 8459–8461), yet its frozen action counts were **50 Goal, 0 Cover, 0 Random**. The other three 60-transition models' frozen aggregate counts were 80/7/3, 50/0/8, and 54/3/2 (Goal/Cover/Random). No run supports a persistent-cover-loop explanation for this pilot. All four training Runs have exact accepted/finalized/committed counts, one final checkpoint, and zero remaining unattributed terminal reward per episode. Their independent `shared_q_contract.py` checks pass.

The frozen policies are not merely memorized copies of the training trajectories. For example, on fresh development seed 9730, only 6/20 decisions of v1 model 8440 and 3/21 of v2 model 8441 used states visited in their own training transitions. Model 8443 reached a visited state on 15/19 decisions in Run_8470, yet chose no Cover action. This distinguishes unseen-state fallback from the separate problem of learned values favoring Goal in visited states.

Representative final checkpoint values for frequently visited training states (ordered `Q(goal), Q(cover), Q(random)`):

| Model / state | Training visits | Q values | Interpretation |
| --- | ---: | --- | --- |
| 8440 / 1075806219 | 3 | (0.00158, 0, 0.00033) | v1 favors Goal; low visitation. |
| 8443 / 3150 | 14 | (0.00541, 0.00202, 0.00265) | Failed v2 model still favors Goal. |
| 8443 / 1102 | 12 | (0.34778, 0, 0.00054) | Goal terminal reward propagated strongly on a visited key. |
| 8483 / 3170 | 15 | (-0.00423, 0.01658, 0) | 120-step v2 model has a Cover-favoring key, but it was absent in four later diagnostic frozen trajectories. |
| 8485 / 3150 | 35 | (0.21013, 0.00347, 0.00428) | Successful 120-step v2 model favors Goal on this common key. |

These are values from actual JSON checkpoints, not rounded hashes or reconstructed Q updates. They show that a large Q(cover) at one training key does not imply the evaluated policy visits that key.

## State and action semantics

`UDSimBotAgentComponent::Observe()` builds Observation v2 from the current bot, goal, drone, velocity and selected stable cover. In physical-drone mode its `cover_between` uses an actual current `ECC_Visibility` ray, not only the 2D cover projection. `RequestAction()` passes that observation to the synchronized backend; `SubmitActionWithObservation()` preserves the same start observation for the finalized transition. The next observation is sampled when the action outcome is published. No mismatched action index or stale-observation implementation defect was found in the audited path.

| Question | Observation v2 | Shared-Q v1 key | Threat-aware v2 key |
| --- | --- | --- | --- |
| Cover exists in range | `cover_available` | Yes | Yes |
| Physically protected by cover now | `cover_between` | No | Yes |
| Exact selected protected MoveTo destination reached | No explicit feature; `cover_distance` is to cover actor center | No | No |
| Bot velocity / current movement direction | `velocity_x/y` | No | No |
| Previous action or repeated TowardCover | No action history | No | No |
| Goal progress | Continuous goal dx/dy | 100 cm goal-vector bins | 2000 cm distance bins plus 8 direction sectors |

The v2 key adds drone distance/direction and physical cover blocking, but discards fine goal position. In this fixed route, v2 training visits only 19–37 state keys at budgets 60–120, versus 41–83 for v1. At most 24–48 distinct state-action pairs occur for v2; many key/action combinations are never updated. `cover_available=1` does not mean the bot is at the protected destination. `bCoverReached` has a one-time per-episode reward guard; no repeated cover reward was observed in the examined transition/reward records. These are representation and data limits, not proof that any one of them caused the evaluation deaths. New UE Automation assertions confirm v1 aliases protected/exposed observations and v2 separates them, while v2 does not encode `cover_distance`.

## Fresh paired development diagnostics

Runs 8464–8477 used fresh development seeds 9730/9731, the unchanged scene, and frozen checkpoints from Runs 8440–8443. The four learned policies were compared with fixed TowardGoal, CoverThenGoal and empty Q. `G` means natural GoalReached; `D` means natural BotKilledByDrone. Each cell represents one **episode**; telemetry samples are not independent trials.

| Policy | Seed 9730 | Seed 9731 | Failure source / action finding |
| --- | --- | --- | --- |
| Fixed TowardGoal | D (8464) | D (8471) | Both PassiveBotOverlap; no cover. |
| CoverThenGoal | G (8465) | G (8472) | Twelve initial Cover actions, then goal. |
| Empty frozen shared-Q v1 | D (8466) | D (8473) | Both AttackDiveV2; all selected actions Goal. |
| v1 / 10720 / 60 | G (8467) | G (8474) | At most two consecutive Cover choices. |
| v2 / 10720 / 60 | G (8468) | G (8475) | No Cover choices. |
| v1 / 10721 / 60 | G (8469) | G (8476) | At most one consecutive Cover choice. |
| v2 / 10721 / 60 | G (8470) | D (8477) | Failure is AttackDiveV2 after nine Goal choices, not a cover loop. |

The failing frozen model 8443 reduced `goal_dx` from 0.3400 to 0.2151 before death in Run_8477; the empty model in matching Run_8473 reduced it to 0.2043. Thus both made real goal progress, then died. Learned-policy Runs 8467–8477 have no logged local-goal or cover-target rejection. Fixed direct Run_8464 logged 50 repeated local-goal target rejections near X≈1768–1791 cm immediately before a PassiveBotOverlap death; whether that transient BT rejection contributed to the collision is **unverified**. It must not be relabeled as the cause of the shared-Q failures.

Separate diagnostic frozen Runs 8514–8517 examined the two contrasting 120-transition v2 models on seeds 9730/9731. Model 8483 chose no Cover, had no protected decision, and failed on seed 9731 despite 8/8 decision states already existing in its Q-table. Its Cover-favoring state 3170 was never visited in these four diagnostic trajectories. Model 8485 chose Cover 4 and 2 times and reached the goal in both Runs. This is evidence that policy decisions and state visitation, not just Q-table size, matter; it does not isolate a causal benefit of one action.

## Predeclared 60 versus 120 transition study

All twelve training Runs began with fresh Q tables. The eight new Runs 8480–8487 exactly reached their accepted-transition budgets (60 or 120), matched the number of Q updates, saved final checkpoints, had `Complete=true`, `ErrorCount=0` and passed independent contracts. Frozen evaluations used **the same development episode seeds 9720/9721/9722** for every model, with epsilon zero and Q updates zero. Every evaluation checkpoint SHA-256 still matches its pre-run manifest hash. No holdout seed was touched.

| Budget | State | Training seed / Run | Frozen Runs | Outcomes at 9720 / 9721 / 9722 | Goal rate | Mean return |
| ---: | ---: | --- | --- | --- | ---: | ---: |
| 60 | v1 | 10720 / 8440 | 8450–8452 | D / G / G | 2/3 | 0.3894 |
| 60 | v2 | 10720 / 8441 | 8453–8455 | G / G / G | 3/3 | 1.0591 |
| 60 | v1 | 10721 / 8442 | 8456–8458 | G / G / G | 3/3 | 1.0586 |
| 60 | v2 | 10721 / 8443 | 8459–8461 | D / D / D | 0/3 | -0.9475 |
| 60 | v1 | 10722 / 8480 | 8490–8492 | G / G / G | 3/3 | 1.0578 |
| 60 | v2 | 10722 / 8481 | 8493–8495 | G / G / G | 3/3 | 1.0590 |
| 120 | v1 | 10720 / 8482 | 8496–8498 | D / G / G | 2/3 | 0.3885 |
| 120 | v2 | 10720 / 8483 | 8499–8501 | D / D / D | 0/3 | -0.9575 |
| 120 | v1 | 10721 / 8484 | 8502–8504 | G / D / G | 2/3 | 0.3815 |
| 120 | v2 | 10721 / 8485 | 8505–8507 | G / G / G | 3/3 | 1.1587 |
| 120 | v1 | 10722 / 8486 | 8508–8510 | G / D / G | 2/3 | 0.3810 |
| 120 | v2 | 10722 / 8487 | 8511–8513 | G / G / G | 3/3 | 1.0591 |

Across **independent training seeds** (n=3 per cell), mean per-model success ± sample SD: 60/v1 `0.889 ± 0.192`; 60/v2 `0.667 ± 0.577`; 120/v1 `0.667 ± 0`; 120/v2 `0.667 ± 0.577`. The seed-level v2-minus-v1 paired differences are `[+1/3, -1, 0]` at 60 and `[-2/3, +1/3, +1/3]` at 120. Their means are `-0.222` and `0`, respectively. With three training seeds and three development episodes per model, these ranges are more informative than a narrow episode-pooled confidence interval. There is no defensible ranking or evidence that doubling the budget improves frozen success. Every evaluated failure in this table is BotKilledByDrone; none is a timeout. The highest-performing checkpoints were not selected for a claimed final result.

The 60- and 120-budget Runs with the same seed do **not** have a common deterministic trajectory prefix. For seed 10720/v1, Runs 8440 and 8482 match `(state, action, next_state)` for only the first three transitions; their fourth next states differ. First-decision simulated time is 1.0396 versus 1.1591 seconds. Both use the same fixed scene and seed, but ordinary Medium has variable DeltaTime and autonomous movement. This observation limits exact replay and a causal interpretation of the budget difference. It does not by itself identify the timing subsystem responsible.

## Verification, limitations, and next decision

- UE 5.8 build PASS (`Saved/Logs/TacticalQ_FinalBuild.log`); final 17/17 DSim Automation PASS with zero StateTree errors (`Saved/Logs/TacticalQ_FinalAutomation.log`); final Python regression 76/76 PASS (`Saved/Logs/TacticalQ_FinalPythonTests.log`). No gameplay code changed during the study.
- Independent shared-Q artifact contracts PASS for all new training and frozen evaluation Runs. All 32 predeclared new Runs 8480–8513 have `Complete=true`, `ErrorCount=0`, correct clean Git SHA/map hash, and no StateTree errors. Four extra frozen diagnostics 8514–8517 also pass contracts. Forty checked frozen evaluations, including the original pilot, preserved checkpoint hashes and made zero Q updates.
- The earlier matched-route and fresh controls establish a meaningful tactical choice, but policy outcomes can differ under the ordinary variable-step clock even with a repeated seed. The new data do not establish deterministic replay, convergence, representation superiority, or generalization to another map.
- **Ordinary Medium:** keep to bounded scientific diagnostics; a large series under the same budgets is not justified by this pilot. If expanded, predeclare more independent training seeds and a separate untouched holdout evaluation, and report seed-level uncertainty. **Accelerated Medium, multi-arena Hybrid, PPO:** remain unvalidated for this exact scenario. Do not infer their readiness from this study.

Each Run's `manifest.json` contains the exact UE command line, parameters, source snapshot/hash and seed. The study configuration and raw files provide reproducible commands without changing the historical map or scenario definition. No merge or push was performed.
