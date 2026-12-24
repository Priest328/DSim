# DSim

DSim is an Unreal Engine 5.8 research simulator for adaptive bot behaviour under a pursuing drone. Independent bot/drone pairs share one UWorld in spatially separated arenas. It supports tabular reinforcement learning and Python PPO; it does not claim that trained policies are optimal or that cover always improves survival.

This repository supports the master's thesis **«Симуляційне середовище формування адаптивної поведінки інтелектуальних агентів з використанням оптимізації паралельного навчання»**. The final experimental source is on `experiment/reliability-validation`; the historical simulator baseline is commit `2f58cb4`. The research evidence is indexed in [ThesisDelivery](ThesisDelivery/EXPERIMENT_INDEX.md), and the [reproduction guide](ThesisDelivery/REPRODUCIBILITY.md) distinguishes source revisions and physical scenarios.

## Setup

- Windows, Unreal Engine **5.8**, Visual Studio 2022 C++ toolchain and Windows SDK.
- StateTree, GameplayStateTree, AI/navigation and the plugins declared in `DSim.uproject`.
- Python dependencies in [requirements.txt](Python/DSimBridge/requirements.txt); commands below use `uv`.
- Restore the external content packages listed in [docs/assets/README.md](docs/assets/README.md). Git contains the map and Blueprints, **not all third-party meshes/textures**. A clone alone is not the complete visual environment.
- Existing experiment launchers expect UE at `E:\UE\UE_5.8`; inspect their `EDITOR` constant when installing elsewhere. Commands below run from the project root.

```powershell
& 'E:\UE\UE_5.8\Engine\Build\BatchFiles\Build.bat' DSimEditor Win64 Development "-Project=$PWD/DSim.uproject" -WaitMutex -NoHotReloadFromIDE
uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py' -v
```

UE automation (does not start a training series):

```powershell
& 'E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe' "$PWD/DSim.uproject" -unattended -nullrhi '-ExecCmds=Automation RunTests DSim.' '-TestExit=Automation Test Queue Empty' '-ReportExportPath=Saved/AutomationReport' '-log=Automation.log'
```

## Architecture

`ADSimSimulationManager` owns pair configuration, episode lifecycle, reset, seeds and output paths. Each bot has its own Agent API, policy backend and algorithm state. Bot actions run through a Behavior Tree; drone pursuit/attacks use the existing StateTree and flight-navigation components.

Available tabular methods are Episodic Q-learning, TD Q-learning, SARSA and Double Q-learning. Opt-in independent RNG streams and frozen greedy evaluation are supported. Reward schemas v1/v2 and observation schemas v1 (7 features) / v2 (13 features) remain available. Stable-cover selection is opt-in and shares its target with observation v2.

The WebSocket bridge exposes `DSimGymEnv`. `ExecutedActionPPO` with `MlpPolicy` excludes unexecuted actions from valid transitions. PPO training and deterministic evaluation run separately. Episode-boundary tabular checkpoints include algorithm, epsilon and RNG state; independent PPO stages **do not claim exact interrupted-training resume**.

## Parallel benchmark and PPO

`parallel_benchmark.py` runs one UE process per configuration, with 1x100, 2x50 or 4x25 episodes. All active arenas run concurrently. Benchmark settings are Episodic Q, TwoD 100x5, Medium, reward v2, stable-cover, 65 simulated seconds and slomo 1. This differs from the 25-lane quality-training configuration. Four-arena activation and spawn normalization are runtime-only; the map is not saved.

```powershell
# Inspect existing results; never launches Unreal:
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py --repeats 1 status
# Check readiness without launching (requires matching saved runtime evidence):
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py --dry-run --repeats 1 execute
# Explicit opt-in full benchmark; do not run alongside another batch:
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py --repeats 1 execute
# Inspect the completed PPO stage without training:
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_thesis_stages.py --stage B --seed 6100 status
```

The benchmark gate requires evidence for 1/2/4 arenas, source/config/map/binary fingerprints and a compatible Git ancestor. A changed runtime needs new validation; changing a SHA in the gate is not validation. On interruption, completed benchmark units are retained; an incomplete unit restarts from empty Q tables under a new RunId. A process lock prevents overlapping batches.

A short explicit runtime probe is available through `parallel_runtime_probe.py`; always use an unused RunId. `arena_layout_audit.py` is read-only and does not certify runtime navigation by itself. PPO stage `execute` explicitly starts training; use `--dry-run` first. See [Python bridge documentation](Python/DSimBridge/README.md) for lower-level interfaces.

## Results and limitations

`Saved/Experiments/Run_<id>/` contains manifests, per-arena episode CSV/telemetry/Q JSON, run/performance/memory summaries and PPO checkpoints where applicable. `Saved/ThesisFinalResults/` holds derived CSV, plots and the final audit ZIP. These files remain local and are intentionally excluded from Git.

The retained research now includes 300-natural-episode Shared-Q, PPO and Hybrid training Runs 10101–10105, frozen evaluations 10200–10224, four-tabular Tactical Medium studies, state-representation and feature-ablation studies, and final 1/2/4-arena Unreal Insights profiles. These are **different experimental comparisons**; equal episode counts do not imply equal transition budgets or learned-policy quality. The final profiling found the highest useful throughput among the validated arena counts at four arenas, without establishing a global optimum, pure CPU speedup or shorter time to target policy quality. See [final profiling report](ThesisDelivery/UNREAL_INSIGHTS_FINAL_PARALLEL_STUDY.md) and [thesis results summary](ThesisDelivery/RESULTS_SUMMARY.md).

## Research data and release boundaries

Raw Runs and `.utrace` files stay under `Saved/Experiments/` and are excluded from Git. Local downloadable archives under `ThesisDelivery/Archives/` include `DSim_Thesis_ALL_CSV_AND_TABLES.zip` (SHA-256 `e6f20bbb5c9f99f4021eeb8efbb549c2d0d3ad748e41f76e4ae684b9f0d4b72b`), `DSim_Thesis_Essential_Evidence.zip` (`91fda31010318ddbd3b9c921d35cfbc8e20ed8427c6a6c335934b5bcd9c23413`) and `DSim_Unreal_Insights_Traces.zip` (`52988d4e1ecc29b277d000c1acdf0f6d84126972c292b9296b1c3849693368c8`). Historical training archives and checksums remain under `Exports/`. These archives are separate evidence and are **not included in a Git clone**; obtain them from the project owner and verify their `.sha256` sidecars. Do not treat a report-only result as a complete raw Run.

`Content/Maps` and `Content/Blueprints` are tracked in Git. Other referenced Unreal assets require the external packages described in [docs/assets/README.md](docs/assets/README.md). No submodules or Git LFS objects are currently tracked. Generated engine binaries, `Intermediate`, `DerivedDataCache`, local IDE files, credentials and experiment archives are intentionally excluded. The [four-tabular integration report](docs/four_tabular_algorithms_integration.md), [PPO collector contract](docs/ppo_terminal_collector_contract.md), [Hybrid validation](docs/hybrid_medium_scenario_validation.md), and [final profiler report](ThesisDelivery/UNREAL_INSIGHTS_FINAL_PARALLEL_STUDY.md) identify their respective runtime and evidence limits. The tested Python source and test command above are part of the repository; the required external UE installation and visual asset packages are not.

For a university GitLab copy, follow the [migration and SHA verification guide](docs/thesis_gitlab_migration.md). Transfer raw experiment archives separately when required; do not treat a Git clone as a copy of the archived evidence.

[Reproducibility notes](docs/reproducibility.md) explain configurations, historical data and coverage. [Historical reports](docs/history/README.md) retain measurements and old limitations without presenting them as current release status. `THESIS_TRAINING_RUNS.csv` is the preserved original queue ledger, not the current benchmark index. No results or checkpoints are removed during repository cleanup.
