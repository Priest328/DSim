# Medium PPO readiness and cover validation

## Decision

**Do not start a new PPO pilot on the current Medium scenario.** Selecting cover sometimes interrupts drone line of sight or prolongs survival, but the cover policies did not improve goal success over TowardGoal in 20 paired starts. Repeated intermediate BT rewards in timeout episodes make their mean reward misleading. Training on this reward signal could favor staying alive and collecting repeated cover rewards instead of reaching the goal. The reward and drone behavior were not changed during this study.

## Experimental setup and policy comparison

All policies ran on `/Game/Maps/L_TestMap`, arena 0, `-DSimDifficulty=Medium -DSimDifficultyPairs=0`, `-DSimScenarioSeed=5000`, `-DSimScenarioJitter=150`, `slomo 10`, and observation **v1**. Episode seed is `5000 + (episode_id - 1) * 7919`; Python Random used seed 7001. The 20 initial seven-component observations match exactly by episode across all five runs. Unreal physics and asynchronous BT timing remain non-bitwise deterministic, so paired starts do not imply paired trajectories. TowardGoal and TowardCover are deterministic constant actions; Random is stochastic; the heuristic is deterministic at a 1200 cm XY drone distance threshold; trained PPO loads `Saved/Experiments/PPO_Pilot_170/final_model.zip` and uses deterministic inference without training.

| Policy | RunId | GoalReached | BotKilledByDrone | Timeout | Mean reward | Median reward | Mean executed actions | Goal / Cover / Random actions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TowardGoal | 301 | 5/20 | 15/20 | 0/20 | 0.140 | -0.340 | 33.65 | 673 / 0 / 0 |
| TowardCover | 304 | 0/20 | 17/20 | 3/20 | 5.840 | -1.000 | 29.40 | 0 / 588 / 0 |
| Random | 300 | 1/20 | 19/20 | 0/20 | -1.035 | -1.090 | 11.55 | 66 / 99 / 66 |
| Cover if drone <1200 cm, else goal | 305 | 3/20 | 14/20 | 3/20 | 5.583 | -1.000 | 35.05 | 76 / 625 / 0 |
| Run_170 final PPO | 303 | 4/20 | 16/20 | 0/20 | -0.029 | -0.450 | 30.60 | 612 / 0 / 0 |

`DroneCrashed` was 0/20 for every policy. Run_170 PPO selected TowardGoal exclusively, as in its earlier evaluation. This sample is exploratory; the 5/20 versus 3/20 goal difference is not a precise estimate of policy performance.

![Paired Medium policy outcomes, reward, selected cover approach, and drone line of sight](Saved/Experiments/Medium_300_Analysis_v2/medium_policy_diagnostics.png)

## TowardCover behavior and real cover use

`BTTask_FindNearestCover` obtains overlapping `ADSimCoverActor` instances from a sphere of radius 3000 cm. It first picks the nearest actor center, then walks the overlap list and may replace that choice with a **farther** cover whose goal distance is lower. It updates the distance used for subsequent replacements. It does not check path reachability, drone line of sight, or whether the cover lies between bot and drone. The actor collision bounds can overlap the sphere while its center is farther than 3000 cm: the pair-0 audit saw selected centers up to 3538 cm away. No selected-cover request reported an empty overlap set for pair 0.

The pair-0 UE logs show 3141 cover target selections for 588 TowardCover actions, with 213 target changes and an average 8.7 distinct selected target names per episode. The first selected cover was **never approached within 300 cm**; its closest approach averaged about 2204 cm. Across all targets selected later, only four of 20 TowardCover episodes approached any selected cover center within 300 cm. Repeated BT evaluations and changing targets therefore account for much of the action's extra movement. The observation-based drone distance changed by a mean **-2 cm per executed TowardCover action** (negative means closer), so cover movement did not consistently open distance from the drone. The bot still made mean goal-distance progress of 115 cm per Cover action because the selected cover list often shifts toward the goal; that progress was not enough for a goal completion.

Drone telemetry shows line of sight in 99.8% of TowardGoal frames and 66.4% of TowardCover frames. This pooled Cover fraction is dominated by the three long timeout episodes. **All 17 Cover death episodes had line of sight in every sampled frame**; two timeout episodes had line of sight for only 28–29% of frames, while the third had 98.8%. Thus existing cover geometry can obstruct pursuit in some trajectories, but a TowardCover action does not reliably reach protective geometry or convert that obstruction into reaching the goal. The heuristic's pooled line-of-sight fraction was 99.0% and its goal rate was below TowardGoal's.

The three TowardCover timeouts returned 45.50, 44.80, and 43.50 reward; the three heuristic timeouts returned about 40–41. Their Python traces contain hundreds of positive step rewards (280 Cover, 278 heuristic above 0.1). `BTTask_GiveReward` repeatedly credits active agents; the observed roughly 0.4–0.6 reward on many later Cover steps is consistent with repeated intermediate reward execution. The timeout terminal reward is only -0.2. These large totals are a **reward accumulation anomaly**, not goal success. No raw CSV, trace, or UE log was edited, and no reward constant was changed. The `cover_target_selections` field in the original `benchmark_result.json` files counted BT logs from other arena bots as well; the derived `analysis.json` explicitly filters `BP_ThirdPersonCharacter_C_1` for pair 0. The comparison table uses the raw UE episode summaries for terminal outcomes, rewards, lengths, and executed action counts.

## Observation sufficiency and versioning

The seven v1 float32 values are goal XY delta, drone XY delta, bot XY velocity, and drone-valid flag, with fixed scales 10000/1000/1. They omit cover availability, distance, direction, and occlusion. Moreover, goal lane changes by seed, so v1 does not uniquely expose which cover the BT will select. V1 is insufficient to learn a deliberate cover decision from current state alone.

Observation **v2 is opt-in** through per-pair `ObservationVersion=2` or `-DSimObservationVersion=2`; default remains v1. The WebSocket protocol remains version 1 while `schema_version` distinguishes observation layouts. V2 appends six float32 features: `cover_dx`, `cover_dy`, `cover_distance`, `cover_available`, `drone_distance`, and `cover_between`. The cover is the nearest overlapping cover with a complete navigation path; unavailable cover fields are zero. XY and distance fields use centimeters divided by 10000; availability and between are 0/1. `cover_between` is a geometric proxy based on the nearest cover's bounds and the bot-to-drone XY segment, **not a guarantee of blocked line of sight**. The BT may select a different, farther cover than the v2 nearest-cover features describe. Before training with v2, align the target selection rule or expose the actual chosen target.

Python checks exact feature order, shape (7 for v1, 13 for v2), float32, finite values, flag bounds, zero values for unavailable covers, and distance consistency with XY deltas. The features are fixed-scale rather than clipped to [-1, 1]: the v2 live reset goal delta X was 1.2488 for a 12,488 cm offset, which is expected. Run_331 produced 44 finite 13-value observations across two live episodes, including valid reset values and cover availability. Real UE `stable_baselines3.common.env_checker.check_env` passed in Run_360, followed by a terminal episode and rejection of a post-terminal step. The final Run_170 checkpoint loaded and executed two v1 live episodes in Run_343, confirming the old seven-value model path still works.

## Scenario isolation and invalid placements

`-DSimDifficultyPairs=0` is now required with `-DSimDifficulty=Medium`; a profile acts only on listed pair indices. A two-pair C++ regression smoke, Run_350, wrote one summary per pair and logged Medium application only for pair 0. The same restriction applies to opt-in drone spawn jitter and CLI observation-version override. Invalid profile names, missing or invalid pair lists, missing actors, unreachable goals, and rejected spawn placements fail visibly rather than falling back to legacy geometry. Deliberate invalid drone offset `-DSimDifficultyDroneOffsetX=1400` exited UE with code 1 and `[ScenarioDifficulty] Rejected drone spawn too close to bot` in `Saved/Logs/DSim_InvalidSpawn_351.log`; that run produced no valid experimental episode. The map asset was not edited.

## Tests, artifacts, and reproduction

UE 5.8 `DSimEditor Win64 Development` build: succeeded. Python unit suite: **9/9 passed**, including v2 reset and NaN/distance checks. Live v2: Run_331; live v1 checkpoint compatibility: Run_343; C++ pair-scope smoke: Run_350; real v2 `check_env`: Run_360. Code commits: `871ebbb` (paired policy audit and explicit difficulty pairs), `0013b68` (v2 schema and regression tools). Benchmark manifests record HEAD `3178d3a`, and v2 validation manifests record `871ebbb`, because those experiments ran before their code changes were committed; these provenance gaps are recorded without rewriting raw manifests.

Raw per-run artifacts: `Saved/Experiments/Run_300`, `301`, `303`, `304`, `305` (`manifest.json`, `python_trace.jsonl`, `benchmark_result.json`, arena episode summary CSV and telemetry CSV); UE logs `Saved/Logs/DSim_Benchmark_300.log`, `301.log`, `303.log`, `304.log`, and `305.log`. Derived data and graph: `Saved/Experiments/Medium_300_Analysis_v2/{analysis.json,medium_policy_diagnostics.png}`. Observation checks: `Saved/Experiments/Run_331`, `Run_343`, `Run_360`; C++ smoke: `Run_350`; invalid-placement log: `Saved/Logs/DSim_InvalidSpawn_351.log`. PPO checkpoint used: `Saved/Experiments/PPO_Pilot_170/final_model.zip`. All raw experiment files were preserved as written.

To repeat with new unused IDs, run from the repository root:

```powershell
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/benchmark_policies.py --first-run 400 --episodes 20 --scenario-seed 5000 --policy-seed 7001 --jitter 150 --difficulty Medium --slomo 10 --checkpoint Saved/Experiments/PPO_Pilot_170/final_model.zip --policies toward_goal toward_cover random cover_heuristic trained_ppo
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt --with matplotlib Python/DSimBridge/analyze_medium.py --first-run 400 --output Saved/Experiments/Medium_400_Analysis
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/live_integration.py --run-id 460 --episodes 1 --time-scale 10 --scenario-seed 5000 --jitter 150 --difficulty Medium --observation-version 2 --check-env
uv run --python 3.12 Python/DSimBridge/cpp_smoke.py --run-id 470 --pair-limit 2 --difficulty Medium --difficulty-pairs 0
```

The benchmark maps those policies to RunIds 401, 404, 400, 405, and 403 respectively. The runner refuses to overwrite an existing RunId.

## Smallest next scenario correction

Keep the current Medium profile and historical map intact. Define a separate opt-in cover test profile using an existing reachable cover placed between the bot and the drone's intercept route, with a modest detour to the goal. Validate bot, drone, goal, cover path, and initial line of sight before each run. In that profile, make TowardCover commit to one reachable protective target until it is reached or invalidated; otherwise the current BT repeatedly changes targets before arriving. Re-run paired baselines, including a short Cover-then-Goal policy, before deciding whether the intermediate reward path needs correction and whether v2 PPO training is meaningful. This report stops before new PPO training, large runs, or arena parallelization.
