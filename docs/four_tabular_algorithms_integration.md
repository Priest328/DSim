# Four tabular methods: Tactical Medium V2 integration

## Runtime contract

The four opt-in C++ adapters use actual action-start and finalized next `FDSimObservation`, encoded by `FDSimSynchronizedQCore::StateFromObservation(..., 1)`. Action IDs remain TowardGoal=1, TowardCover=2, RandomMove=3. Pair 0 uses the unchanged map, TacticalMediumV2_LateralHornbeam route, AttackDive V2, Reward/Observation v2 and fixed 60 Hz paced clock. The historical backend remains available when the tactical flags are absent.

| Method | CLI flag | Update | Snapshot |
|---|---|---|---|
| TD Q | `--tactical-tabular-td-v1` | Off-policy max next Q, zero terminal bootstrap | One Q table |
| SARSA | `--tactical-tabular-sarsa-v1` | Actual selected next behavior action, zero terminal bootstrap | One Q table |
| Double Q | `--tactical-tabular-double-q-v1` | Seeded update-table selection and cross-table evaluation | Two Q tables |
| Episodic return | `--tactical-tabular-episodic-v1` | Backward complete-episode discounted returns | One Q table; historical clamp [-1,1] |

`initial_table_ep_000.json` is an initialized policy snapshot. `checkpoint_ep_NNN.json` contains natural episode continuation metadata. The update counter means one TD/SARSA/Double Bellman update per finalized action, or one complete-return update per collected action after the natural terminal. Equality of those counters does not make the mathematical updates equivalent.

## Final qualification evidence

| Method | Multi-episode and same-seed replay | Goal / natural death | Physical DroneCrashed | Natural 65 s Timeout | Decision |
|---|---|---|---|---|---|
| TD Q | 10322 / 10326 | 10322 | 10330 | 10334 | PASS |
| SARSA | 10323 / 10327 | 10323 / 10313 | 10331 | 10335 | PASS |
| Double Q | 10324 / 10328 | 10324 / 10338 | 10332 | 10336 | PASS |
| Episodic return | 10325 / 10329 | 10325 / 10339 | 10333 | 10337 | PASS |

All named Runs have original raw files in `Saved/Experiments/Run_<id>` and matching `Saved/Logs/DSim_Cpp_<id>.log`. The independent per-algorithm checkers are `validate_tactical_tabular_td_v1.py`, `validate_tactical_tabular_sarsa_v1.py`, and `validate_tactical_tabular_return_double_v1.py`. `validate_tactical_terminal_probes.py` checks one terminal flag, reward reconciliation, action/update counts, a blocking EnvironmentCollision hit and one crash notification. The timeout diagnostics intentionally slow the bot and stop drone AI for one episode, leaving actual BT actions and the UE world timer running. They are terminal contract probes, not frozen scenario policy results.

The same-seed paired runs have identical raw step/transition traces and Q values. UE mathematical Automation covers the four update rules, full checkpoint save/load, epsilon and training RNG continuation. Frozen diagnostic Runs 10309, 10315, 10318 and 10319 had zero learning updates and unchanged model SHA. UE Development build PASS; `Automation RunTests DSim` 22/22 PASS in `Saved/Logs/FourTabularFinalAutomation.log`; Python regression 98/98 PASS.

The first pilot run 10400 used Git `b03d5688526cf5d91f668f9dad5cbef6e9d6f2b0`. A read-only report-validator path error was corrected and the completed Run 10400/evaluation 10500 were verified without rerunning; subsequent Runs used Git `a2ce1a3`. No C++ or scenario source changed between these two orchestration commits. The per-run manifests retain exact source and map hashes. Protocol SHA-256: `86BBF3F583696AD721C2A7AE2A1A76AF4FC88D2278F17114E95377C93CE30D88`.

## Pilot decision

The bounded [protocol](../Python/DSimBridge/configs/four_tabular_tactical_v1.json) was activated after the four runtime gates passed. The results are in [the pilot report](four_tabular_10_episode_pilot.md). All four methods are technically qualified for this exact ten-natural-episode pilot. The pilot does not establish a learning advantage or readiness for a 30/300-episode quality study. Historical Shared-Q v1/v2 and PPO experiments remain separate implementations and cannot be relabeled as these methods.
