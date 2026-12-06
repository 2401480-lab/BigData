"""Hadoop 작업 4: 최종 상품 선별 + 추가 출처 합치기 + 제외 사유 집계 (Hadoop Streaming 용).

사용법
  python3 select_dataset.py map
  python3 select_dataset.py reduce

입력 2개
  - 작업 3 결과 (Gold 4개 출처, JSON 한 줄 = 상품 1개)
  - additional_sources.csv (추가 출처 6곳, 이미 17열 형식으로 정리된 371건)

Mapper  : Gold 상품 중 model_status 가 include → 키 "M|출처|상품ID", 값 = model_dataset.csv 한 줄
          Gold 상품 중 그 외                   → 키 "E|출처|제외사유", 값 = 상품ID·상품명
          추가 출처 CSV 한 줄                    → 키 "M|출처|상품ID", 값 = 그 줄 그대로
Shuffle : 포함 상품은 상품별로, 제외 상품은 (출처, 제외사유)별로 모인다.
Reducer : M 키 → "MODEL<TAB>CSV 한 줄" 출력 (같은 출처·상품ID가 두 번 나오면 실패)
          E 키 → 제외 건수를 합산해 "SUMMARY<TAB>출처,사유,건수" 와
                 상품별 "EXCLUDED<TAB>출처,상품ID,상품명,사유" 출력
"""
import csv, io, itertools, json, re, sys

sys.stdin.reconfigure(encoding='utf-8'); sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

COLUMNS = ['출처', '상품ID', '상품명',
           '건물기준_조단백_pct', '건물기준_조지방_pct', '건물기준_조섬유_pct', '건물기준_조회분_pct',
           '사료형태',
           'is_digestive', 'is_skin_coat', 'is_joint_bone', 'is_weight_management', 'is_immune',
           'is_dental_oral', 'is_renal_urinary', 'is_vision', 'is_heart']


def counter(group, name, amount=1):
    print(f'reporter:counter:{group},{name},{amount}', file=sys.stderr)


def clean(text):
    """탭·줄바꿈이 있으면 Streaming 레코드가 깨지므로 그 글자만 공백으로 바꾼다 (나머지는 원문 그대로)."""
    return re.sub(r'[\t\r\n]', ' ', str(text))


def csv_line(values):
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator='').writerow(values)
    return buffer.getvalue()


def fmt(value):
    """None → 빈칸, 실수 → 22.35 / 25.0 처럼 표기"""
    if value is None:
        return ''
    return repr(value) if isinstance(value, float) else str(value)


def mapper():
    for line in sys.stdin:
        line = line.rstrip('\n').lstrip('﻿')
        if not line.strip():
            continue
        if line.startswith('{'):  # Gold 상품 (작업 3 결과)
            x = json.loads(line)
            x['출처'], x['상품ID'], x['상품명'] = x['source'], x['product_id'], clean(x['product_name'])
            if x['model_status'] == 'include':
                counter('Job4_Map', 'gold_include')
                print(f"M|{x['source']}|{x['product_id']}\t" + csv_line(fmt(x[c]) for c in COLUMNS))
            else:
                counter('Job4_Map', 'gold_exclude')
                print(f"E|{x['source']}|{x['model_status']}\t"
                      + json.dumps([x['product_id'], x['상품명']], ensure_ascii=True))
        else:  # 추가 출처 CSV
            row = next(csv.reader(io.StringIO(line)))
            if row[:2] == ['출처', '상품ID']:
                continue  # 머리글 줄
            counter('Job4_Map', 'additional_' + row[0])
            print(f"M|{row[0]}|{row[1]}\t" + csv_line(row))


def reducer():
    records = (line.rstrip('\n').split('\t', 1) for line in sys.stdin)
    for key, group in itertools.groupby(records, key=lambda r: r[0]):
        kind, source, rest = key.split('|', 2)
        values = [v for _, v in group]
        if kind == 'M':
            if len(values) > 1:
                raise ValueError(f'출처+상품ID 중복: {key}')
            print('MODEL\t' + values[0])
            counter('Job4_Reduce', 'model_rows_' + source)
        else:
            reason = rest
            print('SUMMARY\t' + csv_line([source, reason, len(values)]))
            for v in values:
                product_id, name = json.loads(v)
                print('EXCLUDED\t' + csv_line([source, product_id, name, reason]))
            counter('Job4_Reduce', 'excluded_rows', len(values))


if __name__ == '__main__':
    (mapper if sys.argv[1] == 'map' else reducer)()
