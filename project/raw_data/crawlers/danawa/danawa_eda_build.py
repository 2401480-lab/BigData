"""다나와 강아지 사료 EDA용 상품당 1행 CSV 생성.

입력 (--indir):  danawa_spec_long.csv (danawa_spec_dist.py 산출물), danawa_dogfood.csv (danawa_crawler.py 산출물)
출력 (--outdir): danawa_eda.csv (UTF-8 BOM)
실행:  python danawa_eda_build.py --indir crawling/danawa --outdir D:\\

컬럼 규칙
- 영양소(조단백~수분): '%' 숫자. 0~100 밖이면 결측. '(DM)' 표기 값은 건물기준 컬럼에만 넣고 원물기준은 결측.
- 건물기준 조단백/조지방 = 값 x 100 / (100 - 수분)  (수분이 있을 때)
- 다중값(주 단백질원, 기능, 인증, 주요성분, 나이, 크기): 쉼표로 이은 문자열
- ~여부: 0/1
- 크기: 습식은 '해당없음'
- 사료여부: 제형 정보가 없거나 분유·용품 태그가 붙은 상품은 0 (행은 남겨 두고 필터용으로 사용)
"""
import argparse, os, re
import numpy as np
import pandas as pd

NUTRIENTS = ["조단백", "조지방", "조섬유", "칼슘", "인", "조회분", "수분"]
MULTI = ["주 단백질원", "기능", "인증", "주요성분"]
FORM = {"건식": "건식", "습식": "습식", "소프트(반건조)": "반건조", "반건조(소프트건식)": "반건조"}
PROCESS = {"동결건조": "동결건조", "에어드라이": "에어드라이", "화식(조리식)": "화식", "화식": "화식",
           "저온건조": "저온건조", "액상": "액상", "분말": "분말"}
PACK = {"캔": "캔", "파우치": "파우치"}
SIZE = {"스몰(~8mm)": "스몰(~8mm)", "작은입자(~8mm)": "스몰(~8mm)", "작은알갱이": "스몰(~8mm)", "7mm": "스몰(~8mm)",
        "미디움(~13mm)": "미디움(~13mm)", "중간입자(~12mm)": "미디움(~13mm)", "9mm": "미디움(~13mm)",
        "라지(14mm~)": "라지(14mm~)", "큰입자(13mm~)": "라지(14mm~)"}
AGE = {"전연령": "전연령", "전연령용": "전연령", "어덜트": "어덜트", "성견용": "어덜트", "성견용(1년이상)": "어덜트",
       "퍼피": "퍼피", "시니어": "시니어"}
FLAGS = {  # 컬럼명: (태그, '알레르기 예방' 키 값)
    "무방부제여부": ({"무방부제"}, set()),
    "무합성보존제여부": ({"무합성보존제"}, set()),
    "GMOFree여부": ({"GMOFree", "non-GMO"}, set()),
    "가수분해여부": ({"가수분해"}, {"가수분해단백질"}),
    "그레인프리여부": ({"그레인프리"}, {"그레인프리"}),
    "무색소여부": ({"무색소"}, set()),
    "처방식여부": ({"처방식"}, {"처방식"}),
}
NON_FOOD = {"강아지용품", "분유·우유", "사료/분유", "강아지분유", "펫밀크"}


def pct(v):
    """'24%' -> 24.0, '(DM)18.4%' -> ('dm', 18.4), 범위 밖/해석 불가 -> nan"""
    dm = "(DM)" in v
    m = re.search(r"\d+(?:\.+\d+)?", v)
    if not m:
        return dm, np.nan
    x = float(re.sub(r"\.+", ".", m.group()))
    return dm, x if 0 <= x <= 100 else np.nan


def ordered(vals, mapping):
    order = list(dict.fromkeys(mapping.values()))
    return ", ".join(sorted(set(vals), key=order.index))


def weight_kg(name):
    """상품명에서 총중량(kg). '3kg + 파우치 85g*12개' 처럼 + 로 묶인 구성은 합산."""
    name = re.sub(r"\([^)]*\)", "", name)
    total, found = 0.0, False
    for part in name.split("+"):
        m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g)\b(?:\s*[x*×]\s*(\d+))?", part, re.I)
        if m:
            w = float(m.group(1)) * (1 if m.group(2).lower() == "kg" else 0.001)
            total += w * (int(m.group(3)) if m.group(3) else 1)
            found = True
    return round(total, 3) if found else np.nan


def unit_price_kg(s):
    m = re.fullmatch(r"([\d,]+)원/([\d.,]+)g", s.strip())
    return round(float(m.group(1).replace(",", "")) / float(m.group(2).replace(",", "")) * 1000) if m else np.nan


def build(indir):
    long = pd.read_csv(os.path.join(indir, "danawa_spec_long.csv"), dtype=str).fillna("")
    base = pd.read_csv(os.path.join(indir, "danawa_dogfood.csv"), dtype=str).fillna("")
    rows = []
    for code, g in long.groupby("pcode", sort=False):
        tags = set(g.loc[g["유형"] == "tag", "속성"])
        keys = {k: v for k, v in zip(g.loc[g["유형"] == "key", "속성"], g.loc[g["유형"] == "key", "값"])}
        r = {"pcode": code}
        dm_any = False
        for n in NUTRIENTS:
            dm, x = pct(keys.get(n, ""))
            dm_any |= dm and not np.isnan(x)
            r[n] = np.nan if dm else x
            r[f"_dm_{n}"] = x if dm else np.nan
        for c in MULTI:
            r[c] = ", ".join(v.strip() for v in keys.get(c, "").split(",") if v.strip())
        forms = [FORM[t] for t in tags if t in FORM]
        procs = [PROCESS[t] for t in tags if t in PROCESS]
        r["제형"] = ordered(forms, FORM) or ordered(procs, PROCESS)
        r["가공방식"] = ordered(procs, PROCESS)
        r["포장"] = ordered([PACK[t] for t in tags if t in PACK], PACK)
        size = ordered([SIZE[t] for t in tags if t in SIZE], SIZE)
        r["크기"] = size or ("해당없음" if "습식" in forms else "")
        ages = [AGE[t] for t in tags if t in AGE] + [AGE[a.strip()] for a in keys.get("연령", "").split(",") if a.strip() in AGE]
        r["나이"] = ordered(ages, AGE)
        allergy = {a.strip() for a in keys.get("알레르기 예방", "").split(",")}
        for col, (tset, aset) in FLAGS.items():
            r[col] = int(bool(tags & tset or allergy & aset))
        r["영양_DM표기"] = int(dm_any)
        r["사료여부"] = int(bool(r["제형"]) and not tags & NON_FOOD)
        rows.append(r)
    spec = pd.DataFrame(rows)

    w = spec["수분"]
    for n in ["조단백", "조지방"]:
        asfed = (spec[n] * 100 / (100 - w)).where(w < 100)
        dm = spec[f"_dm_{n}"].fillna(asfed)
        spec[f"건물기준_{n}"] = dm.where(dm <= 100).round(2)  # 100% 초과는 입력 오류로 보고 결측
    spec = spec.drop(columns=[c for c in spec if c.startswith("_dm_")])

    b = pd.DataFrame({"pcode": base["pcode"], "상품명": base["상품명"]})
    b["제조사"] = base["상품명"].str.split().str[0]
    b["최저가"] = pd.to_numeric(base["최저가"], errors="coerce")
    b["단위가격_원per kg"] = base["단위가격"].map(unit_price_kg)
    b["중량_kg"] = base["상품명"].map(weight_kg)
    b["평점"] = pd.to_numeric(base["평점"], errors="coerce")
    b["리뷰수"] = pd.to_numeric(base["리뷰수"].str.replace("+", "", regex=False), errors="coerce")
    b["리뷰수_999이상"] = base["리뷰수"].str.contains(r"\+").astype(int)
    yy = pd.to_numeric(base["등록월"].str[:2], errors="coerce")
    b["등록연도"] = (2000 + yy).astype("Int64")

    df = b.merge(spec, on="pcode", how="left")
    df["사료여부"] = df["사료여부"].fillna(0).astype(int)
    for col in list(FLAGS) + ["영양_DM표기"]:
        df[col] = df[col].fillna(0).astype(int)
    df = df.rename(columns={"단위가격_원per kg": "단위가격_원/kg"})
    cols = (["pcode", "상품명", "제조사", "사료여부", "최저가", "단위가격_원/kg", "중량_kg", "평점", "리뷰수",
             "리뷰수_999이상", "등록연도"] + NUTRIENTS + ["건물기준_조단백", "건물기준_조지방", "영양_DM표기"] + MULTI
            + ["제형", "가공방식", "포장", "크기", "나이"] + list(FLAGS))
    return df[cols]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--indir", default=".")
    ap.add_argument("--outdir", default=".")
    a = ap.parse_args()
    df = build(a.indir)
    out = os.path.join(a.outdir, "danawa_eda.csv")
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"{len(df)}행 x {df.shape[1]}열 -> {out}")
