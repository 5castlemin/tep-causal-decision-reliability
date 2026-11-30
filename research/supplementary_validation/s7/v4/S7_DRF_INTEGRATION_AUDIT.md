# S7 v4 DRF integration audit

Status: **technical fixture passed; full-line run not started**.

This v4 integration preserves v1/v2/v3 and delegates policy, recommendation sealing, evaluation, and aggregation behavior to the unchanged v2 runner. It adds a shared, resumable DRF archive and a resource supervisor that carries cumulative elapsed time across stages and restarts.

## Verified

- Three-node checkpoint fixture matches pinned `causalAssembly` `fit_drf` under the same fit parameters and seed.
- Interrupted and uninterrupted checkpoint paths produce the same training sample; conditional DRF predictions/samples remain equal after RDS reload.
- A separate Python process restores the RDS artifact without changing the sealed fit manifest.
- The hard-do adapter accepts the disk-backed mechanisms.
- Shared generator reload performs no DRF refit and validates fit-manifest, archive, training CSV, and numeric-frame hashes.
- A modified fit-manifest seal is rejected. Checkpoint interruption tests quarantine partial/orphan/corrupt suffix artifacts and resume only from the verified prefix.
- Focused regression suite: 23 tests passed. Python compilation and `git diff --check` passed.
- The fixture used a technical 128-row subset from the pinned public source only. It generated no study G0s, recommendations, intervention responses, or S7 outcome results.

Runtime startup produced Windows R locale warnings (`LC_*` UTF-8 locale unavailable); the tested R operations completed and exactness checks passed. These warnings are recorded and do not establish a full-run runtime estimate.

## Limits before production

- No 98-node model has yet been fitted under v4. Three-node timings are not extrapolated as a reliable full-line estimate.
- Pilot and production remain gated on the full 98-node fit, verified model archive, locked contracts, exact-HEAD CI, and the outcome-blind pilot resource assessment.
- No evaluator may run before the complete 24,000-row recommendation grid is validated and sealed.
- The original scientific population, graph, seeds, 12 policies, B=0–4, 50,000 response rows, and 10,000 bootstrap replicates remain unchanged.
- The production run remains conditional on the cumulative 14,400-second and 4-GiB limits; no retry may reset cumulative time.

