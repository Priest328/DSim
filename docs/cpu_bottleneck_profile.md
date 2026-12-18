# DSim CPU and bottleneck profiling — Phase 5

Date: 2026-12-17. Branch `experiment/reliability-validation`, HEAD `b7b5ea11d757b93635e9a34aa1cb65f26e14eac9` plus dirty source snapshots in each new run. Map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. UE 5.8 Development Editor, `-nullrhi`, one physical arena, fixed TowardGoal policy, Medium, Reward v2, four completed episodes, seed base 6100, TimeScale 1. No historical run modified.

## Evidence and scope

`cpp_smoke.py` now accepts opt-in `--max-fps` and `--insights-trace`; `parallel_runtime_probe.py` passes these flags. `profile_runtime.py` launches the existing probe and samples UE and Python process threads plus the machine's 32 logical CPU counters every 0.5 s. UE was launched with `-trace=cpu,frame,bookmark,log` and a run-local `profile.utrace`. UE logs confirm `t.MaxFPS = "30"` (Run_6241) and `t.MaxFPS = "0"` (Run_6242). Epic's UE 5.8 Insights reference documents the CPU/frame/bookmark trace channels: https://dev.epicgames.com/documentation/unreal-engine/unreal-insights-reference-in-unreal-engine-5 . Raw data:

- `Saved/Experiments/Run_6241/profile.utrace` (6,989,525 bytes), manifest, episode CSV, run summary, UE log.
- `Saved/Experiments/Run_6242/profile.utrace` (112,933,156 bytes), same artifacts.
- `Saved/ReliabilityValidation/profile_6241/cpu_threads.csv` and `profile_6242/cpu_threads.csv`, runner logs and commands.

| FPS request | UE run | Wall s | Simulated s (sum of episodes) | Actions | Actions / wall s | UE process CPU% (run sampler, /32 cores) | Peak UE RAM MB | Goal / killed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 6241 | 34.097 | 30.693 | 56 | 1.642 | 0.724 | 1814.840 | 0 / 4 |
| 0 (uncapped request) | 6242 | 40.878 | 37.564 | 72 | 1.761 | 6.660 | 1836.813 | 1 / 3 |

`-nullrhi` disables meaningful GPU-render workload measurement. The process CPU values come from the UE run summary, normalized by logical cores. The independent Python sampler recorded per-logical-CPU and per-thread time series, but its process average is inconsistent with the UE sampler, so do not use that Python process aggregate for quantitative attribution. A top UE thread in the uncapped trace consumed about 84% of one core in sampled intervals versus about 21% under the 30 FPS cap; thread IDs are not resolved to Game/Render/physics names by this sampler. `UnrealInsights.exe` is present, and the `.utrace` files are captured, but their named timing scopes have not yet been exported/interpreted. Consequently Game Thread, Render Thread, physics, task workers and Python wait shares cannot yet be ranked by measured impact.

The large CPU difference with the FPS setting supports **intentional frame pacing as one cause** of low process utilization in this specific capped test. It does not show that default historical runs had a 30 FPS cap: no `t.MaxFPS`, VSync, fixed-frame or smoothing setting was found in the repository `Config/*.ini`, and historical effective console state was not recorded. No FPS change has been made to the project default. A `t.MaxFPS 0` request was accepted by UE, yet wall time did not improve proportionally because the actual workload changed (56 versus 72 actions; one outcome changed). Thus neither the low historical CPU%, nor this two-run A/B, establishes a serial Game Thread bottleneck, CPU saturation or optimal arena count.

## Static control-flow audit

The manager ticks on the game thread (`ADSimSimulationManager::Tick`), runs per-pair episode state and `FTimerManager` callbacks. PPO's Python bridge pauses decision state while waiting for an external reply, with a 300 s response timeout in the Python runner; tabular scripted policy runs in UE and avoids that Python path. `cpp_smoke.py` polls completion once per wall second from an external Python process; this polling cannot improve UE step rate, and its own CPU time is near idle in this short run. More precise per-stage policy request, observation, execution and reset latency instrumentation is still needed before attributing percentages to bridge synchronization or I/O.

## Ranked findings and next validation

1. **Confirmed for the controlled capped run:** FPS pacing materially lowers UE process CPU usage. Its impact on useful work cannot be isolated here because physics/action outcomes differed.
2. **Observed but unattributed:** a few UE threads concentrate CPU time in uncapped mode. Named Insights analysis is required to identify the Game Thread and hot scopes.
3. **Unmeasured:** PPO bridge wait/inference versus C++ action execution, observation collection, reset and file I/O. A short Python-controlled run needs per-stage monotonic timestamps and a matching UE trace.
4. **Unmeasured:** GPU utilization under graphical rendering; NullRHI makes GPU optimization claims inapplicable.

Before a 1/2/4 comparison, design a fixed-length or fixed-action workload whose physical outcomes remain comparable, and repeat each configuration at least three times with identical seeds. Capture named Insights frame/timing events, report UE process and whole-machine CPU separately, and inspect Game/Render/physics worker tracks in `UnrealInsights.exe`. Expand to 8/16 only in a distinct map with validated independent actors, cover geometry, NavMesh and resource headroom. There is no measured saturation point or supported N* yet.

Reproduce with fresh RunIds:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/profile_runtime.py --run-id <new-id> --arenas 1 --total 4 --max-fps 30
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/profile_runtime.py --run-id <another-new-id> --arenas 1 --total 4 --max-fps 0
```
