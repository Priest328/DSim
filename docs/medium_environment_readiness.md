# Phase 7A.5 — Medium environment integration gate

## Configuration and provenance

**Tactical Goal V2 pilot:** the new opt-in NavMesh local-target correction made a 3000 cm Hornbeam route reachable, but the frozen empty shared-Q v1 policy reached 3/3 development evaluation goals and the 60-transition trained policy reached only 1/3. Autonomous attempts produced no confirmed hit in the sampled diagnostic Runs. This is a technical navigation PASS and a learning-qualification **FAIL**; see [tactical learning pilot](tactical_learning_pilot.md). No long Medium training is justified by these data.

**Phase 7A.6 update:** the versioned opt-in `CoverThenGoal` route crossed the real Hornbeam using a checked NavMesh cover point and produced exposed, blocked LoS, then exposed again with a natural StateTree attack attempt (Runs 8283/8284/8286). Ordinary `slomo 1` Run_8285 reproduced the visibility sequence but timed out at 65 simulated seconds. No natural damage in this route or complete two-arena terminal matrix was observed. Controlled Medium learning remains **NOT READY**. Full evidence and separate mode decisions: [final tactical training gate](final_tactical_training_gate.md).

Branch `experiment/reliability-validation`; initial clean HEAD `35f2e32cc880af4c04e6ac0e0f38aab51b21381c`; reviewed source commit `359e579621e94392320d948774ce0173d7dee975`. UE 5.8 Development Editor, integrated `/Game/Maps/L_TestMap`, map SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. New diagnostics used fresh RunIds; historical raw Runs, map, Hornbeam mesh, RL formulas and rewards were not changed. The new Runs were produced with dirty-source manifests that include source-file hashes; their `GitSHA` field names the base HEAD, not a fully committed binary revision. See each Run's manifest for the actual command, source and DLL hashes. No historical manifest was rewritten after the source commit.

## StateTree startup — PASS for tested modes

On the real map all four `BP_DronePawn` instances log `target=None` during `PreInitializeComponents` (`Saved/Logs/Phase7A5_ordinary_final.log`). Previously the component's automatic `BeginPlay` start ran before `ADSimSimulationManager::ConfigureDroneForPair` assigned the target, and inactive `BP_DronePawn_C_5` failed to select an initial state. The minimal source correction disables automatic startup when the target is unassigned and guards explicit `StartAutopilotLogic` until assignment. Manager-controlled opt-in physical/shared-Q startup still starts only participating drones after target assignment. Final-source ordinary no-flag game-map automation: four DSim runtime tests PASS, zero StateTree errors. No-flag Run_8280 then confirmed the active pair actually enters `Root|Autopilot|PursueTarget` for 61 traced steps after manager startup, completes five accepted actions, and logs no StateTree error. Physical-mode startup and tests are separate. No log filtering was added.

## Autonomous cover and attack — PARTIAL

The real-tree diagnostic places the bot behind `BP_Cover_C_0`, aligns the bot's runtime goal/blackboard and verifies a NavMesh path. `DSimAutonomousCoverAttackProbe` is further opt-in and slows the scripted bot to 200 cm/s so the StateTree drone can catch it; this is a controlled diagnostic, **not** ordinary Medium difficulty. Run_8271 observed physical line of sight blocked initially, then clear, followed by a natural `AttackAttempt` and `AttackMiss`; no damage through cover. Final-source paired Runs 8275/8276 each had 20 matching actions over 631 aligned fixed steps, zero AI-state disagreement, blocked-to-clear visibility, one natural attack attempt/miss and no terminal damage. Max drone-position difference was 0.001 cm, max reward difference `2e-9`; comparison: `Saved/phase7a5_cover_compare.json`. This verifies reacquisition and attack selection in a *behind-cover → exposed* path, not a successful attack hit.

The required *exposed → behind cover → exposed* sequence did **not** pass. Run_8272 started exposed, but the bot did not move (`Goal move failed`), so no cover transition followed. Run_8273 failed its explicit initial-visibility check because a neighboring `BP_Cover_C_4` blocked the ray. Run_8274 started exposed, but the bot stopped near X −273 cm before reaching the trunk; again no cover transition. These failed raw diagnostics are preserved. The attempted exposed-sequence CLI/source variant was removed from the final implementation. The map or NavMesh was not altered to force a favorable result.

## Collision, reset and fixed-step regression — PASS for controlled probes

Current-source Runs 8277/8278 used a real lower-Hornbeam swept contact in fixed 60 Hz uncapped/paced modes. Each recorded one blocking contact, natural `DroneCrashed` after 10 executed actions, reset to the original spawn and 40 subsequent actions ending at an administrative budget boundary. `fixed_step_compare.py` aligned 1536/1536 steps and 50/50 transitions with identical collision event, episode outcomes, actions and terminal flags, no first divergence, max drone-position deviation 0.002 cm and max reward difference `1.5e-8`. Raw comparison: `Saved/phase7a5_collision_compare.json`. This is a controlled collision probe, not an autonomous collision decision.

## Two-arena shared-Q — PARTIAL terminal coverage

Run_8279 used two physical Medium arenas, active StateTree drones, ordinary clock at 60 FPS, episode-boundary shared Q and a fixed scripted TowardGoal choice. Both arenas contributed 60 accepted/finalized/committed transitions; global updates=120, policy version=2, barriers=2, unattributed reward=0, four natural `GoalReached` (two per arena), no StateTree errors or run-summary errors. The independent `shared_q_contract.py` passed (`Saved/Logs/Phase7A5_sharedq_contract_8279.log`). Per-arena episode seeds and CSV paths remained separate. This proves GoalReached accounting in this two-arena control. BotKilledByDrone, DroneCrashed and Timeout were **not observed** in that run; their two-arena shared-Q attribution remains unverified. It is not a learning-quality experiment.

## Physical collision envelope

The current opt-in swept root box is the tested collision shape. In isolated actor-scale-one automation its half extent is `(46.522,27.578,20.430)` cm. The actual map drone actors are scaled: runtime `GetScaledBoxExtent()` is `(2.326,1.379,1.022)` cm, while the scaled visual `S_Arrow` mesh bounds are `(12.949,2,2)` cm (`Saved/Logs/DSim_Cpp_8279.log`). The 120 cm C++ navigation radius is overridden to 60 cm in the Blueprint runtime probe. The arrow is a visualization placeholder, not a measured physical hull. Real lower-trunk and thin-wall sweeps block, but no reviewed body-envelope specification establishes that the tiny root box covers every intended body point. No collision primitive was resized. This remains a limitation for any general physical-contact claim.

## Release gates and decisions

| Gate | Result | Evidence / limit |
| --- | --- | --- |
| UE 5.8 build | PASS | `Saved/Logs/Phase7A5_build_final.log` |
| StateTree startup | PASS in tested ordinary/physical modes | No-flag `Phase7A5_ordinary_final.log` and Run_8280; physical `Phase7A5_editor_automation.log` |
| UE Automation | PASS | 15 DSim editor-context tests plus one engine test; four no-flag game-map runtime tests; zero StateTree errors |
| Python regression | PASS | 76/76, `Saved/Logs/Phase7A5_python_tests.log` |
| Shared-Q independent contract | PASS for Run_8279 | 120 exact updates, zero unattributed reward |
| Autonomous blocked→clear→attack selection | PASS for controlled slow-bot probe | Runs 8275/8276; natural miss, no protected-bot damage |
| Exposed→cover→exposed | FAIL / unvalidated | Runs 8272–8274; bot path or neighboring-cover obstruction |
| Two-arena terminal matrix | PARTIAL | GoalReached only in Run_8279 |
| Reviewed physical body hull | UNRESOLVED | Actual root box is much smaller than scaled arrow |

- **Ordinary Medium RL:** suitable only for a bounded diagnostic pilot with declared physical-mode and scenario settings; not ready for definitive learning-quality claims. GoalOnly research is unaffected.
- **Accelerated Medium:** NOT READY for training; paced/uncapped equivalence is narrow (one tree/attack/collision setup, limited seeds).
- **Multi-arena Hybrid:** NOT READY; two-arena ordinary-clock GoalReached accounting is not the complete terminal matrix, and accelerated Medium is not enabled.
- **PPO in Medium:** NOT READY on this evidence. No PPO training or inference was run in Phase 7A.5; earlier GoalOnly PPO results are separate.

No bounded Medium learning pilot was launched because the full autonomous cover sequence and two-arena terminal gate did not pass. No large training was launched.
