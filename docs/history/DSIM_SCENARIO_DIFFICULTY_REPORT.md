# DSim scenario difficulty v1

## Scope and implementation

The legacy `/Game/Maps/L_TestMap` asset was not edited for this study. `-DSimDifficulty=Easy|Medium|Hard` applies temporary actor placements to arena 0 after each episode snapshot reset. The scenario base seed is 5000 and episode `n` uses `5000 + (n - 1) * 7919`; an independent stream adds up to 150 cm XY drone jitter. All three profiles retain `SimplePursuit` (mode 1), the existing cover actors, the BT, StateTree, reward rules, and episode timeout. A run without `-DSimDifficulty` retains the legacy placement.

| Profile | Bot start (cm) | Drone offset from legacy (cm) | Goal offset from legacy (cm) | Intended challenge |
|---|---|---|---|---|
| Easy | (-2298, 3482, 72) | (0, 0), plus seeded jitter | (0, 0) | Existing unobstructed direct route |
| Medium | same | (+1000, 0), plus seeded jitter | (0, -1200) for even episode seed, (0, +1200) for odd | Closer pursuit; two reachable goal lanes |
| Hard | same | (+3500, 0), plus seeded jitter | (0, -2200) for even seed, (0, +2200) for odd | Drone starts ahead of bot's direct route |

The profile checks the bot-to-goal navigation path and rejects partial or missing paths. It also checks that the proposed drone XY spawn is at least 500 cm from the bot before applying either offset; `benchmark_policies.py` treats a placement rejection in the UE log as a failed run. All completed profile runs below logged the requested placements without a rejection. The drone's final position, after jitter, is logged per episode. Spawn collision is additionally exercised by each live trajectory; a general collision-free spawn sampler and bitwise physics replay remain future work. `-DSimDifficultyDroneOffsetX=...` allows a controlled offset experiment without changing the map.

## Why TowardGoal dominates the legacy arena

Read-only UE scene audit (`Saved/scene_audit.json`) found arena 0 bot at (-2298, 3482), drone at (-3977, 3611, 538), and goal at (10190, 2680). The bot-to-goal XY distance is about 12,514 cm. The drone begins about 1,636 cm from the bot and behind its travel direction. Among 45 cover actors in the arena bounds, the nearest two are roughly 1,095 and 1,237 cm from the bot; one later cover lies about 117 cm laterally from the direct goal line. `TowardCover` searches the bot's 3,000 cm overlap sphere for a nearby cover and can incur a -0.1 reward if none is found. The direct `TowardGoal` BT task sets a forward point toward the goal; detours give the pursuing drone more time. The reward backend gives +1 for goal, -1 for bot death, +0.4 for drone crash, and -0.2 for timeout, with the existing intermediate BT rewards unchanged.

The baseline telemetry for Run_161 episode 1 shows initial drone distance 1,636 cm and bot finishing near (9675, 2709) after 42 actions. Medium Run_221 episode 1 starts with the drone only about 754 cm from the bot after jitter and ends in bot death after four executed actions. In the same Medium run, episodes 2, 4, 5, and 9 reach the goal after 42–44 actions. This explains the legacy policy gap as a pursuit geometry and travel-time effect, not as evidence that the trained PPO learned a cover strategy.

## Paired preliminary benchmark

Each row is 10 live UE episodes on arena 0. Random samples Gym actions 0/1/2 with Python policy seed 7001; TowardGoal deterministically selects action 0. Every pair used the same ten Unreal episode seeds, 150 cm jitter, and `slomo 10`. Reset observations matched exactly by episode between policies. Rates are fractions of ten episodes. `DroneCrashedRate` and `TimeoutRate` were zero in every row.

| Difficulty / policy | RunId | GoalReachedRate | BotKilledByDroneRate | MeanReward | Mean executed actions | Goal / Cover / Random actions |
|---|---:|---:|---:|---:|---:|---:|
| Easy / Random | 240 | 0/10 | 10/10 | -1.280 | 16.8 | 47 / 67 / 54 |
| Easy / TowardGoal | 241 | 10/10 | 0/10 | 1.826 | 42.5 | 425 / 0 / 0 |
| Medium / Random | 230 | 0/10 | 10/10 | -1.110 | 8.2 | 24 / 31 / 27 |
| Medium / TowardGoal | 221 | 4/10 | 6/10 | 0.472 | 34.7 | 347 / 0 / 0 |
| Hard / Random | 250 | 0/10 | 10/10 | -1.048 | 5.3 | 14 / 21 / 18 |
| Hard / TowardGoal | 251 | 0/10 | 10/10 | -0.914 | 5.4 | 54 / 0 / 0 |

Medium is a new scenario where action selection affects success: TowardGoal reached the goal in 4/10 matched starts while Random reached it in 0/10, and Random survived for fewer actions on average. This is a small exploratory sample, not a calibrated success probability. Hard currently defeats both baselines very quickly; it needs further design before being used as a PPO curriculum. Neither result shows that selecting cover is a useful evasive strategy. No reward parameter was altered to obtain these rates.

## Simulation speed

Medium TowardGoal was repeated for five episodes with the same seeds and exact same initial observations. Run_271 at `slomo 1` achieved 0/5 goals, mean reward -0.548, mean executed length 22.0, and 110 executed actions in 119.41 wall seconds (0.92 actions/s). Run_281 at `slomo 10` achieved 1/5 goals, mean reward -0.064, mean length 28.6, and 143 actions in 23.08 wall seconds (6.20 actions/s). The measured action throughput increased about 6.7x, while deaths and trajectories changed. `slomo` therefore cannot be treated as a behavior-preserving training speed multiplier. Even two `slomo 10` Medium TowardGoal runs, Run_221 and Run_281, differ for some matched episode seeds because asynchronous UE execution and physics are not bitwise deterministic.

## Artifacts and reproduction

Code commits: `3b20df1` (profiles and runner), `ff779cf` (reset blackboard to the restored goal before candidate validation). Pilot report commit: `5357ef2`. UE build succeeded after the fix with `Build.bat DSimEditor Win64 Development -Project=E:\projects\ds\DSim\DSim.uproject -WaitMutex -NoHotReload`; Python bridge suite passed 8/8. Post-fix live Run_291 completed one Medium episode with a validated placement and six executed actions. Source-audit command: `UnrealEditor-Cmd.exe DSim.uproject -run=pythonscript -script=Python/DSimBridge/ue_scene_audit.py -unattended -nullrhi`. Its read-only map export is `Saved/scene_audit.json`.

Run from the repository root with a **new unused RunId** (the runner refuses to overwrite a run):

```powershell
uv run --python 3.12 --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/benchmark_policies.py --first-run 300 --episodes 10 --scenario-seed 5000 --policy-seed 7001 --jitter 150 --difficulty Medium --slomo 10 --policies random toward_goal
```

The first-run value is the Random RunId; TowardGoal uses the next ID. Results are `Saved/Experiments/Run_###/{manifest.json,python_trace.jsonl,benchmark_result.json,Arena_00_episodic_e020/episode_summary.csv,Arena_00_episodic_e020/telemetry_ep_*.csv}` and `Saved/Logs/DSim_Benchmark_###.log`. Manifests record Git SHA, command, seeds, profile, jitter, and policy mode. The runs' manifest HEAD is `5357ef2` because profile implementation was still uncommitted during validation; the exact tested implementation was subsequently committed as `3b20df1`. This provenance gap is explicit, and the raw manifests were not edited. Excluded exploratory runs: Run_191 had a startup policy timeout at `slomo 10` before any action; Run_195 used an overly aggressive early Medium prototype; Run_211 rejected the override spawn; Run_261 completed five Python episodes but its last UE summary row was lost when the process stopped. The benchmark runner now waits for the terminal CSV flush. These runs remain untouched and are not included in the table.

Remaining limits: ten episodes per policy yield wide uncertainty; the goal lane alternates by episode seed, while drone jitter alone does not ensure full trajectory replay; Medium's 4/10 should be repeated at a larger sample before PPO training; Hard may be too severe. This study stops before any further PPO training or arena scaling.
