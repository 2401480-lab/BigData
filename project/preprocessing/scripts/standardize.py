"""Hadoop 작업 1: 공통 스키마 표준화 (Hadoop Streaming 용).

사용법
  python3 standardize.py map     # Mapper
  python3 standardize.py reduce  # Reducer

Mapper  : 출처마다 다른 열 이름을 공통 열(crude_protein_pct 등)로 바꾸고,
          영양성분 문자열을 숫자로 바꾼다.
          제형 원문에서 형태 단어를 모두 찾아 food_form_codes(예: ['건식'], ['화식', '습식'])로 기록하고,
          대분류 food_form(dry / wet / semi_moist / unknown)을 정한다.
          원본의 중복 표시(Zooplus is_dup, Pets at Home in_zooplus)와
          PetSmart 라벨 출처(hc_source: curated / text)도 함께 옮긴다.
          출력 키 = "출처|상품ID"
Shuffle : Hadoop이 같은 키(같은 상품)를 한 Reducer로 모은다.
Reducer : 같은 출처·상품ID가 여러 번 나오면 정보가 가장 많은 1건만 남긴다.

처리 건수는 Hadoop 카운터(stderr의 reporter:counter 줄)로도 남는다.
"""
import sys, json, re, itertools

sys.stdin.reconfigure(encoding='utf-8'); sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

NAMES = ['crude_protein_pct', 'crude_fat_pct', 'crude_fiber_pct', 'ash_pct', 'moisture_pct']
KO = ['조단백', '조지방', '조섬유', '조회분', '수분']          # 다나와·Zooplus·Pets at Home 열 이름
EN = ['crude_protein', 'crude_fat', 'crude_fiber', 'ash', 'moisture']  # PetSmart 열 이름
ID_FIELD = {'danawa': 'pcode', 'petsmart': 'web_style_id'}  # 나머지는 product_id
FORM_FIELD = {'zooplus': '사료형태', 'petsathome': 'food_format', 'petsmart': 'food_type'}
DUP_FIELD = {'zooplus': 'is_dup', 'petsathome': 'in_zooplus'}  # 사이트가 표시한 중복 상품
# 제형 단어 → 표준 코드. 원문에서 맞는 것을 모두 찾는다 (위에서부터 검사)
FORM_RULES = [
    (r'동결|freeze', '동결건조'), (r'에어드라이|air.?dr', '에어드라이'), (r'dehydrat', '탈수건조'),
    (r'화식|fresh|cooked', '화식'), (r'냉동|frozen', '냉동'), (r'topper|토퍼', '토퍼'),
    (r'snack|treat|간식', '간식'), (r'반건조|semi', '반건조'), (r'습식|wet|can|pouch|tray', '습식'),
    (r'건식|dry|kibble', '건식'), (r'액상|liquid|broth', '액상'), (r'분말|powder', '분말'),
]
DANAWA_FORM_WORDS = {'건식', '습식', '반건조', '동결건조', '액상', '분말', '화식', '에어드라이', '저온건조'}
NUMBER = re.compile(r'\s*(\d+(?:\.\d+)?)\s*%?\s*')


def counter(group, name, amount=1):
    """Hadoop Streaming 카운터 증가 (Job 결과 화면에 집계된다)."""
    print(f'reporter:counter:{group},{name},{amount}', file=sys.stderr)


def form_codes(text):
    """제형 원문 → 표준 코드 목록. 예: '습식 화식(조리식)' → ['화식', '습식']"""
    v = text.lower()
    return list(dict.fromkeys(code for pattern, code in FORM_RULES if re.search(pattern, v)))


def form_group(codes):
    """표준 코드 목록 → 대분류 dry / wet / semi_moist / unknown."""
    c = set(codes)
    if c & {'습식', '화식', '냉동'}:
        return 'wet'
    if '반건조' in c and '건식' not in c:
        return 'semi_moist'
    if c & {'건식', '동결건조', '에어드라이', '탈수건조'}:
        return 'dry'
    return 'wet' if '토퍼' in c else 'unknown'


def danawa_form_text(details):
    """다나와 상품상세정보에서 제형 칸만 뽑는다. 예: '소프트(반건조)', '화식(조리식)'"""
    def words(token):
        m = re.match(r'^(.*?)\((.*)\)$', token)
        return [token] + ([m.group(1).strip(), m.group(2).strip()] if m else [])
    tokens = [t.strip() for t in details.split('/')]
    return ' '.join(t for t in tokens if ':' not in t and any(w in DANAWA_FORM_WORDS for w in words(t)))


def parse_number(raw):
    """영양성분 문자열 → (숫자 또는 None, 문제 코드 목록).

    명백한 오타만 고친다: '19%%' → 19, '2..4%' → 2.4
    100을 넘는 값(예: '746%', '7600.0')은 의미를 추측하지 않고 결측 처리한다.
    """
    issues = []
    cleaned = raw.replace('%%', '%').replace('..', '.')
    if cleaned != raw:
        issues.append('typo_fixed')
    match = NUMBER.fullmatch(cleaned)
    if raw and not match:
        return None, issues + ['unparsed']
    if not match:
        return None, issues
    value = float(match.group(1))
    if not 0 <= value <= 100:
        return None, issues + ['out_of_range']
    return value, issues


def mapper():
    for line in sys.stdin:
        x = json.loads(line)
        s, r = x['source'], x['row']
        details = r.get('상품상세정보', '')  # 다나와는 영양·기능·제형이 이 한 칸에 '/'로 들어 있음
        ident = r.get(ID_FIELD.get(s, 'product_id'), '').strip()
        if not ident:
            raise ValueError(f'Missing product ID: {s} record {x["source_record"]}')
        out = {
            'source': s, 'product_id': ident, 'source_record': x['source_record'],
            'product_name': r.get('상품명' if s == 'danawa' else 'name', ''),
            'nutrition_raw': {}, 'parse_issues': [],
        }
        counter('Job1_Map', 'input_' + s)

        for name, ko, en in zip(NAMES, KO, EN):
            if s == 'danawa':
                hit = re.search(re.escape(ko) + r'\s*:\s*([^/]+)', details)
                raw = hit.group(1).strip() if hit else ''
            else:
                raw = r.get(en if s == 'petsmart' else ko, '').strip()
            out['nutrition_raw'][name] = raw
            value, issues = parse_number(raw)
            if s == 'petsmart' and r.get(en + '_unit', '') not in ('', '%') and value is not None:
                value, issues = None, issues + ['unit']
            for issue in issues:
                out['parse_issues'].append(f'{name}:{issue}')
                counter('Job1_ParseIssues', issue)
            out[name] = value
            if value is None:
                counter('Job1_Missing', name)

        if s == 'danawa':
            hit = re.search(r'기능\s*:\s*([^/]+)', details)
            label = hit.group(1).strip() if hit else ''
            raw_form = danawa_form_text(details)
            codes = form_codes(raw_form)
            label_field = '상품상세정보:기능'
        else:
            label_field = 'hc_final' if s == 'petsmart' else '기능'
            label = r.get(label_field, '')
            raw_form = r.get(FORM_FIELD[s], '')
            if s == 'petsmart':
                # 수집 범위가 'Dog > Food > Dry Food'라서 형태 단어가 없으면 건식으로 본다
                codes = form_codes(raw_form) or ['건식']
            else:
                # 카테고리 경로(예: 'Dry Dog Food')와 형태 칸을 함께 본다
                codes = form_codes(r.get('category', '') + '|' + raw_form)
        out.update(health_label_raw=label, label_source_field=label_field,
                   food_form_raw=raw_form, food_form_codes=codes, food_form=form_group(codes),
                   # 사이트가 '중복'으로 표시한 상품 (Zooplus 안의 중복, Zooplus에도 있는 Pets at Home 상품)
                   duplicate_flag=r.get(DUP_FIELD.get(s, ''), '') == 'True',
                   # PetSmart 라벨은 사람이 고른 것(curated)만 쓴다. 다른 출처는 사이트 공식 분류
                   label_curated=(r.get('hc_source', '') == 'curated') if s == 'petsmart' else True)
        counter('Job1_FoodForm', out['food_form'])
        if len(codes) > 1:
            counter('Job1_FoodForm', 'multi_value')
        if out['duplicate_flag']:
            counter('Job1_Flags', 'duplicate_flag')
        print(s + '|' + ident + '\t' + json.dumps(out, ensure_ascii=True, sort_keys=True))


def reducer():
    records = (line.rstrip('\n').split('\t', 1) for line in sys.stdin)
    for _key, group in itertools.groupby(records, key=lambda x: x[0]):
        rows = [json.loads(v) for _, v in group]
        # 영양성분이 더 많이 채워진 것 → 라벨이 있는 것 → 원본에서 먼저 나온 것 순
        rows.sort(key=lambda x: (-sum(x[n] is not None for n in NAMES),
                                 -bool(x['health_label_raw']), x['source_record']))
        out = rows[0]
        out['duplicate_count'] = len(rows) - 1
        counter('Job1_Reduce', 'output_' + out['source'])
        if len(rows) > 1:
            counter('Job1_Reduce', 'duplicates_removed', len(rows) - 1)
        print(json.dumps(out, ensure_ascii=True, sort_keys=True))


if __name__ == '__main__':
    (mapper if sys.argv[1] == 'map' else reducer)()
