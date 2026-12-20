# RL learning blockers: autonomous attack and shared-Q cover loop

## Decision

**The current tactical Medium route is diagnostic only and is not qualified for a learning-quality comparison.** The attacks observed here do not establish a meaningful survival threat, and the empty Q policy already reached 3/3 development evaluation goals. No long training, holdout evaluation, reward change, or attack redesign was performed.

## Provenance and scope

- Base source revision: `73e562170ea1366441d871b13929f5ce0376bb1a`, branch `experiment/reliability-validation`. New diagnostic Runs 8315–8318 include source snapshots and dirty-tree metadata in their manifests; they are not falsely attributed to the clean base build.
- UE 5.8; `/Game/Maps/L_TestMap`; map SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`.
- Versioned route: `Python/DSimBridge/configs/tactical_goal_v2_diagnostic.json`, SHA-256 `118bc635bb78261a69dac2af4801e88aa8db5d35794d224852698a14d2f808e` before this investigation. One physical Medium arena, Reward/Observation v2, stable cover, 65 simulated-second timeout, ordinary clock, physical drone collision.
- Historical Runs 8290–8314 remain unchanged. New Runs 8315–8318 are bounded diagnostics, excluded from training curves. The diagnostic speed override and audit logs are opt-in; the normal attack, reward, action, and shared-Q formulas remain unchanged.

## Autonomous AttackDive: confirmed mechanism

`FindAttackDiveTarget` samples the bot position once, projects to the ground and fixes an impact point. `TickAttackDive` flies to that cached point. It ends the attack when the drone reaches the impact radius of the **cached point**, then checks whether the **current bot** is within the same radius. Effective Blueprint radius in the measured runs is 130 cm and dive speed is 900 cm/s. Thus an exposed moving target can leave the impact sphere before the drone arrives. The per-attempt `DSimAttackDiveAudit` log records initial positions/velocities, cached impact, final bot position/velocity, closest measured distance, elapsed time, radius and visibility. Source: `DSimDronePawn.cpp` and `DSimDroneFlightNavigationComponent.cpp`.

| Run; bot speed | Attempts / hits / misses | Measured attack evidence | Outcome |
| --- | ---: | --- | --- |
| 8316; 0 cm/s | 0 / 0 / 0 | Preparation rejected by perception LoS in this spawn geometry; stationary impact reliability remains untested. Repeated rejection log lines are not attack attempts. | Timeout 65 s |
| 8317; 200 cm/s | 2 / 0 / 2 | Bot displacement 60.56 and 14.85 cm during dives. Closest drone–bot distances 179.58 and 146.63 cm, both above 130 cm. Final LoS was clear for both. | GoalReached 30.15 s |
| 8318; Blueprint speed 800 cm/s | 1 / 0 / 1 | Bot displacement 234.66 cm during 0.767 s dive; closest distance 351.67 cm while distance to cached impact was 129.63 cm. Final LoS was clear. | GoalReached 9.44 s |

The 18 attempts / 17 misses / 0 hits in Runs 8290–8314 are consistent with this mechanism but did not by themselves establish it. The new start/finish geometry confirms stale targeting for three actual StateTree-selected moving-bot attacks. It does **not** show trajectory overshoot, a collision-envelope defect, or blocked visibility as the cause of those three misses. The stationary route did not provide an exposed stationary attack opportunity. No natural BotKilledByDrone was observed. A lead/retarget algorithm would change attack behavior and requires its own controlled physical and tactical validation; it was not inserted into the historical mode merely to raise hit rate.

Raw evidence: `Saved/Logs/DSim_Cpp_8316.log`–`DSim_Cpp_8318.log`, `Saved/Experiments/Run_8316`–`Run_8318` (manifests, episode summaries, telemetry and source snapshots).

## Shared-Q TowardCover loop: confirmed failure and bounded attribution

Shared-Q state version 1 discretizes relative goal X/Y to 100 cm and includes cover **availability**. It does not encode `cover_between`, physical protection, recent cover occupancy or drone direction. The selected greedy action is the largest Q value, so a small cover advantage is sufficient. The alternative threat-aware v2 remains a separate version, not a silent replacement.

Run 8312 trained from an empty table for 60 accepted/finalized/committed transitions, with one GoalReached and zero unattributed terminal reward. Its 31-entry final checkpoint has only two states where cover exceeds goal:

| State key | Q(goal) | Q(cover) | Difference |
| ---: | ---: | ---: | ---: |
| 1075478531 | 0.000188450344 | 0.000235791333 | 0.000047340989 |
| 1075609603 | 0.000381696445 | 0.000396205869 | 0.000014509424 |

Run 8315 reloaded the frozen Run 8312 checkpoint on development seed 17819: 129 executed actions, 11 TowardGoal then **118 TowardCover**, Timeout at 65.0005 simulated seconds. The action audit shows all 118 cover decisions in state `1075609603`. At the first such decision (6.315 simulated s), `cover_between=1`; it remained 1 and relative goal coordinates stopped changing (`goal_x=0.276991`, `goal_y=0.009126`) through the final decision (64.866 s). The policy version and Q values stayed fixed, with zero evaluation updates and unchanged initial/final Q hash. The failure is therefore a frozen greedy self-loop, not exploration or a checkpoint load error. Cover reward is one-shot in the agent component; Run 8315 total return was negative (`-0.1874`), so this is not evidence of repeated positive cover-reward exploitation. The short training sample and aliased state support the representation/credit-assignment explanation, but do not quantify their relative causal contribution. No reward or Bellman formula was changed.

Raw evidence: `Saved/Logs/DSim_Cpp_8315.log`, `Saved/Experiments/Run_8312` and `Run_8315`, especially `shared_q_policy_v0001.json`, `shared_q_transitions.csv`, `shared_q_rewards.csv`, `episode_summary.csv` and `run_summary.json`. `shared_q_contract.py` passed for both runs.

## Development controls (not holdout results)

The previously recorded ordinary-clock controls on this route were: fixed TowardGoal 1/1 goal (Run 8311), fixed TowardCover 0/1 goal (Run 8309), CoverThenGoal 1/1 goal (Run 8310), seeded random 2/5 goals (Runs 8304–8308), empty frozen shared Q 3/3 goals (Run 8313), trained frozen shared Q 1/3 goals (Run 8314). These sample sizes do not support a policy ranking. In particular, the empty policy's goal ceiling and low attack effectiveness make this route unsuitable for claiming adaptive survival learning. The initial and trained frozen policies used the same three development episode seeds and zero Q updates; the trained policy performed worse on that small matched set. Historical Run 016 is a different scene and is not pooled with these data.

## Verification

- UE 5.8 `DSimEditor Win64 Development` build: PASS (`Saved/Logs/RLBlocker_Build.log`).
- UE Automation: 15/15 project `DSim.*` tests PASS (`Saved/Logs/RLBlocker_Automation.log`). Two pre-engine `UE::UnifiedErrorTest` diagnostic messages occur before engine initialization; no project test failed.
- Python regression: 76/76 PASS (`Saved/Logs/RLBlocker_PythonTests.log`).
- Shared-Q independent artifact contracts: PASS for training Run 8312 and frozen evaluation Run 8315 (60 training transitions; 129 evaluation actions, zero evaluation transitions/updates).
- `git diff --check`: PASS before commit. No historical run, map, asset, reward or RL mathematics modified.

## Reproduction

Use the command arrays in each new Run's `manifest.json`; the runs store their source snapshot and effective command. `cpp_smoke.py` now accepts `--attack-dive-audit`, `--tactical-bot-speed` and `--shared-q-action-audit` for these opt-in diagnostics. Use new RunIds; do not overwrite Runs 8315–8318.

## Final research decision

The existing performance, arena-isolation, transition-accounting and reliability experiments remain valid within their documented source/scene scope. A defensible *learning-quality* conclusion for this Medium route is **not available**. Do not spend the thesis deadline on a larger training matrix here. A narrower claim about reproducible multi-arena simulation and synchronized experience collection is supported by prior measured evidence; claims that learned tactical policies outperform controls require a separately qualified threat scenario with demonstrated natural attack hits, non-ceiling untrained controls and frozen multi-seed evaluation. Ordinary Medium learning, accelerated Medium hybrid and PPO tactical comparisons remain gated by that scenario qualification.
