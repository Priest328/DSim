# PPO Medium: active simulated clock and terminal gate

Current follow-up: [ppo_final_runtime_gate.md](ppo_final_runtime_gate.md). The active 65-second clock result below remains valid. Later Run_8999 showed no bot/drone position or velocity change over 11 Gym pause intervals; Run_9003 verified real post-256 natural rollout behavior, and Runs_9004–9007 supplied mixed natural outcomes and clean-source frozen replay. The revised pilot matrix is `ppo_tactical_30_natural_v2.json` with seeds 13023/13021/13022, still blocked by missing PassiveBotOverlap and bot-free EnvironmentCollision DroneCrashed through the PPO bridge.

Run_9008 supplied the final clean-tree two-natural-episode PPO smoke: 109 executed/finalized actions, UE `Complete=true`, `ErrorCount=0`, checkpoint integrity and optimizer steps 0/10/20. It did not encounter the two missing physical terminal categories.

## Decision

**PPO 30-natural-episode pilot remains NOT READY.** The 67.2168-second CSV discrepancy is explained and corrected behind opt-in `-DSimPPOActiveTimerClock`, and exact natural-episode UE artifacts now work. PassiveBotOverlap, physical DroneCrashed and the real 256-accepted-action boundary remain unvalidated through UE→Gym→PPO. Run_8998 used seed 13020 for a two-episode diagnostic smoke, so that predeclared training seed has been exposed to diagnostics; no 30-episode pilot or final holdout evaluation was run.

Map SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Tactical scenario JSON SHA-256: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Baseline HEAD: `51087b6de8ad1edcb2caaf599f4ce9c276cce82d`. Runs include `manifest.json` with dirty-tree state and `source_snapshot.zip`; do not treat the baseline HEAD alone as their exact build provenance.

Exact source snapshot SHA-256: Run_8997 `337A13DA957651736EA8D90C4F8D1E9306CDF6D3897379AB754C3A8B4809A599`; Run_8998 `75C90B1990C004474E42754C725F15D331AE3495CB3E0D4DA8D6D13AA8833C33`. Pilot matrix hash after documenting the opt-in timer clock: `AC03D816C04F3D3BE9C82726C0BB68077360777F5010054DBC2C363ABDC5DB71`. Training seeds, episode/checkpoint budgets and evaluation seeds were not changed.

## Confirmed clock root cause

`SetPairDecisionPaused` pauses the bot/drone and the UE `TimerManager` timer while waiting for Python. The old CSV duration used `WorldTime - EpisodeStartedAt - PausedWorldSeconds`; the timeout uses the timer's own elapsed time. UE 5.8 `FTimerManager::PauseTimer` stores remaining time against its `InternalTime`, which ticks later in the world frame. A pause after world time advances but before TimerManager ticks excludes that frame from the timer yet leaves it in the old world-time duration. This happens at every Gym decision boundary in the measured run.

The new per-action CSV `gym_timing_pair_00_ep_001.csv` records pause/resume frame, world time, timer elapsed/remaining, paused-world compensation and old active-world calculation. Run_8997 has **135 pause/resume pairs**. At the second, third, 11th, 51st, 101st and 135th pause, the old-world minus timer gap was approximately **0.01667, 0.03333, 0.16667, 0.83331, 1.66664 and 2.23342 seconds**. This measured staircase confirms the frame-ordering cause; it was not assumed from the action count. At timeout the timer read 64.983329773 s; the documented initial fixed-frame adjustment is 1/60 s, giving **64.99999644 s**. Old world-minus-pause read **67.21675423 s**. The first fixed-step adjustment explains why the final gap is about (135−1)/60 s.

The opt-in correction uses `TimerManager::GetTimerElapsed` plus the initial fixed-frame adjustment for PPO `EpisodeDuration` and `CompletedSimulationSeconds`. Timeout and duration therefore use the same active clock. Ordinary Q training, historical PPO, map geometry and reward logic retain their prior behavior. The final ledger is written directly to the Run directory at terminal time, so it survives UE log buffering. `ppo_timing_contract.py` independently verifies timer monotonicity, matched pause/resume, threshold tolerance and CSV agreement.

This establishes a **clock/reporting mismatch**. It does not by itself prove whether bot/drone movement occurred during the frame where a pause was entered. The affected 135 frame boundaries have not been compared with per-frame actor transforms. Do not equate timer-active seconds with bitwise physical-work equivalence until that check is made.

## Before/after runtime evidence

| Run | Source mode | Natural outcome | Accepted/rollout samples | Old world-minus-pause | Reported duration | PPO epochs / Adam steps |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 8995 | Old duration | Timeout | 135/135 | 67.2168 s | 67.2168 s | 10/30 |
| 8996 | Ledger, old duration | Timeout | 135/135 | 67.2168 s | 67.2168 s | 10/30 |
| 8997 | Ledger, opt-in active timer | Timeout | 135/135 | 67.216754 s | **65.0000 s** | 10/30 |
| 8998 | Opt-in active timer, exact 2-episode run | GoalReached ×2 | 81/81 | — | 25.7833 + 12.6167 s | 20/20 |

Runs 8995–8997 used a diagnostic categorical PPO policy with extreme TowardCover logits; this is a physical timeout control, **not** a policy-quality result. Run_8997 independent timing and PPO transition/reward audits PASS. Run_8998 returned UE `run_summary.json` with `Complete=true`, `ErrorCount=0`, exactly 2 episodes and 81 executed actions; it also has `step_trace.csv`, `event_trace.csv`, `transition_trace.csv`, PPO JSONL, episode CSV, checkpoints 0/1/2 and optimizer CSV. `transition_trace.csv` is empty because it is the fixed-workload trace, while PPO's real executed transition trace is `python_trace.jsonl`. Its frozen-source snapshot hash and exact CLI are in its manifest.

The runner previously allowed UE one extra episode so SB3 could auto-reset at its final `done`, then terminated UE before `run_summary.json` was written. `FinalEpisodeVecEnv` now skips that single implicit reset **only at the exact final natural episode**. UE receives its exact episode limit and completes normally; no extra episode or synthetic terminal is created. At intermediate checkpoint boundaries the usual reset occurs and the live PPO model continues. The runner still does not claim exact process resume, because UE actor/RNG state is not restored from the PPO checkpoint.

`run_summary.json` also contains `FixedActiveSimulatedSecondsByPair`; that legacy world-step count includes world frames while Gym has paused the pair, so it is **not** the PPO active episode-duration sum. PPO duration comparisons must use `episode_summary.csv` or the new active-timer fields. No historical value was rewritten.

## Terminal and rollout gates

| Contract | Status | Evidence |
| --- | --- | --- |
| GoalReached | PASS, bounded | Run_8998: two natural goals, raw transitions/CSV/UE summary agree. |
| AttackDiveV2 BotKilledByDrone | PASS, bounded frozen inference | Run_8994: `AttackHit`, `DroneDamageSource`, `DroneTerminalSource`; one Gym terminal, three executed actions. |
| Natural Timeout reward and active duration | PASS for diagnostic path | Run_8997: final transition reward −0.2 once; 135 samples; 65.0000 s; independent ledger audit PASS. |
| PassiveBotOverlap BotKilledByDrone | **NOT VALIDATED** through current PPO runtime | Historical collision evidence cannot substitute for this contract. |
| EnvironmentCollision DroneCrashed | **NOT VALIDATED** through current PPO runtime | Physical UE tests exist but no UE→Gym→PPO terminal trace. |
| Before/exactly/after 256 accepted transitions | **NOT VALIDATED** in current UE runtime | Mock collector tests pass; no controlled real UE terminal at these thresholds. |
| 0/10/30 checkpoint and same-seed replay | PARTIAL | 0/1/2 checkpoint, frozen replay and exact artifact completion pass; 10/30 not attempted. |

## Verification

UE 5.8 Development build PASS (`Saved/Logs/PPO_ActiveClock_Build.log`); DSim Automation 17/17 PASS (`Saved/Logs/PPO_Timing_Automation.log`); Python regressions 88/88 PASS (`Saved/Logs/PPO_Timing_PythonTests.log`). Independent commands:

```powershell
cd E:\projects\ds\DSim_ue58_integrated\Python\DSimBridge
uv run --with-requirements requirements.txt python ppo_timing_contract.py ..\..\Saved\Experiments\Run_8997\gym_timing_pair_00_ep_001.csv ..\..\Saved\Experiments\Run_8997\Arena_00_Benchmark_00\episode_summary.csv
uv run --with-requirements requirements.txt python ppo_natural_contract.py ..\..\Saved\Experiments\Run_8998
```

The predeclared matrix remains `Python/DSimBridge/configs/ppo_tactical_30_natural_v1.json` with status blocked. The next minimal runtime work is source-attributed PassiveBotOverlap and EnvironmentCollision controls through the bridge, plus a bounded physical 256-action boundary probe. The 30×3 pilot must wait for these gates; no 300-episode run is authorized.
