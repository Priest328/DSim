# DSim PPO validation and benchmark v1

## Audit of Run_122 and Run_123

Run_122 used stochastic PPO actions during 2048 training calls. Its 92 completed episodes had 3 `GoalReached`; two `action_executed=false` terminal steps entered the standard SB3 rollout buffer. The original smoke therefore proves transport and optimization execution, but its learning curve is not a clean PPO training result. Run_123 loaded its checkpoint with deterministic inference and selected `TowardGoal` (Gym action 0) on **all 214 actions**. The five evaluations began with the same seven-value observation, followed only 42–43 decisions, and all reached the goal. The apparent 5/5 success reflects one repeated route under nearly identical initial conditions; it does not demonstrate generalization or that PPO outperforms `TowardGoal`.

`gym_env.py` validates seven finite float32 observations, action IDs, transition ordering and reward totals. A terminal transition includes its final observation and `terminated` for goal/death/crash or `truncated` for timeout. An episode can also end before Unreal accepts the next action. The adapter marks that Gym step `action_executed=false` and returns the pending observation and remaining reward. Standard SB3 treats that as an ordinary sampled action; `ExecutedActionPPO` now excludes it and attributes the terminal reward to the preceding executed action in the same rollout. If attribution is impossible, it stops training rather than using invalid data. The regression test checks the rollout buffer reward and action count.

## Scenario seeds and reproducibility

`PairConfigs.RandomSeed` was previously declared but unused. Controlled scenario RNG is now opt-in: `-DSimControlledSeed` uses that per-pair value; `-DSimScenarioSeed=N` overrides it for the run. Episode seed is `base + (episode_id - 1) * 7919 + pair_index`. Independent Unreal `FRandomStream` instances drive bot random-move points and drone randomized attack offsets. The actual episode seed is logged as `[ScenarioSeed]`. With neither CLI option, legacy calls retain the global RNG path. Python policy sampling has a separate seed.

Run_124 and Run_125 used the same base seed 3001, `slomo 10`, and the same cyclic action policy. Both logged the same ten episode seeds and initial observations, but their rewards and episode lengths differed; episode 8 reached the goal only in Run_124. Run_130 and Run_131 added UE `-Deterministic -FPS=60`: initial observations and seed lists still matched, while rewards and some lengths still differed. Controlled RNG gives repeatable *draws for a fixed call order* and matched initial conditions, but asynchronous BT/WebSocket timing and physics do not yet yield bitwise replay. Paired-seed policy comparisons below must be interpreted with this limit.

## Benchmark and pilot training

Pending. Results will be added after the policy evaluations, `slomo` comparison, and one bounded 10k–20k-step pilot.
