"""검증: 하둡으로 만든 model_dataset.csv와 최종 기준 파일을 한 칸씩 대조한다.

사용법: python scripts/compare_target.py <기준 model_dataset.csv 경로>
출력  : output/target_comparison.json

규칙은 기존 전처리 코드(export_training_input.py, build_dataset.py)에서 옮겼다.
이 스크립트는 결과를 만드는 데 쓰지 않고, 다 만든 뒤 맞게 만들었는지 확인할 때만 쓴다.
"""
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, {(r['출처'], r['상품ID']): r for r in reader}


def main(target_path):
    cols_a, ours = load(ROOT / 'output' / 'model_dataset.csv')
    cols_t, target = load(target_path)
    both = ours.keys() & target.keys()
    diffs = [{'출처': k[0], '상품ID': k[1], '열': c, '하둡': ours[k][c], '기준': target[k][c]}
             for k in sorted(both) for c in cols_t if ours[k][c] != target[k][c]]
    result = {
        'columns_equal': cols_a == cols_t,
        'rows_ours': len(ours), 'rows_target': len(target), 'rows_both': len(both),
        'only_ours': sorted('|'.join(k) for k in ours.keys() - target.keys()),
        'only_target': sorted('|'.join(k) for k in target.keys() - ours.keys()),
        'cell_differences': len(diffs), 'examples': diffs[:20],
    }
    (ROOT / 'output' / 'target_comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                                           encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'examples'}, ensure_ascii=False))
    return 0 if result['columns_equal'] and not diffs and not result['only_ours'] and not result['only_target'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
