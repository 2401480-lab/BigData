"""hadoop_screenshots 폴더의 이미지마다 쉬운 설명과 문제점을 붙여 HTML을 만든다 (PDF 변환용)."""
import html
from pathlib import Path

D = Path(__file__).resolve().parent

# (파일, 제목, 판정, 한 줄 요약, 이 화면은?, 문제가 뭐야?, 그래서?)
ITEMS = [
 ("01_namenode_overview.png", "하둡 저장소(HDFS) 상태", "ok",
  "하둡이 정상으로 켜져 있다. 문제 없음.",
  "하둡의 저장 공간(HDFS)을 관리하는 화면이다. 컴퓨터(노드) 몇 대가 살아 있는지, 고장 난 곳은 없는지 보여준다.",
  "없다. 살아 있는 노드 3대, 고장 난 노드 0대, 손상된 데이터 0개다.",
  "이 화면은 오늘(12-06) 다시 켠 뒤에 찍었다. 전처리를 실제로 돌린 날은 12-03이다."),
 ("02_datanodes.png", "데이터를 저장하는 노드 3대", "note",
  "노드 3대 모두 정상이다. 다만 3대가 사실은 내 PC 한 대 안에 있다.",
  "데이터를 실제로 저장하는 노드 3대(hdfs1, hdfs2, hdfs3)의 목록이다. 모두 초록 체크(정상)다.",
  "고장은 아니다. 다만 3대가 진짜 컴퓨터 3대가 아니라 내 PC 한 대 안에서 돌린 가상 컴퓨터(Docker 컨테이너) 3개다. 그래서 디스크 용량(1006.85 GB)이 셋 다 똑같다.",
  "실행에는 문제없다. 보고서에 '노드 3대'라고 쓸 때 'PC 한 대 안의 컨테이너 3개'라고 밝혀 두면 정확하다."),
 ("03_hdfs_browse.png", "하둡에 올린 파일 폴더", "warn",
  "지금은 안 쓰는 예전 폴더가 하나 남아 있다.",
  "하둡 저장소 안의 작업 폴더다. input(원본) → 01 → 02 → 03 → 04 순서로 작업 결과가 저장돼 있다.",
  "'03-model-dataset' 폴더(12-02)는 작업을 3개로 하던 예전 버전의 결과다. 지금은 작업 4개로 바꿔서 이 폴더를 쓰지 않는다. 이름이 '03-dedup'과 비슷해서 보는 사람이 헷갈릴 수 있다.",
  "결과에는 영향이 없다. 정리하려면 이 폴더만 지우면 된다(아직 지우지 않았다)."),
 ("04_yarn_nodes.png", "작업을 실행하는 노드 3대", "ok",
  "작업을 실행하는 노드 3대가 모두 정상이다. 문제 없음.",
  "맵리듀스 작업을 실제로 계산하는 쪽(YARN)의 노드 목록이다.",
  "없다. 노드 3대 모두 작동 중이다.",
  "-"),
 ("05_jobhistory.png", "지금까지 실행한 작업 목록", "warn",
  "모든 작업이 성공했다. 다만 예전에 돌린 기록이 섞여 있다.",
  "하둡에서 실행한 작업(잡) 기록이다. 맨 위 4줄(12-03, 끝번호 0001~0004)이 최종 전처리다.",
  "실패는 하나도 없다(State가 전부 SUCCEEDED). 다만 같은 이름의 작업이 여러 번 보인다. 12-02에 예전 버전으로 몇 번 돌렸고, 규칙을 고친 뒤 12-03에 최종으로 다시 돌렸기 때문이다.",
  "결과 숫자는 12-03에 돌린 맨 위 4줄만 보면 된다. 시간은 영국 기준(UTC)이라 한국 시간은 9시간을 더하면 된다."),
 ("06_job1_overview.png", "작업 1 (표준화) 실행 결과", "ok",
  "작업 1이 성공했다. 문제 없음.",
  "작업 1을 실행한 기록이다. 일을 나눠 맡은 조각(맵 2개, 리듀스 2개)이 모두 성공했다.",
  "없다. 실패하거나 중간에 멈춘 조각이 0개다.", "-"),
 ("07_job2_overview.png", "작업 2 (수분·건물기준·라벨) 실행 결과", "ok",
  "작업 2가 성공했다. 문제 없음.",
  "작업 2를 실행한 기록이다. 조각 4개가 모두 성공했다.",
  "없다.", "-"),
 ("08_job3_overview.png", "작업 3 (같은 상품 정리) 실행 결과", "ok",
  "작업 3은 오류 없이 끝났다. 하지만 작업 3의 '규칙'에 문제가 있다(10·14번).",
  "작업 3을 실행한 기록이다. 조각 4개가 모두 성공했다.",
  "실행은 성공했다. 프로그램이 멈추거나 오류가 난 건 아니다. 문제는 작업 3이 상품을 고르는 규칙이고, 10번과 14번에서 설명한다.",
  "-"),
 ("09_job4_overview.png", "작업 4 (선별·합치기) 실행 결과", "ok",
  "작업 4가 성공했다. 문제 없음.",
  "작업 4를 실행한 기록이다. 맵이 3개인 이유는 입력이 두 종류(작업 3 결과 + 추가 크롤링 파일)이기 때문이다.",
  "없다.", "-"),
 ("10_job3_counters.png", "작업 3이 센 숫자", "bad",
  "작업 3의 규칙 때문에 정상 상품 7개가 최종 데이터에서 빠졌다.",
  "작업 3이 일하면서 센 숫자들이다. 맨 아래 'Job3_Status'는 작업 3이 끝난 뒤 '포함/제외'가 몇 개씩인지다.",
  "자세한 내용은 맨 앞의 '작업 3 문제 쉽게 보기' 쪽을 보면 된다. 짧게 말하면 두 가지다. ① 이미 다른 이유로 떨어진 상품 355개의 탈락 이유를 '용량만 다름'으로 잘못 바꿔 적었다. ② 남길 상품을 고를 때 그 상품이 정상인지 안 보고 골라서, 정상인 상품 7개가 같이 빠졌다.",
  "①은 어차피 떨어질 상품이라 최종 데이터에는 영향이 없고, '탈락 이유별 숫자'만 틀렸다. ②는 최종 데이터 1,546개에 들어가야 할 상품 7개가 빠진 것이다."),
 ("11_job4_counters.png", "작업 4가 센 숫자", "ok",
  "숫자가 다 맞는다. 문제 없음.",
  "작업 4가 센 숫자들이다. 들어온 줄 8,826 → 나간 줄 8,853.",
  "없다. 들어온 줄(8,826)이 Gold 8,454 + 추가 371 = 8,825보다 1개 많은 건, 추가 크롤링 CSV 맨 위의 '열 이름 줄' 1줄까지 셌기 때문이다. 이 줄은 건너뛰었다.",
  "최종 데이터 = Gold 포함 1,175 + 추가 371 = 1,546개로 맞는다."),
 ("12_job1_run_log.png", "작업 1 실행 화면", "note",
  "실행은 성공했다. 로그에 원본 데이터의 빈칸 개수 등이 기록돼 있다.",
  "터미널에서 작업 1을 실행했을 때 나온 글자들(로그)이다. 'completed successfully'가 성공했다는 뜻이다.",
  "실행 문제는 없다. 중간의 'resource-types.xml not found'는 단순 안내 메시지라 오류가 아니다. 아래쪽 숫자는 원본 데이터 상태를 센 것이다. 예를 들어 수분이 비어 있는 상품이 4,031개, 사료 형태를 알 수 없는 상품이 195개다.",
  "이런 상품은 작업 2에서 '수분 10%로 채우기' 또는 '제외'로 처리한다. 하둡 실행의 문제가 아니라 원본 데이터의 특징이다."),
 ("13_job2_run_log.png", "작업 2 실행 화면", "note",
  "실행은 성공했다. 여기 적힌 탈락 이유별 숫자가 '정확한' 숫자다.",
  "작업 2를 실행했을 때의 로그다. 수분을 채운 개수, 라벨 개수, 포함/제외 판정 개수가 적혀 있다.",
  "실행 문제는 없다. 여기서 '포함 1,538개'는 임시 판정이다. 작업 3에서 용량만 다른 상품 363개가 더 빠져서 최종 포함은 1,175개가 된다.",
  "여기의 '영양성분 빈 값 985개'가 정확한 숫자다. 작업 3(14번)에서는 이 숫자가 700으로 줄어 있는데, 줄어든 285개가 작업 3이 탈락 이유를 잘못 바꿔 적은 상품이다."),
 ("14_job3_run_log.png", "작업 3 실행 화면", "bad",
  "실행은 성공했지만 규칙 문제로 정상 상품 7개가 빠졌다(10번과 같은 문제).",
  "작업 3을 실행했을 때의 로그다. 상품 2,692개를 '용량을 뺀 이름'으로 묶었더니 1,974묶음이 되었고, 그중 718개에 '용량만 다름'으로 탈락 표시를 했다.",
  "묶을 상품을 고를 때 '영양성분이 비어서 이미 떨어진 상품'도 같이 넣었다. 그래서 ① 이미 떨어진 상품 355개의 탈락 이유가 '용량만 다름'으로 바뀌었고, ② 묶음에서 이미 떨어진 상품이 남는 바람에 정상인 다른 용량 7개가 빠졌다.",
  "고치려면 '아직 떨어지지 않은 상품'끼리만 묶으면 된다. 고친 뒤에는 작업 3·4와 모델링을 다시 돌려야 한다."),
 ("15_job4_run_log.png", "작업 4 실행 화면", "ok",
  "실행이 성공했고 사이트별 개수 합이 1,546으로 맞는다. 문제 없음.",
  "작업 4를 실행했을 때의 로그다. 사이트별로 최종 데이터에 몇 개가 들어갔는지 적혀 있다.",
  "없다. 다나와 501 + zooplus 546 + petsathome 115 + petsmart 13 + 추가 크롤링 371 = 1,546개다.",
  "-"),
 ("16_problems_docker_safemode.png", "실행 직전에 생긴 문제 두 가지", "bad",
  "하둡을 돌리려는데 Docker가 멈춰 있었고, 다시 켠 직후에는 하둡이 점검 중이었다. 둘 다 해결하고 실행했다.",
  "12-03 하둡을 돌리기 직전 상황이다. 당시 기록(입력한 명령과 나온 결과)을 옮겨 다시 그린 화면이며, 실제 화면 캡처는 아니다.",
  "① Docker 멈춤: 하둡은 Docker라는 프로그램 안에서 돈다. 그런데 Docker 앱은 켜져 있는데 속은 멈춘 상태(화면이 멈춘 것과 비슷)라 어떤 명령에도 대답하지 않았다. 'exit=124'는 기다리다 시간이 다 돼서 포기했다는 뜻이다. ② 안전 모드: Docker를 다시 켠 직후 하둡이 '켜지면서 데이터를 점검하는 중(Safe mode is ON)'이라 잠깐 파일을 쓸 수 없었다.",
  "① Docker를 완전히 껐다가 다시 켜서 20초 만에 살아났다. ② 점검이 끝날 때까지 기다린 뒤 작업 1~4를 실행했고 모두 성공했다. 둘 다 결과 데이터에는 영향이 없다."),
]

BADGE = {"ok": ("문제 없음", "#0e6b4c"), "note": ("참고", "#8a6d00"),
         "warn": ("주의", "#c25e00"), "bad": ("문제 있음", "#c62828")}

summary_rows = "".join(
    f"<tr><td>{i+1:02d}</td><td>{html.escape(t)}</td><td style='white-space:nowrap'><b style='color:{BADGE[s][1]}'>{BADGE[s][0]}</b></td><td>{html.escape(one)}</td></tr>"
    for i, (_, t, s, one, *_r) in enumerate(ITEMS))

cards = []
for i, (f, t, s, one, what, prob, then) in enumerate(ITEMS):
    label, color = BADGE[s]
    then_html = "" if then == "-" else f"<h3>그래서 어떻게 되나?</h3><p>{html.escape(then)}</p>"
    tall = "tall" if f[:2] in ('10', '11', '12', '13', '14', '15') else ""
    cards.append(f"""<section class="card">
<h2><span class="no">{i+1:02d}</span>{html.escape(t)} <span class="badge" style="background:{color}">{label}</span></h2>
<div class="one" style="border-color:{color}">{html.escape(one)}</div>
<img src="{f}" class="{tall}">
<h3>이 화면은 뭐야?</h3><p>{html.escape(what)}</p>
<h3>문제가 뭐야?</h3><p>{html.escape(prob)}</p>
{then_html}
</section>""")

EXPLAIN = """<section class="card">
<h2>작업 3 문제 쉽게 보기 (10·14번)</h2>
<p><b>작업 3이 하는 일:</b> 같은 사료인데 용량만 다른 상품(예: 20kg, 15kg, 5kg)은 영양성분이 똑같아서 하나만 남긴다.
규칙은 <b>"원본 파일에서 먼저 나온 상품 1개만 남기고 나머지는 탈락"</b>이다.</p>

<h3>문제 ② 정상 상품이 빠진 경우 (실제 예: 하림 밥이보약 건강한 장)</h3>
<table class="ex"><tr><th>상품</th><th>원본 순서</th><th>작업 2 결과</th><th>작업 3 결과</th><th>최종</th></tr>
<tr><td>밥이보약 건강한 장 <b>6.8kg</b></td><td>먼저 나옴</td><td class="r">탈락 (영양성분 빈칸)</td><td>"남길 상품"으로 뽑힘</td><td class="r">없음</td></tr>
<tr><td>밥이보약 건강한 장 <b>3.4kg</b></td><td>나중에 나옴</td><td class="g">통과 (값 다 있음)</td><td class="r">탈락 ("용량만 다름")</td><td class="r">없음</td></tr></table>
<p>작업 3은 먼저 나온 6.8kg을 남기고 3.4kg을 탈락시켰다. 그런데 6.8kg은 이미 영양성분이 비어서 떨어진 상품이다.
<b>결국 둘 다 최종 데이터에 없다.</b> 원래는 정상인 3.4kg이 남아야 했다.
이런 상품이 <b>7개</b>다(최종 1,546개의 0.5%).</p>

<h3>문제 ① 탈락 이유를 잘못 적은 경우 (355개)</h3>
<p>영양성분이 비어서 이미 떨어진 상품이 묶음에서 두 번째 이후에 있으면, 작업 3이 탈락 이유를 "영양성분 빈칸" → <b>"용량만 다름"</b>으로 바꿔 적었다.
시험에 떨어진 이유를 잘못 기록한 것과 같다. 떨어진 건 맞아서 <b>최종 데이터는 그대로</b>지만, "이유별로 몇 개 떨어졌나" 숫자가 틀어졌다.</p>
<table class="ex"><tr><th>탈락 이유</th><th>작업 3 기록</th><th>원래 이유대로 세면</th></tr>
<tr><td>용량만 다름</td><td>718</td><td>363</td></tr>
<tr><td>영양성분 빈칸</td><td>700</td><td>985</td></tr>
<tr><td>형태가 두 개 이상</td><td>84</td><td>148</td></tr>
<tr><td>기타 (합계 100% 초과, 수분 없음)</td><td>14</td><td>20</td></tr></table>

<h3>왜 이런 일이 생겼나</h3>
<p>작업 3이 묶을 상품을 고를 때 <b>"이미 떨어진 상품인지"를 확인하지 않았기 때문</b>이다.
"아직 통과 중인 상품끼리만 묶는다"로 고치면 두 문제가 모두 사라진다.</p>
</section>"""

GLOSS = """<div class="box"><b>먼저 알아둘 말</b><br>
· <b>하둡</b>: 큰 데이터를 여러 컴퓨터가 나눠 처리하게 해 주는 프로그램<br>
· <b>노드</b>: 하둡을 이루는 컴퓨터 한 대 (여기서는 PC 안의 가상 컴퓨터 3개)<br>
· <b>HDFS</b>: 하둡의 저장 공간 / <b>YARN</b>: 하둡에서 계산을 맡는 부분<br>
· <b>작업(잡)</b>: 하둡에 시킨 일 한 번. 전처리는 작업 1~4 네 번으로 나눠 했다<br>
· <b>맵 / 리듀스</b>: 맵은 상품 한 줄씩 보고 고치는 단계, 리듀스는 같은 것끼리 모아 판단하는 단계<br>
· <b>카운터</b>: 하둡이 작업하면서 자동으로 센 숫자 (몇 줄 읽었는지, 몇 개 제외했는지 등)<br>
· <b>Docker</b>: 내 PC 안에 가상 컴퓨터를 만들어 주는 프로그램. 하둡이 이 안에서 돈다</div>"""

doc = f"""<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><title>하둡 실행 화면과 문제점</title>
<style>
@page{{size:A4;margin:14mm 13mm}}
body{{font:10.5pt/1.65 "Malgun Gothic","Noto Sans KR",sans-serif;color:#1d1708;margin:0}}
h1{{font-size:20pt;margin:0 0 4px}}
.sub{{color:#6b604a;margin:0 0 12px}}
table{{border-collapse:collapse;width:100%;font-size:9.5pt}}td,th{{border:1px solid #ddd;padding:5px 7px;text-align:left;vertical-align:top}}th{{background:#f4efe0}}
.card{{break-before:page}}
.card h2{{font-size:14pt;margin:0 0 6px;display:flex;align-items:center;gap:8px}}
.no{{display:inline-block;background:#1d1708;color:#fff;border-radius:6px;padding:0 7px;font-size:11pt}}
.badge{{color:#fff;font-size:9pt;border-radius:10px;padding:2px 9px;font-weight:700}}
.one{{border-left:5px solid;background:#faf7ef;padding:6px 10px;font-weight:700;margin-bottom:8px}}
img{{display:block;max-width:100%;max-height:135mm;margin:0 auto 8px;border:1px solid #ccc;object-fit:contain}}
img.tall{{max-height:235mm}}
h3{{font-size:11pt;margin:9px 0 2px}}
p{{margin:0 0 4px}}
.box{{background:#fff8e1;border:1px solid #f2b400;border-radius:8px;padding:8px 12px;margin-top:10px;font-size:10pt}}
.ex td.r{{color:#c62828;font-weight:700}}.ex td.g{{color:#0e6b4c;font-weight:700}}
</style>
<h1>하둡 실행 화면과 문제점</h1>
<p class="sub">골든멍타임 사료 분류 · 하둡 맵리듀스 전처리 · 최종 실행 2026-12-03</p>
<div class="box" style="margin:0 0 10px"><b>결론부터</b><br>
· 하둡 작업은 <b>한 번도 실패하지 않았다</b>. 실행한 작업 25개가 모두 성공했다.<br>
· <b>진짜 문제는 1개</b>: 작업 3의 규칙 때문에 정상 상품 7개가 최종 데이터에서 빠졌다 (10·14번, 다음 쪽 그림 설명).<br>
· <b>실행 직전 문제 2개</b>: Docker가 멈췄고, 다시 켠 직후 하둡이 점검 중이었다. 둘 다 해결했고 결과에는 영향이 없다 (16번).<br>
· 나머지는 문제가 아니라 <b>알아 두면 좋은 점</b>이다 (예전 폴더·기록이 남아 있음, 노드 3대가 PC 한 대 안에 있음).</div>
<table><tr><th style='white-space:nowrap'>번호</th><th>화면</th><th>판정</th><th>한 줄 요약</th></tr>{summary_rows}</table>
{GLOSS}
<p style="font-size:9pt;color:#888;margin-top:8px">01~11번은 하둡 웹 화면을 바로 캡처했다. 12~15번은 실행 로그 원문을 터미널 모양으로 그렸고, 16번은 당시 기록을 옮겨 다시 그렸다.</p>
{EXPLAIN}
{''.join(cards)}
</html>"""
(D / "hadoop_screenshots_report.html").write_text(doc, encoding="utf-8")
print("ok")
