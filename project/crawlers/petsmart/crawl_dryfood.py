"""PetSmart 강아지 건식 사료(Dry Food) 수집기.

robots.txt 준수 원칙
  - 쿼리스트링(?)이 붙은 URL은 절대 요청하지 않음 (?page=2 등 페이지 이동 불가)
  - /search, /cart, /checkout 경로 요청 안 함
  - 요청 간격 기본 3초

수집 흐름
  1) 상세 페이지 URL 모으기: sitemap_index.xml + 목록 1페이지 + 쿼리 없는 필터 경로(/f/...) 페이지
  2) 정리된 효능 라벨(customHealthConsideration): 목록·필터 페이지에 노출된 상품에서 수집
  3) 상세 페이지마다 보증성분·원재료·자유텍스트 Health Consideration 등 파싱 (사이즈별 SKU 전부)
  4) 정리된 라벨이 없는 상품은 자유텍스트 Health Consideration을 같은 카테고리 체계로 매핑
  5) CSV 저장 (SKU별 1행 + 상품군별 1행)

사용법 (D:\\petsmart_crawler 에서)
  pip install requests
  python crawl_dryfood.py --limit 10     # 먼저 10개만 테스트
  python crawl_dryfood.py                # 전체 (중단돼도 다시 실행하면 저장된 페이지는 건너뜀)
"""
import argparse
import csv
import gzip
import json
import os
import re
import sys
import time
from urllib.parse import quote

import requests

from detail_parser import parse_page
from listing_parser import parse_listing

BASE = "https://www.petsmart.com"
LIST_PATH = "/dog/food/dry-food"
DETAIL_RE = re.compile(r"/dog/food/dry-food/[^?#\s]+-(\d+)\.html$")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")

# 목록 페이지 facet(customHealthConsideration)에 나오는 정리된 효능 카테고리
HC_CATEGORIES = ["General Health", "Digestive Care", "Skin & Coat", "Weight Control",
                 "Sensitive Stomach", "Hip & Joint", "Immune Support", "Sensitive Skin",
                 "Muscle Tone", "Dental", "Heart Health", "Urinary Health", "Kidney Health",
                 "Allergy", "Brain Health", "Eye Health", "Energy"]

# 상세 페이지 자유텍스트 → 정리된 카테고리 매핑 (소문자 키워드)
TEXT_TO_HC = [
    (r"hip|joint|mobility|bone", "Hip & Joint"),
    (r"skin\s*&?\s*(and\s*)?coat|coat", "Skin & Coat"),
    (r"sensitive skin|itchy skin", "Sensitive Skin"),
    (r"sensitive stomach", "Sensitive Stomach"),
    (r"digest|gastro|gi\b|prebiotic|probiotic", "Digestive Care"),
    (r"weight|calorie|metabolic", "Weight Control"),
    (r"immune", "Immune Support"),
    (r"muscle", "Muscle Tone"),
    (r"dental|oral|teeth|tartar", "Dental"),
    (r"heart|cardiac", "Heart Health"),
    (r"urinary", "Urinary Health"),
    (r"kidney|renal", "Kidney Health"),
    (r"allerg", "Allergy"),
    (r"brain|cognitive", "Brain Health"),
    (r"eye|vision", "Eye Health"),
    (r"energy|vitality", "Energy"),
    (r"general|maintenance|overall", "General Health"),
]


def allowed(url):
    path = url.replace(BASE, "")
    if "?" in url:
        return False
    return not re.match(r"/(search|cart|checkout|demandware\.store|s[zZ][tT])", path, re.I)


class Fetcher:
    def __init__(self, delay, cache_dir, offline=False):
        self.offline = offline
        self.delay = delay
        self.cache_dir = cache_dir
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        self.last = 0.0
        os.makedirs(cache_dir, exist_ok=True)

    def get(self, url, cache_name=None):
        if not allowed(url):
            raise ValueError(f"robots.txt 금지 URL이라 요청하지 않음: {url}")
        if cache_name:
            p = os.path.join(self.cache_dir, cache_name)
            if os.path.exists(p):
                return open(p, encoding="utf-8").read()
        if self.offline:
            return None
        for attempt in range(3):
            wait = self.delay - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            try:
                r = self.s.get(url, timeout=30)
            except requests.RequestException as e:
                print(f"  네트워크 오류({e}), 재시도", file=sys.stderr)
                time.sleep(self.delay * (attempt + 2))
                continue
            if r.status_code == 404:
                return None
            if r.status_code in (403, 429, 503):
                print(f"  {r.status_code} 응답: {self.delay * 10:.0f}초 쉬고 재시도", file=sys.stderr)
                time.sleep(self.delay * 10)
                continue
            r.raise_for_status()
            body = gzip.decompress(r.content).decode("utf-8", "ignore") if url.endswith(".gz") else r.text
            if cache_name:
                open(os.path.join(self.cache_dir, cache_name), "w", encoding="utf-8").write(body)
            return body
        print(f"  실패: {url}", file=sys.stderr)
        return None


def sitemap_detail_urls(f):
    out, seen, todo = set(), set(), [BASE + "/sitemap_index.xml"]
    while todo:
        u = todo.pop()
        if u in seen:
            continue
        seen.add(u)
        xml = f.get(u, cache_name="sitemap_" + re.sub(r"\W+", "_", u.split("/")[-1]) + ".xml")
        if not xml:
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)
        if "<sitemapindex" in xml:
            # 상품 관련 sitemap만 따라가기 (이름에 이미지/블로그 등이 들어간 것은 제외)
            todo += [l for l in locs if not re.search(r"image|video|blog|article|store|content", l, re.I)]
        else:
            out.update(l.replace(BASE, "") for l in locs if DETAIL_RE.search(l))
    return out


def facet_value(v):
    return quote(v.lower(), safe="")


def collect_listing(f, paths, labels, detail_paths, log):
    for p in paths:
        html = f.get(BASE + p, cache_name="list_" + re.sub(r"\W+", "_", p) + ".html")
        if not html:
            continue
        items, nb, facets, dpaths, _ = parse_listing(html)
        detail_paths.update(dpaths)
        for it in items:
            labels.setdefault(it["master_id"], it)
        log.append({"path": p, "nbHits": nb, "hits_on_page": len(items)})
        print(f"  목록 {p}: 전체 {nb}개 중 {len(items)}개 노출", file=sys.stderr)


def map_text_hc(text):
    cats = []
    for part in (text or "").split(","):
        t = part.strip().lower()
        for pat, cat in TEXT_TO_HC:
            if re.search(pat, t) and cat not in cats:
                cats.append(cat)
                break
    return "|".join(cats)


def write_csv(path, rows):
    cols = []
    for r in rows:
        cols += [k for k in r if k not in cols]
    with open(path, "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.DictWriter(fp, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=3.0, help="요청 간격(초)")
    ap.add_argument("--limit", type=int, default=0, help="테스트용: 상세 페이지 최대 개수")
    ap.add_argument("--cache", default="pages", help="받은 페이지 저장 폴더")
    ap.add_argument("--out", default="output")
    ap.add_argument("--no-sitemap", action="store_true")
    ap.add_argument("--offline", action="store_true", help="저장된 페이지만 다시 파싱 (사이트 요청 없음)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    f = Fetcher(a.delay, a.cache, a.offline)

    labels, detail_paths, log = {}, set(), []

    # 1) 목록 1페이지 (쿼리 없음 → 허용)
    print("[1] 목록 1페이지", file=sys.stderr)
    first = f.get(BASE + LIST_PATH, cache_name="list_page1.html")
    _, total, facets, dpaths, facet_paths = parse_listing(first or "")
    print(f"  전체 상품 수(nbHits): {total}", file=sys.stderr)
    collect_listing(f, [LIST_PATH], labels, detail_paths, log)

    # 2) 쿼리 없는 필터 경로 페이지들 (/f/브랜드 등) + 효능 필터 경로 시도
    print("[2] 필터 경로 페이지", file=sys.stderr)
    paths = set(facet_paths)
    for b in (facets.get("brand") or {}):
        paths.add(f"{LIST_PATH}/f/brand/{facet_value(b)}")
    hc_values = list((facets.get("customHealthConsideration") or {}).keys()) or HC_CATEGORIES[:10]
    for v in hc_values:
        paths.add(f"{LIST_PATH}/f/customHealthConsideration/{facet_value(v)}")
    collect_listing(f, sorted(paths), labels, detail_paths, log)

    # 3) sitemap
    if not a.no_sitemap:
        print("[3] sitemap", file=sys.stderr)
        try:
            sm = sitemap_detail_urls(f)
            print(f"  sitemap에서 Dry Food 상세 URL {len(sm)}개", file=sys.stderr)
            detail_paths.update(sm)
        except Exception as e:  # sitemap 구조가 예상과 달라도 나머지는 진행
            print(f"  sitemap 처리 실패: {e}", file=sys.stderr)

    # 같은 상품군(masterProductID)은 한 번만 요청: 상품군 URL(끝 숫자=master id)을 우선
    by_id = {}
    for p in detail_paths:
        by_id.setdefault(DETAIL_RE.search(p).group(1), p)
    print(f"[4] 상세 페이지 후보 {len(by_id)}개 (정리된 라벨 확보 상품군 {len(labels)}개)", file=sys.stderr)

    sku_rows, done_master, done_ids = [], set(), set()
    n = 0
    for pid, p in sorted(by_id.items(), key=lambda kv: (kv[0] not in labels, kv[0])):
        if pid in done_ids:
            continue
        html = f.get(BASE + p, cache_name=f"detail_{pid}.html")
        if html is None and a.offline:
            continue
        n += 1
        rows = parse_page(html or "")
        if not rows:
            print(f"  파싱 실패/빈 페이지: {p}", file=sys.stderr)
            continue
        master = str(rows[0]["web_style_id"])
        done_ids.update(str(r["sku"]) for r in rows)
        done_ids.update({pid, master})
        if master in done_master:
            continue
        done_master.add(master)
        lab = labels.get(master, {})
        for r in rows:
            r["master_id"] = master
            r["hc_text_mapped"] = map_text_hc(r.get("health_consideration"))
            r["hc_curated"] = lab.get("hc_curated", "")
            r["hc_final"] = r["hc_curated"] or r["hc_text_mapped"]
            r["hc_source"] = "curated" if r["hc_curated"] else ("text" if r["hc_text_mapped"] else "")
            for k in ("food_category", "life_stages", "nutritional_options", "kibble_sizes", "series"):
                r[k] = lab.get(k, "")
            sku_rows.append(r)
        if n % 25 == 0:
            print(f"  {n}페이지 / 상품군 {len(done_master)} / SKU {len(sku_rows)}", file=sys.stderr)
            write_csv(os.path.join(a.out, "petsmart_dryfood_sku.csv"), sku_rows)
        if a.limit and n >= a.limit:
            break

    # 5) 저장
    write_csv(os.path.join(a.out, "petsmart_dryfood_sku.csv"), sku_rows)
    product_rows = []
    for master in done_master:
        rs = [r for r in sku_rows if r["master_id"] == master]
        base = dict(rs[0])
        base["skus"] = "|".join(str(r["sku"]) for r in rs)
        base["sizes"] = "|".join(str(r.get("size") or "") for r in rs)
        prices = [r["price"] for r in rs if r.get("price") is not None]
        base["price_min"], base["price_max"] = (min(prices), max(prices)) if prices else (None, None)
        union = []
        for r in rs:
            for c in (r["hc_text_mapped"] or "").split("|"):
                if c and c not in union:
                    union.append(c)
        base["hc_text_mapped"] = "|".join(union)
        base["hc_final"] = base["hc_curated"] or base["hc_text_mapped"]
        for k in ("sku", "size", "price", "price_original", "weight", "url", "gtin13"):
            base.pop(k, None)
        product_rows.append(base)
    write_csv(os.path.join(a.out, "petsmart_dryfood_product.csv"), product_rows)
    write_csv(os.path.join(a.out, "listing_log.csv"), log)
    json.dump({"nbHits_total": total, "products": len(product_rows), "skus": len(sku_rows),
               "curated_label_products": sum(1 for r in product_rows if r["hc_curated"]),
               "detail_candidates": len(by_id)},
              open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"완료: 상품군 {len(product_rows)}개 / SKU {len(sku_rows)}개 → {a.out}", file=sys.stderr)
    if total and len(product_rows) < total:
        print(f"  주의: 전체 {total}개 중 {len(product_rows)}개만 수집. sitemap에 빠진 상품이 있을 수 있음", file=sys.stderr)


if __name__ == "__main__":
    main()
