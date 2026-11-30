# S7 v5 feasibility report

## Decision

The six-G0 outcome-blind recommendation pilot passed, including exact replay of the 180 persisted v4 Station2 recommendations. The overall Gate 1 production-feasibility condition did **not** pass: available evidence does not support completing recommendation, intervention sampling, and bootstrap within the remaining cumulative wall cap. Production was therefore not started. Research 3.3 remains `RESEARCH_3_3_PARTIAL`.

## Measured v5 pilot

- 6/6 pilot G0 completed: Station2 3, Station3 3.
- 360/360 recommendations completed (12 policies × five budgets per G0).
- Elapsed recommendation stage: 59.328 seconds; mean 9.888 seconds/G0.
- Peak process-tree RSS: 541,040,640 bytes, below the 4-GiB cap.
- Cumulative wall at pilot end: 3,938.188/14,400 seconds; 10,461.812 seconds remained.
- Cumulative pilot-stage use: 961.188/1,800 seconds, including v4; 838.812 seconds remained in that stage allowance.
- Recommendation content SHA-256: `912b8c7c1b4d3b8a20b3589a78dd7fc96df153239fe519a65b55527bb5ea2807`.
- Evaluator outcomes were not read; no intervention response or tracking loss was generated.

The 180 v4 Station2 rows (three G0 × 60 policy-budget rows) matched v5 exactly on G0 identity/seed/hash, policy and budget, selected graph hash, action, edit count, and unused budget.

## Whole-workload resource feasibility

A linear recommendation projection from the measured six-G0 pilot gives about 3,955 seconds for 400 G0, before additional overhead. The remaining total wall budget after that projection would be about 6,507 seconds for response generation, evaluation, and 10,000 bootstrap replicates.

The closest existing runtime reference located is the same Research S5 Python/R/DRF stack: its 6-node Station1 evaluation stage took 373.297 seconds for 25,000 action-response rows. A simple node-count × response-row arithmetic extrapolation to S7's 98 nodes and 50,000 rows is about 12,188 seconds for the evaluation stage alone. This is not a measured S7 estimate: S5 is a different DGP, and the extrapolation ignores model-specific conditional sampling costs, evaluation overhead, and bootstrap. It is presented only as a conservative feasibility warning. Even this proxy exceeds the time remaining after the recommendation projection.

No S7 intervention response or bootstrap timing was measured. Because the 14,400-second cumulative cap cannot be credibly shown to cover the complete locked workload, Gate 1 as a whole is not passed. No resource cap was enlarged and no production work was launched.

## Interpretation and next-state boundary

The acceleration resolved the measured pilot-scale recommendation burden. It does not establish total-workload feasibility. The old v4 DRF archive and training data were reused unchanged; no refit or new DGP was performed. There is no external performance result. Existing results and the v5 pilot remain preserved for a separately authorized resource-contract decision; this report does not initiate further experimentation.
