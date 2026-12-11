# DSim experiment performance telemetry

## Scope and implementation

The existing `ADSimSimulationManager::AppendEpisodeSummary()` writes six additional columns for new RunIds. It refuses to append to an existing CSV with a different header and rejects duplicate `(RunId, PairIndex, EpisodeId)` keys in the current process. Telemetry and Q-table save results are checked before the episode row is written. `SaveSucceeded=1` means the expected UE telemetry/Q files were written and the summary row was written; PPO checkpoint saving is handled separately by Python. Errors are logged as `[PerformanceIntegrity]` with category, run, pair and context.

`EpisodeWallSeconds` uses `FPlatformTime::Seconds()` between episode start and finish. `EpisodeDuration` remains the old simulation-time field and is unchanged. `ExecutedActions` uses the Agent's completed-action counter, so unexecuted Python requests are not counted. `ActionsPerSecond` divides by that episode's wall interval. `EpisodeSeed` is the actual scenario seed used by that pair; with an explicit seed base it follows `base + (episode-1)*7919 + pair_index`.

The manager writes `performance_samples.csv` about once per real second. `ProcessCpuPercent` is Unreal process CPU use divided by all logical processors: 100% represents the whole machine, while one fully busy logical core on a 32-core host is about 3.125%. `ProcessRamMB` is Unreal process used physical memory divided by 1,048,576. These values are **per process**, never assigned to individual arenas. `run_summary.json` uses one common Run wall interval for all arenas. Python-controlled PPO runs additionally write `python_performance_samples.csv` and aggregate UE and Python process statistics separately. `psutil` is a new Python dependency.

## Example files

Run_748, pair 1, episode 1 begins with the old CSV columns and then:

```csv
EpisodeWallSeconds,ExecutedActions,ActionsPerSecond,EpisodeSeed,ErrorCount,SaveSucceeded
4.386186,5,1.139943,6101,0,1
```

The example is illustrative of the new column order; the complete row is in `Saved/Experiments/Run_748/Arena_01_TD_Q_Learning/episode_summary.csv`. A Run_752 aggregate excerpt:

```json
{"RunId":752,"ActiveArenaCount":2,"WallSeconds":19.19237,"CompletedEpisodes":6,
 "ExecutedActions":50,"AggregateExecutedActionsPerSecond":2.60520,
 "AverageCpuPercent":10.8620,"AverageRamMB":2159.67,"ErrorCount":0,"Complete":true}
```

PPO Run_751 reached a 32-valid-transition budget. Six completed episode rows contain 29 actions; `UnfinishedEpisodeActions=3` accounts for the live episode when Python stopped UE. The run-wide executed count is **32**, taken from `ExecutedActionPPO.num_timesteps`. `Complete=true` means the Python transition budget and checkpoint completed. `UEManagerReachedEpisodeLimit=false` correctly distinguishes this from the UE manager's episode cap. UE and Python CPU/RAM samples are in separate files and separate JSON objects.

## Smoke results

| Run | Configuration | Episodes | Actions | UE Run wall | Aggregate actions/s | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 747 | 1 arena, 3 episodes | 3 | 20 | 14.386 s | 1.390 | CSV, samples, JSON, Q and telemetry present |
| 748 | 2 arenas, 3 each | 6 | 40 | 15.172 s | 2.636 | Separate pair outputs and seeds |
| 750 | 1 arena, 3 episodes | 3 | 22 | 15.046 s | 1.462 | Sampling cost field present |
| 751 | PPO, Python Bridge, 32 valid steps | 6 completed | 32 | 43.55 s | 0.735 | UE/Python samples and checkpoint present |
| 752 | 2 arenas, 3 each, committed code | 6 | 50 | 19.192 s | 2.605 | `GitSHA=91c895a`, `ErrorCount=0`, complete |

Run_752 has three summary, telemetry and Q JSON files for each of its two pairs. Its per-pair seeds start at 6100 and 6101. The six `(RunId, PairIndex, EpisodeId)` tuples are unique. The aggregate throughput is `50 / 19.192`, rather than the sum of per-episode rates or a denominator made from two arenas' durations. Run_747 episode 1 has `EpisodeDuration=1.3879` simulation seconds and `EpisodeWallSeconds=3.070634` real seconds, demonstrating the distinction. Previous raw runs were left unchanged.

The UE 5.8 Development Editor build passed. UE automation passed 3/3 in `Saved/Logs/DSim_Automation_Performance.log`. Python unit tests passed 13 tests and 8 subtests, including duplicate identities, two-arena arithmetic, absent process samples, and early completion. The PPO smoke did not train a useful policy; it only checked collection and reporting.

## Monitoring cost and limitations

The manager measured 0.0040 seconds inside 15 process-sampling calls in Run_750 (about 0.027% of the 15.046-second UE Run wall interval). Run_752 measured 0.0242 seconds in 19 calls (about 0.126% of 19.192 seconds). This is instrumentation time for the sampling calls, **not** a controlled A/B estimate of total throughput overhead. Python samples use a one-second background thread; its overhead was not separately benchmarked. Startup costs explain why the external `cpp_smoke.py` wall time exceeds UE's `WallSeconds`.

The in-process duplicate set does not prove that a manually reused RunId from an earlier process is safe. The Python runners reject existing RunIds; direct UE launches should also use fresh IDs. A hard crash can prevent `WriteRunSummary()` from executing; surviving CSV and samples must then be treated as incomplete. `ErrorCount` currently covers output failures, schema/identity checks and external-policy termination; it is not a count of every Unreal warning. Separate folders and scenario seeds do not prove Q-table or RNG independence. The short two-pair run confirms separate files and seed values; a dedicated test of internal Q-object identity and RNG streams remains necessary before claiming independence. Legacy tabular exploration still uses global `FMath` RNG.

## Reproduce and plot

From `E:\projects\ds\DSim_ue58_recovery`, choose unused RunIds:

```powershell
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/cpp_smoke.py --run-id 760 --pair-limit 1 --only-pair 0 --difficulty Medium --difficulty-pairs 0 --scenario-seed 6100 --episodes 3 --time-scale 1 --reward-version 2 --stable-cover --save-training
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/cpp_smoke.py --run-id 761 --pair-limit 2 --difficulty Medium --difficulty-pairs 0,1 --scenario-seed 6100 --episodes 3 --time-scale 1 --reward-version 2 --stable-cover --save-training --all-pairs-rl
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/ppo_smoke.py --train-run 762 --train-only --steps 32 --n-steps 16 --time-scale 1 --train-seed 6100
```

For graphs, load `performance_samples.csv` and plot `ElapsedWallSeconds` against `ProcessCpuPercent`, `ProcessRamMB`, `TotalCompletedEpisodes` and `TotalExecutedActions`. For PPO, plot `python_performance_samples.csv` separately; do not sum CPU percentages across processes as an arena metric. Plot per-episode `EpisodeWallSeconds`, `ActionsPerSecond` and outcome from each pair's `episode_summary.csv`. Use `run_summary.json` for throughput comparisons and annotate the pair count and Git/map hashes. For example, `uv run --python 3.12 --no-project --with pandas --with matplotlib -- python -c "import pandas as pd, matplotlib.pyplot as plt; d=pd.read_csv('Saved/Experiments/Run_752/performance_samples.csv'); d.plot(x='ElapsedWallSeconds',y=['ProcessCpuPercent','ProcessRamMB'],subplots=True); plt.show()"`.

Code commits: `f3e0068` (UE per-episode and process telemetry), `91c895a` (Python aggregation and tests), `19e6b5a` (this validation report). This report describes the Automatic Performance Telemetry stage; the later opt-in RNG and parallel benchmark changes are documented separately. No map asset, RL algorithm mathematics, reward schema or StateTree was changed in this stage. No merge or push was performed.
