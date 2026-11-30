# S7 v4 execution plan

## Run classification

The old S7 v1/v2 attempts remain historical failures and are not resumed. v4 is a corrected, separately identified execution using the already approved scientific design. It reuses one verified 98-node fitted DGP and 512-row training frame across pilot, production recommendation, and evaluation.

## Immutable execution stages

1. `INITIALIZATION`: fit 98 nodes once using fit seed `2026112807`; save RDS/KDE node artifacts and RNG checkpoints; generate 512 training rows using seed `2026112808`; validate and seal fit and training manifests.
2. `FEASIBILITY_PILOT`: 3 G0 per task, separate pilot seed namespace, 12 policies × B=0–4, maximum 900 seconds, no outcomes/evaluator.
3. `PRODUCTION_RECOMMENDATION`: 200 G0 per task, original production seed namespace, 24,000 recommendations, durable per-G0 checkpoints and resume.
4. `RECOMMENDATION_SEAL`: verify the exact complete grid, costs, actions, checkpoint hashes, and recommendation manifest before any response sampling.
5. `INTERVENTION_EVALUATION`: only after the complete seal, generate 50,000 shared action responses, reloading the same sealed model archive without refitting.
6. `BOOTSTRAP` and `FINAL_ANALYSIS`: 10,000 replicates and the locked station-wise contrasts.

## Approved limits

- Initial DRF initialization: at most 3,600 seconds.
- Outcome-blind recommendation pilot: at most 900 seconds.
- Entire new attempt, including initialization, training generation, pilot, production, evaluation and bootstrap: at most 14,400 cumulative wall seconds.
- Aggregate process-tree RSS: at most 4 GiB.
- Parallel response sampling: 1.

The v4 durable ledger accumulates prior elapsed time across process restarts. A stage cap or total cap stops the process tree and preserves verified checkpoints. The 3-node fixture does not justify claiming that full-line initialization will fit its cap; the run will be measured directly.

## Resource and artifact separation

Private fitted models, training records, G0 checkpoints, recommendation ledgers, and response vectors belong in a new external run root under `C:\DAT_RESEARCH\research-s7\runs\s7-causalassembly-two-station-tasks-20261130-v4`. Existing attempts must not be overwritten. Public Git may contain code, locked contracts, reports, hashes, and aggregate results only.

The 98-node initialization must complete and its archive must reload/hash-verify in a separate process before the pilot. The pilot must finish and leave sufficient measured cumulative budget for the remaining locked workload before production starts. The production recommendation must be complete and sealed before intervention evaluation.

