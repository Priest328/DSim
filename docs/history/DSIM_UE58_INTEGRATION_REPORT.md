# DSim UE 5.8 asset integration — provisional report

Date: 2026-12-11. Integration worktree: `E:\projects\ds\DSim_ue58_integrated`, branch `ue58-asset-integration`, based on `thesis-training-rc` at `158477936a7a55726216b60be4c517305094de22`. The original `E:\projects\ds\DSim` and recovery worktrees were not edited.

## Source comparison and recovery

Both projects are worktrees of one Git repository. The original is at `bf7771f3bac46172812fc1aab1563f27b400f793` (`ml-drone-automation`) with modified map, BuiltData, project/build and drone files plus unrelated untracked files. Recovery is at the SHA above, with locally modified map and BuiltData and untracked `Exports/`; its code is committed. No merge or push was performed.

The original has 1045 `Content` files (13,566,315,657 bytes); recovery had 182 files. All 178 Blueprint files, including `Content/Blueprints/Actors/BP_Cover.uasset` (SHA-256 `daeb922d4d5de6cb59e5292086aad36bbf01a65e03d132d4e1db4a32b1aee3d9`), are byte-identical between projects. All three Config files match. Neither project has a local `Plugins/` directory; `DSim.uproject` enables engine StateTree and GameplayStateTree. The missing 863 files are ignored by `Content/**` in `.gitignore`, so Git merge cannot restore them.

Before integration, the complete original `Content`, `Config`, `DSim.uproject`, Git status/HEAD and binary diff were backed up to `E:\projects\ds\DSim_ue58_backup_20261211`. File count and byte count match; backed-up map SHA-256 matches the original. The six absent directories were copied without overwriting tracked Blueprints or maps: `AD_Basic_Dances` (50), `EuropeanHornbeam` (379), `GrassMat` (44), `MSPresets` (59), `StarterContent` (280), `XenoMocap` (51). Counts and byte totals match per directory. The tree meshes include `/Game/EuropeanHornbeam/Geometry/SimpleWind/SM_EuropeanHornbeam_Field_03`.

The active integrated map is the clean Git HEAD `Content/Maps/L_TestMap.umap`, SHA-256 `39da20c57af04fb4ce983ec632b3366ba01a3b5865f5edd8b1c34fc6b063a6f7`. The original dirty map (`4796cc5449a9f5b3fdb5930ddd5dd7e2776636e339c3a9b54525a67d1a7e16c3`) and recovery dirty map (`97d8e5a47101f7fc003ffa0c51207b2d1ce470ab152f8ae1b7ffd0adc034db30`) and their BuiltData are preserved in `IntegrationVariants/`, outside Unreal `Content`. No binary conflict was resolved by guessing. This clean map is **not** byte-equivalent to the original experiment map.

## Verification

| Check | Result | Evidence |
| --- | --- | --- |
| UE 5.8 `DSimEditor Win64 Development` build | PASS | `Build.bat` succeeded in 67.08 s |
| Python regression suite | PASS | 13 tests, `unittest discover -p test_*.py` |
| `L_TestMap` load | PASS, warning | `Saved/Logs/IntegrationAutomation.log` shows map load; Recast NavMesh serialized tile-count mismatch triggers recreation |
| Agent Lifecycle, ParallelIsolation, Bridge StaleReply | PASS | `Saved/Logs/IntegrationAutomationIsolated.log` |
| Drone NavigationGeometry | FAIL | Recovery assertion after removal of test wall fails in the now-populated editor world; test assumes a clear line at world coordinates 0..1000. This needs an isolated test world or verified free coordinates. It does not by itself establish a drone navigation regression. |
| Missing mesh/material load warnings | No such warnings found in map-load log | This is weaker than inspecting every component reference. |
| BP_Cover, collision, NavMesh and physical LoS | PARTIAL / NOT VERIFIED | Blueprint binary is identical; runtime cover targets appear, but component mesh, collision responses, nav reachability and visibility trace require explicit UE inspection. |

## Runtime smoke

`Run_900` is an incomplete 1-pair diagnostic: the runner's 20 s wall timeout stopped after one episode and two executed actions. Raw files remain unchanged. `Run_901`: 1 active pair, Medium, reward v2, stable cover, `slomo 1`, **5/5 episodes and 251 executed actions**, with episode summary/telemetry/Q JSON under `Saved/Experiments/Run_901`. Cover target `BP_Cover_C_12` and one cover reward event appear in `Saved/Logs/DSim_Cpp_901.log`; this proves selection and action execution, not collision or LoS protection. `Run_902` used two active pairs with the same settings, but reached only **5/5 episodes on Arena_00 and 4/5 on Arena_01**, 389 executed actions total, before the runner's 240 s wall timeout. It is an incomplete run, not a passed two-pair smoke. Its raw files are under `Saved/Experiments/Run_902`, with `Saved/Logs/DSim_Cpp_902.log`.

## Decision and next steps

**NOT READY for final RL experiments or transfer back to the original directory.** Resolve the map variant by inspecting both maps in UE, confirm BP_Cover mesh/material/collision and visibility trace, verify NavMesh and per-arena cover placement, fix the geometry test's world assumption, then rerun automation and short smoke. Keep the recovered assets at their original `/Game/...` paths. Do not copy the integrated result into the original dirty worktree until these gates pass. Existing Python Bridge, PPO code, telemetry and performance metrics are retained from the current `thesis-training-rc` HEAD; no training was started.
