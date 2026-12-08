# 다나와 강아지 사료 크롤러

카테고리 `cate=19238134`(강아지 사료) 상품 목록과 스펙을 수집합니다.

## 설치
```
pip install playwright pandas numpy
playwright install chromium
```

## 실행 순서
1. `python danawa_crawler.py` : 상품 리스트 수집 → `danawa_dogfood.csv` (`project/raw_data/`에 있는 파일)
2. `python danawa_spec_dist.py --outdir <폴더>` : 상세 스펙 수집·속성 분포 → `danawa_spec_raw.csv`, `danawa_spec_long.csv`, `danawa_spec_dist.csv`
3. `python danawa_eda_build.py --indir <1·2 산출물 폴더> --outdir <폴더>` : 상품당 1행 EDA용 → `danawa_eda.csv`

robots.txt의 Disallow 경로(`/api/`, `/list/ajax/`, `/info/ajax/` 등)는 브라우저에서 요청을 차단하며, 요청 사이에 1.5~3초 대기합니다.
각 스크립트 상단 docstring에 옵션과 컬럼 규칙이 정리돼 있습니다.
