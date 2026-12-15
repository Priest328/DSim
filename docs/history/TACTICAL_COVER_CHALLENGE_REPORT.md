# Tactical Cover Challenge — threat audit and validation gate

## Status

**No Tactical Cover benchmark or PPO training was accepted.** The current map and drone runtime do not yet support a defensible estimate of cover protection. Experimental spawn changes were reverted after smoke failures; `L_TestMap` and the existing profiles were not edited by this stage. Raw diagnostic runs remain untouched.

## Actual pursuit and attack rules

- `UDSimDronePerceptionComponent::UpdatePerception` selects the bot assigned by `ADSimSimulationManager::ConfigureDroneForPair`. Its `ECC_Visibility` line trace from drone center to bot center sets physical LoS and last-known position.
- The StateTree `SelectDesiredFlightTarget` task in `SimplePursuit` always uses the bot's *current* position, regardless of LoS. `PredictivePursuit` uses bot position plus velocity. A separate search task can use last-known position, but the SimplePursuit branch does not switch to it on LoS loss. `FindSafeFlightTarget` chooses a flight target around obstacles.
- The close-range attack in `ADSimDronePawn::MoveAutopilotTowardsSafeTarget` requires distance ≤350 cm, cached physical LoS, and cooldown ≥1 s. `TryPrepareAttackDive` requires LoS, range ≤2500 cm, cooldown, and a clear dive sweep. `TickAttackDive` can deal 100 damage when the drone reaches a *cached impact point* within 180 cm, even if the bot has moved farther than 180 cm; it does not recheck current LoS at impact. This is a concrete attack-integrity gap to fix in a scenario-specific opt-in mode before measuring physical protection.
- `ADSimCharacter::GetOverlappedDamage` calls `NotifyBotKilled`, which ends the pair with `BotKilledByDrone`. The drone's collision or dive impact can also end the episode as `DroneCrashed`.

## Why CoverTest reported no bot deaths

In first-episode telemetry of Runs 441, 444, and 446, the arena-0 drone moved **0 cm** from its spawn at `(-1177, 1011, 538)`; its safe target stayed at its own position after an obstacle was detected. Minimum drone-to-bot distances were about 2355, 1743, and 1598 cm respectively, outside the 350 cm close-attack range. The drone did not exert a moving threat. LoS fractions in those runs therefore measured visibility from a fixed point, not successful pursuit. The 80-episode CoverTest outcome cannot establish protection by cover.

The working tree contains pre-existing, unstaged changes in `DSimDronePawn.*`, `DSimDroneFlightNavigationComponent.cpp`, and `DSimDroneTelemetryComponent.cpp`. In particular, the unstaged navigation code returns the drone's current location when it finds no clear candidate. These edits affect the binaries used by the earlier CoverTest runs but are absent from their manifest Git SHA. They were not staged or changed in this audit. A clean, reproducible challenge requires resolving that provenance before new benchmark results can be considered comparable.

## Diagnostic spawn trials

All trials used arena 0, the existing `/Game/Maps/L_TestMap`, reward schema v2, observation v2, seed base 6100, zero jitter, and `slomo 10`. They are **failed or exploratory diagnostics**, not a policy comparison.

| Trial | RunId | Observation |
|---|---:|---|
| First two-lane candidate | 601 | First episode: moving drone killed TowardGoal after 6 actions; second spawn rejected as <500 cm from bot. |
| Revised two-lane candidate, TowardGoal | 621 | 3/4 goals, 1/4 bot kill; drone moved about 6.8 km in episode 1 but 0 cm in episode 2. |
| Revised candidate, CoverThenGoal | 626 | 4/4 cover arrivals, 3/4 goals, 1/4 bot kill; no cover advantage established from four episodes. |
| Northern spawn probe | 631 | Episode 1 reached goal; episode 2 crashed the drone before any action, and Gym returned `reset_rejected`. |

The seed lanes did not provide two *active* threat situations. The revised candidate's supposed interception lane left the drone stationary. The northern trial showed that a spawn can pass position/path checks yet overlap geometry after reset. The runner's four-episode smoke was therefore the stopping gate; no 20–30 episode policy runs, ablation, or `check_env` were attempted for this invalid scenario.

## Minimum next changes and validation order

1. Establish a clean, committed drone-navigation baseline without incorporating unrelated work into this branch. Measure per-episode displacement, safe-target updates, physical LoS, attack attempts, and hits by arena. Reject a challenge spawn if it overlaps blocking geometry or the drone remains stationary while a target is available.
2. Add a **scenario-only** attack-integrity option: recheck current bot distance and `ECC_Visibility` before applying dive damage at a cached impact point; record a blocked or missed attack without granting a kill. Keep legacy SimplePursuit and saved experiments unchanged.
3. Use a separate test level or independent profile with a reachable NavMesh route, verified cover occlusion, and two spawn lanes in which the drone actually moves. Validate each lane for 3–5 seeds and reject immediate terminals during reset explicitly. The existing map may need a dedicated copy with a narrow collision-valid cover corridor; do not modify `L_TestMap`.
4. Only then run paired 20–30 episodes for TowardGoal, TowardCover, CoverThenGoal, Random, and a v2-observation threat heuristic. Keep reward v2 fixed. Report success, deaths, timeout, LoS, attack attempts/hits, goal distance, cover arrivals, actions, reward with and without the single +0.1 cover bonus, and duration. Run a one-factor physical-cover ablation and a short `slomo 1` control after the main geometry is validated.

Raw trial data: `Saved/Experiments/Run_601`, `Run_621`, `Run_626`, `Run_631` (manifests, Python traces, episode summaries, telemetry where present); UE logs: `Saved/Logs/DSim_Benchmark_601.log`, `621.log`, `626.log`, and `631.log`. The uncommitted experimental profile was removed, so these manifests describe diagnostic commands rather than a reproducible final profile. Previous CoverTest raw data are under `Saved/Experiments/Run_440`, `441`, `444`, and `446`.
