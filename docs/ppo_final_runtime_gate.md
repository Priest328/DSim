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
| PassiveBotOverlap via PPO | OPEN | Historical UE collision evidence is not a current UE → Gym → PPO trace. |
| EnvironmentCollision DroneCrashed via PPO | OPEN | Run_9004 had a genuine blocking hit on Floor_1, but the explosion also damaged the bot at 96.051 cm. Its correct terminal was BotKilledByDrone with source EnvironmentCollision, so it does not prove a bot-free DroneCrashed. |
| Exact natural terminal at accepted sample 256 | OPEN | Deterministic collector unit test passes; current physical scenario does not place a terminal exactly at sample 256. Do not synthesize one. |

Further Run evidence and boundary/physics measurements are recorded below once the corresponding diagnostic run completes. These categories remain separate from any policy-quality claim.

## Pause-frame interpretation

The opt-in active timeout clock fixed the Run_8995 reporting discrepancy without changing reward or timeout configuration. A fresh fixed-step control records bot/drone transforms and velocities at each Gym pause entry and exit. It establishes whether those actors move *during the wait*; it cannot by itself establish the tick-group ordering of the frame on which the pause is entered. The world still ticks while the individual actors and timer are paused, and `FixedActiveSimulatedSecondsByPair` includes those world ticks. No global physics equivalence is inferred from this control.

Run_8999 (seed 9703, diagnostic fixed TowardGoal) logged **11 pause/resume pairs** over 360 paused world frames. Every bot/drone position and velocity component had maximum entry-to-exit difference **0.0** at the CSV precision. Its one natural GoalReached had 11/11 executed actions, a 5.2667-second active episode and an independent PPO artifact contract PASS. This is direct evidence that the bot and drone did not move while awaiting Python in those intervals; the frame at which pause was entered may already have advanced the actors and is not classified as idle by this test.

Run_9004's first episode demonstrates why physical contact source and terminal category must be separate. A real blocking Floor_1 contact produced `DroneDamageSource source=EnvironmentCollision` and `DroneTerminalSource reason=BotKilledByDrone source=EnvironmentCollision`. The bot was inside the explosion area; there was exactly one terminal notification and the Gym/UE/PPO episode rewards reconcile. The second episode reached the goal. This is **not** a PassiveBotOverlap or DroneCrashed result.

## Rollout boundary rule

`natural_episode_rollout_v1` can cross `n_steps=256` while an episode remains active. Run_9003 crossed 256 in episode 2 and resolved the natural Timeout at cumulative sample 270. It created a 270-sample rollout, then a 135-sample rollout ending with episode 3. GAE and optimizer work began after each natural terminal, with 20 PPO epochs and 80 Adam steps in total. The UE summary, Gym trace, episode CSV and checkpoint agree on **405 executed actions and three completed episodes**, each 65.0000 active simulated seconds. A terminal exactly at sample 256 is a scheduling coincidence, not a requirement for physical gameplay; the deterministic collector unit test covers that ordering. The physical run does not prove that exact coincidence.

## Pilot gate

The v2 pilot matrix remains blocked until source-attributed PassiveBotOverlap and EnvironmentCollision outcomes have been checked through the current bridge, natural terminal rewards reconcile exactly once, and the pause-frame and rollout-boundary limits are documented. Final holdout EpisodeSeeds 19900 and 29900 remain unused. No 300-episode PPO study is authorized here.
