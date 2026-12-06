"""Hadoop 작업 2: 수분 보정 · 건물기준 계산 · 라벨 9개 변환 (Hadoop Streaming 용).

사용법
  python3 nutrition_label.py map     # Mapper  (category_dictionary_v2.csv 필요: -files 로 배포)
  python3 nutrition_label.py reduce  # Reducer

Mapper  : 상품 1건마다
          1) 형태가 '건식' 하나인데 수분이 없으면 10%로 보정
          2) 건물기준 값 = 표시값 ÷ (1 − 수분/100)  (조단백·조지방·조섬유·조회분, 소수 둘째 자리)
          3) 기능 원문 → 사전(category_dictionary_v2.csv) → 9개 라벨 0/1
          4) 사료형태 = 건식·동결건조 1, 그 외 0, 형태 정보 없음 빈칸
          5) 판정
             label_status  : 라벨 단계 판정 (기능 없음 / PetSmart 비큐레이션 / 9개 해당 없음 / 사이트 표시 중복)
             quality_status: 값 단계 판정 (합계 100% 초과 / 형태·수분 불일치 / 형태 복수값 / 성분 없음 / 수분 없음)
             model_status  : 둘을 합친 임시 판정. 용량 변형 중복은 작업 3에서 정한다.
          출력 키 = "출처|상품ID"
Reducer : 상품별 1건을 확정해 출력한다.
"""
import csv, itertools, json, os, sys

sys.stdin.reconfigure(encoding='utf-8'); sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

DRY_MOISTURE = 10.0  # 중간발표 EDA: 건식 사료 수분 중앙값 약 10%
NUTRIENTS = [  # (Job 1 열, 최종 열)
    ('crude_protein_pct', '건물기준_조단백_pct'),
    ('crude_fat_pct', '건물기준_조지방_pct'),
    ('crude_fiber_pct', '건물기준_조섬유_pct'),
    ('ash_pct', '건물기준_조회분_pct'),
]
Y = ['is_digestive', 'is_skin_coat', 'is_joint_bone', 'is_weight_management', 'is_immune',
     'is_dental_oral', 'is_renal_urinary', 'is_vision', 'is_heart']
SEPARATOR = {'danawa': ', '}  # 다나와는 ", ", 나머지는 "|" 로 기능을 구분


def counter(group, name, amount=1):
    print(f'reporter:counter:{group},{name},{amount}', file=sys.stderr)


def load_dictionary():
    here = os.path.dirname(os.path.abspath(__file__))
    for path in ['category_dictionary_v2.csv',  # Hadoop -files 로 배포된 위치
                 os.path.join(here, '..', 'reference', 'category_dictionary_v2.csv')]:  # 로컬 실행
        if os.path.exists(path):
            with open(path, encoding='utf-8-sig', newline='') as f:
                return {(r['source'], r['raw_label'].strip()): r for r in csv.DictReader(f)}
    raise FileNotFoundError('category_dictionary_v2.csv')


def mapper():
    dictionary = load_dictionary()
    for line in sys.stdin:
        x = json.loads(line)
        s = x['source']

        codes = x['food_form_codes']

        # 1) 수분 결측 보정: 형태가 '건식' 하나인 상품만 10%
        moisture = x['moisture_pct']
        if moisture is not None:
            x['moisture_method'] = 'observed'
        elif codes == ['건식']:
            moisture = DRY_MOISTURE
            x['moisture_method'] = 'dry_imputed_10pct'
        else:
            x['moisture_method'] = 'missing_not_imputed'
        x['moisture_used'] = moisture
        counter('Job2_Moisture', x['moisture_method'])

        # 2) 건물기준 계산: 표시값 ÷ (1 − 수분/100), 소수 둘째 자리 반올림
        for src, dst in NUTRIENTS:
            value = x[src]
            ok = value is not None and moisture is not None and moisture < 100
            x[dst] = round(value / (1 - moisture / 100) * 100) / 100 if ok else None

        # 3) 기능 원문 → 9개 라벨
        tokens = [t.strip() for t in x['health_label_raw'].split(SEPARATOR.get(s, '|')) if t.strip()]
        for y in Y:
            x[y] = 0
        x['standard_categories'], x['unmapped_labels'] = [], []
        for token in tokens:
            entry = dictionary.get((s, token))
            if entry is None:
                x['unmapped_labels'].append(token)
                counter('Job2_Labels', 'unmapped_token')
                continue
            x['standard_categories'].append(entry['standard_category'])
            if entry['model_label']:
                x[entry['model_label']] = 1
        for y in Y:
            if x[y]:
                counter('Job2_Labels', y)

        # 4) 사료형태: 건식·동결건조 1, 그 외 0, 형태 정보가 없으면 빈칸(None)
        joined = '|'.join(codes)
        x['사료형태'] = None if not codes else int(joined in ('건식', '동결건조'))

        # 5-1) 라벨 단계 판정 (첫 번째로 걸린 사유만 기록)
        if not tokens:
            label_status = 'exclude_no_label'               # 기능 원문이 없음
        elif not x['label_curated']:
            label_status = 'exclude_label_not_curated'      # PetSmart 라벨을 글에서 자동 추출함
        elif not any(x[y] for y in Y):
            label_status = 'exclude_no_model_label'         # 기능은 있지만 9개 라벨에 해당 없음
        elif x['duplicate_flag']:
            label_status = 'exclude_source_duplicate'       # 사이트가 중복이라고 표시한 상품
        else:
            label_status = 'ok'

        # 5-2) 값 단계 판정
        dm = [x[dst] for _, dst in NUTRIENTS]
        known = [v for v in dm if v is not None]
        if known and sum(known) > 100:
            quality_status = 'exclude_composition_over_100'  # 건물기준 합계 100% 초과 (원본 표기 오류)
        elif moisture is not None and ((joined == '건식' and moisture > 40) or (joined == '습식' and moisture < 40)):
            quality_status = 'exclude_form_moisture_mismatch'  # 건식인데 수분 40% 초과, 습식인데 40% 미만
        elif len(codes) > 1:
            quality_status = 'exclude_multi_form'            # 형태가 두 개 이상 (예: 화식|습식)
        elif any(x[src] is None for src, _ in NUTRIENTS):
            quality_status = 'exclude_nutrient_missing'      # 영양성분 4개 중 원본 값이 없음
        elif moisture is None:
            quality_status = 'exclude_moisture_missing'      # 수분이 없어 건물기준 계산 불가
        else:
            quality_status = 'ok'

        x['label_status'], x['quality_status'] = label_status, quality_status
        status = label_status if label_status != 'ok' else (quality_status if quality_status != 'ok' else 'include')
        x['model_status'] = status  # 임시 판정. 용량 변형 중복은 작업 3에서 확정
        counter('Job2_Status', status)
        counter('Job2_Status_' + s, status)

        print(f"{s}|{x['product_id']}\t{json.dumps(x, ensure_ascii=True, sort_keys=True)}")


def reducer():
    records = (line.rstrip('\n').split('\t', 1) for line in sys.stdin)
    for _key, group in itertools.groupby(records, key=lambda r: r[0]):
        rows = [json.loads(v) for _, v in group]
        out = rows[0]  # Job 1에서 이미 상품당 1건으로 정리됨
        if len(rows) > 1:
            counter('Job2_Reduce', 'unexpected_duplicates', len(rows) - 1)
        counter('Job2_Reduce', 'output')
        print(json.dumps(out, ensure_ascii=True, sort_keys=True))


if __name__ == '__main__':
    (mapper if sys.argv[1] == 'map' else reducer)()
