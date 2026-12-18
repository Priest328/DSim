# Fixed-step pacing equivalence validation (Phase 6A.1)

## Decision

**Short scripted transition and sampled trajectory equivalence: validated under opt-in deterministic BT, fixed timers and navigation block-detection controls. Collision callback equivalence and accelerated learner equivalence: not validated.** Five paired seeds in each of GoalOnly, Medium and cover collision match aligned actions, outcomes and sampled actor trajectories after the Phase 6A.2 correction; some cross-mode OnActorHit counts still differ. The older runs analyzed below are retained as before-fix evidence. Default training and historical data were not changed.

## Configuration and provenance

- Branch `experiment/reliability-validation`, HEAD `b7b5ea11d757b93635e9a34aa1cb65f26e14eac9`, dirty worktree. Every Run has `manifest.json`, source snapshot, individual source checksums, command, Git state and hardware. The test binary hash is identical **within each pair**. Earlier GoalOnly/Medium pairs used DLL SHA-256 `74ffb813011cdf0efe50cedfc5596eeb3141a675dbe139fee6b37c35e8ff6c9a`; cover-collision pairs used `0826a360ef90df331f232af8f79157106b20a3ea3455a7f36a0a369bba83c1c6` after collision-event instrumentation. Whole ZIP source-snapshot hashes differ because ZIP metadata are time-dependent; inspect the per-file hashes in each manifest.
- UE 5.8 `DSimEditor Win64 Development`, `-nullrhi`, one physical arena, map `/Game/Maps/L_TestMap`, SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`; Medium, Reward v2, stable-cover, `slomo 1`, seeded training/scenario streams and `DSimParallelSeedInterleave`. Scripted policy runs in-process, so Python Bridge latency is absent from these runs.
- **Paced:** transient `GEngine->bUseFixedFrameRate=true`, `FixedFrameRate=60` at manager BeginPlay (`-DSimFixedPacedFPS=60`). UE's `UpdateTimeAndHandleMaxTickRate` waits for the frame period and assigns a fixed logical delta. **Uncapped:** `-UseFixedTimeStep -FPS=60` with no FPS cap. Both require `-DSimFixedSimulationFPS=60` and an exact accepted-action quota. The CLI rejects dilation and a simultaneous `t.MaxFPS` cap. This uses UE-supported fixed frame pacing, not global time dilation.
- Exact per-run budgets: GoalOnly 32 actions, Medium 24 actions, cover-collision 24 actions. Five independently seeded, paired repetitions per scenario. The final partial episode is explicitly `StoppedManually` at the action quota; its actions count, but it is not misclassified as a natural terminal success.
- Raw files: `Saved/Experiments/Run_6286` through `Run_6315`. Each traced Run has `step_trace.csv`, `transition_trace.csv`, episode summaries, telemetry, performance samples, `run_metrics.json`, `run_summary.json`, manifest and UE log. Cover-collision Runs also have `event_trace.csv`. Machine-readable comparisons and 95% t-interval summaries: `Saved/ReliabilityValidation/FixedStepEquivalence/{goal_only,medium,collision}.json`.

Engine source inspected locally: `Engine/Source/Runtime/Engine/Private/UnrealEngine.cpp::UpdateTimeAndHandleMaxTickRate`; Epic documents [fixed frame rate project settings](https://dev.epicgames.com/documentation/unreal-engine/general-engine-settings-in-the-unreal-engine-project-settings) and [Chaos substepping](https://dev.epicgames.com/documentation/unreal-engine/physics-sub-stepping-in-unreal-engine).

## Trace contract

`step_trace.csv` is indexed by global world step, pair and episode, and contains world delta, bot position/`ACharacter::GetVelocity()`/movement mode, drone position/orientation, StateTree active-state names, BT active node and blackboard action. `transition_trace.csv` captures accepted executed action, observation values, reward and terminal flags. `event_trace.csv` records episode start, terminal code and `OnActorHit` callbacks (actor, other actor, component, blocking flag, impact point). The comparison script aligns step traces by **episode-local step**, and transition traces by episode/action index. The drone pawn moves with `AddActorWorldOffset`; its inherited `GetVelocity()` column is zero and must **not** be interpreted as autopilot velocity. The comparison derives effective drone velocity by position difference divided by fixed delta.

Event callbacks are not a complete Chaos contact stream: multiple callbacks can describe repeated contact with one obstacle. Runtime physics settings report `bSubstepping=false`, `MaxSubstepDeltaTime=0.016666668`, `MaxSubsteps=6`; the latter two are configured bounds, **not measured substep counts**. Exact Chaos internal step counts are unavailable from this trace. World-step mismatch count was zero in every fixed-clock Run.

## Trajectory and AI comparison

Each pair is paced/uncapped. `First` is the first episode-local step with >0.1 cm position deviation or AI/action-state mismatch. Position columns are maximum Euclidean difference on aligned episode-local steps; raw JSON also contains mean deviations, effective velocity and orientation differences. All five seeds in each scenario used the same map, scripted policy and binary within the pair.

| Scenario | Runs | Seed | First | Max bot cm | Max drone cm | Terminal agreement | Hit callbacks paced/uncapped |
|---|---|---:|---:|---:|---:|---:|---:|
| GoalOnly | 6286/6287 | 6100 | 25 | 18.8 | 0 | 8/8 | unavailable |
| GoalOnly | 6288/6289 | 6200 | 27 | 81.3 | 0 | 8/8 | unavailable |
| GoalOnly | 6290/6291 | 6300 | 27 | 28.0 | 0 | 8/8 | unavailable |
| GoalOnly | 6292/6293 | 6400 | 26 | 90.8 | 0 | 8/8 | unavailable |
| GoalOnly | 6294/6295 | 6500 | 25 | 72.7 | 0 | 8/8 | unavailable |
| Medium | 6296/6297 | 7100 | 28 | 66.9 | 10.0 | 2/2 | unavailable |
| Medium | 6298/6299 | 7200 | 29 | 58.9 | 9.9 | 2/2 | unavailable |
| Medium | 6300/6301 | 7300 | 27 | 63.2 | 9.9 | 2/2 | unavailable |
| Medium | 6302/6303 | 7400 | 28 | 66.9 | 10.0 | 2/2 | unavailable |
| Medium | 6304/6305 | 7500 | 30 | 13.4 | 10.0 | 2/2 | unavailable |
| Cover collision | 6306/6307 | 8100 | 30 | 308.2 | 98.6 | 2/2 | 715/616 |
| Cover collision | 6308/6309 | 8200 | 25 | 443.7 | 206.7 | 2/2 | 609/616 |
| Cover collision | 6310/6311 | 8300 | 26 | 145.9 | 49.3 | 2/2 | 718/705 |
| Cover collision | 6312/6313 | 8400 | 30 | 391.7 | 147.9 | 2/2 | 630/616 |
| Cover collision | 6314/6315 | 8500 | 27 | 437.0 | 157.6 | 2/2 | 609/616 |

At the first divergence of Run 6286/6287, both positions and velocities were identical, but paced BT selected `Get Forward Goal Location`/action 1 at world step 26; uncapped did so at step 28. In Run 6296/6297 the StateTree remained `Root|Autopilot|PursueTarget` while BT action timing diverged at episode-local step 28. Thus the earliest observed difference is **AI scheduling**, not a position-integration rounding error. The exact underlying scheduling dependency (BT timer, navigation readiness or another asynchronous task) is **not yet isolated**. Equal terminal labels do not imply equal transition histories.

The scripted discrete action matched on every transition that could be aligned by episode/action index (GoalOnly 30–32 of 32, Medium and collision 24/24). Some GoalOnly episodes reached the goal at different action indices: maximum aligned reward difference approached 1.0 because the one-time terminal reward shifted, not because it was duplicated. Medium maximum aligned reward difference was 0.00146–0.00198; cover-collision ranged 0.00331–0.09955. Maximum observation-component differences were 0.10–0.15 in GoalOnly/Medium and up to 0.72 in cover-collision. The `Cycle` collision scenario selected all three actions and produced blocking hits with `BP_Cover` and `Floor`; paired hit counts and step-aligned hit events differ. These differences are meaningful relative to a 5 cm position tolerance, an exact terminal-action/impact sequence, and 0.001 transition-reward tolerance. They are not explained by fixed-step floating-point precision alone.

### Same-mode variability control

Four additional GoalOnly Runs used the **same seed 6100 and 24-action budget** on the collision-instrumented binary: paced Runs 6316/6317, uncapped Runs 6318/6319. Paced-versus-paced first diverged at episode-local step 28 with maximum bot-position difference 46.19 cm; uncapped-versus-uncapped diverged at step 26 with maximum 91.65 cm. Cross-mode 6316/6318 diverged at step 28 with maximum 72.68 cm. All matched 6/6 terminal labels. Their raw traces and comparisons are in the corresponding Run folders. **Therefore the observed paced/uncapped differences cannot be causally attributed to pacing alone:** the current BT/navigation/engine setup already varies between nominally identical same-mode runs. The first-divergence investigation must next isolate that baseline nondeterminism.

## Measured throughput (five independent paired seeds per row)

Values are mean and two-sided 95% Student-t interval with 4 degrees of freedom. These are **diagnostic throughput measurements under divergent trajectories**, not a physics-equivalent computational speedup. `active` comes from UE `run_summary.json`; `end-to-end` comes from Python `run_metrics.json` and includes UE startup. All runs used opt-in step tracing; absolute throughput includes that instrumentation cost.

| Scenario | Mode | Active wall s | End-to-end wall s | Actions/active s | Sim s/active s | Normalized UE CPU % | Peak RAM MB |
|---|---|---:|---:|---:|---:|---:|---:|
| GoalOnly | Paced | 26.21 [25.48,26.94] | 33.81 [33.15,34.46] | 1.22 [1.19,1.26] | 0.99 [0.99,0.99] | 0.92 [0.85,1.00] | 1814 [1807,1821] |
| GoalOnly | Uncapped | 1.64 [1.56,1.72] | 9.12 [8.99,9.25] | 19.59 [18.62,20.55] | 15.98 [15.37,16.60] | 6.18 [5.53,6.83] | 1809 [1805,1813] |
| Medium | Paced | 14.26 [14.00,14.53] | 21.78 [21.50,22.06] | 1.68 [1.65,1.71] | 0.99 [0.99,0.99] | 1.02 [0.95,1.10] | 1811 [1808,1815] |
| Medium | Uncapped | 0.99 [0.93,1.05] | 8.47 [8.34,8.59] | 24.42 [22.99,25.85] | 14.21 [13.36,15.05] | 5.95 [4.45,7.45] | 1811 [1808,1814] |
| Cover collision | Paced | 14.27 [14.09,14.46] | 21.94 [21.72,22.16] | 1.68 [1.66,1.70] | 0.99 [0.98,0.99] | 0.96 [0.77,1.14] | 1809 [1805,1814] |
| Cover collision | Uncapped | 0.95 [0.91,0.99] | 8.62 [8.49,8.75] | 25.18 [24.14,26.22] | 14.96 [14.36,15.56] | 5.84 [5.41,6.27] | 1812 [1806,1818] |

Paired active wall-time ratios were 16.04 [15.21,16.88] for GoalOnly, 14.51 [13.64,15.38] for Medium and 14.98 [14.24,15.72] for cover collision. End-to-end time is dominated by the ~7.5 s UE startup in short uncapped runs, so these active ratios must not be used as end-to-end speedup. CPU% is Unreal-process CPU time divided by wall time and **32 logical processors**; it is not whole-machine utilization. Paced runs had 14–27 CPU samples; uncapped runs generally had just 1–2, making their CPU averages weak estimates. GPU was not measured (`-nullrhi`).

## Verification, limitations and reproduction

- UE 5.8 Development build PASS. UE Automation `DSim` 12/12 PASS (log `Saved/Logs/DSim_FixedClockAutomation.log`). Python regression 53/53 PASS, including fixed-clock CLI/accounting and step-alignment tests.
- Every fixed-clock Run reports `FixedStepMismatchCount=0`, exact accepted actions and `Complete=true`. Runtime `ChaosSubsteppingConfigured=false` in collision runs. This does **not** prove deterministic Chaos behavior or exact physics-substep counts.
- The same-mode control confirms baseline nondeterminism, but does not identify its source. Named BT timer/navigation trace scopes and a lower-level physics-contact trace are needed before attributing any residual difference specifically to wall pacing.
- Movement and hit-event differences block controlled RL training in uncapped mode on the integrated scene. Neither 2x/5x target equivalence nor multi-arena synchronization has been validated. Future shared-policy synchronization remains independent of the clock mode; per-arena `{episode_id, executed_transitions, simulation_seconds, policy_version}` can be published at barriers without changing this experiment.

Reproduce a paired run from PowerShell in the project root (use **new RunIds**):

```powershell
$base = @('Python/DSimBridge/cpp_smoke.py','--pair-limit','1','--all-pairs-rl','--benchmark-arenas','1','--difficulty','Medium','--difficulty-pairs','0','--scenario-seed','8100','--episodes','1000000','--time-scale','1','--reward-version','2','--stable-cover','--scripted-policy','Cycle','--fixed-actions','24','--seeded-training-rng','--parallel-seed-interleave','--exact-episode-limit','--fixed-simulation-fps','60','--trace-fixed-steps','--nav-audit','--timeout','180')
uv run --with-requirements Python/DSimBridge/requirements.txt python @base --run-id 6400 --fixed-clock-mode paced
uv run --with-requirements Python/DSimBridge/requirements.txt python @base --run-id 6401 --fixed-clock-mode uncapped
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/fixed_step_compare.py Saved/Experiments/Run_6400 Saved/Experiments/Run_6401
```

Use `fixed_step_study.py --pairs paced:uncapped,... --output <new-json>` to generate the five-pair statistical summary. Do not mix these diagnostic Runs with default RL training or historical benchmarks.

## Root-cause controls and final paired validation

Source inspection confirmed that `UBTService` schedules its next tick with `FMath::FRandRange(Interval - RandomDeviation, Interval + RandomDeviation)`, consuming the global RNG outside DSim's seeded streams. Runs 6316–6319 also diverged within the *same* clock mode. The opt-in `-DSimDeterministicBTService` instead schedules the configured interval without jitter. The two fixed clock paths represent 1/60 s with slightly different floating-point values; timer deadlines exactly on a step boundary then fell one tick apart. The opt-in `-DSimQuantizeFixedTimers` places BT, episode-gap, episode-timeout and drone-autopilot deadlines 0.0001 simulated seconds before that boundary. These controls do not change default behavior or configured timeouts.

Five new paired seeds per scenario used both controls, identical map, scripted policy and 24 accepted actions per Run. Machine-readable evidence is in `Saved/ReliabilityValidation/FixedStepEquivalence/{goal_only,medium,collision}_quantized.json`; raw Runs are 6359–6388 (IDs are not all consecutive within a scenario). All pairs report `Complete=true`, `ErrorCount=0` and zero fixed-delta mismatch. The comparison aligns episode-local steps and executed transitions.

| Scenario | Paired Runs | Seeds | First divergence | Maximum position difference | Action/outcome agreement |
|---|---|---|---|---|---|
| GoalOnly | 6359/6360, 6365/6366, 6367/6368, 6369/6370, 6371/6372 | 6100–6500 | None in all five pairs | Bot ≤0.001 cm; drone 0 | 24/24 actions and 6/6 episode outcomes in each pair |
| Medium | 6361/6362, 6373/6374, 6375/6376, 6377/6378, 6379/6380 | 7100–7500 | None in all five pairs | Bot/drone ≈0.002 cm or less | 24/24 actions and 2/2 outcomes in each pair |
| Cover collision | 6363/6364, 6381/6382, 6383/6384, 6385/6386, 6387/6388 | 8100–8500 | Episode 2, local step 423 in all five pairs | Bot 26.53–421.93 cm; drone up to 128.63 cm | 24/24 scripted actions and 2/2 terminal labels, but trajectories and hit callbacks differ |

At the first final cover-collision divergence the bot position and velocity still agree, but the paced BT reports `Move To` and the uncapped BT reports `Cover move failed`. Both are in StateTree `AttackRun`. This is a navigation/cover execution divergence, not an observed initial-position difference. The exact lower-level cause remains unverified. Hit callback counts, for example 742/724 in Runs 6363/6364, differ. Matching terminal labels cannot establish physical equivalence.

Final throughput values below are means with two-sided 95% Student-t intervals across five independent paired seeds. Active wall time excludes UE startup; end-to-end includes it. Every Run includes step tracing overhead. UE CPU is process CPU normalized by 32 logical processors; uncapped Runs have only 1–2 samples, so their CPU averages are weak estimates.

| Scenario | Paced active wall s | Uncapped active wall s | Paced / uncapped active ratio | Paced / uncapped actions per active s | Paced / uncapped simulated s per active s |
|---|---:|---:|---:|---:|---:|
| GoalOnly | 19.806 [19.793,19.820] | 1.284 [1.225,1.344] | 15.439 [14.751,16.126] | 1.212 / 18.707 | 0.989 / 15.265 |
| Medium | 14.181 [14.068,14.294] | 0.954 [0.924,0.984] | 14.875 [14.392,15.359] | 1.692 / 25.175 | 0.981 / 14.598 |
| Cover collision | 14.143 [14.117,14.169] | 1.058 [0.898,1.217] | 13.513 [11.730,15.296] | 1.697 / 22.931 | 0.984 / 13.297 |

End-to-end means were 27.550/8.963 s (GoalOnly), 21.943/8.814 s (Medium), and 21.796/8.768 s (cover collision), paced/uncapped. These short Runs are startup-dominated. The collision row is **throughput under non-equivalent trajectories**, not a validated acceleration claim. GoalOnly and Medium support equivalence only for the tested scripted paths, seeds, map, fixed clock and instrumentation. Chaos substep counts and a complete collision stream were not captured; `bSubstepping=false` is a runtime setting, not proof of physics identity. Retain the accelerated mode as diagnostic-only for general integrated RL until cover navigation divergence is resolved and tested on a broader action/episode budget.

Reproduce the final controls by adding `--deterministic-bt-service --quantize-fixed-timers` to both commands above (with new RunIds). No policy synchronization is implemented; future per-arena transition and episode barriers remain independent of clock pacing.

Final verification after these changes: UE 5.8 Development build PASS; `Automation RunTests DSim` 12/12 PASS (`Saved/Logs/DSim_FixedClockAutomation_Final.log`); Python unit suite 55/55 PASS; `git diff --check` PASS. These tests and paired Runs establish the stated limited result, not general Chaos or all-policy equivalence.

## Phase 6A.2: cover-navigation block-detection investigation

Detailed evidence is in [navigation_determinism_root_cause.md](navigation_determinism_root_cause.md). Opt-in `MoveTo`/path-following tracing in Runs 6390/6391 showed that the same valid partial cover path (request 18) ended `Blocked` at frame 580 paced versus 566 uncapped while the pawn was at the same location. UE 5.8 samples path-following movement with a strict `GameTime > LastSampleTime + 0.5 s` boundary. The fixed clocks' tiny world-time representation difference shifted a sample tick, then the BT failure branch. Opt-in `-DSimQuantizeNavBlockDetection` retains 10 cm/10 sample block detection and puts the nominal half-second sample 0.0001 simulated seconds inside the target tick. The default mode is untouched.

With this correction, five paired seeds each in GoalOnly (Runs 6400–6409), Medium (6410–6419) and cover collision (6420–6429) had **no first divergence** in aligned actor/AI step rows. Every pair matched 24/24 actions and all terminal labels. Maximum bot position differences were 0.001 cm in GoalOnly/Medium and 0.003 cm in cover collision; drone differences were at most 0.001 cm. Transition reward differences were at most 8×10⁻⁹. Raw summaries with per-seed deviations and 95% confidence intervals: `Saved/ReliabilityValidation/FixedStepEquivalence/{goal,medium,collision}_nav_quantized.json`. Active wall-time paced/uncapped ratios were 15.176 [14.627,15.724], 14.760 [14.172,15.349] and 14.872 [14.834,14.909], respectively. These are traced short-run ratios, not end-to-end speedups.

Same-mode controls with identical seed 6100/7100/8100 also had no first divergence: paced 6430/6431, 6434/6435, 6438/6439 and uncapped 6432/6433, 6436/6437, 6440/6441. All six pairs matched 24/24 actions and episode outcomes; same-mode collision callback counts matched exactly (595/595 and 607/607 Medium; 716/716 and 724/724 collision). **Cross-mode** hit counts still differ in some pairs, e.g. 716/724 and 805/875 in cover collision, despite nearly identical sampled actor positions. The callback stream is therefore not equivalent. It may reflect sub-tick collision scheduling, but that mechanism has not been isolated. This prevents a claim of full physics equivalence or general accelerated RL validity.

The 0.0001 s offset is not an integer-step scheduler. It did not accumulate a visible drift in the short traces above, but long simulated durations and other timestep values require separate checks. In particular, configured episode timeout semantics must be checked before using this opt-in mode for learning. **Decision:** scripted transition/trajectory equivalence is validated for these three short scenarios under the stated tolerances; collision-event equivalence and accelerated learner equivalence are not validated. No tabular training or PPO run is justified by these data alone.

Additional fixed-rate controls on GoalOnly used 24 accepted actions: Runs 6442/6443 at 30 Hz matched 510/510 world ticks, 24/24 actions, 5/5 outcomes and zero sampled-position deviation; Runs 6444/6445 at 120 Hz matched 2275/2275 ticks, 24/24 actions, 6/6 outcomes and maximum bot deviation 0.001 cm. A longer 60 Hz pair, Runs 6446/6447, matched 5070/5070 ticks, 100/100 actions, 25/25 outcomes and maximum bot deviation 0.001 cm over 84.5 simulated seconds. Their active wall times were 84.719 s paced and 4.760 s uncapped; this is one pair, not a population speedup estimate. These data check observed scheduler drift over this interval, **not** a single 65 s timeout or arbitrary long-duration stability. The 65 s episode-timeout boundary and other fixed rates/scenarios remain unverified for training use.

Final post-change verification: UE 5.8 Development build PASS; UE Automation `DSim` 12/12 PASS (`Saved/Logs/DSim_NavigationDeterminismAutomation.log`); Python unit tests 56/56 PASS (`Saved/Logs/DSim_NavigationDeterminismPythonTests.log`); `git diff --check` PASS. The source remains dirty on the reliability-validation branch; each Run manifest records its own source hashes and working-tree state. No generated trace was staged or committed.

Opt-in BT service tick logging in final Runs 6450/6451 counted 25 ticks of the active pair in each clock mode. Within uninterrupted episode work, all 19 observed inter-tick gaps were exactly 30 world frames (0.5 simulated seconds at 60 Hz) in both modes; larger 114/115-frame gaps span episode stops/resets. The two traces still agree 24/24 actions with no first trajectory or AI divergence. This checks the intended service cadence in the observed interval, not every BT task timer or all future episode lengths.

## Phase 6A.3: timeout, transitions and learner control

The [accelerated RL readiness report](accelerated_rl_readiness.md) contains the collision consumer audit, raw Run references and decision. The first-episode 65 s timeout initially fired one fixed step late (Runs 6452–6454); an opt-in first-deadline compensation yielded exactly 65.0000 simulated seconds in Runs 6455–6458 across two seeds and both clock modes. Each timed-out episode received one −0.2 reward and one terminal event. Runs 6455/6456 also verified reset and the next timeout. TimerManager's callback occurs before the manager's same-frame Tick, so the callback logs step count 3899 at the logical 3900-step boundary.

An independent contract pass over Runs 6400–6429 found 15/15 paced/uncapped pairs equal on executed action sequence/order, terminal flags, observations and rewards within 1e−5, and sampled positions within 0.01 cm. Hit-callback counts matched in only 6/15; the observed extras were bot Cover/Floor notifications without observed state effects. The separate semantic drone crash collision path remains unvalidated for accelerated learning.

The five-episode fresh GoalOnly tabular pilot 6460/6461 matched all 33 transitions and its final 17-state, 51-entry Q table exactly. Frozen paced evaluations 6462/6463 matched 5/5 goals and preserved the input Q-table hash. This supports a **conditional single-arena GoalOnly tabular** experiment, not Medium/PPO equivalence or convergence. Raw summaries remain in their Run folders; no historical data were modified.
