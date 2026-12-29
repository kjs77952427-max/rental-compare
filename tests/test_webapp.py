#!/usr/bin/env python3
"""웹앱(index.html) 브라우저 E2E 테스트 — Playwright + Chromium headless.

검증 항목
  · 390px 모바일 화면에서 로드·배너·판정 배지·양방향 CTA·표·경고 렌더링
  · '테스트 입력' 임시 가격으로 계산 → 일시불/렌탈 판정, 손익분기, 카드 실적별 즉시 비교
  · 카드 실적 전환(30만/70만), '전월 실적 미달 → 0원 재계산' 스위치
  · 현금 사은품 슬라이더, 생수 월 지출 토글(프리셋/직접 입력)
  · 브랜드 칩·모델 변경 시 테스트 입력 초기화, URL 쿼리 파라미터 반영
  · 가로 스크롤(페이지 넘침) 없음, 콘솔 오류 없음
  · 미리보기 스크린샷 저장 (tests/preview/webapp_mobile_390_*.png)

실행: python3 tests/test_webapp.py
  - Playwright/Chromium 이 없는 환경에서는 SKIP(exit 0) 로 끝납니다.
  - Chromium 경로: 환경변수 PLAYWRIGHT_CHROMIUM_EXECUTABLE 또는 자동 탐색
"""
from __future__ import annotations

import functools
import http.server
import os
import sys
import threading
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_DIR.parent
PREVIEW_DIR = TEST_DIR / "preview"

# Chromium 공유 라이브러리 번들(있으면 LD_LIBRARY_PATH 에 추가)
_CHROMIUM_LIBS = "/workspace/.local/chromium-libs/root/usr/lib/x86_64-linux-gnu"
if os.path.isdir(_CHROMIUM_LIBS) and _CHROMIUM_LIBS not in os.environ.get("LD_LIBRARY_PATH", ""):
    os.environ["LD_LIBRARY_PATH"] = _CHROMIUM_LIBS + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")

passed = 0
failed = 0
failures: list = []


def ok(name: str, cond: bool, detail: str = ""):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        failures.append(name + (f" — {detail}" if detail else ""))


def eq(name: str, actual, expected):
    ok(name, actual == expected, f"actual={actual!r} expected={expected!r}")


def find_chromium() -> str | None:
    env = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
    if env and Path(env).is_file():
        return env
    cands = []
    for base in ("/workspace/.cache/ms-playwright", str(Path.home() / ".cache" / "ms-playwright")):
        p = Path(base)
        if p.is_dir():
            cands += sorted(p.glob("chromium-*/chrome-linux*/chrome"))
            cands += sorted(p.glob("chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell"))
    for c in cands:
        if c.is_file():
            return str(c)
    return None


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # pragma: no cover
        print("SKIP: playwright 없음 —", e)
        return 0

    exe = find_chromium()
    if not exe:
        print("SKIP: Chromium 실행 파일을 찾지 못했습니다.")
        return 0

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    # 로컬 정적 서버 (프로젝트 루트 그대로 서빙 — 배포 형태와 동일)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT_ROOT))

    class QuietServer(http.server.ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(PROJECT_ROOT), **kw)

        def log_message(self, format, *args):  # 조용히
            pass

    srv = QuietServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    print("server:", base, "| chromium:", exe)

    pw = sync_playwright().start()
    browser = pw.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])

    console_errors: list = []

    def new_mobile_page():
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.on("pageerror", lambda e: console_errors.append("pageerror: " + str(e)))
        page.on("console", lambda m: console_errors.append("console: " + m.text) if m.type == "error" else None)
        return ctx, page

    def wait_loaded(page):
        page.wait_for_function("document.getElementById('verdictBadge') && document.getElementById('verdictBadge').textContent !== '계산 중…'")

    def txt(page, sel):
        return page.inner_text(sel).strip()

    def attr(page, sel, name):
        return page.get_attribute(sel, name)

    def click_seg(page, seg_id, value):
        page.click(f"#{seg_id} button[data-value='{value}']")

    def set_range(page, sel, value):
        page.eval_on_selector(sel, "(el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', { bubbles: true })); }", value)

    def no_horizontal_overflow(page):
        return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")

    def no_card_overflow(page):
        return page.evaluate("Array.from(document.querySelectorAll('.card, .verdict')).every(e => e.scrollWidth <= e.clientWidth + 1)")

    try:
        # ─────────────────────────────────────────────────────
        # Phase 1 — 초기 상태 (공식몰 확인 10종 / 미확인 10종 · 기본 모델 verified=true)
        # ─────────────────────────────────────────────────────
        print("\n■ Phase 1 — 초기 상태")
        ctx, page = new_mobile_page()
        page.goto(base + "/index.html", wait_until="networkidle")
        wait_loaded(page)

        eq("초기 판정 배지 = 일시불 유리", txt(page, "#verdictBadge"), "일시불 유리")
        eq("초기 판정 문장", txt(page, "#verdictLine"), "일시불이 1,074,000원 저렴해요")
        eq("미검증 배너 숨김(검증완료 모델)", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"), True)
        eq("가격 검증 카운터", txt(page, "#dataStatus"), "가격 검증 10 / 20")
        eq("기본 모델", page.eval_on_selector("#modelSelect", "e => e.value"), "coway-chp-7211n")
        eq("기본 모델명", txt(page, "#modelName"), "아이콘 정수기 2 (CHP-7211N)")
        eq("검증 배지", txt(page, "#modelVerified"), "가격 검증 완료")
        eq("브랜드 칩 5개", page.locator("#brandChips .chip").count(), 5)
        eq("활성 브랜드 칩 = 코웨이", attr(page, "#brandChips .chip[data-brand='코웨이']", "aria-pressed"), "true")
        eq("기본 약정 5년", attr(page, "#yearsSeg button[data-value='5']", "aria-pressed"), "true")
        eq("기본 관리 방문관리", attr(page, "#manageSeg button[data-value='visit']", "aria-pressed"), "true")
        eq("기본 카드 미사용", attr(page, "#cardTierSeg button[data-value='0']", "aria-pressed"), "true")
        eq("현금 사은품 기본값", page.eval_on_selector("#cashGift", "e => e.value"), "0")
        eq("현금 사은품 표시", txt(page, "#cashGiftOut"), "0원")
        eq("샘플 계산 태그 숨김", page.eval_on_selector("#verdictSample", "e => e.hidden"), True)
        eq("양방향 CTA 2개 (모두 링크 입력 전)", page.locator("#ctaStack .cta.is-unlinked").count(), 2)
        ok("CTA 에 '링크 입력 전' 표시", page.locator("#ctaStack .cta-chip").count() == 2)
        ok("CTA 1순위 = 일시불(primary)", "cta-primary is-lump" in attr(page, "#ctaStack .cta:first-child", "class"),
           attr(page, "#ctaStack .cta:first-child", "class"))
        eq("막대 빈 상태 안내 없음", page.locator("#bars .bars-empty").count(), 0)
        ok("막대: 일시불 1,260,000원", "1,260,000원" in txt(page, "#bars"), txt(page, "#bars"))
        ok("막대: 렌탈 2,334,000원", "2,334,000원" in txt(page, "#bars"), txt(page, "#bars"))
        ok("상세표: 월 렌탈료 38,900원 × 60개월", "38,900원 × 60개월" in txt(page, "#detailTable"), txt(page, "#detailTable"))
        ok("손익분기 2년 9개월 (33개월)", "2년 9개월 (33개월)" in txt(page, "#beValue"), txt(page, "#beValue"))
        eq("카드 매트릭스 3행", page.locator("#cardMatrixTable tbody tr").count(), 3)
        ok("카드 매트릭스 0원 행 = 2,334,000원", "2,334,000원" in txt(page, "#cardMatrixTable tbody tr:first-child"))
        ok("카드 매트릭스: 일시불이 더 저렴 표시", "일시불" in txt(page, "#cardMatrixTable tbody tr:first-child") and "저렴" in txt(page, "#cardMatrixTable tbody tr:first-child"))
        ok("경고 항목 3개 이상", page.locator("#warnList li").count() >= 3, str(page.locator("#warnList li").count()))
        ok("경고에 '중도해지 위약금'", "중도해지 위약금" in txt(page, "#warnList"))
        ok("경고에 '전월 실적·카드 연회비'", "전월 실적·카드 연회비" in txt(page, "#warnList"))
        ok("검증완료 모델은 '공식몰 가격 검증 전' 경고 없음", "공식몰 가격 검증 전" not in txt(page, "#warnList"))
        ok("390px 가로 넘침 없음(초기)", no_horizontal_overflow(page))
        ok("카드 내부 가로 넘침 없음(초기)", no_card_overflow(page))
        page.screenshot(path=str(PREVIEW_DIR / "webapp_mobile_390_initial.png"), full_page=True)

        # ─────────────────────────────────────────────────────
        # Phase 2 — 테스트 입력으로 임시 가격 계산 (기본 모델 = 검증완료 코웨이)
        # ─────────────────────────────────────────────────────
        print("■ Phase 2 — 테스트 입력 & 상호작용")
        page.click("#testInputDetails summary")
        ok("'🧪 테스트 입력' 펼침", page.eval_on_selector("#testInputDetails", "e => e.open"))
        ok("월 렌탈료 라벨에 조건 표시", "5년 방문관리" in txt(page, "#tFeeLabel"))

        page.fill("#tLump", "890000")
        page.fill("#tFilter", "140000")
        page.fill("#tFee", "35000")
        page.fill("#tCardFee", "20000")
        page.fill("#tD300", "15000")
        page.fill("#tD700", "25000")

        # 기대: 일시불 890,000 + 140,000×5 = 1,590,000 / 렌탈(카드0) 35,000×60 = 2,100,000 → 일시불 510,000원 저렴
        eq("배지 = 일시불 유리", txt(page, "#verdictBadge"), "일시불 유리")
        eq("판정 문장", txt(page, "#verdictLine"), "일시불이 510,000원 저렴해요")
        ok("판정 카드 클래스 is-lump", "is-lump" in attr(page, "#verdictCard", "class"))
        eq("샘플 계산 태그 표시", page.eval_on_selector("#verdictSample", "e => e.hidden"), False)
        ok("검증완료 모델은 테스트 입력 중에도 배너 숨김", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"))
        ok("손익분기 39개월 (3년 3개월)", "3년 3개월 (39개월)" in txt(page, "#beValue"), txt(page, "#beValue"))
        ok("CTA 1순위 = 일시불(primary)", "cta-primary is-lump" in attr(page, "#ctaStack .cta:first-child", "class"))
        ok("CTA 2순위 = 렌탈(secondary)", "cta-secondary is-rental" in attr(page, "#ctaStack .cta:nth-child(2)", "class"))
        ok("경고: 샘플 계산(테스트 입력값)", "샘플 계산 (테스트 입력값)" in txt(page, "#warnList"))
        ok("경고: 0원 항목 없음", "0원으로 입력된 항목" not in txt(page, "#warnList"))
        bars_text = txt(page, "#bars")
        ok("막대: 일시불 1,590,000원", "1,590,000원" in bars_text)
        ok("막대: 렌탈 2,100,000원", "2,100,000원" in bars_text)
        ok("상세표: 월 렌탈료 35,000원 × 60개월", "35,000원 × 60개월" in txt(page, "#detailTable"))
        ok("상세표: 필터 유지비 140,000원 × 5년", "140,000원 × 5년" in txt(page, "#detailTable"))
        # 카드 매트릭스 즉시 비교 (0원: 2,100,000 / 30만: 20,000×60+100,000=1,300,000 / 70만: 10,000×60+100,000=700,000)
        rows = page.locator("#cardMatrixTable tbody tr")
        ok("매트릭스 0원 행 2,100,000원", "2,100,000원" in rows.nth(0).inner_text())
        ok("매트릭스 30만 행 1,300,000원", "1,300,000원" in rows.nth(1).inner_text())
        ok("매트릭스 70만 행 700,000원", "700,000원" in rows.nth(2).inner_text())
        ok("매트릭스 30만: 렌탈 29만 원 저렴", "렌탈 29만 원 저렴" in rows.nth(1).inner_text(), rows.nth(1).inner_text())
        ok("매트릭스 활성 행 = 0원", "is-active" in (rows.nth(0).get_attribute("class") or ""))

        # 2-a. 제휴카드 30만 실적 선택 → 렌탈 유리
        click_seg(page, "cardTierSeg", "300k")
        eq("30만: 배지 = 렌탈 유리", txt(page, "#verdictBadge"), "렌탈 유리")
        eq("30만: 판정 문장", txt(page, "#verdictLine"), "렌탈이 290,000원 저렴해요")
        ok("30만: 판정 카드 is-rental", "is-rental" in attr(page, "#verdictCard", "class"))
        ok("30만: CTA 1순위 = 렌탈(primary)", "cta-primary is-rental" in attr(page, "#ctaStack .cta:first-child", "class"))
        ok("30만: CTA 2순위 = 일시불(secondary)", "cta-secondary is-lump" in attr(page, "#ctaStack .cta:nth-child(2)", "class"))
        ok("30만: 활성 행 = 30만 실적", "30만 실적" in rows.nth(1).inner_text() and "is-active" in (rows.nth(1).get_attribute("class") or ""))
        ok("30만: 매트릭스 안내 800,000원 증가", "800,000원 늘어납니다" in txt(page, "#cardMatrixNote"), txt(page, "#cardMatrixNote"))
        ok("30만: 경고 전월 실적 미달", "전월 실적 미달 시 할인 제외" in txt(page, "#warnList"))
        ok("30만: 상세표 카드 할인 15,000원 × 60개월", "15,000원 × 60개월" in txt(page, "#detailTable"))
        ok("30만: 상세표 연회비 20,000원 × 5년", "20,000원 × 5년" in txt(page, "#detailTable"))
        ok("30만: 막대에 카드 미사용 참고 2,100,000원", "2,100,000원" in txt(page, "#bars"))
        ok("30만: 손익분기 107개월 (8년 11개월)", "8년 11개월 (107개월)" in txt(page, "#beValue"), txt(page, "#beValue"))

        # 2-b. '전월 실적 미달 → 할인 0원 재계산' 스위치 ON
        page.click(".switch")
        ok("실적 미달 스위치 켜짐", page.eval_on_selector("#cardMissed", "e => e.checked"))
        eq("실적 미달: 배지 = 일시불 유리", txt(page, "#verdictBadge"), "일시불 유리")
        eq("실적 미달: 판정 문장", txt(page, "#verdictLine"), "일시불이 510,000원 저렴해요")
        ok("실적 미달: 힌트 표시", "실적 미달 스위치 ON" in txt(page, "#cardTierHint"), txt(page, "#cardTierHint"))
        ok("실적 미달: 활성 행 = 0원 행", "is-active" in (rows.nth(0).get_attribute("class") or ""))
        ok("실적 미달: 매트릭스 안내 스위치 문구", "'실적 미달' 스위치가 켜져 있어" in txt(page, "#cardMatrixNote"), txt(page, "#cardMatrixNote"))
        ok("실적 미달: 경고 문구", "실적 미달 → 할인 0원 재계산 중" in txt(page, "#warnList"))
        ok("실적 미달: 판정 조건에 실적 미달(0원)", "실적 미달(0원)" in txt(page, "#condSummary") or "실적 미달(0원)" in txt(page, "#verdictDiff"), txt(page, "#verdictDiff"))

        # 스위치 OFF → 다시 렌탈 유리
        page.click(".switch")
        ok("스위치 OFF", not page.eval_on_selector("#cardMissed", "e => e.checked"))
        eq("스위치 OFF: 렌탈 유리 복귀", txt(page, "#verdictBadge"), "렌탈 유리")

        # 2-c. 현금 사은품 슬라이더 10만 원
        set_range(page, "#cashGift", 100000)
        eq("사은품 표시 10만 원", txt(page, "#cashGiftOut"), "10만 원")
        # 렌탈 1,300,000 − 100,000 = 1,200,000 → 390,000원 저렴
        eq("사은품 10만: 판정 문장", txt(page, "#verdictLine"), "렌탈이 390,000원 저렴해요")
        ok("사은품 10만: 판정 조건 표기", "사은품 10만 원" in txt(page, "#verdictDiff"), txt(page, "#verdictDiff"))
        ok("사은품 10만: 막대 부가설명", "사은품 100,000원" in txt(page, "#bars"))
        ok("사은품 10만: 경고 사은품 반영", "현금 사은품 100,000원 반영" in txt(page, "#warnList"))

        # 2-d. 생수 월 지출 토글 (프리셋 3~4인 4만)
        ok("생수 참고선 기본 숨김", page.eval_on_selector("#waterLine", "e => e.hidden"))
        click_seg(page, "waterSeg", "family")
        ok("생수 4만: 참고선 표시", not page.eval_on_selector("#waterLine", "e => e.hidden"))
        wt = txt(page, "#waterLine")
        ok("생수 4만: 60개월 2,400,000원", "2,400,000원" in wt, wt)
        ok("생수 4만: 일시불 810,000원 절약", "일시불: 810,000원 절약" in wt, wt)
        ok("생수 4만: 렌탈 1,200,000원 절약", "렌탈: 1,200,000원 절약" in wt, wt)
        ok("생수 4만: 막대 추가", page.locator("#bars .bar-water").count() == 1)
        ok("생수 4만: URL 쿼리 반영", "waterPreset=family" in page.url, page.url)

        # 2-e. 생수 직접 입력
        click_seg(page, "waterSeg", "custom")
        ok("생수 직접 입력창 표시", not page.eval_on_selector("#waterDirectWrap", "e => e.hidden"))
        page.fill("#waterDirect", "27500")
        wt = txt(page, "#waterLine")
        ok("생수 직접 27,500원: 60개월 1,650,000원", "1,650,000원" in wt, wt)
        ok("생수 직접: URL water=27500", "water=27500" in page.url, page.url)
        click_seg(page, "waterSeg", "family")  # 스크린샷용으로 4만 원 프리셋 복귀

        # 2-f. 링크 입력 전 CTA 클릭 → 토스트
        ok("390px 가로 넘침 없음(샘플 상태)", no_horizontal_overflow(page))
        ok("카드 내부 가로 넘침 없음(샘플 상태)", no_card_overflow(page))
        page.screenshot(path=str(PREVIEW_DIR / "webapp_mobile_390_sample.png"), full_page=True)
        page.click("#ctaStack .cta:first-child")
        page.wait_for_selector("#toast:not([hidden])")
        ok("링크 미입력 토스트", "제휴 링크가 아직 입력되지 않았습니다" in txt(page, "#toast"), txt(page, "#toast"))

        # 2-g. 약정기간 3년으로 변경 → 해당 조건 월 렌탈료 테스트값 초기화 → 공식 3년 방문 렌탈료(38,900원) 적용
        click_seg(page, "yearsSeg", "3")
        eq("3년: 약정 버튼 활성", attr(page, "#yearsSeg button[data-value='3']", "aria-pressed"), "true")
        eq("3년: 월 렌탈료 테스트값 초기화", page.eval_on_selector("#tFee", "e => e.value"), "")
        ok("3년: 라벨 갱신", "3년 방문관리" in txt(page, "#tFeeLabel"), txt(page, "#tFeeLabel"))
        ok("3년: 공식 렌탈료 적용(41,900원 × 36개월)", "41,900원 × 36개월" in txt(page, "#detailTable"), txt(page, "#detailTable"))
        ok("3년: 0원 항목 경고 없음", "0원으로 입력된 항목" not in txt(page, "#warnList"), txt(page, "#warnList"))
        ok("3년: 일시불 총액 1,310,000원 (890,000+140,000×3)", "1,310,000원" in txt(page, "#detailTable"))
        eq("3년: 판정 = 렌탈 유리 (공식 3년 방문 41,900원)", txt(page, "#verdictBadge"), "렌탈 유리")
        eq("3년: 판정 문장", txt(page, "#verdictLine"), "렌탈이 381,600원 저렴해요")
        ok("3년: 손익분기 4년 4개월 (52개월)", "4년 4개월 (52개월)" in txt(page, "#beValue"), txt(page, "#beValue"))

        # 2-h. 브랜드 칩 '쿠쿠' → 첫 모델 선택 + 테스트 입력 초기화(공식몰 확인 데이터로 계산)
        page.click("#brandChips .chip[data-brand='쿠쿠']")
        eq("쿠쿠 칩 → 첫 쿠쿠 모델", page.eval_on_selector("#modelSelect", "e => e.value"), "cuckoo-cp-abs100g")
        eq("쿠쿠 모델명", txt(page, "#modelName"), "인스퓨어 스팀 100 끓인물 (CP-ABS100G)")
        eq("쿠쿠 칩 활성", attr(page, "#brandChips .chip[data-brand='쿠쿠']", "aria-pressed"), "true")
        eq("모델 변경 시 테스트 입력 초기화", page.eval_on_selector("#tLump", "e => e.value"), "")
        eq("테스트 입력 초기화 후 = 공식 데이터로 계산(렌탈 유리)", txt(page, "#verdictBadge"), "렌탈 유리")
        eq("쿠쿠 공식 데이터 판정 문장", txt(page, "#verdictLine"), "렌탈이 481,600원 저렴해요")
        eq("쿠쿠 모델 검증 배지", txt(page, "#modelVerified"), "가격 검증 완료")
        eq("검증완료 모델은 미검증 배너 숨김", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"), True)

        # 2-i. 미확인 모델(LG) 선택 → 미검증 배너·'가격 입력 전'·테스트 입력 버튼
        page.click("#brandChips .chip[data-brand='LG 퓨리케어']")
        eq("LG 칩 → 첫 LG 모델", page.eval_on_selector("#modelSelect", "e => e.value"), "lg-wd507aw")
        eq("미확인 모델 배지 = 가격 입력 전", txt(page, "#verdictBadge"), "가격 입력 전")
        ok("미확인 모델 배너 표시", not page.eval_on_selector("#unverifiedBanner", "e => e.hidden"))
        ok("배너 기본 문구", "아직 공식몰에서 확인한 가격이 입력되지 않아" in txt(page, "#unverifiedText"))
        eq("가격 검증 카운터 유지", txt(page, "#dataStatus"), "가격 검증 10 / 20")
        eq("미확인 모델은 빈 막대 안내", page.locator("#bars .bars-empty").count(), 1)
        page.click("#openTestInput")
        ok("'테스트 가격 입력해 보기' → details 열림", page.eval_on_selector("#testInputDetails", "e => e.open"))
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 3 — URL 쿼리 파라미터 딥링크
        # ─────────────────────────────────────────────────────
        print("■ Phase 3 — URL 딥링크")
        ctx, page = new_mobile_page()
        page.goto(base + "/index.html?model=lg-wd507aw&years=6&manage=self&card=700k&gift=20000&waterPreset=small", wait_until="networkidle")
        wait_loaded(page)
        eq("딥링크: 모델", page.eval_on_selector("#modelSelect", "e => e.value"), "lg-wd507aw")
        eq("딥링크: 모델명", txt(page, "#modelName"), "오브제컬렉션 정수기 (WD507AW)")
        eq("딥링크: 6년", attr(page, "#yearsSeg button[data-value='6']", "aria-pressed"), "true")
        eq("딥링크: 자가관리", attr(page, "#manageSeg button[data-value='self']", "aria-pressed"), "true")
        eq("딥링크: 70만", attr(page, "#cardTierSeg button[data-value='700k']", "aria-pressed"), "true")
        eq("딥링크: 사은품 20,000원", page.eval_on_selector("#cashGift", "e => e.value"), "20000")
        eq("딥링크: 사은품 표시 2만 원", txt(page, "#cashGiftOut"), "2만 원")
        eq("딥링크: 생수 1~2인 프리셋", attr(page, "#waterSeg button[data-value='small']", "aria-pressed"), "true")
        ok("딥링크: 생수 72개월 1,440,000원 (20,000×72)", "1,440,000원" in txt(page, "#waterLine"), txt(page, "#waterLine"))
        ok("딥링크: 390px 가로 넘침 없음", no_horizontal_overflow(page))
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 4 — 좁은 화면(320px) 가로 넘침 확인
        # ─────────────────────────────────────────────────────
        print("■ Phase 4 — 320px 좁은 화면")
        ctx = browser.new_context(viewport={"width": 320, "height": 700}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.goto(base + "/index.html", wait_until="networkidle")
        wait_loaded(page)
        ok("320px 가로 넘침 없음", no_horizontal_overflow(page))
        ctx.close()

        eq("콘솔 오류 없음", console_errors, [])
    except Exception as e:
        ok("예외 없이 테스트 완료", False, f"{type(e).__name__}: {e}")
        try:
            print("current url:", page.url)
        except Exception:
            pass
    finally:
        try:
            browser.close()
        except Exception:
            pass
        pw.stop()
        srv.shutdown()

    print("\n────────────────────────────────────────")
    print(f"결과: {passed} passed, {failed} failed")
    if failed:
        print("실패 목록:")
        for f in failures:
            print("  ✗ " + f)
        return 1
    print("✅ 웹앱 E2E 테스트 전부 통과")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
