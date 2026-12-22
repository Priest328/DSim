# Four-tabular Tactical Medium V2 pilot: completed, learning gate failed

## Frozen design and provenance

The [versioned protocol](../Python/DSimBridge/configs/four_tabular_tactical_v1.json), SHA-256 `86BBF3F583696AD721C2A7AE2A1A76AF4FC88D2278F17114E95377C93CE30D88`, declared four methods, three paired training seeds (16020, 16021, 16022), ten natural episodes per run, checkpoints after episodes 0 and 10, and five frozen development EpisodeSeeds (9720, 9721, 9722, 9730, 9820). Holdouts 19900/29900 were unused. All runs used Pair 0, fixed 60 Hz paced, tactical state encoding 1, Reward/Observation v2 and AttackDive V2. The map SHA-256 is `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`; the TacticalMediumV2 JSON SHA-256 is `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`.

The first training Run 10400 and evaluation Run 10500 used Git `b03d5688526cf5d91f668f9dad5cbef6e9d6f2b0`. A read-only orchestration checker incorrectly sought the post-evaluation SHA in `manifest.json`; it actually resides in `run_metrics.json`. The completed Runs were verified and reused, not overwritten. The rest of the matrix used Git `a2ce1a3`. No C++ algorithm, map or scenario code changed between these orchestrator revisions. Raw manifests preserve exact file hashes. Control runs used Git `491a5a5` after adding only the control runner.

## Source-linked results

The [run table](data/four_tabular_pilot_runs.csv) has every training and frozen RunId, Git SHA, transition/update count and model SHA. The [episode table](data/four_tabular_pilot_episodes.csv) has 180 natural episode rows, source paths, outcomes, returns, durations and action counts. The [control table](data/four_tabular_pilot_controls.csv) has 30 more frozen/scripted episodes. Original traces and checkpoints are under `Saved/Experiments/Run_<id>`; runner logs are under `Saved/FourTabularPilotV1/`. Reproduce the derived tables with `uv run --no-project --python 3.12 --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/analyze_four_tabular_pilot.py`.

| Training seed | Episodic Run/actions | TD Run/actions | SARSA Run/actions | Double Q Run/actions |
|---:|---|---|---|---|
| 16020 | 10400 / 55 | 10401 / 54 | 10402 / 54 | 10403 / 53 |
| 16021 | 10404 / 54 | 10405 / 53 | 10406 / 53 | 10407 / 54 |
| 16022 | 10408 / 55 | 10409 / 52 | 10410 / 52 | 10411 / 56 |

All 12 training Runs completed exactly ten **natural** episodes, with one algorithm-specific update counted for every finalized executed action. Their actual experience budgets differ: 52–56 transitions per run. Training had **0/120 GoalReached**, 117 BotKilledByDrone and three DroneCrashed; no Timeout. The latter is a physical natural outcome, not a missing reward. Each final checkpoint has a versioned state encoding and independently validated table data. Final Q-table state-key counts were 10–12 per model. The raw per-episode action and return data, including the 0/10 goal result for each model, are in the linked tables. The current trace stores the finalized observation rather than a separate action-start state key, so exact distinct state-action visitation is not independently recoverable from the CSV; table size and action counts are reported as limited proxies.

| Method | Frozen evaluation Runs | GoalReached / 15 | Death / 15 | Crash / 15 | Per-training-seed mean return |
|---|---|---:|---:|---:|---|
| Episodic return | 10500–10504, 10520–10524, 10540–10544 | 0 | 5 | 10 | −0.997, +0.404, +0.404 |
| TD Q | 10505–10509, 10525–10529, 10545–10549 | 0 | 14 | 1 | −0.995, −0.716, −0.997 |
| SARSA | 10510–10514, 10530–10534, 10550–10554 | 0 | 9 | 6 | +0.404, −0.716, −0.997 |
| Double Q | 10515–10519, 10535–10539, 10555–10559 | 0 | 15 | 0 | −0.997, −0.997, −0.996 |

All 60 frozen evaluations reported zero learning updates, used the final episode-10 checkpoint, and preserved its before/after SHA-256. A positive return from DroneCrashed cannot be interpreted as goal success or superior navigation. There were no goal completions, so time-to-goal is undefined rather than zero. Evaluation episodes for one model are repeated measurements of that model, not independent training replicates. The primary replication unit is the three training seeds. With n=3 and no success variation, no meaningful superiority confidence interval or significance claim is supported.

## Matched controls and evaluation limitation

Fresh initialized-table controls (Runs 10600–10619) gave **0/20 GoalReached**, all BotKilledByDrone. Fixed TowardGoal (10620–10624) gave 0/5 and CoverThenGoal (10625–10629) gave 0/5, also all BotKilledByDrone. Returns were approximately −0.995 for empty/TowardGoal and −0.997 for CoverThenGoal. In each control group the five distinct EpisodeSeed values produced the same terminal category, action count and return. Several trained-model groups likewise yielded five identical outcomes. Distinct seed identifiers therefore did not provide five independent physical trajectories in this fixed profile. Earlier Shared-Q/PPO controls from other source/algorithm profiles are contextual evidence, not a matched baseline for these Runs.

The current ten-episode comparison has a death ceiling/floor in this profile. It does not show that the four update rules are mathematically or technically broken: synthetic-update Automation, real terminal attribution, same-seed replays and frozen checkpoint contracts passed. It also does not show that one algorithm learns better. The low number of distinct visited states and 52–56 training transitions per model are plausible contributors to weak learning, but this pilot cannot isolate them from threat geometry, action timing or seed-insensitive drone behavior. The historical Episodic clamp is a declared method difference; these runs are not an equal-experience or pure update-rule comparison.

## Verification and decision

The UE 5.8 Development build passed. `Automation RunTests DSim` passed 22/22 (`Saved/Logs/FourTabularFinalAutomation.log`). Python regression passed 98/98. Independent per-method transition/checkpoint contracts passed for all training and frozen Runs, and real GoalReached, BotKilledByDrone, Timeout and EnvironmentCollision/DroneCrashed diagnostics passed as detailed in [integration](four_tabular_algorithms_integration.md). The pilot runner stopped on the read-only checksum-location error, verified the completed artifacts, then safely resumed without repeating RunIds.

**Technical status: PASS for all four methods on this bounded runtime contract. Scientific readiness for a 30-episode comparative learning-quality study: BLOCKED.** The next study needs a predeclared hypothesis explaining why this exact frozen profile gives 0/120 training and 0/60 frozen goals, plus evidence that the evaluation episodes can discriminate policies. The map, scenario, rewards, attack and algorithms were not changed here. No 300-episode study is authorized by these results.
