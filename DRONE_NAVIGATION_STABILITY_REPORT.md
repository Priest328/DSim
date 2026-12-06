# Drone navigation baseline audit and integration plan

## Decision

**Stop before a new benchmark.** The current UE 5.8 runtime is built from material uncommitted changes to drone navigation and build configuration. Git HEAD `6baa1e5e51df52c70285b1621ad9f3b9b6407d21` alone does not reproduce the binaries or the stationary drone seen in CoverTest. None of the pre-existing edits was staged, reset, or included in this report commit. No PPO or large run was started.

## Captured working-tree baseline (2026-12-06)

`git diff --binary | git hash-object --stdin`: `6b194cf826d2c34145084b0c55422ee265f2fc82`. `git status --porcelain=v1 -uall | git hash-object --stdin`: `0ec5bbe931ca5517bc23c78c1aee04cbe64aaa25`. The status includes modified `L_TestMap` and BuiltData assets, `DSim.uproject`, both target files, four drone source files, and unrelated untracked notes/scripts. The build used for prior diagnostics was `Build.bat DSimEditor Win64 Development -Project=E:\projects\ds\DSim\DSim.uproject -WaitMutex -NoHotReload` with UE 5.8, but those dirty inputs were not represented by the manifest Git SHA.

SHA-256 of relevant working files:

| File | SHA-256 |
|---|---|
| `Source/DSim/Character/Drone/DSimDronePawn.h` | `8AB758CB0C12628FD37A385BA9742644AF0803AC80A5D692D36D3EE6905E6050` |
| `Source/DSim/Character/Drone/DSimDronePawn.cpp` | `D282B52FEE10D7A501F3A7DBE3A56ACD8EB6A253CD4894DC9AFC20826A439B50` |
| `Source/DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.cpp` | `D113EA0EF6802764461AF701A58AD42BF6688CF5F23E1115B285BE95C8E5009E` |
| `Source/DSim/Character/Drone/Components/DSimDroneTelemetryComponent.cpp` | `32E9C038BB75E8842E3981B7B3AB3B3420FA5A23F444A6700C2CCF13CD7269D5` |
| `DSim.uproject` | `E8B009ACA81794A2DC05C24E3D45E83C0D617D5178D7C1FEF1042AE7729A6E0F` |
| `Source/DSim.Target.cs` | `EC79B511A811920D98D69E9B133F13B701792110D2548D4078CBDCF12CE90344` |
| `Source/DSimEditor.Target.cs` | `4FF69FCBD44EC68C90564B2D3274686B1BE96EA7C78778A0C848B27E0321A2B6` |
| `Content/Maps/L_TestMap.umap` | `4796CC5449A9F5B3FDB5930DDD5DD7E2776636E339C3A9B54525A67D1A7E16C3` |
| `Content/Maps/L_TestMap_BuiltData.uasset` | `CEE09C141E24D9240A7C418F152C5A8855B1FB410BEF979EBE47AE2E8C31E306` |

## Which uncommitted edits affect behavior

- `DSimDroneFlightNavigationComponent.cpp` changes the no-route fallback from a blocked desired target to the drone's current position, ignores the bot in the sweep, adds a `WorldStatic`/`WorldDynamic` object sweep, and adds five local avoidance candidates. These directly change movement and collision avoidance. `HasClearPath` rejects **any** object-sweep hit, including possible initial overlap hits; it does not report the actor, component, hit time, or whether the hit blocks movement. The candidate score calls `HasClearPath` again. Thus every candidate can be rejected without a diagnostic reason and `FindSafeFlightTarget` can repeatedly return `From`.
- `DSimDronePawn.cpp/.h` add crash-context logs and suppress invalid/self overlap handling. These change collision processing and reset diagnostics; the attack damage branches themselves are not fixed by these edits. The added episode-start timestamp is used only for logs.
- `DSimDroneTelemetryComponent.cpp` changes output-path resolution, affecting where raw CSV is saved, not the sampled flight behavior.
- `DSim.uproject` and target files move the working build from UE 5.7 settings to UE 5.8 and enable StateTree explicitly. Their status matters for a clean UE 5.8 reproduction. Dirty `L_TestMap` assets could also change collision/NavMesh geometry; their binary diff is not attributable to this task and must be treated separately.

## Observed mechanism and open tests

In first-episode telemetry of CoverTest Runs 441, 444, and 446, the arena-0 drone's displacement was **0 cm**. The first telemetry frames show `obstacle_ahead=1`, a desired target at the bot, and a safe target equal to the drone's spawn `(-1177, 1011, 538)`. Minimum drone-to-bot distances were about 2355, 1743, and 1598 cm. At that location, the drone cannot satisfy the 350 cm close-attack condition. These observations establish the stationary outcome; the exact candidate rejection cause still requires hit-level diagnostics before changing the sweep.

`UDSimSTTask_SelectDesiredFlightTarget` in SimplePursuit refreshes the bot's current position each tick without requiring LoS. `UDSimSTTask_FindSafeFlightTarget` calls navigation each tick. Thus repeated planning does occur, but repeated failure can keep the safe target at the current position indefinitely. The object's collision extent should be compared with the 120 cm spherical navigation sweep and the pawn's collision box before changing candidate geometry. Do not remove collision checks merely to force movement.

AttackDive has an independent integrity gap: `TickAttackDive` treats arrival within 180 cm of a cached impact point **or** proximity to the current bot as impact, then applies 100 damage without a fresh bot-distance or `ECC_Visibility` check. A bot that moved away or hid could be hit from the old point. The close-range attack checks cached LoS and 350 cm distance. A scenario-only opt-in mode should re-evaluate live distance, visibility, and blocking collision immediately before damage, and emit `AttackAttempt`, `AttackHit`, `AttackMiss`, or `AttackBlocked`; legacy branches should remain unchanged.

## Separate integration plan requiring review of pre-existing edits

1. Decide ownership of the pre-existing UE 5.8 `.uproject`/target changes and both map binaries. Preserve the map unchanged for historical runs; use a clean copy for any new test level. Record explicit approval before incorporating earlier uncommitted files into a commit.
2. Isolate the existing navigation diff in its **own** reviewed commit or clean worktree, preserving its authorship. Test the object sweep against a free route, an actual blocking cover, and an initial overlap. Record candidate count, hit actor/component/channel, penetration, and reason for each rejection. Measure drone displacement and stuck duration; do not silently substitute a new spawn.
3. Review the existing pawn crash logging/overlap change separately, then the telemetry path change separately. Build UE 5.8 from the resulting clean commit and record a content hash of the test map. Only then add new opt-in attack-integrity and spawn-validation code in distinct commits.
4. Validate 3–5 episodes per configuration: active pursuit, obstacle avoidance, no endless unreported stall, genuine hit, stale-target miss, occluded miss, collision-free spawn, reset of velocity/autopilot, and legacy SimplePursuit. Run UE automation tests and a short C++ backend smoke. Run Python tests only if the bridge changes. The diagnostic manifest must include HEAD, dirty-status/diff hashes (ideally empty), source/map SHA-256, UE build target/configuration, RunId, seed, scenario and time scale.
5. Prepare a Tactical Cover profile or separate level only after both safe and interception spawn lanes pass movement, spawn, physical LoS, and attack checks. Then perform the short smoke and `slomo 1` control. No policy benchmark or PPO training is authorized at this gate.

No new build, runtime run, UE automation test, or bridge test is claimed in this audit stage. Prior diagnostic evidence and paths are in `TACTICAL_COVER_CHALLENGE_REPORT.md` and `Saved/Experiments/Run_440`, `441`, `444`, `446`, `621`, `626` with UE logs under `Saved/Logs`.
