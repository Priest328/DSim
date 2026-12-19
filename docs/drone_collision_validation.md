# Drone collision validation (Phase 7A.1)

## Source and scene

Baseline: `f371eb075956b8f6f464bec1f16bb6d341b8590b`, branch `experiment/reliability-validation`; probes use local source changes documented by `git diff`. UE 5.8 Development, `L_TestMap` SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Raw editor asset audit: `Saved/phase7a1_asset_audit.json`; commandlet log: `Saved/Logs/Phase7A1_asset_audit_runner.log`.

The map has 184 `BP_Cover` actors using the European Hornbeam mesh, 16 floor StaticMeshActors, and four BP drones. The cover and floor components report QueryAndPhysics, WorldStatic Block, and Visibility Block. Covers and floors carry `Environment`. No separate wall, building, Foliage, or PCG actor was found in the loaded map. A tree-trunk versus cover comparison is therefore unavailable on this map: the Hornbeam mesh serves as cover, and a visible trunk alone is not proof of a separate blocking primitive. No packaged-build collision probe was run.

## Confirmed movement defect

The BP drone root `CollisionComp` is a box, object type Pawn, with **WorldStatic Overlap** and Visibility Overlap. Its child visual mesh blocks WorldStatic but does not become the swept root. The registered automation-world root extent is `(46.522,27.578,20.430)` cm; visual mesh bounds are `(258.971,40,40)` cm. The flight-navigation sphere sweep uses radius 120 cm on WorldStatic, a different shape/query. The legacy actor sweep against a solid test wall applied the entire requested 1000 cm without a blocking hit. With root WorldStatic Block and a 120 cm test box extent, the same sweep applied 328 cm, returned the wall actor/component and impact normal `(-1,0,0)`. An intentional Overlap response still permits traversal. This establishes collision prevention, not successful obstacle avoidance. Evidence: `DSim.Drone.RootSweepSemantics`, `Saved/Logs/Phase7A1_automation.log`.

Active movement calls in Pawn and StateTree follow mode use swept actor movement. Manager spawn/reset teleports are unswept by design. A visual mesh extending beyond the root remains a risk even with root blocking enabled. High-speed tunneling, navigation recovery against the real cover mesh, initial penetration, floor contact, and the actual attack path have not passed controlled runtime probes.

## Opt-in diagnostic mode

`-DSimDronePhysicalCollision` switches the BP root response to WorldStatic Block and enables current-position/Visibility checks before AttackDive damage. It requires a real blocking Environment hit before `DroneCrashed`; incidental overlap cannot classify a crash. `-DSimDroneCollisionTrace` logs requested and applied movement, hit actor/component and normal. These flags leave the default legacy mode unchanged. The mode still uses the BP root shape and is **diagnostic only** until shape coverage and attack cases are validated.

Run_8215 (`Saved/Experiments/Run_8215`, `Saved/Logs/DSim_Cpp_8215.log`) hit a tagged procedural wall through real swept drone movement, called `OnDroneHit`, emitted one `DroneCrashed`, and completed with 10 accepted/committed Q transitions and zero unattributed reward. The wall collision was a physical hit, not a directly injected terminal event. Runs 8216 and 8217 used fixed 60 Hz paced and uncapped execution: both hit the wall at logical frame 305, simulated time 5.100000 s, with the same impact point, normal, applied 445.298 cm of the requested 1000 cm, and one `DroneCrashed`. Both completed 50 fixed scripted actions. These two runs preceded the final one-line `bBlockingHit` guard and therefore are diagnostic evidence, not final-source validation. They also logged initialization errors for three inactive drones; they cannot validate the complete Medium scenario.

After the final build, Run_8218 repeated the ordinary-clock shared-Q probe: actual blocking contact, one `DroneCrashed`, 10 executed actions, 10 Q updates, zero unattributed reward and zero run errors. The independent contract passed (`Saved/Logs/Phase7A1_shared_q_8218.log`). Raw data and source-dirty manifest are in `Saved/Experiments/Run_8218`. This confirms the final guard under the ordinary clock, not fixed-step equivalence.

`DroneExplode` previously classified a crash from explosion-overlap array shape; Run_8213 exposed a no-contact crash. The opt-in branch now requires blocking contact. Legacy classification remains unchanged. The opt-in attack path checks current bot position and `ECC_Visibility` before damage, but exposed/covered/partially exposed bot cases have **not** been validated in an end-to-end attack run. `cover_between` agreement with physical queries remains open.

## Verification and gates

UE build: `Saved/Logs/Phase7A1_build_postlegacy.log`, exit 0. Automation: `Saved/Logs/Phase7A1_automation_final.log`, 15 DSim tests passed including `RootSweepSemantics`; `RuntimeCrashPath` requires its opt-in game-world invocation and is evidenced by Runs 8215/8218. Python: `Saved/Logs/Phase7A1_python_final.log`, 73 tests passed. `git diff --check` passed.

**Medium accelerated training remains blocked.** Required next evidence: final-source paced/uncapped collision pair, real cover/floor/tree-category probes, no inactive-drone StateTree errors, swept shape versus visual bounds, attack/LoS matrix, high-speed thin-wall test, and reset/recovery checks. No long training was started.
