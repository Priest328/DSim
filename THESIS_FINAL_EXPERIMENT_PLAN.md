# DSim thesis experiments: proposed final matrix

**This is a plan, not authorization to start final training.** `Python/DSimBridge/configs/thesis_final_v1.json` remains `preflight_pending`. The `train` command refuses to run until the release gates in `THESIS_TRAINING_READINESS_REPORT.md` pass and the config is frozen. Interrupted runs have no verified resume path.

## Fixed conditions

| Field | Value |
| --- | --- |
| Branch and engine | `thesis-training-rc`; UE 5.8, `DSimEditor Win64 Development` |
| Map | `/Game/Maps/L_TestMap`; SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7` |
| Scenario and time | Medium, `slomo 1`, 30-second episode timeout in the current map |
| Reward and actions | Reward Schema v2; TowardGoal, TowardCover, RandomMove |
| Cover | Opt-in stable selector on the evaluated pair |
| State | Tabular TwoD discretization; PPO Observation v2 with 13 floats |
| Training seeds | 6100 and 16100 |
| Evaluation seed bases | 9900 and 19900, chosen before model results |
| Episode seed | `base + (episode_id - 1) * 7919 + pair_index` |

The map asset contains instanced tabular hyperparameters. Its hash pins the asset, but the numeric values have not been independently exported into the manifest. Tabular exploration and Double-Q update selection still use global `FMath` RNG. Scenario seeds control initial conditions, not every tabular training draw. Do not describe training as fully deterministic. PPO and tabular policies use different state representations; report this in every comparison.

## Planned budgets

| Policy | Independent runs | Budget per run | Checkpoints | Final evaluation |
| --- | ---: | ---: | --- | ---: |
| Episodic Q, TD Q, SARSA, Double Q | 2 seeds each | 300 episodes, with executed actions counted | Q-JSON after each episode | 50 episodes per final table |
| PPO (`ExecutedActionPPO`, `MlpPolicy`) | 2 seeds | 20,480 valid executed transitions, 256-step rollouts | Every 2,048 valid transitions and final | 50 episodes per final checkpoint |

The matrix is subject to release validation and actual `slomo 1` throughput. If it is impractical, propose a new balanced budget and version the config before training. Never adjust the final budget silently after seeing outcomes. Compare GoalReachedRate first, then deaths, crashes, timeouts, reward, episode length, executed actions, wall time and resources. Absolute reward comparisons require confirmation that terminal reward asset values match across algorithms.

## Commands after release approval and config freeze

Use unused RunIds from `E:\projects\ds\DSim_ue58_recovery`. Each command is separate. `preflight` never invokes `train`; PPO `train` never invokes evaluation. Replace paths and RunIds with actual prior outputs.

```powershell
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py preflight --algorithm double_q --run-id 800 --episodes 3 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm episodic_q --run-id 801 --episodes 300 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm td_q --run-id 802 --episodes 300 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm sarsa --run-id 803 --episodes 300 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm double_q --run-id 804 --episodes 300 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm ppo --run-id 805 --steps 20480 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py evaluate --algorithm episodic_q --run-id 806 --episodes 50 --seed 9900 --q-table Saved/Experiments/Run_801/Arena_00_RL/training_ep_300.json
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py evaluate --algorithm td_q --run-id 807 --episodes 50 --seed 9900 --q-table Saved/Experiments/Run_802/Arena_01_TD_Q_Learning/training_ep_300.json
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py evaluate --algorithm sarsa --run-id 808 --episodes 50 --seed 9900 --q-table Saved/Experiments/Run_803/Arena_02_SARSA/training_ep_300.json
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py evaluate --algorithm double_q --run-id 809 --episodes 50 --seed 9900 --q-table Saved/Experiments/Run_804/Arena_00_RL/training_ep_300.json
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py evaluate --algorithm ppo --run-id 810 --episodes 50 --seed 9900 --checkpoint Saved/Experiments/Run_805/ppo_model.zip
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py analyze --algorithm ppo --run-id 805
```

Repeat training with seed 16100 and evaluation with seed base 19900 using fresh RunIds. `analyze` currently summarizes UE episode CSV; it does not draw optimizer figures. PPO intermediate files use `ppo_intermediate_*_steps.zip`. Frozen tabular evaluation reads one Q-JSON, sets epsilon to zero, skips updates, decay and saving, and checks its file hash. It falls back to TowardGoal for an unseen discretized state; disclose this limitation in final interpretation.

## Data to retain

Preserve the release Git SHA, map asset and hash, config hash, UE/Python dependency versions, manifest, every episode summary and telemetry file, Q-JSON/checkpoints, PPO monitor/trace and optimizer logs, run metrics, UE/Python logs, and evaluation scripts/results. Keep Run_012, Run_170 and all preflight RunIds separate from final runs.
