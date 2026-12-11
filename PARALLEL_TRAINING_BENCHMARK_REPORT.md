# DSim parallel training benchmark: one versus two arenas

## Configuration and provenance

Branch `thesis-training-rc`; implementation commit `29f72663ec1bd8df298d0c2ff97b1fa704df84eb`. UE 5.8, `DSimEditor Win64 Development`, Git map `/Game/Maps/L_TestMap` SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7`. No historical map asset was changed. All ten primary runs used the same committed C++ code, Episodic Q (`-DSimAllPairsRL`), fresh Q state, Medium, Reward v2, stable cover, `slomo 1`, Q save after every episode, `-DSimSeedTrainingRng`, and `-DSimParallelSeedInterleave`. The opt-in switches leave legacy behavior unchanged.

For each paired repeat, configuration A ran **one arena × 10 episodes** and configuration B ran **two arenas × 5 episodes each**. Thus each run completed 10 episodes. Seed bases were 6100, 106100, 206100, 306100 and 406100. Interleaving assigns the same ten scenario seed values across A and B; the analyzer verified the sorted seed sets pairwise. The pair-specific training random streams use independently seeded `FRandomStream`s. The map contains separate arena placements, and UE physics is not bitwise reproducible, so equal seeds do not imply identical action counts or trajectories.

## Agent independence

The new UE automation `DSim.Agent.ParallelIsolation` passed. It constructs two concrete RL components under different actors, verifies distinct object/owner identities, unchanged reward/action counters in the other component, equal replay for the same seeded stream, and isolation when random draws are interleaved. The existing Lifecycle, StaleReply and NavigationGeometry automation tests also passed (4/4 total; `Saved/Logs/DSim_Automation_Parallel_Final.log`). Source inspection found per-component Q storage (`RLData2D`, TD/SARSA `QTable`, Double-Q `QData`), rather than static shared tables. Each live arena wrote its own episode summary, telemetry and per-episode Q JSON. In Run_761 the two final Q JSON SHA-256 hashes differ: arena 0 `137d4d73...a1c6a68d`, arena 1 `cb9ff731...4ca1866`.

All four tabular algorithms previously drew exploration randomness from global `FMath::FRand/RandRange`; Double Q also used it to select the updated table. Consequently, arena execution order **could** alter their random choices. The opt-in `-DSimSeedTrainingRng` now routes those draws through a stream owned by each algorithm component. The automation verifies stream replay/isolation. This does not make Unreal physics trajectories bitwise deterministic, nor does the short test prove every internal Q update is isolated under every timing interleaving. The benchmark's separate objects and Q files provide additional evidence, not a proof of causal noninterference.

## Primary measurements

`Wall` is the common UE Run interval in `run_summary.json`; `Launch/teardown` is external harness wall minus that interval. Throughput divides total actions or episodes across all arenas by **one** Run wall interval. CPU% is UE process use normalized to all 32 logical processors. RAM is UE process physical memory, not per arena.

| Repeat | 1-arena Run | Wall s | Actions | Actions/s | 2-arena Run | Wall s | Actions | Actions/s | Speedup | Efficiency |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 760 | 50.526 | 71 | 1.405 | 761 | 27.919 | 81 | 2.901 | 1.810 | 0.905 |
| 2 | 762 | 51.250 | 78 | 1.522 | 763 | 26.491 | 72 | 2.718 | 1.935 | 0.967 |
| 3 | 764 | 52.730 | 77 | 1.460 | 765 | 32.546 | 93 | 2.857 | 1.620 | 0.810 |
| 4 | 766 | 54.770 | 80 | 1.461 | 767 | 27.239 | 75 | 2.753 | 2.011 | 1.005 |
| 5 | 768 | 50.951 | 77 | 1.511 | 769 | 26.590 | 74 | 2.783 | 1.916 | 0.958 |

Paired mean speedup `T(1)/T(2)` = **1.858**, sample SD **0.151**; mean parallel efficiency = **0.929**. Excluding the first paired repeat as a possible warmup gives mean speedup 1.870, so the conclusion does not depend on that repeat. One arena: mean wall 52.045 ± 1.734 s, actions/s 1.472 ± 0.047, episodes/s 0.192 ± 0.006. Two arenas: mean wall 28.157 ± 2.520 s, actions/s 2.803 ± 0.075, episodes/s 0.357 ± 0.029 (mean ± sample SD). Actions differ between paired runs (71–93) because episode lengths differ; the **episode** budget, not the action budget, is fixed. Interpret action throughput with that caveat.

| Arenas | Launch/teardown s | Mean CPU % | Peak CPU % | Mean RAM MiB | Peak RAM MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 9.239 ± 0.353 | 7.463 ± 0.626 | 19.590 ± 4.905 | 2163.127 ± 3.481 | 2175.539 ± 5.002 |
| 2 | 9.099 ± 0.399 | 7.980 ± 0.675 | 35.995 ± 23.657 | 2161.859 ± 2.277 | 2170.266 ± 3.085 |

The external harness time includes startup, asset loading, polling and teardown; the difference is **not** an isolated asset warmup measurement. Runs were alternated A/B to reduce time-order effects. CPU peaks are variable, while mean UE process RAM changes little because both configurations load the same map and engine process.

## Telemetry on/off control

The short A/B uses one arena × 5 episodes, the same backend and flags, with the same seed base within each pair. The order was reversed on the second pair. `-DSimDisablePerformanceMonitoring` disables periodic UE CPU/RAM samples; episode CSV and run summary remain enabled.

| Run | Seed base | Monitoring | Wall s | Actions | Actions/s | Samples |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 770 | 810100 | On | 23.027 | 31 | 1.346 | 23 |
| 771 | 810100 | Off | 25.221 | 36 | 1.427 | 0 |
| 772 | 910100 | Off | 25.309 | 36 | 1.422 | 0 |
| 773 | 910100 | On | 27.038 | 40 | 1.479 | 27 |

Mean wall: on 25.032 s, off 25.265 s. Mean actions/s: on 1.413, off 1.425 (about 0.8% lower with monitoring). The direction differs between paired wall comparisons and action counts vary, so these four short runs **do not establish** a reliable total overhead estimate. The sampler's own measured execution time is narrower and should not be equated with end-to-end overhead. Runs without monitoring have zero samples; their CPU/RAM fields are unavailable rather than meaningful zeros.

## Integrity and outcomes

`parallel_benchmark_analysis.py` re-read all raw CSV/JSON, checked unique `(RunId, PairIndex, EpisodeId)`, matching Git/map hashes and configurations, ten completed episodes per run, same paired seed sets, Q/telemetry file counts, readable nonempty Q JSON, summary action totals, `Complete=true` and zero errors. Every primary run passed. All episode outcomes and exact action/reward counts are preserved in raw per-arena CSV. These short runs are throughput measurements, not evidence that Q-learning learned a good policy. The analysis files are in `Saved/Experiments/ParallelBenchmark_760_769/`: `measurements.csv`, `analysis.json`, `telemetry_ablation.json`, and the three figures [throughput](Saved/Experiments/ParallelBenchmark_760_769/throughput.png), [CPU](Saved/Experiments/ParallelBenchmark_760_769/cpu.png), [RAM](Saved/Experiments/ParallelBenchmark_760_769/ram.png). Each Run_760–773 retains its manifest, episode CSV, `performance_samples.csv` when enabled, `run_summary.json`, telemetry, Q JSON and UE log in `Saved/Logs/DSim_Cpp_<RunId>.log`.

Across the five main repeats, each configuration recorded 50 BotKilledByDrone, zero GoalReached, zero DroneCrashed, zero Timeout and zero integrity errors. The agent outcome was therefore identical at this short budget despite varying action counts.

## Conclusion and limitations

For this clean map and equal **completed-episode** budgets, two concurrent arenas completed the work faster in every paired repeat; measured speedup was about 1.86. This is a useful first result for the thesis's parallel-training platform. It is not a scaling law for 4/8 arenas or PPO, and different numbers of executed actions limit quality and pure step-throughput comparisons. Potential bottlenecks include the shared UE game thread, world ticks for nonselected actors, navigation/physics, synchronous telemetry/Q JSON writes, and verbose logging. CPU/RAM are process-wide. Other algorithms and larger budgets require separate measurements.

Reproduce the raw runs with `cpp_smoke.py`, using the flags and seed bases above and fresh RunIds. Recreate analysis with `uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt --with matplotlib -- python Python/DSimBridge/parallel_benchmark_analysis.py --first-run 760 --repeats 5 --output <new-empty-directory>`. No PPO or final thesis training was started, and no merge or push was performed.
