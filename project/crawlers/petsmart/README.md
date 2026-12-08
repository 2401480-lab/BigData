# PetSmart 건식 사료 크롤러

## 설치·실행 (Windows, Python 3.14)
```
cd D:\petsmart_crawler
pip install requests
python crawl_dryfood.py --limit 10     # 먼저 상세 페이지 10개만 테스트
python crawl_dryfood.py                # 전체 실행 (기본 3초 간격)
```
중간에 끊겨도 다시 실행하면 `pages\`에 저장된 페이지는 다시 받지 않습니다.
파서만 고쳤을 때는 `python crawl_dryfood.py --offline` 으로 저장된 페이지만 다시 파싱할 수 있습니다(사이트 요청 없음).

## 결과 (output\)
- `petsmart_dryfood_sku.csv` : 사이즈(SKU)별 1행
- `petsmart_dryfood_product.csv` : 상품군별 1행 (모델링용 추천)
- `listing_log.csv`, `summary.json` : 수집 현황

## 주요 컬럼
- 영양: crude_protein, crude_fat, crude_fiber, moisture, ash, calcium, phosphorus, omega3, omega6, epa, dha,
  glucosamine, chondroitin, taurine, l_carnitine, vitamin_a/c/e, selenium, zinc, kcal_per_kg
  (각 항목마다 `_unit`(%, mg/kg, ppm, IU/kg), `_minmax`(min/max) 컬럼 포함)
- 효능 라벨
  - `hc_curated` : PetSmart가 정리한 라벨(customHealthConsideration). 목록·필터 페이지에 노출된 상품만 있음
  - `health_consideration` : 상세 페이지 원문(마케팅성 문구가 많고 사이즈마다 다를 수 있음)
  - `hc_text_mapped` : 원문을 hc_curated와 같은 카테고리 체계로 매핑한 값
  - `hc_final` : hc_curated가 있으면 그것, 없으면 hc_text_mapped
  - `hc_source` : curated / text
- 기타: brand, price, rating, review_count, life_stage, food_category, nutritional_options, ingredients, features_benefits

## robots.txt 준수
- `?`가 붙은 URL(예: `?page=2`), `/search`, `/cart`, `/checkout`은 코드에서 요청 자체를 막아 둠
- 그래서 목록은 1페이지 + 쿼리 없는 필터 경로(`/f/brand/...`)만 보고, 나머지 상품은 sitemap에서 찾음
