# DSim Gymnasium live integration, 02.12.2026

UE 5.8, `L_TestMap`, one enabled arena, local WebSocket. The source tree already contained unrelated uncommitted map, project, drone, and manager changes when this stage began. Raw run files below are retained under ignored `Saved/`; they were not edited.

## Evidence

| RunId | Purpose | Result |
|---:|---|---|
| 107 | Baseline Gym, 10 episodes | 170 actions/transitions, 10 summary rows. Initial drone observation differed from later resets. |
| 108 | Real `check_env` plus 10 episodes | `check_env` passed; 13 summary rows, including 3 intentional `StoppedManually` resets by the checker. |
| 109 | Initial actor pause and reward guard, 10 episodes | All reset observations matched; BT still attempted intermediate rewards during network wait. |
| 110 | BT pause/resume fix, 10 episodes | 181 actions/transitions, 10 summary rows, all three actions exercised. All 181 pause intervals had unchanged bot and drone coordinates. All 10 reset observations were identical, with zero bot velocity. Reward totals reconciled. No external policy error. |
| 111 | Real `check_env` on final C++ build | Passed, followed by one complete episode on the same connection. |
| 112 | Post-terminal action rejection | One complete episode; `step(0)` before reset raised `DSimBridgeError`, with no new UE action. |
| 113 | C++ RL backend regression | One `TabularRL_2D` episode, 37 actions, summary, telemetry and Q-JSON written. |
| 118 | `slomo 10` integration pilot | Three episodes, 41 actions, all 41 pause intervals stationary. |
| 119 | Initial PPO attempt | Stopped after 91 transitions: UE ended an episode before accepting the next Python action, so `episode_end` arrived without `transition`. No checkpoint; raw files retained. |
| 121 | Contract fix and real `check_env`, `slomo 10` | `check_env` passed; 10 explicit episodes, 167 steps, 10 post-terminal actions rejected. |

Run_110 used deliberate Python delays of 100, 500, and 2000 ms before the first action of episodes 1–3. The observed first pause intervals were 1.008, 1.110, and 2.478 seconds, respectively; the extra time includes UE initialization and BT scheduling. Actor positions remained unchanged in each interval. The episode timer is paused while waiting and episode duration excludes the accumulated pause time. `CustomTimeDilation=0` alone did not stop BT reward tasks: the final build pauses the bot brain after issuing the action request and resumes it on a validated response. One already scheduled BT task can still run in the same frame; `AddReward` suppresses it while paused (170 attempts in Run_110). The pause check demonstrates no actor motion and no credited intermediate reward while waiting; internal StateTree transitions were not separately instrumented.

The same Python and UE process completed ten sequential episodes. Gym actions `0, 1, 2` mapped to Unreal actions `1, 2, 3`; Run_110 counts were 63, 62, and 56. Every `step` returned seven finite `float32` values. UE summary action counts equal the 181 Python steps. Ten finish reasons were `BotKilledByDrone`; timeout mapping is covered by the socket test, not a final-build live timeout episode. No PPO training result belongs to this stage.

## Files and commands

Raw data: `Saved/Experiments/Run_107`–`Run_113`; UE logs: `Saved/Logs/DSim_Gym_107.log`–`DSim_Gym_112.log` and `DSim_Cpp_113.log`. Each run directory has a manifest with the then-current Git HEAD, launch arguments and UTC timestamp. UE source was uncommitted during these runs; the stage commit identifies the final code.

Run Python tests with `uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py' -v`. Build with `E:\UE\UE_5.8\Engine\Build\BatchFiles\Build.bat DSimEditor Win64 Development -Project=E:\projects\ds\DSim\DSim.uproject -WaitMutex -NoHotReloadFromIDE`.

The Run_119 failure exposed a valid asynchronous race: an episode can end after Python sends an action but before BT accepts it. The adapter now returns a terminal Gym step with `action_executed=false`, validates that Unreal's action count matches prior executed steps, and reconciles the remaining reward. A socket regression test covers this path. Run_121 rechecked the live adapter after the fix; no early end happened in its ten explicit episodes.

Remaining limits: one arena only; no proven deterministic UE seed; no validation of StateTree internal state while actor time dilation is zero; Gymnasium timeout did not occur in the final ten-episode run. The adapter uses blocking `step()` and requires UE to keep ticking on another process.
