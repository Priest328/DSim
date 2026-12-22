# Four-tabular 10-natural-episode pilot

**Status: not started.** Four opt-in adapters now execute short natural episodes on the frozen Tactical Medium V2 route, but the per-algorithm rare-terminal and longer checkpoint contracts are incomplete. Runs 10300–10321 are implementation diagnostics, not the predeclared 12 training runs. See [integration evidence](four_tabular_algorithms_integration.md).

| Gate | Actual result |
|---|---|
| Common actual Observation v2 state key | Short TD, SARSA, Double Q and Episodic UE runs PASS. |
| Natural goal/death and action accounting | TD observed goal/death; SARSA death; Double Q and Episodic goal. Run summaries reconcile executed actions and algorithm updates. |
| Same-seed paced replay | TD 10307/10308; SARSA 10313/10314; Double Q 10316/10320; Episodic 10317/10321. Raw transition and step traces plus final table values match within each pair. |
| Frozen one-episode replay | TD 10309; SARSA 10315; Double Q 10318; Episodic 10319. Zero updates and unchanged source model SHA. |
| Natural Timeout and physical DroneCrashed for each adapter | Not yet observed or independently checked; BLOCKED. |
| Longer natural-episode checkpoint and RNG continuation | Not yet checked for all four; BLOCKED. |
| 12-run pilot and five-seed frozen development evaluation | NOT STARTED. |

The inactive [versioned protocol](../Python/DSimBridge/configs/four_tabular_tactical_v1.json) retains training seeds 16020, 16021, 16022; checkpoints after 0/10 natural episodes; development seeds 9720, 9721, 9722, 9730, 9820; and untouched holdouts 19900/29900. Each run must report actual accepted transitions and algorithm updates in addition to natural episode totals. The historical Episodic clamp is a declared method difference.

**Decision:** all four have working short runtime adapters, but none is yet qualified for the full four-method 10-episode pilot, a 30-episode comparison, or a 300-episode study. No comparative learning result is claimed.
