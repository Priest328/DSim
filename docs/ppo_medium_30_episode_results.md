# PPO Tactical Medium V2: final terminal gate

**Current gate PASS for the bounded pilot; pilot results are reported separately in [ppo_30_episode_pilot_analysis.md](ppo_30_episode_pilot_analysis.md).** Clean-source Run_9104 verified bot-free physical EnvironmentCollision → DroneCrashed through UE→Gym→PPO. Clean-source Run_9105 verified a genuine post-dive PassiveBotOverlap → BotKilledByDrone through the same path. Both passed independent source/transition/reward contracts; see [ppo_final_runtime_gate.md](ppo_final_runtime_gate.md). The historical NOT READY statements below describe the earlier, incomplete gate and are superseded by these results.

At commit `cff010e`, the 30-episode pilot was **NOT READY**: Run_9003 had crossed 256 accepted transitions inside an active episode, but the two physical terminal categories remained untested through PPO. Run_9104/9105 have since closed those categories. `ppo_tactical_30_natural_v2.json` predeclares 13023/13021/13022 after diagnostic Run_8998 exposed 13020. The older tables below are retained as historical gate evidence.

Final clean-source Run_9008 completed two natural episodes and 109/109 executed transitions, with UE `Complete=true`, `ErrorCount=0` and PPO optimizer steps 0/10/20 at checkpoints 0/1/2. Independent artifact validation passed. This is a technical smoke, not the 30-episode pilot.

## Новий результат щодо годинника й артефактів

Виявлену в Run_8995 розбіжність пояснено timing ledger Run_8997 і виправлено для opt-in PPO: CSV Timeout тепер 65.0000 simulated seconds при незмінній terminal reward. Run_8998 створив UE `Complete=true` summary та повні raw traces після двох природних GoalReached. Повні before/after дані, точний механізм і обмеження — у [ppo_timing_terminal_resolution.md](ppo_timing_terminal_resolution.md). Інші terminal/256-action gates лишаються відкритими; 30-епізодну матрицю не запущено.

## Decision

**30-episode pilot NOT STARTED; gate FAIL/INCOMPLETE.** The opt-in PPO collector worked in bounded real UE runs, but the complete natural-terminal and 256-action UE boundary contract has not been demonstrated. A natural Timeout produced a duration discrepancy that must be resolved before comparing policies. No 300-episode training was run.

The immutable map hash is `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; frozen scenario JSON hash is `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Baseline source HEAD was `7a42b9d7df5746451db541761929dc0c8217d93e`; each diagnostic Run includes its dirty source snapshot and exact UE CLI in `manifest.json`. Source-snapshot SHA-256: Run_8994 `ECEF353B3F58A6ECE951E07B0D21B7CAF14878829E9926B484AFC137B312D696`; Run_8995 `BBEC3DA7B60A6C45035D0D49D896D426F6DB1675925686611D3A2413886E7F42`. The predeclared future matrix is `Python/DSimBridge/configs/ppo_tactical_30_natural_v1.json`, now SHA-256 `AC03D816C04F3D3BE9C82726C0BB68077360777F5010054DBC2C363ABDC5DB71` after adding the opt-in timer clock. Run_8998 used seed 13020 for a two-episode diagnostic smoke; the 30-episode matrix was not started. Holdout seeds 19900/29900 remain unused.

## Real runtime evidence

| Run | Evidence | Result |
| --- | --- | --- |
| 8990 | PPO→Gym→UE, fixed 60 Hz paced, 2 natural episodes | GoalReached 2/2; 81 accepted/finalized actions; checkpoints 0/1/2; source-linked transition, action-count and reward reconciliation PASS. |
| 8991/8992 | Frozen deterministic replay of Run_8990 episode-2 model, development seed 9720 | Equal episode-local action/observation/reward JSON traces after removing RunId; one BotKilledByDrone per Run; same checkpoint hash before/after, optimizer steps 20/20. Source of death not captured in these truncated logs. |
| 8994 | Same frozen model and seed, UE log flush delay | Three executed RandomMove actions; one physical `AttackHit`; `DroneDamageSource` and `DroneTerminalSource` both say `AttackDiveV2`; one BotKilledByDrone, reward −0.994158, `unassigned_reward=0`. Real UE log: `Saved/Logs/DSim_PPO_8994.log`. |
| 8995 | Diagnostic PPO policy logits force TowardCover probability near one; excluded from learning comparison | One natural Timeout, 135 executed TowardCover actions, final transition contains −0.2 timeout reward once, 135 rollout samples, 10 PPO epochs and 30 Adam optimizer steps. Independent `ppo_natural_contract.py` PASS. Raw trace/CSV/checkpoint: `Saved/Experiments/Run_8995/`. |

The Run_8995 CSV reports **67.2168 simulated episode seconds**, although the agreed timeout is **65 seconds**. Source inspection shows `SetPairDecisionPaused` pauses the UE timer for every Gym request and separately accounts paused world seconds for reported duration. The 2.2168-second excess is close to one 1/60-second step per 135 actions, but the exact timer scheduling cause is **not yet confirmed**. This is a timing/reporting contract defect or discrepancy, not evidence that the configured timeout was changed. Do not mix this duration with ordinary-clock controls. Historical ordinary Run_8429 reported 65.0008 seconds with 128 TowardCover actions, but used a different clock and policy path, so it is only a diagnostic comparison.

`Run_8995` ended at a natural terminal and produced a PPO update; its trace has no synthetic action or duplicate reward. It does **not** prove the terminal arrives at an exact 256-accepted-action boundary. The 8995 runner intentionally configured UE for one extra episode to permit SB3 auto-reset, then stopped UE after the requested episode. Because of that, UE may not write a complete `run_summary.json` or full fixed-step trace; the independent audit used `episode_summary.csv`, Gym JSONL and checkpoint hashes. This artifact limitation is another gate for the planned 30-episode dataset.

## Terminal and boundary matrix

| Contract | Status | Current evidence |
| --- | --- | --- |
| GoalReached | PASS for bounded PPO smoke | Run_8990, 2/2, 54+27 actions, exact reward/action reconciliation. |
| AttackDiveV2 death | PASS for bounded frozen PPO runtime | Run_8994 source-attributed hit and single terminal. Training collector path for this event not independently exercised. |
| PassiveBotOverlap death | **NOT VALIDATED in PPO runtime** | Historical physical source path exists, but no current PPO→Gym→collector trace. |
| EnvironmentCollision DroneCrashed | **NOT VALIDATED in PPO runtime** | Historical physical probes do not prove current PPO reward accounting. |
| Natural Timeout | PARTIAL / FAIL duration | Run_8995 reward/accounting PASS; reported duration 67.2168 vs 65 simulated seconds. |
| Terminal before/at/after 256 accepted actions | **NOT VALIDATED in UE runtime** | Focused mock boundary tests pass; no actual UE run reaches these prescribed cases. |
| Checkpoint 0/10/30 | PARTIAL | Model and optimizer save/load verified at 0/1/2 in Run_8990; 10/30 not attempted. Frozen evaluation makes zero updates. |

## Verification and next action

UE 5.8 build PASS, DSim Automation 17/17 PASS and Python regression 86/86 PASS are in `Saved/Logs/PPO_FinalGate_Build.log`, `PPO_FinalGate_Automation.log` and `PPO_FinalGate_PythonTests.log`. The independent contract passed for Runs 8990 and 8995; `git diff --check` PASS. No C++ source was changed in this gate.

Minimal reproduction of the timeout discrepancy: from `Python/DSimBridge`, run `uv run --with-requirements requirements.txt python ppo_natural_episodes.py train --run-id <fresh> --seed 9720 --episodes 1 --checkpoints 1 --probe-action TowardCover`, then compare `Arena_00_Benchmark_00/episode_summary.csv` with the configured 65 seconds and run `ppo_natural_contract.py <Run path>`. The diagnostic policy is a valid categorical PPO policy with an extreme initial TowardCover bias; it is **not** one of the predeclared training seeds.

Next code task: reconcile timer pause/unpause and episode-duration accounting without changing the configured 65-second simulated limit; obtain complete UE artifacts on intentional natural-episode completion; then reproduce missing physical terminal categories and 256-action boundary through the real bridge. If these pass, the already frozen three-seed matrix can begin. No PPO superiority or pilot learning result is claimed here.
