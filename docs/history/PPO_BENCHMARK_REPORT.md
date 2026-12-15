# DSim PPO validation and benchmark v1

## Audit of Run_122 and Run_123

Run_122 used stochastic PPO actions during 2048 training calls. Its 92 completed episodes had 3 `GoalReached`; two `action_executed=false` terminal steps entered the standard SB3 rollout buffer. The original smoke therefore proves transport and optimization execution, but its learning curve is not a clean PPO training result. Run_123 loaded its checkpoint with deterministic inference and selected `TowardGoal` (Gym action 0) on **all 214 actions**. The five evaluations began with the same seven-value observation, followed only 42–43 decisions, and all reached the goal. The apparent 5/5 success reflects one repeated route under nearly identical initial conditions; it does not demonstrate generalization or that PPO outperforms `TowardGoal`.

`gym_env.py` validates seven finite float32 observations, action IDs, transition ordering and reward totals. A terminal transition includes its final observation and `terminated` for goal/death/crash or `truncated` for timeout. An episode can also end before Unreal accepts the next action. The adapter marks that Gym step `action_executed=false` and returns the pending observation and remaining reward. Standard SB3 treats that as an ordinary sampled action; `ExecutedActionPPO` now excludes it and attributes the terminal reward to the preceding executed action in the same rollout. If attribution is impossible, it stops training rather than using invalid data. The regression test checks the rollout buffer reward and action count.

## Scenario seeds and reproducibility

`PairConfigs.RandomSeed` was previously declared but unused. Controlled scenario RNG is now opt-in: `-DSimControlledSeed` uses that per-pair value; `-DSimScenarioSeed=N` overrides it for the run. Episode seed is `base + (episode_id - 1) * 7919 + pair_index`. Independent Unreal `FRandomStream` instances drive bot random-move points and drone randomized attack offsets. The actual episode seed is logged as `[ScenarioSeed]`. With neither CLI option, legacy calls retain the global RNG path. Python policy sampling has a separate seed.

Run_124 and Run_125 used the same base seed 3001, `slomo 10`, and the same cyclic action policy. Both logged the same ten episode seeds and initial observations, but their rewards and episode lengths differed; episode 8 reached the goal only in Run_124. Run_130 and Run_131 added UE `-Deterministic -FPS=60`: initial observations and seed lists still matched, while rewards and some lengths still differed. Controlled RNG gives repeatable *draws for a fixed call order* and matched initial conditions, but asynchronous BT/WebSocket timing and physics do not yet yield bitwise replay. Paired-seed policy comparisons below must be interpreted with this limit.

Optional `-DSimScenarioJitter=150` applies an XY drone spawn offset from a separate seed-derived stream after each episode reset. This does not change legacy runs. Run_145 had ten distinct start observations; Run_146 with the same base seed 5000 reproduced all ten start observations exactly. Episode lengths still varied between runs. The 150 cm offset was smoke tested on this one arena; it is not a general collision-safe spawn generator.

## First policy benchmark: one repeated initial state

All policies ran for 50 episodes on one arena with base scenario seed 5000 and `slomo 10`. Random and Untrained PPO sampled actions stochastically with Python seed 7001; TowardGoal and Trained PPO used deterministic actions. Trained PPO loaded `Run_122/ppo_model.zip`. The actual UE seed sequence is logged per episode. Initial observations were identical within every policy run, so these 50 episodes test repeated rollouts around one start state, not broad scenario generalization.

| Policy / RunId | Goal | Bot killed | Drone crash | Timeout | Mean reward | Mean executed actions | TowardGoal / Cover / RandomMove |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random / 140 | 2% | 98% | 0% | 0% | −1.190 | 17.80 | 270 / 351 / 269 |
| TowardGoal / 141 | 100% | 0% | 0% | 0% | 1.820 | 42.32 | 2116 / 0 / 0 |
| Untrained PPO / 142 | 0% | 100% | 0% | 0% | −1.236 | 17.76 | 294 / 286 / 308 |
| Trained PPO / 143 | 100% | 0% | 0% | 0% | 1.820 | 42.46 | 2123 / 0 / 0 |

The trained checkpoint simply reproduces TowardGoal in this test. Two terminal `action_executed=false` calls occurred in Untrained PPO; UE action counts exclude them. Files: `Saved/Experiments/Run_140`–`Run_143` (`manifest.json`, `python_trace.jsonl`, `episode_summary.csv`, `benchmark_result.json`) and `Saved/Logs/DSim_Benchmark_140.log`–`143.log`. Run_140's derived result uses an approximate wall time because the original runner failed after writing the raw 50-episode trace; the typo was fixed and other policies completed normally.

## Diversified paired-start benchmark

These runs add `-DSimScenarioJitter=150` and use the same base seed 5000 and Python policy seed 7001. All 50 initial observations are distinct within each run and match **exactly by episode number across all four policies**. UE's asynchronous timing still prevents guaranteed identical trajectories after reset. Run_151 was interrupted at 29/50 and is excluded; TowardGoal was rerun from episode 1 under new RunId 161.

| Policy / RunId | Goal | Bot killed | Drone crash | Timeout | Mean reward | Mean executed actions | TowardGoal / Cover / RandomMove |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random / 150 | 2% | 98% | 0% | 0% | −1.200 | 19.30 | 295 / 377 / 293 |
| TowardGoal / 161 | 100% | 0% | 0% | 0% | 1.819 | 42.62 | 2131 / 0 / 0 |
| Untrained PPO / 162 | 0% | 100% | 0% | 0% | −1.262 | 16.74 | 281 / 266 / 290 |
| Trained PPO / 163 | 100% | 0% | 0% | 0% | 1.821 | 42.60 | 2130 / 0 / 0 |

Random and Untrained PPO sampled stochastically; TowardGoal and Trained PPO acted deterministically. All runs used `slomo 10`. No policy had `DroneCrashed` or `Timeout`. The checkpoint again offers no observed improvement over TowardGoal, because it selects that action exclusively. Raw files and manifests: `Saved/Experiments/Run_150`, `Run_161`–`Run_163`; UE logs: `Saved/Logs/DSim_Benchmark_150.log` and `DSim_Benchmark_161.log`–`163.log`.

## Simulation speed check

Run_134 (`slomo 1`) and Run_135 (`slomo 10`) used identical cyclic actions, base seed 5000, and ten episodes. `slomo 1` produced 177 Gym steps in 181.19 active wall seconds (0.98 steps/s), mean reward −1.048. `slomo 10` produced 183 steps in 21.29 seconds (8.59 steps/s), mean reward −1.144. All episodes ended `BotKilledByDrone`, but terminal observations and per-episode action counts differed. The accelerated setting improves observed collection throughput about 8.8× in this short run and changes trajectories. It is not equivalent to an 8.8× faster PPO learner because optimizer time and policy quality were not compared here.

## Completed PPO pilot: Run_170

The bounded pilot completed **10,240 valid Unreal action transitions**, in five segments of 2,048, without increasing its planned budget. It used `ExecutedActionPPO` with `MlpPolicy`, `n_steps=512`, `batch_size=64`, 10 epochs, learning rate 0.0003, gamma 0.99, GAE lambda 0.95, clip range 0.2, entropy coefficient 0, value coefficient 0.5, maximum gradient norm 0.5, policy seed 42, training scenario seeds 8000/13000/18000/23000/28000, evaluation scenario seed 18000, 150 cm drone jitter, and `slomo 10`. Full settings are in `Saved/Experiments/PPO_Pilot_170/parameters.json`. Training completed 307 episodes with mean reward 0.1053 and mean executed episode length 33.05. All 20 metric updates and checked model parameters/gradients were finite. Six unexecuted terminal actions were excluded from the rollout buffer; `valid_ppo.py` attributes their terminal reward to the preceding executed action in the same rollout and raises if that attribution is impossible. The Python regression test checks this contract.

| Valid steps | Evaluation RunId | GoalReached | Mean reward | Deterministic action distribution (Goal / Cover / Random) |
|---:|---:|---:|---:|---:|
| 2,048 | 171 | 10/10 | 1.806 | 429 / 0 / 0 |
| 4,096 | 173 | 10/10 | 1.824 | 426 / 0 / 0 |
| 6,144 | 175 | 9/10 | 1.556 | 414 / 0 / 0 |
| 8,192 | 180 | 10/10 | 1.828 | 427 / 0 / 0 |
| 10,240 | 179 | 10/10 | 1.822 | 427 / 0 / 0 |

The 8,192-step evaluation Run_177 stopped after 3/10 episodes during an interrupted session. Its raw files remain untouched; complete replacement Run_180 uses the same checkpoint and evaluation seed. Training resumed from `checkpoint_08192.zip`, then completed Run_178 and Run_179. There was no repeat of the first 8,192 steps. The best checkpoint is the 8,192-step model; the final checkpoint is the 10,240-step model.

Stochastic training action counts by consecutive segment were 854/697/497, 1438/435/175, 1789/206/53, 1947/79/22, and 2017/26/5 (Goal/Cover/Random), each summing to 2,048 executed actions. Cover and RandomMove were sampled in training but declined sharply; no deterministic evaluation used either. The pilot therefore learned a strong preference for the already perfect TowardGoal baseline, not evidence of a useful cover strategy. The single evaluation failure at 6,144 steps and non-bitwise repeated outcomes also caution against interpreting small differences in evaluation reward as policy improvement.

Artifacts: `Saved/Experiments/PPO_Pilot_170/{checkpoint_02048.zip,checkpoint_04096.zip,checkpoint_06144.zip,checkpoint_08192.zip,checkpoint_10240.zip,best_model.zip,final_model.zip,train_metrics.jsonl,evaluation_history.json,summary.json,learning_curve.png,training_diagnostics.png,evaluation_goal_rate.png}`; per-run manifests, monitor CSV, evaluation JSON, Python traces, and UE episode summary CSV under `Saved/Experiments/Run_170` through `Run_180`; UE logs `Saved/Logs/DSim_Pilot_170.log` through `DSim_Pilot_180.log` for runs that completed or partially ran. These ignored experiment artifacts were preserved without editing raw records. Run `uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt --with matplotlib Python/DSimBridge/ppo_pilot.py --first-run 170` only in a clean workspace with no existing Run_170 artifacts; the runner refuses to overwrite an existing pilot. The completed pilot must not be rerun.

## Scenario difficulty follow-up

The opt-in Easy/Medium/Hard profiles and their paired live benchmark are documented in `DSIM_SCENARIO_DIFFICULTY_REPORT.md`. On ten seeded episodes per profile at `slomo 10`, TowardGoal reached 10/10 on Easy, 4/10 on Medium, and 0/10 on Hard; Random reached 0/10 on all three. No new PPO training was started. Medium provides the first tested scenario where policy choice changes goal success, while Hard needs further calibration. A five-episode matched Medium comparison found `slomo 1` at 0.92 executed actions/s and `slomo 10` at 6.20 actions/s, with changed terminal outcomes.
