# Thesis experiment results: evidence boundaries

The integrated map SHA-256 is `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. New diagnostics and historical datasets must remain separate.

| Dataset | Scenario / policy | Observed result | Interpretation |
| --- | --- | --- | --- |
| Run_016 | Historical different map, four tabular algorithms | SARSA 60.8%, TD Q 59.2% reported historically | Descriptive only; one training configuration per algorithm, no seed-level inference. |
| Run_1300 | Integrated Medium, Episodic Q | 2/300 goals | Different map from Run_016; do not combine rates. |
| Run_2101 | Integrated Medium, trained PPO | 0/50 goals; 50 timeouts; 6535 Cover, 0 Goal choices | Deterministic action collapse; trained checkpoint reset probability strongly favors Cover. |
| Run_6210 | GoalOnly, scripted TowardGoal | 3/3 goals | Goal reachability control. |
| Run_6220/6221 | GoalOnly PPO train 256 valid transitions / eval 2 episodes | Checkpoint saved; 2/2 goals in evaluation | Pipeline control, insufficient to establish improvement or convergence. |
| Runs 6201–6203 | Medium, scripted TowardGoal, same three seeds at x1/x5/x10 | Goal outcomes 0/3, 2/3, 1/3; actions 28, 90, 79 | TimeScale changes behavior. |

Binary outcome intervals can be calculated with `experiment_statistics.wilson`; use one estimate per independent training seed for algorithm comparisons. A 2/2 control evaluation is not evidence of high general success probability. No new learning curves or statistically powered policy ranking are available.

## Framework comparison (capabilities, not novelty ranking)

| Capability | DSim observed | Gymnasium | Unity ML-Agents | Unreal Learning Agents |
| --- | --- | --- | --- | --- |
| Episode reset/step API | Implemented via Python Bridge | Core API | Environment interface | Agent training interface |
| Multiple arenas in one simulation | Four physical pairs on current map | Environment dependent | Multiple agents/environments supported | Multiple agents supported |
| C++ tabular and external PPO in one project | Implemented | Algorithms supplied externally | PPO supported; tabular methods can be integrated externally | RL training supported |
| Versioned raw run artifacts | Manifests, CSV, source snapshots in new runs | User supplied | Logging available | User supplied |

These generic capabilities are not unique to DSim. A defensible contribution would be a measured, reproducible combination of parallel Unreal arenas, cross-algorithm controls and unified telemetry. The controlled matrix and independent learning repeats remain to be completed. Framework statements require primary documentation review before publication.

Phase 4 diagnostic Runs 6230–6232 kept the same four episode seeds but executed 39/30/8 actions across 1/2/4 arenas. This is evidence against treating equal episode count as equal computational work. Source: `Saved/ReliabilityValidation/equal_episode_diagnostic.csv`. No confidence interval or N* is reported from one repeat.

Primary references for the framework comparison: Gymnasium Env API https://gymnasium.farama.org/api/env/ ; Unity ML-Agents overview https://github.com/Unity-Technologies/ml-agents/blob/develop/com.unity.ml-agents/Documentation~/ML-Agents-Overview.md ; Epic Learning Agents scaling tutorial https://assets-unreal2-epic-prod-us2.s3.dualstack.us-east-1.amazonaws.com/original/4X/8/7/5/875f428efc7855d88d78c53ae3cc4bdf6a28c261.pdf . The matrix does not assert feature absence merely because it was not inspected.
