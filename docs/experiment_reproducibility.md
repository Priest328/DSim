# Experiment reproducibility

Project: `E:\projects\ds\DSim_ue58_integrated`; UE 5.8 Development Editor; map `Content/Maps/L_TestMap.umap`, SHA-256 `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`.

New diagnostics Run_6200–6203, 6210, 6220 and 6221 retain `manifest.json`, raw summary/telemetry, UE logs and `source_snapshot.zip` (dirty source and patch). Inspect each manifest's full Git SHA, command, seeds, map hash and source snapshot digest. Do not reproduce an old run by replacing its artifacts. Choose a fresh RunId and preserve the original.

Commands from project root:

```powershell
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_runtime_probe.py execute --arenas 3 --total 4 --run-id <new-id> --policy TowardGoal --time-scale 1
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/parallel_benchmark.py --config Python/DSimBridge/configs/parallel_benchmark_v2.json --repeats 3 --dry-run execute
uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/ppo_smoke.py --help
uv run --with-requirements Python/DSimBridge/requirements.txt python -m unittest discover -s Python/DSimBridge -p 'test_*.py'
```

The 45-case matrix is proposed only. Current `L_TestMap` has four configured pairs; 8/16 need an isolated, validated map. The v2 benchmark runtime gate is intentionally unsatisfied, so full execute remains blocked until each configuration is certified. x5/x10 are distinct physical regimes. Historical Run_016, Run_1300 and Run_2101 have different sources or scenarios and must not be pooled.

A university GitLab publication bundle should contain tracked source, pinned config, run manifests and raw CSV/JSON/logs, map hash or licensed map assets, source snapshots for dirty runs, coverage reports, and this documentation. No GitLab remote was modified or pushed.

The new equal-episode diagnostic is Run_6230 (1 arena), Run_6231 (2), and Run_6232 (4); all x1 and four episodes. The three run manifests include commands and source snapshots; use new RunIds for reproduction. Their combined derived table is `Saved/ReliabilityValidation/equal_episode_diagnostic.csv`. Different action counts prevent a causal speedup interpretation.
