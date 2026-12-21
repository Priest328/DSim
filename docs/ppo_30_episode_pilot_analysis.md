# PPO Tactical Medium V2: bounded 30-natural-episode pilot

## Predeclared protocol and status

The physical-terminal runtime gate passed on clean source `2a0c36002b4bc071ce074da0f1de09d7342a6f42`: Run_9104 bot-free EnvironmentCollision → DroneCrashed and Run_9105 post-dive PassiveBotOverlap → BotKilledByDrone. Exact terminal at PPO sample 256 is unit-tested; actual UE Run_9003 crossed 256 and resolved its natural terminal at 270. The 65-second active simulated clock and clean two-natural-episode smoke were previously validated. See [ppo_final_runtime_gate.md](ppo_final_runtime_gate.md).

The pilot matrix is `Python/DSimBridge/configs/ppo_tactical_30_natural_v2.json`, SHA-256 `16D85E7A3E088137F29416B8DB0447AE87217DFF0D31FBAD6DB40BD7F12E8CA3`. It supersedes v1 because Run_8998 exposed seed 13020 to diagnostics. Training seeds are **13023, 13021, 13022**, paired to RunIds **9000, 9001, 9002**. All use one physical arena, TacticalMediumV2_LateralHornbeam on the unchanged `L_TestMap`, fixed 60 Hz paced, 30 naturally completed episodes, α/Q formulas unchanged, PPO `MlpPolicy` 64×64 Tanh, `n_steps=256`, batch 64, 10 epochs, γ=0.99, λ=0.95, learning rate 0.0003, clip 0.2, CPU, Observation v2 and Reward v2. Checkpoints are episodes **0, 10, 30**. The first 30-episode training run has not yet been verified in this document.

Development evaluation EpisodeSeeds: **9720, 9721, 9722, 9730, 9820**. Reserved holdout EpisodeSeeds **19900 and 29900** remain unused. Each checkpoint is to be evaluated deterministically with no optimizer updates; the checkpoint SHA-256 before/after inference must match. Evaluation RunIds follow the matrix formula `9010 + 15*training_seed_index + 5*checkpoint_index + development_seed_index`. Pilot data must not be mixed with physical diagnostic RunIds 9009/9100–9105, or earlier PPO development Runs.

## Acceptance and interpretation

Every training Run must have UE `Complete=true`, `ErrorCount=0`, exactly 30 natural episodes, exact executed/finalized transition reconciliation, no unassigned terminal reward, finite rewards/observations, checkpoints 0/10/30 with recorded parameter hashes and PPO optimizer counters. A failing Run stops the remaining queue; an interrupted Run remains incomplete and is not silently resumed because exact UE/PPO process state is not restored by the model checkpoint.

Per training seed and checkpoint, report outcomes, return, simulated duration, action counts, cumulative executed transitions, PPO rollout samples, optimizer epochs/steps and policy hash. Compare frozen results with matching-scenario Q v1/v2 and scripted controls only when map, scenario, clock, attack and evaluation-seed contracts match. Development success rates have an empty-Q ceiling, so the pilot cannot establish PPO superiority from GoalReached alone. Training seeds, rather than episodes within one model, are the independent units for uncertainty.

## Results

Pending sequential training and frozen development evaluation. No 300-episode PPO study is authorized.
