# Research 3.3 v6 — 최종 실행 결과

상태: `RESEARCH_3_3_COMPLETED_WITH_LIMITATIONS`

분류: `NEW_CONDITIONAL_EXTERNAL_SEMISYNTHETIC_RECONSTRUCTION`

## 실행 및 표본

- 코호트: Station2 200 G0, Station3 200 G0. 두 task stratum은 하나의 full-line DRF DGP와 512행 학습자료를 공유한다.
- Recommendation: 400/400 G0, 24,000/24,000 정책·예산 추천. seal SHA-256: `5251ae4d4753af5a69b2ca5b35d58536be3afd3122d266d1633d132db2c4a682`.
- Evaluation: action-response vector 10/10, 각 5,000행, 총 50,000행. 파일 해시 10개 모두 private progress 기록과 일치했다.
- Bootstrap: 50개 contrast 행 모두 10,000회이며 G0-only, action-MC-only, two-source paired 구간을 분리했다.
- v4 DRF archive와 training frame을 재사용했다. 신규 DRF 적합과 학습자료 재생성은 없었다.
- Pilot 6 G0/360 recommendations 및 v4 replay 180/180은 outcome-blind feasibility 근거이며 production 분모에 합산하지 않았다.

## B=2, gamma=0 결과

차이는 CSV의 `left_policy loss − right_policy loss` 방향이다. S0−M4는 양수일수록 M4에 유리하다. 모든 구간은 pointwise 95% bootstrap 구간이다.

| Task stratum | Policy / contrast | 평균 loss 또는 차이 | G0-only 95% CI | Two-source 95% CI | 해석 |
|---|---|---:|---:|---:|---|
| Station2 | S0 loss | 1.01656 | — | — | — |
| Station2 | M4 loss | 1.01912 | — | — | — |
| Station2 | S0−M4 | −0.00256 | [−0.00461, −0.00052] | [−0.00814, 0.00114] | G0-only는 S0 방향, two-source 구간은 0 포함 |
| Station2 | M4−Graph-free | +0.04203 | [0.03923, 0.04458] | [−0.02485, 0.11052] | 두 원천의 불확실성에서 0 포함 |
| Station3 | S0 loss | 0.49627 | — | — | — |
| Station3 | M4 loss | 0.38259 | — | — | — |
| Station3 | S0−M4 | +0.11369 | [0.03892, 0.20472] | [0.03986, 0.20506] | 이 조건에서 M4에 유리한 차이 |
| Station3 | M4−Graph-free | +0.37668 | [0.25002, 0.51653] | [0.25078, 0.51618] | Graph-free의 loss가 낮음 |
| Station3 | T5−M4 | −0.00638 | [−0.07136, 0.07158] | [−0.07160, 0.07394] | 추가 가치 불확실 |
| Station3 | Full T−M4 | −0.25992 | [−0.39966, −0.13963] | [−0.39556, −0.14203] | 이 조건에서 Full T의 loss가 낮음 |

Station2에서 B=2의 Full Greedy, M4, T5, Full T, Random M4 및 Type-ranked M4는 같은 평균 loss 1.01912를 기록했다. Graph-free 평균 loss는 0.97709였다. Station3에서는 Full Greedy와 M4가 0.38259, T5 0.37621, Full T 0.12267, Graph-free 0.005905였다. 평균이 같은 관측은 정책의 일반적 동등성을 입증하지 않는다.

## 구조적 수정 기회와 예산

- Station2의 평균 초기 task-zone 오류는 0.615, 평균 legal M4 후보 수는 0.565였다. 초기 후보 0개 114/200, 1개 62/200, 2개 이상 24/200이었다.
- Station3의 평균 초기 task-zone 오류는 12.16, 평균 legal M4 후보 수는 11.445였다. 200/200에서 후보가 2개 이상이었고, K>B는 B=1–3에서 200/200, B=4에서 199/200이었다.
- B=2에서 추천 action 불일치는 Station2 200/200, Station3 49/200이었다. 후보 기회가 많았던 Station3에서도 정책 성능은 균일하지 않았다.
- B=0–4 전체 결과는 [policy-budget aggregates](outputs/environment_policy_budget_aggregates.csv), [paired contrasts](outputs/environment_paired_contrasts.csv), [opportunity summary](outputs/environment_opportunity_summary.csv)에 있다.

## 자원 및 운영상 제한

- 24,000 recommendations 완료 후에만 evaluator를 실행했고 seal hash를 결과 manifest와 대조했다.
- Intervention evaluation 도중 supervisor heartbeat JSON의 원자 교체가 `PermissionError`로 실패해 supervisor가 약 3,633초에 종료됐다. Runner child는 계속 실행되어 response 10/10 및 결과 집계 파일을 만들고 종료했다. 남은 구간은 process와 durable checkpoint를 직접 감시했다.
- 누적 wall time은 이전 6,740.204초와 evaluation 약 9,692초를 합쳐 약 16,432초로 추정되며 28,800초보다 낮다. Supervisor 종료 후 종료 시각과 ledger가 자동 확정되지 않아 최종 wall telemetry는 추정치다.
- Supervisor가 기록한 peak RSS는 1,008,361,472 bytes였다. 이후 직접 확인한 RSS는 약 0.83–0.99 GB였고 관측된 한도 초과는 없었다. 다만 supervisor 종료 후 연속 peak telemetry가 없어 전체 실행 peak의 자동 증명은 불가능하다.
- Contrast 구간은 pointwise이며 다중 비교 보정된 확증이 아니다. Station2와 Station3는 독립 DGP가 아니다.

## 과학적 범위

이는 하나의 causalAssembly 기반 준합성 DGP에 조건부인 외부 근거다. 실제 제조라인 개입 효과, 여러 독립 제조환경에 대한 일반화, 실제 금전 비용 또는 운영 배포 가능성을 입증하지 않는다. 합성 연구의 analytic regret과 이 연구의 standardized tracking loss를 합산하지 않는다. v1–v5 실패·파일럿 기록과 기존 최종보고서는 변경하지 않았다.

## 재현 자료

- 공개 집계 및 execution manifest: `outputs/`
- 실행 계약 및 lock: `RESEARCH_S7_PRODUCTION_CONTRACT_V6.json`, `RESEARCH_S7_PRODUCTION_EXECUTION_LOCK_V6.json`
- Private 원시자료, recommendation, 400 G0 checkpoint 및 50,000 response: `C:\DAT_RESEARCH\research-s7\runs\s7-causalassembly-two-station-tasks-20261201-v6\production-attempt-02` (공개 저장소에 포함하지 않음)
- Manifest는 upstream source commit, 코드 revision, recommendation hash 및 response hash를 기록한다.
