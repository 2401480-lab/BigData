"""PetSmart 목록(카테고리/필터) 페이지 → 상품별 정리된 효능 라벨(customHealthConsideration) 등.

목록 페이지 소스에는 상품 40개의 검색 데이터(JSON)가 통째로 들어 있다.
상세 페이지에는 없는 customHealthConsideration(정리된 효능 라벨)을 여기서만 얻을 수 있다.
"""
import json
import re

from detail_parser import flight_text

_DEC = json.JSONDecoder()


def _find_results(text):
    i = text.find('"results":[{"hits":[')
    if i < 0:
        return None
    try:
        arr, _ = _DEC.raw_decode(text, i + len('"results":'))
        return arr[0]
    except ValueError:
        return None


def parse_listing(html):
    """반환: (상품 리스트, nbHits, facets, 상세 페이지 경로 리스트)"""
    res = _find_results(html) or _find_results(flight_text(html)) or {}
    items = []
    for h in res.get("hits", []):
        items.append({
            "master_id": str(h.get("masterProductID")),
            "sku": str(h.get("sku") or h.get("objectID")),
            "name": h.get("name"),
            "brand": h.get("brand"),
            "hc_curated": "|".join(h.get("customHealthConsideration") or []),
            "food_category": h.get("foodCategory"),
            "life_stages": "|".join(h.get("dogLifestages") or []),
            "nutritional_options": "|".join(h.get("nutritionalOptions") or []),
            "kibble_sizes": "|".join(h.get("kibbleSizes") or []),
            "series": "|".join(h.get("series") or []),
            "manufacturer": h.get("manufacturerName"),
        })
    paths = sorted(set(re.findall(r'href="(/dog/food/dry-food/[^"?#]+-\d+\.html)"', html)))
    facet_paths = sorted(set(re.findall(r'href="(/dog/food/dry-food/f/[^"?#]+)', html)))
    return items, res.get("nbHits"), res.get("facets") or {}, paths, facet_paths
