# 3단계 보고서: Hadoop 작업 2 — 수분 보정 · 건물기준 계산 · 라벨 9개 변환

> **구버전 안내 (2026-12-03)**: 이 문서는 작업 3개·최종 2,243건이던 이전 버전 기준이다. 현재 파이프라인은 작업 4개(용량 변형 중복 정리 추가, 추가 크롤링 371건 합치기)이며 최종 1,546건이다. 최신 내용은 `PREPROCESSING_PROCESS.md`를 본다.

## 단계와 목적

2단계에서 공통 형식으로 바꾼 상품 데이터로 **모델에 들어갈 값**을 만든다.

- **X (입력)**: 건물기준 영양성분 4개 (조단백·조지방·조섬유·조회분)
- **Y (정답)**: 건강 기능 9개 0/1 라벨
- **사료형태**: 건식이면 1, 아니면 0

또 상품마다 최종 파일에 들어갈 수 있는지 판정해서(`model_status`) 4단계에서 바로 골라낼 수 있게 한다.

## 사용한 입력 파일

- `output/01_standardized.jsonl` (2단계 결과, 8,454건)
- HDFS: `/user/hadoop/lab/dog-food-v2/01-standardized`
- `reference/category_dictionary_v2.csv`: 기능 표현 사전 (Hadoop `-files` 옵션으로 모든 노드에 배포)

## 수행한 처리 규칙

### ① 수분 결측 보정

| 상황 | 처리 | 건수 |
|---|---|---:|
| 수분 값이 있음 | 그대로 사용 | 4,423 |
| 건식인데 수분이 없음 | **10%로 보정** | 3,119 |
| 건식이 아닌데 수분이 없음 (습식·형태 미상 등) | 보정하지 않음 → 계산 불가 | 912 |

10%는 중간발표 EDA에서 확인한 건식 사료 수분 중앙값이다. 습식(수분 약 75~80%)에 10%를 넣으면 값이 크게 틀어지므로 건식에만 적용했다.

### ② 건물기준 계산

```text
건물기준 값 = 급여기준 값 ÷ (100 − 수분) × 100     (소수 둘째 자리 반올림)
```

예) 조단백 26%, 수분 10% → 26 ÷ 90 × 100 = **28.89%**

수분을 뺀 상태로 바꿔야 수분이 많은 습식과 수분이 적은 건식을 같은 기준으로 비교할 수 있다.

### ③ 기능 원문 → 9개 라벨

출처마다 기능을 적는 말이 달라서, 원본에 나온 **모든 기능 표현 84개**를 사전(`category_dictionary_v2.csv`)으로 정리했다. 사전에 없는 표현은 0건이다.

| 9개 라벨 | 원문 표현 예시 |
|---|---|
| is_digestive | 소화·장건강, 소화기, Digestive Care, Sensitive Stomach, Stomach & digestive care |
| is_skin_coat | 피부·모질개선, 피부, Skin & Coat, Hair-, fur- & skin care |
| is_joint_bone | 관절·뼈건강, 관절, Hip & Joint, Mobility, Joints & bone care |
| is_weight_management | 체중관리, 체중, Weight Control, Weight management |
| is_immune | 면역력강화, Immune Support, Immune system |
| is_dental_oral | 치석예방·제거, 치아, Dental, Dental care & hygiene |
| is_renal_urinary | 신장·요로건강, 신장, 비뇨기, Renal care, Urinary care |
| is_vision | 눈건강·눈물, Eye Health, Eye Care, Vision |
| is_heart | 심장건강, 심장, Heart Health, Cardiac, Heart care |

- 9개에 속하지 않는 표현(저알러지, Sensitive, General Health 등)은 `standard_categories`에 기록만 하고 Y에는 넣지 않았다.
- 기능 구분 기호가 출처마다 달라서 다나와는 `, `, 나머지는 `|`로 나눴다. 그래서 `Hair-, fur- & skin care`가 쪼개지지 않고 하나의 표현으로 인식된다.
- 라벨 0은 "그 기능이 없다"는 뜻이 아니라 "판매 사이트가 그 기능을 표시하지 않았다"는 뜻이다.

### ④ 최종 파일 포함 여부 판정 (`model_status`)

위에서부터 순서대로 검사하고, 처음 걸린 사유 하나만 기록한다.

| 순서 | 판정 | 의미 |
|---|---|---|
| 1 | exclude_nutrient_missing | 영양성분 4개 중 원본에 없는 값이 있음 |
| 2 | exclude_moisture_missing | 건식이 아닌데 수분이 없어 계산 불가 |
| 3 | exclude_dm_out_of_range | 계산 결과 하나가 100%를 넘음 (원본 값 오류) |
| 4 | exclude_composition_over_100 | 건물기준 4개의 합이 100%를 넘음. 원본 4개 + 수분 > 100과 같은 뜻이며 원본 표기 오류 |
| 5 | exclude_no_label | 기능 원문이 아예 없음 |
| 6 | exclude_no_model_label | 기능은 있지만 9개 라벨에 해당 없음 |
| - | include | 최종 파일에 들어갈 수 있음 |

## Hadoop 실행 기록

| 항목 | 값 |
|---|---|
| Job 이름 | `dogfood-v2-job2-nutrition-label` |
| Job ID | `job_1795418455683_0020` (4번 규칙 추가 후 재실행. 첫 실행은 `_0018`) |
| 결과 | completed successfully |
| Map Task / Reduce Task | 2 / 2 |
| Map 입력 → Map 출력 → Reduce 출력 | 8,454 → 8,454 → 8,454 |
| 배포 파일 (`-files`) | `nutrition_label.py`, `category_dictionary_v2.csv` |
| HDFS 출력 | `/user/hadoop/lab/dog-food-v2/02-preprocessed` |
| 실행 | `run_hadoop_v2.ps1 -Job 2` |
| 로그 | `output/job2_hadoop.log` |

## 생성된 출력 파일과 역할

- `output/02_preprocessed.jsonl`: 상품 8,454건 전체. 건물기준 값, 9개 라벨, 사료형태, 수분 처리 방식(`moisture_method`), 판정(`model_status`)이 들어 있다.
- `reference/category_dictionary_v2.csv`: 기능 표현 84개 → 9개 라벨 사전
- `scripts/nutrition_label.py`: Mapper와 Reducer 코드

## 처리 전후 건수

이 단계는 상품을 빼지 않는다. 8,454건이 들어가서 8,454건이 나온다. 대신 판정 결과를 기록했다.

| 출처 | 전체 | include | 영양성분 없음 | 수분 없음 | 값 100% 초과 | 합계 100% 초과 | 기능 원문 없음 | 9개 라벨 해당 없음 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| danawa | 2,470 | 914 | 1,300 | 5 | 0 | 45 | 181 | 25 |
| zooplus | 3,551 | 949 | 378 | 15 | 2 | 10 | 1,558 | 639 |
| petsathome | 1,595 | 365 | 47 | 38 | 4 | 23 | 831 | 287 |
| petsmart | 838 | 15 | 818 | 0 | 0 | 1 | 4 | 0 |
| **합계** | **8,454** | **2,243** | **2,543** | **58** | **6** | **79** | **2,574** | **951** |

### include 2,243건의 라벨 수

| digestive | skin_coat | joint_bone | weight_mgmt | immune | dental_oral | renal_urinary | vision | heart |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,016 | 826 | 561 | 627 | 198 | 195 | 209 | 69 | 126 |

- 상품 하나에 라벨이 1개인 경우가 1,334건, 2개 이상인 경우가 909건이다.
- include 중 수분을 10%로 보정해서 계산한 상품은 761건이다(나머지 1,482건은 원본 수분 사용).
- 사료형태: 건식(1) 1,640건, 그 외(0) 603건.

## 결측·제외·오류 처리

- **"9개 라벨 해당 없음" 951건**: 대부분 저알러지(443)와 Sensitive(381)다. 이 둘은 9개 라벨에 포함되지 않는 기능이다.
- **"100% 초과" 6건**: 원본 숫자가 잘못된 경우다. 예를 들어 수분 74%인 습식에 조지방 80%가 적혀 있으면 영양성분 합계가 100%를 넘는다. 고치지 않고 제외했다.
- **"합계 100% 초과" 79건**: 영양성분 4개와 수분을 더하면 100%를 넘는 상품이다. 예를 들어 조단백 8.5 + 조지방 8 + 조섬유 1 + 조회분 10 + 수분 78 = 105.5%다. 4단계 검토 후 사용자 결정으로 추가한 규칙이다. 79건 중 63건은 이 규칙이 없어도 라벨이 없어서 빠질 상품이었으므로, 이 규칙 때문에 최종 파일에서 줄어든 것은 16건이다(2,259 → 2,243).
- **PetSmart**: 조회분 값이 거의 없어서 15건만 include다.

## 검증 결과

- 건식이 아닌 상품에 10% 보정이 적용된 경우: **0건**
- 8,454건 전체를 계산식으로 다시 계산해서 비교한 결과, 계산 불일치는 **0건**이다.
- 사전에 없어 버려진 기능 표현: **0건** (84개 표현 모두 사전에 있음)
- Hadoop 결과와 로컬 실행 결과: 8,454건 모두 같음
- 출력 파일 SHA-256: `4e39ee783c26c9bdfc46514f313a9de91957eb20769c06180eca4ff1718faa65`

## 다음 단계 진입 조건

충족했다. 4단계(Hadoop 작업 3)에서는 다음을 한다.

1. `model_status = include`인 2,243건만 골라 17개 열의 `model_dataset.csv`를 만든다.
2. 제외된 6,211건은 사유별로 집계해 감사 파일로 남긴다.
