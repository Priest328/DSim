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
