"""다나와 강아지 사료(cate=19238134) 상세페이지 spec_list 속성 분포 조사.

설치:  pip install playwright pandas beautifulsoup4 && playwright install chromium
실행:  python danawa_spec_dist.py --outdir D:\\
산출물 (outdir 아래):
  danawa_spec_raw.csv       상품별 spec_list 원문 (pcode, 상품명, spec_raw)
  danawa_spec_long.csv      상품 x 속성 (pcode, 속성, 값, 유형[key/tag], 구역)
  danawa_spec_dist.csv      속성별 보유 상품 수 / 비율 / 대표값
중단 후 재실행하면 spec_raw.csv에 있는 상품은 건너뛴다.

상품 목록(pcode)은 리스트 크롤러(danawa_crawler.py)가 만든 danawa_dogfood.csv 를 사용한다.
(다나와 리스트는 Next.js 기반이라 페이지 이동 처리가 danawa_crawler.py 에 구현돼 있음)
파일이 없으면 danawa_crawler.crawl_list 로 직접 수집한다.
robots.txt 의 Disallow 경로(/api/, /info/ajax/ 등)와 이미지/폰트 요청은 브라우저에서 차단한다.
"""
import argparse, os, re, time, random
from collections import Counter
import pandas as pd
from bs4 import BeautifulSoup

INFO_URL = "https://prod.danawa.com/info/?pcode={}&cate=19238134"
DELAY = (1.5, 3.0)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
DISALLOWED = re.compile(r"^https?://prod\.danawa\.com/(api|bridge|community|list/ajax|info/ajax)/")
BLOCK_TYPES = {"image", "media", "font"}


def nap():
    time.sleep(random.uniform(*DELAY))


def route_filter(route):
    req = route.request
    if req.resource_type in BLOCK_TYPES or DISALLOWED.match(req.url):
        return route.abort()
    return route.continue_()


def spec_text(html):
    """상세페이지 html 에서 spec_list > .items 텍스트를 뽑는다."""
    soup = BeautifulSoup(html, "html.parser")
    items = soup.select_one("div.spec_list div.items") or soup.select_one("div.spec_list")
    return re.sub(r"\s+", " ", items.get_text("")).strip() if items else ""


def split_spec(raw):
    """spec 텍스트를 ' / ' 로 나눠 (속성, 값, 유형, 구역) 목록으로 만든다.
    '키: 값' 형태는 key, 콜론 없는 단독 항목(강아지 전용, 건식, 처방식 등)은 tag.
    '[영양정보] 조단백: 14%' 처럼 앞에 붙은 [구역] 표시는 떼어 '구역'에 기록한다."""
    out, section = [], ""
    for seg in re.split(r"\s*/\s+|\s+/\s*", raw or ""):
        seg = seg.strip()
        m = re.match(r"^\[([^\]]+)\]\s*", seg)
        if m:
            section, seg = m.group(1), seg[m.end():]
        if not seg:
            continue
        if ":" in seg:
            k, v = seg.split(":", 1)
            out.append((k.strip(), v.strip(), "key", section))
        else:
            out.append((seg, "", "tag", section))
    return out


def parse_spec(html):
    raw = spec_text(html)
    return raw, split_spec(raw)


def load_products(outdir, page):
    src = os.path.join(outdir, "danawa_dogfood.csv")
    if os.path.exists(src):
        d = pd.read_csv(src, dtype=str).fillna("")
        print(f"상품 목록: {src} ({len(d)}개)")
        return dict(zip(d["pcode"], d["상품명"]))
    from danawa_crawler import crawl_list
    state = crawl_list(page, ["BEST", "LOW_PRICE", "HIGH_PRICE", "NEW", "REVIEW"])
    return {r["pcode"]: r["상품명"] for r in state["rows"]}


def crawl(outdir, limit=None):
    from playwright.sync_api import sync_playwright
    raw_path = os.path.join(outdir, "danawa_spec_raw.csv")
    done = pd.read_csv(raw_path, dtype=str).fillna("") if os.path.exists(raw_path) else \
        pd.DataFrame(columns=["pcode", "상품명", "spec_raw"])
    rows = done.to_dict("records")
    have = set(done["pcode"])
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(user_agent=UA, locale="ko-KR")
        ctx.route("**/*", route_filter)
        page = ctx.new_page()
        products = load_products(outdir, page)
        todo = [(c, n) for c, n in products.items() if c not in have][:limit]
        print(f"상품 {len(products)}개, 남은 상세페이지 {len(todo)}개", flush=True)
        for i, (code, name) in enumerate(todo, 1):
            html = ""
            for attempt in range(2):
                try:
                    page.goto(INFO_URL.format(code), wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_selector("div.spec_list", state="attached", timeout=15000)
                    html = page.inner_html("body")
                    break
                except Exception as e:
                    print(f"  {code} 실패({attempt + 1}): {e.__class__.__name__}", flush=True)
                    time.sleep(5)
            rows.append({"pcode": code, "상품명": name, "spec_raw": spec_text(html)})
            if i % 25 == 0 or i == len(todo):
                pd.DataFrame(rows).to_csv(raw_path, index=False, encoding="utf-8-sig")
                print(f"  상세 {i}/{len(todo)}", flush=True)
            nap()
        b.close()
    return pd.DataFrame(rows)


def analyze(raw_df, outdir):
    long_rows = []
    for r in raw_df.itertuples():
        for k, v, t, s in split_spec(r.spec_raw):
            long_rows.append({"pcode": r.pcode, "속성": k, "값": v, "유형": t, "구역": s})
    long_df = pd.DataFrame(long_rows, columns=["pcode", "속성", "값", "유형", "구역"])
    long_df.to_csv(os.path.join(outdir, "danawa_spec_long.csv"), index=False, encoding="utf-8-sig")

    n = len(raw_df)
    dist = []
    for (k, t), g in long_df.groupby(["속성", "유형"]):
        cnt = g["pcode"].nunique()
        vals = [v.strip() for vals in g["값"] for v in vals.split(",") if v.strip()]
        top = Counter(vals).most_common(8)
        dist.append({"속성": k, "유형": t, "보유상품수": cnt, "보유비율(%)": round(cnt / n * 100, 1),
                     "고유값수": len(set(vals)),
                     "대표값(빈도)": ", ".join(f"{v}({c})" for v, c in top)})
    dist_df = pd.DataFrame(dist).sort_values(["유형", "보유상품수"], ascending=[True, False])
    dist_df.to_csv(os.path.join(outdir, "danawa_spec_dist.csv"), index=False, encoding="utf-8-sig")
    empty = (raw_df["spec_raw"] == "").sum()
    print(f"\n상품 {n}개 (spec_list 없음 {empty}개), 속성 {len(dist_df)}종")
    print(dist_df.head(40).to_string(index=False))
    return dist_df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--limit", type=int, default=None, help="테스트용: 상세페이지 n개만")
    ap.add_argument("--analyze-only", action="store_true", help="이미 수집한 spec_raw.csv로 집계만")
    a = ap.parse_args()
    raw = pd.read_csv(os.path.join(a.outdir, "danawa_spec_raw.csv"), dtype=str).fillna("") \
        if a.analyze_only else crawl(a.outdir, a.limit)
    analyze(raw, a.outdir)
