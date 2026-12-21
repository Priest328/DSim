# PPO final runtime gate

## Decision

**NOT READY for the three-seed 30-natural-episode pilot.** This gate uses actual UE → Gym → `ExecutedActionPPO` runs and keeps the frozen TacticalMediumV2_LateralHornbeam map, attack, reward, observation, and model unchanged. A passing short smoke or collector unit test is not a substitute for source-attributed physical terminal coverage.

## Source and predeclared protocol

- Starting clean HEAD: `7d8234237973d853afb4f44f5b695e6fe5ed92ef`.
- Map SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`.
- Scenario SHA-256: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`.
- Versioned pilot matrix: `Python/DSimBridge/configs/ppo_tactical_30_natural_v2.json`. It replaces exposed diagnostic seed 13020 with 13023; seeds 13021 and 13022, 30 episodes, checkpoints 0/10/30, development seeds and reserved holdout seeds are otherwise unchanged. The matrix was locally committed before pilot training. No 30-episode pilot has started.
- Matrix commit: `475733ab7e45f41680e29fdce3aa56084f46be57`; matrix SHA-256: `46C57AC020703EDBC9648268F0CE9A528BF0A9A87E157C17B17F8E7C8298EA3A`.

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
| PassiveBotOverlap via PPO | OPEN | Historical UE collision evidence is not a current UE → Gym → PPO trace. |
| EnvironmentCollision DroneCrashed via PPO | OPEN | Run_9004 had a genuine blocking hit on Floor_1, but the explosion also damaged the bot at 96.051 cm. Its correct terminal was BotKilledByDrone with source EnvironmentCollision, so it does not prove a bot-free DroneCrashed. |
| Exact natural terminal at accepted sample 256 | OPEN | Deterministic collector unit test passes; current physical scenario does not place a terminal exactly at sample 256. Do not synthesize one. |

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

The v2 pilot matrix remains blocked until source-attributed PassiveBotOverlap and EnvironmentCollision outcomes have been checked through the current bridge, natural terminal rewards reconcile exactly once, and the pause-frame and rollout-boundary limits are documented. Final holdout EpisodeSeeds 19900 and 29900 remain unused. No 300-episode PPO study is authorized here.

The new training smoke and frozen replay had `run_summary.ErrorCount=0` where UE completed, and no `LogStateTree: Error` or `LogClass: Error` in the checked logs. UE's startup `UnifiedErrorTest` self-test writes three `LogTemp: Error` demonstration messages before simulation begins; these are visible in the raw logs and are not omitted from the evidence.

## Verification and reproduction

- UE 5.8 Development build: PASS, `Saved/Logs/PPO_FinalRuntime_Build.log`.
- UE `Automation RunTests DSim`: **17/17 PASS**, `Saved/Logs/PPO_FinalRuntime_Automation.log`.
- Python regression: **88 passed, 15 subtests passed**, `Saved/Logs/PPO_FinalRuntime_PythonTests.log`.
- Independent artifact contract: PASS for Runs_8999, 9003, 9004 and 9005 using `ppo_natural_contract.py`; Run_8997 active-time contract PASS using `ppo_timing_contract.py`.
- `git diff --check`: PASS for source and report changes. No map, scenario, reward, attack, observation, PPO architecture or Q-learning files changed.

From the project root, bounded diagnostic reproductions (use fresh RunIds):

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_natural_episodes.py train --run-id 9005 --seed 9703 --episodes 1 --checkpoints 1 --probe-action RandomMove --active-timer-clock
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_natural_contract.py Saved/Experiments/Run_9005
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_natural_episodes.py evaluate --run-id 9006 --seed 9705 --episodes 1 --checkpoint Saved/Experiments/Run_9005/ppo_ep001.zip --active-timer-clock
```

The listed RunIds already exist and must be replaced for a new execution; they identify the retained raw artifacts of this report. Exact physical-terminal controls for the two open source categories still need distinct, source-attributed UE→Gym→PPO evidence. A repeated ordinary tactical run that does not encounter the category is not a PASS.
