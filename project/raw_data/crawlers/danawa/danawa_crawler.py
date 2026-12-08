"""다나와 강아지 사료 카테고리(cate=19238134) 크롤러.

설치:  pip install playwright pandas && playwright install chromium
실행:  python danawa_crawler.py                -> danawa_dogfood.csv 생성
옵션:  python danawa_crawler.py --out 파일.csv --max-pages 3 --headful

참고
- 다나와 상품 리스트는 Next.js 기반으로 바뀌어, 페이지 이동이 /list/ 로의 POST(서버 액션)로 처리됩니다.
  그래서 실제 브라우저(Playwright)로 '페이지당 90개'를 선택한 뒤 페이지 번호 버튼을 눌러가며 수집합니다.
- robots.txt 에서 /api/, /list/ajax/, /info/ajax/ 는 Disallow 이므로 해당 경로 요청은 브라우저 단에서 차단합니다.
  상세페이지의 스펙표(getProductDescription.ajax.php)도 /info/ajax/ 경로라 수집하지 않으며,
  상세페이지 상단 요약 스펙은 리스트의 '상품상세정보'와 동일합니다.
- 다나와는 한 정렬 기준당 약 2,000개(90개 x 22페이지)까지만 보여주고 그 뒤 페이지는 같은 결과를 반복합니다.
  그래서 인기상품순 -> 낮은가격순 -> 높은가격순 -> ... 순서로 정렬을 바꿔가며 수집하고 pcode로 중복을 제거합니다.
- 요청 사이에는 1.5~3초 랜덤 대기합니다.
"""
import argparse
import random
import re
import time

import pandas as pd
from playwright.sync_api import sync_playwright

LIST_URL = "https://prod.danawa.com/list/?cate=19238134"
DELAY = (1.5, 3.0)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
DISALLOWED = re.compile(r"^https?://prod\.danawa\.com/(api|bridge|community|list/ajax|info/ajax)/")
BLOCK_TYPES = {"image", "media", "font"}

ITEM = '[data-testid="ProductListItem"]'
TITLE_A = '[data-testid="ProductListTitle"] a[href*="pcode="]'

# 리스트 아이템 하나에서 필드를 뽑는 브라우저 측 스크립트
EXTRACT_JS = r"""
(items) => items.map(it => {
  const a = it.querySelector('[data-testid="ProductListTitle"] a[href*="pcode="]');
  if (!a) return null;
  const pcode = (a.href.match(/pcode=(\d+)/) || [])[1] || '';
  const rank = it.querySelector('[data-testid="ProductListTitle"] [aria-label^="인기순위"]');
  const spec = it.querySelector('[data-testid="ProductListSpecs"]');
  const text = it.innerText;
  const reg = (text.match(/(\d{2}\.\d{1,2}\.)\s*등록/) || [])[1] || '';
  const review = (text.match(/리뷰수\s*\(([^)]+)\)/) || [])[1] || '';
  const rating = (text.match(/(?:^|\n)(\d\.\d)\n리뷰수/) || [])[1] || '';
  const priceEl = it.querySelector('[data-testid="ProductListPriceCompare"]');
  const ptext = priceEl ? priceEl.innerText : '';
  const unit = (ptext.match(/([\d,]+원\/[\d.,]+\s*[A-Za-z가-힣]+)/) || [])[1] || '';
  const price = (ptext.replace(unit, '').match(/([\d,]{3,})\s*원/) || [])[1] || '';
  const malls = (ptext.match(/(\d+)몰/) || [])[1] || '';
  return {
    pcode,
    "인기순위": rank ? rank.innerText.trim() : '',
    "상품명": a.innerText.trim(),
    "상품상세정보": spec ? spec.innerText.replace(/\s+/g, ' ').trim() : '',
    "최저가": price.replace(/,/g, ''),
    "단위가격": unit,
    "판매몰수": malls,
    "평점": rating,
    "리뷰수": review.replace(/,/g, ''),
    "등록월": reg,
    "상품URL": `https://prod.danawa.com/info/?pcode=${pcode}&cate=19238134`,
  };
}).filter(Boolean)
"""


def nap():
    time.sleep(random.uniform(*DELAY))


def route_filter(route):
    req = route.request
    if req.resource_type in BLOCK_TYPES or DISALLOWED.match(req.url):
        return route.abort()
    return route.continue_()


def first_pcode(page):
    a = page.query_selector(f"{ITEM} {TITLE_A}")
    m = re.search(r"pcode=(\d+)", a.get_attribute("href") or "") if a else None
    return m.group(1) if m else ""


def wait_list(page):
    page.wait_for_selector(f"{ITEM} {TITLE_A}", timeout=30000)


def total_count(page):
    try:
        page.wait_for_function(
            r"/가격비교\s*\([\d,]+\)/.test((document.querySelector('#productListTab')||{}).innerText||'')",
            timeout=10000)
    except Exception:
        return None
    m = re.search(r"가격비교\s*\(([\d,]+)\)", page.inner_text("#productListTab"))
    return int(m.group(1).replace(",", "")) if m else None


def set_page_size(page, n="90"):
    sel = page.query_selector('select[aria-label="페이지당 아이템 개수"]')
    if not sel:
        print("페이지당 개수 선택 박스 없음 -> 기본값 사용")
        return
    before = page.eval_on_selector_all(ITEM, "els => els.length")
    sel.select_option(n)
    page.wait_for_function(
        f"document.querySelectorAll('{ITEM}').length > {before}", timeout=30000)
    wait_list(page)
    print(f"페이지당 {page.eval_on_selector_all(ITEM, 'els => els.length')}개로 설정")


def current_page(page):
    el = page.query_selector('[data-testid="ProductListPagination"] button[aria-current="page"]')
    try:
        return int(el.inner_text().strip()) if el else None
    except ValueError:
        return None


def go_to(page, pno, depth=0):
    """pno 페이지로 이동. 번호 버튼이 없으면 '다음 페이지 그룹'을 누른다. 이동 못하면 False."""
    nav = '[data-testid="ProductListPagination"]'
    btn = page.query_selector(f'{nav} button[aria-label="페이지 {pno}"]')
    if btn is None:
        nxt = page.query_selector(f'{nav} button[aria-label="다음 페이지 그룹"]')
        if nxt is None or not nxt.is_enabled() or not nxt.is_visible():
            return False
        btn = nxt
    before = first_pcode(page)
    target = pno if btn.get_attribute("aria-label") == f"페이지 {pno}" else None
    for attempt in range(3):
        btn.click()
        try:
            # 첫 상품이 바뀌거나, 현재 페이지 번호가 목표 번호가 되면 이동 완료
            page.wait_for_function(
                """([sel, before, target]) => {
                     const a = document.querySelector(sel);
                     const cur = document.querySelector('[data-testid="ProductListPagination"] button[aria-current="page"]');
                     if (target && cur && cur.innerText.trim() === String(target)) return true;
                     return a && !new RegExp('pcode=' + before + '(&|$)').test(a.href); }""",
                arg=[f"{ITEM} {TITLE_A}", before, target], timeout=30000)
            break
        except Exception:
            if attempt == 2:
                raise
            print(f"  페이지 {pno} 이동 대기 시간 초과 -> 재시도 {attempt + 1}", flush=True)
            time.sleep(5)
            btn = page.query_selector(f'{nav} button[aria-label="페이지 {pno}"]') or btn
    wait_list(page)
    page.wait_for_timeout(1000)
    # '다음 페이지 그룹'이 원하는 번호가 아닌 페이지로 갔을 경우 대비
    cur = current_page(page)
    if cur is not None and cur != pno and depth < 2:
        nap()
        return go_to(page, pno, depth + 1)
    return True


SORTS = {  # 정렬 탭 id 접미사 -> 표시명
    "BEST": "인기상품순",
    "LOW_PRICE": "낮은가격순",
    "HIGH_PRICE": "높은가격순",
    "NEW": "신상품순",
    "REVIEW": "상품평 많은순",
    "PriceUnitASC": "단위환산 최저가순",
}


def set_sort(page, key):
    if key == "BEST":
        return
    btn = page.query_selector(f'[data-testid="PriceCompareSortFilters"] button[id$="-trigger-{key}"]')
    if not btn:
        raise RuntimeError(f"정렬 버튼 없음: {key}")
    before = first_pcode(page)
    btn.click()
    page.wait_for_function(
        """([sel, before]) => { const a = document.querySelector(sel);
             return a && !new RegExp('pcode=' + before + '(&|$)').test(a.href); }""",
        arg=[f"{ITEM} {TITLE_A}", before], timeout=30000)
    wait_list(page)
    page.wait_for_timeout(1000)


def crawl_pass(page, sort_key, state, max_pages=None):
    """한 가지 정렬 기준으로 끝 페이지까지 수집. 다나와는 약 2,000개(90개 x 22페이지)까지만
    서로 다른 결과를 주고, 그 이후 페이지는 마지막 결과를 반복하므로 반복이 감지되면 멈춘다."""
    page.goto(LIST_URL, wait_until="domcontentloaded")
    wait_list(page)
    if state["total"] is None:
        state["total"] = total_count(page)
        print(f"총 상품 수(가격비교 탭): {state['total']}")
    nap()
    set_page_size(page, "90")
    if sort_key != "BEST":
        nap()
        set_sort(page, sort_key)
    sort_name = SORTS[sort_key]
    pno, prev = 1, None
    while True:
        rows = page.eval_on_selector_all(ITEM, EXTRACT_JS)
        codes = [r["pcode"] for r in rows]
        if codes == prev:
            print(f"[{sort_name}] page {pno}: 이전 페이지와 동일 -> 조회 한도 도달, 종료", flush=True)
            break
        prev = codes
        new = [r for r in rows if r["pcode"] not in state["seen"]]
        for r in new:
            r["수집정렬"] = sort_name
            r["페이지"] = pno
            if sort_key != "BEST":
                r["인기순위"] = ""
        state["seen"].update(codes)
        state["rows"] += new
        state["pages"] += 1
        print(f"[{sort_name}] page {pno}: {len(rows)}개 중 신규 {len(new)} "
              f"(누적 {len(state['rows'])}/{state['total']})", flush=True)
        if max_pages and pno >= max_pages:
            break
        nap()
        if not go_to(page, pno + 1):
            break
        pno += 1


def crawl_list(page, sorts, max_pages=None, state=None):
    state = state if state is not None else {}
    state.update(rows=[], seen=set(), total=None, pages=0)
    for key in sorts:
        crawl_pass(page, key, state, max_pages)
        if state["total"] and len(state["rows"]) >= state["total"]:
            break
        nap()
    return state


COLS = ["pcode", "수집정렬", "페이지", "인기순위", "상품명", "상품상세정보", "최저가", "단위가격",
        "판매몰수", "평점", "리뷰수", "등록월", "상품URL"]


def save(rows, out):
    pd.DataFrame(rows, columns=COLS).to_csv(out, index=False, encoding="utf-8-sig")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="danawa_dogfood.csv")
    ap.add_argument("--max-pages", type=int, default=None)
    ap.add_argument("--headful", action="store_true")
    ap.add_argument("--sorts", default="BEST,LOW_PRICE,HIGH_PRICE,NEW,REVIEW",
                    help="수집에 사용할 정렬 순서(쉼표 구분). 총 개수를 다 모으면 남은 정렬은 건너뜀. "
                         f"가능한 값: {','.join(SORTS)}")
    args = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=not args.headful)
        ctx = b.new_context(user_agent=UA, locale="ko-KR", viewport={"width": 1400, "height": 1000})
        ctx.route("**/*", route_filter)
        page = ctx.new_page()
        state = {"rows": [], "total": None, "pages": 0}
        try:
            crawl_list(page, args.sorts.split(","), args.max_pages, state)
        finally:
            b.close()
            if state["rows"]:
                save(state["rows"], args.out)
    rows, total, pages = state["rows"], state["total"], state["pages"]
    print(f"saved {len(rows)} rows ({pages} page loads, site total {total}) -> {args.out}")


if __name__ == "__main__":
    main()
