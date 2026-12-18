# DSim CPU bottleneck root cause — Phase 5.1

Date: 2026-12-17. Branch `experiment/reliability-validation`; HEAD `b7b5ea11d757b93635e9a34aa1cb65f26e14eac9` plus dirty source snapshots in each new Run. UE 5.8 Development Editor, `-nullrhi`; map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Historical Runs 6241/6242 were analyzed without rerunning them. New Run_6243 is a one-episode instrumentation check, not a performance comparison.

## Named Unreal Insights evidence

Epic's [Unreal Insights export documentation](https://dev.epicgames.com/documentation/unreal-engine/using-the-timers-and-counters-tabs-in-unreal-insights-for-unreal-engine) describes the command-line exports used here. The exact response files and exported data are in `Saved/ReliabilityValidation/insights_6241.rsp`, `insights_6242.rsp`, `threads_6241.csv`, `threads_6242.csv`, `timers_6241.csv`, and `timers_6242.csv`. Original traces remain in `Saved/Experiments/Run_624{1,2}/profile.utrace`.

| Named scope (inclusive seconds unless marked exclusive) | Run_6241, cap 30 | Run_6242, cap 0 |
| --- | ---: | ---: |
| `FEngineLoop::Tick` / count | 34.493 / 1,034 | 40.752 / 29,977 |
| Mean engine tick duration | 33.36 ms | 1.36 ms |
| `FEngineLoop_UpdateTimeAndHandleMaxTickRate` exclusive | 31.195 | 0.134 |
| Pacing share of engine tick | 90.4% | 0.33% |
| `UWorld_Tick` inclusive | 2.703 | 34.777 |
| `TickCompletionEvents` inclusive | 1.934 | 25.030 |
| `UCharacterMovementComponent_TickComponent` inclusive | 0.671 | 8.764 |
| `FTimerManager_Tick` inclusive | 0.009 | 0.030 |
| `Chaos_PhysicsParallelFor` inclusive | 0.019 | 0.340 |

These nested inclusive timers overlap; their totals must not be added as independent CPU seconds. The exported `threads_*.csv` names the GameThread (trace ID 2), RenderThread 0 (trace ID 56), foreground/background workers and other threads. GameThread-only timing events were exported for 6241 as `events_game_6241.csv`, joined with `timermap_6241.csv`: 1,034 root `FEngineLoop::Tick` events total 34.493 s, matching timer statistics. Thread names come from Insights, not OS thread-ID guessing. RenderThread is registered even under NullRHI, but the filtered event export did not return rendering scopes; its active/waiting split is not measurable from the current export. No GPU work is inferred. Worker `WaitForTasks` has 38.569/44.954 s inclusive across all worker threads; this is aggregate and cannot be called GameThread blocking time.

## Root cause and attribution

**Confirmed for the explicit 30 FPS configuration:** frame pacing dominates the GameThread loop: 31.195/34.493 s. With cap 0, pacing falls to 0.134/40.752 s. UE run-summary process CPU rises from 0.724% to 6.660% of 32 logical cores. Thus intentional pacing explains most low CPU activity in the capped test. The repository Config files contain no explicit `t.MaxFPS`, VSync, fixed frame rate or smoothing override; historical effective FPS state is unknown.

In the uncapped trace, `UWorld_Tick` consumes 34.777 s inclusive and `TickCompletionEvents` 25.030 s inclusive, with character movement 8.764 s inclusive. These are the largest named gameplay scopes, but nested time and worker synchronization need frame-range analysis before claiming a single serial CPU bottleneck. Physics and `FTimerManager_Tick` are small by their own named scopes. Navigation events are small in aggregate; sparse cover path requests may not be represented by an informative named scope. Python Bridge was inactive for scripted TowardGoal runs, so it cannot explain their low UE CPU use. No policy-inference latency attribution is possible from these runs.

After adding targeted `TRACE_CPUPROFILER_EVENT_SCOPE` markers to SimulationManager episode start/finish/tick/reset/output and BotAgent observation/action/transition, UE build passed (`Saved/ReliabilityValidation/phase51_build.log`). The new short Run_6243 produced `timers_6243.csv`: `DSim_Tick` 64 calls / 6.378 ms total, `DSim_StartEpisodeForPair` 0.306 ms, `DSim_Observe` 4 calls / 0.038 ms, `DSim_RequestAction` 2 calls / 0.026 ms, `DSim_FinishEpisodeForPair` 2 calls / 3.257 ms (including output). These are one-episode totals, not stable cost estimates. The trace lacks a direct, trustworthy active-versus-waiting decomposition for every named thread and separate PPO bridge waits; those remain unresolved.

## CPU sampler discrepancy

The Phase 5 Python sampler summed CPU times of currently live threads as a process total. When a thread exited, that sum decreased. Run_6242 contains one -424.984% sample, pulling its naïve arithmetic mean to 0.220%; excluding the invalid negative yields 6.041%, close to UE's independent 6.660% over a different sampling window. `profile_runtime.py` now uses `psutil.Process.cpu_times()` for process total and `cpu_accounting.normalized_cpu_percent` rejects negative/reset or zero-duration intervals. This changes future monitoring only; raw `cpu_threads.csv` for 6241/6242 remains unchanged. Python runner process samples in these runs were near idle and do not represent PPO inference. Overall machine per-core samples are recorded separately and must not be interpreted as UE-only utilization.

## Controlled throughput status

A scientifically equivalent fixed-action/fixed-simulation-step workload is **not yet implemented**. The existing capped/uncapped Runs 6241/6242 used the same policy and four episode seeds, but 56 versus 72 executed actions and different terminal outcomes. Their actions per wall second were 1.642 versus 1.761; useful simulated-work equivalence is unverified. Therefore no valid optimization speedup or before/after improvement is claimed. Episode count alone is insufficient. Run_6243 verifies instrumentation only.

A safe fixed-workload mode must count only accepted/executed actions, explicitly reject skipped actions, hold decision cadence and stop after the exact budget, while preserving physics, reset and episode semantics. This requires a dedicated opt-in manager/runner contract; simply truncating CSV at an action count would fabricate a comparable workload. The current benchmark runner's v2 gate remains blocked, correctly preventing a large matrix.

## Ranked measured causes and next steps

1. Explicit 30 FPS pacing: **confirmed dominant** in 6241, 90.4% of GameThread engine-tick time. Test any uncapped mode as a distinct physical regime until trajectories agree.
2. Uncapped world tick / tick completion / movement: **measured large**, but scopes overlap. Inspect frame selections and worker tracks before moving any UObject, Actor, physics or navigation work off the GameThread.
3. Reset/output: narrowly instrumented and small in one episode; repeat with a fixed workload before changing I/O.
4. Python Bridge wait and inference: **not measured here**. Profile a separate PPO run with monotonic request/response timestamps and separate Python process CPU before proposing batching or asynchronous changes.
5. 8/16 arenas: current map has four physical pairs. Expand only in a separate validated map with geometry, NavMesh and resource checks.

No computational saturation or optimal N* is established. Tests: Python 43/43 (`Saved/ReliabilityValidation/python_phase51_tests.log`); UE build PASS. UE automation was not rerun because only profiling scopes were added to C++ behavior. Reproduction: run `UnrealInsights.exe -OpenTraceFile=<run>/profile.utrace -AutoQuit -NoUI -ExecOnAnalysisCompleteCmd="@=<path>/insights_6241.rsp"` for the existing trace. For a new bounded trace, use `profile_runtime.py --run-id <fresh-id> --arenas 1 --total 1 --max-fps 30`.

## Phase 5.2 — exact accepted-action workload, repeated one-arena A/B

An opt-in `-DSimFixedActionBudgets=<per-pair quotas>` now checks the actual `UDSimBotAgentComponent` transition callback and reconciles observed transitions with the episode's completed-action count. It rejects stale/invalid/extra transitions, prevents new requests at the quota, and terminates the current boundary episode explicitly as `StoppedManually`. Normal RL runs do not set this flag. The run summary records exact actions, world ticks, accumulated simulated DeltaTime, boundary episodes and the completeness/error status. Early deaths reset and continue until the action quota is met; their work is retained rather than dropped. The CSV includes terminal and boundary rows, and the runner verifies per-pair quotas, unique episode keys, map/config hashes and run-local source snapshots. A boundary `StoppedManually` row is **not a natural completed episode** and must not enter goal-rate denominators.

One early diagnostic, Run_6250, failed a strict transition reconciliation check; Run_6251 exposed an already-pending next action at the quota. These failed data remain preserved. The callback was corrected to include terminal transitions, and request/submit paths now reject further actions once the exact quota is reached. Run_6252 completed four actions but its Python wrapper failed after UE completion because of an uninitialized print variable; its raw Run files remain preserved. The wrapper was corrected. Contract runs 6253/6254/6255 then completed exactly eight actions on 1/2/4 physical arenas (UE `Complete=true`, `ErrorCount=0`), with respectively 185/122/42 world ticks and 6.167/4.067/1.400 simulated seconds. Thus equal actions did **not** make comparable world/physics workload; the scaling stage was not executed as a valid computational-speedup experiment.

The reproducible one-arena A/B config is `Python/DSimBridge/configs/fixed_workload_v1.json`; `fixed_workload_benchmark.py` runs a separate four-action warm-up process for each FPS mode, followed by five fresh UE processes per mode, each with 16 accepted actions, TimeScale 1, TowardGoal, Medium, Reward v2 and seed base 6100. Warm-up is **OS/content cache warm-up across processes**, not an in-process fixed number of frames. Manifest hashes show a single DLL, manager source, map and config hash within each five-run group. All measured Runs 6261–6265 (cap 30) and 6267–6271 (cap 0) completed with no UE errors. Raw run summaries, episode CSV, memory/CPU samples and source snapshots are in the individual Run folders. Derived `Saved/ReliabilityValidation/fixed_workload_results.json`, `fixed_workload_statistics.json` and `fixed_{actions_per_second,cpu_percent,world_steps,sim_seconds_per_second}.png` preserve all individual values.

| Metric, five independent process repeats | 30 FPS mean ± SD | Uncapped mean ± SD | Paired uncapped minus capped, 95% t CI |
| --- | ---: | ---: | ---: |
| Actions/wall s | 1.560 ± 0.030 | 1.546 ± 0.166 | -0.014 [-0.251, 0.223] |
| Wall s / 16 actions | 10.256 ± 0.201 | 10.438 ± 1.078 | 0.182 [-1.370, 1.734] |
| Simulated s / wall s | 0.979 ± 0.001 | 0.980 ± 0.002 | 0.0016 [-0.0023, 0.0055] |
| World ticks | 301.2 ± 6.1 | 10,745 ± 1,225 | 10,443.8 [8,916.6, 11,971.0] |
| UE process CPU %, normalized across 32 logical cores | 0.624 ± 0.084 | 6.980 ± 0.572 | 6.357 [5.728, 6.986] |
| Peak UE RAM MB | 1807.3 ± 2.2 | 1841.2 ± 3.6 | see machine-readable summary |

The intervals use a paired t critical value of 2.776 (df=4); five repeats are small, and the runs are paired by nominal policy/seed, **not by identical physical trajectories**. At 30 FPS every measured run had two summary rows: one bot death and one explicit quota-boundary stop. Uncapped runs had two or three rows and one or two bot deaths. Equal action counts therefore do not imply equal scene work. The uncapped mode executed vastly more world ticks for approximately the same simulated seconds and did **not** show a measured action-throughput gain. Higher CPU utilization is not an optimization result. This comparison cannot be used to infer GameThread computational speedup or saturation. The prior Insights analysis still establishes frame pacing as the cap-30 cause of low CPU, while `TickCompletionEvents` and movement become more expensive when uncapped.

Verification: UE 5.8 Development Editor build PASS (`Saved/ReliabilityValidation/fixed_build4.log`); UE Automation 12/12 without FAIL (`Saved/ReliabilityValidation/UEAutomation52/index.json`); Python 45/45 (`Saved/ReliabilityValidation/python_phase52_tests.log`); `git diff --check` PASS. No historical run was edited. GPU metrics remain unavailable under NullRHI; substeps of Chaos physics are not exposed by the new world-tick counter. A fixed simulated-step/decision-cadence benchmark would require further isolated design and behavioral validation before credible 1/2/4 scaling or N* estimation.

Reproduce the *diagnostic* series with fresh RunIds by changing `first_run_id` in a copied config (the existing RunIds are protected), then run `uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/fixed_workload_benchmark.py execute --config <copied-config.json>`. The current runner binds to `configs/fixed_workload_v1.json`; preserve its SHA and a copy for each new series. `report` reads completed runs without launching UE.
