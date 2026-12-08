"""PetSmart 상품 상세 페이지(HTML) → SKU별 행 CSV 파서.

사용법:
    python petsmart_parse.py page1.html page2.html ... -o petsmart_dogfood.csv
한 페이지(webStyleId) 안의 모든 사이즈/맛 변형(SKU)을 한 번에 뽑는다.
"""
import argparse
import csv
import html as htmllib
import json
import re
import sys

SPEC_FIELDS = ["Species", "Brand", "Food Type", "Breed Size", "Life Stage",
               "Nutritional Benefits", "Health Consideration", "Flavor", "Weight",
               "Ingredients", "Caloric Content", "Guaranteed Analysis"]

# 보증성분 항목명 → 컬럼명 (정규식, 대소문자 무시)
GA_ITEMS = {
    "crude_protein": r"crude protein|\bprotein\b",
    "crude_fat": r"crude fat|\bfat\b",
    "crude_fiber": r"crude fib(?:er|re)|\bfib(?:er|re)\b",
    "moisture": r"moisture",
    "ash": r"\bash\b",
    "calcium": r"calcium",
    "phosphorus": r"phosphorus",
    "linoleic_acid": r"linoleic acid",
    "omega3": r"omega[- ]?3",
    "omega6": r"omega[- ]?6",
    "epa": r"\bepa\b|eicosapentaenoic",
    "dha": r"\bdha\b|docosahexaenoic",
    "glucosamine": r"glucosamine",
    "chondroitin": r"chondroitin",
    "taurine": r"taurine",
    "l_carnitine": r"carnitine",
    "vitamin_e": r"vitamin e\b",
    "vitamin_a": r"vitamin a\b",
    "vitamin_c": r"vitamin c|ascorbic",
    "selenium": r"selenium",
    "zinc": r"\bzinc\b",
    "probiotics_cfu": r"microorganism|lactobacillus|bacillus",
}


def flight_text(s):
    """Next.js RSC payload(self.__next_f.push) 문자열을 이어 붙여 디코드."""
    parts = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', s)
    return "".join(json.loads('"' + p + '"') for p in parts)


def text_chunks(flight):
    """'74:T15fb,<html...>' 형태의 텍스트 청크를 {'74': html} 로."""
    out = {}
    b = flight.encode("utf-8")
    for m in re.finditer(rb"(?:^|\n|>)([0-9a-f]+):T([0-9a-f]+),", b):
        n = int(m.group(2), 16)
        out[m.group(1).decode()] = b[m.end():m.end() + n].decode("utf-8", "ignore")
    return out


def variants_obj(flight):
    i = flight.find('{"webStyleId"')
    if i < 0:
        return None
    obj, _ = json.JSONDecoder().raw_decode(flight, i)
    return obj


def specs_from_html(desc_html):
    t = htmllib.unescape(desc_html.replace("\r", " "))
    t = re.sub(r"<br\s*/?>", " ", t)
    out = {}
    for f in SPEC_FIELDS + ["Description", "Features & Benefits"]:
        m = re.search(r"<b>\s*" + re.escape(f) + r"\s*:?\s*</b>\s*:?(.*?)(?=</p>|<p\b|<b>[^<]{1,40}:\s*</b>|\Z)",
                      t, re.S | re.I)
        if m:
            out[f] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()
    m = re.search(r"<b>\s*Features &(?:amp;)? Benefits:\s*</b>.*?<ul>(.*?)</ul>", t, re.S)
    if m:
        lis = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", li)).strip()
               for li in re.findall(r"<li>(.*?)</li>", m.group(1), re.S)]
        out["Features & Benefits"] = " | ".join(x for x in lis if x)
    return out


_NUM_UNIT = re.compile(
    r"(\d[\d,]*(?:\.\d+)?|(?<![.\d])\.\d+)\s*(%|mg/kg|mg/lb|ppm|IU/kg|IU/lb|CFU/lb|CFU/g|CFU/kg|kcal/kg)?", re.I)


# 단위 표기 통일 (ppm = mg/kg)
_UNIT_CANON = {"%": "%", "mg/kg": "mg/kg", "ppm": "mg/kg", "mg/lb": "mg/lb", "iu/kg": "IU/kg",
               "iu/lb": "IU/lb", "cfu/lb": "CFU/lb", "cfu/g": "CFU/g", "cfu/kg": "CFU/kg", "kcal/kg": "kcal/kg"}


def _norm(t):
    t = (t or "").replace("\u2044", "/").replace("\u2215", "/")
    t = re.sub(r"\s*per\s*(kg|kilogram)\b", "/kg", t, flags=re.I)
    t = re.sub(r"\s*per\s*(lb|pound)\b", "/lb", t, flags=re.I)
    t = re.sub(r"\s*/\s*", "/", t)
    return re.sub(r"\s+", " ", t)


def parse_ga(ga):
    """보증성분 문자열 → {crude_protein: 26.0, crude_protein_unit: '%', crude_protein_minmax: 'min', ...}

    표기 방식이 브랜드마다 달라서 순서에 의존하지 않는다:
      'Crude Protein (Min)...26.0%', 'Crude Protein 26.0% min', 'Min. Crude Protein: 26%',
      'Crude Protein (min.) 26.00 %', 'Crude Protein, not less than 26%' 등
    항목 이름을 모두 찾은 뒤, 각 이름과 다음 항목 이름 사이 구간에서 첫 숫자를 값으로 쓴다.
    """
    res = {}
    if not ga:
        return res
    t = _norm(ga)
    t = re.split(r"\*\s*not recognized|\*\*?\s*not an essential", t, flags=re.I)[0]
    hits = []
    for col, pat in GA_ITEMS.items():
        for m in re.finditer(pat, t, re.I):
            hits.append((m.start(), m.end(), col))
    hits.sort()
    kept = []
    for h in hits:  # 겹치는 이름(예: 'Docosahexaenoic Acid (DHA)')은 앞의 것만
        if kept and h[0] < kept[-1][1]:
            continue
        kept.append(h)
    for i, (st, en, col) in enumerate(kept):
        if col in res:
            continue
        nxt = kept[i + 1][0] if i + 1 < len(kept) else len(t)
        seg = t[en:min(nxt, en + 90)]
        seg = re.sub(r"^\s*\([^)]*\)", lambda m: m.group(0) if re.search(r"min|max", m.group(0), re.I) else " ", seg)
        m = _NUM_UNIT.search(seg)
        if not m:
            continue
        val = float(m.group(1).replace(",", ""))
        unit = _UNIT_CANON.get((m.group(2) or "").lower(), m.group(2) or "")
        # min/max는 이 항목 범위 안에서만 찾는다: 값 앞 → 값 바로 뒤 → 항목 이름 바로 앞 순서
        mm = (re.search(r"\b(min|max)|not (less|more) than", seg[:m.start()], re.I)
              or re.match(r"\s*\(?\s*(min|max)\b", seg[m.end():], re.I)
              or re.search(r"\b(min|max)\.?\s*:?\s*$", t[max(0, st - 8):st], re.I))
        if mm:
            w = mm.group(0).lower()
            minmax = "min" if ("min" in w or "less" in w) else "max"
        else:
            minmax = ""
        res[col] = val
        res[col + "_unit"] = unit
        res[col + "_minmax"] = minmax
    return res


def kcal(cal):
    t = _norm(cal)
    m = (re.search(r"(\d[\d,]*(?:\.\d+)?)\s*\(?\s*(?:kcals?|kilocalories?)\b[^\d/]{0,50}?/kg", t, re.I)
         or re.search(r"kcals?\s*(?:ME\s*)?/kg\)?\s*[:\-]?\s*(\d[\d,]*(?:\.\d+)?)", t, re.I))
    if m:
        return float(m.group(1).replace(",", ""))
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*kcals?\b[^\d/]{0,30}?/lb", t, re.I)
    return round(float(m.group(1).replace(",", "")) / 0.453592, 1) if m else None


def parse_page(s):
    rows = []
    lds = []
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', s, re.S):
        try:
            lds.append(json.loads(m.group(1)))
        except ValueError:
            pass
    ld_by_sku = {d.get("sku"): d for d in lds if d.get("@type") == "Product"}
    crumbs = next((d for d in lds if d.get("@type") == "BreadcrumbList"), {})
    category = " > ".join(e.get("name", "") for e in crumbs.get("itemListElement", [])[:-1])

    flight = flight_text(s)
    chunks = text_chunks(flight)
    vo = variants_obj(flight) or {}
    style = vo.get("webStyleId")
    for sku, v in (vo.get("variants") or {}).items():
        desc = v.get("description") or ""
        if desc.startswith("$"):
            desc = chunks.get(desc[1:], "")
        sp = specs_from_html(desc)
        ld = ld_by_sku.get(sku, {})
        pd_ = v.get("priceData") or {}
        rating = v.get("rating") or {}
        row = {
            "web_style_id": style, "sku": sku,
            "name": ld.get("name"), "brand": ld.get("brand"), "gtin13": ld.get("gtin13"),
            "url": ld.get("url"), "category": category,
            "flavor": (v.get("variantValues") or {}).get("flavor"),
            "size": (v.get("variantValues") or {}).get("size"),
            "price": pd_.get("current"), "price_original": pd_.get("original"),
            "rating": rating.get("average"), "review_count": rating.get("count"),
        }
        for f in SPEC_FIELDS:
            row[f.lower().replace(" ", "_")] = sp.get(f)
        row["features_benefits"] = sp.get("Features & Benefits")
        row["kcal_per_kg"] = kcal(sp.get("Caloric Content"))
        row.update(parse_ga(sp.get("Guaranteed Analysis")))
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--out", default="petsmart_dogfood.csv")
    a = ap.parse_args()
    rows = []
    for fn in a.files:
        s = open(fn, encoding="utf-8").read()
        r = parse_page(s)
        print(f"{fn}: {len(r)} SKU", file=sys.stderr)
        rows.extend(r)
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"→ {a.out} ({len(rows)} rows)", file=sys.stderr)


if __name__ == "__main__":
    main()
