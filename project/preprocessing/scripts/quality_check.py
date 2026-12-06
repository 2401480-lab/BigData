"""품질 점검: 생성한 model_dataset.csv가 규칙대로 만들어졌는지 스스로 점검한다.

사용법: python scripts/quality_check.py
출력  : output/quality_check.csv (점검 항목별 결과), output/dataset_profile.json (요약 통계)
"""
import csv, collections, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output'
sys.path.insert(0, str(ROOT / 'scripts'))
from select_dataset import COLUMNS  # noqa: E402
from dedup_variants import base_name  # noqa: E402

X = COLUMNS[3:7]
Y = COLUMNS[8:]
GOLD = ['danawa', 'zooplus', 'petsathome', 'petsmart']
NUT = ['crude_protein_pct', 'crude_fat_pct', 'crude_fiber_pct', 'ash_pct']


def read_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def main():
    rows = read_csv(OUT / 'model_dataset.csv')
    summary = read_csv(OUT / 'exclusion_summary.csv')
    additional = read_csv(ROOT / 'input' / 'additional_sources.csv')
    with open(OUT / 'model_dataset.csv', encoding='utf-8-sig', newline='') as f:
        header = next(csv.reader(f))
    final = {}
    with open(OUT / '03_dedup.jsonl', encoding='utf-8') as f:
        for line in f:
            r = json.loads(line)
            final[(r['source'], r['product_id'])] = r
    raw_count = json.loads((ROOT / 'input' / 'input_manifest.json').read_text(encoding='utf-8'))['records']

    gold = [r for r in rows if r['출처'] in GOLD]
    extra = [r for r in rows if r['출처'] not in GOLD]
    excluded = sum(int(r['건수']) for r in summary)
    keys = collections.Counter((r['출처'], r['상품ID']) for r in rows)
    bases = collections.Counter((r['출처'], base_name(r['상품명'])) for r in gold)
    xs = [[float(r[c]) for c in X] for r in rows]
    info = [final[(r['출처'], r['상품ID'])] for r in gold]

    # Gold 최종 행의 건물기준 값을 작업 2 규칙으로 다시 계산해 일치하는지 확인
    recomputed_bad = 0
    for r, p in zip(gold, info):
        m = p['moisture_used']
        for c, src in zip(X, NUT):
            if abs(round(p[src] / (1 - m / 100) * 100) / 100 - float(r[c])) > 1e-9:
                recomputed_bad += 1
    wrong_impute = sum(p['moisture_method'] == 'dry_imputed_10pct' and p['food_form_codes'] != ['건식']
                       for p in final.values())
    blank_other = sum(r[c] == '' for r in rows for c in COLUMNS if c != '사료형태')

    checks = [
        ('열 구조', '17개 열, 정해진 순서', header == COLUMNS, f'{len(header)}개'),
        ('Gold 행 수 연결', '원본 = Gold 최종 + 제외', raw_count == len(gold) + excluded,
         f'{raw_count:,} = {len(gold):,} + {excluded:,}'),
        ('추가 출처', 'additional_sources.csv 전부 포함', len(extra) == len(additional),
         f'{len(extra)} / {len(additional)}'),
        ('상품 중복', '출처+상품ID 중복 0건', all(v == 1 for v in keys.values()),
         f'{sum(v > 1 for v in keys.values())}건'),
        ('사이트 표시 중복', 'Gold 최종 행에 중복 표시 상품 0건', not any(p['duplicate_flag'] for p in info),
         f'{sum(p["duplicate_flag"] for p in info)}건'),
        ('용량 변형 중복', 'Gold 최종 행에 같은 기본 이름 0건', all(v == 1 for v in bases.values()),
         f'{sum(v > 1 for v in bases.values())}건'),
        ('형태 복수값', 'Gold 최종 행에 형태 2개 이상 0건', all(len(p['food_form_codes']) <= 1 for p in info),
         f'{sum(len(p["food_form_codes"]) > 1 for p in info)}건'),
        ('빈 칸', '사료형태 외 빈 칸 0개', blank_other == 0, f'{blank_other}개'),
        ('X 범위', '건물기준 값 모두 0~100', all(0 <= v <= 100 for x in xs for v in x),
         f'최소 {min(min(x) for x in xs)}, 최대 {max(max(x) for x in xs)}'),
        ('X 합계', '건물기준 4개 합계 100 이하', all(sum(x) <= 100 + 1e-9 for x in xs),
         f'최대 {max(sum(x) for x in xs):.2f}'),
        ('계산 재현', 'Gold 값을 작업 2 규칙으로 다시 계산해도 같음', recomputed_bad == 0, f'불일치 {recomputed_bad}개'),
        ('Y 값', 'Y는 0 또는 1만', all(r[y] in ('0', '1') for r in rows for y in Y), ''),
        ('라벨 보유', '모든 행에 라벨 1개 이상', all(any(r[y] == '1' for y in Y) for r in rows),
         f'라벨 없는 행 {sum(not any(r[y] == "1" for y in Y) for r in rows)}건'),
        ('사료형태 값', '1, 0, 빈칸(형태 정보 없음)만', all(r['사료형태'] in ('0', '1', '') for r in rows),
         f'빈칸 {sum(r["사료형태"] == "" for r in rows)}건'),
        ('수분 보정 규칙', "'건식' 하나가 아닌 상품에 10% 보정 0건", wrong_impute == 0, f'{wrong_impute}건'),
    ]
    with open(OUT / 'quality_check.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['점검 항목', '기준', '결과', '세부'])
        for name, rule, ok, detail in checks:
            w.writerow([name, rule, '통과' if ok else '실패', detail])

    sources = list(dict.fromkeys(GOLD + sorted({r['출처'] for r in extra})))
    profile = {
        'rows': len(rows),
        'gold_rows': len(gold),
        'additional_rows': len(extra),
        'rows_by_source': {s: sum(r['출처'] == s for r in rows) for s in sources},
        'excluded_by_reason': {},
        'label_positive': {y: sum(r[y] == '1' for r in rows) for y in Y},
        'labels_per_row': dict(sorted(collections.Counter(sum(r[y] == '1' for y in Y) for r in rows).items())),
        'feed_form': dict(collections.Counter(r['사료형태'] for r in rows)),
        'moisture_imputed_gold_rows': sum(p['moisture_method'] == 'dry_imputed_10pct' for p in info),
        'x_stats': {c: {'min': min(x[i] for x in xs), 'median': sorted(x[i] for x in xs)[len(xs) // 2],
                        'max': max(x[i] for x in xs)} for i, c in enumerate(X)},
        'sha256': hashlib.sha256((OUT / 'model_dataset.csv').read_bytes()).hexdigest(),
    }
    for r in summary:
        profile['excluded_by_reason'][r['제외사유']] = profile['excluded_by_reason'].get(r['제외사유'], 0) + int(r['건수'])
    (OUT / 'dataset_profile.json').write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding='utf-8')

    failed = [c[0] for c in checks if not c[2]]
    print(json.dumps({'checks': len(checks), 'failed': failed}, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
