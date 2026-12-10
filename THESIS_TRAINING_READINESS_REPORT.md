# DSim thesis training release candidate: final preflight

**Status: NOT READY FOR FINAL TRAINING.** This report describes the clean `thesis-training-rc` worktree at `E:\projects\ds\DSim_ue58_recovery`. No final training, merge or push was performed. The original dirty worktree at `E:\projects\ds\DSim` was not changed. The config `Python/DSimBridge/configs/thesis_final_v1.json` remains `preflight_pending`, so the CLI rejects `train`.

## Code and fixed geometry

| Item | Value |
| --- | --- |
| Branch | `thesis-training-rc`, based on `ue58-drone-baseline` |
| Verified implementation commits | `325ac72` PPO boundary regression; `43dfd21` stable cover and episode cap; `101d319` frozen tabular evaluation; `349d3c7` runner/config |
| UE | 5.8; `DSimEditor Win64 Development` |
| Map | Git `/Game/Maps/L_TestMap`, SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7` |
| Scenario | Medium, explicit pair list, `slomo 1`, Reward Schema v2 |
| PPO | Observation v2 (13 floats), `ExecutedActionPPO`, `MlpPolicy`, 256-step rollouts |
| C++ policies | Episodic Q, TD Q, SARSA, Double Q; TwoD discretized state |
| Seeds | Training 6100 and 16100; evaluation 9900 and 19900; episode seed `base + (episode-1)*7919 + pair_index` |

The Git map differs from the original worktree's uncommitted map. Old Run_012/170 results cannot be treated as this release's data. The current map has three configured pairs, not eight. Pair 0 can opt into Double Q without creating a fourth arena.

## Release gates and evidence

| Gate | Result | Evidence |
| --- | --- | --- |
| UE 5.8 build | PASS | UBT `DSimEditor Win64 Development` after frozen evaluation changes |
| UE automation | PASS, 3/3 | `Saved/Logs/DSim_Automation_Final.log`: Agent Lifecycle, Bridge StaleReply, Drone NavigationGeometry |
| Python unit suite | PASS, 10 tests + 8 subtests | `pytest Python/DSimBridge -q`; includes PPO rollout boundary regression |
| Real Gymnasium `check_env` | PASS for v1/v2; v2 with stable cover | Run_717, Run_718, Run_737 |
| PPO 1,024 valid transitions | PASS with stable cover | Run_744, 1,024 executed steps, 187 completed episodes, no NaN/Inf, 1,104.7 s |
| PPO checkpoint load, independent evaluation | PASS | Run_744 final and intermediate 512/1024 checkpoints; Run_745 separate evaluation process, 2 episodes, no `learn()` |
| Four C++ training algorithms | PASS, short smoke | Run_719 Double Q, Run_720 Episodic Q, Run_722 SARSA, Run_723 TD Q; 3 episodes each, fresh Q state and readable per-episode JSON |
| Frozen tabular evaluation | PASS, short smoke | Runs 739-742, 3 episodes each, source Q hashes identical before/after, no new Q JSON |
| Two parallel pairs | PASS, 3 episodes each | Run_746 on final code, same Episodic Q backend, 41 total actions, independent summary, telemetry and Q JSON; Medium and Reward v2 on both |
| Three or eight parallel pairs | NOT VERIFIED | Clean map has three configured pairs; eight is unsupported |
| Same effective terminal reward values for all five policies | NOT VERIFIED | Agent applies Reward v2 to all, but tabular terminal values come from instanced algorithm assets |
| Fully seeded tabular learning RNG | FAIL | Four policies use global `FMath::FRand/RandRange`; scenario seed does not control exploration or Double-Q table selection |
| Stable cover target on Medium | NOT VERIFIED | Run_737 selected `target=None` during the short live check; source uses shared selector, but no reachable target was observed |
| Beyond 500 episodes in one PPO process | NOT VERIFIED LIVE | Opt-in exact episode limit now derives from requested step budget; Run_735 crossed episode 100, but not 500 |
| RunId overwrite rejection | PASS | Runner rejects an existing RunId before spawning UE |

Run_735 used Medium, `slomo 1`, Observation v2 and Reward v2. Its `training_summary.json` records `environment_steps=valid_executed_steps=1024`, `unexecuted_actions_excluded_by_collector=0`, finite observations/rewards/weights and `completed_episodes=186`. Its zero invalid-action count means live exclusion was **not** exercised there. `test_valid_ppo.py` verifies exclusion and terminal reward attribution within a rollout. The new boundary regression requires an explicit error if an unexecuted terminal arrives on the first step of the next rollout; training must not silently corrupt the buffer. This is safe failure, not seamless recovery.

Run_744 repeated the 1,024-step smoke with `-DSimStableCoverPairs=0` and a dynamic exact episode cap of 1,044. It completed 1,024/1,024 valid steps, 187 episodes and finite observations, rewards and model parameters in 1,104.7 seconds (0.927 executed actions/s). `ppo_intermediate_512_steps.zip`, `ppo_intermediate_1024_steps.zip` and `ppo_model.zip` exist. No `reset_rejected` occurred. The separate Run_745 loaded the final checkpoint and evaluated without updating it: both seeded episodes ended in BotKilledByDrone, 12/12 selected actions were TowardGoal, mean reward -0.98175. This is a loader/contract check, not a quality estimate. Run_743 was interrupted after a partial raw trace and remains untouched.

Run_733 failed at episode 100 with `reset_rejected`: the map cap of 100 had overridden the runner's 500. The opt-in `-DSimExactEpisodeLimit` preserves legacy defaults and now uses the requested PPO steps plus 20 as a conservative cap. The 1,024-step run proves reset beyond episode 100. Reset beyond 500 still needs a controlled live check before claiming it.

Run_746 used the same Episodic Q backend on two Medium pairs with stable cover and Reward v2. Pair 0 completed 3 episodes, 19 actions and saved 3 Q JSON files; pair 1 completed 3 episodes, 22 actions and saved 3 separate Q JSON files. Aggregate throughput was 41 actions / 23.141 seconds = 1.77 actions/s and 0.259 episodes/s. The run has separate CSV and telemetry folders. This checks isolation and throughput for two pairs, not comparative algorithm quality.

## Frozen tabular evaluation

`-DSimEvaluationOnly -DSimEvaluationTable=<existing JSON> -DSimOnlyPair=<pair>` loads the table or fails explicitly. It sets epsilon to zero, skips Q updates and decay, skips all Q saving, and uses TowardGoal on an unseen discretized state. The training algorithm equations were not changed. The four short runs used evaluation seed base 9900, Medium, Reward v2, stable cover and `slomo 1`. They load earlier short-smoke tables trained under different conditions, so their policy outcomes are **not** quality estimates.

| Run | Policy | Episodes | Executed actions | Input Q hash unchanged | New Q JSON |
| --- | --- | ---: | ---: | --- | --- |
| 739 | TD Q | 3 | 30 | Yes | 0 |
| 740 | SARSA | 3 | 19 | Yes | 0 |
| 741 | Double Q | 3 | 15 | Yes | 0 |
| 742 | Episodic Q | 3 | 14 | Yes | 0 |

All 12 episodes ended in BotKilledByDrone. Each run has a manifest, `run_metrics.json`, CSV, telemetry and UE log. The source Q JSON remains in Runs 719/720/722/723; never edit these raw files. Run_738 was an earlier Episodic evaluation before the explicit Q-load success log was added. It completed three episodes and left its input hash unchanged; Run_742 supersedes that load check.

## Limits relevant to final comparison

- Stable-cover opt-in makes `TowardCover` and Observation v2 use the same selector in code. The live Medium smoke did not find a reachable cover target (`target=None`), so this run does not demonstrate useful cover or matching non-null target identity. Do not claim a tactical-cover effect.
- Reward v2 shaping is in the shared Agent component for Python and C++ backends. C++ terminal rewards are also read from each algorithm's instanced config. Until effective values are exported and compared, use GoalReachedRate as the primary quality metric and do not compare absolute rewards as identical scales.
- The map SHA pins instanced algorithm configuration, but the numerical hyperparameters are not yet exported to the experiment manifest. The config records this limitation. Global tabular RNG prevents full training reproducibility even with identical scenario seeds. A per-pair seeded stream is possible but requires code and regression work; legacy behavior should remain the default.
- A controller `ensure` during map startup and StateTree initial-state errors for disabled drones appear in short-run logs. They did not stop the verified episodes, but should be resolved or scoped before interpreting broader multi-arena results.
- `slomo 10` changed physics and previously produced Floor collision. Use `slomo 1`. Full gameplay obstacle bypass has not been validated; the geometry automation checks path selection only.
- There is no verified safe resume. The CLI refuses RunId reuse. Checkpoint availability alone does not establish optimizer and environment resume correctness.

## Throughput and resource implications

Frozen evaluation at `slomo 1` measured 14-30 actions in roughly 19-27 seconds per three-episode run (0.73-1.10 executed actions/s). PPO Run_744 measured 1,024 executed steps in 1,104.7 seconds (0.927 steps/s), with one UE process using about 2.65 GB working set and Python about 0.36 GB at a sampled point. Overall CPU load sampled at 53-66%. The UE log was about 108 MB near 512 steps, while 103 episode telemetry CSVs totalled about 0.27 MB. Extrapolation to 20,480 steps suggests roughly 6.1 hours and several GB of UE logs **per PPO seed** at this speed; startup, policy evolution and logging rate may change this. These are planning estimates, not measured long-run costs. A smaller balanced matrix should be considered before freezing the budget; do not silently reduce the planned matrix.

## Reproduction and preservation

Build with:

```powershell
& 'E:\UE\UE_5.8\Engine\Build\BatchFiles\Build.bat' DSimEditor Win64 Development '-Project=E:\projects\ds\DSim_ue58_recovery\DSim.uproject' -WaitMutex -NoHotReload
uv run --python 3.12 --no-project --with pytest --with-requirements Python/DSimBridge/requirements.txt pytest Python/DSimBridge -q
```

Use the proposed command matrix in `THESIS_FINAL_EXPERIMENT_PLAN.md` only after a frozen config is reviewed. Preserve Git SHA, map asset and hash, config hash, all manifests, UE/Python logs, episode summary/telemetry, Q JSON, PPO checkpoints/monitor/traces, run metrics and exact dependency versions for the thesis. The release worktree must be clean before final runs. Do not merge or push this branch automatically.
