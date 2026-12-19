# Phase 6B.3: shared-Q and hybrid readiness

**Tactical Goal V2 pilot:** ordinary-clock navigation now reaches the opt-in 3000 cm goal, but an empty frozen shared-Q v1 table already reached 3/3 goals while the short trained table reached 1/3. The versioned scene is not qualified for learning comparisons; accelerated Medium and multi-arena Medium Hybrid remain **NOT READY**. See [pilot evidence](tactical_learning_pilot.md).

**Phase 7A.6 decision:** a single controlled Hornbeam route now passes exposure/cover/reacquisition under fixed60 paced and uncapped, with 40 aligned transitions and a natural but missed attack. The ordinary-clock diagnostic timed out at 65 simulated seconds. Multi-arena Medium natural terminal attribution and broader accelerated equivalence are still unverified; Medium Hybrid remains **NOT READY**. GoalOnly hybrid results are unaffected. See [final tactical training gate](final_tactical_training_gate.md).

**Phase 7A.5 decision:** ordinary and physical-mode StateTree startup now pass without initialization errors. Run_8279 verified two-arena ordinary-clock shared-Q GoalReached accounting, 120 exact updates and no unattributed reward; other two-arena natural terminal types remain unobserved. Medium Hybrid remains **NOT READY**. GoalOnly findings remain valid. See [Medium readiness](medium_environment_readiness.md).

**Latest gate (Phase 7A.4):** opt-in physical-mode automation starts only manager-configured drones and has no StateTree initialization errors; default no-flag map automation still does. Three natural `GoalReached` resets and autonomous movement/attack attempts were observed in Run_8255, but autonomous tree collision, cover-protected attack and crash/death resets remain unverified. **Medium Hybrid NOT READY.** See [autonomous validation](autonomous_drone_validation.md).

Runs 8260–8262 now provide a controlled real-tree approach: uncorrected planner `no_route`, opt-in near-candidate detour, and a matched paced/uncapped 20-action trajectory. Current-source Runs 8265/8266 verified reset after controlled natural `DroneCrashed` and `BotKilledByDrone` events. A successful detour and controlled resets do not close autonomous protected-bot attack or multi-arena terminal gates. **Medium Hybrid remains NOT READY.**

## Phase 7A.2 physical-mode update

Run_8246 passed the current-source real-hit shared-Q contract: 10 accepted/finalized/committed transitions, zero unattributed reward, one `DroneCrashed`, no StateTree errors. Paced/uncapped wall and cover collision pairs matched under controlled one-arena scripted probes; the opt-in observation now reflects physical `ECC_Visibility` cover blocking. The physical collision envelope and autonomous Medium navigation have not been validated, and no multi-arena physical Hybrid experiment was run. **Medium Hybrid remains NOT READY**; prior GoalOnly readiness is unchanged. See [collision validation](drone_collision_validation.md).

The later Hornbeam audit found that the sampled low trunk did not block Visibility or WorldStatic traces while the canopy did. This independently blocks any Medium Hybrid readiness claim until the collision asset is reviewed and a versioned scenario is validated.

## Phase 7A.1 collision gate

Final-source Run_8218 exercised an actual swept drone/environment hit, one natural `DroneCrashed`, 10 committed Q updates and zero unattributed reward under the opt-in physical mode; the independent shared-Q contract passed. This closes only the narrow wall-contact attribution check. The legacy BP root overlaps WorldStatic, and complete Medium attack, cover, floor and navigation checks remain incomplete. Fixed-step wall probes 8216/8217 contained inactive-drone StateTree errors. **Medium hybrid remains NOT READY**; GoalOnly findings are unchanged. See [collision validation](drone_collision_validation.md).

## Phase 6C.2 decision (latest)

Repeated fixed-step GoalOnly scripted controls at 1/2/4 arenas (five independent post-warm-up seeds each, 120 accepted actions per Run) measured higher useful throughput, with mean paired active-wall ratios 1.799 and 3.330 for two and four arenas. Arena-tick and terminal workloads differed; this is not pure computational speedup or saturation. Shared-Q paced/uncapped technical contracts passed at 1/2/4 arenas, but equal total episode budgets produced 63/45/49 transitions, preventing a learning-efficiency comparison. A `sync-episodes=2` deadlock was reproduced in Run 8130 and fixed; Run 8131 verified the final partial barrier. An exploratory nonaccelerated Medium pilot and frozen holdout produced 0 successes and no natural DroneCrashed; the current Q state omits drone features. **GoalOnly hybrid remains technically validated. Medium hybrid, accelerated PPO and a claim of improved RL learning remain NOT READY.** See [scaling analysis](hybrid_scaling_analysis.md).

## Phase 6C.1 decision (latest)

A four-arena GoalOnly fixed-step/episode-barrier mode is now narrowly gated and passed a 4×1 correctness pair plus five paired 4×3 training seeds. All paired transition and canonical Q-update contracts, numerical Q tolerance and frozen holdout checks passed; exact Q hashes differed in the five longer pairs. Mean active paced/uncapped ratio was 16.77, but this is clock pacing, not a 1/2/4 parallel scaling result. A separate scripted 120-action 1/2/4 control changed terminal distributions and world-step work; it does not establish computational speedup. Current-source natural DroneCrashed attribution is still unverified, so Medium hybrid and PPO remain **NOT READY**. Four-arena GoalOnly is ready only for further controlled correctness research, not a learning-quality claim. Full raw evidence: [four-arena validation](four_arena_hybrid_validation.md).

## Phase 6C.0.1 decision (latest)

The numerical Q audit passed five original one-arena pairs and two longer one-arena pairs at a measured 1e-8 absolute tolerance, with identical greedy choices and frozen GoalOnly holdout outcomes. A new, narrowly gated two-arena GoalOnly pilot (Runs 7950/7951) passed 19/19 committed updates, canonical update ordering, policy-version matching, zero unattributed reward, numerical Q agreement and frozen holdout (7952/7953). Callback interleaving and holdout action counts differed, so neither bitwise physics nor identical evaluation trajectories is claimed. Four-arena and Medium hybrid training remain disabled. A current-source natural DroneCrashed reward-attribution runtime case is still missing (Run 7960 ended BotKilledByDrone); Medium remains **NOT READY**. Short four-arena GoalOnly correctness probing requires a separate gated implementation and validation. Full evidence: [numerical validation](hybrid_numerical_validation.md). Older decisions below describe earlier source states.

## Phase 6C.0 update

The narrowly gated one-arena GoalOnly fixed-60-Hz shared-Q episode-barrier pilot now runs in paced and uncapped modes. On five clean-source paired seeds, 5/5 matched the Phase 6A trajectory/transition tolerances, exact accepted/finalized/committed counts, outcomes and policy-version histories. Only 2/5 final Q hashes matched exactly; small reward differences (at most 8e-9) propagated to Q differences (at most 1.56e-9). Five separate current-source Medium attempts did not reproduce `DroneCrashed`. **Phase 6C.1 multi-arena hybrid training remains NOT READY.** Full configurations, statistics, raw paths and reproduction commands: [Phase 6C.0 pilot](hybrid_compatibility_pilot.md). The earlier Phase 6B.3/6B.4 decisions below remain historical context.

## Phase 6B.4 update: synchronization semantics

At a transition barrier, `BTService_SelectPPOAction` calls `CompleteTransition()` at its decision-service tick, then attempts the next action. When that request is rejected, it cancels MoveTo and zeroes CharacterMovement velocity. The current action therefore lasts from acceptance to that BT decision tick, unless a natural terminal event ends it earlier. Policy synchronization does not create a transition, but waiting at a mid-episode barrier changes movement. This mode remains explicitly **behavior-changing**.

The existing episode-barrier mode is the safe alternative: collectors keep making decisions with their current policy throughout an episode, and only finalized transitions are committed at the completed-episode barrier. A Phase 6B.4 fix defers scheduling each collector's next episode until the updated policy is published. This prevents a waiting collector's next timeout, actors and BT from advancing before release. Frozen evaluation retains ordinary episode scheduling because it has no learning barrier. The new core automation assertion verifies that eight finalized transitions do not block an active episode, then one completed episode blocks and commits exactly eight updates. No per-arena world suspension was added.

Before the scheduler fix, GoalOnly Run 7301 had six episodes, 42 updates, three episode barriers and ten repeated `[SharedQBoundary]` stops while a new episode waited. After the fix, Run 7302 had six episodes, 65 updates, three barriers, zero boundary stops and zero unattributed reward. Both passed the strict contract. Their different action counts prohibit a throughput comparison. A first frozen evaluation, Run 7500, exposed an evaluation-only scheduler regression and was stopped after one completed episode; it remains an incomplete diagnostic. The corrected Run 7503 completed 3/3 Medium holdout episodes with zero Q updates and unchanged initial/final table hash.

### Fixed-action control, three or more complete barriers

Runs 7401/7402/7404/7408 used two physical GoalOnly arenas, seed base 8100, a constant TowardGoal action choice, 48 accepted/finalized/committed transitions, Reward/Observation v2, TimeScale 1 and 60 FPS pacing. Q updates still occurred but could not affect action choice. All four passed `shared_q_contract.py`, with zero unattributed reward. These Runs were made while source changes were uncommitted; their manifests retain dirty-state provenance.

| Run | Transition interval | Complete barriers | Mean action duration (sim s) | Sum normalized goal-X decrease | Completed episodes | GoalReached | Wall s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 7401 | 1 | 24 | 0.4990 | 0.8929 | 10 | 10 | 25.501 |
| 7402 | 2 | 12 | 0.4479 | 0.9288 | 10 | 10 | 21.167 |
| 7404 | 4 | 6 | 0.5208 | 1.0373 | 12 | 12 | 22.850 |
| 7408 | 8 | 3 | 0.5090 | 1.0486 | 12 | 12 | 20.914 |

Equal accepted-action budgets did not produce equal completed episodes or trajectories. This isolates an environment-boundary effect from policy learning, but independent repeated trials would be needed to estimate its distribution. The wall times are not a pure computational speedup comparison. `shared_q_action_lifecycle.csv`, `shared_q_transitions.csv`, `shared_q_barriers.csv` and per-arena summaries are the raw evidence.

Medium frozen baseline Run 7503 (empty Q, holdout seed base 9900) and Run 7505 (24-transition two-arena training Run 7504, same holdout) each had 0/3 GoalReached and 3/3 BotKilledByDrone. Training Run 7504 had 24 accepted/finalized/committed updates and zero lost reward. This tiny single-seed check demonstrates **no measured learning improvement**. Additional seed/arena probes, if completed, must be interpreted separately; three holdout episodes do not support a superiority claim.

### Small Medium learning control

All six training Runs below used episode-boundary synchronization every completed episode, 24 accepted transitions total, active-drone Medium, initial empty Q and seed bases 8100 or 9100. Each passed the independent contract with 24 Q updates, zero unattributed reward and zero StateTree errors. Frozen evaluations used the same single physical arena, seed sequence 9900/17819/25738, no exploration, no Q updates and unchanged Q hashes. Untrained Run 7503 used the same holdout sequence. Rewards are means across three *evaluation* episodes; these are not independent training replications.

| Training Run / seed / arenas | Frozen eval Run | GoalReached | BotKilled | Mean reward | Mean duration (sim s) | Eval actions Goal/Cover/Random |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Untrained | 7503 | 0/3 | 3/3 | -0.8528 | 15.415 | 91/0/0 |
| 7601 / 8100 / 1 | 7701 | 0/3 | 3/3 | -0.8970 | 11.582 | 64/1/1 |
| 7504 / 8100 / 2 | 7505 | 0/3 | 3/3 | -0.9039 | 11.381 | 65/1/1 |
| 7604 / 8100 / 4 | 7704 | 0/3 | 3/3 | -0.8624 | 14.498 | 84/0/0 |
| 7611 / 9100 / 1 | 7711 | 0/3 | 3/3 | -0.9379 | 10.104 | 55/3/1 |
| 7612 / 9100 / 2 | 7712 | 0/3 | 3/3 | -0.9768 | 6.997 | 34/5/0 |
| 7614 / 9100 / 4 | 7714 | 1/3 | 2/3 | -0.2343 | 13.113 | 74/2/0 |

Run 7604 saw one training GoalReached but its frozen holdout was 0/3. The one 7714 success is not evidence that four arenas improve sample efficiency. The different action counts and episode counts per training Run also prevent an equal-episode throughput conclusion. Training wall times and CPU/RAM remain in each `run_summary.json`; no parallel CPU-speedup claim is made. All listed completed Run contracts passed. The unfinished Run 7500 is excluded.

GoalReached is observed in current scripted controls and BotKilledByDrone in Medium. Timeout remains supported by earlier Run 6912, while a post-fix DroneCrashed runtime case is still missing. StoppedManually is an administrative abort and ExternalPolicyError is a policy failure; neither is a natural success or a synthetic learning transition. The fixed-step plus shared-Q CLI rejection remains in force. Thus Phase 6C remains **NOT READY** pending terminal coverage, meaningful independent Medium holdout evidence and one-arena combined-clock validation.

## Source and verification

Baseline HEAD: `094b447e9120d895b62da28692c21ed0a76463ec` on `experiment/reliability-validation`. The new transition CSV columns were built from a dirty working tree; each Run manifest records that state. Map and historical Runs were untouched. UE 5.8 build: `Saved/Logs/Phase6B3_Build.log` (PASS). Automation: `Saved/Logs/Phase6B3_Automation.log` (14 DSim PASS, 0 FAIL). Python: 62/62 PASS. New raw Runs: `Saved/Experiments/Run_7100`, `Run_7102`, `Run_7104`, `Run_7108`, `Run_7201`, `Run_7202`, `Run_7204`.

## Action-boundary behavior

Two physical GoalOnly arenas, seed base 8100, Reward/Observation v2, TimeScale 1, 60 FPS cap, exact eight accepted actions per Run. Each Run had eight finalized and committed transitions, no unattributed reward, two GoalReached episodes and no StateTree errors. `shared_q_transitions.csv` now contains start/next relative goal X/Y from the actual observations. Durations below are simulation seconds from ActionAccepted to Finalized. The summed X offset decrease is a trajectory diagnostic, not a success or learning score.

| Run | Interval | Barriers | Mean action duration | Sum goal-X decrease | Reward sum | Wall seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 7100 | 1 | 4 | 0.7083 | 0.12629 | 2.025 | 5.17 |
| 7102 | 2 | 2 | 0.6604 | 0.16428 | 2.033 | 4.21 |
| 7104 | 4 | 1 | 0.6271 | 0.15687 | 2.031 | 3.32 |
| 7108 | 8 | 1 partial | 0.6146 | 0.16196 | 2.032 | 3.30 |

The requested interval 8 exceeds the four-action per-collector quota, so it only tests a final partial barrier. These Runs demonstrate that barrier spacing changes motion/reward trajectories; they do not isolate a causal wall-time speedup. At a rejected barrier decision, the opt-in BT service stops MoveTo and zeroes residual velocity. A final administrative action quota intentionally leaves the current action pending for a natural terminal. Thus no new action uses a stale policy after a completed barrier, but **the barrier changes the action-effect interval and therefore the learning dynamics**. No full per-arena suspension was added.

## Active-drone Medium correctness probes

Runs 7201/7202/7204 used 1/2/4 arenas, respectively, with active drones, seed base 8100, interval one, exact eight accepted actions total. They completed 1/2/4 episodes, eight finalized transitions and eight Q updates each, zero unattributed reward, zero `LogStateTree: Error`, and passed the independent shared-Q contract. Run 7201 ended in `BotKilledByDrone` with its terminal reward in the last transition. The small probes do not establish attack effectiveness, navigation quality or learning quality. See per-arena episode CSV and UE logs `Saved/Logs/DSim_Cpp_720*.log`.

## Terminal coverage and learning control

GoalReached and BotKilledByDrone have current runtime evidence. Timeout has earlier Phase 6B.2 runtime evidence in Run 6912. DroneCrashed was observed in pre-final-source Run 6840, so post-fix current-source crash attribution remains unverified. StoppedManually is exercised by action-quota stops but is an administrative abort, never natural success. ExternalPolicyError has no shared-Q runtime trigger in these probes. Exact-once claims are limited to events observed and the contract tests; the requested six-event runtime matrix is **incomplete**.

GoalOnly untrained frozen evaluation in Phase 6B.2 was already a success ceiling. Medium probes here do not include frozen holdout evaluation or independent training seeds. A meaningful learning-control comparison for 1/2/4 arenas is **not established**. No superiority or sample-efficiency claim is supported.

## Phase 6C decision

**NOT READY for hybrid accelerated shared-Q training.** `cpp_smoke.py` currently rejects `--shared-q` with fixed simulation FPS or TimeScale other than 1. This is a deliberate compatibility gate, not evidence of hybrid equivalence. Prior single-arena fixed-step validation does not cover shared-Q barriers, multi-arena clocks, Medium drone dynamics or all terminal modes. Next gates: runtime crash/error attribution, independent Medium frozen baseline and seed-level pilots, then opt-in one-arena fixed-clock/shared-Q contract tests before any multi-arena hybrid experiment.

Additional current-source ordinary Medium Run 8035 completed 8/8 episodes and 98/98 Q updates with no unattributed reward or engine errors, but all eight outcomes were BotKilledByDrone and none DroneCrashed. The crash gate remains open; this is not a Medium hybrid run.
# Phase 7A.3 correction

The previous low-trunk failure was caused by an implicit complex ray; explicit simple runtime queries hit the trunk box. Current-source Run_8250 produced a natural real-tree `DroneCrashed` and Run_8252 blocked an attack across that trunk. No map/mesh change was needed. These probes do not close autonomous Medium flight, physical hull or multi-arena equivalence. **Medium Hybrid remains NOT READY.** See [root cause](hornbeam_collision_root_cause.md).
