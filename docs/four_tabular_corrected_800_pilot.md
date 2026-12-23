# Corrected 800 cm/s four-tabular profile: control and discrimination gate

## Decision

| Gate | Decision | Evidence |
|---|---|---|
| Corrected runtime profile | **PASS for bounded controls** | Runs 10800–10819: manifest contains `-DSimTacticalBotSpeedCmS=-1`; UE logs report original/effective `MaxWalkSpeed=800.000` cm/s. All Runs completed one natural episode with no engine error. |
| Evaluation discrimination for learning quality | **BLOCKED: SUCCESS CEILING** | Empty TD, TowardGoal and CoverThenGoal each reached the goal in 5/5 development episodes. Each policy produced only one unique step trajectory across the five seeds. The cover route has a measurable time cost and visibility protection but no observed survival advantage over the faster direct route. |
| Conditional four-method 10-episode pilot | **NOT RUN** | The predeclared discrimination gate failed before training. No new TD, SARSA, Double Q or Episodic learning Run was started. |
| 30-episode study | **BLOCKED** | A learning-quality endpoint with independent physical variation or a justified secondary objective is still required. |

The previous [200 cm/s pilot](four_tabular_10_episode_pilot.md) remains an immutable, distinct physical regime. Its models and RunIds were not reused for new training.

## Source-locked profile and execution

The [new v2 protocol](../Python/DSimBridge/configs/four_tabular_tactical_800_v2.json) has study ID `FourTabular_TacticalMediumV2_800cm_v2` and SHA-256 `ACBE785A330B7D806737DD3C63851800AA8217C9CCFD7A6131F1FB374BAED7F9`. It locks the runtime source baseline to `090944f74602bf0feea9d130a14ad4d9881f46f2`; the control-runner-only commit is `2d8af083240e13410e3e38843471897481a282a9`. The map SHA-256 is `7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772` and the unchanged TacticalMediumV2 JSON SHA-256 is `2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A`. Runs used Pair 0, fixed 60 Hz paced, Observation/Reward v2, state encoding v1 for the frozen TD control, AttackDive V2 and physical drone collision. Actions remain TowardGoal=1, TowardCover=2, RandomMove=3. Holdouts 19900/29900 were untouched.

The committed [control runner](../Python/DSimBridge/four_tabular_800_controls.py) rejected existing RunIds, map/scenario hash mismatches, missing `-1` in the manifest, effective speed other than 800 in UE logs, incomplete/non-natural episodes, errors, or updates during empty-TD frozen evaluation. It also checked the initialized Q file SHA before/after. The newly versioned [empty TD table](../Python/DSimBridge/configs/four_tabular_800_empty_td.json) has zero learned entries; no 200 cm/s learned checkpoint was loaded. The exact RunIds, rewards, durations, positions, action counts, sampled visibility and trace SHA-256 values are in the [source-linked control table](data/four_tabular_800_controls.csv). Original step, event and transition traces are under `Saved/Experiments/Run_<id>`; runner logs are under `Saved/FourTabular800ControlsV2/` and UE logs under `Saved/Logs/DSim_Cpp_<id>.log`.

## Matched development controls

| Control | RunIds | Goal / Timeout | Actions per episode | Simulated duration | Mean return | Final bot X | ECC_Visibility sampled blocked / exposed per episode |
|---|---|---|---:|---:|---:|---:|---:|
| Empty TD, greedy | 10800–10804 | 5 / 0 | 13 | 6.6667 s | +1.0591 | 2518.534 cm | 0 / 22–23 |
| Fixed TowardGoal | 10805–10809 | 5 / 0 | 13 | 6.6667 s | +1.0591 | 2518.534 cm | 0 / 23 |
| Fixed TowardCover | 10810–10814 | 0 / 5 | 129 | 65.0000 s | −0.0899 | 186.274 cm | 304 / 0 |
| CoverThenGoal | 10815–10819 | 5 / 0 | 23 | 11.6500 s | +1.1588 | 2522.794 cm | 23 / 23 |

The empty TD and fixed TowardGoal controls have identical `step_trace.csv` hashes and physical trajectories. TowardCover reaches physical protection: the visibility trace hits `BP_Cover_C_0` and the bot remains behind it, but the fixed policy does not move toward the final goal afterward. CoverThenGoal reaches the same goal after about **4.9833 additional simulated seconds** relative to direct movement; it spends about 23 sampled intervals under blocked visibility. This is a genuine navigation/time/cover-use difference. It is not evidence that cover improved survival: direct movement reached the goal without a natural death in every tested episode. CoverThenGoal's higher return includes the existing cover reward and does not by itself establish tactical benefit. A DroneCrashed bonus, if observed in future runs, must not be counted as GoalReached.

All policies began from the same Pair 0 physical start and goal. The raw per-step files record bot/drone positions, velocities, movement mode and current action through terminal. The TD `transition_trace.csv` additionally records finalized observations and rewards. The scripted backend does not emit a separate action-start `FDSimObservation` or a transition row; its step and navigation traces document physical state and actual action effect. Thus exact action-start observation vectors are **unavailable for scripted controls**, a telemetry limitation rather than an inferred match.

## Effective seed diversity

All five EpisodeSeed values (9720, 9721, 9722, 9730, 9820) were recorded correctly in manifests and episode summaries. For **each** predeclared control policy, the five `step_trace.csv`, `transition_trace.csv` and `event_trace.csv` SHA-256 values are identical within that policy. Effective physical trajectory diversity in this fixed evaluation set is therefore **one trajectory per control policy**, not five independent scenarios. The unchanged scene has fixed bot/drone spawns and goal, and no scenario jitter. Source code initializes seeded scenario, drone and policy RNG streams, but the fixed scripted policies avoid exploration and the relevant autonomous path did not consume a behavior-changing random choice before terminal. A different seed label must not be counted as independent environmental variation here.

A separate, predeclared **exploratory** Random-policy check used Runs 10820/10821 on EpisodeSeeds 9720/9721. It produced two distinct step-trace hashes and action distributions: Run 10820 ended BotKilledByDrone after 9 actions, while Run 10821 ended DroneCrashed after 55 actions. These [raw-linked results](data/four_tabular_800_random_probe.csv) show that the scripted RNG/seed path can affect behavior when an action policy consumes it. They were **not** added to or used to reverse the four-control discrimination gate after its outcomes were known. They do not prove that the fixed autonomous drone behavior itself is stochastic.

## Comparison with 200 cm/s regime

At 200 cm/s, Runs 10600–10629 gave 0/30 GoalReached across empty-table, TowardGoal and CoverThenGoal controls; the bot was killed early. At 800 cm/s, the corresponding empty-TD/TowardGoal/CoverThenGoal controls gave **15/15 GoalReached** on the same development EpisodeSeeds. [The source-based diagnosis](four_tabular_zero_success_diagnosis.md) showed byte-identical Shared-Q and TD physical/transition traces at 800 cm/s, and a first speed-dependent trajectory divergence at world step 39. The 200 cm/s Run group cannot be pooled with this corrected group or relabeled as failed algorithm learning under the 800 cm/s protocol.

## Scientific interpretation and next gate

**Classification: SUCCESS CEILING.** The controls are behaviorally distinct, but the primary endpoint has no room for improvement over an initialized greedy or fixed TowardGoal policy. Time to goal discriminates direct from cover detours, yet the direct route is already faster and survives every tested episode. Physical cover is real, but these Runs do not demonstrate a risk reduction that could offset its time cost. The five development seeds supply no observed physical diversity for a fixed policy. Consequently the v2 protocol's conditional ten-episode training matrix was intentionally not executed; doing so could create valid technical artifacts without a defensible learning-quality comparison.

For a later study, first predeclare a **separately versioned tactical scenario or evaluation objective** with reachable goals, meaningful physical threat under the intended 800 cm/s speed and control-policy differences in natural survival or another justified endpoint. Do not edit the historical map/scenario in place, tune against final holdouts, or call time/cover reward alone a survival result. Recheck all four actions, real observations and terminal accounting under that future profile before training. Equal episode budgets must still report actual transition counts.

## Verification

The control runner completed 20/20 Runs with no rejected effective-speed or artifact contracts; the separate Random probe completed 2/2. Independent `validate_tactical_tabular_td_v1.py --training 10401 --frozen <RunId>` passed for each empty-TD Run 10800–10804, including zero updates and unchanged model SHA. The full Python regression suite passed 98/98 after the runner/config additions. No C++ or Blueprint source changed, so the existing UE 5.8 Development build and DSim Automation status were not invalidated; no new build was needed for the Python-only change. `git diff --check` passed. No raw historical Run or `Exports/` file was modified.
