# AttackDive V2: source attribution and fixed-step correction

## Decision and provenance

The opt-in V2 attack now reports the cause of physical bot damage and natural drone crashes, and its fixed-step correction schedule has passed the previously failing paced/uncapped cover-entry control. **Bounded ordinary-clock Medium diagnostics may continue; a learning-quality study remains unqualified.** The current direct/cover task still offers no demonstrated survival advantage, and no Medium shared-Q transition comparison has been authorized by its safety gate. V1, reward equations, RL state/action contracts, Blueprint assets and the map are unchanged.

Code base before the fix: clean `1dee1a53be2c204d2e1db19229267483f571a2a9`. Tested clean code revision after the fix: `98d200d0c3522379ab861ec7c0a2b81d71bb7894`. UE 5.8; `Content/Maps/L_TestMap.umap` SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. The existing versioned diagnostic configuration `Python/DSimBridge/configs/attack_dive_v2_diagnostic_v1.json` has SHA-256 `01765E0031A6B43CACBCBCB04AF252B02FAA9E12CA71E31A38D0FBC8E491CB84`. Every new run's `manifest.json` records actual command flags, exact source snapshot and clean/dirty status. Runs 8384–8405 were made during source development and their manifests correctly state the dirty state; Runs 8406–8416 cited as final checks used clean `98d200d`.

## Damage and terminal paths

Source audit of `DSimDronePawn.cpp`, `DSimCharacter.cpp` and `DSimSimulationManager.cpp` found:

| Source | Trigger | Bot damage / terminal semantics |
|---|---|---|
| `AttackDiveV1` | Legacy dive reaches its configured impact/contact condition | Historical behavior retained. |
| `AttackDiveV2` | Active V2 dive reaches an actual bot overlap or physical proximity with clear LoS | Damage requires real target overlap and visibility; predicted point alone is insufficient. |
| `PassiveBotOverlap` | Drone collision primitive overlaps the bot **after** a dive has ended or outside a dive | Existing physical-contact explosion behavior, now explicitly distinguished from an attack hit. |
| `AutopilotProximity` | `ApplyAutopilotMovement()` reaches its range/cooldown and LoS conditions | Existing separate proximity attack. No call to this function appeared in the traced StateTree attack control; this does not prove the Blueprint never uses it elsewhere. |
| `EnvironmentCollision` | Blocking hit against an actor tagged `Environment` | Natural `DroneCrashed` if no bot was damaged. |
| `Other` | Unclassified future/default `DroneExplode()` call | Remains visible rather than being silently counted as AttackDive. |

`ADSimCharacter::GetOverlappedDamage()` already calls `NotifyBotKilled`. The old physical `DroneExplode()` then called it again. In the **opt-in V2 physical mode only**, the second call is skipped for an `ADSimCharacter`; other target-interface actors retain the manager fallback. `bPhysicalExplosionProcessed` is set before synchronous damage notification, preventing a reentrant contact from damaging twice. `AttackHit`, `[DroneDamageSource]`, and `[DroneTerminalSource]` are now logged before that notification so an immediate reset cannot erase their evidence. `[DroneTerminalNotify]` logs the actual manager entry once with pair and episode ID. Collision and reward logic remain unchanged.

### Run 8365 root-cause limit

Run 8365 logged three blocked dives followed about one second later by `BotKilledByDrone`, with no new `AttackAttempt` or `AttackHit`. Its original build did **not** record the call-site source, so no exact attribution can be recovered retroactively. A current-source repeated control using the same scenario seed reproduced the signature: Runs 8396/8397 logged two blocked dives followed by damage from the then-generic `Other` overlap source; clean Run **8415** logs the same sequence explicitly as `PassiveBotOverlap`, `attack_active=0`, distance **43.865 cm**, exactly one `DroneTerminalNotify`, one terminal CSV row and `ErrorCount=0`. This is a confirmed mechanism that explains the apparent dive/death contradiction. A separate Run 8393 demonstrated a V2 physical contact whose `AttackHit` log was lost during synchronous reset, confirming the old post-damage logger was also unreliable. Thus 8365 is **consistent with passive contact** but its exact historical call site is not provable from its raw log. No autopilot attack was disabled without evidence of concurrent execution.

## Deterministic correction schedule

Previously `CurrentTime - LastCorrectionTime >= 0.1f` let the same cover-route correction occur at 9.599999 simulated s (paced Run 8370) versus 9.616667 s (uncapped Run 8371), one 60 Hz tick apart. The first material trajectory divergence followed at episode-local step 581; maximum drone-position difference was **12.09 cm**, despite both outcomes being GoalReached.

For `-DSimFixedSimulationFPS`, V2 now records `GFrameCounter` at each dive start and sets an integer deadline at `start + max(1, round(interval × FPS))` frames. At 60 Hz and 0.1 s this is six frames. `Consume()` computes the next deadline from the initial frame and integer correction index; a late tick skips missed deadlines without accumulating float drift. `AbortAttackDive()` clears the schedule; a new dive initializes it afresh. With variable DeltaTime, the prior simulated `WorldTime` interval check remains the fallback. Turn-rate, speed, prediction and maximum dive duration are unchanged. The scheduler automation test covers six/twelve-frame deadlines, skipped frames, reset, 120 Hz, variable-clock fallback and a one-hour simulated index.

| Cover-entry pair | Correction evidence | First material divergence | Max drone-position difference | AI/outcome |
|---|---|---|---:|---|
| Before, 8370/8371 | 9.599999 vs 9.616667 s | Step 581 | 12.0869 cm | 26 AI-state disagreements; both GoalReached. |
| After, dirty development 8388/8389 | relative steps 6, 12, 18, 24 in both modes | None | 0.0015 cm | No AI disagreement; both GoalReached. |
| After, **clean** 8406/8407 | relative steps 6, 12, 18, 24 in both modes | None | 0.0015 cm | 673/673 steps, 22/22 actions, no AI disagreement, both GoalReached. |

Raw comparisons: `Saved/attack_v2_compare_8370_8371.json`, `Saved/attack_v2_compare_8388_8389.json`, `Saved/attack_v2_compare_8406_8407.json`. Individual `step_trace.csv`, `event_trace.csv`, logs and manifests are inside each `Saved/Experiments/Run_<id>` and `Saved/Logs/DSim_Cpp_<id>.log`. This removes the **observed** correction-timing divergence; it does not prove all Medium physics or navigation traces are generally identical.

## Physical terminal controls on clean code

| Run | Control | Actual result |
|---|---|---|
| 8417 | Exposed stationary V2, seed base 9701, two episodes | Two natural `AttackHit` contacts at 44.603/44.654 cm, `DroneDamageSource=AttackDiveV2`, **one** bot-kill notification per episode, reward −1.0000 each, five executed actions each, zero errors. Episode 2 uses its recorded seed 17620; these are repeated episodes, not independent training seeds. |
| 8409 | Exposed moving Blueprint-speed bot, seed 9704 | Natural `AttackMiss` (closest approach 231.881 cm), later path blocked by `BP_Cover_C_45`, GoalReached, no damage. |
| 8411 | Stationary bot behind Hornbeam, seed 9706 | Actual spawn `ECC_Visibility` blocked by `BP_Cover_C_0`; no bot damage during ten decisions; `StoppedManually`, so **not** a natural survival outcome. |
| 8410 | Active-drone physical contact, seed 6100 | Genuine blocking collision, `DroneTerminalSource=EnvironmentCollision`, one `DroneTerminalNotify`, `DroneCrashed`, reward +0.5110, six actions, zero errors. |
| 8415 | Normal-speed exposed bot after blocked dives, seed 9703 | `PassiveBotOverlap`, one bot-kill notification and one CSV row, reward −0.9516, 16 actions, zero errors. This is physical contact, **not** `AttackDiveV2` success. |

The direct-versus-cover fixed-60-Hz paced control using seed 9704 (direct Run 8416, cover-then-goal Run 8406) yielded GoalReached in both. The direct route took 6.7000 simulated s/13 actions and the cover route 11.2500 s/22 actions. Telemetry reported blocked LoS on 21/23 and 24/44 sampled rows respectively; geometry can occlude even the nominal direct route. These correlated samples and two successes do **not** establish cover's survival benefit. `CoverThenGoal` changes bot direction, but simultaneously changes route and exposure, so it is not an isolated evasive-turn test. Existing development-only comparisons in `docs/attack_v2_learning_qualification.md` remain descriptive and were not altered.

## Nonempty RL transition control and verification

The Medium shared-Q plus fixed-step safety gate remains closed. To verify that the changed engine still supports actual RL transitions under a validated hybrid configuration, clean GoalOnly Runs **8413/8414** used paced/uncapped fixed 60 Hz, fresh shared Q, two episodes and episode-boundary synchronization. Each completed nine accepted transitions and nine global Q updates, policy version 2, two goals and `UnattributedRewardTotal=0`; independent `shared_q_contract.py` passed for both. Their **nonempty** `transition_trace.csv` has nine rows each. `Saved/attack_v2_sharedq_compare_8413_8414.json` reports 9/9 action agreement, zero observation difference, maximum reward difference about `1e-9`, no first trajectory divergence and identical final Q hash `35F329745C1F6F34DC3BF95DE5BAD12754BB2861`. This is a GoalOnly learner control, **not** Medium V2 RL-equivalence evidence.

- UE 5.8 build: **PASS**, `Saved/Logs/AttackV2Integration_Build_final.log`.
- UE Automation: **17/17 DSim tests PASS**, including `DSim.Drone.AttackDiveCorrectionSchedule`, `Saved/Logs/AttackV2Integration_Automation.log`.
- Python regression: **76/76 PASS**, `Saved/Logs/AttackV2Integration_PythonTests.log`.
- Independent shared-Q contracts: **PASS** for clean Runs 8413/8414, `Saved/Logs/AttackV2Integration_SharedQ_8413.log` and `_8414.log`.
- `git diff --check`: PASS; only the intended local source/test/report changes were committed. No historical run, asset, RL formula, reward, merge or remote state was changed.

## Remaining limits and readiness

The exact cause of the historical 8365 death is unobservable without a source field in that run; the matched current-source passive-overlap reproduction is the strongest available evidence. A StateTree-backed autopilot-proximity damage event was not observed, so its independent runtime behavior remains unverified. Cover blockage was verified by `ECC_Visibility`, but a paired full-horizon protection advantage and a direction-change-only control remain absent. The scripted cover comparison has no RL observation/reward transition trace; only the separate GoalOnly shared-Q pair has one. The attack source attribution and fixed-step scheduling concerns are **resolved for tested controls**. **Bounded ordinary Medium diagnostics: READY. Controlled Medium learning-quality study: NOT READY. Accelerated Medium, multi-arena Medium Hybrid and PPO: NOT READY** pending a frozen nontrivial scenario and their own transition/terminal contracts. No long training or PPO comparison was started.
