# Phase 6C.0.1: numerical Q and two-arena GoalOnly pilot

## Phase 6C.1 extension

The same numerical contract was applied to five four-arena GoalOnly paced/uncapped pairs, Runs 8010–8019. All five passed identical transition identities, canonical committed update order, Q tolerance 1e-8, greedy agreement and frozen holdout outcomes; all five exact final Q hashes differed. See [four-arena validation](four_arena_hybrid_validation.md) and raw `Saved/ReliabilityValidation/Hybrid/numerical_8010_8011.json` through `numerical_8018_8019.json`. This is a separate validation source revision; the original Phase 6C.0.1 evidence below is unchanged.

## Scope and provenance

Historical Runs 7826–7835 were recorded at source `b62b5bd`; longer one-arena Runs 7900/7901 and 7910/7911 at `47b21ab`; two-arena Runs 7950/7951 at `e8a9e3a`. Each Run manifest contains full Git SHA, clean status, source/binary and map SHA-256. The map hash is `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. The numerical analysis code was committed later and does not alter source runs. Raw audits: `Saved/ReliabilityValidation/Hybrid/numerical_<paced>_<uncapped>.json`; raw transitions, lifecycle, checkpoints, summaries and traces remain in their Run directories.

## Five original pairs

| Training seed | Paced / uncapped | Exact final Q hash | Maximum absolute Q difference | Greedy agreement | Numerical contract |
| ---: | --- | --- | ---: | ---: | --- |
| 6500 | 7826 / 7827 | equal | 0 | 6/6 | PASS |
| 6600 | 7828 / 7829 | unequal | 3.49246e-10 | 9/9 | PASS |
| 6700 | 7830 / 7831 | equal | 0 | 6/6 | PASS |
| 6800 | 7832 / 7833 | unequal | 1.55705e-9 | 20/20 | PASS |
| 6900 | 7834 / 7835 | unequal | 1.16415e-10 | 7/7 | PASS |

All five pairs have identical Q state/action key sets, executed/finalized/committed counts, update identity/order, policy-version history, zero unattributed reward, and identical GoalOnly outcomes. Exact checkpoint SHA-256 and the stored canonical Q hash remain in the audit; numerical PASS does not replace them. The 1e-8 absolute threshold is 6.4 times the largest original observed Q difference. Changed-action Q margins and greedy choices were checked on every visited state and states from separate Run 7810; the smallest positive reported greedy margin is 2.80e-5. A changed action within 2e-8 of a competing best action fails the policy check. Relative difference is also recorded, but is unstable near zero (maximum 1.24e-5 here).

The first printed reward difference in seeds 6500/6600/6700/6900 is update 2, episode 1 step 1, TowardGoal: 0.004334140 paced versus 0.004334139 uncapped. Seed 6800 first differs at update 4: -0.002490882 versus -0.002490881. The first Q checkpoint difference occurs at policy version 1 in every pair, including pairs whose final hash later converges. `DSimBotAgentComponent.cpp` computes Reward v2 goal progress from floating bot-to-goal distance; sub-millimetre trajectory deviations can change float rewards and Q updates. The transition CSV prints nine decimal places and does not isolate individual reward components. This explains the observed scale and ordering but cannot prove the precise floating operation responsible without a higher-precision component trace. There is no evidence of missing updates or policy-version mismatch.

## Longer one-arena tests and frozen holdout

Both pairs used episode-boundary synchronization every episode, fixed 60 Hz, GoalOnly, Reward/Observation v2, fresh Q, deterministic BT/timer/navigation controls, and eight episodes per mode.

| Seed | Runs | Updates each | Max Q difference | Greedy agreement | Frozen holdout | Active wall paced / uncapped (s) | End-to-end wall (s) |
| ---: | --- | ---: | ---: | ---: | --- | --- | --- |
| 7100 | 7900 / 7901 | 45 | 2.21189e-9 | 23/23 | 7920/7921: 3/3 goal each | 32.367 / 2.000 | 41.199 / 11.160 |
| 7200 | 7910 / 7911 | 135 | 1.28057e-9 | 46/46 | 7922/7923: 3/3 goal each | 77.393 / 4.285 | 86.227 / 13.135 |

Both pairs pass fixed-step transition and numerical contracts, have eight synchronizations, identical action sequences and outcomes, zero unattributed reward, and unequal exact final hashes. Frozen evaluations used the same three holdout seeds, did no Q updates, and preserved loaded Q hashes. These are short easy GoalOnly controls, not evidence of learning superiority or convergence. Active and end-to-end times are kept separate; startup dominates the short uncapped runs.

## Two-arena short correctness pilot

Runs 7950 paced and 7951 uncapped used seed base 7300, two physical GoalOnly arenas, two episodes per arena, fixed 60 Hz and one-episode synchronization. Both completed four episodes, 19 accepted/finalized/committed updates, two policy publications, zero unattributed reward and zero engine errors. Both reached the goal in all four episodes, with 657 aligned world steps and maximum bot-position difference 0.001 cm. They had identical final Q hash and 9/9 greedy agreement (observed plus designated holdout states). Active wall: 6.926 / 0.594 s; end-to-end: 16.169 / 9.154 s. These two observations are not a performance estimate.

Independent arena callbacks were interleaved differently between modes. The learner sorts each barrier batch by episode, step, pair. `shared_q_action_lifecycle.csv` confirms that the actual committed order was identical and canonical. The contract now compares per-pair keyed transitions for independent collectors and separately verifies committed order. It does not assert callback-order identity. Frozen single-arena holdout Runs 7952/7953 loaded the respective final checkpoints: 3/3 goals each, no Q updates, hashes unchanged. They executed 20 versus 19 actions; therefore identical terminal outcomes and greedy table choices are established, not identical holdout trajectories.

## DroneCrashed gate

Current-source natural Medium Run 7960 (seed 8100) ended BotKilledByDrone, with 10 Q updates and zero unattributed reward. An attempted CoverTest shared-Q probe was rejected by the existing Medium benchmark-profile guard before a Run was created. Historical Run 6840 ended DroneCrashed under a different source SHA and is not current-source evidence. A reproducible current-source natural DroneCrashed event and its exact-once attribution remain **UNVERIFIED**. No crash event or reward was fabricated. This blocks Medium hybrid training, but not the separately guarded GoalOnly compatibility pilot.

## Verification and decision

UE 5.8 build PASS (`Saved/Logs/HybridNumerical_Build.log`); DSim Automation 14/14 PASS (`Saved/Logs/HybridNumerical_Automation.log`); Python 71/71 PASS; strict shared-Q contracts PASS for 7950/7951; numerical and frozen-holdout contracts PASS. The two-arena flag is rejected outside exactly two GoalOnly arenas with fixed 60 Hz, fresh shared Q, one-episode barriers and deterministic controls. Four-arena and Medium hybrid modes remain disabled.

**Decision:** READY for a larger *four-arena GoalOnly correctness test only after a separate, narrowly gated implementation and review*. NOT READY for four-arena or Medium hybrid training, global hybrid enablement, or a claim of deterministic/bitwise Q identity. The DroneCrashed gate remains open.

Reproduce the two-arena control with fresh RunIds using `cpp_smoke.py` and flags: `--pair-limit 2 --benchmark-arenas 2 --all-pairs-rl --difficulty Medium --difficulty-pairs 0,1 --goal-only --time-scale 1 --reward-version 2 --observation-version 2 --stable-cover --seeded-training-rng --shared-q --sync-episodes 1 --hybrid-goalonly-two-arena-pilot --fixed-simulation-fps 60 --deterministic-bt-service --quantize-fixed-timers --quantize-nav-block-detection --trace-fixed-steps --episodes 2 --exact-episode-limit`, changing only `--fixed-clock-mode paced|uncapped`. Then run `hybrid_q_numerics.py` with the two Run paths, `--holdout-states-run Saved/Experiments/Run_7810`, and paired frozen evaluation paths.
