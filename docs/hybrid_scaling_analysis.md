# Phase 6C.2 — hybrid scaling and learning-efficiency audit

## Scope and reproducibility

Branch `experiment/reliability-validation`, UE 5.8, map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Every new Run has its own manifest, clean Git SHA, map/source checksums, configuration, seed and raw summaries; no historical Run was changed. The repeated scripted scaling dataset used source `c8d515e5b01e3ffbcbaf4095e4ff693c7f9ed12b`; the paired shared-Q overhead runs also used that source. The exploratory Medium pilot used `1b6a471`, and the partial-barrier fix was validated at `4b397fd`. These datasets are **not** pooled as one build.

Raw data and figures: `Saved/ReliabilityValidation/Hybrid/Scaling/scaling_runs.csv`, `paired_scaling.csv`, `scaling_statistics.json`, `shared_q_overhead.csv`, `medium_learning_pilot.csv`, `medium_frozen_evaluation.csv`, and PNG files in the same directory. Run-local telemetry, manifests, checkpoint JSON and UE logs remain in `Saved/Experiments/Run_<id>/` and `Saved/Logs/DSim_Cpp_<id>.log`. Regenerate tables/plots with `uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_scaling_report.py`.

## Audit of original Runs 8032–8034

These three clean-source Runs at `60af481` used fixed 60 Hz uncapped GoalOnly, scripted TowardGoal, seed base 8200 and 120 accepted actions total. They contain world ticks, active/end-to-end wall time, process CPU/RAM, per-episode duration/actions/outcomes and manifests. They **do not** contain exact per-arena active-tick counters; per-episode simulated durations exclude unfinished action-budget boundary intervals. Do not reconstruct exact arena-ticks by multiplying world ticks by arena count.

| Arenas | Run | World ticks | Completed-episode simulated seconds by arena | Completed episodes | Goals | Active / end-to-end wall (s) | Actions/active s | Actions/end-to-end s | UE CPU% / peak RAM MB |
| ---: | ---: | ---: | --- | ---: | ---: | --- | ---: | ---: | --- |
| 1 | 8032 | 5910 | 70.534 | 29 | 29 | 5.200 / 13.899 | 23.08 | 8.63 | 7.07 / 1822.5 |
| 2 | 8033 | 2953 | 35.234, 34.334 | 29 | 28 | 2.710 / 10.890 | 44.28 | 11.02 | 6.91 / 1818.4 |
| 4 | 8034 | 1533 | 17.517, 17.150, 17.383, 18.567 | 29 | 26 | 1.459 / 9.420 | 82.23 | 12.74 | 6.75 / 1809.0 |

The per-arena completed-episode action counts were 120; 60/60; and 30/30/30/30. The action-budget boundary produced 0/0/3 incomplete episodes, which were **not** counted as completed. Goal rates and world-step work differed despite equal actions. The original 23.08/44.28/82.23 actions/s values are descriptive single observations, not a statistically supported scaling curve or identical physics workload.

## Repeated scripted simulation-throughput test

Runs 8100–8102 (seed 8400) were recorded as startup/warm-up diagnostics, with an unusually long first end-to-end launch. The statistical group comprises five independent seed bases 9400, 10400, 11400, 12400 and 13400, Runs 8103–8117 (five 1/2/4 triplets). Each run used one UE process, the same integrated map, local geometry, scripted TowardGoal, fixed 60 Hz **uncapped**, Reward/Observation v2, stable-cover, interleaved scenario-seed formula, and exactly 120 accepted actions. Per-arena active world ticks and simulated seconds were measured directly; they represent active arena time, **not an exact count of Chaos or navigation operations**. The union of completed episode seeds differs near the action-budget boundary because trajectories and terminal events differ.

| Arenas | Mean actions/active s (95% t CI) | Mean actions/end-to-end s | Mean active arena-ticks/s (95% CI) | Mean total active arena-ticks | Mean completed episodes | Mean process CPU% | Mean peak UE RAM MB |
| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |
| 1 | 22.84 [21.41, 24.28] | 8.73 | 783 [748, 819] | 4118 | 28.6 | 6.47 | 1827.4 |
| 2 | 41.04 [39.65, 42.44] | 10.43 | 1432 [1366, 1498] | 4186 | 29.4 | 6.57 | 1816.7 |
| 4 | 76.02 [71.74, 80.31] | 12.02 | 2645 [2479, 2812] | 4175 | 29.4 | 6.40 | 1814.2 |

Paired active-wall ratios T(1)/T(N): 1.799 [1.714, 1.884] for two arenas; 3.330 [3.175, 3.486] for four. Corresponding **empirical action-throughput efficiencies** are 0.900 [0.857, 0.942] and 0.833 [0.794, 0.872]. These are seed-level paired 95% Student-t intervals with n=5, not a claim that CPU computation is 3.33× faster. Per-run values, end-to-end ratios, per-arena ticks/seeds, terminal counts, CPU and RAM are in the raw CSV. Goal count averaged 28.2, 27.6 and 26.4 respectively; physical/terminal workload differed. CPU% is UE process CPU time normalized over 32 logical processors. Four-arena runs have about two 1 Hz CPU samples each, so CPU averages are coarse. No computational saturation or global optimal arena count was established.

Figures: `throughput.png`, `speedup.png`, `efficiency.png`, `cpu.png`, `memory.png`. All are derived from raw Runs, with the five seed observations and their CI. The `speedup` label denotes paired **wall-time ratio for 120 accepted actions**, not equal CPU work.

## Shared-Q clock and synchronization measurements

At source `c8d515e`, Runs 8120/8121 (one arena), 8122/8123 (two) and 8124/8125 (four) used paced/uncapped fixed 60 Hz, GoalOnly, the same interleaved seed base 14500, eight completed episodes total, episode-boundary barriers and fresh shared Q. Each within-arena-count pair passed the independent shared-Q and numerical contracts: exact accepted/finalized/committed counts, canonical update order, no unattributed reward, Q difference at most 5.82e-10 and matching greedy actions. Across **different** arena counts, accepted transitions were 63, 45 and 49; hence these runs cannot establish shared-Q sample-efficiency or scaling at an equal transition budget.

| Arenas | Mode | Updates | Barriers | Active wall (s) | Core Q-update time (ms) | Checkpoint-write time (ms) | Total measured barrier phases (ms) | Cumulative pair wait (s) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | paced / uncapped | 63 | 8 | 41.227 / 2.411 | 0.052 / 0.040 | 4.031 / 4.692 | 4.219 / 4.862 | ~0 / ~0 |
| 2 | paced / uncapped | 45 | 4 | 18.841 / 1.188 | 0.028 / 0.024 | 1.932 / 1.714 | 2.040 / 1.811 | 5.484 / 0.276 |
| 4 | paced / uncapped | 49 | 2 | 12.150 / 0.763 | 0.019 / 0.016 | 0.975 / 0.854 | 1.049 / 0.921 | 15.998 / 0.683 |

The new `shared_q_barrier_phases.csv` separates Q update, lifecycle logging, checkpoint serialization/write, and policy distribution plus next-episode scheduling. Checkpoint I/O dominates the **measured barrier-phase** time in these tiny tables. `shared_q_barriers.csv` records cumulative waiting per collector. Collector wait intervals overlap in wall time and must not be added as if serial overhead. The 4-arena paced run shows substantial imbalance, but these different transition budgets prevent causal attribution of scaling loss. Initial checkpoint write and final CSV/log output are not included in the per-barrier phases. This measurement is more complete than the older core-only `BarrierWallSeconds`, yet still not a full profiler trace.

The final partial-barrier probe exposed a real scheduling defect: Run 8130 (`sync-episodes=2`, three episodes per arena) stalled after one episode per collector because the manager never scheduled an episode below the quota. It timed out and is retained as a failed diagnostic. The minimal fix schedules another episode only while that collector is below quota and no barrier was just published. Current-source Run 8131 then completed 12/12 episodes, 158 accepted/finalized/committed transitions, one full plus one final partial barrier, zero unattributed reward and zero errors. The shared-Q contract passed. C++ Automation now tests a two-episode interval and final partial flush.

## Learning-quality control and state limitation

GoalOnly remains a success ceiling. For a nontrivial control, **ordinary nonaccelerated** Medium shared-Q used one physical arena, three independent training seeds 15000/16000/17000, eight episodes each (Runs 8143–8145). Run 8140 attempted 20 episodes but stopped at 17 due a wall timeout; it has no complete summary and is excluded. The three completed Runs had 133/113/110 Q updates, zero engine errors and 0/24 GoalReached; all 24 ended BotKilledByDrone. This is a small unequal-transition exploratory pilot, not a balanced learning-budget comparison.

Frozen evaluation on common holdout seeds 19000/26919/34838/42757/50676 loaded the untrained empty table (Run 8150) and the three trained tables (8151–8153). All four evaluation Runs had zero Q updates, unchanged table hashes and 0/5 GoalReached, 5/5 deaths. Mean reward: -0.9649 untrained versus -0.9734, -0.9745, -0.9783 trained. Mean simulated survival: 5.99 s versus 7.46, 8.04, 7.85 s. Trained policies selected TowardCover 6/8/8 times and RandomMove 4/6/1 times; untrained selected only TowardGoal. No success threshold was reached, and longer survival alone does not demonstrate useful learning. Raw episode curves and actions are in `medium_learning_pilot.csv`, `medium_frozen_evaluation.csv` and `medium_learning_pilot.png`.

`FDSimSynchronizedQCore::StateFromObservation` maps Observation v2 to relative goal X/Y in 100 cm bins plus **one cover-availability bit**. It does not encode drone position, distance, direction or line of sight. Thus states with different interception risk can alias. This is a source-confirmed limitation for drone avoidance; no representation or reward was silently changed. A separately versioned state-representation variant and controlled intermediate scenario would be needed before making a Medium learning-quality claim.

## Medium terminal gate, verification and decision

No current-source natural DroneCrashed was observed in the ordinary Medium controls (Run 8035, 8143–8145, 8150–8153); those episodes predominantly ended in bot death. `ADSimDronePawn::OnDroneHit` calls `DroneExplode()` for an actor tagged `Environment`, but a valid collision yielding a natural DroneCrashed and attributable terminal reward has not been demonstrated under this source. Historical Run 6840 used another revision. No collision or reward was fabricated. Medium hybrid and accelerated PPO remain disabled.

UE 5.8 build PASS (`Saved/Logs/Phase6C2_BuildFinal.log`); DSim Automation 14/14 PASS (`Saved/Logs/Phase6C2_Automation.log`); Python 73/73 PASS (`Saved/Logs/Phase6C2_PythonTests.log`); independent shared-Q contracts PASS for paired hybrid Runs, Medium completed pilots and partial-barrier Run 8131. The repeated scripted benchmark supports **higher accepted-action throughput with more co-located arenas in this tested GoalOnly configuration**, with seed-level uncertainty. It does **not** establish computational saturation, a globally optimal N, faster shared-Q learning, or better policy quality.
