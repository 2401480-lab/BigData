"""Hadoop 작업 3: 용량만 다른 같은 상품 정리 (Hadoop Streaming 용).

사용법
  python3 dedup_variants.py map
  python3 dedup_variants.py reduce

같은 출처 안에서 상품명의 용량 표기(1.5kg, 400g, 24 x 800g 등)를 빼면 이름이 같은 상품은
용량만 다른 같은 상품으로 본다. 이런 상품이 학습용과 평가용에 나뉘어 들어가면 모델 성능이
실제보다 좋게 나오므로 원본에서 먼저 나온 1건만 남긴다.

Mapper  : 라벨 단계 판정을 통과한 상품(label_status == ok)
            → 키 "V|출처|용량을 뺀 상품명"   (같은 상품끼리 모이게)
          나머지 상품
            → 키 "P|출처|상품ID"            (그대로 통과)
Shuffle : 같은 출처·같은 기본 이름의 상품이 한 Reducer로 모인다.
Reducer : V 그룹은 원본 순서(source_record)가 가장 빠른 1건만 남기고,
          나머지는 model_status = exclude_size_variant 로 바꾼다.
"""
import itertools, json, re, sys

sys.stdin.reconfigure(encoding='utf-8'); sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# 용량·수량 표기: "1.5kg", "(400g)", "130ml", "2.26 kg x 2개" 등
SIZE = re.compile(r"\s*\(?\d+(?:\.\d+)?\s*(?:kg|g|ml|m|lb|lbs|oz)\b\)?(?:\s*[xX×*]\s*\d+\s*(?:개|팩|ea)?)?")


def counter(group, name, amount=1):
    print(f'reporter:counter:{group},{name},{amount}', file=sys.stderr)


def base_name(name):
    """상품명 → 용량 표기를 뺀 기본 이름. 예: 'Lukullus Menu 24 x 400g' → 'lukullus menu'"""
    return re.sub(r'\s+', ' ', SIZE.sub('', name.lower())).strip()


def mapper():
    for line in sys.stdin:
        x = json.loads(line)
        if x['label_status'] == 'ok':
            key = f"V|{x['source']}|{base_name(x['product_name'])}"
            counter('Job3_Map', 'variant_candidate')
        else:
            key = f"P|{x['source']}|{x['product_id']}"
            counter('Job3_Map', 'pass_through')
        print(key + '\t' + json.dumps(x, ensure_ascii=True, sort_keys=True))


def reducer():
    records = (line.rstrip('\n').split('\t', 1) for line in sys.stdin)
    for key, group in itertools.groupby(records, key=lambda r: r[0]):
        rows = sorted((json.loads(v) for _, v in group), key=lambda x: x['source_record'])
        if key.startswith('V|'):
            counter('Job3_Reduce', 'variant_groups')
            for i, x in enumerate(rows):
                x['variant_group_size'] = len(rows)
                if i > 0:  # 원본에서 먼저 나온 1건만 남긴다
                    x['model_status'] = 'exclude_size_variant'
                    x['variant_kept_id'] = rows[0]['product_id']
                    counter('Job3_Reduce', 'size_variant_removed')
        for x in rows:
            counter('Job3_Status', x['model_status'])
            print(json.dumps(x, ensure_ascii=True, sort_keys=True))


if __name__ == '__main__':
    (mapper if sys.argv[1] == 'map' else reducer)()
