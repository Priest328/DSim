# TacticalMediumHybridV1 performance status

## Fixed-action accelerated follow-up

The five-repeat, 120-accepted-action scripted 1/2/4-arena comparison is reported in [Hybrid Medium acceleration validation](hybrid_medium_acceleration_validation.md), with [source-linked per-run results](data/hybrid_medium_acceleration/fixed_workload_runs.csv) and [confidence intervals](data/hybrid_medium_acceleration/fixed_workload_statistics.csv). It separates paced/uncapped clock gains from arena-count throughput, records actual world and arena ticks, and does not infer CPU scaling or learning superiority. Short shared-Q v1/v2 paired runs passed discrete/numerical contracts but showed an AttackDive cooldown-boundary physical divergence; uncapped Medium remains a diagnostic mode for RL training.

## Clean-source bounded measurements

Runs 9228–9231 used clean source `7e9878ad4117f952b8237dd59203444684033e91`, scenario SHA-256 `6A2C8EFC70444C7E8ED0147DFB9F92EE557546CD60C7C52E9063BBBBD68FFCE3C`, map SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`, seed base 11503, four physical arenas, two natural episodes each, fixed 60 Hz and one episode barrier per arena. The paired modes used the same state version and seed list. `run_summary.WallSeconds` measures active simulation; `run_metrics.wall_seconds` includes runner startup/teardown. CPU is the sampled **normalized UE process** percentage, not total-machine usage.

| Run | Q state | Clock | Episodes | Actions/Q updates | Active s | End-to-end s | Active actions/s | Mean sampled UE CPU % | Peak sampled RAM MB | Total measured barrier phases s |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 9228 | 1 | paced | 8 | 233 | 41.01 | 49.24 | 5.68 | 0.93 | 1821.7 | 0.003236 |
| 9229 | 1 | uncapped | 8 | 233 | 2.93 | 11.20 | 79.54 | 5.88 | 1812.8 | 0.002187 |
| 9230 | 2 | paced | 8 | 276 | 58.00 | 66.26 | 4.76 | 0.88 | 1830.4 | 0.001641 |
| 9231 | 2 | uncapped | 8 | 276 | 3.92 | 12.20 | 70.39 | 6.16 | 1824.8 | 0.002601 |

These are **clock-mode** comparisons, not an arena-count scaling study. v1/v2 have different actual action workloads. Core `BarrierWallSeconds` in `run_summary.json` is narrower than the total checkpoint/log/distribution phase durations in `shared_q_barrier_phases.csv`; the table uses the latter. Sample size is one seed, so no confidence interval or learning-quality inference is supported. Per-arena transitions and distinct visited state keys in paced v1 Run 9228 are 42/38, 79/61, 50/47 and 62/55; paced v2 Run 9230 has 42/17, 112/40, 53/24 and 69/28. These are contributions to one global learner, not four independent models.

## Fixed-step paced/uncapped semantic comparison

The raw step/transition comparisons are `Saved/Experiments/hybrid_medium_9228_9229_compare.json` and `...9230_9231_compare.json`. Each pair has identical 8/8 terminal outcomes, action sequences, discretized state/action/next-state keys and terminal flags. v1: 233/233 actions agree, maximum bot/drone position differences 0.004/0.002 cm, maximum reward difference 2.2e-8, and 6/6 collision events matched. v2: 276/276 actions agree, but its first trajectory divergence is Pair 1, episode 2, local step 360; maximum drone deviation is 12.96 cm and maximum observation difference 0.001182. Its 9/9 collision events matched, and no AI-state disagreement was reported in sampled steps. Thus the v2 physical trajectory is **not** equivalent at the v1 tolerance, even though its discrete transitions match in this one pair of runs.

Exact final Q hashes differ. v1 final Q tables have the same 146 state keys, maximum absolute difference 7.45e-9 and no greedy mismatch on those keys. v2 has the same 54 keys, maximum absolute difference 2.90e-8 and no greedy mismatch on those keys; this exceeds the earlier exploratory 1e-8 Q tolerance. No frozen holdout evaluation was done. Uncapped Medium therefore remains diagnostic, and a 30-episode pilot should use paced 60 Hz.

Earlier TacticalMediumHybridV1 correctness Runs 9204–9220 contain actual wall times, actions and traces, but use one seed, one episode per arena and a dirty, evolving source tree. They remain development diagnostics. No arena-count speedup, efficiency, learning-quality or saturation estimate is reported. Predeclared repetitions with the same total work and source are still needed.

For illustration only, paced v1 Runs 9204/9210/9211 recorded 32/65/130 actions in 16.40/16.82/18.65 active seconds, respectively; uncapped v1 Runs 9215/9216/9217 recorded the same action counts in 1.14/1.26/1.56 seconds. This is a clock-pacing comparison of unequal total work, not computational scaling. The raw `run_metrics.json`, `performance_samples.csv`, `shared_q_barrier_phases.csv`, transition and step traces are retained in each Run directory. No frozen-policy evaluation was performed in this phase.

## Subsequent repeated paced pilot

The later [30-episode pilot](hybrid_medium_30_pilot_results.md) measured three paired training seeds for each v1/v2 × 1/2/4-arena configuration, plus 90 frozen episodes and 15 controls. Mean accepted-transition throughput across seeds was 1.901/2.666/4.018 actions/s for v1 and 1.891/2.688/4.377 actions/s for v2. These are useful-experience rates under equal **episode** counts, with unequal actual actions and pair-specific physical trajectories. The report provides t intervals, CPU/RAM telemetry, source-linked CSV and figures. It does not establish CPU saturation, computational speedup or superior learned policy quality.
