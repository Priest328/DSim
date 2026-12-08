# DSim thesis training release candidate — preflight status

**Status: NOT READY for final training.** This report records the tested subset and gates that remain. No long PPO or tabular training was started.

## Code and geometry

- Branch: `thesis-training-rc`, based on clean `ue58-drone-baseline` at `b620541`.
- UE: 5.8, `DSimEditor Win64 Development`, build **PASS**.
- Map: Git `Content/Maps/L_TestMap.umap`, SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7`. This differs from the original worktree's uncommitted map; historical runs must not be mixed with these results.
- Original worktree at `E:\projects\ds\DSim` was not edited or merged. No push.
- Release baseline time scale: `slomo 1`. `slomo 10` previously produced a Floor collision and is excluded pending diagnosis.

## Changes and tests

The `DSim.Agent.Lifecycle` crash was caused by its test fixture creating an agent component under the transient package. `SubmitActionWithObservation()` requires an actor owner for its start position. The fixture now creates a transient actor owner; production RL transition code is unchanged (`e421eab`). All three UE automation tests passed together in `Saved/Logs/DSim_Automation_RC.log`: `DSim.Agent.Lifecycle`, `DSim.Bridge.StaleReply`, and `DSim.Drone.NavigationGeometry`.

The Medium profile's explicit pair list had parsed only pair 0 from `0,1`, because UE's `FParse::Value` stopped at the comma. The separator option is now disabled (`39067b7`). Run 713 is retained as a **failed scope check**. Run 714 passed the two-pair scope check: both pair 0 and pair 1 logged Medium for all three episodes; each wrote a separate summary and telemetry directory. Python unit tests: **9 passed, 8 subtests passed**. Real SB3 `check_env` passed for observation v1/reward v2 (Run 717) and observation v2/reward v2 (Run 718), one further episode each. These runs used seed base 6100 and time scale 1.

| Check | Result | Evidence |
| --- | --- | --- |
| UE 5.8 build | PASS | UBT `DSimEditor Win64 Development` after pair parsing change |
| UE automation | PASS, 3/3 | `Saved/Logs/DSim_Automation_RC.log` |
| Python unit tests | PASS | 9 tests, 8 subtests |
| Two parallel pairs, Medium | PASS, 3 episodes each | `Saved/Experiments/Run_714`, `Saved/Logs/DSim_Cpp_714.log` |
| Real `check_env`, v1/v2 | PASS | `Saved/Experiments/Run_717`, `Run_718` |
| Eight parallel pairs | FAIL: 3/8 produced summaries | `Saved/Experiments/Run_715`, `Saved/Logs/DSim_Cpp_715.log` |
| PPO 512–1024 step smoke | NOT RUN | Existing `ppo_smoke.py` is fixed at 2048 steps and `slomo 10`; it needs a bounded `slomo 1` runner |
| Four tabular algorithms | INCOMPLETE | Clean map exposed RL, TD Q-Learning, SARSA only in Run 715; Double Q-Learning has not been configured or verified on this map |

The `Run_715` command requested 8 pairs, but only `Arena_00_RL`, `Arena_01_TD_Q_Learning`, and `Arena_02_SARSA` appeared, each with three episode rows. This establishes at most three configured pairs on the clean map; it is not evidence that 4 or 8 arenas work. Runs 714–718 are short diagnostics, not comparisons of algorithm quality. Run 714 used `-DSimSkipTrainingSave`, so Q-table JSON preservation remains unverified. Run 715 used legacy profile and reward defaults; its rewards are not a controlled comparison with the Medium Gym runs.

## Remaining release gates

1. Verify a clean-map configuration for Double Q-Learning and independent Q-table storage. Keep map changes in a separate reviewed asset or use an explicit runtime configuration. Do not copy the dirty historical map implicitly.
2. Verify 1, 2 and the maximum supported pair count with unique ArenaId, OutputName, RNG, telemetry, Q JSON, CPU/RAM, wall time and throughput. Do not claim 4/8 until they exist and pass.
3. Implement a bounded PPO `slomo 1` preflight using `ExecutedActionPPO`, 512–1024 **executed** transitions, fresh weights, checkpoint reload and finite-value checks. Confirm `action_executed=false` never enters the rollout buffer. The existing 2048-step `slomo 10` script is unsuitable for this release gate.
4. Add a versioned experiment configuration and `preflight`, `train`, `evaluate`, `analyze` commands that reject existing RunIds and preserve model/Q data, telemetry, metrics, logs, manifests and resource measurements. Training must not start automatically from preflight.
5. Validate common reward, termination, timeout and action rules across all policies, then lock independent training and evaluation seed lists. Compare executed actions as well as episodes. Mark any different state representations in the manifest.
6. Diagnose the `slomo 10` Floor collision only if a narrow safe fix emerges; otherwise retain `slomo 1`. Physical obstacle bypass in full gameplay episodes remains unverified and must not be claimed.

## Proposed final experiment budget (not executed)

- Tabular: four algorithms × two training seeds × about 500 episodes, subject to equal executed-action accounting; retain intermediate Q JSON and episode summaries.
- PPO: two independent seeds, observation v2 and reward v2 only after the remaining contract checks, 20,000–30,000 valid transitions per run, regular checkpoints, optimizer metrics and learning curves.
- Evaluation: at least 50 episodes per final policy on a predeclared, separate seed list. Report goal, bot death, drone crash and timeout rates, mean/median reward, episode length, executed actions and wall-clock training time.
- Resource and storage estimates cannot yet be defended: no full preflight throughput or checkpoint-size measurement exists for the release configuration.

## Reproduction and preservation

From `E:\projects\ds\DSim_ue58_recovery`, use an unused RunId:

```powershell
& 'E:\UE\UE_5.8\Engine\Build\BatchFiles\Build.bat' DSimEditor Win64 Development '-Project=E:\projects\ds\DSim_ue58_recovery\DSim.uproject' -WaitMutex -NoHotReload
uv run --python 3.12 --no-project Python/DSimBridge/cpp_smoke.py --run-id 719 --pair-limit 2 --difficulty Medium --difficulty-pairs 0,1 --scenario-seed 6100 --episodes 3 --time-scale 1
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/live_integration.py --run-id 720 --episodes 1 --check-env --time-scale 1 --scenario-seed 6100 --difficulty Medium --observation-version 2 --reward-version 2
```

Preserve the Git commit, map asset and hash, `Saved/Experiments/Run_*` manifests/CSV/JSON/telemetry/checkpoints/traces, `Saved/Logs`, exact commands and dependency versions for the thesis. Run scripts reject an existing RunId. Checkpoint presence alone does not establish safe resume support.
