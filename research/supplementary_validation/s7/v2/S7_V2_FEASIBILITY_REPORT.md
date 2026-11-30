# Research 3.3 v2 feasibility report

## Gate decision

**Gate 0: PASS. Gate 1: NOT PASSED. Overall status: `RESEARCH_3_3_PREFLIGHT_BLOCKED`.** The corrected implementation passed its exactness and focused test requirements, and the exact committed revision passed GitHub Actions. The locked outcome-blind performance pilot did not complete within its fixed resource cap. Production Gate 2 and evaluation Gate 3 were therefore not started.

## Locked pilot and observed execution

The pilot contract fixed six G0s (three per task), 12 policies, budgets B=0–4, 360 recommendations, a 900-second cumulative wall cap and a 4 GiB aggregate process-tree RSS cap. Pilot attempt 03 was bound to its committed execution lock and used the separate pilot seed namespace. The runner remained in DRF model initialization for the full cap.

| Measure | Locked plan | Attempt 03 observed |
|---|---:|---:|
| G0 | 6 | 0 |
| Recommendations | 360 | 0 |
| Intervention response rows | 0 in pilot | 0 |
| Elapsed wall time | ≤900 s | 900.485 s including supervisor polling/exit handling |
| Peak observed process-tree RSS | ≤4,294,967,296 bytes | 3,673,559,040 bytes |
| Exit | — | 15; `CUMULATIVE_WALL_CAP` |
| Last durable stage/status | — | recommendation / `INITIALIZING` |
| Training frame/checkpoint/seal | — | none |
| Evaluator | prohibited before seal | not invoked |
| Child process tree at exit | — | no remaining PIDs |

The approximately 0.485-second overrun reflects supervisor polling and process shutdown around the 900-second cap; the configured cap was not enlarged. Memory remained below the configured cap. CPU use is not used as evidence of progress; completed units were zero.

Attempts 01 and 02 were startup failures before model fitting and produced 0 G0 and 0 recommendations each. They are retained in `S7_V2_GATE1_ATTEMPT_HISTORY.json`; they are not scientific pilot observations. Attempt 03 is the only resource-feasibility observation and likewise contains no scientific unit.

## Interpretation and scope

The execution demonstrated that this Windows/R/DRF setup did not finish initialization within the locked 15-minute pilot allowance. Since Gate 1 did not pass, the pilot provides no estimate of per-G0 recommendation throughput and cannot justify full production feasibility. No policy result, external Tracking Loss, action comparison, bootstrap interval, or external validation claim is available.

The 400-G0 / 24,000-recommendation production, 50,000 intervention response rows, recommendation seal, and 10,000 bootstrap replicates were **not run**. No evaluator was invoked. No cap, sample size, policy, task, seed, or evaluator was changed, and no automatic retry was launched. Existing S7 v1 artifacts and final research tags remain untouched.

## Preserved execution evidence

Attempt 03 evidence is in a same-device private archive (not published in this repository). Public records contain hashes only:

- Resource report SHA-256: `b82ba20763501b99cc9d6b9f59bd55b637f7f8c6d9fa3754acdd39a2abf1bbd9`
- Run state SHA-256: `fa36570905ad37d1d3853e5e24e43d6241fc6bc9002e8124ac4317e63679bfaa`
- Last durable heartbeat SHA-256: `4de9d2e10ae7abad087c414dfec7f15188e4c68c25d9a8a5b0917513f0cd97dc`

These records support the process status and resource measurement, not a scientific outcome. The archive is same-device only; no off-device private-data backup is claimed.

## Gate outcome

Classify Research 3.3 v2 as **`RESEARCH_3_3_PREFLIGHT_BLOCKED`** under the prespecified gate rule. Gate 0 passed; Gate 1 did not. Production and external evaluation remain unperformed. This is a computational feasibility limitation, not evidence that any repair policy succeeds or fails.
