# Zero GoalReached in the four-tabular Tactical Medium V2 pilot

## Decision

**Confirmed root cause:** the four-tabular pilot and its scripted/empty controls omitted `-DSimTacticalBotSpeedCmS=-1`. In the opt-in cover-attack setup the C++ default is **200 cm/s**; `-1` retains the Blueprint movement speed of **800 cm/s**. The old Shared-Q, PPO and Hybrid Medium Runs explicitly used `-1`. The pilot therefore tested a four-times-slower bot against the same drone. Its 0/120 training and 0/60 frozen GoalReached results are valid for that *different* physical regime, but they are not a matched comparison with the earlier results.

This is directly observed in manifests and `[TacticalBotSpeed]` UE logs and confirmed by a same-source, same-seed controlled intervention. No map, scenario JSON, reward or attack code was changed. A new comparative pilot can now be **designed**, but a longer learning-quality study is not yet approved.

## Provenance and discrepancy

| Group | Runs | Git/source | Effective bot speed | Evaluation GoalReached |
|---|---|---|---:|---:|
| Single-arena Shared-Q v1 | training 10101; frozen 10200–10204 | `f1dc3bd1` | 800 cm/s | 5/5 |
| Single-arena Shared-Q v2 | training 10102; frozen 10205–10209 | `f1dc3bd1` | 800 cm/s | 2/5; three Timeout |
| PPO | training 10103; frozen 10210–10214 | `f91228f2` | 800 cm/s | 5/5 |
| Four-arena Hybrid v1 | training 10104; frozen 10215–10219 | `f91228f2` | 800 cm/s | 3/5 |
| Four-arena Hybrid v2 | training 10105; frozen 10220–10224 | `f91228f2` | 800 cm/s | 4/5 |
| Four-tabular pilot | training 10400–10411; frozen 10500–10559 | `b03d568` for 10400/10500, `a2ce1a3` thereafter | 200 cm/s | 0/60 |
| Four-tabular empty/scripted controls | 10600–10629 | `491a5a5` | 200 cm/s | 0/30 |

The first five training configurations above have 300 natural episodes and different algorithms/experience budgets; their *quality* is not a controlled comparison with ten-episode tabular models. Their frozen evaluation outcomes establish the observed discrepancy. PPO uses a separate Gym bridge and artifact format (`evaluation.json` for Runs 10210–10214); its five frozen evaluations have unchanged PPO checkpoint hashes and zero optimizer updates.

**Excluded by raw provenance:** `L_TestMap.umap` is SHA-256 `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772` throughout these groups; the tactical JSON Git blob is `c4e7ef5d67c45cbb255bfb2078517abdbb0dc78f` across the old and new revisions (current SHA-256 `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`). UE 5.8, fixed 60 Hz paced, Pair 0, AttackDive V2, goal distance 3000 cm and lateral offset 600 cm match. UE logs for Runs 10200, 10505 and 10700–10702 show the same tree (`BP_Cover_C_0`), bot spawn `(-431.168, 6233.596, 71.650)`, drone spawn `(-731.168, 6233.596, 249.577)`, and goal `(2968.832, 6233.596, -10.000)`. Initial line of sight is exposed. Source revision, policy backend, learned model and training budget differ, but the same-source intervention below isolates the speed difference for the first action and its physical outcome.

The source of the speed difference is [DSimSimulationManager.cpp](../Source/DSim/AI/Training/DSimSimulationManager.cpp): the cover-attack branch initializes `RequestedSpeed=200.f` and changes `MaxWalkSpeed` when the command-line value is nonnegative. The earlier Shared-Q profile explicitly requires `-1`; the new tabular CLI guard did not require a bot-speed value. The [pilot runner](../Python/DSimBridge/four_tabular_tactical_pilot.py) and [control runner](../Python/DSimBridge/four_tabular_controls.py) consequently omitted it. This is a **protocol mismatch**, not evidence that the TD/SARSA/Double/return equations are defective.

## Same-source controlled execution

New diagnostic Runs use Git `51f3c630`, Pair 0, EpisodeSeed 9720, initialized empty state-version-1 Q policies, epsilon zero and fixed 60 Hz paced. The Shared-Q initial checkpoint is from Run 10101; the TD initial checkpoint is from Run 10401. Both have zero Q entries and zero evaluation updates.

| Run | Backend | Speed | First action | Natural result | Actions | Duration |
|---:|---|---:|---|---|---:|---:|
| 10700 | Shared-Q empty | 800 | TowardGoal=1 | GoalReached | 13 | 6.6667 s |
| 10701 | Tactical TD empty | 800 | TowardGoal=1 | GoalReached | 13 | 6.6667 s |
| 10702 | Tactical TD empty | 200 | TowardGoal=1 | BotKilledByDrone, source AttackDiveV2 | 5 | 2.9833 s |

**Directly observed:** Runs 10700/10701 have byte-identical `step_trace.csv`, `transition_trace.csv` and `event_trace.csv`, including all movement, actions, observations, rewards and the goal terminal. Runs 10702 and original 200 cm/s TD frozen Run 10505 also have byte-identical copies of all three traces. These comparisons exclude a Shared-Q versus TD action-execution or reward-routing difference in this controlled empty-policy case. They do not prove every possible TowardCover or RandomMove state is equivalent.

**First physical divergence:** with the same TowardGoal action and initial transforms, bot X first differs at world step **39**: −416.349 cm at 800 cm/s versus −416.469 cm at 200 cm/s. At step 60 it is −286.941 versus −361.360 cm; at step 90, −69.785 versus −309.796 cm. The drone position still matches through step 90. Both receive reachable local goal targets and two-point paths; a missing NavMesh path, wrong goal or initial Pair binding did not cause this first divergence. The 200 cm/s bot is killed by a real AttackDiveV2 event at step 178. The 800 cm/s bot reaches the goal at step 398. Under this intervention, the speed regime is sufficient to explain the terminal change. [Machine-checkable evidence](data/four_tabular_speed_diagnostic.json) is generated by [the read-only checker](../Python/DSimBridge/diagnose_four_tabular_zero_success.py).

## Ranked hypotheses

| Rank | Hypothesis | Finding |
|---:|---|---|
| 1 | Bot-speed profile mismatch | **Confirmed** by CLI, C++ default, effective speed logs, and same-source speed intervention. |
| 2 | Shared-Q and tactical TD execute identical action IDs differently | **Excluded for the empty-Q TowardGoal control**: 10700/10701 physical and transition traces are byte-identical. Other actions remain untested. |
| 3 | Map/spawn/goal/clock or AttackDive parameters differ | **Excluded for the inspected Pair 0 profiles** by map/config hashes, CLI flags, start transforms and step timing. |
| 4 | Five EpisodeSeed values create independent environmental trajectories | **False in the fixed scripted control**: Runs 10620–10624 have identical step-trace SHA-256 despite distinct recorded seeds. |
| 5 | Navigation failure, action cancellation or incorrect reward/terminal causes zero success | **Not supported as the first cause**: valid local paths, successful goal at 800 cm/s, exact terminal attribution and no unexpected errors. A broader all-action audit remains untested. |
| 6 | Learned policy or representation alone caused all failures | **Not identifiable from the pilot**: even fixed TowardGoal and empty Q failed at 200 cm/s. |

## Seed, reward and terminal interpretation

EpisodeSeed is recorded and propagated by `DSimSimulationManager` to its scenario stream, the drone stream, and seeded learner exploration. The fixed tactical route does not randomize the bot/goal transforms; `ScenarioJitter` is zero in these Runs. The drone stream is consumed by the StateTree `RandomizedAttack` task when selected, and bot movement randomness is consumed by RandomMove. In the fixed TowardGoal controls (10620–10624), no behavior-changing random draw occurred before death: all five `step_trace.csv` files have the same SHA-256. Thus the identical outcomes are **observed deterministic behavior under these controls**, not evidence that seed propagation is broken everywhere. Whether later attack states use the drone RNG in a longer surviving episode is untested here.

The +0.4 terminal reward for `DroneCrashed` is defined in `FDSimSynchronizedQCore::TerminalReward` and is a valid Reward-v2 event separate from `GoalReached` (+1) and bot death (−1). Several frozen learned models at 200 cm/s ended in a natural crash and returned about +0.404 without reaching the goal. The terminal classification is correct; a positive return here does **not** show useful goal-directed learning. The observed association does not establish that Q policies intentionally sought crashes. No reward value was changed.

## Recommended next experiment and gate

Create a **new versioned comparison profile** that explicitly requires `-DSimTacticalBotSpeedCmS=-1` (effective 800 cm/s), validates the effective speed in a runtime log and manifest, and retains the original pilot as a separate 200 cm/s regime. Keep map, rewards, AttackDive V2 and learning equations unchanged. Before any new training, run frozen empty-table, TowardGoal, TowardCover and CoverThenGoal controls at 800 cm/s on development seeds, verify different action effects and record actual trace diversity. Then predeclare a small paired 10-natural-episode four-method pilot with source-locked profile and actual transition counts; use its results to decide whether 30 episodes are justified. Do not reuse the 200 cm/s learned checkpoints as if trained at 800 cm/s.

**Readiness:** safe to design a corrected, bounded protocol; **not safe to claim the existing pilot compares algorithms under the prior Tactical Medium physical contract, nor to launch a 30/300-episode quality study.** Reserved final holdout seeds 19900 and 29900 were not used.

## Verification commands

From the project root, `uv run --no-project --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/diagnose_four_tabular_zero_success.py` passed and regenerated the linked comparison JSON. `uv run --no-project --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/shared_q_contract.py Saved/Experiments/Run_10700` passed. The same Python prefix with `Python/DSimBridge/validate_tactical_tabular_td_v1.py --training 10401 --frozen 10701` passed. Python regression `python -m unittest discover -s Python/DSimBridge -p 'test_*.py'` passed 98/98. No C++ or Blueprint code changed in this diagnostic task; the previously passing UE build/Automation were not rerun without a source change. `git diff --check` passed. Historical and new raw Runs were not modified.
