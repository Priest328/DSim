# Cover Navigation v2 and Reward Integrity

## Scope and implementation

This study uses Unreal Engine 5.8 and the existing `/Game/Maps/L_TestMap` asset. The map file was not edited for this work. `CoverTest` is an explicit opt-in difficulty profile applied only through `-DSimDifficultyPairs`; it places the drone beyond the existing south cover lane and selects one of five goal lanes from the episode seed. A complete bot-to-goal path and at least one nearby complete bot-to-cover path are checked before the episode. `CoverTest` rejects drone spawn jitter because the narrow lane produced an immediate drone collision in diagnostic Run_421. Other profiles and legacy behavior remain the default.

Stable cover selection is active for `CoverTest` or explicitly listed `-DSimStableCoverPairs`. The bot agent owns the per-pair target. The BT and observation v2 query the same selector. It scores complete nav paths using length, extra goal detour, and a geometric drone shielding bonus. It retains a valid target during Cover actions, checks its path periodically, clears it when switching away from Cover, and clears all target and reward state at episode start. V2's `cover_between` remains a two-dimensional geometric proxy, not a physical LOS guarantee. V1's seven values and legacy BT behavior remain available.

Reward schema v2 is opt-in with `-DSimRewardSchemaVersion=2 -DSimRewardPairs=0`. Repeated `BTTask_GiveReward` values are suppressed only for v2. Each executed action receives goal-distance progress shaping, capped at ±0.02 per transition; physically reaching a selected cover after a Cover action gives +0.1 once per episode. Terminal rewards remain +1 goal, −1 bot kill, +0.4 drone crash, −0.2 timeout. Schema v1 remains the default. The Python manifest, episode-start message, and Gym info identify the reward schema. Python and Unreal reconcile transition and episode totals.

## Exact legacy reward source

Run_374 reproduced the Medium issue with ten TowardCover episodes, seed base 5000, 150 cm drone jitter, slomo 10, observation v1, and legacy reward schema. Its pair-0 Unreal log has **1,735 executions of `Cover move success` at +0.05** and **158 executions of `Cover move failed` at −0.05**, for only 348 accepted Cover actions. Multiple +0.05 entries occurred at the same bot position and RL step. The positive BT node therefore represented repeated task success, not 1,735 independent cover arrivals. Two episodes timed out; mean episode reward was +7.365 despite 0/10 goals. This is the direct source of the reward accumulation anomaly. Raw Run_374 output was not changed.

## Paired benchmark

All four policies used arena 0, `CoverTest`, reward v2, observation v2, seed base 6100 with `episode_seed = 6100 + 7919 * (episode_id - 1)`, goal lane `(episode_seed % 5 - 2) * 400` cm, no drone jitter, Python Random seed 7001, and `slomo 10`. TowardGoal, TowardCover, and CoverThenGoal are deterministic rules; Random is stochastic. Initial conditions are paired by episode, although UE physics and BT scheduling do not reproduce bitwise. CoverThenGoal uses Cover until a reported physical cover arrival, then Goal. A `cover_reached` event requires crossing within 250 cm of the selected target during a Cover action. All reward and completion values below come from the UE episode summaries and the reconciled Python trace.

| Policy | RunId | Goal | Bot killed | Timeout | Mean / median reward | Mean actions | Goal / Cover / Random actions | Cover arrivals | Mean wall time to first cover | Drone LOS fraction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TowardGoal | 441 | 20/20 | 0/20 | 0/20 | 1.242 / 1.241 | 42.30 | 846 / 0 / 0 | 0 | — | 0.077 |
| TowardCover | 444 | 0/20 | 0/20 | 20/20 | −0.091 / −0.091 | 131.70 | 0 / 2634 / 0 | 20 | 0.305 s | 0.252 |
| Random | 440 | 0/20 | 0/20 | 20/20 | 0.019 / 0.019 | 132.45 | 845 / 944 / 860 | 20 | 2.036 s | 0.382 |
| CoverThenGoal | 446 | 20/20 | 0/20 | 0/20 | 1.342 / 1.341 | 44.00 | 820 / 60 / 0 | 20 | 0.303 s | 0.175 |

`DroneCrashed` was 0/20 for all four policies. The 20 Cover actions generated 20 cover rewards in TowardCover, 20 in Random, and 20 in CoverThenGoal; **zero duplicate cover rewards** were observed. During active Cover actions the target changed zero times in each policy. The overall target-change field in each raw `benchmark_result.json` also counts *prospective* targets in observation while the agent is performing Goal or Random actions; the derived `analysis.json` explicitly separates active Cover changes. The first-cover times are Python wall-clock times at slomo 10, not simulated seconds. LOS fractions pool sampled drone telemetry frames and therefore weigh long episodes more heavily.

![Paired CoverTest outcomes, rewards, drone LOS, and cover arrivals](Saved/Experiments/Cover_440_Analysis/cover_benchmark.png)

The scenario verifies that a chosen cover is reachable, that the bot can arrive without switching and then continue to a reachable goal, and that action choice changes completion: Goal and CoverThenGoal reached the goal, while Cover and Random timed out. It **does not demonstrate a survival advantage from cover**: nobody died, TowardGoal was already 20/20, and TowardGoal had less sampled drone LOS than CoverThenGoal. We therefore do not infer tactical superiority from CoverThenGoal's extra +0.1 reward or from TowardCover's long survival. This map placement is a navigation and reward-integrity test, not yet a strong PPO cover curriculum.

## Before and after on the same Medium starts

Run_374 used the old cover selector and reward v1; Run_484 used sticky cover, v2 observation, and reward v2. Both used the same ten Medium episode seeds (base 5000, 150 cm drone jitter, slomo 10), and the first seven reset observation values matched *exactly* for all ten pairs. The constant TowardCover policy selected the same action in both runs. These are separate UE executions, so physical trajectories are not identical.

| Measure | Before: Run_374 | After: Run_484 |
|---|---:|---:|
| Goal reached | 0/10 | 0/10 |
| Bot killed | 8/10 | 0/10 |
| Timeout | 2/10 | 10/10 |
| Mean reward | +7.365 | −0.091 |
| BT target selections | 1,902 | one retained target per episode |
| Target switches during Cover | 104 | 0 |
| Episodes within 250 cm of selected cover | 2/10 (log proximity) | 10/10 (`cover_reached`) |
| Repeated positive BT reward | 1,735 × +0.05 | 0 |
| One-time cover reward events | unavailable | 10 × +0.1 |

The changed death/timeout split shows that stable cover affects behavior, but Medium drone LOS was 1.0 in the new run, so it does not prove that the cover itself blocked pursuit. A separate Medium CoverThenGoal check (Run_496, same ten seeds) reached the cover 10/10, then reached the goal only 1/10 and was killed 9/10. The historical TowardGoal run's first ten paired episodes reached the goal 2/10 and were killed 8/10. These small, non-bitwise paired samples do not establish that the Cover detour improves success.

## Runtime and regression

- UE 5.8 `DSimEditor Win64 Development` build succeeded after the final C++ changes. Python unit suite passed **9/9**, including v2 reset, finite-value and distance checks, the optional cover event type, and reward-schema propagation.
- Real UE `stable_baselines3.common.env_checker.check_env` passed with v1 in Run_460 and v2 plus reward v2 in Run_461. Both runs also rejected an attempted action after terminal completion. V1 retains seven `float32` features; v2 has thirteen and describes the same selected target as the BT. Reset initializes the per-bot target and reward flags. Python validates finiteness, flag ranges, zero unavailable-cover fields, and distance/delta consistency.
- A two-pair C++ RL smoke (Run_462) wrote both pair summaries and found a `CoverTest` profile only on pair 0. Pair 1 retained its legacy scenario. The per-bot component holds cover and reward state, so pair state is not shared.
- Run_484 logged approximately 394–397 v2 observations and 23 full path queries per long episode, around **0.010 ms mean** and at most **0.220 ms** per observation in the sampled logs. A retained cover is rechecked at most every ten RL steps, while validity and overlap are checked without a path query. These are local machine timings, not a platform guarantee.
- An invalid CoverTest launch with 100 cm drone jitter exited nonzero with the explicit `CoverTest rejects drone spawn jitter` fatal error in `Saved/Logs/DSim_InvalidCover_498.log`; it produced no valid experiment. Diagnostic Run_421 had previously exposed an immediate drone collision after jitter and a reset rejection. Both runs were preserved.
- With the same first seed at `slomo 1`, TowardGoal (Run_471) reached the goal in 42 actions and CoverThenGoal (Run_476) in 46 actions. At `slomo 10`, their corresponding first episodes (Runs 441 and 446) required 43 and 45 actions. CoverThenGoal sampled LOS was 0.456 versus 0.437 for that first fast episode. Measured generation was 0.82–0.84 steps/s at slomo 1 versus roughly 9–10 steps/s in the 20-episode slomo 10 runs. Outcomes were equal in this tiny control; trajectories and step counts were not identical.

## Artifacts, commits, and reproduction

The completed policy runs contain `manifest.json`, `python_trace.jsonl`, `benchmark_result.json`, UE episode summary CSV, drone telemetry CSV, and a copied `unreal.log` for runs created by the updated runner. The original UE logs remain under `Saved/Logs`; diagnostic Run_374 uses `Saved/Logs/DSim_Benchmark_374.log`. Main raw runs are `Saved/Experiments/Run_440`, `Run_441`, `Run_444`, `Run_446`; before/after runs are `Run_374`, `Run_484`, `Run_496`; regression runs are `Run_460`, `Run_461`, `Run_462`; slomo control runs are `Run_471`, `Run_476`. Derived data and chart are `Saved/Experiments/Cover_440_Analysis/{analysis.json,cover_benchmark.png}`. The failed startup runs `Run_386`, `Run_421`, and `Run_431` were not overwritten. The map and all older experiment outputs remain unchanged.

Commits: `a3381d5` (reward audit), `3da11d6` (stable cover and reward v2), `3937bd7` (bounded path checks and regression), `a498b39` (spawn validation), `400bc46` (performance and benchmark tooling). The Run_440–446 manifests record `a498b39`, the exact built revision for those runs. Later diagnostics and tests use `400bc46`. The final report commit is listed in the repository history.

From the repository root, using unused RunIds:

```powershell
& 'E:\UE\UE_5.8\Engine\Build\BatchFiles\Build.bat' DSimEditor Win64 Development '-Project=E:\projects\ds\DSim\DSim.uproject' -WaitMutex -NoHotReload
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py' -v
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/benchmark_policies.py --first-run 540 --episodes 20 --scenario-seed 6100 --jitter 0 --difficulty CoverTest --observation-version 2 --reward-version 2 --slomo 10 --policies toward_goal toward_cover random cover_then_goal
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt --with matplotlib python Python/DSimBridge/analyze_cover.py --first-run 540 --output Saved/Experiments/Cover_540_Analysis
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/live_integration.py --run-id 560 --episodes 1 --time-scale 10 --scenario-seed 6100 --difficulty CoverTest --observation-version 2 --reward-version 2 --check-env
uv run --python 3.12 python Python/DSimBridge/cpp_smoke.py --run-id 561 --pair-limit 2 --difficulty CoverTest --difficulty-pairs 0 --scenario-seed 6100
```

With `--first-run 540`, policy RunIds are 541 (Goal), 544 (Cover), 540 (Random), and 546 (CoverThenGoal). The benchmark refuses existing run directories. For a direct Medium before/after repeat, run TowardCover once with legacy v1 flags and once with `--stable-cover --reward-version 2 --observation-version 2`, using the same seed and jitter and different unused RunIds.

## Remaining limitation

The historical geometry and this CoverTest placement do not show cover improving goal success over direct movement. A separate small test level with a narrow, verified occlusion corridor and an intercepting drone spawn is the smallest credible next scenario change. It should preserve the original map, keep the same reward v2 and cover selector, verify reachable bot/goal/cover paths and spawn collision, and be benchmarked on paired seeds before any PPO run. An immediate terminal during reset after an invalid spawn still surfaces as a bridge error, as seen in diagnostic Run_421; the explicit CoverTest jitter rejection prevents that particular invalid placement from entering a benchmark. These are open follow-up items, not evidence that PPO is ready to train on cover use.

No PPO training was started.
