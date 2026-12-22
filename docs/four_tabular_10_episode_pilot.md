# Four-tabular 10-natural-episode pilot

**Status: not started; three algorithms and TD rare-terminal qualification remain blocked.** See [`four_tabular_algorithms_integration.md`](four_tabular_algorithms_integration.md) and the versioned [`four_tabular_tactical_v1.json`](../Python/DSimBridge/configs/four_tabular_tactical_v1.json). Runs 10300–10312 are TD integration diagnostics, not the predeclared training matrix. There are no 10-episode pilot RunIds, results or learning curves.

| Gate | Result |
|---|---|
| Common Observation v2 state encoding for all four | TD V1 PASS in short runtime; other three have no adapter. |
| Exact unchanged tactical fixed-step route for all four | TD V1 short route PASS; other three blocked. |
| Real terminal and transition attribution per method | TD V1 GoalReached and BotKilledByDrone observed with exact update counts; Timeout and DroneCrashed untested. Other three untested. |
| Per-method natural-episode checkpoint and frozen replay | TD V1 short checkpoint/frozen PASS; other three untested. |
| Twelve training runs and controls | NOT STARTED. |

Once the gates pass, compare paired training seeds 16020–16022 over 10 naturally completed episodes per method, with frozen evaluations on 9720, 9721, 9722, 9730 and 9820. Keep final holdouts 19900 and 29900 untouched. Report per-run natural terminals, accepted transitions, actual update counts, returns, duration, goal progress, action frequencies, state visitation and checkpoint hashes. Use independent training seed as the uncertainty unit. An empty-table success ceiling would preclude a claim of success-rate superiority.

**Decision:** none of the four methods is technically ready for a predeclared 30-episode comparison or an eventual 300-episode study on this exact profile. This is an integration status, not a negative learning result.
