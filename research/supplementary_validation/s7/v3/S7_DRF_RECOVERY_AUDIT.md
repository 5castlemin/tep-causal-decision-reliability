# Research 3.3 DRF recovery audit

## Finding

The prior S7 Gate 1 attempt stopped during DRF initialization at its fixed 900-second cumulative wall cap. It recorded zero completed G0s and zero recommendations. This is an initialization-time resource limitation; it is not evidence of memory-cap termination, policy failure, or recommendation-stage failure. The recorded peak RSS was 3,673,559,040 of 4,294,967,296 bytes, and no child process remained after supervisor exit.

## Existing artifact recovery

The targeted same-workspace inspection found no reusable S7 fitted DRF, RDS/RData, KDE, fit-state, or training frame in the preserved S7 private attempt roots. Attempt 02 retained only a resource report and heartbeat. Attempt 03 retained `resource_report.json`, `run_state.json`, and `supervisor_heartbeat.json`; its state was `INITIALIZING`, with no model or training output.

The specified historical S7 training CSV digest, `833c7dbac00a29f896d1fb433d90ff971c412702fe90495a2de5f5e535917245`, was not found among the inspected local Research D CSVs. The present `research-d-semisen-reproduction-02/training.csv` is a different artifact: SHA-256 `dfc77931debb528db05defaf8302198048a04337d2d20a95ab51e5b1685a7094`. It is not substituted for S7 training data. The available Research D outputs and their training frame do not establish S7 fit settings, graph identity, or RNG state.

No fitted S7 model was recovered. A training CSV alone would not restore conditional DRF fits or root KDE objects. The earlier training CSV and any corresponding RNG/model state remain unavailable in the inspected locations; no claim of recovery is made.

## Pinned source behavior

The pinned `causalAssembly/causalAssembly/drf_fitting.py` implementation iterates `graph.nodes` in order. For each node, it fits a SciPy `gaussian_kde` when the parent list is empty; otherwise it instantiates `DRF(min_node_size=15, num_trees=2000, splitting_rule="FourierMMD")`, passes `data[parents]` and the response in source order, and stores the returned mechanism in a Python dictionary. The upstream helper itself returns only after the full dictionary is assembled. Re-entering it repeats completed node fits.

The v3 recovery implementation writes each node model before continuing, records graph/node/parent/training/source identity and post-node R `.Random.seed`, and restores that state when resuming. Conditional fits use R `saveRDS`/`readRDS` under the pinned rpy2 conversion context; root KDE objects use Python pickle. A disk-backed mapping exposes lightweight conditional-mechanism handles and reads one RDS object only when its sampler call is made. The fitter also releases each just-fitted wrapper before continuing. Original node and parent orders and locked fit parameters are retained. v1/v2 runner, contract, lock, and historical outputs are unchanged.

## Verification performed

- Four isolated unit tests passed: ordered node checkpoint records, interrupted-prefix resume with saved RNG, no refit on completed archive reload, changed-input rejection, and R RNG continuity between conditional nodes.
- A bounded runtime smoke on a three-node chain reused 128 rows from the pinned public causalAssembly sample. It used the locked 2,000-tree DRF settings, interrupted after the conditional `Dev_Y` model was durably checkpointed, resumed at `Dev_Z`, and passed exact equality for the generated training sample and conditional `produce_sample` output after RDS restoration.
- The shared-generator entrypoint was called from a simulated second stage. It reloaded the same model archive and hash-verified training CSV without another DRF fit. No recommendation, G0, S7 cohort, intervention response, or evaluator was run.
- The two conditional fixture node fits took 9.142 and 11.222 seconds; sampled process-tree RSS after each was 505,888,768 and 505,962,496 bytes. These are three-node/128-row fixture measurements, not full-line estimates.
- This verifies serialization and resume behavior for a small fixture only. It does not establish full 98-node fit time, total full-line RSS, or production feasibility under 4 GiB.

The Windows R bridge emitted its existing `sh`, ABI-mode, and locale warnings during the smoke, but the bounded test exited successfully. These warnings were not suppressed or treated as evidence of equivalence; the explicit data and model comparisons passed.
## Memory and time assessment

The former execution observed 3.67 GB peak RSS before finishing initialization. Node checkpointing prevents loss of already completed node fits and the disk-backed mapping avoids retaining all native fitted objects in Python simultaneously. Neither measure bounds the peak workspace required by the next individual 2,000-tree DRF fit, the R allocator, nor the full causalAssembly sampler. The three-node smoke is too small to establish that those peaks fit below 4 GiB.

The previous pilot supplies only a lower bound: full-line initialization did not finish within 900 seconds. Per-node full-line timing, number of completed full-line nodes, and remaining fit time are unavailable. No reliable end-to-end duration estimate for 98 nodes, 512 training rows, 24,000 recommendations, evaluation, or bootstrap can be made from the three-node fixture.

## Conclusion

The S7 fitted model is not recoverable from the artifacts found. The v3 implementation demonstrates exact small-fixture node checkpoint/resume and shared cache reuse, including the RDS pathway. Full-line identity, runtime, and memory remain unverified. Gate 1 remains blocked; no new pilot or production execution was started in this recovery task.
