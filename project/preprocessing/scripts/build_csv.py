"""HDFS에서 내려받은 작업 4 결과를 최종 CSV 파일로 나눈다 (Hadoop 실행 후 로컬에서 실행).

사용법: python build_csv.py <04_job4_output.tsv> <출력 폴더>

  MODEL    줄 → model_dataset.csv          (최종 모델 입력, 17열)
  SUMMARY  줄 → exclusion_summary.csv      (출처·제외사유별 건수)
  EXCLUDED 줄 → excluded_products.csv      (제외된 상품 목록과 사유)

행 순서
  model_dataset.csv : Gold 4개 출처(danawa → zooplus → petsathome → petsmart)는 출처 안에서 원본 순서
                      (03_dedup.jsonl의 source_record), 그 뒤 추가 출처는 additional_sources.csv에 적힌 순서.
                      Hadoop 이전 전처리가 만들던 파일과 같은 순서라, 같은 fold 분할로 모델링 결과를 재현할 수 있다.
  나머지 두 파일    : 출처(Gold 4개 → 추가 출처) → 상품ID 순.
"""
import csv, io, json, sys
from pathlib import Path

from select_dataset import COLUMNS

ORDER = {'danawa': 0, 'zooplus': 1, 'petsathome': 2, 'petsmart': 3}  # 그 외 추가 출처는 뒤에 이름순
ROOT = Path(__file__).resolve().parents[1]


def original_order(out_dir):
    """(출처, 상품ID) → 원본 순서. Gold는 작업 3 결과의 source_record, 추가 출처는 CSV의 행 순서."""
    order = {}
    with open(Path(out_dir) / '03_dedup.jsonl', encoding='utf-8') as f:
        for line in f:
            x = json.loads(line)
            order[(x['source'], x['product_id'])] = (ORDER[x['source']], x['source_record'])
    with open(ROOT / 'input' / 'additional_sources.csv', encoding='utf-8-sig', newline='') as f:
        for i, row in enumerate(csv.DictReader(f)):
            order[(row['출처'], row['상품ID'])] = (len(ORDER), i)
    return order


def main(src, out_dir):
    out_dir = Path(out_dir)
    parts = {'MODEL': [], 'SUMMARY': [], 'EXCLUDED': []}
    with open(src, encoding='utf-8') as f:
        for line in f:
            kind, value = line.rstrip('\n').split('\t', 1)
            parts[kind].append(next(csv.reader(io.StringIO(value))))
    key = lambda r: (ORDER.get(r[0], 9), r[0], r[1])
    order = original_order(out_dir)
    files = [
        ('model_dataset.csv', COLUMNS, sorted(parts['MODEL'], key=lambda r: order[(r[0], r[1])])),
        ('exclusion_summary.csv', ['출처', '제외사유', '건수'], sorted(parts['SUMMARY'], key=key)),
        ('excluded_products.csv', ['출처', '상품ID', '상품명', '제외사유'], sorted(parts['EXCLUDED'], key=key)),
    ]
    for name, header, rows in files:
        with open(out_dir / name, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
        print(f'{name}: {len(rows)} rows')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
