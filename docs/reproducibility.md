# Reproducibility

Historical raw runs and the final audit archive remain under `Saved/`, outside Git. Keep `DSim_Thesis_Final_Experiments.zip` with the thesis. It contains original CSV/JSON, checkpoints, logs, file hashes and the dirty source snapshot used for benchmark Runs 3000?3002. Original manifests retain Git SHA `21f95853e0e336aca339336e8bf26a6c316b094d` and their uncommitted-source hashes; a later commit must not replace that provenance.

The final map SHA-256 is `7842558569847f16e67b879580bb9ccb48e78f676201fdedda934a9d21fc3772`. External asset dependencies are listed under `assets/`; do not overwrite modern Blueprints with old project variants.

Benchmark: one repeat of 100 total episodes for each of 1, 2 and 4 concurrent arenas. Config is `Python/DSimBridge/configs/parallel_benchmark_v1.json`. Seed interleave is `base + ((episode_id - 1) * active_count + ordinal) * 7919`; training streams use `base XOR (0x4D595DF4 + pair_index * 131)`. Physics is not bitwise reproducible. Arena cover signatures match within 2 cm plus numerical tolerance; full NavMesh paths were validated. Inactive drones can emit StateTree startup errors in 1/2-arena modes; completed active-pair counters are separately validated.

Run_1300 used the quality-training configuration (25 lanes); benchmark uses 5 lanes. Do not equate tabular episode budgets with PPO transition budgets. Run_016 is historical and has one conflicting duplicate for Arena_00/Episode_1; preserve both raw rows and disclose the ambiguity.

Coverage is scoped to the historical measured Python modules and dates in `history/THESIS_COVERAGE_SUMMARY.md`; there is no measured C++ coverage or supported 80% overall claim. Successful functional tests are not a code-coverage percentage.

A benchmark status/report reads stored completed results independently of today's rebuilt DLL. Starting a new run still checks the current runtime against the evidence gate. Documentation-only descendant commits can reuse identical runtime fingerprints; a rebuild or source change that changes a recorded fingerprint requires revalidation, not editing historical evidence.
