# 전처리 (Hadoop MapReduce)

쇼핑몰 4곳 원본(Gold) 8,454건을 Hadoop MapReduce 작업 4개로 처리하고, 추가 크롤링 371건을 합쳐 모델링용 데이터 `output/model_dataset.csv`(1,546건 × 17열)를 만든다. 모델링에는 사료형태가 빈칸인 5건을 뺀 1,541건을 쓴다.

자세한 과정과 근거는 [전처리_과정.md](전처리_과정.md)에 있다.

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `run_hadoop_v2.ps1` | 작업 1~4 실행 스크립트 (Docker Hadoop 컨테이너에서 Hadoop Streaming 실행) |
| `scripts/` | 작업별 Mapper·Reducer와 보조 스크립트 |
| `reference/category_dictionary_v2.csv` | 기능 표현 84개 → 라벨 9개 사전 |
| `input/` | 작업 1 입력(`00_gold_raw.jsonl`), 추가 크롤링 데이터(`additional_sources.csv`), 입력 검증 기록(`input_manifest.json`) |
| `01_INPUT_PREPARATION_REPORT.md` | 준비 단계 보고서 (`prepare_input.py`를 실행하면 다시 만들어짐) |
| `output/` | 작업별 결과, 최종 데이터, 제외 목록, 품질 점검, Hadoop 실행 로그 |
| `docs/` | 결과 보고 페이지(HTML), Hadoop 실행 화면 캡처 |
| `docs/이전_버전/` | 작업 3개·최종 2,243건이던 이전 버전의 보고서와 시뮬레이션. 기록용으로만 남김 |
| `build_dataset.py`, `export_training_input.py`, `schema.py` | Hadoop 이전에 쓰던 통합 스크립트 (`data/03_processed/` 생성) |

## 처리 순서

| 단계 | 스크립트 | 결과 |
|---|---|---|
| 준비: CSV → JSONL | `scripts/prepare_input.py` (`data/01_raw/`의 CSV 4개를 읽음) | `input/00_gold_raw.jsonl` 8,454줄 |
| 작업 1 표준화 | `scripts/standardize.py` | `output/01_standardized.jsonl` |
| 작업 2 수분 보정·건물기준·라벨·판정 | `scripts/nutrition_label.py` | `output/02_preprocessed.jsonl` |
| 작업 3 용량만 다른 같은 상품 정리 | `scripts/dedup_variants.py` | `output/03_dedup.jsonl` |
| 작업 4 선별·추가 데이터 합치기 | `scripts/select_dataset.py` → `scripts/build_csv.py` | `output/model_dataset.csv`, `excluded_products.csv`, `exclusion_summary.csv` |
| 품질 점검 | `scripts/quality_check.py` | `output/quality_check.csv` |

실행 (Hadoop 컨테이너가 떠 있는 상태에서, 이 폴더에서):

```powershell
python scripts/prepare_input.py
.\run_hadoop_v2.ps1 -Job 1
.\run_hadoop_v2.ps1 -Job 2
.\run_hadoop_v2.ps1 -Job 3
.\run_hadoop_v2.ps1 -Job 4
python scripts/quality_check.py
```

## 결과 요약

- Gold 원본 8,454건 = 최종 1,175건 + 제외 7,279건 (사유별 건수는 `output/exclusion_summary.csv`, 상품 목록은 `output/excluded_products.csv`)
- 추가 크롤링 371건은 전부 포함 → 최종 1,546건

## 한계

모델링을 마친 뒤 전처리 결과를 다시 점검하다 발견했다. 모델링을 다시 하지 않고 1,546건 기준 결과를 유지했다.

- **정상 상품 7건 누락 (작업 3)**: `dedup_variants.py`는 `label_status == ok`인 상품을 용량 묶음으로 모은다. 그래서 영양성분이 비어 이미 제외된 상품도 묶음에 들어가고, 그 상품이 묶음의 대표로 뽑히면 포함 판정을 받은 다른 용량까지 함께 빠진다. 이렇게 7건(0.5%)이 빠졌다. 같은 이유로 이미 다른 사유로 제외된 355건의 사유가 '용량 변형'으로 덮어써져, `exclusion_summary.csv`의 용량 변형 718건 중 실제로 용량 변형 때문에 빠진 상품은 363건이다.
- **습식 3건을 건식 기준으로 환산 (추가 크롤링)**: `fressnapf_ch`의 Terra Canis 습식 2건과 `maxizoo_ie`의 Royal Canin Recovery Wet 1건이 사료형태 1(건식)로 들어갔고, 수분 10%로 계산되어 건물기준 값이 실제보다 낮다. 바깥 교차검증 예측에서 이 3건을 빼고 다시 계산해도 지표 변화는 0.006 이하다.
- **남은 중복 3쌍**: 위 Terra Canis 2건은 `fressnapf`에도 같은 상품으로 있고, `petgo`에는 용량만 다른 같은 상품 1쌍이 있다.
