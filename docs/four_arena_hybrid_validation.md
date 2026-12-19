# Phase 6C.1 — four-arena accelerated shared Q validation

## Phase 6C.2 follow-up

Five post-warm-up scripted 120-action repetitions per 1/2/4 arenas, per-arena tick instrumentation, full shared-Q barrier-phase timings, a partial-barrier scheduling fix and an exploratory **nonaccelerated** Medium frozen-policy control are documented in [hybrid_scaling_analysis.md](hybrid_scaling_analysis.md). The earlier single 1/2/4 control below remains descriptive; new evidence supports higher GoalOnly action throughput but still does not establish equal physics work, saturation or better learning.

## Configuration and provenance

Branch `experiment/reliability-validation`. The shared-Q training Runs 8000/8001 and 8010–8019 used clean source SHA `6577691f56f6e0eabb9e265d94f6c8e8b3d5d89c`; map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. Four configured, physically distinct map pairs passed the existing geometry/reference/path audit; each had 46 covers. The runtime flag `--hybrid-goalonly-four-arena-pilot` requires exactly four arenas, GoalOnly, Reward/Observation v2, stable-cover, fresh shared Q, seeded RNG, fixed 60 Hz, deterministic BT/timer/navigation controls, and a one-episode barrier. Medium/PPO accelerated training remain rejected.

Raw per-run CSV/JSON, manifests and source snapshots are in `Saved/Experiments/Run_<id>/`; numerical comparisons are in `Saved/ReliabilityValidation/Hybrid/numerical_<paced>_<uncapped>.json`. Generated tables and plots are in `Saved/ReliabilityValidation/Hybrid/FourArena/`. All old runs are untouched.

## Short correctness gate

Runs 8000 paced / 8001 uncapped, seed 7400, completed one episode in each of four arenas: 4/4 episodes, 50 accepted/finalized/committed transitions, policy version 1, zero unattributed reward and zero engine errors in each mode. `shared_q_contract.py` passed both. The numerical audit passed: same state/action keys, transition identities, canonical committed update order, action/observation/terminal contract, 30/30 greedy agreement on visited and designated states. Exact final Q hashes differed; the numerical test did not replace them. The 1e-8 tolerance passed. Callback interleaving may differ between independent collectors; committed order is sorted by episode, step, pair.

## Five independent paired seeds

Each pair trained three episodes per arena (12 total) with an episode-boundary policy publication after each round. The paired modes used identical seeds, source, map, configuration and number of world steps. Frozen holdout evaluation loaded each final policy on one reference arena, used seeds 9900/17819/25738, made no Q updates and preserved its hash.

| Seed | Paced / uncapped | Actions and Q updates each | World steps each | Max abs Q difference | Greedy agreement | Frozen goals each |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 7500 | 8010 / 8011 | 99 | 1342 | 1.164e-9 | 52/52 | 3/3 (8020/8021) |
| 7600 | 8012 / 8013 | 83 | 1230 | 3.725e-9 | 40/40 | 3/3 (8022/8023) |
| 7700 | 8014 / 8015 | 69 | 976 | 6.985e-10 | 25/25 | 3/3 (8024/8025) |
| 7800 | 8016 / 8017 | 84 | 1476 | 9.604e-10 | 38/38 | 3/3 (8026/8027) |
| 7900 | 8018 / 8019 | 138 | 1927 | 1.164e-9 | 62/62 | 3/3 (8028/8029) |

All 10 training Runs passed independent shared-Q contracts: all arenas participated, per-arena counts matched committed updates, policy version reached 3, no lost attributable reward, and checkpoint hashes verified. All five numerical audits passed exact key/update identity and canonical committed order; none had identical exact final Q hashes. Largest Q difference, 3.725e-9, is below the pre-established 1e-8 threshold; all checked greedy actions agree. Holdout success is at the GoalOnly ceiling and does not establish improved learning quality or sample efficiency.

| Seed | Active wall paced / uncapped (s) | End-to-end wall paced / uncapped (s) | Accepted actions / active s paced / uncapped |
| ---: | ---: | ---: | ---: |
| 7500 | 22.675 / 1.541 | 32.193 / 10.150 | 4.366 / 64.254 |
| 7600 | 20.776 / 1.240 | 29.183 / 9.162 | 3.995 / 66.934 |
| 7700 | 16.497 / 1.058 | 25.178 / 9.158 | 4.183 / 65.213 |
| 7800 | 24.833 / 1.380 | 33.152 / 9.131 | 3.383 / 60.888 |
| 7900 | 32.347 / 1.722 | 40.194 / 10.168 | 4.266 / 80.160 |

Mean paired paced/uncapped **active-wall ratio** 16.77 (sample SD 1.67, t 95% CI [14.69, 18.85]); end-to-end ratio 3.34 (SD 0.46, CI [2.76, 3.91]). Mean accepted actions/active second: 4.04 paced, 67.49 uncapped. Mean process CPU, normalized across 32 logical processors: 0.95% paced, 6.40% uncapped. Mean peak UE RAM: 1812.1 / 1811.5 MB. Uncapped runs are only about 1–2 active seconds, so their 1 Hz CPU samples are coarse. `BarrierWallSeconds` in the summary measures the core barrier only; per-collector waiting and checkpoint-inclusive barrier data are in `shared_q_barriers.csv`. These are fixed-clock pacing effects under matched *paired* work, not parallel scaling or convergence claims.

## Initial 1/2/4 simulation-throughput control

The separate clean-source SHA `60af481a289b4fa0c275cae961b94a535bed56a5` added a narrow fixed-action scripted GoalOnly allowance. A first attempt, Run 8031, was rejected by the former C++ GoalOnly guard and is retained as a failed diagnostic. Completed Runs 8032/8033/8034 use a fixed `TowardGoal` policy, uncapped fixed 60 Hz, seed base 8200, one UE process per run and **exactly 120 executed actions total**. They are a simulation-throughput control, not shared-Q learning.

| Arenas | Run | Completed episodes | Goals | World steps | Active wall (s) | End-to-end wall (s) | Actions/active s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 8032 | 29 | 29 | 5910 | 5.200 | 13.899 | 23.08 |
| 2 | 8033 | 29 | 28 | 2953 | 2.710 | 10.890 | 44.28 |
| 4 | 8034 | 29 | 26 | 1533 | 1.459 | 9.420 | 82.23 |

The world advances all active arenas together; world-step counts are therefore expected to fall as arena count rises. However total arena-step work (approximately N × world steps), per-arena seeds and terminal outcomes are not identical (29/28/26 goals). The active-wall ratios of 1.92 for two and 3.56 for four are descriptive for these single runs only. They are **not** confidence-bounded computational speedups or evidence of improved shared-Q learning. The 1/2/4 shared-Q training Runs likewise have different accepted-transition budgets because the safe episode-boundary barrier does not stop at an exact cross-arena transition quota. A valid equal-transition shared-Q scaling and sample-efficiency comparison remains open; no quota was forced mid-episode merely to produce a ratio.

## Medium terminal gate and decision

Current-source Run 7960 ended BotKilledByDrone, not DroneCrashed. The historical crash Run 6840 used another source revision. No current-source natural DroneCrashed reward-attribution result exists; the event was neither injected nor synthesized. Medium hybrid and accelerated PPO remain disabled.

**Decision:** four-arena GoalOnly *technical correctness* passed for the tested short workloads. Repeated paired fixed-clock performance is measured; frozen GoalOnly policies retain the easy success ceiling. Computational saturation, shared-Q scaling benefit, better learning, and Medium hybrid readiness are **not established**. Further equal-work repeated 1/2/4 shared-Q designs must preserve natural episode and terminal attribution semantics.

Reproduce the training pairs with fresh RunIds using `cpp_smoke.py --pair-limit 4 --benchmark-arenas 4 --all-pairs-rl --difficulty Medium --difficulty-pairs 0,1,2,3 --goal-only --time-scale 1 --reward-version 2 --observation-version 2 --stable-cover --seeded-training-rng --shared-q --sync-episodes 1 --hybrid-goalonly-four-arena-pilot --fixed-simulation-fps 60 --deterministic-bt-service --quantize-fixed-timers --quantize-nav-block-detection --trace-fixed-steps --episodes 3 --exact-episode-limit --scenario-seed <seed> --fixed-clock-mode paced|uncapped`. Run `hybrid_q_numerics.py` with the paired Run paths, `--holdout-states-run Saved/Experiments/Run_7810`, and their frozen evaluation paths; run `hybrid_four_arena_report.py` to regenerate the tables and plots from the recorded Runs.

### Additional current-source Medium control

Run 8035 (clean SHA `96eb52974a16c5f35210faa2fedf887ebbc35f97`) used the ordinary, non-hybrid shared-Q clock: four Medium arenas, two episodes each, seed base 8300. It completed 8/8 episodes with 98 executed actions and 98 Q updates, zero unattributed reward, zero engine/StateTree errors, and passed `shared_q_contract.py`. All eight natural outcomes were BotKilledByDrone; DroneCrashed remained 0. This narrows the observed outcome distribution but does not close the DroneCrashed attribution gate or authorize Medium hybrid.
