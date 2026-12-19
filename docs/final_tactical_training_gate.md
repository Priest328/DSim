# Phase 7A.6 — physical drone and tactical training gate

## Provenance and scope

Branch `experiment/reliability-validation`; initial clean HEAD `404138ada0d6e2db4f815328b59c73a7dd177fe2`. The opt-in diagnostic source was committed as `b962889961d27c4f0e9937788dc5d744d67b62f0`; the contract checker as `6c0ff125c9f82d39e6021453dbbe987e30db3e7b`. The clean-source runtime Run_8286 manifest records SHA `6c0ff125c9f82d39e6021453dbbe987e30db3e7b`, empty Git status and a source snapshot. Earlier Runs 8281–8285 used dirty source; their manifests contain the source snapshot and per-file hashes. UE 5.8 Development Editor; map `/Game/Maps/L_TestMap`, SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. The map, Hornbeam asset, reward, RL equations, shared learner and clock were unchanged.

## Physical scale audit

Run_8281 `Saved/Logs/DSim_Cpp_8281.log` records all four map `BP_DronePawn` actors at actor/root scale `(0.05,0.05,0.05)`. The unscaled root-box half extent `(46.522,27.578,20.430)` cm becomes `(2.326,1.379,1.022)` cm in world space. The diagnostic `S_Arrow` mesh has component scale `(1,1,1)` and world bounds `(12.949,2,2)` cm. The explosion overlap sphere has effective radius **50 cm**; the Blueprint effective attack range is **700 cm**. The map Blueprint overrides the C++ flight-navigation sweep radius to **60 cm** (prior Run_8260). These are different functional shapes: collision root, navigation clearance, visual marker and damage area. No project specification identifies a larger intended solid drone hull. Enlarging the root to match the arrow or navigation radius would therefore be arbitrary. The tested root can block a real trunk or wall, but body coverage and narrow-gap behavior remain unverified. No hull size was changed.

## Tactical route root cause and opt-in diagnostic

Runs 8272–8274 failed exposed-to-cover movement. The new navigation trace in Run_8281 explains the immediate path failure: after a successful first `MoveTo` from X −431 to about X −274, the next 200 cm `TowardGoal` waypoint was X −72, inside the Hornbeam obstruction. `AIController::MoveTo` then returned request code 0; `OnMoveCompleted` reported code 5; no path remained. The distant final goal's valid NavMesh path did **not** make every locally generated waypoint valid. The old stable-cover BT target was the cover actor's center, also unsuitable as a protected standing point. This is a route/action-target defect, not evidence that the full NavMesh is absent.

An opt-in `DSimTacticalCoverPointV2` branch now asks NavMesh for a projected point 300 cm behind the selected cover, requires a complete path and verifies that the **actual** `ECC_Visibility` ray from drone to candidate hits that cover. It leaves normal and historical stable-cover behavior unchanged. The diagnostic `CoverThenGoal` policy selects 12 real `TowardCover` decisions followed by `TowardGoal`; it uses the ordinary BT/MoveTo and StateTree, with no synthetic attack or damage. The 300 cm offset and 12-decision switch are fixed *diagnostic* parameters, not a validated general cover policy. `DSimAutonomousExposedRouteProbe` places the bot at X −431 and drone at X −731 relative to `BP_Cover_C_0` only under explicit flags. No map asset was edited.

## Actual runtime results

| Run | Clock | Evidence | Result |
| --- | --- | --- | --- |
| 8281 | fixed60 uncapped | 40 TowardGoal actions; first path succeeded, repeated local MoveTo failures from X −272.573 | Route **FAIL**, root cause captured |
| 8282 | fixed60 uncapped | early 6-cover-action diagnostic; movement across trunk but no blocked LoS samples | Route incomplete |
| 8283 | fixed60 uncapped | 40 actions; 12 cover/28 goal; 12/88 telemetry samples with `has_los=0`; later `has_los=1`; one natural `AttackAttempt`; no damage | Diagnostic route **PASS** |
| 8284 | fixed60 paced | same counts, visibility and attack attempt as 8283 | Diagnostic route **PASS** |
| 8285 | ordinary `slomo 1` | 40 executed actions and natural 65.0013 simulated-second `Timeout`; 12/315 blocked-LoS samples; one natural attack attempt; zero StateTree errors | Visibility/attack route **PASS**; exact fixed-action CLI contract **FAIL** because timeout superseded administrative stop |
| 8286 | fixed60 uncapped, clean source | 40 actions, 12 cover/28 goal, 12/88 blocked-LoS samples, reacquisition and one natural attack attempt, zero errors | Diagnostic route **PASS**; `Saved/phase7a6_route_contract_8286.json` |

The actor followed a real five-point NavMesh path to the projected cover side, while the autonomous drone moved around the tree. In Run_8283 the drone telemetry reported LoS blocked from simulated 4.283 to 6.650 seconds, then visible again. `AttackAttempt` occurred after reacquisition. The attempt missed; **BotKilledByDrone was not observed**. No protected-bot damage was observed. The drone did not silently traverse the trunk in this route; there was no impact in these particular runs. Real collision/reset evidence remains the controlled Runs 8277/8278 and natural two-arena GoalReached accounting remains Run_8279 (previous source). Those are distinct contracts, not a single complete Medium trial.

`fixed_step_compare.py` on 8283/8284 aligned 1231 world steps and all 40 transitions: same action/order, terminal flags, StateTree states and outcome; maximum bot/drone position differences 0.0015/0.001 cm, maximum observation difference `1e-6`, reward difference zero; no first divergence (`Saved/phase7a6_route_compare.json`). This is **one seed and one diagnostic route**, not general Medium equivalence. The ordinary Run_8285 timed out; fixed-step action budget ended at 20.5333 simulated seconds. Their time/terminal behavior is not equivalent.

## Verification

- UE build: PASS (`Saved/Logs/DSim_Phase7A6_Build4.log`); an intermediate build exposed a missing `NavigationPath.h` include and UE first-header-order errors, both corrected before final build.
- UE Automation: 15/15 `DSim.*` PASS; no unexpected StateTree startup errors (`Saved/Logs/DSim_Phase7A6_Automation.log`).
- Python regression: 76/76 PASS (`Saved/Logs/DSim_Phase7A6_PythonTests.log`).
- Independent shared-Q artifact contract: Run_8279 PASS, 120 accepted/finalized/committed updates and policy version 2. This contract checks prior-source data, not a new two-arena terminal matrix.
- Fresh route artifact checker: Runs 8283, 8284 and 8286 PASS (`Saved/phase7a6_route_contract_*.json`).
- `git diff --check`: PASS before source commits; no historical Run or asset altered.

## Readiness decision

| Experiment class | Decision | Specific reason |
| --- | --- | --- |
| Controlled ordinary Medium RL quality comparison | **NOT READY** | Diagnostic route reaches cover and reacquires, but no autonomous damage/kill in this route, GoalReached not observed, and ordinary 40-action route naturally times out. A frozen reachable-goal training scenario and independent holdout controls have not passed. No bounded learning pilot was started. |
| Accelerated Medium RL | **NOT READY** | Narrow one-seed fixed60 paced/uncapped route agrees, but ordinary-vs-fixed timeout/action duration differs and broader Medium terminal equivalence is untested. |
| Multi-arena Medium Hybrid | **NOT READY** | Run_8279 covers two-arena GoalReached only. Natural two-arena BotKilledByDrone, DroneCrashed and Timeout attribution and policy versions under the versioned route remain unobserved. |
| Medium PPO | **NOT READY** | No matching PPO action/transition or holdout test was run for this new diagnostic route. |
| Existing GoalOnly controls | **Unchanged** | These gates are independent of this Medium diagnostic. |

The actionable next experiment is a **bounded** versioned tactical route with a reachable goal and a natural attack hit or documented miss frequency, followed by two-arena natural-terminal accounting. The present successful visibility sequence does not justify a learning-quality claim or long training.
