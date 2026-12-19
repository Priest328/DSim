# Hornbeam collision root cause (Phase 7A.3)

## Finding

The lower-trunk failure reported in Phase 7A.2 was a query-mode mismatch, not a missing simple collision primitive. In UE 5.8, the overload of `UWorld::LineTraceSingleByChannel` without explicit query parameters uses `FCollisionQueryParams::DefaultQueryParam`, whose `bTraceComplex` is true (`Engine/Private/Collision/WorldCollision.cpp:50`). A freshly constructed `FCollisionQueryParams` uses simple tracing. The Hornbeam asset uses `CTF_UseDefault`; the project resolves it to `UseSimpleAndComplex`.

At `BP_Cover_C_0`, the BodySetup has one trunk box (local center `(-11.168,3.596,399.577)` cm; size `(100.911,104.288,803.790)` cm) and one canopy sphere. At lower Z `176.215` cm, an explicit simple `ECC_Visibility` ray hits the trunk box; the complex ray misses mesh triangles there. At upper Z `1166.744` cm both modes hit. The component is `QueryAndPhysics`, has initialized physics state and blocks `Visibility` and `WorldStatic`. Navigation, attack and physical-cover observation construct explicit query params and therefore use simple collision. The historical map and Static Mesh were not changed; map SHA-256 remains `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`.

## Runtime evidence

- `Saved/Logs/Phase7A3_geometry_modes.log` and `Phase7A3_geometry_audit2.log`: explicit simple/complex and direct component queries, exact ray coordinates and hits.
- `Saved/Logs/Phase7A3_geometry_samples.log`: four spatially separated BP covers, three trunk heights and two directions (24 direct/world simple hits), with four outside-volume rays missing. This sample does not certify all 184 covers or thin branches.
- Run_8250, `Saved/Logs/DSim_Cpp_8250.log`: real lower-trunk drone sweep requested 1691.650 cm, applied 790.065 cm, hit `BP_Cover_C_0.Mesh` with normal `(-1,0,0)` and no initial penetration, then followed the natural `OnDroneHit` → `DroneCrashed` path.
- Run_8252: physical lower-trunk visibility blocked an actual attack; `cover_between=1`, `AttackBlocked`, no bot kill or drone crash. Run_8251 was a contaminated diagnostic: actors were left near one another after the probe and a later normal tick killed the bot. The test now restores positions after non-impact probes; Run_8251 is not success evidence.

## Decision

No collision asset correction is justified. The validation test now names and logs simple versus complex queries explicitly. Lower-trunk collision and direct attack blocking pass in the sampled geometry. Autonomous StateTree avoidance, reset placement, multi-arena equivalence, partial exposure and the physical drone hull remain separate gates; no broad Medium training-readiness claim follows from these probes.

## Additional checks and limits

The UE 5.8 editor build passed (`Saved/Logs/Phase7A3_build_attackrestore.log`). The DSim automation command returned success and logged four completed runtime test cases, but also emitted one `LogStateTree: Error` for `BP_DronePawn_C_5` while initializing the map (`Saved/Logs/Phase7A3_automation.log`). Therefore the suite is **not an error-free environment validation**. Python regression passed 73/73 (`Saved/Logs/Phase7A3_python_tests.log`). The independent shared-Q contract passed on existing Run_8246 (`Saved/Logs/Phase7A3_sharedq_contract.log`); it was not a new Medium shared-Q experiment.

Runs 8253/8254 exercised two physical Medium arenas with opt-in blocking at fixed 60 Hz, paced/uncapped, identical seed and a 20-action administrative budget. Both completed 2 episodes and 20 executed actions over 331 world steps with zero run-summary errors. Both arena telemetry files contain 17 rows; drone X moved from −2977 cm to approximately −1287/−1264 cm and `obstacle_ahead` was recorded on 15 rows per arena. The paired telemetry positions matched at the recorded samples. These runs show active StateTree movement and two-arena participation, **not** an autonomous tree-trunk encounter, avoidance success, or natural terminal-event equivalence. The episode outcomes are administrative action-budget boundaries, not natural successes. `Saved/Experiments/Run_8253`, `Run_8254` and their runner logs contain the raw evidence.

**Readiness: NOT READY for long Medium or accelerated Hybrid training.** Remaining gates include an autonomous trajectory actually encountering a real trunk, reset placement around solid geometry, broader cover/attack cases, physical hull review, and resolution of the map-initialization StateTree error. No long training was run.
