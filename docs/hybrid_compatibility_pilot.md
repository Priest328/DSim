# Phase 6C.0 — Safe hybrid compatibility pilot

## Decision

**One-arena GoalOnly pilot: transition-level compatibility observed under the Phase 6A tolerances. Phase 6C.1 multi-arena hybrid training: NOT READY.** Five clean-source paired seeds matched actions, terminal outcomes, observations and rewards within tolerance, policy-version history, and exact accepted/finalized/committed counts. Only **2/5** pairs produced bitwise-identical final Q-table hashes. A current-source `DroneCrashed` terminal event was not reproduced. This report does not claim learning convergence or full Chaos callback equivalence.

## Compatibility audit and implementation

The previous Python and C++ guards rejected shared-Q with fixed-step because fixed clock had only fixed-action, timeout and single-backend pilot paths; shared-Q barriers had not been checked against deterministic BT, navigation sampling or fixed world timers. `--hybrid-goalonly-pilot` / `-DSimHybridGoalOnlyPilot` opens only one physical arena, GoalOnly, fresh shared Q, episode-boundary synchronization, fixed 60 Hz, TimeScale 1, deterministic BT service, timer quantization, navigation block-boundary quantization and per-step trace. It forbids transition barriers, scripted action control, frozen evaluation, action quotas, other arena counts or rates. Ordinary shared-Q plus arbitrary fixed-step remains rejected. No ordinary RL or reward formula changed.

`cpp_smoke.py` and `DSimSimulationManager.cpp` enforce the restriction independently. The manager now subscribes the hybrid probe to its existing fixed-step executed-transition trace; this adds observations/rewards to `transition_trace.csv` without changing the learner. `hybrid_pilot_contract.py` reuses Phase 6A tolerances (sampled position <=0.01 cm, observation/reward <=1e-5, exact action/order/terminal agreement), checks the strict shared-Q contract, clean source/map/binary identity, episode policy versions and final Q hashes. CLI guard and policy-history regression tests were added.

## Environment and raw evidence

UE 5.8, DSimEditor Win64 Development, Windows 11, 16 physical / 32 logical CPU cores, 31.18 GiB RAM, NullRHI. Final five-pair source SHA: `b62b5bd8136a09d05dec278fcf782ed1c603101e`; worktrees clean in each paired manifest. UE DLL SHA-256: `67a1ac682176df928d5470ed5fa97ec97252d34285874a2b6661847ff1649bc8`; `L_TestMap.umap` SHA-256: `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Reward/Observation v2, stable cover, seeded RNG, episode interval 1, two GoalOnly episodes per Run. Each pair uses identical scenario seed; holdout seed base 9900 was separate. Runtime config and all hashes are in each `manifest.json`.

Raw Runs: `Saved/Experiments/Run_7826`–`Run_7829` and `Run_7830`–`Run_7835`. Pair comparisons: `Saved/ReliabilityValidation/Hybrid/pair_*.json`; per-run and aggregate measurements: `pilot_repeats_final.csv` / `pilot_repeats_final.json`. Each Run preserves `step_trace.csv`, `transition_trace.csv`, `event_trace.csv`, `shared_q_transitions.csv`, `shared_q_barriers.csv`, `shared_q_action_lifecycle.csv`, checkpoints, episode summaries, performance samples, run summary, manifest and UE log (`Saved/Logs/DSim_Cpp_<id>.log`). Earlier Runs 7800/7801, 7810/7811 and 7820–7825 are retained as development/diagnostic evidence and excluded from the final same-SHA statistics.

| Seed | Paced / uncapped Run | Actions and Q updates (each) | World steps (each) | Strict Q hash | Trace contract | Active wall s, paced / uncapped | End-to-end wall s, paced / uncapped |
| ---: | --- | ---: | ---: | --- | --- | ---: | ---: |
| 6500 | 7826 / 7827 | 9 | 378 | equal | PASS | 6.565 / 0.583 | 15.180 / 9.174 |
| 6600 | 7828 / 7829 | 10 | 409 | different | PASS | 7.069 / 0.635 | 16.189 / 9.149 |
| 6700 | 7830 / 7831 | 9 | 378 | equal | PASS | 6.540 / 0.579 | 15.166 / 9.164 |
| 6800 | 7832 / 7833 | 39 | 1265 | different | PASS | 21.317 / 1.532 | 30.186 / 10.169 |
| 6900 | 7834 / 7835 | 9 | 378 | different | PASS | 6.543 / 0.605 | 15.164 / 9.163 |

All 5/5 pairs have identical per-step accepted action sequences, episode outcomes, terminal flags, policy-version histories and world-step counts; `UnattributedRewardTotal=0`, `ErrorCount=0` and no StateTree errors. Maximum paired bot-position deviation was 0.001 cm, observation component difference 1e-6 and transition reward difference 8e-9. Those small reward differences produce final Q-value differences up to 1.56e-9 and different exact hashes in 3/5 pairs. This is floating-point sensitivity, not evidence of missing updates, but the specified *identical Q-table* criterion is not met. Seed 6800 had 1281 versus 1249 collision callbacks despite matching terminal/transition behavior; callback-level physics equivalence is not established.

Across the five paired seeds, mean active paced/uncapped wall ratio was **11.68** (sample SD 1.26; paired t 95% CI [10.12, 13.25]). Mean end-to-end ratio including UE startup was **1.94** (SD 0.58; 95% CI [1.22, 2.66]). Mean active Q updates/s: 1.47 paced and 17.41 uncapped. Mean simulated seconds per active wall second: 0.968 and 11.320. These are one-arena GoalOnly execution measurements, not learning or multi-arena speedups. Process CPU% averaged 0.93 paced and 5.48 uncapped, normalized across 32 logical processors; uncapped Runs had only 1–2 samples each, so their CPU averages are low-resolution. Mean peak UE RAM was 1810.7 and 1807.8 MB. GPU metrics are unavailable under NullRHI. `BarrierWallSeconds` measures only the core synchronization call, not checkpoint I/O or all waiting overhead; raw per-pair waits are in `shared_q_barriers.csv`.

Frozen holdout Runs 7840/7841 loaded the identical final Q table from Runs 7810/7811 on common episode seeds 9900/17819/25738. Both completed 3/3 GoalReached, had 13 executed actions, zero Q updates and unchanged table hash. GoalOnly is already an easy success ceiling, so these results verify save/load and evaluation isolation, not improved sample efficiency.

## DroneCrashed terminal gate

Separate current-source, non-hybrid Medium Runs 7850–7854 used seeds 8100–8104, one arena, transition interval 2 and a four-accepted-action quota. All five naturally ended in `BotKilledByDrone`; their strict shared-Q contracts passed with no lost reward. No `DroneCrashed` occurred. Historical Run 6840 observed a crash under another source SHA and does **not** close the current-source gate. The administrative action quota is not a natural success and is not used as one. No collision or reward rule was changed to force a crash.

## Verification and reproduction

UE build: `Saved/Logs/Phase6C0_BuildTrace.log` PASS. UE Automation: `Saved/Logs/Phase6C0_Automation.log` 14/14 DSim PASS. Python: `Saved/Logs/Phase6C0_PythonTestsFinal.log` 66/66 PASS. Shared-Q contract passed for all ten final paired Runs and five Medium crash attempts. `git diff --check` passed.

From the project root, choose unused RunIds and run the paired pilot sequentially:

```powershell
$base = @('Python/DSimBridge/cpp_smoke.py','--pair-limit','1','--benchmark-arenas','1','--all-pairs-rl','--episodes','2','--time-scale','1','--difficulty','Medium','--difficulty-pairs','0','--goal-only','--scenario-seed','6500','--reward-version','2','--observation-version','2','--stable-cover','--seeded-training-rng','--parallel-seed-interleave','--exact-episode-limit','--shared-q','--sync-episodes','1','--fixed-simulation-fps','60','--deterministic-bt-service','--quantize-fixed-timers','--quantize-nav-block-detection','--trace-fixed-steps','--hybrid-goalonly-pilot','--timeout','180')
uv run --with-requirements Python/DSimBridge/requirements.txt python @base --run-id 7900 --fixed-clock-mode paced
uv run --with-requirements Python/DSimBridge/requirements.txt python @base --run-id 7901 --fixed-clock-mode uncapped
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/hybrid_pilot_contract.py Saved/Experiments/Run_7900 Saved/Experiments/Run_7901 --output Saved/ReliabilityValidation/Hybrid/pair_7900_7901.json
```

The contract exits nonzero if the final Q hashes differ, even when transition differences remain within Phase 6A tolerances. This deliberately prevents a silent exact-equivalence claim.

## Phase 6C.0.1 follow-up

The separate audit in [hybrid_numerical_validation.md](hybrid_numerical_validation.md) retains exact hashes and establishes a tolerance-based Q and greedy-policy contract. Five original pairs passed at 1e-8 absolute Q tolerance; three retain unequal exact final hashes. Two longer one-arena pairs (Runs 7900/7901, 7910/7911) also passed the numerical and frozen-holdout contracts. A separately guarded two-arena GoalOnly pilot (7950/7951) passed exact transition accounting, canonical committed update order, numerical Q comparison and frozen holdout (7952/7953). Independent callback interleaving differed; the committed Q-update order did not. UE build, 14 DSim Automation tests and 71 Python tests passed. This supersedes the older one-arena-only Phase 6C.1 gate below for GoalOnly correctness probing; Medium remains blocked by missing current-source DroneCrashed evidence.

## Phase 6C.1 gate

**NOT READY for 2/4-arena hybrid training.** First investigate whether the observed sub-nanounit Q differences are acceptable under a documented numerical reproducibility contract; do not relabel unequal hashes as identical. Reproduce and inspect a current-source DroneCrashed natural terminal. Then run one-arena longer multi-episode controls and check callback-level effects where relevant. Only afterward stage 2-arena GoalOnly paced/uncapped, then 4-arena GoalOnly, with common seeds, policy versions and exact transition accounting. Medium hybrid training remains a later separate gate. Full per-arena suspension and shared-policy redesign are outside this phase.
