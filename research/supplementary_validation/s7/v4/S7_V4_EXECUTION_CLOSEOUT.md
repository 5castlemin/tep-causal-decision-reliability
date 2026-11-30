# Research 3.3 v4 execution closeout

## Final status

**`RESEARCH_3_3_PARTIAL`**. The corrected 98-node DRF fit and 512-row training frame completed. The outcome-blind feasibility pilot reached its cumulative 900-second stage cap before the six-G0 pilot finished. Gate 1 therefore did not pass; the 400-G0 production recommendation, recommendation seal, intervention evaluation, response generation, bootstrap, and final outcome analysis were not started.

This run is a corrected technical execution. It does not resume or overwrite the old v1/v2 attempts. No external tracking-loss result was produced.

## Completed initialization

The pinned `causalAssembly` 1.2.1 source at `8da3729e6383f0e1cbe7740bb6ab7ac4977ac7f9` supplied the 98-node, 485-directed-edge graph and 500-row observational data. Under the locked 2,000-tree, `min_node_size=15`, `FourierMMD` settings, v4 fitted all 98 nodes with fit seed `2026112807` and generated the 512-row training frame with seed `2026112808`.

The initialization runner took 2,973.13 seconds; the supervisor recorded 2,977.0 seconds against the 3,600-second stage cap. Peak process-tree RSS was 804,466,688 bytes, below the 4-GiB limit. The node model archive occupied 148,792,297 bytes at stage exit. The fit manifest, model archive, raw training CSV, and numeric training matrix are hash-locked in [S7_V4_EXECUTION_RESULTS.json](S7_V4_EXECUTION_RESULTS.json).

The existing Windows R locale warnings appeared during startup. The R/DRF work completed; the v4 three-node exactness and process-reload fixture, hard-do adapter check, and manifest tamper rejection passed.

## Pilot attempts

Pilot attempt 01 stopped after 4.094 seconds because the frozen v2 recommendation stage used pandas' default CSV float parser, which did not recreate the sealed numeric hash. It completed 0 G0 and 0 recommendations. No evaluator ran. Its private run directory is preserved as a failed technical attempt.

The v4 adapter then applied pandas' `float_precision="round_trip"` only when reading the hash-locked training CSV. A targeted regression test confirmed bitwise float64 recovery. The raw and numeric hashes in pilot attempt 02 then matched the generator seal, and the pilot reloaded the same model archive in a separate process without refitting DRF.

Attempt 02 completed three Station2 G0 units and 180/360 recommendations. It completed no Station3 G0 unit before the pilot cap. The supervisor terminated the process tree at 897.766 seconds in this attempt; including the 4.094-second first attempt, pilot-stage cumulative elapsed was 901.860 seconds, 1.860 seconds over the nominal cap due to the two-second polling interval. Peak process-tree RSS was 279,990,272 bytes. The three completed G0 checkpoints are durable; no complete six-G0 recommendation manifest exists.

## Gate decision and remaining work

The pilot did not establish that the locked full workload is feasible within the remaining 10,521.14 seconds. The pilot stage budget is exhausted, so production is not authorized by the execution gate. The shared cumulative ledger remains at 3,878.86 seconds and must not be reset. No response data, recommendation outcome evaluation, or bootstrap was created. The public aggregate resource report is [S7_V4_RESOURCE_REPORT.json](S7_V4_RESOURCE_REPORT.json).

The pilot completed three Station2 units but did not complete a Station3 unit within the cap. Because the first Station3 unit was incomplete, these counts do not estimate a reliable per-unit Station3 cost or establish a task-size effect. This is an execution-feasibility observation only—not a policy performance contrast. No design, policy, seed, or cap was changed to force continuation.

The final status remains **`RESEARCH_3_3_PARTIAL`**, not completed with limitations. The old v1/v2 records and the v4 attempt-01 failure are retained. Private model/training/checkpoint records remain outside Git; the public repository contains only code, contracts, tests, hashes, and aggregate status.

## Verification and GitHub

- v4 focused tests after the float round-trip fix: 21 passed; latest exact-head GitHub Actions also succeeded.
- Latest exact-head GitHub Actions: workflow run `46417605008`, success on commit `90c9d56038f4318e61f87d2400e297830db6b04d`.
- Execution lock code revision: `3d68788384fde56e10bd62e44fc58c32aac6e4e6`; v4.1 pilot and production locks were verified against the pinned source and contracts before the pilot retry.
- Main, `final-research-v1.1.1`, and the frozen final report were not changed.

Private run artifacts remain on the original research device. Their 214-file SHA-256 manifest is stored beside the private run ledger and has been re-read and verified (manifest SHA-256 `bddf24d886cdb9b432deddf72911f8844cf3dd55bbad0f4a11345c1462e2295b`). This is a same-device integrity record, not an off-device backup.

