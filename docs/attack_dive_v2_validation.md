# AttackDive V2: physical interception diagnostic

## Provenance and scope

Development runs 8336–8350 use UE 5.8, the integrated `L_TestMap` (SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`) and base Git SHA `9e88fef8273f6ac20f6e425c5a57b95bd0837f46` with the dirty source snapshot recorded in each run manifest. The new [versioned diagnostic configuration](../Python/DSimBridge/configs/attack_dive_v2_diagnostic_v1.json) records the development conditions. Run IDs and their original CSV, JSON, and logs remain under `Saved/Experiments/` and `Saved/Logs/`. These are development seeds, not reserved holdout results. The source was committed only after the runs; each run's manifest hash is authoritative for its actual build.

## Confirmed V1 limitation and V2 contract

The V1 StateTree AttackDive acquires a ground-projected bot location at attack start, then flies toward that point. In the stationary exposed Run 8337, its 130 cm approach threshold repeatedly caused an explosion while the actual 50 cm explosion sphere did not overlap the bot: 32 attempts, 32 logged `no_target=1`, and Timeout. Runs 8346/8348 at bot speed 200 cm/s also missed. This is a geometric and stale-targeting failure; it is not evidence that V2 guarantees hits.

V2 is opt-in via `-DSimAttackDiveV2` and requires the opt-in physical drone collision mode. V1 remains default. A bounded XY quadratic intercept uses current bot position and measured velocity, drone position and available attack speed; infeasible or out-of-horizon solutions fall back to current bot position. Default prediction horizon is 1.5 simulated seconds. Target correction occurs no faster than every 0.1 simulated seconds, turn rate is capped at 180 degrees per simulated second, and the dive ends after 3 simulated seconds. The target uses a -32 cm vertical aim offset; this avoids the V1 ground-projection issue in the tree canopy and does not change bot position. Blueprint effective dive speed is 900 cm/s, V1 approach radius 130 cm, and explosion sphere radius 50 cm. V2 uses 90% of the physical explosion radius as its approach trigger, then requires actual bot proximity and a clear visibility path. Sweep blocking contact with an Environment actor can produce natural `DroneCrashed`; reaching a predicted point alone cannot damage the bot. A direction change can evade. No RL reward, observation, action mapping, map, or Blueprint asset changed.

The runner records `attack_dive_version` and V2 parameters in `manifest.json`; direct UE V2 requests without physical collision are rejected. The opt-in diagnostic route can offset the bot laterally from the Hornbeam, and speed zero also sets `MinAnalogWalkSpeed=0` so a stationary control is truly stationary. These route controls do not alter default gameplay.

## Actual A/B observations

| Condition | V1 Run and outcome | V2 Run and outcome | Interpretation |
|---|---|---|---|
| Stationary exposed, seed 6100 | 8337: Timeout, 32 dry explosions | 8336: BotKilledByDrone at 2.6721 simulated s, physical hit 44.57 cm | V2 can hit a stationary exposed bot naturally. |
| Moving 200 cm/s, seed 6101 | 8346: GoalReached at 30.1533 s, 2 misses | 8347: BotKilledByDrone at 3.0236 s, physical contact | Intercept can hit a slow moving exposed bot. |
| Moving 200 cm/s, seed 6100 | 8348: GoalReached at 30.2558 s, 2 misses | 8349: BotKilledByDrone at 3.0144 s, physical contact | Second development seed, same qualitative result. |
| Moving at Blueprint speed 800 cm/s, seed 6100 | 8344: GoalReached at 9.6046 s | 8343: GoalReached at 9.5568 s; duration miss and cover-path block | Legitimate V2 misses remain possible. |
| Cover then goal, 800 cm/s, seed 6100 | — | 8345: GoalReached at 13.0495 s; 23/56 sampled visibility traces blocked, then clear | Cover entry and exit changed real line of sight; attack missed or was path-blocked. |
| Cover route, 200 cm/s, seed 6100 | — | 8342: DroneCrashed at 3.5017 s on a blocking floor hit, zero bot damage | Natural physical crash; reentrant terminal processing guard exercised. |
| Protected behind Hornbeam | — | 8338: ECC_Visibility initially blocked by `BP_Cover_C_0`; no bot kill; UE run Timeout at 65 s | Diagnostic-only: `cpp_smoke.py` exited 1 because its fixed-action expectation disagreed with natural timeout. No successful runner claim. |

The bot-changing-direction case was not isolated as a paired A/B control. Cover-then-goal changed direction, but also changed cover exposure and navigation, so it cannot isolate evasion. CPU averages from 8348/8349 are not comparable per attack: episode durations and action counts differ substantially. No CPU improvement is claimed.

## Fixed-step and physical checks

Runs 8339 (paced) and 8340 (uncapped) use the same stationary exposed seed, fixed 60 Hz. Both ended `BotKilledByDrone` at 2.6833 simulated s after 160 world steps and five executed actions. Aligned comparison in `Saved/attack_v2_fixed_compare.json` found no first divergence, zero maximum bot/drone position difference, at most `8.83e-5` cm/s effective drone velocity difference, and at most 0.001 degree orientation difference. Episode wall time was 2.879 s paced versus 0.347 s uncapped for this *one short scenario*. The scripted control produced no populated RL transition trace, so reward/observation equivalence and broader accelerated Medium correctness remain unverified. Run 8342's floor collision confirms physical movement can trigger a real crash, not that every cover contact does.

## Verification

- UE 5.8 `DSimEditor Win64 Development` build: PASS (`Saved/Logs/AttackV2_Build_final_sha.log`).
- UE Automation `DSim.*`: 16/16 PASS, including bounded intercept test (`Saved/Logs/AttackV2_Automation_release.log`). The log also contains two `LogAutomationTest: Error: Condition failed` lines from expected assertion tests; all DSim test completion records are Success.
- Python regression: 76/76 PASS (`Saved/Logs/AttackV2_PythonTests_final.log`).
- Independent shared-Q historical contract checks: PASS for Runs 8312 and 8315 (no shared-Q algorithm changes).
- Source `git diff --check`: PASS before commit.

## Decision

V2 is suitable for **bounded, opt-in ordinary-clock tactical diagnostics**. Long controlled Medium RL, accelerated Medium Hybrid, and PPO training remain **not validated** under V2. Required next evidence is a reserved-seed attack A/B with stationary, moving, changing-direction, and protected cases; paired physical cover entry/exit runs; and transition/reward equivalence under fixed-step paced/uncapped execution. V1 remains the default. These limitations are experimental gaps, not evidence that V2 misses the bot in all ordinary conditions.
