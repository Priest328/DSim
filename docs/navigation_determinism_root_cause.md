# Fixed-step cover navigation: root-cause evidence

## First divergence, before navigation correction

Runs 6363/6364 used the same map, seed 8100, binary and scripted Cycle policy. In episode 2 their bot locations and velocities agreed through local world step 422. At step 423, the paced BT still reported `Move To`, whereas the uncapped BT reported `Cover move failed`.

Opt-in `-DSimTraceNavigation` logs in Runs 6390/6391 reveal the event ordering for the affected bot controller:

| Event | Paced Run 6390 | Uncapped Run 6391 |
|---|---|---|
| Initial cover `MoveTo` | frame 146, request 18; path valid, partial, 2 points, acceptance 100 cm | frame 146, request 18; same path properties |
| Pawn at block point | (-1872.556, 2560.741, 71.650) cm | same |
| Request 18 completed | frame 580, world 9.683332756 s; `Blocked`, flag 2 | frame 566, world 9.450000493 s; `Blocked`, flag 2 |
| First BT difference | local step 423, after the earlier completion in uncapped | local step 423, `Cover move failed` |

UE 5.8 `UPathFollowingComponent::UpdateBlockDetection()` samples only when `GameTime > LastSampleTime + BlockDetectionInterval`. Engine defaults are 10 cm, 0.5 s, 10 samples. The two fixed clock paths represent 1/60 s with slightly different floating-point values; this strict 0.5 s boundary chooses different sampling frames. The movement was genuinely blocked in both modes. The **timing of the blocked result** caused the BT divergence. There is no evidence here of a failed initial NavMesh query or different initial geometry; the request returned a valid partial path in both modes.

## Minimal opt-in correction and result

`-DSimQuantizeNavBlockDetection` configures the same 10 cm and 10 sample defaults with interval `0.5 - 0.0001` simulated seconds. Block detection remains active, and no collision/path check is disabled. The small offset places nominal half-second sampling on the same 60 Hz tick. It is isolated to the flag and leaves historical/default RL behavior unchanged.

Runs 6392/6393 repeat seed 8100 with the flag: 775 aligned step rows, no first trajectory or AI divergence; 24/24 actions and 2/2 outcomes match. Five additional pairs per scenario are in Runs 6400–6429. Their machine-readable comparisons are `Saved/ReliabilityValidation/FixedStepEquivalence/{goal,medium,collision}_nav_quantized.json`.

The remaining difference is collision callback **multiplicity**, not a demonstrated trajectory difference: for seed 8100, `OnActorHit` callbacks count 716 paced versus 724 uncapped. These callbacks are not a complete Chaos contact stream, and equal world steps do not prove equal Chaos internal substeps. No change was made to suppress these events or alter physics. The bounded, opt-in 0.0001 s timer adjustment has been checked at 30, 60 and 120 Hz and over 84.5 simulated seconds in GoalOnly, but not over arbitrary durations, all rates or timeout paths; an integer-step scheduling contract is preferable if this mode is promoted beyond diagnostics.

## Repeated controls and remaining contract gap

Five paced/uncapped pairs per scenario (Runs 6400–6429) matched all 24 executed actions per pair, terminal labels, observations/rewards to recorded precision, AI trace states and sampled actor trajectories within 0.003 cm. Same-mode duplicate pairs (6430–6441) were identical even in callback counts. Cross-mode callback counts differed in some Medium and cover-collision pairs, so this is a mode-dependent residual, not evidence that block detection is still choosing different frames. Runs 6442–6445 additionally matched at 30 and 120 fixed Hz on GoalOnly; Runs 6446/6447 matched 100 actions across 5070 world ticks and 84.5 simulated seconds. Neither is a direct test of the 65 s episode timeout or full Chaos contact equivalence. See the [fixed-step report](fixed_step_equivalence_validation.md) for all RunIds and acceptance limits.

For Runs 6420/6421, the first per-world-step collision-callback count difference is already at world step 296 (3 paced versus 1 uncapped), before the former cover-navigation divergence. This supports treating callback multiplicity as a separate unresolved timing/physics observation, rather than attributing it to the later BT branch.

At that step, the paced trace records two bot–`BP_Cover_C_12` hits and one bot–`Floor` hit; uncapped records one bot–cover hit. Bot positions differ by about 0.001 cm. The 24 aligned transition rewards in this pair differ by at most 8×10⁻⁹, and terminal labels agree, so no reward or terminal effect was observed in this short run. The manager's hit callback binding is trace-only, but Blueprint collision handlers and Chaos contact scheduling have not been exhaustively audited. The callback count difference remains a physical-contract limitation.

A final instrumentation-only rebuild and pair (Runs 6448/6449) confirmed `RecastNavMesh-Default` was present on both sides when the first move was requested, with a valid returned path. The paired step comparison again found no AI/trajectory divergence (24/24 actions; maximum bot difference 0.0015 cm), while hit callback totals remained 716/724. `nav_available=1` means navigation data existed; it is not a direct measurement of asynchronous NavMesh update completion.

In that final pair the affected bot's blocked callback occurs on **frame 566 in both modes**, at the same pawn location; world times differ only by fixed-clock floating representation (9.449999437 versus 9.450000493 s). Request IDs are 17 and 14, respectively, and should be treated as opaque engine identifiers rather than an equality requirement: other controllers also issue requests in the shared UWorld. The matched callback frame, result and pawn state establish the corrected event ordering relevant to the BT branch.

The engine's default block detector remains the code path in ordinary training. For review, the navigation instrumentation is confined to `-DSimTraceNavigation`; the boundary correction is confined to `-DSimQuantizeNavBlockDetection`. No source or generated trace has been committed because this branch entered Phase 6A.2 with a large dirty tree containing earlier experimental work. A reviewable commit sequence would first isolate the earlier Phase 1–6A changes, then commit the AIController diagnostic/correction and CLI flag, then documentation and tests; staging the current whole-file `cpp_smoke.py` diff would also capture earlier unrelated work.

Verification on the latest source: UE 5.8 Development build succeeded, UE Automation `DSim` 12/12 (`Saved/Logs/DSim_NavigationDeterminismAutomation_6451.log`), Python unit tests 56/56 (`Saved/Logs/DSim_NavigationDeterminismPythonTests.log`), and `git diff --check` was clean. Git HEAD remained `b7b5ea11d757b93635e9a34aa1cb65f26e14eac9`; map SHA-256 remained `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Every new Run manifest records its dirty source snapshot and effective command.
