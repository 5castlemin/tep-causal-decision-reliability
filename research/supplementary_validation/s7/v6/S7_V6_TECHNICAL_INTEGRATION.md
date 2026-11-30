# S7 v6 technical integration note

The v6 execution reuses the v5 acceleration and adds one bounded-memory behavior: at each G0 boundary, disposable maximum-budget trajectory caches are cleared. They contain only trajectories keyed by the previous G0 graph and cannot be reused by the next independently corrupted G0. Fixed-reference caches, bounded ancestor/metric caches, and the runner's graph learner cache are not altered. This changes cache residency and recomputation only; no selector, candidate order, seed, graph, action, or evaluator rule changes.

The v6 regression suite reruns the v5 structural and trajectory exactness fixtures and includes an explicit G0-boundary eviction test. The three v4 Station2 checkpoints remain the locked production adapter replay reference. The sealed v4 DRF archive/training frame and v5 six-G0 recommendation pilot are referenced by hash; neither is modified or regenerated.

The production contract retains the v4 scientific settings and changes only run/attempt identity and the explicitly approved cumulative wall cap from 14,400 to 28,800 seconds. The cumulative resource ledger remains shared, so its prior 3,938.188 seconds are inherited. RSS remains 4 GiB and response sampling remains serial.
