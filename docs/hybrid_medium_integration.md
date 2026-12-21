# Tactical Medium Hybrid V1 integration

## Scope and source identity

The original `TacticalMediumV2_LateralHornbeam` JSON and `L_TestMap` remain unchanged. The new opt-in `DSimTacticalHybridMediumV1` route uses the four measured local cover actors and validates every active pair at episode start. Without this flag the historical Pair 0 route and one-arena guard are retained. The candidate configuration lives at `Python/DSimBridge/configs/tactical_medium_hybrid_v1.json`; the Python runner records its SHA-256 in new manifests. The map SHA-256 is `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; the historical scenario SHA-256 is `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`.

## Implemented safeguards

The new runtime path chooses one named Hornbeam per pair, derives local bot/drone/goal positions from its transformed trunk BodySetup, rejects blocking spawn overlaps, requires an exposed initial ECC_Visibility trace, and checks complete NavMesh paths bot-to-goal, bot-to-cover and cover-to-goal. It also requires the selected cover actor to block the protected line of sight. Configuration guards restrict the new path to 1/2/4 physical pairs, 65 simulated-second timeout, Reward/Observation v2, stable cover and AttackDive V2's frozen parameters. Shared-Q diagnostic runs additionally require fixed 60 Hz, deterministic AI controls, one-episode barriers, fresh training and exactly one natural episode per arena. This is intentionally a short contract path; it does not permit a 30-episode matrix.

Source files: `Source/DSim/AI/Training/DSimSimulationManager.cpp`, `Python/DSimBridge/cpp_smoke.py`, and `Python/DSimBridge/test_hybrid_pilot_cli.py`. The map, attack implementation, RL formulas and historical data were not edited.

## Evidence and limits

Four-pair scripted controls and 1/2/4-arena v1/v2 shared-Q correctness diagnostics are detailed in [scenario validation](hybrid_medium_scenario_validation.md). Clean-source four-arena Runs 9228–9231 add two natural episodes per pair, disjoint interleaved EpisodeSeeds, two policy barriers and exact reward/Q accounting. Each pair may have a different trajectory and terminal outcome. The common contract is functional navigation, physical cover, unchanged observation/action/reward meanings, independent pair identity and exact Q accounting. These small runs do not establish equivalent difficulty, training quality or reliable scaling. Paired paced/uncapped v2 traces differ in drone trajectory and Q values; uncapped Medium remains a diagnostic mode. See [performance status](hybrid_medium_performance.md).

The four physical pairs are now eligible for a separately predeclared **paced** 30-total-natural-episode Hybrid pilot. Its matrix, episode allocation, seeds and frozen evaluation must be committed before execution. Retain source-attributed cross-arena damage checks and stop on mismatched identity. Do not mix the new scenario's results with the historical one-arena Medium data; uncapped training remains gated.
