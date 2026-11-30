# S7 v5 execution plan

1. Validate the existing v4 private manifest and four published model/training hashes; do not refit DRF.
2. Freeze `RESEARCH_S7_PILOT_CONTRACT_V5.json` and the v5 code hashes in a new execution lock. Keep the shared v4 cumulative ledger and use the already approved 1,800-second cumulative pilot allowance, 14,400-second total cap, and 4-GiB process-tree cap.
3. Run the v5 recommendation adapter against the same six pilot G0 seeds and same 12 policies × B=0-4. It reloads the sealed model archive and exact-round-trip training CSV.
4. Compare the three Station2 checkpoint recommendation rows (180 total) to the v4 checkpoints: G0 and recommended graph hashes, actions, edit counts, unused budgets, policy IDs, and budget keys.
5. Allow no outcome/evaluator access. Stop at the cumulative pilot or total cap and retain durable checkpoints/profile.
6. Pass Gate 1 only if all six G0 and 360 recommendations validate and measured production recommendation plus evaluation/bootstrap workload is credibly inside the remaining total cap. Otherwise retain `RESEARCH_3_3_PARTIAL`; do not start production.

The private run root is a new v5 child under the existing S7 run archive. This isolates attempt outputs while the v4 resource ledger carries cumulative time forward. Private data stay outside Git. Public artifacts are code, contracts, test evidence, aggregate profiling, hashes, and closeout status.
