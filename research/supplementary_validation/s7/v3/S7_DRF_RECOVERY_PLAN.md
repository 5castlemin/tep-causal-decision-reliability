# Research 3.3 DRF recovery and execution plan

## Version boundary

The v1/v2 runner, contracts, locks, attempt history, and final research reports remain frozen. `drf_checkpoint_v3.py` is an implementation prototype in a separate v3 directory. It does not alter the locked scientific design and is not yet a production execution lock or an authorization to restart Gate 1.

## Recovery architecture

1. Load the pinned full-line graph and the verified 500-row source sample in their original order.
2. On a new private cache only, set the existing fit seed once. Fit graph nodes in the exact upstream order with the existing 2,000-tree parameters. After each completed node, atomically store a KDE pickle or native DRF RDS plus identity metadata, timing, RSS snapshot, ordered parents, and the resulting `.Random.seed`.
3. On resume or a later stage, verify source, graph, ordered training inputs, parameters, checkpoint content hashes, and contiguous completed-node prefix. Read completed RDS files one at a time to validate them, restore the saved R RNG state, and fit only the next node. No per-node seed is introduced.
4. Use the disk-backed mechanism mapping when sampling. It loads a single mechanism on demand rather than retaining every native fit in the Python mechanism dictionary.
5. Generate the fixed 512-row learner training frame once from that shared fitted DGP and locked training seed. Write 17-significant-digit CSV atomically, read it with round-trip float parsing, and require exact numeric equality before publishing raw and numeric hashes.
6. Recommendation and post-seal evaluation stages must point to the exact same private generator archive and training CSV. They verify hashes and load the cached fitted model; neither stage calls fit again. Recommendation/evaluator separation and the recommendation seal remain unchanged.

The v3 code currently implements and fixture-tests the node checkpoint, lazy model access, and shared training-frame helper. It is not wired into a complete production runner, resource supervisor, or new v3 execution lock. Those are explicit pre-execution integration tasks, not claims of completed validation.

## Checkpoint semantics and recovery boundaries

- A node is complete only when its model artifact and metadata are atomically present, their hashes agree with the manifest, and its post-node R RNG state is recorded.
- Resume accepts only a contiguous prefix of the original graph node order. Artifact gaps, partial writes, different input hashes, different graph/parent order, changed source identity, or changed fit parameters fail closed.
- After restoring each completed node, the R RNG state is set to that node's stored post-fit state. The next node receives the same RNG stream position that sequential fitting would have used. No independent node seeds are assigned.
- Training CSV and generation manifest must either both exist or both be absent. An existing pair is reused only when raw CSV hash, numeric array hash, fit identity, seed, row count, column order, and exact round-trip values match.
- A failure during a node fit does not mark it complete. A complete previous prefix remains recoverable. A partial/orphan model file is not silently adopted.
- Checkpoints and model objects are private artifacts. Public Git stores only code, tests, aggregate technical reports, and hashes without private samples.

## Resource proposal — approval required before another pilot

These are proposal ceilings only; they are not written into an execution lock and were not used by the smoke test.

| Stage | Proposed ceiling | Status |
|---|---:|---|
| Full-line DRF initialization and durable node checkpointing | 3,600 seconds | Proposed; no 98-node measurement |
| Six-G0 outcome-blind recommendation pilot after initialization | 900 seconds | Preserve existing pilot scope/cap |
| Aggregate process-tree RSS | 4 GiB | Retain existing cap; feasibility unproven |
| End-to-end production workload | 14,400 cumulative seconds | Retain existing cap, counting initialization, training generation, pilot, recommendation, response evaluation, and bootstrap; no stage reset |

The 3,600-second fit proposal is a ceiling for planning, not evidence that fitting will complete within it. Any future execution must have a supervisor that persists one cumulative clock across stage boundaries/restarts, durable node-level progress and RSS telemetry, and checkpoint-aware stop handling. If node fitting approaches the 4 GiB cap, stop without weakening the memory limit. Pilot and production may share a completed fit only if all source/graph/seed/parameter/data hashes match.

Because the prior 900-second run did not finish a full-line initialization and the small smoke is not representative, neither the 3,600-second fit ceiling nor the remaining 10,800 seconds can currently be said to suffice. Production duration cannot be estimated reliably until a full-line initialization and the locked six-G0 recommendation pilot finish under the unchanged memory cap. No sample, policy, response, bootstrap, or total resource cap may be reduced or expanded after observing results without a separately approved contract.

## Required gates before execution

1. Integrate `prepare_shared_generator` into a separate v3 runner for all stages; prove the recommendation and evaluator entrypoints reuse the same model/training hashes and never re-fit.
2. Add process-tree supervisor telemetry for current node, node elapsed time, total elapsed time across resume, aggregate RSS, completed node prefix, and durable exit report.
3. Test actual pinned DRF and RDS round-trip under the intended isolated runtime; small-fixture exact sampling must pass. Test resumed and uninterrupted generated learner frames exactly.
4. Exercise fail-closed recovery for a changed data frame, reordered nodes/parents, changed source commit, corrupt RDS, missing node, orphan temp, and interrupted manifest write.
5. Benchmark the full 98-node fit under the existing 4 GiB cap and proposed fit ceiling before accepting a new pilot lock. The benchmark must not generate production G0s or intervention outcomes.
6. Freeze and commit a separate v3 contract/lock that includes the allowed cumulative resource ceiling, source hashes, runtime, model cache, and resume rules. The existing pilot contract remains historical and immutable.
7. Only after those gates and separate user approval may a new outcome-blind pilot be considered. It remains six G0s, 12 policies, B=0–4, no evaluator. Production remains gated on that pilot and unchanged 14,400-second cumulative cap.

## Current decision

`GATE_1_NOT_PASSED_RECOVERY_IMPLEMENTATION_FIXTURE_VERIFIED_FULL_LINE_FEASIBILITY_NOT_ESTABLISHED`

The implementation has exactness evidence on a three-node chain, including interruption after a conditional DRF checkpoint, restoration of the next node's sequential R RNG stream, and cross-stage shared-model reuse. The full-line model archive, 4 GiB feasibility, pilot feasibility, recommendation, evaluator, and bootstrap remain NOT RUN. The next action is review of the implementation and proposed resource staging. Do not resume automatically.
