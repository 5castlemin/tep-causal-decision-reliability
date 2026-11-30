# S7 v5 execution closeout

## Status

`RESEARCH_3_3_PARTIAL`

The v5 policy acceleration and outcome-blind pilot completed. The locked full external validation did not start because whole-workload completion could not be demonstrated within the existing cumulative resource cap. This closeout does not claim an external performance result.

## What completed

- Reused and hash-verified the v4 private artifact archive (214 files), fitted 98-node DRF archive, and 512-row training frame. No DRF refit occurred.
- Passed the 28-test focused v5 suite and exactness fixtures.
- Replayed the three completed v4 Station2 pilot G0s: 180/180 recommendations exactly matched across the locked output fields.
- Completed the six-G0 v5 pilot: Station2 3/3, Station3 3/3; 360/360 recommendations.
- Sealed the outcome-blind recommendation manifest (content SHA-256 `912b8c7c1b4d3b8a20b3589a78dd7fc96df153239fe519a65b55527bb5ea2807`).
- Pilot used 59.328 seconds and peaked at 541,040,640 bytes RSS. Cumulative wall was 3,938.188 seconds of 14,400; cumulative pilot-stage use was 961.188 seconds of 1,800.

## What did not run

- Production G0: 0/400.
- Production recommendations: 0/24,000.
- Intervention responses: 0/50,000.
- Bootstrap: 0/10,000.
- Tracking-loss evaluation: not run; pilot outcomes remained unread.

The remaining 10,461.812-second wall allowance was insufficiently supported for the complete remaining workload. The six-G0 pilot implies about 3,955 seconds for production recommendations. An arithmetic projection from a separate 6-node S5 evaluation is about 12,188 seconds for the 98-node/50,000-row S7 evaluation stage alone; this proxy is uncertain and is not S7 measurement, but it exceeds the time likely remaining after recommendations. The locked cap was not extended.

## Preservation

The v4 archive and frozen v1-v4 implementation/records were not changed. The v5 pilot data remain in the private run root and are covered by the adjacent private SHA-256 manifest. Public files contain code, tests, aggregate timing, hashes, and status only; no unit-level recommendations or responses are published. The public v5 source and reports are on `research/s7-final-external-validation`; main and final research tags were not changed.
