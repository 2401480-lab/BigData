import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'data' / '01_raw'  # project/data/01_raw
FILES = {'danawa': 'danawa_dogfood.csv', 'zooplus': 'zooplus_dog_food.csv', 'petsathome': 'petsathome_dog_food.csv', 'petsmart': 'petsmart_dryfood_product.csv'}
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    output = ROOT / 'input'
    output.mkdir(exist_ok=True)
    target = output / '00_gold_raw.jsonl'
    audit = []
    for filename in FILES.values():
        if not (SOURCE / filename).is_file():
            raise FileNotFoundError(SOURCE / filename)
    with target.open('w', encoding='utf-8', newline='\n') as writer:
        for source, filename in FILES.items():
            path = SOURCE / filename
            before = digest(path)
            with path.open(encoding='utf-8-sig', newline='') as reader:
                rows = list(csv.DictReader(reader, strict=True))
            assert all(None not in row and all(v is not None for v in row.values()) for row in rows), filename
            for index, row in enumerate(rows, 1):
                writer.write(json.dumps({'source': source, 'source_record': index, 'row': row}, ensure_ascii=True) + '\n')
            assert digest(path) == before
            audit.append({'source': source, 'file': path.relative_to(ROOT.parent).as_posix(), 'records': len(rows), 'sha256': before})
    count = 0
    with target.open(encoding='utf-8') as reader:
        for source, filename in FILES.items():
            with (SOURCE / filename).open(encoding='utf-8-sig', newline='') as original:
                for index, row in enumerate(csv.DictReader(original, strict=True), 1):
                    actual = json.loads(next(reader))
                    assert actual == {'source': source, 'source_record': index, 'row': row}
                    count += 1
        assert reader.read() == ''
    manifest = {'sources': audit, 'output': target.relative_to(ROOT.parent).as_posix(), 'records': count, 'output_sha256': digest(target), 'roundtrip_verified': True}
    (output / 'input_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    table = '\n'.join(f"| {x['source']} | {x['records']:,} |" for x in audit)
    report = f'''# 1단계 보고서: 입력 파일 안전화

## 목적과 수행 내용

Gold CSV 4개를 읽어 상품 한 건당 JSON 한 줄로 변환했다. 컬럼명, 영양성분, 기능 라벨은 아직 변경하지 않았다. 셀 내부 개행은 JSON 이스케이프로 보존했다. 한글과 특수 줄 구분 문자도 이스케이프했으므로 편집기에서 `\\u` 표기가 보일 수 있지만 JSON을 읽으면 원래 문자열로 복원된다.

## 출처별 처리 건수

| 출처 | 상품 수 |
|---|---:|
{table}
| 합계 | {count:,} |

## 파일과 역할

- 입력: `{SOURCE}`의 Gold CSV 4개. 원본은 변경하지 않았다.
- `scripts/prepare_input.py`: 이번 변환과 원본 대조 검증을 재실행하는 코드.
- `input/00_gold_raw.jsonl`: 다음 MapReduce 작업에 사용할 입력. source는 출처, source_record는 원본의 상품 순번, row는 원본 컬럼과 값 전체다.
- `input/input_manifest.json`: 파일별 건수, 원본과 출력 SHA-256 해시, 검증 결과. 해시는 이후 원본 변경 여부를 확인하는 지문이다.

## 검증 결과

- JSONL {count:,}줄 전체를 다시 파싱하고 원본 CSV의 각 상품과 모든 필드 값을 대조: 일치.
- CSV 열 수 불일치 검사: 통과.
- 변환 전후 원본 해시 비교: 동일.
- 결측값 채우기, 행 제외, 중복 제거: 이번 단계에서 수행하지 않음.
- Hadoop 작업 실행: 아직 수행하지 않음. 이번 단계는 실행 전 입력 준비다.

## 다음 단계와 주의 사항

2단계에서 공통 컬럼명·제형을 표준화하고 출처와 상품 ID 기준으로 그룹화한다. 수분 보정 및 건물기준 환산은 이후 단계다.

현재 모델링 파일에는 Gold 4개 이외 출처도 있으므로, 이번 입력만으로 기존 model_dataset.csv 전체를 동일하게 재현한다고 단정할 수 없다. 최종 비교 단계에서는 동일한 열 구조와 동일한 데이터 내용 여부를 구분해 보고해야 한다. 기존 모델링 파일은 변경하지 않았다.
'''
    (ROOT / '01_INPUT_PREPARATION_REPORT.md').write_text(report, encoding='utf-8')
    print(json.dumps({'records': count, 'verified': True, 'sources': {a['source']: a['records'] for a in audit}}))

if __name__ == '__main__':
    main()
