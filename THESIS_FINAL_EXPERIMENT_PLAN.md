# Thesis final experiments — proposed matrix

This plan is **not authorization to run training**. Use only after every release gate in `THESIS_TRAINING_READINESS_REPORT.md` passes and `thesis_final_v1.json` is frozen. All new runs use the Git map with SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7`, UE 5.8, Medium, `slomo 1`, Reward Schema v2, and fresh model/Q state. Do not mix historical Run_012 or Run_170.

## Matrix

| Policy | Training seeds | Budget per seed | Evaluation |
| --- | --- | --- | --- |
| Episodic Q, TD Q, SARSA, Double Q | 6100, 16100 | 300 episodes, record executed actions | 50 fixed episodes per final table |
| PPO, observation v2 | 6100, 16100 | about 20,000 valid executed transitions (20,480 with 256-step rollouts), checkpoints every 2048–4096 | 50 fixed episodes per final checkpoint |

Predeclare evaluation seed bases 9900 and 19900 before seeing training results. Episode seed formula is `base + (episode_id - 1) * 7919 + pair_index`. Report GoalReachedRate first; also bot deaths, drone crashes, timeouts, reward, length, executed actions, wall time and resources. Episode counts alone do not equalize interaction budgets. Tabular state representation is TwoD and differs from PPO's 13-feature observation; record this in every result.

## Commands

From `E:\projects\ds\DSim_ue58_recovery` use unused RunIds. `preflight` never invokes `train`; `train` is an explicit mode.

```powershell
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py preflight --algorithm double_q --run-id 800 --episodes 3 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm episodic_q --run-id 801 --episodes 300 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py train --algorithm ppo --run-id 802 --eval-run-id 803 --steps 20480 --seed 6100
uv run --python 3.12 --no-project --with-requirements Python/DSimBridge/requirements.txt Python/DSimBridge/thesis_experiments.py evaluate --algorithm ppo --run-id 804 --episodes 50 --seed 9900 --checkpoint Saved/Experiments/Run_802/ppo_model.zip
uv run --python 3.12 --no-project Python/DSimBridge/thesis_experiments.py analyze --algorithm episodic_q --run-id 801
```

These are **planned** commands, not completed validations. The current PPO smoke runner also performs a small evaluation after training; the main experiment runner needs checkpoint interval support and a train-only path before the 20,480-step command is used. Tabular `evaluate` deliberately rejects execution because existing tabular backends still explore and update Q-values; a frozen-policy evaluation path must be verified before final comparison. Interrupted training has **no verified resume**. Never reuse a RunId or infer resume from a checkpoint alone.

## Preservation

Archive the release Git SHA, map hash and asset, exact UE/Python dependency versions, versioned config, every manifest, episode summary, telemetry, Q-JSON/checkpoint, optimizer metrics, trace, resource sample, UE/Python logs, and analysis tables/figures. Preserve raw runs unchanged. Freeze the config only after the remaining gates pass; then change it only by creating a new version.
