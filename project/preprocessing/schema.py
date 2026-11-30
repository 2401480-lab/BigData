"""통합 스키마: data/00_reference/schema.csv를 읽어 스키마 객체로 만든다.

schema.csv가 통합 데이터 열 정의의 유일한 원본이다 (한 행 = 속성 1개, 행 순서 = 통합 데이터 열 순서).
열을 추가·수정하려면 schema.csv를 고친 뒤 build_dataset.py를 다시 실행한다.
이 모듈은 CSV를 읽고 형식을 검사하며, 통합 데이터가 스키마와 맞는지 확인만 한다.

직접 실행하면 schema.csv 형식만 검사한다.
  python project/preprocessing/schema.py
"""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from pandas.api import types as ptypes

PROJECT = Path(__file__).resolve().parents[1]
SCHEMA_CSV = PROJECT / "data/00_reference/schema.csv"

SOURCES = ["danawa", "zooplus", "petsathome", "petsmart"]
HEADER = ["속성명", "그룹", "타입", "단위", "설명", "병합유형", *[f"{s}_원본" for s in SOURCES], "단위환산_규칙"]
TYPES = {"문자열", "문자열(복수)", "범주", "범주(복수)", "불리언", "정수", "실수"}


class SchemaError(ValueError):
    """schema.csv 형식 오류 또는 데이터와 스키마의 불일치."""


@dataclass(frozen=True)
class Attribute:
    name: str
    group: str
    type: str
    unit: str
    description: str
    sources: dict  # {출처: 원본 컬럼 설명}, 해당 출처에 없으면 키가 없다
    rule: str


def load_schema(path=SCHEMA_CSV):
    """schema.csv를 읽어 Attribute 목록(행 순서 = 통합 데이터 열 순서)을 돌려준다."""
    table = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    if list(table.columns) != HEADER:
        raise SchemaError(f"schema.csv 머리글이 다름\n  기대: {HEADER}\n  실제: {list(table.columns)}")

    schema, errors = [], []
    for n, row in enumerate(table.to_dict("records"), start=2):
        if not row["속성명"]:
            errors.append(f"{n}번째 줄: 속성명 없음")
        if row["타입"] not in TYPES:
            errors.append(f"{row['속성명']}: 알 수 없는 타입 '{row['타입']}' (허용: {', '.join(sorted(TYPES))})")
        sources = {s: row[f"{s}_원본"] for s in SOURCES if row[f"{s}_원본"]}
        if not sources:
            errors.append(f"{row['속성명']}: 원본 칸이 모두 비어 있음")
        schema.append(Attribute(row["속성명"], row["그룹"], row["타입"], row["단위"], row["설명"],
                                sources, row["단위환산_규칙"]))
    names = [a.name for a in schema]
    errors += [f"속성명 중복: {name}" for name in sorted({x for x in names if names.count(x) > 1})]
    if errors:
        raise SchemaError("schema.csv 오류\n  " + "\n  ".join(errors))
    return schema


def validate_dataset(df, schema):
    """통합 데이터의 컬럼 이름·순서·타입이 스키마와 일치하는지 검사한다."""
    expected = [a.name for a in schema]
    errors = []
    if list(df.columns) != expected:
        missing = [c for c in expected if c not in df.columns]
        extra = [c for c in df.columns if c not in expected]
        errors.append(f"컬럼 불일치 - 누락: {missing}, 스키마에 없음: {extra}"
                      if missing or extra else "컬럼 순서가 스키마와 다름")
    checks = {"실수": ptypes.is_numeric_dtype, "정수": ptypes.is_numeric_dtype, "불리언": ptypes.is_bool_dtype}
    for a in schema:
        check = checks.get(a.type)
        if a.name in df.columns and check and df[a.name].notna().any() and not check(df[a.name]):
            errors.append(f"{a.name}: 스키마 타입 '{a.type}'인데 데이터 타입이 {df[a.name].dtype}")
    if errors:
        raise SchemaError("통합 데이터가 스키마와 다름\n  " + "\n  ".join(errors))


if __name__ == "__main__":
    schema = load_schema()
    print(f"스키마 OK: 속성 {len(schema)}개 ({SCHEMA_CSV.relative_to(PROJECT)})")
