# Experimental validation: benchmark reliability and PPO diagnosis

Date: 2026-12-17. Work branch: `experiment/reliability-validation`. Source state is the HEAD shown by `git rev-parse HEAD` plus the uncommitted changes listed by `git status --short`; every new runtime run includes a `source_snapshot.zip` and manifest. Historical raw data were read only. The current map SHA-256 is `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`.

## Confirmed causes and fixes

The prior benchmark divided 100 episodes by arena count, dropping the remainder for non-divisors. `benchmark_contract.episode_budgets` and `-DSimEpisodeBudgets` now distribute the exact total. Run_6200 demonstrates four episodes on three arenas as 2+1+1, with four unique episode keys. The C++ manager accepts requests up to 16 only when that many physical PairConfigs exist and geometry/NavMesh validation succeeds. This map has four configured pairs, so 8/16 remain blocked; references are never duplicated to simulate more arenas. Per-pair seed streams and interleaving remain in effect. The opt-in `DSimScriptedPolicy=TowardGoal|Cycle` uses independent backend counters and frozen Q updates; the historical learning mode is unchanged. The Python runner accepts a diagnostic TimeScale above one and records policy, scale, budgets, source snapshot, hardware, CPU/RAM, executed actions, simulated time, and common run wall time. GPU metrics are unavailable in the `-nullrhi` runner. The proposed 45-case matrix in `parallel_benchmark_v2.json` is a plan, not validated data; its runtime gate is deliberately unsatisfied. The old v1 configuration remains unchanged.

Historical PPO Run_2100 trained for 2048 valid executed transitions and observed no GoalReached: 55 bot deaths, six timeouts and one drone crash. Run_2101 evaluated 50 episodes, all timeouts, selecting TowardCover 6535 times and TowardGoal zero times. The trained checkpoint assigns mean reset probabilities about [0.0901 Goal, 0.7979 Cover, 0.1120 Random], so deterministic argmax explains repeated Cover selection. Trace audit found 50 cover-reached events in evaluation, zero repeated events in the same episode, and UE/Python reward discrepancy below 0.00005. Thus repeated cover bonus exploitation is not supported by these traces. Cover can be selected when unavailable because the three-action space is fixed; the new Gym info exposes cover availability at action time without changing action mapping or legacy checkpoint compatibility. Standard SB3 PPO does not use this flag for masking. Reward v2 formulas were not rebalanced; opt-in `DSimRewardAudit` records progress, cover and other reward components. Avoiding -1 death while failing to discover +1 goal is a plausible cause of collapse, not a proven causal attribution.

A controlled opt-in `DSimGoalOnlyValidation` gives one pair a reachable goal 1500 UE units ahead and disables the drone, leaving action, observation and reward schemas intact. Fixed TowardGoal Run_6210 reached the goal in 3/3 episodes. PPO Run_6220 trained from fresh weights for 256 valid transitions (nine completed episodes), saved `initial_model.zip` and `ppo_model.zip`, and had finite metrics. Run_6221 loaded the checkpoint and reached the goal in 2/2 deterministic evaluation episodes, with no `learn()` in evaluation. Evaluation used a new UE run but the same Python process. This is a pipeline and reachability control, not proof of convergence in Medium. It is also too small to establish an improvement over untrained PPO; no independent pretraining evaluation was performed.

## Actual short diagnostics

| Run | Arenas | TimeScale | Completed | Actions | Wall s | Goal | Bot killed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6200 | 3 | 1 | 4 | 19 | 8.985 | 0 | 4 |
| 6201 | 1 | 1 | 3 | 28 | 16.255 | 0 | 3 |
| 6202 | 1 | 5 | 3 | 90 | 9.820 | 2 | 1 |
| 6203 | 1 | 10 | 3 | 79 | 4.473 | 1 | 2 |
| 6210 | 1 goal-only | 1 | 3 | 19 | 12.767 | 3 | 0 |
| 6220 | 1 goal-only PPO train | 1 | 9 | 256 | 266.067 | 9 | 0 |
| 6221 | 1 goal-only PPO eval | 1 | 2 | 13 | 21.225 | 2 | 0 |

Runs 6201–6203 used the same three episode seeds. Different action counts and outcomes at x5/x10 confirm changed simulation behavior; their wall times cannot be interpreted as pure hardware speedup. Run_6200 has a different total workload and cannot serve as a scaling baseline for 6201. Three seeds in one repeat provide no reliable saturation estimate or statistical performance claim.

## Tests and coverage

UE 5.8 Development Editor build: PASS (`Saved/ReliabilityValidation/post_test_build.log`). UE Automation: 12 completed, 0 failed, eight clean successes and four successes with warnings (`Saved/ReliabilityValidation/UEAutomation/index.json`). The new `DSim.Policy.ScriptedIsolation` test passes. Python: 40/40 tests pass (`Saved/ReliabilityValidation/python_final_tests.log`). Coverage branch mode: whole Python directory 1439/3658 statements (39.34%) and 338/1164 branches (29.04%). Production Python only: 879/3079 statements (28.55%) and 264/1078 branches (24.49%). `Saved/ReliabilityValidation/coverage_final.json` contains each module, including zero-coverage CLI scripts. C++ coverage was not measured: this UE/MSVC build is uninstrumented, and no compatible coverage collector was found. The thesis 80% target is not met or claimed.

Existing tests also cover reward-once, observation schemas, four Q-update implementations, arena isolation, seeded RNG, bridge stale replies, and PPO unexecuted-action handling at rollout boundaries. Action mapping remains Python 0/1/2 to UE 1/2/3. The trace audit tool rejects nonfinite/incorrect observations and reports unexecuted responses separately.

## Reproduction

Run commands from the integrated project root with the working tree/source snapshot specified by each manifest:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/policy_diagnostics.py --output Saved/ReliabilityValidation/ppo_audit_new.json
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py --config Python/DSimBridge/configs/parallel_benchmark_v2.json --repeats 3 --dry-run execute
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_runtime_probe.py execute --arenas 3 --total 4 --run-id <new-id> --policy TowardGoal --time-scale 1
uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py'
```

Each real probe requires a fresh RunId. Full benchmark execution requires matching gate evidence for every arena/scale/policy case. To extend to 8 or 16, configure and validate independent actors and local geometry in a separate map; the current map cannot support those counts. TimeScale 5/10 needs a scenario-specific physics and navigation study before inclusion in scaling estimates. A statistically meaningful thesis matrix needs at least three repeats of comparable complete work at validated arena counts, plus workload-normalized action and simulated-time throughput. PPO needs controlled pretraining evaluation, then repeated seeds/full Medium training and holdout evaluation. Neither the 45-case matrix nor those longer PPO experiments were run here.

## Changed files

C++: `DSimSimulationManager.cpp` (safe counts, exact budgets, goal-only control), `DSimPolicyBackend.h/.cpp` (fixed policies), `DSimBotAgentComponent.cpp` (opt-in reward diagnostics), `Tests/DSimBotAgentTests.cpp` (contract tests). Python: `benchmark_contract.py`, `parallel_benchmark.py`, `parallel_runtime_probe.py`, `cpp_smoke.py`, `policy_diagnostics.py`, `gym_env.py`, `ppo_smoke.py`, `test_benchmark_contract.py`, `test_policy_diagnostics.py`, and `configs/parallel_benchmark_v2.json`. All new runs are under `Saved/Experiments/Run_6200` onward; diagnostic logs/audit/coverage are under `Saved/ReliabilityValidation/`. No historical experimental CSV/JSON was modified.

## Phase 4 equal-episode diagnostic (not a scaling estimate)

Runs 6230, 6231 and 6232 used one fixed TowardGoal policy, TimeScale 1, the same four seed values and four total completed episodes. The measured actions were 39, 30 and 8; simulated seconds were 20.3778, 16.2611 and 5.5694. Wall times were 23.6238, 9.4228 and 1.6580 seconds. Apparent wall ratios 2.507× and 14.248× are **not computational speedup**, because actual simulated work changed strongly with arena count. Process CPU averages were 7.145%, 6.807% and 4.201% of logical-core capacity. This is one tiny diagnostic repeat; it cannot support a confidence interval, saturation point or optimal N*. Raw measurements and three graphs are in `Saved/ReliabilityValidation/equal_episode_diagnostic.csv` and `equal_episode_{throughput,cpu,ram}.png`; run folders and probe proofs contain the full telemetry. The source of action-count divergence needs a controlled fixed-length workload or workload normalization and independent repetitions before scaling conclusions.

For a future valid search, define Φ(N) = completed *executed actions per wall-clock second* at TimeScale 1 under a fixed scripted workload, constrained by a validated scene, peak UE RAM below a documented resource limit, and zero run errors. Compare simulated-seconds throughput and terminal distributions as behavioral checks. An observed maximum among only 1/2/4 would identify an N* over that restricted set only. No such maximizer is estimated from these diagnostics. GPU utilization is unavailable in `-nullrhi`; total-machine CPU was not sampled, so process CPU must not be relabeled as machine utilization.

Phase 4 Python regression after adding Wilson and seed-level summary helpers: 42/42 PASS (`Saved/ReliabilityValidation/python_phase4_tests.log`). These helpers are not a substitute for independent training repeats.

Phase 5.2 exact-action diagnostic: opt-in manager/runner mode reconciles accepted transitions and stops after the exact per-pair action quota; failed Runs 6250/6251 and wrapper-failed Run 6252 are preserved. Contract Runs 6253–6255 achieved eight actions on 1/2/4 arenas but had 185/122/42 world ticks, so the scaling workload was physically unequal. Five measured one-arena repeats per FPS mode (Runs 6261–6265 and 6267–6271) each achieved 16 actions. Mean action throughput 1.560 vs 1.546 actions/s; paired difference -0.014, 95% CI [-0.251, 0.223]. Uncapped world ticks averaged 10,745 vs 301, so no pure computational speedup or saturation claim follows. Full evidence: [CPU root-cause report](cpu_bottleneck_root_cause.md), `Saved/ReliabilityValidation/fixed_workload_statistics.json` and raw Run folders. UE Automation 12/12 without FAIL; Python 45/45.
