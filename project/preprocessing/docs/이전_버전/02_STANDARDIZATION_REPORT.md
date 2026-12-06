# 2단계 보고서: Hadoop 작업 1 — 공통 스키마 표준화

> **구버전 안내 (2026-12-03)**: 이 문서는 작업 3개·최종 2,243건이던 이전 버전 기준이다. 현재 파이프라인은 작업 4개(용량 변형 중복 정리 추가, 추가 크롤링 371건 합치기)이며 최종 1,546건이다. 최신 내용은 `PREPROCESSING_PROCESS.md`를 본다.

## 단계와 목적

쇼핑몰 4곳은 같은 정보를 서로 다른 열 이름과 표기로 저장한다. 예를 들어 단백질은 `조단백`, `crude_protein`, 다나와 상세정보 안의 `조단백 : 26%`처럼 제각각이다. 이 단계에서는 Hadoop MapReduce로 모든 상품을 **하나의 공통 형식**으로 바꾼다. 이후 수분 보정, 건물기준 계산, 라벨 변환은 이 공통 형식을 입력으로 쓴다.

## 사용한 입력 파일

- `input/00_gold_raw.jsonl`: 1단계 결과, 8,454건
- HDFS 위치: `/user/hadoop/lab/dog-food-v2/input/00_gold_raw.jsonl`

## 수행한 처리 규칙

| 구분 | 처리 내용 |
|---|---|
| Mapper | 출처별 열 이름 → 공통 열. `crude_protein_pct`, `crude_fat_pct`, `crude_fiber_pct`, `ash_pct`, `moisture_pct`, `food_form`, `health_label_raw` |
| Mapper | 영양성분 문자열 → 숫자. `26%` → 26.0 |
| Mapper | 명백한 오타만 수정. `19%%` → 19, `2..4%` → 2.4 |
| Mapper | 100을 넘거나 읽을 수 없는 값은 의미를 추측하지 않고 결측 처리하고, 사유를 `parse_issues`에 기록. 예: `746%`, `7600.0`, `(DM)18%` |
| Mapper | 제형 원문 → `dry` / `wet` / `treat` / `freeze_dried` / `semi_moist` / `mixed` / `unknown` |
| Shuffle | 키 `출처\|상품ID`로 같은 상품을 같은 Reducer에 모음 |
| Reducer | 같은 키가 여러 번 나오면 영양성분이 가장 많이 채워진 1건만 남김 |

기능 원문(`health_label_raw`)은 이 단계에서 바꾸지 않고 그대로 보존한다. 9개 라벨 변환은 3단계에서 한다.

## Hadoop 실행 기록

| 항목 | 값 |
|---|---|
| Job 이름 | `dogfood-v2-job1-standardize` |
| Job ID | `job_1795418455683_0017` |
| 결과 | completed successfully |
| 클러스터 | Docker Hadoop 3.4.3, NodeManager 3대 (hdfs1·hdfs2·hdfs3) |
| Map Task / Reduce Task | 2 / 2 |
| Map 입력 → Map 출력 | 8,454 → 8,454 |
| Reduce 입력 그룹 → Reduce 출력 | 8,454 → 8,454 |
| HDFS 출력 | `/user/hadoop/lab/dog-food-v2/01-standardized/part-00000`, `part-00001`, `_SUCCESS` |
| 실행 스크립트 | `run_hadoop_v2.ps1 -Job 1` |
| 실행 로그 | `output/job1_hadoop.log` |

## 생성된 출력 파일과 역할

- `output/01_standardized.jsonl`: HDFS 결과 2개 파일을 `getmerge`로 합친 것이다. 상품 1건이 1줄이고, 공통 열로 표준화되어 있다.
- `output/job1_hadoop.log`: Hadoop 실행 로그와 카운터. 발표 증빙으로 쓴다.
- `scripts/standardize.py`: Mapper와 Reducer 코드.

## 처리 전후 건수

| 출처 | 입력 | 출력 | 중복 제거 |
|---|---:|---:|---:|
| danawa | 2,470 | 2,470 | 0 |
| zooplus | 3,551 | 3,551 | 0 |
| petsathome | 1,595 | 1,595 | 0 |
| petsmart | 838 | 838 | 0 |
| **합계** | **8,454** | **8,454** | **0** |

출처와 상품ID가 같은 중복은 원본에 없었다. Reducer는 중복이 있을 때를 대비한 안전장치로 동작했고, 실제로 제거된 행은 없다.

## 결측·제외·오류 처리

### 영양성분 결측 (값이 비어 있거나 읽을 수 없는 경우)

| 출처 | 조단백 | 조지방 | 조섬유 | 조회분 | 수분 |
|---|---:|---:|---:|---:|---:|
| danawa | 317 | 322 | 1,261 | 1,294 | 1,317 |
| zooplus | 359 | 362 | 361 | 371 | 1,866 |
| petsathome | 15 | 17 | 10 | 37 | 774 |
| petsmart | 71 | 78 | 75 | 818 | 74 |
| 합계 | 762 | 779 | 1,707 | 2,520 | 4,031 |

- PetSmart는 원본에 조회분이 거의 없다(838건 중 818건 결측). 따라서 최종 파일에 들어갈 PetSmart 상품은 매우 적을 것으로 예상된다.
- 수분 결측 4,031건 가운데 건식 상품은 3단계에서 10%로 보정한다.

### 값 문제 (Hadoop 카운터 `Job1_ParseIssues`)

| 유형 | 건수 | 처리 |
|---|---:|---|
| 오타 수정 (`%%`, `..`) | 7 | 숫자로 고쳐서 사용 |
| 읽을 수 없음 (`(DM)18%`, `%`, `85.%`) | 34 | 결측 처리 |
| 0~100 범위 밖 (`746%`, `7600.0`, `105`) | 23 | 결측 처리 |

문제가 있던 상품은 다나와 31건, Pets at Home 5건이다. 범위 밖 값 중 일부는 100배로 잘못 저장된 것으로 보인다. 하지만 같은 상품 안에서도 어떤 값은 정상이고 어떤 값만 100배여서 안전하게 복원할 수 없다. 그래서 결측으로 두었다.

### 제형 분포 (Hadoop 카운터 `Job1_FoodForm`)

| dry | wet | unknown | mixed | freeze_dried | treat |
|---:|---:|---:|---:|---:|---:|
| 5,234 | 2,435 | 576 | 139 | 57 | 13 |

## 검증 결과

- Hadoop Map 입력, Map 출력, Reduce 출력이 모두 8,454건으로 일치한다. 빠진 행이 없다.
- 출처별 Map 입력 수(카운터 `Job1_Map`)와 Reduce 출력 수(`Job1_Reduce`)가 1단계 건수와 같다.
- 출력 파일 안에 `출처|상품ID` 중복이 0건이다.
- 같은 코드를 로컬에서 실행한 결과와 Hadoop 결과가 상품 8,454건 모두 같은 내용이다.
- 출력 파일 SHA-256: `153de1d01ea62520805efa433ce6fdd66846c93cef8c997d1b02175f9a0542bb`

## 다음 단계 진입 조건

충족했다. 다음 3단계(Hadoop 작업 2)에서 할 일은 다음과 같다.

1. 건식 상품의 수분 결측을 10%로 보정한다.
2. 건물기준 영양성분 4개를 계산한다.
3. `category_dictionary_v2.csv`로 기능 원문을 9개 라벨(0/1)로 바꾼다. 이때 출처별 구분자를 다르게 처리한다(다나와는 `, `, 나머지는 `|`). 또 사전에 없던 표현을 추가한다. 예: `Heart Health`, `Eye Health`, `Immune system`.
4. `사료형태` 열을 만든다. 건식이면 1, 그 외 0.
