# S7 v5 policy acceleration: technical audit

## Scope and preserved inputs

This version accelerates the outcome-blind recommendation stage only. It reuses the sealed v4 98-node DRF archive and 512-row training frame; it does not refit the DGP, generate intervention outcomes, change the task, alter a policy definition, or change the G0 seed namespace. Frozen v1-v4 code, contracts, results, and private checkpoints remain unchanged.

The v4 private artifact manifest was re-read before v5 work: 214/214 file hashes matched manifest SHA-256 `bddf24d886cdb9b432deddf72911f8844cf3dd55bbad0f4a11345c1462e2295b`. The fit manifest, model archive, raw training CSV, and numeric training hashes also match the public v4 execution record. The isolated Research S5 runtime was reused. No new DRF fit was performed.

## Optimizations and exactness

- Fixed reference task structure is cached by reference graph hash, action, target, and configuration.
- Directed causal-path edges use forward/reverse reachability.
- Open backdoor traversal preserves the legacy simple-path/collider rule and prunes prefixes using reverse reachability.
- Ancestor closures and graph metrics are cached by graph hash and task/configuration identity.
- The ten trajectory-based selectors reuse the maximum unit-cost B=4 trajectory for B=0-4 prefixes. Random M4 retains its existing per-task RNG reset and ordering.
- Graph learner caching remains intact. Function calls, elapsed time, cache hits, and avoided trajectories are recorded.

The focused suite passed 28/28 tests, including 64 ordered four-node DAG cases, off-task intermediate ancestry, and policy-trajectory equivalence. Replay against the persisted v4 Station2 pilot passed exactly for all 180 recommendation rows. Fields checked: G0 identity/seed/hash, policy, budget, selected graph hash, action, edit count, and unused budget.

## Measured pilot profile

Six G0 and 360 recommendations completed in 59.328 seconds (9.888 seconds/G0 mean). Peak process-tree RSS was 541,040,640 bytes. Structural reference-set cache: 487 hits / 1 miss. Ancestor cache: 1,257 / 207. Metric cache: 12,256 / 7,892. Trajectory cache: 228 hits, avoiding 228 repeated trajectory runs.

Largest profiled cumulative function timings were `pe.metrics` 37.128 seconds across 20,148 calls, `pe.graph_hash` 31.505 seconds across 51,575 calls, and `pe.run` 38.658 seconds across 180 calls (nested timings overlap and must not be summed). The S3 structural-set calculation took 0.319 seconds over 488 calls. Station-specific stage timings were not separately persisted.

## Resource and outcome boundary

Pilot cumulative use is 961.188/1,800 seconds including v4; total cumulative wall is 3,938.188/14,400 seconds; peak RSS is below 4 GiB. The v5 recommendation manifest content SHA-256 is `912b8c7c1b4d3b8a20b3589a78dd7fc96df153239fe519a65b55527bb5ea2807`; no evaluator outcomes were read.

The six-G0 pilot establishes recommendation-stage feasibility at pilot scale only. Whole-workload feasibility was not established within the remaining wall cap, so production recommendation, intervention evaluation, and bootstrap were not run. See `S7_V5_FEASIBILITY_REPORT.md` and `S7_V5_EXECUTION_CLOSEOUT.md`.
