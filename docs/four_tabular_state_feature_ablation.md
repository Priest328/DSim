# Four-tabular tactical state-feature ablation

## Frozen environment and encoder design

This study keeps L_TestMap, TacticalMediumV2_LateralHornbeam, Observation/Reward v2, AttackDive V2, bot speed 400 cm/s and the four tabular update rules unchanged. The source-locked experiment will compare TD and Double Q only, with three paired training seeds. Final holdouts 19900 and 29900 remain unused.

Existing encoding **A = version 1** retains its original 100 cm rounded goal-relative X/Y bins and cover_available bit. Existing version 2 is unchanged and is *not* an ablation arm. New **B = version 3** adds the actual cover_between bit to A. **C = version 4** adds v2's drone-distance bin and goal-relative drone-direction sector to A. **D = version 5** adds both sets of features to A. All four arms preserve the same 100 cm positional bin boundaries. C and D use the same seven drone-distance codes and eight relative-direction sectors as existing v2. Drone absence is code 0; visible drone distance uses codes 1–7.

The four tactical tables store signed 32-bit keys. B/C/D therefore declare a bounded positional domain: each rounded X/Y bin must be in **[-128, 127]** (±12.8 km at 100 cm resolution). Out-of-range positions fail encoding instead of wrapping or colliding. Within that domain, write P = ((X+128) << 9) | ((Y+128) << 1) | cover_available. B packs (P << 1) | cover_between, range 0–262143. C packs (P << 6) | (drone_distance << 3) | relative_drone_sector, range 0–8388607. D packs ((P << 1 | cover_between) << 6) | (drone_distance << 3) | relative_drone_sector, range 0–16777215. The bit fields do not overlap. The original A encoder retains its historical wider domain and exact key values.

## Offline representational gate

The read-only [replay script](../Python/DSimBridge/analyze_four_tabular_feature_ablation.py) produced [raw counts](data/four_tabular_feature_ablation_offline.json). It used **10,607 actual action-start observations** logged at policy selection in training Runs 12400–12423. Older Runs 11600–11839 supply **6,435 finalized observations**, because those runs did not log action-start observations; they are reported separately and never passed off as decision-time data. No recorded observation exceeded the bounded B/C/D positional domain.

| Scope | A distinct keys | B | C | D | A cover-aliased keys | B/D cover-aliased keys |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Action start, 10,607 rows | 351 | 560 | 1449 | 1645 | 209 | 0 |
| Older finalized, 6,435 rows | 312 | 380 | 836 | 887 | 68 | 0 |

On action-start rows, A had 287 keys mixing v2-quantized drone conditions; B had 342, whereas C and D had zero by construction. C still had 196 keys mixing cover_between, while B and D had zero. The replay verifies that C and D decode to **exactly the same rounded X/Y bins as A** on every row. D had 678 singleton keys out of 1645, compared with A's 42 out of 351, a concrete sparsity risk. These are correlated observations, not independent episodes or threat conditions.

The recorded Run_11605 exposed/protected pair maps to the same A key and different B/D keys in both Python and UE Automation. The UE test also verifies ranges, positional-bin identity and overflow rejection. It does not infer a learning benefit from representation alone.

## Runtime gate and pilot

The new encodings are opt-in through DSimTacticalStateEncodingVersion=3|4|5. Checkpoint metadata retains the exact encoding version, and mismatched loads are rejected. The four algorithm update rules and the legacy default remain unchanged. UE 5.8 Development build and DSim Automation 38/38 passed after the C++ encoder changes. Python regression 102/102 passed.

The first physical diagnostic Run_12800 completed one natural episode and six executed actions, but the diagnostic runner omitted the full-checkpoint identity flag. It is retained as a failed qualification attempt. Corrected qualification uses fresh Runs 12840–12852 and 12860–12871. Its first pass reached all 12 training/frozen pairs but stopped on an overly strict bytewise same-seed checkpoint comparison: the full checkpoint embeds RunId and episode wall time. The replay has identical transition, step and event traces; semantic table and RNG comparison is checked separately.

Corrected qualification Runs 12840–12851 each completed one natural episode with exact executed/finalized transition and update accounting. Frozen Runs 12860–12871 had zero learning updates and unchanged model SHA-256. All independent TD/Double/SARSA/Episodic contracts and decision-time identity checks passed. Same-seed TD B replay Run_12852 matched Run_12841 byte-for-byte in transition, step and event traces; its Q table and RNG continuation state matched. The full checkpoint files differ only in the embedded Run-specific episode CSV and wall time.

**Runtime gate PASS.** The [predeclared protocol](../Python/DSimBridge/configs/four_tabular_feature_ablation_v1.json) fixes TD and Double Q, A/B/C/D, paired seeds 16020/16021/16022, ten natural episodes per fresh model, checkpoints 0/10 and frozen development EpisodeSeeds 9720/9721/9722/9730/9820. It reserves training Runs 12900–12923 and frozen Runs 13000–13239. The [sequential runner](../Python/DSimBridge/four_tabular_feature_ablation_pilot.py) verifies the source, UE DLL, map, scenario, speed, rewards, transitions, checkpoint hashes and zero frozen updates before continuing. Holdouts remain unused. Pilot results and mechanistic interpretation will be added only from complete verified Runs.

The first protocol invocation was rejected by the existing five-episode physical-collision CLI guard *before* UE or Run_12900 started. The guard now recognizes only this separately validated ten-episode study flag; its other restrictions remain intact. No experimental Run was consumed.

## Completed bounded experiment

The frozen protocol SHA-256 is **FDB83CE0BBB3C0F0BCC9BE8DF550D2F1BAEEFFECD5502352ADEE30851C395A3F**. All study Runs recorded source Git SHA **58d192cd60c53fe8e62b8501e718ea8bfbee21bc**, UE DLL SHA-256 **FE57CCCE61A967831810727615E20060881A5AAA0931332BC506A58E2399AFF9**, map SHA-256 **7842558569847F16E67B879580BB9CCB48E78F676201FDEDDA934A9D21FC3772**, and scenario JSON SHA-256 **2C1E348B8E4C9A29E170298443029F050C404E7E219DEA1D72F7138ACF519A5A**. Every Run reported effective bot speed 400 cm/s and fixed 60 Hz paced execution.

The [source-linked model table](data/four_tabular_feature_ablation_training_models.csv), [240 natural training episodes](data/four_tabular_feature_ablation_training_episodes.csv), [240 frozen evaluations](data/four_tabular_feature_ablation_frozen_episodes.csv), [paired contrasts](data/four_tabular_feature_ablation_paired.csv), and [common protected-observation policy comparisons](data/four_tabular_feature_ablation_protected_policy.csv) were generated by the read-only [analysis script](../Python/DSimBridge/summarize_four_tabular_feature_ablation.py). Original manifests, checkpoints and traces remain under Saved/Experiments/Run_12900–12923 and Run_13000–13239. Run-level independent contract logs and incremental indexes remain under Saved/FourTabularFeatureAblationV1.

**Technical integrity PASS:** 24/24 training Runs completed ten natural episodes each, for 240 natural training episodes and **8,207** executed/finalized learning transitions. Each Run had matching method-specific update count, correct reward and episode identity, two valid checkpoint hashes and zero unexpected UE errors. All 240/240 frozen Runs had zero updates and unchanged checkpoint hashes. The runner stopped neither episode nor rollout to satisfy a quota. It checked terminal reason, exact physical speed, source, DLL, map, scenario and protocol on every Run. Independent method and decision-identity logs passed for all 264 Runs.

### Frozen GoalReached, paired by training seed

Cells show GoalReached out of five common development EpisodeSeeds at episode-10 checkpoint. All episode-0 initialized checkpoints had **0/5**. The five evaluations of one model are not five independent trained policies and sometimes share a single step-trace hash.

| Method | Training seed | A v1 | B cover | C drone | D both |
| --- | ---: | ---: | ---: | ---: | ---: |
| TD | 16020 | 0 | 0 | 0 | 0 |
| TD | 16021 | 0 | 3 | 0 | 0 |
| TD | 16022 | 2 | 1 | 0 | 0 |
| Double Q | 16020 | 5 | 0 | 0 | 0 |
| Double Q | 16021 | 0 | 5 | 0 | 0 |
| Double Q | 16022 | 0 | 1 | 0 | 0 |

Across three models per cell, TD A/B/C/D reached the goal **2/4/0/0** times out of 15 evaluations; Double Q reached **5/6/0/0**. The B-minus-A paired goal differences were TD **0, +3, −1** and Double Q **−5, +5, +1**. Thus B sometimes helped and sometimes harmed; the data do not establish reliable improvement. C and D had zero frozen goals for both methods. This demonstrates that the coarse goal-position encoding of old v2 is **not the sole observed explanation** for its poor ten-episode results: C/D keep v1's 100 cm goal bins yet failed in this pilot. It does not isolate a causal drone-feature penalty, because training trajectories and total experience changed.

Mean episode-10 frozen returns for A/B/C/D were TD **−0.246/−0.345/−0.712/−0.712** and Double Q **−0.277/+0.237/−0.805/−0.805**. Positive return must not be read as goal success: DroneCrashed rewards occur without reaching the goal. The [frozen table](data/four_tabular_feature_ablation_frozen_episodes.csv) separates GoalReached, death, crash and Timeout. None of the 120 episode-10 evaluations timed out; C/D failures were natural death or crash, with no CoverReached.

### Mechanistic observations

The variants have unequal actual experience. Across three seeds, TD A/B/C/D collected **876/1124/610/604** transitions, and Double Q collected **1258/1252/1410/1073**. Mean distinct training decision keys per model were TD **122/141/116/131** and Double Q **133/139/162/171**. In the common offline action-start replay D had 1645 distinct keys and 678 singletons, compared with A's 351 keys and 42 singletons. Added features increase sparsity, especially in the fixed scene, but the variable episode lengths prevent a clean attribution of frozen failure to sparsity alone.

B produced materially more *sampled* physical cover use at episode 10: TD A/B had **1.9/21.8 s**, Double Q A/B **2.5/8.0 s**, summed over 15 evaluation episodes per method/encoding. These estimates integrate successive TacticalSight samples capped at 0.25 s per interval; they are not continuous ground-truth exposure times. Every counted blocked sample named a BP_Cover actor. C/D had zero sampled cover time and zero CoverReached in the same evaluation set. AttackBlocked log counts were TD A/B/C/D **2/4/0/0** and Double Q **5/7/0/0**; most attack blocks named Floor_1 or visibility loss, so they are not all evidence of Hornbeam protection. Exactly one episode-10 TD B AttackBlocked named a cover actor. CoverReached and actor-specific blocking are therefore reported separately.

There are actual frozen cover-to-goal sequences. For example, [Run_13135](../Saved/Experiments/Run_13135) (Double Q B, seed 16021) reached BP_Cover, had 1.267 s of sampled BP_Cover visibility blockage, selected TowardGoal on two of three protected decisions and naturally reached the goal. Its protected step 23 had Q(goal)=0.003071, Q(cover)=0.000791 and selected TowardGoal. Runs 13136–13139 also reached cover and then the goal. Counterexamples are equally important: Double Q A seed 16020 reached 5/5 goals, while its paired B model reached 0/5; TD B seed 16022 reached 1/5 versus A's 2/5. Cover information alone did not stabilize learning.

To compare A and B on **the same recorded physical observations**, final checkpoint policies were read offline on 72 protected decision rows pooled from all four variants' frozen trajectories. They chose different greedy actions on 33 rows; 54 rows had states visited by both training models. Examples include TD seed 16022 and Double Q seed 16021 in the [protected-policy table](data/four_tabular_feature_ablation_protected_policy.csv). These rows are correlated, and some come from different trajectories; they show that the extra cover bit can change the greedy decision, not that it causes a goal outcome. The source observations are printed decimal telemetry, so near a quantization boundary the independent validator uses the documented ±0.000001 print-precision rule.

### Evaluation diversity and limits

All 24 initialized models produced one identical step-trace hash across their five development seed labels. At episode 10, four models still had one hash and twenty had five distinct hashes. A seed label therefore is not an independent physical threat realization by itself; learned policies can make the same fixed scene respond differently. Three independent training seeds are the replication unit. The observed paired differences have both signs, so neither a significance claim nor an algorithm ranking is warranted.

The sampled sight telemetry estimates cover duration but does not measure continuous line of sight. A single fixed route also cannot separate altered state information from changed visitation, action sequence and episode duration. The initial evaluation controls have a death floor, while outcomes of trained policies differ across seeds. This study tests short-budget mechanics, not convergence or generalization to other scenes.

## Research decision

1. **Preserving v1 position and adding cover:** B removed all documented exposed/protected aliases and sometimes yielded real cover-to-goal behavior. Its frozen GoalReached was not consistently better across paired seeds.
2. **Adding drone features:** C and D made drone conditions distinguishable but produced 0/15 frozen goals per method in this bounded pilot. That is an adverse empirical result, not proof that threat information is intrinsically harmful.
3. **Complexity and sparsity:** D had many more distinct and singleton keys in offline replay; the short ten-episode budget may be insufficient for such a representation. Unequal transitions and trajectories remain confounders.
4. **Extension to Episodic and SARSA:** The present effect is too unstable to justify automatically repeating a four-method matrix.
5. **Next priority:** Predeclare reproducible, physically meaningful drone-threat variation and verify effective diversity before longer training. A targeted follow-up could then test B's leave-cover behavior with more independent training seeds and measured experience. No longer run is launched or authorized by this report.

UE 5.8 Development build PASS; DSim Automation **38/38 PASS** in Saved/Logs/DSim_FeatureAblation_Automation.log. Python regression **102/102 PASS**. The original map, scenario, old encodings, historical Runs, Exports and reserved holdout seeds 19900/29900 were not changed or used.
