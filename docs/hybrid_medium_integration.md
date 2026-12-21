# Hybrid Medium integration audit

## Decision

**BLOCKED for two and four arenas on the frozen TacticalMediumV2_LateralHornbeam configuration.** No multi-arena Medium run or 30-episode Hybrid pilot was launched. The existing one-arena fixed-step shared-Q mode and the four-arena GoalOnly mode are separate validated scopes; neither establishes that all four physical pairs execute this tactical Medium scenario.

Source revision audited: `82c75681b571efa9a575f6ff2e03d30bcf4426ed` on `experiment/reliability-validation`, clean at the start of this audit. `L_TestMap.umap` SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Frozen scenario JSON SHA-256: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`.

## Confirmed source constraints

1. `Python/DSimBridge/configs/tactical_medium_v2.json` declares `arena_count: 1`. Its route is defined relative to the single real actor `BP_Cover_C_0`.
2. `ADSimSimulationManager::StartEpisodeForPair` rejects `DSimAutonomousHornbeamProbe` for every `PairIndex != 0`. Its bot/drone start positions and goal are constructed from `BP_Cover_C_0`, with only pair-zero navigation and collision checks. Reusing these world coordinates for another pair would not create an equivalent local scenario.
3. The C++ `DSimHybridTacticalMediumPilot` guard requires `BenchmarkArenaCount == 1`, `DSimDifficultyPairs=0`, and a valid pair zero. The Python `valid_tactical_medium_fixed_pilot` guard independently requires `benchmark_arenas == pair_limit == 1` and `difficulty_pairs == '0'`.
4. The 2/4-arena fixed-step shared-Q guards are explicitly GoalOnly. Passing their previous correctness tests does not validate Medium NavMesh, Hornbeam collision, StateTree attack, or terminal accounting on pairs 1–3.

## Required qualification before a bounded multi-arena pilot

The actor inventory and unvalidated versioned candidate configuration are recorded in [hybrid_medium_scenario_validation.md](hybrid_medium_scenario_validation.md) and `Python/DSimBridge/configs/tactical_medium_hybrid_v1.json`. The separate [performance status](hybrid_medium_performance.md) contains no measurements because the physical gate is still open.

Create a **new versioned multi-arena tactical configuration** rather than changing the frozen one-arena JSON or map. For each existing physical pair, select and validate a local Hornbeam/cover actor, bot and drone start, goal, navigable direct and protected routes, physical collision, active StateTree, AttackDive V2 and independent EpisodeSeed stream. Log pair-specific world coordinates and effective settings. Then permit only the proven pair count with opt-in CLI/C++ guards. Run short natural-episode shared-Q contracts for state v1 and v2, paced and uncapped, checking accepted/finalized/committed counts, terminal reward attribution, policy versions, checkpoint hashes and no unexpected UE errors. Evaluate frozen checkpoints on one common arena only after those contracts pass.

This qualification changes the *scenario configuration* for new multi-arena runs, even if the historical map asset and attack/reward/RL formulas stay unchanged. Those results must have a new scenario ID and hash and cannot be reported as runs under the frozen one-arena configuration. The requested 1/2/4 × v1/v2 × three-seed, 30-total-natural-episode matrix and scaling statistics remain **not measured**. No throughput, efficiency or policy-quality conclusion is claimed.

## Verification this audit

Read-only inspection of the current C++ guards, Python runner validation and frozen scenario JSON; SHA-256 hashes recomputed from local files. No UE build or Automation was run because no source or runtime configuration was changed. No historical run data was modified, and no new training was started.
