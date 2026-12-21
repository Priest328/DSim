# Tactical Medium Hybrid V1: bounded 30-episode shared-Q pilot

## Protocol and provenance

The protocol was committed before training (`ad4da91`). It uses TacticalMediumHybridV1, fixed 60 Hz **paced** time, episode-boundary synchronization, fresh global Q, alpha 0.3, gamma 0.95, epsilon 0.2, state versions 1 and 2, and paired training seeds 11600/11601/11602. Each run has **30 natural episodes total**: 30, 15+15, or 8+8+7+7 across 1/2/4 physical arenas. Evaluation uses frozen Pair 0, epsilon zero, EpisodeSeeds 9720/9721/9722/9730/9820. Holdout seeds 19900/29900 were not used. See [protocol](../Python/DSimBridge/configs/hybrid_medium_30_pilot_v1.json).

Map SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Scenario SHA-256: `6A2C8EFC70444C7E8ED0147DFB9F92EE557546CD60C7C52E9063BBBBD68FFCE3`. All 123 accepted runs recorded a clean working tree and the same map/scenario hashes. Training Runs 9400–9401 used Git `da73d03`; Runs 9402–9417 and frozen/empty-Q evaluation used `d54859c`; repaired scripted controls used `b751ae4`. Between the first two SHAs only the orchestration/report/tests changed. The `DSimSimulationManager.cpp` SHA-256 was `9949dae4612d172c6e897313fce32aa5e9d93122d05a55449b116ad11eddc26e` and the UE DLL SHA-256 was `eb9c3c19bb31d061ed579a4cea166041c3a7ee0448e34cd7c7ebe7e2af6b5ddd` in sampled runs from each revision. Per-run manifests contain complete source snapshots and hashes.

Run 9595 failed **before any episode** because the scripted TowardGoal CLI omitted the required tactical cover-point routing flag. It remains diagnostic. The same predeclared control/seed was rerun under fresh Run 9605 after the narrow CLI repair; the protocol records this amendment. No training or frozen evaluation was rerun or overwritten.

## Training correctness and throughput

All 18 training runs (9400–9417) completed 540 natural episodes. They recorded 23,658 accepted, finalized and committed transitions; every run passed the independent shared-Q artifact contract, had `ErrorCount=0` and `UnattributedRewardTotal=0`, unique per-arena EpisodeSeeds, valid policy versions and final Q checkpoints. The 4-arena runs completed exactly 8+8+7+7 episodes; collectors reaching seven did not deadlock the remaining arenas. The six 4-arena runs each published eight episode barriers. [Training run table](data/hybrid_medium_30_pilot/training_runs.csv), [episode table](data/hybrid_medium_30_pilot/training_episodes.csv), and [independent contract summary](data/hybrid_medium_30_pilot/independent_contract_summary.json) link every value to its raw `Saved/Experiments/Run_<id>` source.

| State | Arenas | RunIds | Q updates by seed | Accepted transitions / active second, mean ± 95% t CI | Paired active wall-time ratio | Ratio / arenas |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| v1 | 1 | 9400–9402 | 1379 / 1804 / 1126 | 1.901 ± 0.059 | 1.00 | 100% |
| v1 | 2 | 9403–9405 | 1390 / 1611 / 1081 | 2.666 ± 0.286 | 1.47 | 73.7% |
| v1 | 4 | 9406–9408 | 1225 / 1208 / 1421 | 4.018 ± 0.160 | 2.39 | 59.8% |
| v2 | 1 | 9409–9411 | 1242 / 1308 / 1270 | 1.891 ± 0.008 | 1.00 | 100% |
| v2 | 2 | 9412–9414 | 1284 / 1435 / 862 | 2.688 ± 0.511 | 1.61 | 80.5% |
| v2 | 4 | 9415–9417 | 1039 / 1088 / 1885 | 4.377 ± 1.389 | 2.37 | 59.3% |

The ratio compares active wall times for the **same training seed and 30 total episodes**; it is an empirical episode-workload ratio, not a pure computational speedup. Actual transitions, terminal outcomes, arena paths and physical work differed. All arenas share one UWorld and Game Thread. Mean normalized UE process CPU was about 0.96–1.18%; this paced experiment does not identify CPU saturation. Peak UE process RAM across groups was about 1.88–1.95 GB. The core barrier phases totaled milliseconds per run, but collector waiting was often tens to hundreds of seconds **per collector**; these overlapping waits cannot be summed as wall-time overhead. See [statistical summary](data/hybrid_medium_30_pilot/statistical_summary.csv), [throughput](data/hybrid_medium_30_pilot/hybrid_transitions_throughput.png), [episodes/s](data/hybrid_medium_30_pilot/hybrid_episodes_throughput.png), [CPU](data/hybrid_medium_30_pilot/hybrid_cpu_utilization.png), and [RAM](data/hybrid_medium_30_pilot/hybrid_peak_ram.png).

## Frozen policy quality

All 90 frozen episodes (9500–9589) used one physical Pair 0, zero Q updates, unmodified source checkpoints, and the same five development EpisodeSeeds. The 15 controls used the same conditions: empty shared-Q 9590–9594; fixed TowardGoal 9605/9596–9599; CoverThenGoal 9600–9604. Every accepted control summary was complete with zero UE errors. [Frozen episode table](data/hybrid_medium_30_pilot/frozen_evaluation.csv) records the source checkpoint SHA-256; [control table](data/hybrid_medium_30_pilot/controls.csv) records its raw source.

| State | Training arenas | GoalReached by training seed (out of 5) | Mean goal rate | Mean return |
| --- | ---: | --- | ---: | ---: |
| v1 | 1 | 5 / 2 / 5 | 0.800 | 0.789 |
| v1 | 2 | 5 / 4 / 4 | 0.867 | 0.791 |
| v1 | 4 | 5 / 2 / 5 | 0.800 | 0.676 |
| v2 | 1 | 4 / 3 / 4 | 0.733 | 0.588 |
| v2 | 2 | 5 / 5 / 4 | 0.933 | 0.931 |
| v2 | 4 | 5 / 2 / 1 | 0.533 | 0.344 |
| Empty Q | — | 5 / 5 development episodes | 1.000 | 1.059 |
| Fixed TowardGoal | — | 5 / 5 | 1.000 | 1.059 |
| CoverThenGoal | — | 5 / 5 | 1.000 | 1.159 |

The controls reached the goal in all five development episodes. Several seeds even produced identical 6.667-second, zero-cover direct trajectories. Thus this set has a success ceiling for the controls, and **none of the learned groups demonstrated a quality advantage**. CoverThenGoal's higher mean return includes the existing one-time cover reward and does not establish a survival advantage; its mean goal duration was 11.65 s versus 6.67 s for fixed TowardGoal. Training-seed variability is material. For example, v2/4-arena seed 11601 timed out twice after 85 and 111 TowardCover actions in Runs 9583/9584; v2/4-arena seed 11602 reached only 1/5 goals. These are policy failures, not missing Q updates. [Goal-rate plot](data/hybrid_medium_30_pilot/hybrid_frozen_goal_rate.png) and [training-return plot](data/hybrid_medium_30_pilot/hybrid_training_returns.png) show the observations. The latter uses **per-arena local episode index**, not equal cumulative experience, and must not be read as a matched-update learning curve.

With only three independent training seeds, the 95% t intervals in `statistical_summary.csv` are wide (some goal-rate intervals exceed the probability bounds before clipping). Evaluation episodes within one model are not independent training replicates. Episode-aligned runs also had unequal Q-update counts, so the data cannot isolate sample efficiency from arena experience distribution. One frozen evaluation summary (Run 9539) contained a `-1.19e-7` unassigned-reward float residual; all training runs had exact zero, and this evaluation had zero Q updates. This is recorded as a numerical limitation, not silently reported as exact equality.

## Verification and decision

The source-linked episode tables include decision-sampled physical protection (`Observation V2` cover-between flag) and goal-distance progress from the first to last recorded decision. These samples do not measure continuous time under cover or final post-action goal progress. The raw traces lack a continuous visibility clock, so physical cover duration remains unmeasured rather than estimated from action counts.

- UE 5.8 Development build: PASS. DSim Automation: **17/17 PASS**, `Saved/Logs/HybridMedium30Automation.log`.
- Python regression: **95 passed, 15 subtests passed**. Independent shared-Q artifact contracts: **113/113 PASS** across training, frozen evaluation and empty-Q controls. All 123 accepted runs have complete summaries; the failed diagnostic Run 9595 is excluded.
- `git diff --check`: PASS before the result commit. Raw traces, source snapshots, per-run CPU/RAM samples, barrier phases, lifecycle, Q checkpoints and manifests remain under `Saved/Experiments/Run_<id>/`; historical data were not modified.

**Readiness:** one-, two- and four-arena **paced** shared-Q Medium execution is technically validated for a bounded pilot. Aggregate useful transition throughput increased with arena count within 1/2/4, while computational saturation and a global optimum remain unmeasured. The current development evaluation does not justify a claim of improved learning or an unrestricted 300-episode quality study. A larger paced study requires a predeclared evaluation with a non-ceiling baseline and matched or explicitly modeled transition budgets. Fixed-step **uncapped** Medium, particularly v2 state-sector behavior, remains a separate unresolved equivalence gate.

Reproduce checks from the repository root:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_medium_30_pilot.py report
uv run --with matplotlib --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_medium_30_report.py
uv run --with pytest --with-requirements Python/DSimBridge/requirements.txt python -m pytest Python/DSimBridge -q
```

The `execute`, `evaluate`, and `controls` subcommands resume only missing predeclared RunIds and refuse invalid existing runs; they must never be run concurrently with another UE batch.
