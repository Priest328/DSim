# Tactical Medium Hybrid V1: accelerated clock and fixed-workload validation

## Frozen protocol and scope

The protocol was committed before new runs (`6d1394c`) in [`hybrid_medium_acceleration_v1.json`](../Python/DSimBridge/configs/hybrid_medium_acceleration_v1.json), SHA-256 `578AE338CB2435225605EDB17938D82250E4065878DAF35EC3221083E29026DB`. Map SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. TacticalMediumHybridV1 scenario SHA-256: `6A2C8EFC70444C7E8ED0147DFB9F92EE557546CD60C7C52E9063BBBBD68FFCE3`. Runtime UE DLL SHA-256 was `c61a72c0929a3f4fece2a8dda3cfb7a907cdf02ef87f4503d1fd80b30aaa6f3b` across sampled training, benchmark and evaluation manifests. The clean Git source revisions differ only in orchestration: training `9828d8c`, scripted benchmark `1491ff0`, frozen evaluation `a644df1`; the tracked UE source and DLL hashes match. Per-run manifests give the full source snapshot, engine, hardware and command.

The bounded learning comparison used v1/v2 shared Q, 1/2/4 physical arenas, two paired seeds (11710, 11711), two **natural episodes per arena**, fixed 60 Hz, one-episode synchronization and fresh Q. This is a contract probe, not a 30- or 300-episode quality study. The scripted performance matrix used five independent UE process repetitions (seeds 11810–11814) per clock/arena configuration, 120 **accepted** TowardGoal actions total, balanced exactly among arenas. Frozen checkpoints were evaluated on Pair 0 with development seeds 9720–9722. Final holdout 19900/29900 was not used.

Predeclared exact requirements were action/finalization/update identity, natural reward accounting, policy versions, independent arena/episode identity and checkpoint provenance. Numerical bounds were 1e-8 for Q, 1e-5 for reward/observation, 0.01 cm for physical position; larger differences require their first step and cause to be reported. Matching terminal outcomes alone is insufficient.

## Existing 9228–9231 divergence and new root-cause evidence

The original same-source v2 pair 9230/9231 first separated at Pair 1, episode 2, local step 360 (world step 1601). Paced drone position remained `(276.855, -15765.649, 207.345)` cm; uncapped had already moved to `(288.678, -15769.891, 206.561)` cm. Both step rows listed `Root|Autopilot|AttackRun`, `Move To`, and the same bot action. The next paced step reached approximately the previous uncapped position. The existing trace does not record the exact StateTree task callback order for that step, so its specific trigger remains unproven. This is a physical one-tick scheduling difference, not a Q serialization artifact. The old pair still had equal discrete action/outcome records; that does not make its physical trajectory equivalent.

New current-source seed 11711 exposes a **confirmed related boundary mechanism**: in Runs 9702/9703, at frame 463, paced `TryPrepareAttackDive()` rejected cooldown with logged `elapsed=2.000`, while uncapped started a new attack. The code compares floating-point `CurrentTime - LastAttackTime < AttackCooldown`; the printed three decimals conceal the threshold side. At world step 465 paced changed from `AttackRun` to `PursueTarget`, while uncapped continued the dive. First position separation above 2 cm was 10.07 cm at step 465; the maximum was 19.93 cm. The same seed-specific pattern occurred in all six v1/v2 × 1/2/4 pairs, with five sampled AI-state disagreements per pair. This confirms a floating-point cooldown boundary for the **new** reproduction; it does not prove that the older Pair 1 event had the identical trigger. No attack, collision or reward rule was changed to conceal it.

## Short shared-Q contract and frozen policies

All 24 new training runs, Runs 9700–9723, passed the independent shared-Q artifact contract: accepted/finalized/committed counts match, two natural episodes per participating arena, valid policy versions, zero unassigned attributable terminal reward and complete checkpoints. For all 12 paced/uncapped pairs, action/state/next-state/terminal/policy-version records and natural outcome categories matched after alignment by pair, episode and action identity; collision-event multisets also matched. Q key sets and greedy actions on their union matched. Exact Q hashes sometimes differed; the largest absolute Q-value difference was `7.45e-9`, below the predeclared 1e-8 numerical bound. [Per-run training table](data/hybrid_medium_acceleration/training_runs.csv), [paired numerical and physical contract](data/hybrid_medium_acceleration/paired_training_contract.csv), and [raw comparison JSON](data/hybrid_medium_acceleration/paired_training_comparisons.json) link to manifests and traces.

Six seed-11711 pairs violated the 0.01 cm physical tolerance, reaching 19.93 cm maximum drone separation. Seed 11710 pairs stayed within 0.0015 cm in sampled bot/drone positions. Thus the **short discrete learner contract passed**, while full paced/uncapped Medium trajectory equivalence **failed**. The unchanged reward/terminal results in this sample do not bound effects over longer episodes or other seeds.

Frozen evaluation Runs 9900–9971 completed 72/72 one-arena development episodes with epsilon zero, zero Q updates and unchanged checkpoint SHA-256. Each paced/uncapped checkpoint pair produced the same terminal outcomes and returns on three common evaluation seeds. Across the two training seeds, v1/v2 at one and two arenas achieved 6/6 goals per clock; four-arena v1/v2 achieved 5/6. These short models do not establish learning superiority. [Frozen episode table](data/hybrid_medium_acceleration/frozen_evaluation.csv) gives every checkpoint and episode source.

## Scripted equal-action throughput

Runs 9800–9829 all completed **120/120 accepted actions**, with per-arena quotas of 120, 60+60, or 30+30+30+30. The final partial episode was classified `StoppedManually`, not Timeout. All runs had complete manifests, zero reported UE errors and source-linked [raw run table](data/hybrid_medium_acceleration/fixed_workload_runs.csv). Five repeats per cell had identical world-step and arena-tick counts, so the intervals below quantify process timing variation for this specific scripted workload; the different seeds did not diversify these trajectories.

| Clock | Arenas | Actions/active s, mean ± 95% t CI | Active wall s | End-to-end wall s | Paired active-time ratio vs 1 | CPU %, normalized UE process | Peak RAM MB | World ticks | Summed arena ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| paced | 1 | 1.683 ± 0.003 | 71.31 | 87.22 | 1.000 | 1.18 | 1830 | 4260 | 3711 |
| paced | 2 | 3.386 ± 0.001 | 35.44 | 44.62 | 2.012 ± 0.004 | 1.19 | 1819 | 2110 | 3732 |
| paced | 4 | 6.626 ± 0.012 | 18.11 | 27.18 | 3.938 ± 0.010 | 1.27 | 1813 | 1070 | 3792 |
| uncapped | 1 | 21.755 ± 0.168 | 5.52 | 14.69 | 1.000 | 6.56 | 1826 | 4260 | 3711 |
| uncapped | 2 | 40.960 ± 1.081 | 2.93 | 11.97 | 1.883 ± 0.052 | 6.28 | 1816 | 2110 | 3732 |
| uncapped | 4 | 69.025 ± 1.255 | 1.74 | 10.82 | 3.173 ± 0.046 | 5.58 | 1815 | 1070 | 3792 |

Paired uncapped/paced active-time ratios were 12.93 ± 0.09, 12.10 ± 0.32 and 10.42 ± 0.19 for 1/2/4 arenas (95% t half-width, n=5; [source-linked ratios](data/hybrid_medium_acceleration/clock_acceleration_statistics.csv)). End-to-end gains are smaller because each independent run starts UE; uncapped mean end-to-end actions/s were 8.18, 10.04 and 11.12. Uncapped within-clock empirical efficiencies were 100%, 94.1% and 79.3% for 1/2/4; paced four-arena efficiency was 98.4%. These are **throughput ratios under intentional pacing and changing world-tick counts**, not CPU computational speedups or an optimum arena count. Summed arena ticks differ by about 2.2% between one and four arenas and are only a rough physical-work indicator, not an exact Chaos/nav cost. Natural goal completions also differ (9/8/8 per 1/2/4 cell), with 1/2/4 administrative final stops. See [statistics](data/hybrid_medium_acceleration/fixed_workload_statistics.csv), [throughput](data/hybrid_medium_acceleration/throughput.png), [arena scaling](data/hybrid_medium_acceleration/arena_scaling_ratio.png), [CPU](data/hybrid_medium_acceleration/cpu.png), [RAM](data/hybrid_medium_acceleration/memory.png), and [arena ticks](data/hybrid_medium_acceleration/arena_ticks.png).

The scripted benchmark has no shared-Q barrier or checkpoint overhead by design. In the 24 short learner runs, mean total **measured barrier-phase** time per run was 0.0020/0.0021/0.0025 s for 1/2/4 arenas, including mean checkpoint serialization of 0.0019/0.0019/0.0023 s. Mean sums of collector waiting counters were 0/11.16/58.03 s respectively; waits overlap between collectors and **must not** be added to wall time. These measurements are in [training_runs.csv](data/hybrid_medium_acceleration/training_runs.csv) and the raw `shared_q_barrier_phases.csv`/`shared_q_barriers.csv` for each run. The learner runs have unequal action totals and two seeds, so they cannot provide a matched-workload learning-synchronization speedup estimate. No learning sample-efficiency advantage follows from this benchmark.

## Verification and readiness

- UE 5.8 Development build: PASS (`Saved/Logs/HybridMediumAcceleration_Build.log`). DSim editor Automation: **18/18 PASS**, zero failures (`Saved/Logs/HybridMediumAcceleration_AutomationEditor.log`); game-mode runtime Automation: **4/4 PASS** (`Saved/Logs/HybridMediumAcceleration_Automation.log`). Python regression: **98 passed, 15 subtests passed**. Independent shared-Q contracts: 24/24 training and 72/72 frozen evaluation PASS. `git diff --check`: PASS before result commit.
- Paced Medium v1/v2: technically ready for further **bounded** shared-Q work under the previously qualified physical arenas; no policy-quality advantage is established.
- Uncapped Medium v1/v2: valid for the specific scripted throughput measurement and short numerical/discrete contract, but **not approved as a physically equivalent replacement for paced Medium training**. The cooldown threshold / StateTree phase divergence requires a separately versioned correction and repeated physical validation before longer uncapped RL. No 300-episode run is authorized by these results.
- Multiple arenas still share one UWorld and Game Thread. Normalized process CPU is not per-thread utilization; low CPU alone cannot establish saturation or a global optimal arena count.

Reproduce the read-only checks from the repository root:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_medium_acceleration.py status
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_medium_fixed_workload.py status
uv run --with matplotlib --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_medium_acceleration_report.py
uv run --with pytest --with-requirements Python/DSimBridge/requirements.txt python -m pytest Python/DSimBridge -q
```

The `execute`/`evaluate` commands resume only missing RunIds and refuse invalid existing runs; they must never be run concurrently with another UE batch. Raw manifests, step/action/event traces, barrier phases, checkpoints and process samples remain under `Saved/Experiments/Run_<id>/` without modifying historical data.
