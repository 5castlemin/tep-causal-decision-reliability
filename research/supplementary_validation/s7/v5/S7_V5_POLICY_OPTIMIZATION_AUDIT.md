# S7 v5 policy acceleration: technical audit

## Scope and preserved inputs

This version accelerates the outcome-blind recommendation stage only. It reuses the sealed v4 98-node DRF archive and 512-row training frame; it does not refit the DGP, generate intervention outcomes, change the task, alter a policy definition, or change the G0 seed namespace. Frozen v1-v4 code, contracts, results, and private checkpoints remain unchanged.

The v4 private artifact manifest was re-read before v5 work: 214/214 file hashes matched manifest SHA-256 `bddf24d886cdb9b432deddf72911f8844cf3dd55bbad0f4a11345c1462e2295b`. The fit manifest, model archive, raw training CSV, and numeric training hashes also match the public v4 execution record. The isolated Research S5 runtime was reused (Python 3.11.15, R 4.5.3, DRF 1.3.1, rpy2 3.6.2, NumPy 2.2.6, Pandas 2.3.1, NetworkX 3.4.2). No new DRF fit is permitted.

## Bottleneck hypothesis

The v2 recommendation loop already caches task-zone results and unique graph learners. However, T5 and Full-T recommendation call the S3 greedy selector across every budget. That selector repeatedly rebuilds fixed reference `structural_sets`, including all directed simple action-target paths and unpruned undirected simple paths, for each candidate and step. The v4 attempt data do not contain function-level timing, so this is a code-derived bottleneck hypothesis, not a measured explanation of the incomplete Station3 unit.

## v5 exact optimizations

`s7_policy_acceleration_v5.py` is an S7-only adapter; frozen `policy_engine.py`, `s3_analysis.py`, and v2/v4 runners are not edited.

- Fixed reference task structure is cached by reference graph hash, action, target, and configuration.
- Directed causal-path edges are computed by forward and reverse reachability rather than enumerating every simple directed path.
- Open backdoor path traversal retains the legacy simple-path/collider rule and prunes prefixes using reverse reachability in the edge-state graph.
- Ancestor closures and graph metrics are cached by graph hash and task/configuration identity.
- The six `policy_engine.run` policies (S0, M1-M4, Full Greedy), the two S3-guided policies (T5 and Full T), and the two custom M4 policies (Random and Type-ranked) reuse one B=4 trajectory to supply B=0-4 prefixes. This optimization is enabled only for the locked unit edit costs and unchanged budget-independent selectors. Random M4 retains its existing per-task RNG reset and ordering.
- The selected learner action cache in v2 remains intact. Calls, cumulative elapsed time, cache hits, and avoided trajectory runs are durably profiled during the pilot.

## Exactness conditions and tests

Before production use, v5 compares optimized reference sets against the legacy S3 implementation over all 64 four-node ordered DAGs and a fixture with intermediate nodes outside the task-zone induced subgraph. It also compares per-budget edit logs, final graph hashes, costs, unused budget, S3 greedy trajectories, and Random/Type-ranked M4 trajectories on a multi-error DAG. Test details are in `S7_V5_EXACTNESS_TEST_RESULTS.json`.

The pre-execution focused suite passed 28 tests under the existing S5 Python/R environment. This does not replace the required exact replay against the 180 v4 Station2 recommendation rows. Any difference in a locked policy output blocks Gate 1.

## Resource and inference boundary

The v5 pilot contract keeps the original six G0, 12 policies, B=0-4, 360 recommendation grid, and outcome-blind boundary. Its cumulative pilot stage allowance is 1,800 seconds including v4's 901.86 seconds (898.14 seconds newly available); the whole-run cap remains 14,400 seconds and process-tree RSS remains 4 GiB. The existing shared cumulative resource ledger is not reset. No evaluator may run during or before pilot completion.

This audit makes no policy-performance, external tracking-loss, or Station-level causal claim. Gate 1 and full production remain pending actual runtime and exactness results.
