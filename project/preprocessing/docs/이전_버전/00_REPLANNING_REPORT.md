# 단계 0 보고서: model_dataset.csv 생성용 전처리 재계획

## 1. 이번 단계에서 한 일

기존 Hadoop 결과가 별도 참고 파일로 남는 구조를 수정했다. 앞으로 Hadoop 전처리 v2의 최종 목적은 현재 모델링 파일과 동일한 구조의 검증 후보본을 만들고, 검증 후 `model_dataset.csv`를 재현 가능한 방식으로 생성하는 것이다.

## 2. 확정한 범위

### 포함

- Gold 원본 4개 출처의 Hadoop MapReduce 전처리
- 컬럼명·제형·출처 식별자 표준화
- 건식 사료 수분 결측 10% 보정
- 건물기준 조단백·조지방·조섬유·조회분 계산
- 건강 기능 원문을 9개 모델 라벨로 변환
- X 4개, Y 9개 구조의 `model_dataset_hadoop_v2_candidate.csv` 생성
- 생성한 `model_dataset.csv`의 자체 품질 점검

### 제외

- Hadoop v2 결과로 별도의 모델 학습·성능 평가
- 현재 진행 중인 모델링 작업 변경
- 원본 Gold CSV 수정

## 3. 파일 역할

| 파일 또는 폴더 | 의미 | 수정 여부 |
|---|---|---|
| `C:\Users\s\dataclass\project\data\model_datasets\gold\` | 다나와·Zooplus·Pets at Home·PetSmart 원본 입력 | 수정하지 않음 |
| `C:\Users\s\dataclass\project\data\04_model_input\model_dataset.csv` | 현재 모델링에 사용하는 기준 파일 | 단계 5 전까지 수정하지 않음 |
| `hadoop_project\model_dataset_v2_pipeline\` | 이번 v2 전처리의 작업·감사·보고서 폴더 | 새로 사용 |
| `model_dataset_hadoop_v2_candidate.csv` | Hadoop v2가 만든 검증 대상 후보본 | 단계 4에서 생성 |

## 4. 적용할 전처리 규칙

1. 건식 상품의 수분 결측만 10%로 보정한다.
2. 보정된 수분으로 4개 영양성분을 건물기준으로 환산한다.
3. 습식·간식·형태 미상 상품의 수분 결측은 억지로 10%로 바꾸지 않는다.
4. 기능 라벨은 출처별 원문을 사전으로 변환하고, 최종적으로 9개 0/1 Y 열을 만든다.
5. 모델 X에는 건물기준 영양성분 4개만 사용한다.

## 5. 검증 기준

다음 단계마다 입력·출력 행 수, 출처별 행 수, 결측 수, 제외 사유, 생성 파일을 기록한다. 최종 파일은 열 구조(17열), 상품 ID 중복 여부, 건물기준 값 범위, 라벨 보유 여부를 자체 점검한다. 전처리 과정에서 기존 `model_dataset.csv`는 참조하지 않는다.

> 수정(2026-12-02): 비교 기반 검증을 자체 점검으로 바꾸고, 8번째 열을 `사료형태`로 확정했다. 최신 계획은 `PIPELINE_PLAN.md`를 따른다.

## 6. 다음 단계

단계 1에서 Gold 원본 CSV 4개를 줄바꿈 안전 JSONL로 변환한다. 이 단계가 끝나면 `01_INPUT_PREPARATION_REPORT.md`를 제출한 뒤 다음 단계로 진행한다.
