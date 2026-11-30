# S7 v6 Production Execution Closeout

## Status

`RESEARCH_3_3_COMPLETED_WITH_LIMITATIONS`

Recommendation, response generation, result aggregation, and the three 10,000-replicate uncertainty analyses completed. Operational telemetry is incomplete because the v4 supervisor crashed during intervention evaluation.

## Completed units

- 98/98 DRF node artifacts and the existing 512-row training frame were reused from the verified v4 archive; no refit occurred.
- Production recommendations: 400/400 G0 and 24,000/24,000 policy-budget rows. The recommendation seal SHA-256 is recorded in `outputs/execution_manifest.json`.
- Response vectors: 10/10, each with 5,000 rows, 50,000 total. All ten `.npy` hashes match the private durable progress manifest.
- Aggregation: 120 policy-budget rows; 50 paired contrast rows; 50 uncertainty rows; two opportunity-summary rows.
- Each uncertainty row reports 10,000 bootstrap replicates for G0-only, action-MC-only, and two-source paired intervals.
- Public aggregate artifacts are hash-listed in `outputs/S7_V6_PUBLIC_INTEGRITY_MANIFEST.json`. The private run has a 420-file SHA-256 manifest at the run root; all 420 listed files verified with zero mismatches. That manifest and the raw artifacts remain local/private.

## Resource and supervisor event

The supervisor failed to replace `supervisor_heartbeat.json` with `PermissionError` at approximately 3,633 seconds into evaluation. The runner child remained alive and continued. We tracked its process and durable response checkpoints directly. It finished all ten vectors and wrote the aggregate result files. No evaluator work began until the complete recommendation manifest had been sealed.

The inherited cumulative use was 6,740.204 seconds. Evaluation is estimated at 9,692 seconds from the stage start and final result-file timestamp, for about 16,432 seconds total against the approved 28,800-second cap. The total is below the cap, but exact final supervisor telemetry and the runner exit code were not captured.

The supervisor had recorded a peak process-tree RSS of 1,008,361,472 bytes before failing. Subsequent manual samples of the runner were approximately 0.83–0.99 GB, with no observed breach of the 4 GiB cap. A continuous final peak measurement is unavailable, so RSS compliance is observational rather than fully telemetry-verified. Details are in `S7_V6_RESOURCE_REPORT.json`.

## Scientific result summary

At B=2, gamma=0, Station2's S0−M4 difference was −0.002560 (G0-only 95% CI [−0.004610, −0.000516]; two-source 95% CI [−0.008144, 0.001136]). Station3's difference was +0.113686 (G0-only [0.038921, 0.204722]; two-source [0.039858, 0.205060]). Thus the observed contrast differs by task stratum; do not pool it into one effect.

At the same budget, Graph-free had lower mean tracking loss than M4 in both strata. Its two-source M4−Graph-free interval included zero for Station2 and was positive for Station3. Station3's T5−M4 two-source interval included zero; Full T−M4 was negative with a two-source interval below zero. These are pointwise estimates, not multiplicity-adjusted confirmation. Full tables are in `outputs/`.

Station2 had mean 0.565 legal M4 candidates, with 114/200 G0 having none. Station3 had mean 11.445, with at least two candidates in all 200 G0. The two tasks share one DGP and are not independent external environments.

## Interpretation limits

This is conditional semisynthetic evidence from one causalAssembly DGP. It does not establish physical intervention effects in a manufacturing line, generalization across independent plants, monetary repair costs, or deployment economics. Tracking loss is not combined with analytic regret from the internal SCM studies. The result does not alter earlier S7 attempts, the final report, main, or release tags.
