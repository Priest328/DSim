# PPO final runtime gate

## Decision

**PASS for the bounded three-seed 30-natural-episode pilot.** The two remaining physical terminal categories passed from clean committed source `2a0c36002b4bc071ce074da0f1de09d7342a6f42` through UE → Gym → `ExecutedActionPPO`. The opt-in probes use controlled actor placement/movement and are excluded from policy-quality results. The frozen TacticalMediumV2_LateralHornbeam map, attack, reward, observation, and PPO model were not changed. This gate authorizes only the predeclared 30-episode pilot, not 300 episodes.

## Source and predeclared protocol

- Starting clean HEAD: `7d8234237973d853afb4f44f5b695e6fe5ed92ef`.
- Map SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`.
- Scenario SHA-256: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`.
- Versioned pilot matrix: `Python/DSimBridge/configs/ppo_tactical_30_natural_v2.json`. It replaces exposed diagnostic seed 13020 with 13023; seeds 13021 and 13022, 30 episodes, checkpoints 0/10/30, development seeds and reserved holdout seeds are otherwise unchanged. The matrix was locally committed before pilot training. No 30-episode pilot has started.
- Original seed-matrix commit: `475733ab7e45f41680e29fdce3aa56084f46be57`, original SHA-256 `46C57AC020703EDBC9648268F0CE9A528BF0A9A87E157C17B17F8E7C8298EA3A`. After physical gate PASS, only its readiness status and evidence fields were updated; the new config SHA-256 is `16D85E7A3E088137F29416B8DB0447AE87217DFF0D31FBAD6DB40BD7F12E8CA3`. Seeds, budgets, policy and evaluation design remain unchanged.

## Runtime contracts

| Contract | Result | Evidence |
| --- | --- | --- |
| Natural GoalReached and complete artifacts | PASS, bounded | Run_8998: two goals, 81 executed/finalized actions, UE `Complete=true`, `ErrorCount=0`, checkpoint and artifact contract PASS. |
| AttackDiveV2 BotKilledByDrone | PASS, bounded frozen inference | Run_8994: physical hit, matching damage and terminal source, one terminal. |
| Natural Timeout and active simulated clock | PASS, bounded | Run_8997: 135 actions, one terminal reward, 65.0000 active simulated seconds. |
| Natural terminal after rollout threshold | PASS, bounded | Run_9003: three natural Timeouts at cumulative accepted actions 135/270/405. The second episode crossed 256 while active; no optimizer update consumed its unresolved sample. Two rollout updates: 270 then 135 samples, 20 PPO epochs and 80 Adam steps total. Independent artifact contract PASS. |
| Complete two-episode mixed-outcome smoke | PASS, bounded | Run_9004: 40 executed/finalized actions, one BotKilledByDrone and one GoalReached, UE and PPO summaries agree, checkpoint hashes valid, independent contract PASS. C++ source was committed at `52c22fd`; an untracked report made the working tree dirty at launch, as recorded in `manifest.json`. |
| Clean-tree source smoke | PASS, bounded | Run_9005 from clean `a9521ba74f9a3033a06508a3dfc6b7d570c5f53c`: one natural GoalReached, 35/35 actions, `Complete=true`, `ErrorCount=0`, PPO artifact contract PASS. |
| Final two-natural-episode clean-tree smoke | PASS | Run_9008 from clean `69a22d72b53cf77cba95991876aa406c8082eaf4`: two natural GoalReached, 62+47=109 executed/finalized actions, UE `Complete=true`, `ErrorCount=0`, checkpoints 0/1/2 with 0/10/20 optimizer steps, independent PPO artifact contract PASS. |
| Frozen checkpoint replay | PASS, bounded | Runs_9006/9007, same clean source, checkpoint from Run_9005, seed 9705: each has three identical deterministic actions/rewards, AttackDiveV2 death, unchanged checkpoint SHA-256 and optimizer counter 10→10. |
| PassiveBotOverlap via PPO | PASS, controlled physical setup | Run_9105: post-dive `attack_active=0`, physical overlap, source-attributed death, exact PPO sample/reward. |
| EnvironmentCollision DroneCrashed via PPO | PASS, controlled physical setup | Run_9104: real blocking wall hit with bot outside blast area, one DroneCrashed and exact PPO sample/reward. Earlier Run_9004 killed the nearby bot and was not counted as a crash. |
| Exact natural terminal at accepted sample 256 | Unit-tested; runtime after-threshold accepted | Deterministic collector unit test covers exact ordering; Run_9003 physically crosses 256 and resolves at 270. No physical exact-256 claim. |

The physical entries were open at commit `cff010e` and are now closed by these **clean-source** opt-in runs:

| Run | Physical evidence | UE/Gym/PPO result |
| --- | --- | --- |
| 9104, seed 9708 | Real swept blocking hit on tagged `Actor_0` wall; drone 3179.972 cm from bot; `DroneTerminalSource=DroneCrashed, EnvironmentCollision`; one terminal notify. | Episode 1: one executed/finalized transition, reward +0.4006, zero unassigned reward, `Complete=true`, `ErrorCount=0`, PPO artifact and independent source contract PASS. |
| 9105, seed 9703 | StateTree AttackDive started, was blocked by Floor_1 and ended; diagnostic then made three short swept movements on separate fixed ticks. Contact occurred with `attack_active=0`, `DroneDamageSource=PassiveBotOverlap`; one terminal notify, no AttackDiveV2 hit classification. | Episode 1: four executed/finalized transitions, reward −0.9939, zero unassigned reward, `Complete=true`, `ErrorCount=0`, PPO artifact and independent source contract PASS. |

Both runs have `manifest.git_status=""`, map SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772` and exact source snapshots. Run_9104 snapshot SHA-256 `E981ED1E657ACE90E19E2CD37DFC25F298A7FCBBC3E8FBF56CCD5A41A3185AFB`; Run_9105 snapshot SHA-256 `7CCE9C14F8EB7AB6B0A4BBA3083A2AB32B8E8D55F57416D671F3658D7CBC88A3`. Their raw logs are `Saved/Logs/DSim_PPO_9104.log` and `DSim_PPO_9105.log`. `ppo_physical_terminal_contract.py` independently checks source, terminal identity, exact-once notification, physical hit/approach, action count, reward reconciliation and checkpoint/artifact integrity.

Run_9009 additionally verified crash reset and continuation into a natural GoalReached episode. Run_9103 additionally verified passive contact with a second natural episode. Failed diagnostic Runs_9100/9101/9102 are retained: a single large sweep generated a root overlap before the explosion sphere's cached overlap included the bot, so the final probe uses small per-tick sweeps. This changed only diagnostic movement; the game's collision and damage functions remain unchanged.

Further Run evidence and boundary/physics measurements are recorded below once the corresponding diagnostic run completes. These categories remain separate from any policy-quality claim.

## Pause-frame interpretation

The opt-in active timeout clock fixed the Run_8995 reporting discrepancy without changing reward or timeout configuration. A fresh fixed-step control records bot/drone transforms and velocities at each Gym pause entry and exit. It establishes whether those actors move *during the wait*; it cannot by itself establish the tick-group ordering of the frame on which the pause is entered. The world still ticks while the individual actors and timer are paused, and `FixedActiveSimulatedSecondsByPair` includes those world ticks. No global physics equivalence is inferred from this control.

Run_8999 (seed 9703, diagnostic fixed TowardGoal) logged **11 pause/resume pairs** over 360 paused world frames. Every bot/drone position and velocity component had maximum entry-to-exit difference **0.0** at the CSV precision. Its one natural GoalReached had 11/11 executed actions, a 5.2667-second active episode and an independent PPO artifact contract PASS. This is direct evidence that the bot and drone did not move while awaiting Python in those intervals; the frame at which pause was entered may already have advanced the actors and is not classified as idle by this test.

Run_9004's first episode demonstrates why physical contact source and terminal category must be separate. A real blocking Floor_1 contact produced `DroneDamageSource source=EnvironmentCollision` and `DroneTerminalSource reason=BotKilledByDrone source=EnvironmentCollision`. The bot was inside the explosion area; there was exactly one terminal notification and the Gym/UE/PPO episode rewards reconcile. The second episode reached the goal. This is **not** a PassiveBotOverlap or DroneCrashed result.

Run_9005 was launched with `git_status=""` in its manifest. Its actual pilot-style physical scene produced one natural goal with 35 executed actions and a loadable checkpoint. The frozen replay pair Run_9006/9007 used that checkpoint and the same EpisodeSeed 9705. Both ended via source-attributed AttackDiveV2 contact; their three action indices, rewards, terminal reason and return are equal. `evaluation.json` records checkpoint SHA-256 `3F53B11CAFDEA4984C84609F3B3D52C1CB906AF45CB27F88AB76F15702AB0BDD` both before and after each evaluation and optimizer steps **10 → 10**. These are repeatability controls, not independent policy-quality observations.

All new Run directories contain their exact CLI, Git SHA, dirty-tree state, map hash and source snapshot in `manifest.json`. Source snapshot SHA-256: Run_8999 `D8FB68C4C21BF51A469D022DA9342BCE8A7C7D22F62394325DF43F136D08202A`; Run_9003 `A212147C54DB8CD99943816630FDBEDB0AD2162C177AAA2030F4D2505C5457C7`; Run_9004 `3DA15A84C0929DBA04708C49A240CD9BCCC7529B734BDE3E6BF1D66AD56865B7`; Run_9005 `036FE6EAB29429CE444311B5649D6758DDC12998FA3439FE7868A620C58643B9`. Run_9003 began with an uncommitted instrumentation change that was subsequently committed as `52c22fd`; Run_9005 and frozen Runs_9006/9007 began from a clean tree.

Final clean-source Run_9008 has source snapshot SHA-256 `B8A68521EA948C4C88272B2F79FDC48D80435E103950D2812ACDAFD3F20EE253` and records `git_status=""` in its manifest. Its actual EpisodeSeeds were 9706 and 17625. It produced 109 PPO rollout samples and 20 optimizer steps. The new two-episode smoke confirms artifact completion and optimizer operation with an ordinary initialized PPO policy; it does not demonstrate learning quality or add a new natural terminal category.

## Rollout boundary rule

`natural_episode_rollout_v1` can cross `n_steps=256` while an episode remains active. Run_9003 crossed 256 in episode 2 and resolved the natural Timeout at cumulative sample 270. It created a 270-sample rollout, then a 135-sample rollout ending with episode 3. GAE and optimizer work began after each natural terminal, with 20 PPO epochs and 80 Adam steps in total. The UE summary, Gym trace, episode CSV and checkpoint agree on **405 executed actions and three completed episodes**, each 65.0000 active simulated seconds. A terminal exactly at sample 256 is a scheduling coincidence, not a requirement for physical gameplay; the deterministic collector unit test covers that ordering. The physical run does not prove that exact coincidence.

## Pilot gate

The v2 pilot matrix is authorized for the bounded pilot after the clean-source physical contracts above. The exact-at-256 case remains unit-tested only; the accepted real UE case is crossing 256 while the episode stays active (Run_9003). This combination is the predeclared acceptance decision. The earlier paused-actor check establishes no position/velocity change while waiting for Python in sampled intervals; it does not prove all tick groups are physically equivalent. Final holdout EpisodeSeeds 19900 and 29900 remain unused. No 300-episode PPO study is authorized here.

The new training smoke and frozen replay had `run_summary.ErrorCount=0` where UE completed, and no `LogStateTree: Error` or `LogClass: Error` in the checked logs. UE's startup `UnifiedErrorTest` self-test writes three `LogTemp: Error` demonstration messages before simulation begins; these are visible in the raw logs and are not omitted from the evidence.

## Verification and reproduction

- UE 5.8 Development build: PASS, `Saved/Logs/PPO_FinalRuntime_Build.log`.
- UE `Automation RunTests DSim`: **17/17 PASS**, `Saved/Logs/PPO_FinalRuntime_Automation.log`.
- Python regression: **88 passed, 15 subtests passed**, `Saved/Logs/PPO_FinalRuntime_PythonTests.log`.
- After the physical probe code: UE build PASS (`Saved/Logs/PPO_PhysicalFinal_Build.log`); DSim Automation 17/17 PASS (`Saved/Logs/PPO_PhysicalProbe_AutomationFinal.log`); Python 89 passed, 15 subtests passed (`Saved/Logs/PPO_PhysicalProbe_PythonFinal.log`).
- Clean-source physical contracts: `ppo_physical_terminal_contract.py Saved/Experiments/Run_9104 Crash` and `... Run_9105 Passive`, both PASS.
- Independent artifact contract: PASS for Runs_8999, 9003, 9004 and 9005 using `ppo_natural_contract.py`; Run_8997 active-time contract PASS using `ppo_timing_contract.py`.
- `git diff --check`: PASS for source and report changes. No map, scenario, reward, attack, observation, PPO architecture or Q-learning files changed.

From the project root, bounded diagnostic reproductions (use fresh RunIds):

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_natural_episodes.py train --run-id 9005 --seed 9703 --episodes 1 --checkpoints 1 --probe-action RandomMove --active-timer-clock
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_natural_contract.py Saved/Experiments/Run_9005
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_natural_episodes.py evaluate --run-id 9006 --seed 9705 --episodes 1 --checkpoint Saved/Experiments/Run_9005/ppo_ep001.zip --active-timer-clock
```

The listed RunIds already exist and must be replaced for a new execution; they identify the retained raw artifacts of this report. Run_9104 and Run_9105 close the two physical terminal-source contracts using controlled setup. They test integration and reward attribution, not the frequency of those events under ordinary tactical gameplay.
