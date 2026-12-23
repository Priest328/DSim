# Four tabular methods: tactical state v1 versus v2

## Predeclared protocol and source

This study compares the same four update rules with two *existing* encoders. The physical scene is unchanged: `L_TestMap` SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; `TacticalMediumV2_LateralHornbeam` JSON SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Pair 0, effective bot speed 400 cm/s, fixed 60 Hz paced, Observation/Reward v2, AttackDive V2 and physical collision remain fixed.

The protocol is [`four_tabular_state_v1_v2_400_v1.json`](../Python/DSimBridge/configs/four_tabular_state_v1_v2_400_v1.json). Its matrix is four algorithms × state versions 1/2 × paired seeds 16020/16021/16022, ten naturally completed episodes and fresh models per Run. Training RunIds are reserved as 12000–12023. Checkpoints are episode 0 and 10. Five common development EpisodeSeeds (9720, 9721, 9722, 9730, 9820) per checkpoint reserve frozen RunIds 12100–12339. Final holdouts 19900/29900 remain unused. Stop on any confirmed terminal, transition, source, speed, checkpoint or frozen-update defect. The existing alpha, gamma, epsilon schedule and Episodic Q clamp are retained.

## Verified encoder definitions and observed aliasing

`FDSimSynchronizedQCore::StateFromObservation` in [`DSimSynchronizedQCore.cpp`](../Source/DSim/AI/Training/DSimSynchronizedQCore.cpp) is the authoritative C++ encoder. V1 packs 100 cm bins of goal-relative X/Y plus `cover_available`. It omits drone-relative observation fields and `cover_between`. V2 packs goal distance (eight bins, 2000 cm each), goal direction (eight sectors), drone-presence/distance (eight bins), relative drone direction (eight sectors), `cover_available`, and **`cover_between`**. V2 does not encode cover destination distance or exact goal-relative position. The latter is coarser than v1 and therefore changes state-space size as well as threat information.

The read-only [`alias replay`](../Python/DSimBridge/analyze_four_tabular_state_alias.py) over 6,435 recorded finalized Observation-v2 rows in Runs 11600–11839 found 312 distinct v1 keys and 77 distinct v2 keys. There were 68 v1 keys containing both `cover_between=0` and `cover_between=1`; all 68 split under v2. The 105,970 cross-condition row pairs are correlated observations, **not** independent trials. Example: Run_11605 episode 1, steps 2 and 30 both map to v1 key 1075871755 but map to v2 keys 3150 and 3167 respectively. Exact rows and paths are in [`alias results`](data/four_tabular_state_alias_v1_v2.json). UE Automation also checks the actual recorded pair through the C++ encoder.

Observed key cardinality is sample-dependent. V2 can still alias physically different positions and drone conditions within the same bins. The 77 observed v2 keys occupy a small fraction of its 16,384 possible keys; a larger theoretical state space does not imply denser learning experience in this fixed route.

## Implementation and decision telemetry

The four tactical adapters now accept `-DSimTacticalStateEncodingVersion=1|2` while the historical default remains v1. The selected version is used for both action-start and finalized next observations, including SARSA's next-decision consistency check. The model JSON records `tacticalStateEncodingVersion`; loading a nonempty checkpoint with the other version is rejected. TD, SARSA, Double Q and Episodic retain their own update equations. Double Q retains two tables, and Episodic retains its historical complete-return clamp.

Opt-in `-DSimTacticalDecisionTrace` logs `[TacticalDecision]`, `[TacticalDecisionAccepted]`, `[TacticalDecisionFinalized]` and `[TacticalDecisionTerminal]` with stable Run/Pair/Episode/Step identities. The selection record uses the **exact observation passed to policy selection**, its packed key, three Q values at selection, and the selected action. For SARSA, Q is captured before applying the pending transition with the actual next behavior action. `cover_between` comes from the physical visibility observation and is the protected-visibility indicator; it is not reconstructed from a later position. The terminal record includes the final attributable reward.

## Qualification evidence and limits

UE 5.8 Development build PASS. `Automation RunTests DSim`: 26/26 PASS in `Saved/Logs/DSim_StateV1V2_Automation_Final.log`; v1/v2 toy updates, the actual recorded alias pair, checkpoint round trips and mismatch rejection are covered. Python regressions: 98/98 PASS. Diagnostic Runs 11900–11903 each completed one natural v2 episode for TD, SARSA, Double Q and Episodic, with six executed actions and six method updates; these are source-development diagnostics, not the predeclared learning matrix. Run_11904 failed frozen loading because SimulationManager retained a second v1-only check; this defect was corrected and the failed Run remains preserved.

Corrected-source diagnostic pairs: TD training Runs 11906/11907 (six actions each) have byte-identical transition and step traces and Q tables. Run_11909 disabled decision telemetry and matched Run_11906 byte-for-byte in transition, step and event traces. Frozen TD Run_11908 has zero updates and an unchanged checkpoint hash. SARSA 11910/11916, Double Q 11911/11917, and Episodic 11912/11918 passed same-seed transition/step/Q replay. Their frozen Runs 11913/11914/11915 passed zero-update and checkpoint-hash checks. The independent method validators and [`decision identity validator`](../Python/DSimBridge/validate_tactical_state_decisions.py) passed; each recorded selection, acceptance, finalization and terminal reward matches one executed action identity. These short probes do not establish learning effectiveness.

The v2 encoder resolves the **documented cover-visibility alias case**. That is a representational result, not evidence that v2 improves learned GoalReached. The paired pilot and frozen data are needed for that conclusion. Five EpisodeSeed labels may yield one effective physical threat condition; trajectory hashes will be deduplicated and independent training seeds will be the replication unit.

## Pilot status and next decision

**Technical runtime gate PASS; bounded pilot authorized.** The protocol remains fixed before the first training Run. Results will be appended only from complete, independently validated Runs. No 30- or 300-episode follow-up is authorized by this protocol.
