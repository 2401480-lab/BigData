"""발표용 MapReduce 동작 시뮬레이션 HTML 생성.

사용법: python scripts/make_simulation.py
입력  : 실제 파이프라인 결과 (input/00_gold_raw.jsonl, output/02_preprocessed.jsonl,
        output/dataset_profile.json, output/exclusion_summary.csv, output/job*_hadoop.log)
출력  : output/mapreduce_simulation.html

샘플 10개 상품은 실제 데이터에서 골랐고, 값은 실제 Hadoop 결과 그대로다.
"""
import csv, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output'

# 단계별로 다른 결과가 나오는 실제 상품 10개 (출처, 상품ID)
SAMPLE_KEYS = [
    ('danawa', '99806726'),     # 건식·수분 결측 → 10% 보정 → 통과
    ('zooplus', '2645189'),     # 습식·수분 있음 → 통과 (라벨 5개)
    ('petsathome', 'P3402'),    # 건식·수분 결측 → 보정 → 심장 라벨 통과
    ('petsmart', '21059'),      # PetSmart 통과
    ('zooplus', '217241'),      # 'Hair-, fur- & skin care' 구분자 처리 → 통과
    ('petsmart', '76013'),      # 조회분 없음 → 제외
    ('zooplus', '1947816'),     # 기능 원문 없음 → 제외
    ('petsathome', '7145776P'), # 저알러지만 → 9개 라벨 해당 없음 → 제외
    ('danawa', '101194454'),    # 수분 '746%' → 결측, 습식이라 보정 안 함 → 제외
    ('danawa', '103695923'),    # 합계 100% 초과 → 제외
]
Y = ['is_digestive', 'is_skin_coat', 'is_joint_bone', 'is_weight_management', 'is_immune',
     'is_dental_oral', 'is_renal_urinary', 'is_vision', 'is_heart']
DM = ['건물기준_조단백_pct', '건물기준_조지방_pct', '건물기준_조섬유_pct', '건물기준_조회분_pct']
NUT = ['crude_protein_pct', 'crude_fat_pct', 'crude_fiber_pct', 'ash_pct', 'moisture_pct']


def raw_view(source, row):
    """원본 CSV에서 영양·기능·제형과 관련된 칸만 보여준다."""
    if source == 'danawa':
        parts = [p.strip() for p in row['상품상세정보'].split('/')]
        keep = [p for p in parts if re.match(r'(조단백|조지방|조섬유|조회분|수분|기능)\s*:', p)
                or p in ('건식', '습식', '반건조', '간식', '동결건조')]
        return [['상품상세정보', ' / '.join(keep)]]
    if source == 'petsmart':
        cols = ['crude_protein', 'crude_fat', 'crude_fiber', 'ash', 'moisture', 'food_type', 'hc_final']
    else:
        form = {'zooplus': '사료형태', 'petsathome': 'food_format'}[source]
        cols = ['조단백', '조지방', '조섬유', '조회분', '수분', form, '기능']
    return [[c, row.get(c, '')] for c in cols]


def parse_log(path):
    text = path.read_text(encoding='utf-8', errors='replace')
    grab = lambda pat: (re.search(pat, text) or [None, None])[1]
    return {
        'name': grab(r'mapreduce\.job\.name=(\S+)') or '',
        'id': grab(r'Job (job_\d+_\d+) completed successfully'),
        'maps': grab(r'Launched map tasks=(\d+)'),
        'reduces': grab(r'Launched reduce tasks=(\d+)'),
        'map_in': grab(r'Map input records=(\d+)'),
        'map_out': grab(r'Map output records=(\d+)'),
        'groups': grab(r'Reduce input groups=(\d+)'),
        'red_out': grab(r'Reduce output records=(\d+)'),
    }


def main():
    raw = {}
    with open(ROOT / 'input' / '00_gold_raw.jsonl', encoding='utf-8') as f:
        for line in f:
            x = json.loads(line)
            s, r = x['source'], x['row']
            pid = r.get({'danawa': 'pcode', 'petsmart': 'web_style_id'}.get(s, 'product_id'), '').strip()
            raw[(s, pid)] = x
    pre = {}
    with open(OUT / '02_preprocessed.jsonl', encoding='utf-8') as f:
        for line in f:
            p = json.loads(line)
            pre[(p['source'], p['product_id'])] = p

    samples = []
    for i, key in enumerate(SAMPLE_KEYS):
        p, x = pre[key], raw[key]
        samples.append({
            'key': f'{key[0]}|{key[1]}', 'src': key[0], 'id': key[1], 'name': p['product_name'],
            'split': 0 if i < 5 else 1, 'rec': x['source_record'], 'raw': raw_view(key[0], x['row']),
            'std': [p[n] for n in NUT], 'form': p['food_form'], 'label': p['health_label_raw'],
            'issues': p['parse_issues'], 'mm': p['moisture_method'], 'mu': p['moisture_used'],
            'dm': [p[c] for c in DM], 'cats': p['standard_categories'], 'y': [p[y] for y in Y],
            'feed': p['사료형태'], 'status': p['model_status'],
        })

    profile = json.loads((OUT / 'dataset_profile.json').read_text(encoding='utf-8'))
    with open(OUT / 'exclusion_summary.csv', encoding='utf-8-sig', newline='') as f:
        summary = list(csv.DictReader(f))
    data = {
        'samples': samples,
        'raw_total': 8454,
        'final_total': profile['rows'],
        'final_by_source': profile['rows_by_source'],
        'excluded_by_reason': profile['excluded_by_reason'],
        'excluded_total': sum(int(r['건수']) for r in summary),
        'labels': profile['label_positive'],
        'imputed': profile['moisture_imputed_rows'],
        'jobs': [parse_log(OUT / f'job{n}_hadoop.log') for n in (1, 2, 3)],
    }
    names = ['dogfood-v2-job1-standardize', 'dogfood-v2-job2-nutrition-label', 'dogfood-v2-job3-select-dataset']
    for job, name in zip(data['jobs'], names):
        job['name'] = job['name'] or name
    template = (ROOT / 'scripts' / 'simulation_template.html').read_text(encoding='utf-8')
    page = template.replace('__DATA__', json.dumps(data, ensure_ascii=False))
    # 아티팩트용: 문서 뼈대(doctype/head/body)는 게시할 때 붙으므로 본문만 저장
    (OUT / 'mapreduce_simulation_artifact.html').write_text(page, encoding='utf-8')
    # 로컬 실행용: 브라우저에서 바로 열 수 있게 문서 뼈대를 붙여 저장
    local = ('<!DOCTYPE html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
             '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
             '</head>\n<body style="margin:0">\n' + page + '\n</body>\n</html>\n')
    (OUT / 'mapreduce_simulation.html').write_text(local, encoding='utf-8')
    print('output/mapreduce_simulation.html', len(local), 'bytes (로컬)')
    print('output/mapreduce_simulation_artifact.html', len(page), 'bytes (아티팩트)')


if __name__ == '__main__':
    main()
