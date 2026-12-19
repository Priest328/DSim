# Accelerated fixed-step RL readiness (Phase 6A.3)

## Phase 7A.2 physical-mode update

Controlled wall and actual `BP_Cover` collision probes matched between fixed 60 Hz paced and uncapped execution (Runs 8244/8245 and 8240/8241): 1536 aligned steps, no first trajectory divergence, matching collision/terminal events and 50/50 scripted actions in each pair. The opt-in StateTree startup correction removed inactive-drone initialization errors in these probes. Direct AttackDive tests also passed for stale impact, exposed bot, wall, BP cover and movement out of cover. These are isolated one-seed contracts. Physical hull coverage, trunk/branch primitives, autonomous avoidance, reset overlap and repeated full Medium trajectories remain open. **Accelerated Medium RL remains NOT READY.** See [collision validation](drone_collision_validation.md).

Later Hornbeam section traces found no blocking hit at 15% of tree height on either Visibility or WorldStatic, despite a simple collision box entry; the canopy at 80% blocked. This is a concrete tactical-geometry blocker, not just missing coverage. The accelerated Medium decision remains **NOT READY**.

## Phase 7A.1 collision gate

The BP drone root overlaps WorldStatic in legacy mode, so a swept actor move can pass through a solid wall. An opt-in blocking response and physical-hit diagnostic path have been added; a real wall hit and `DroneCrashed` with exact shared-Q accounting were observed in final-source Run_8218. Fixed-step paced/uncapped wall probes in Runs 8216/8217 matched at frame 305, but their logs include inactive-drone StateTree errors and preceded the last blocking-hit guard. Real cover/floor and attack cases remain open. **Accelerated Medium RL remains NOT READY.** See [collision validation](drone_collision_validation.md).

## Decision

**Conditionally ready for controlled, single-arena GoalOnly tabular experiments at 60 Hz.** The opt-in fixed-step modes are not validated for general Medium training, PPO, multi-arena learning, or bitwise Chaos equivalence. Ordinary RL timing is unchanged.

Source revision for the experiments: `b7b5ea11d757b93635e9a34aa1cb65f26e14eac9` plus dirty source snapshots recorded in each Run manifest. Map SHA-256: `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. The later local commits document the tested changes; they do not retroactively change the Run provenance.

## Collision callback consumers

The bot `OnActorHit` binding in `ADSimSimulationManager` writes fixed-step diagnostic events. It does not update reward, observation, health, movement, BT/StateTree, terminal state, or reset. The drone's `OnComponentHit` is a separate **semantic** crash path and is not covered by this conclusion. A binary asset name scan found no `OnActorHit`, `OnComponentHit`, or `ReceiveHit` binding names in the inspected Content assets; Blueprint graph node inspection was limited by protected editor graph properties, so this is not a proof about every Blueprint event.

Across the 15 paced/uncapped pairs 6400–6429, callback counts matched in 6 pairs. Extra callbacks were Bot–Cover/Floor notifications, including world step 296 in 6420/6421. Despite these differences, all 15 pairs matched terminal outcomes, executed transition order, reward and observations within the tolerances below, with no sampled-trajectory divergence over 0.003 cm. Thus the **observed** extra bot callbacks had no semantic effect on these runs. Collision callbacks were not suppressed. A drone hit or Blueprint response on another scene would need a separate check.

## Full 65-second simulated timeout

The initial opt-in deadline scheduling produced a first-episode timeout at 65.0167 s in Runs 6452–6454; a second episode ended at 65.0000 s. The first timer was scheduled at world time zero before the engine's first fixed tick. An opt-in one-step first-deadline compensation corrects that boundary without changing the configured 65 s timeout or the default mode.

After correction, Runs 6455/6456 (seed base 6200, two episodes each) and 6457/6458 (seed base 6300, one episode each) passed `timeout_probe_analysis.py`: every episode duration 65.0000 simulated s, reward −0.2000 exactly once, one terminal event, no accepted action, finite metrics, and the next episode beginning after the configured 1 s reset gap. Seeds for the two-episode runs were 6200 and 14119. The timer callback logs manager tick count 3899 at world time 65.0 because TimerManager fires before the manager Tick for that frame; the logical deadline is fixed step 3900. Count and ordering are documented rather than treated as a missing simulation step. Raw Run CSV/JSON/logs are under `Saved/Experiments/Run_6455`–`Run_6458`; summary: `Saved/ReliabilityValidation/FixedStepEquivalence/timeout_probe_6a3.json`.

## Transition contract

`fixed_step_contract.py` rechecks all 15 Phase 6A.2 pairs: 15/15 pass complete/error-free status, equal world-step counts, 24/24 executed actions per pair, unique transition IDs and order, equal terminal flags and outcomes, finite observation vectors of equal shape, observation/reward difference ≤1e−5, and sampled actor position difference ≤0.01 cm. These are scripted sequences, not learned-policy runs. Summary: `Saved/ReliabilityValidation/FixedStepEquivalence/rl_transition_contract_6a3.json`.

## Controlled tabular pilot and frozen evaluation

Runs 6460 (paced) and 6461 (uncapped) trained the same fresh pair-0 GoalOnly 2D tabular Q backend for five episodes with independent seeded RNG, seed base 6100, Reward v2, stable cover and fixed 60 Hz. Actual episode seeds were 6100, 14019, 21938, 29857, 37776. Both finished 5/5 goals and 33 executed transitions. Aligned action, observation and reward traces have no first divergence; reward difference ≤2e−9 and observation difference ≤1e−6. The saved episode-5 tables have the same 17 states and 51 Q entries, with maximum Q-value difference 0. Run-local manifests and Q JSON retain the full effective settings.

Active UE wall time was 22.8659 s paced and 1.5360 s uncapped; end-to-end including startup was 31.1440 and 9.1586 s. Both simulated 22.63333 s. These are **single runs**, not an acceleration confidence interval. Runs 6462 and 6463 loaded the respective Q tables for frozen evaluation on the same paced reference, holdout base 9900. Each finished five goals in 21 actions, with identical traces and rewards. The input Q-table SHA-256 before/after evaluation remained `43908d46a8ec97f8fbcbe8a13c8203946f5c260fb689da6b29775e6583e6359d`; no learning occurred during evaluation.

Five episodes with one training seed do not demonstrate convergence or general learning equivalence. Medium/drone collision semantics, long training, different maps and action policies remain open. No accelerated PPO training was performed.

## Verification and reproduction

UE 5.8 Development build passed. `Automation RunTests DSim`: 12/12 passed (`Saved/Logs/DSim_AcceleratedReadinessAutomation.log`). Python unit tests: 59/59 passed (`Saved/Logs/DSim_AcceleratedReadinessPythonTests_Final.log`). `git diff --check` passed before documentation/commit staging.

Use the existing `cpp_smoke.py` with **new** RunIds. For a paced/uncapped timeout pair, use `--fixed-simulation-fps 60 --fixed-timeout-probe --episodes 2 --benchmark-arenas 1 --scenario GoalOnly --seed-base 6200` and switch the runner's paced/uncapped fixed-clock option as documented in its `--help`; do not reuse 6455–6458. For the learner comparison, use `--fixed-training-pilot --fixed-simulation-fps 60 --episodes 5 --benchmark-arenas 1 --scenario GoalOnly --seed-base 6100 --fresh-training --trace-fixed-steps`, again with unique RunIds. Run `fixed_step_compare.py`, `fixed_step_contract.py`, and `timeout_probe_analysis.py` against the resulting raw folders. Inspect `run_summary.json`, per-arena `episode_summary.csv`, transition traces and Q JSON before interpreting any wall-time ratio.

## Remaining risks

- Blueprint graph event consumers were not fully inspectable through editor Python; a targeted PIE probe is needed if the tested assets change.
- Extra Chaos contact notifications exist. Their tested bot-contact differences were non-semantic, but this does not establish collision-stream equivalence under drone hits.
- Timeout was validated at 60 Hz for GoalOnly; other rates and Medium require their own boundary checks.
- The pilot did not evaluate independent training seeds or a difficult task; no general accelerated RL or PPO claim follows.
