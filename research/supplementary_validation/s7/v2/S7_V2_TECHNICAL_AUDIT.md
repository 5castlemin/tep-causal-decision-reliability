# Research 3.3 (legacy S7) v2 Technical Audit

**Status: GATE_0_REVISION_REQUIRED_AFTER_PILOT_PREFLIGHT_FAILURE.** Commit `1c2d63a` passed GitHub Actions run #442, but the first isolated pilot attempt exposed a Python script-import path defect before the DRF fit. The fix is in the current revision and needs fresh exact-HEAD CI before the pilot can resume. No pilot G0, training frame, recommendation, intervention response, or outcome evaluation was generated.

## Corrections and exactness

- The v2 runner uses the separately versioned `task_zone_v2.py`; the frozen v1 policy engine and runner are unchanged. Reachability/backdoor logic is installed through the policy-engine task-zone call path, and task-zone results are cached by true-graph hash and task endpoints.
- On every 4-node DAG, v2 was compared with the frozen task-zone function. The focused exhaustive suite passed (over 4,000 task queries), including unresolved-edge fixtures. The actual 98-node/485-directed-edge source graph was compared with the independent collider-pruned reference traversal: Station2 matched 4 edge pairs/4 nodes and Station3 matched 49 edge pairs/22 nodes.
- The v1 runner supplied canonical unordered pair keys to the graph learner. V2 extracts oriented edge values and excludes `UNRES`. A regression exercised the actual Ridge recommendation fit on `Z→A→Y` where lexical ordering conflicts with direction, and matched the direct learner recommendation.
- V2 retains the 12 locked policies and five budgets, but computes only the six catalog metric policies actually included in the contract. The four unused catalog subsets are not evaluated. This is an execution elision; the six retained policies' metric definitions, tie-breaks, costs, and candidate universe are unchanged.
- The pinned S3 greedy selector and S6 v6 policy-matrix selector were compared: both use positive T-gain threshold `1e-12`, unrestricted M4 secondary tie-break within the tied positive-T set, canonical pair/operation ordering, and Frozen M4 fallback. The S6 Development type priority is `REV → FN → UNRES → FP`, matching the v1 S7 type-ranked rule. S6 validates only B=1; v2 B=2–4 trajectories are the already-defined S3 dynamic greedy trajectory and are not claimed to be S6 replay equivalence.
- Per-G0 checkpoints bind run, attempt context via run ID, execution commit, contract, training frame, station, G0 ID, seed, graph hash, all 60 policy-budget rows and content hash. Resume validates completed units and deterministically verifies an orphaned training CSV. Response vectors are written atomically, hashed, and resumable only after matching the fixed seed; evaluation is blocked unless all expected G0 and recommendation rows are durably sealed.
- The feasibility pilot is explicitly evaluator-ineligible. Evaluation outputs use valid CSV serialization and idempotent content checks. The small recommendation-seal-evaluation fixture covers output row counts and bootstrap plumbing.

## Training and environment

The existing S7/D runtime was reused: Python 3.11.15, NumPy 2.2.6, pandas 2.3.1, NetworkX 3.4.2, rpy2 3.6.2, R 4.5.3, and DRF 1.3.1. A smoke fit using the source DGP's 2,000-tree setting passed. An initial 20-tree smoke was invalid because causalAssembly's default group size became zero; the test was corrected to the frozen DGP setting, without changing production settings.

The v2 execution is bound to the pinned causalAssembly source commit `8da3729e6383f0e1cbe7740bb6ab7ac4977ac7f9` and public source hashes. Training CSV serialization uses 17 significant digits and its numeric round-trip is checked.

## Tests and limitations

The v2 focused suite and old task-zone suite passed (9 tests at the last full focused run). The repository-wide Windows run discovered 494 tests but had 8 errors/failures: six due to missing `jsonschema` in the S7-specific runtime, one due to the repository's Research 4 frozen dependency fingerprint differing from the S7 runtime, and one Windows CRLF/hash mismatch in a frozen JSONL artifact. No frozen file or validator was changed. The official GitHub Actions run on the committed v2 code is still required before Gate 0 is called passed.

Previously reported full-graph feasibility times of 0.7613 seconds and 1.474 seconds remain measurements with different reported scopes and are not reconciled here. The current v2 comparison took about 0.36 seconds across the two task calculations in this local run; it does not represent end-to-end recommendation runtime.

The frozen v1 runner's historical execution ended with 0 persisted G0 and 0 recommendations; its final cap/exit telemetry was unavailable. V2 is a corrected execution, not a continuation or exact recovery of that unpersisted run. The causalAssembly graph remains one shared DGP for two task strata, not two independent manufacturing environments.

The first v2 pilot process failed before entering `recommendation_stage`: direct script execution had not put the repository root on `sys.path`, so importing the repository's `research` package failed. The supervisor recorded 2.03 seconds, 0 completed G0, 0 recommendations, 4,370,432 bytes peak sampled RSS, and exit code 1; this was not a cap stop. The private resource report is retained externally and its SHA-256 is recorded in `S7_V2_GATE1_ATTEMPT_HISTORY.json`. The correction explicitly adds the repository root to the runner import path. The failed attempt's run directory will not be reused.

