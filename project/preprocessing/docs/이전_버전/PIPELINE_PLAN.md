# Hadoop 전처리 v2 계획: 원본 데이터 → model_dataset.csv

> **구버전 안내 (2026-12-03)**: 이 문서는 작업 3개·최종 2,243건이던 이전 버전 기준이다. 현재 파이프라인은 작업 4개(용량 변형 중복 정리 추가, 추가 크롤링 371건 합치기)이며 최종 1,546건이다. 최신 내용은 `PREPROCESSING_PROCESS.md`를 본다.

## 최종 목표

Gold 원본 CSV 4개(다나와·Zooplus·Pets at Home·PetSmart)만 입력으로 사용해, 정해진 전처리 규칙을 Hadoop MapReduce로 적용하여 `model_dataset.csv`를 **생성**한다.

- 전처리 과정에서 기존 `model_dataset.csv`를 참조하거나 비교하지 않는다. 결과는 오직 원본과 규칙으로부터 만들어진다.
- 발표에서는 "원본 8,454건 → (단계별 처리) → model_dataset.csv N건"의 흐름과 단계별 건수·제외 사유를 보여준다.
- 범위: Gold 4개 출처. 다른 쇼핑몰(fressnapf, petgo, maxizoo 등)은 원본이 입력에 없으므로 포함하지 않는다.
- 범위 밖: 모델 학습·성능 평가, 원본 CSV 수정.

## 최종 파일 구조 (17열)

```text
출처, 상품ID, 상품명,
건물기준_조단백_pct, 건물기준_조지방_pct,
건물기준_조섬유_pct, 건물기준_조회분_pct,
사료형태,
is_digestive, is_skin_coat, is_joint_bone,
is_weight_management, is_immune, is_dental_oral,
is_renal_urinary, is_vision, is_heart
```

- X: 건물기준 영양성분 4개. Y: 건강 기능 9개(0/1).
- `사료형태`: 건식이면 1, 그 외 0. 참고용 열이며 모델 X에 넣지 않는다.
- 수분 결측 보정 건수는 열로 넣지 않고 단계 보고서와 감사 파일에 기록한다.

## 단계와 보고서

| 단계 | 작업 | 산출물 | 보고서 |
|---|---|---|---|
| 0 | 계획·규칙 확정 | 이 문서 | `00_REPLANNING_REPORT.md` |
| 1 | 입력 안전화 (CSV → JSONL) | `input/00_gold_raw.jsonl` | `01_INPUT_PREPARATION_REPORT.md` |
| 2 | Hadoop 작업 1: 공통 스키마 표준화 | `output/01_standardized.jsonl` | `02_STANDARDIZATION_REPORT.md` |
| 3 | Hadoop 작업 2: 수분 보정·건물기준 계산·라벨 9개 변환 | `output/02_preprocessed.jsonl` | `03_NUTRITION_AND_LABEL_REPORT.md` |
| 4 | Hadoop 작업 3: 학습 가능 상품 선별 → 최종 파일 | `output/model_dataset.csv`, 제외 감사 파일 | `04_MODEL_DATASET_REPORT.md` |
| 5 | 결과 품질 점검 (자체 검사) | 점검표 | `05_QUALITY_CHECK_REPORT.md` |

각 보고서에는 입력 파일, 출력 파일, 처리 규칙, 처리 전후 건수, 결측·제외 건수, Hadoop Job ID, 다음 단계 진입 조건을 기록한다.

## 핵심 전처리 규칙

1. **숫자 정리**: `19%%`, `2..4%` 같은 명백한 오타만 고친다. 의미가 애매한 값(`746%`, `7600.0` 등 100 초과)은 추측하지 않고 결측으로 두며 사유를 기록한다.
2. **수분 결측**: `food_form = dry`인 상품의 수분 결측만 10%로 보정한다(중간발표 EDA의 건식 수분 중앙값 근거). 습식·간식·형태 미상은 보정하지 않는다.
3. **건물기준 계산**: `건물기준 값 = 급여기준 값 / (100 - 수분) × 100` (조단백·조지방·조섬유·조회분).
4. **라벨**: 출처별 원문 기능을 `category_dictionary_v2.csv`로 9개 라벨에 매핑한다. renal·urinary는 `is_renal_urinary`로 합친다. 라벨 0은 "기능 없음"이 아니라 "수집된 라벨에 없음"을 뜻한다.
5. **최종 선별**: 건물기준 4개가 모두 계산되고, 4개 합계가 100% 이하이며, 9개 라벨 중 하나 이상이 1인 상품만 남긴다. 나머지는 제외 사유와 함께 감사 파일에 남긴다.

## 단계 5 품질 점검 항목 (자체 검사)

- 열이 위 17개와 순서까지 같은가
- `출처+상품ID` 중복이 없는가
- 건물기준 값이 0~100 범위인가
- 모든 행에 라벨이 하나 이상 있는가
- 단계별 건수가 끊김 없이 이어지는가 (입력 = 출력 + 제외)

## 현재 상태

전 단계 완료 (2026-12-02).

| 단계 | Hadoop Job | 결과 | 보고서 |
|---|---|---|---|
| 1 | - | 8,454건 JSONL | `01_INPUT_PREPARATION_REPORT.md` |
| 2 | `job_1795418455683_0017` | 8,454 → 8,454 | `02_STANDARDIZATION_REPORT.md` |
| 3 | `job_1795418455683_0020` | 8,454건 계산·판정 (include 2,243) | `03_NUTRITION_AND_LABEL_REPORT.md` |
| 4 | `job_1795418455683_0021` | `output/model_dataset.csv` 2,243건 | `04_MODEL_DATASET_REPORT.md` |
| 5 | - | 품질 점검 13개 항목 모두 통과 | `05_QUALITY_CHECK_REPORT.md` |

재실행 순서: `python scripts/prepare_input.py` → `.\run_hadoop_v2.ps1 -Job 1` → `-Job 2` → `-Job 3` → `-Job 4` → `python scripts/quality_check.py` → `python scripts/compare_target.py <기준 model_dataset.csv>`
un_hadoop_v2.ps1 -Job 1` → `-Job 2` → `-Job 3` → `-Job 4` → `python scripts/quality_check.py` → `python scripts/compare_target.py <기준 model_dataset.csv>`
