# Four tabular methods: Tactical Medium V2 integration

Status: **four opt-in C++ runtime adapters implemented; short natural-episode tests passed; the four-method study remains gated.** Baseline commit `154ce6f` supplied the TD adapter. Runs below were generated from a dirty working tree with their source-file hashes in each `manifest.json`; they are integration diagnostics, not the predeclared pilot.

## Shared runtime contract

The guarded Pair 0 path uses the unchanged `L_TestMap`, `TacticalMediumV2_LateralHornbeam`, Observation/Reward v2, AttackDive V2, physical collision, and fixed 60 Hz paced clock. The policy backend checks action, step ID, and actual action-start Observation v2 against the executed transition. It waits until the next decision or natural `OnEpisodeCompleted` to finalize the prior action; natural terminal reward is attached to the last executed action once. The only state key is `FDSimSynchronizedQCore::StateFromObservation(observation, key, 1)`. Historical actor-position state and behavior remain available when the new flags are absent.

| Method | Opt-in flag | Update from finalized transition | Model snapshot |
|---|---|---|---|
| TD Q | `DSimTacticalTabularTDV1` | Max-next-Q, terminal bootstrap zero | One versioned Q table |
| SARSA | `DSimTacticalTabularSarsaV1` | Select actual next epsilon-greedy behavior action before updating prior transition; require its state key match the previous outcome | One versioned Q table |
| Double Q | `DSimTacticalTabularDoubleQV1` | Seeded table choice; selected table argmax, other table evaluation; combined-table behavior policy | Two versioned Q tables |
| Episodic return | `DSimTacticalTabularEpisodicV1` | Collect finalized actions in order; backward discounted returns at natural episode end; retain historical Q clamp to [-1,1] | Versioned return Q table and full episode checkpoint |

The initialized `initial_table_ep_000.json` is a model snapshot, not a full-process resume checkpoint. Natural episode `checkpoint_ep_NNN.json` uses the existing checkpoint mechanism. Run summary fields `TacticalTabularV1Updates`, `ExecutedActions` and `Complete` guard exact update accounting. Frozen evaluation must have zero updates and an unchanged source model SHA. Equal natural episode counts do not imply equal accepted transitions or update counts across methods.

## Actual verification

| Method | Training diagnostic | Observed natural end | Executed / updates | Same-seed replay | Frozen diagnostic |
|---|---:|---|---:|---:|---:|
| TD Q | 10307, 10308; final short smoke 10312 | BotKilledByDrone and GoalReached in the two-episode pair | 22 / 22 in each paired run; 30 / 30 in 10312 | 10307 = 10308 raw step/transition traces and Q values | 10309, zero updates, unchanged SHA |
| SARSA | 10313 | BotKilledByDrone | 14 / 14 | 10314: identical raw traces and Q table | 10315, zero updates, unchanged SHA |
| Double Q | 10316 | GoalReached | 13 / 13 | 10320 (see independent checker output) | 10318, zero updates, unchanged SHA |
| Episodic return | 10317 | GoalReached | 30 collected / 30 return updates at end | 10321 (see independent checker output) | 10319, zero updates, unchanged SHA |

Raw evidence is in `Saved/Experiments/Run_<id>` and `Saved/Logs/DSim_Cpp_<id>.log`. The independent checks are `Python/DSimBridge/validate_tactical_tabular_td_v1.py`, `validate_tactical_tabular_sarsa_v1.py` and `validate_tactical_tabular_return_double_v1.py`. The UE Development build passed. DSim Automation **22/22 PASS** in `Saved/Logs/FourTabular_ReviewedAutomation.log`; Python regression **98/98 PASS**. Mathematical Automation tests cover each algorithm, including separate Double Q tables, SARSA terminal and next-action handling, and episodic delayed return updates. These tests are narrow and do not replace runtime terminal probes.

## Remaining gates and decision

The guarded route has not yet produced natural Timeout or genuine EnvironmentCollision `DroneCrashed` under every new adapter. Double Q and Episodic have only one short training episode and require multi-episode checkpoint and RNG continuation verification. SARSA's next-action ordering passed the short runtime check, but longer episodes and rare terminals remain untested. The historical Episodic Q clamp is a declared algorithm difference. Physical terminal probes must use real UE collision/gameplay paths; no synthetic notification is acceptable.

| Method | Short tactical runtime | Full natural-terminal and checkpoint qualification | 10-episode four-method pilot |
|---|---|---|---|
| TD Q | PASS | BLOCKED: rare terminals | NOT STARTED |
| SARSA | PASS | BLOCKED: rare terminals and longer run | NOT STARTED |
| Double Q | PASS | BLOCKED: rare terminals and longer dual-table run | NOT STARTED |
| Episodic return | PASS | BLOCKED: rare terminals and longer return/checkpoint run | NOT STARTED |

The versioned [study protocol](../Python/DSimBridge/configs/four_tabular_tactical_v1.json) remains inactive. Training seeds 16020–16022 and holdouts 19900/29900 were not used. No four-method learning comparison or readiness for 30/300 episodes is claimed. Historical Shared-Q v1/v2 runs remain a separate algorithm and cannot be relabeled as these methods.
