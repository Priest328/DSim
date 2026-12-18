# Phase 6B.3: shared-Q and hybrid readiness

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
