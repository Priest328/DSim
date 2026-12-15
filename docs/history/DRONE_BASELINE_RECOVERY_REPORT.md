# UE 5.8 drone baseline recovery — diagnostic result

## Scope and provenance

The isolated worktree is `E:\projects\ds\DSim_ue58_recovery` on `ue58-drone-baseline`, created from `bf7771f3`. The original `E:\projects\ds\DSim` worktree was not edited. Its initial and final HEAD is `bf7771f3`; the hash of its unstaged binary diff remained `6b194cf826d2c34145084b0c55422ee265f2fc82`. The original dirty map has SHA-256 `4796cc5449a9f5b3fdb5930ddd5dd7e2776636e339c3a9b54525a67d1a7e16c3`. The integration worktree uses the **Git HEAD map**, SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7`. These geometries are not interchangeable for benchmark comparison.

The original uncommitted changes have unknown authorship. After reviewing them, I transferred only the UE 5.8 engine association, StateTree plugin and target settings; the pursuit-bot sweep exclusion; the absolute telemetry path handling; and the pawn's self-overlap guard. Each transfer has a separate commit. I did not transfer the old navigation object-type sweep as a movement rule: it rejects overlaps, including contacts that need not block motion. I did not transfer the old local avoidance candidates or the old fallback without an obstacle case demonstrating their need. I did not transfer the original dirty map, BuiltData, scripts, or documents.

## Findings and changes

* On the clean HEAD map, Run 700's channel sweep hit the bot's collision cylinder at the desired endpoint; the five avoidance candidates were clear. Excluding the pursued bot from obstacle checks made that direct route clear in Run 701. The object-type sweep was logged as a probe only and did not decide movement.
* The Blueprint navigation radius at runtime is **60 cm**, while the drone pawn's scaled box half extents are approximately **(2.326, 1.379, 1.022) cm** in Run 706. The sweep is conservative relative to the box. Mesh and other component collision have not yet been measured, so reducing the sweep radius would be premature.
* The pawn received overlap callbacks against its own MeshComp and SphereComp on episode start. The guard now ignores self-overlap; other overlap collisions retain the existing crash behavior. Run 703, with this guard, progressed until a real collision with `Floor` at `(-1805.614, 3388.454, -45.105)` on `slomo 10`. Its precise cause remains undiagnosed; it is not evidence that the route planner remained stuck.
* If every avoidance candidate is rejected, `FindSafeFlightTarget` now returns the current position rather than the blocked target. The pawn's direct movement path zeros velocity and stops when planning fails. Diagnostic logs identify channel hit, initial penetration, actor/component, start/end, object probe, candidate count and rejection count, displacement, and stationary or no-route time. Navigation diagnostic state resets between episodes.
* The telemetry component's previously uncommitted absolute-path fix was accepted because HEAD silently saved no telemetry in Run 700. Telemetry CSV exists in Runs 701–710. No attack or StateTree logic was changed.

## Verification

UE 5.8 `DSimEditor Win64 Development` build: **succeeded** after each code stage and at final code state. `uv run --python 3.12 --no-project -m py_compile Python/DSimBridge/cpp_smoke.py`: **passed**. Python Bridge itself was not changed; its unit suite was not rerun.

| Run | Profile | Seed | Slomo | Episodes | Result | Provenance |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 700 | CoverTest | 6100 | 10 | 1 | DroneCrashed at time 0, 0 actions; telemetry path failed | clean HEAD pawn, navigation audit |
| 701–702 | Medium | 6100 | 10 | 1 each | DroneCrashed at time 0, 0 actions | bot exclusion and telemetry fix; self-overlap still fatal |
| 703 | Medium | 6100 | 10 | 1 | self-overlap suppressed, then Floor collision after 2.21 simulated seconds | diagnostic dirty tree recorded in manifest |
| 704 | Medium | 6100 | 1 | 3 | 3 BotKilledByDrone; 2, 12, 9 actions | self-overlap guard, prior to no-route change |
| 705 | CoverTest | 6100 | 1 | 3 | 3 BotKilledByDrone; 11, 13, 15 actions | self-overlap guard, prior to no-route change |
| 706 | Medium | 6100 | 1 | 3 | 3 BotKilledByDrone; 1, 15, 7 actions | no-route and bounds diagnostics under test |
| 707 | CoverTest | 6100 | 1 | 3 | 3 BotKilledByDrone; 8, 12, 13 actions | navigation runtime reset under test |
| 710 | Medium | 6100 | 1 | 3 | 3 BotKilledByDrone; 2, 7, 7 actions | **clean tree**, HEAD `099eadf`, final code |
| 711 | Hard | 6100 | 1 | 3 | 3 BotKilledByDrone; 5, 9, 8 actions | **clean tree**, HEAD `371ae02`; every sampled route was direct |

These are C++ tabular-policy smoke runs, not policy comparisons. Physical trajectories differ between repeated same-seed runs. Run 710 confirms movement, attack, episode reset, telemetry output and no immediate spawn crash on a direct route. Hard in Run 711 also showed direct paths only; there were no sampled `blocked=1`, `detour`, or `no_route` logs. The runs do **not** validate detour selection, initial overlap with static geometry, no-route recovery, or a valid attack through/around cover. The `slomo 10` floor collision remains unresolved; use `slomo 1` for further geometry diagnosis.

Existing UE automation: `DSim.Bridge.StaleReply` **passed** in `Saved/Logs/DSim_Automation_709.log`. The `DSim.Agent.Lifecycle` test **crashed** in `UDSimBotAgentComponent::SubmitActionWithObservation()` at line 294 during the full suite (`Saved/Logs/DSim_Automation_708.log`), so the full suite is not green. This is outside the navigation edit and needs separate investigation. UE startup also emitted uninitialized debug-property warnings.

On 2026-12-08, the isolated editor-world `DSim.Drone.NavigationGeometry` automation test **passed** (`Saved/Logs/DSim_Automation_Nav_712.log`). It constructs a temporary blocking wall without saving a level, verifies all five candidates rejected and safe target held at the drone, moves the wall over the drone to verify initial penetration blocks the route, then removes the wall and verifies direct route recovery. It also checks navigation reset. This proves route selection under controlled collision geometry, not full-flight obstacle avoidance in a gameplay episode.

## Raw artifacts and reproduction

Each `Saved/Experiments/Run_700` through `Run_707`, `Run_710`, and `Run_711` contains an immutable `manifest.json` with Git SHA, dirty status, source/map hashes, UE target, RunId, seed, profile, time scale, observation/reward versions, and opt-in audit flag. Episode summaries and telemetry are under each `Arena_00_RL` directory. UE logs are `Saved/Logs/DSim_Cpp_<RunId>.log`. Runs 700–707 are exploratory and their manifests explicitly record their dirty states; **Runs 710–711** record clean Git status. No raw run was edited after creation.

From the isolated branch, build with:

```powershell
& 'E:\UE\UE_5.8\Engine\Build\BatchFiles\Build.bat' DSimEditor Win64 Development '-Project=E:\projects\ds\DSim_ue58_recovery\DSim.uproject' -WaitMutex -NoHotReload
uv run --python 3.12 --no-project Python/DSimBridge/cpp_smoke.py --run-id 712 --difficulty Medium --scenario-seed 6100 --nav-audit --episodes 3 --time-scale 1 --timeout 240
```

Use a new RunId because the script refuses to overwrite a run. The profile applies only to pair 0. No merge or push was performed.

## Commits and remaining gate

* `be985e8` — reviewed UE 5.8 settings.
* `804c490` — opt-in navigation diagnostics.
* `73e1c13` — run provenance manifest.
* `713fef0` — exclude pursued bot from route obstacle sweep.
* `5bca755` — preserve telemetry output path.
* `3474b91` — configurable smoke duration/time scale.
* `e1f899a` — ignore self-overlap callbacks.
* `099eadf` — stop on no route, reset diagnostics, record collision bounds.
* `371ae02` — initial diagnostic report.
* `32c732f` — clean Hard direct-route smoke result.
* `07622e7` — editor-world blocked/penetrating/recovered route regression test.

The integration branch is clean and builds. Direct-route movement and reset work in short `slomo 1` episodes, and a controlled collision fixture verifies no-route and recovery decisions. **Physical obstacle bypass in a gameplay episode is not yet established.** Before any Tactical Cover benchmark or merge, create a valid obstacle configuration for 3–5 gameplay episodes, diagnose the `slomo 10` floor collision, and fix the pre-existing Agent lifecycle automation crash. Do not equate the clean HEAD map with the dirty historical map.
