# Four tabular algorithms at 400 cm/s: bounded Tactical Medium V2 pilot

## Decision

**Technical pilot PASS; stable adaptive-learning claim NOT established.** Twelve independent UE training Runs completed exactly 10 natural episodes each, followed by 60 frozen one-episode Runs. Every Run used a real UE effective MaxWalkSpeed of 400 cm/s, fixed 60 Hz paced Pair 0, the unchanged TacticalMediumV2_LateralHornbeam scene, AttackDive V2 and physical collision. The sequential runner stopped on any contract failure; none occurred. This was a bounded 10-episode study, not a 30/300-episode study.

The physically discriminative control remains [Run 11006](../Saved/Experiments/Run_11006) (direct TowardGoal, BotKilledByDrone), [Run 11007](../Saved/Experiments/Run_11007) (TowardCover, natural Timeout) and [Run 11008](../Saved/Experiments/Run_11008) (CoverThenGoal, GoalReached with real AttackBlocked). Empty frozen TD [Run 11200](../Saved/Experiments/Run_11200) died like direct TowardGoal. These controls are from the same 400 cm/s scene; see the [physical discrimination study](four_tabular_scenario_discrimination_study.md).

## Frozen protocol and integrity

The [precommitted v3 protocol](../Python/DSimBridge/configs/four_tabular_tactical_400_v3.json) was frozen at source `c8378ec55c7d0cf42faeef5921c07395b78bd036` before Run 11300. Protocol SHA-256: `BCCD6925AADD9562B76716E3979D4B6D333C1FB203627D4EC6265937AB5D0002`. Map SHA-256: `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772`. Tactical Medium V2 scenario JSON SHA-256: `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Training seeds were 16020, 16021, 16022; development evaluation EpisodeSeeds were 9720, 9721, 9722, 9730, 9820. Final holdouts 19900/29900 were unused.

The [runner](../Python/DSimBridge/four_tabular_400_pilot.py) refused existing RunIds, checked each UE speed log (`requested=400`, `effective=400`), manifest CLI and protocol hash, ten natural terminal rows, executed-action/transition/update identity, episode-0 and episode-10 checkpoint files and SHA-256, frozen zero updates and unchanged checkpoint SHA, and invoked the original independent TD, SARSA, Double Q or episodic artifact contract for every training/frozen pair. All 12 training contracts and 60 frozen contracts passed; original logs are under `Saved/FourTabular400PilotV3/`, with full UE artifacts under `Saved/Experiments/Run_<id>` and `Saved/Logs/DSim_Cpp_<id>.log`. Run summaries reported zero errors. No administrative action-limit terminal was counted. The model checkpoint hashes and source-linked raw paths are in the [training table](data/four_tabular_400_training_runs.csv).

The four learners used the same actual Observation v2 and state encoding version 1, three actions, Reward v2, alpha 0.3, gamma 0.95 and the previously declared epsilon schedule. Episodic return learning retains its historical Q clamp to [-1,1]; TD, SARSA and Double Q retain their distinct update equations. No Shared-Q learner was substituted. Double Q checkpoints retain both tables. Per-method update counts equal finalized transitions in these Runs, but the updates are mathematically different: episodic updates occur after the natural episode; Double Q updates one selected table per transition. The full episode-level training curve is the [120-row table](data/four_tabular_400_training_episodes.csv); exact logged state-action visit counts and checkpoint Q values are in the [state-action table](data/four_tabular_400_state_actions.csv).

## Training and frozen results

Each row below represents one independently initialized training model. `G/D/C/T` means GoalReached / BotKilledByDrone / DroneCrashed / natural Timeout. Frozen result counts are over five development EpisodeSeeds. Training and evaluation raw data are [here](data/four_tabular_400_training_runs.csv) and [here](data/four_tabular_400_frozen_evaluations.csv).

| Method | Training seed / Run | Training transitions = updates | Training G/D/C/T | Frozen Runs | Frozen G/D/C/T | Mean frozen return |
|---|---:|---:|---:|---|---:|---:|
| Episodic return | 16020 / 11300 | 416 | 8/2/0/0 | 11400–11404 | 0/5/0/0 | -0.971 |
| TD Q | 16020 / 11301 | 178 | 2/4/4/0 | 11405–11409 | 0/2/3/0 | -0.152 |
| SARSA | 16020 / 11302 | 375 | 3/5/1/1 | 11410–11414 | 0/5/0/0 | -0.990 |
| Double Q | 16020 / 11303 | 294 | 5/4/1/0 | 11415–11419 | 5/0/0/0 | 1.157 |
| Episodic return | 16021 / 11304 | 629 | 6/2/0/2 | 11420–11424 | 1/0/0/4 | 0.161 |
| TD Q | 16021 / 11305 | 200 | 3/6/1/0 | 11425–11429 | 0/3/2/0 | -0.433 |
| SARSA | 16021 / 11306 | 200 | 3/6/1/0 | 11430–11434 | 0/3/2/0 | -0.433 |
| Double Q | 16021 / 11307 | 653 | 4/2/1/3 | 11435–11439 | 0/5/0/0 | -0.995 |
| Episodic return | 16022 / 11308 | 473 | 6/3/0/1 | 11440–11444 | 0/5/0/0 | -0.995 |
| TD Q | 16022 / 11309 | 498 | 7/2/0/1 | 11445–11449 | 2/3/0/0 | -0.153 |
| SARSA | 16022 / 11310 | 497 | 7/3/0/0 | 11450–11454 | 3/2/0/0 | 0.258 |
| Double Q | 16022 / 11311 | 311 | 5/5/0/0 | 11455–11459 | 0/5/0/0 | -0.993 |

Across three models per method, training GoalReached totals were episodic 20/30, TD 12/30, SARSA 13/30 and Double Q 14/30, with **unequal transition totals** of 1518, 876, 1072 and 1258 respectively. Frozen GoalReached totals were 1/15, 2/15, 3/15 and 5/15. These 15 evaluations per method are clustered within only three trained models. Positive return from physical DroneCrashed is not goal success; see the separate C column. Training exploration yielded goal completions that often vanished under frozen inference, especially episodic seed 16020 (8/10 training, 0/5 frozen).

## Actual learned behavior and failure modes

The [frozen table](data/four_tabular_400_frozen_evaluations.csv) contains **every** action sequence (1=TowardGoal, 2=TowardCover, 3=RandomMove), cover-reached samples, ECC_Visibility blocked/exposed samples, `AttackBlocked` events, trace hashes and raw Run path. Every one of the 11 frozen GoalReached Runs selected TowardCover before a later TowardGoal, but most did **not** begin with cover. Double Q seed 16020 began with two TowardGoal decisions, used cover next, then reached the goal in Runs 11415–11419; each had a cover-reached sample, 2–4 blocked-visibility samples and one real `AttackBlocked`. This is direct evidence of a realized cover-to-goal sequence for that checkpoint, though not a stable result across its other two training seeds. Episodic Run 11423 began with cover, had 31 blocked-visibility samples, two blocked attacks and eventually reached the goal; the other four evaluations of that checkpoint timed out. TD Runs 11445/11446 and SARSA Runs 11450/11451/11454 also reached the goal after cover actions and recorded blocked visibility and an attack-block event, but some had no `cover_reached` sample, so a selected cover action alone does not prove complete protective occupancy. The exact action sequences and trajectories remain in the raw traces.

Failed frozen policies include immediate goal movement followed by natural AttackDiveV2 death (e.g. episodic seed 16022), repeated cover selection with natural Timeout (episodic seed 16021), and mixed moves ending in death or physical DroneCrashed. The [state-action table](data/four_tabular_400_state_actions.csv) pairs exact `state=`/`action=` values from UE terminal/update logs with final checkpoint Q(goal), Q(cover), Q(random). For example, episodic Run 11304 visited key `1075675155` 76 times and selected cover 63 times; final Q(goal)=-0.0230 versus Q(cover)=-0.000387. SARSA Run 11302 selected cover 22 of 35 visits to its most frequent key. This supports a repeated-cover mechanism in those runs, but does not prove that representation is its only cause. State v1 encodes 100-cm relative goal X/Y bins and `cover_available`, **not** `cover_between` or current protection, so exposed and protected positions can alias when those encoded values coincide. Action-start keys in training are logged; frozen traces contain observations and actions but no direct state-key log, so frozen key-level causality is limited.

## Effective diversity and interpretation

The five scripted development EpisodeSeeds produced identical physical traces for each fixed control at 400 cm/s. Learned frozen models sometimes produced different trajectories because their action sequences contained RandomMove or moved into different physical states. Per-checkpoint unique step-trace counts were 1–5; the [frozen table](data/four_tabular_400_frozen_evaluations.csv) provides every SHA. This is **policy-driven trajectory variation**, not proof of five independent environmental threats. One Double Q checkpoint had five distinct trajectories and five successes, whereas the next Double Q seed had one trajectory and five deaths. The training seed, not each evaluation episode, is the main independent learning replicate.

The study demonstrates technical integration and that a learner can realize a physically valid cover-to-goal path in this fixed operating point. It does **not** show reliable learning, algorithm superiority, equal sample efficiency, or performance across varied threat conditions. A predeclared 30-episode follow-up is scientifically justified only as a **fixed-scene learning-stability diagnostic** with the same four methods, more independent training seeds, actual transition counts, and a stated hypothesis about cover-state aliasing. A broader comparative claim first needs algorithm-independent, source-locked physical threat variation. No 30- or 300-episode training was launched.

## Verification

The independent [analysis script](../Python/DSimBridge/analyze_four_tabular_400_pilot.py) re-read all 72 original manifests, summaries, checkpoint hashes, episode and transition traces and UE state-action log records. It verified 12 training Runs, 120 natural training episodes and 60 frozen evaluations. Python regression passed 98/98 after the guarded CLI/runner change. The gameplay C++ and Blueprints were unchanged from the previously passing UE 5.8 Development build and 22/22 DSim Automation checks for the four tactical adapters; this task did not rebuild unchanged C++ or rerun Automation. Map, scenario, old pilot protocols, historical Runs, holdouts and `Exports/` remain unchanged. No merge or push was performed.
