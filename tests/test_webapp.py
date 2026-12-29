#!/usr/bin/env python3
"""웹앱(index.html) 브라우저 E2E 테스트 — Playwright + Chromium headless.

검증 항목
  · 390px 첫 화면: 헤더(살림계산기 · 정수기 실총액 비교 / 공식몰 기준 2026.12),
    인기 모델 빠른 선택 칩 4개, 모델 드롭다운에 공식몰 확인 10종만 노출
  · 결과 히어로 카드(#verdictCard)가 모델 선택 바로 아래(조건 카드보다 위)에 있고
    스크롤 없이 390×844 첫 화면 안에 들어옴 (판정 + 막대 + 총액 + 버튼)
  · 일반 방문자 화면: 🧪 테스트 입력·미검증 배너·개발 메타 숨김, '링크 입력 전' 문구 없음
  · CTA: 유리한 쪽은 공식몰 링크(제휴 링크 미입력 시), 나머지는 '준비 중' 안내
  · 조건 조절 즉시 위 결과 갱신(약정·관리·사은품·생수), 미운영 조건 안내
  · 공식몰 기준 출처 카드(현재 모델 공식몰 URL·전체 10종 출처) + 제휴 고지
  · ?all=1 → 미확인 10종 포함 20종 노출, ?test=1/?admin=1 → 테스트 입력·배너 표시
  · 테스트 입력값 계산(카드 30만/70만·실적 미달 스위치·사은품·생수)과 URL 동기화
  · URL 딥링크 · 320px 가로 넘침 없음 · 콘솔 오류 없음
  · 미리보기 스크린샷 저장 (tests/preview/webapp_mobile_390_*.png)

실행: python3 tests/test_webapp.py
  - Playwright/Chromium 이 없는 환경에서는 SKIP(exit 0) 로 끝납니다.
  - Chromium 경로: 환경변수 PLAYWRIGHT_CHROMIUM_EXECUTABLE 또는 자동 탐색
"""
from __future__ import annotations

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

    def new_mobile_page(width=390, height=844):
        ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.on("pageerror", lambda e: console_errors.append("pageerror: " + str(e)))
        page.on("console", lambda m: console_errors.append("console: " + m.text) if m.type == "error" else None)
        return ctx, page

    def wait_loaded(page):
        page.wait_for_function("document.getElementById('verdictBadge') && document.getElementById('verdictBadge').textContent !== '계산 중…'")

    def open_page(path="/index.html", width=390, height=844):
        ctx, page = new_mobile_page(width, height)
        page.goto(base + path, wait_until="networkidle")
        wait_loaded(page)
        return ctx, page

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

    def box(page, sel):
        return page.eval_on_selector(sel, "e => { const r = e.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, height: r.height }; }")

    try:
        # ─────────────────────────────────────────────────────
        # Phase 1 — 일반 방문자 첫 화면 (390×844 · 스크롤 없음)
        # ─────────────────────────────────────────────────────
        print("\n■ Phase 1 — 일반 방문자 첫 화면")
        ctx, page = open_page()
        html = page.content()

        ok("헤더 브랜드 '살림계산기 · 정수기 실총액 비교'", "살림계산기" in txt(page, ".brand-name") and "정수기 실총액 비교" in txt(page, ".brand-name"), txt(page, ".brand-name"))
        eq("헤더 신뢰 칩 = 공식몰 기준 2026.12", txt(page, "#trustChip"), "공식몰 기준 2026.12")
        ok("개발자용 '가격 검증 10 / 20' 배지 없음", "가격 검증 10" not in page.inner_text("body"))
        eq("테스트 모드 칩 숨김", page.eval_on_selector("#adminChip", "e => e.hidden"), True)

        # 모델 목록: verified 10종만
        option_values = page.eval_on_selector_all("#modelSelect option", "els => els.map(e => e.value)")
        eq("모델 드롭다운 = 공식몰 확인 10종만", len(option_values), 10)
        ok("미확인 모델(lg-wd507aw)은 기본 목록에서 숨김", "lg-wd507aw" not in option_values, str(option_values))
        ok("미확인 모델(skm-wpu-a1100c)은 기본 목록에서 숨김", "skm-wpu-a1100c" not in option_values)
        eq("빠른 선택 칩 4개", page.locator("#quickChips .chip").all_inner_texts(), ["아이콘2", "아이콘얼음", "LG듀얼", "쿠쿠끓인물"])
        eq("활성 칩 = 아이콘2", attr(page, "#quickChips .chip[data-model-id='coway-chp-7211n']", "aria-pressed"), "true")
        eq("기본 모델", page.eval_on_selector("#modelSelect", "e => e.value"), "coway-chp-7211n")
        eq("기본 모델명", txt(page, "#modelName"), "아이콘 정수기 2 (CHP-7211N)")
        eq("검증 배지", txt(page, "#modelVerified"), "공식몰 확인")

        # 결과 히어로 — 모델 카드 바로 아래, 조건 카드보다 위 + 첫 화면 안
        model_bottom = box(page, ".model-card")["bottom"]
        verdict = box(page, "#verdictCard")
        cond_top = box(page, "#condCard")["top"]
        cta_bottom = box(page, "#ctaStack")["bottom"]
        ok("결과 히어로가 모델 선택 바로 아래", abs(verdict["top"] - model_bottom) < 20, f"model_bottom={model_bottom} verdict_top={verdict['top']}")
        ok("결과 히어로가 조건 카드보다 위", verdict["bottom"] <= cond_top, f"verdict_bottom={verdict['bottom']} cond_top={cond_top}")
        ok("390×844 첫 화면 안에 결과 히어로 전체가 들어옴", verdict["bottom"] <= 844, f"verdict_bottom={verdict['bottom']}")
        ok("첫 화면 안에 CTA 버튼까지 표시", cta_bottom <= 844, f"cta_bottom={cta_bottom}")
        ok("DOM 순서: model-card → verdictCard → condCard",
           page.evaluate("!!(document.querySelector('.model-card').compareDocumentPosition(document.getElementById('verdictCard')) & 4) && !!(document.getElementById('verdictCard').compareDocumentPosition(document.getElementById('condCard')) & 4)"))

        # 판정
        eq("초기 판정 배지 = 일시불 유리", txt(page, "#verdictBadge"), "일시불 유리")
        eq("초기 판정 문장", txt(page, "#verdictLine"), "일시불이 1,074,000원 저렴해요")
        ok("판정 부연에 조건·총액", "5년 · 방문관리 · 카드 미사용 기준" in txt(page, "#verdictDiff") and "일시불 1,260,000원 vs 렌탈 2,334,000원" in txt(page, "#verdictDiff"), txt(page, "#verdictDiff"))
        ok("막대: 일시불 1,260,000원", "1,260,000원" in txt(page, "#bars"), txt(page, "#bars"))
        ok("막대: 렌탈 2,334,000원", "2,334,000원" in txt(page, "#bars"), txt(page, "#bars"))
        eq("현금 사은품 기본값", page.eval_on_selector("#cashGift", "e => e.value"), "0")
        eq("기본 약정 5년", attr(page, "#yearsSeg button[data-value='5']", "aria-pressed"), "true")
        eq("기본 관리 방문관리", attr(page, "#manageSeg button[data-value='visit']", "aria-pressed"), "true")
        eq("기본 카드 미사용", attr(page, "#cardTierSeg button[data-value='0']", "aria-pressed"), "true")
        eq("제휴카드 미반영 안내", txt(page, "#cardTierHint"), "제휴카드 할인 미반영")

        # 개발자용 UI 숨김
        eq("미검증 배너 숨김", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"), True)
        eq("🧪 테스트 입력 숨김", page.eval_on_selector("#testInputDetails", "e => e.hidden"), True)
        eq("개발 메타(footerMeta) 숨김", page.eval_on_selector("#footerMeta", "e => e.hidden"), True)
        ok("'링크 입력 전' 미완성 문구 없음", "링크 입력 전" not in page.inner_text("body") and "링크 입력 전" not in html)

        # CTA — 유리한 쪽(일시불)은 공식몰로 연결, 다른 쪽은 '준비 중' 안내
        cta1 = page.locator("#ctaStack .cta").nth(0)
        cta2 = page.locator("#ctaStack .cta").nth(1)
        ok("CTA 1순위 = 일시불(일시불 유리)", "cta-primary is-lump" in (cta1.get_attribute("class") or ""), cta1.get_attribute("class"))
        ok("CTA 1순위는 공식몰 링크(새 창)", cta1.evaluate("e => e.tagName") == "A" and "coway.com/product/detail?prdno=1494" in (cta1.get_attribute("href") or "") and cta1.get_attribute("target") == "_blank", f"href={cta1.get_attribute('href')}")
        ok("CTA 1순위 문구 = 공식몰에서 구매가 확인", "공식몰에서 구매가 확인" in cta1.inner_text(), cta1.inner_text())
        ok("CTA 2순위 = 준비 중 안내 버튼", cta2.evaluate("e => e.tagName") == "BUTTON" and "is-pending" in (cta2.get_attribute("class") or "") and "준비 중" in cta2.inner_text(), cta2.inner_text())
        ok("CTA 에 '링크 입력 전' 없음", "링크 입력 전" not in cta1.inner_text() and "링크 입력 전" not in cta2.inner_text())

        # 상세·매트릭스·경고
        ok("상세표: 월 렌탈료 38,900원 × 60개월", "38,900원 × 60개월" in txt(page, "#detailTable"), txt(page, "#detailTable"))
        ok("손익분기 2년 9개월 (33개월)", "2년 9개월 (33개월)" in txt(page, "#beValue"), txt(page, "#beValue"))
        eq("카드 매트릭스 3행", page.locator("#cardMatrixTable tbody tr").count(), 3)
        ok("카드 매트릭스 0원 행 = 2,334,000원", "2,334,000원" in txt(page, "#cardMatrixTable tbody tr:first-child"))
        ok("경고 항목 3개 이상", page.locator("#warnList li").count() >= 3, str(page.locator("#warnList li").count()))
        ok("경고에 '중도해지 위약금'", "중도해지 위약금" in txt(page, "#warnList"))
        ok("공식몰 확인 모델은 '공식몰 가격 확인 전' 경고 없음", "공식몰 가격 확인 전" not in txt(page, "#warnList"))

        # 출처 카드 + 제휴 고지
        ok("출처 카드: 현재 모델 공식몰 URL 링크", page.locator("#sourceCurrent a.source-link").count() == 1 and "coway.com/product/detail?prdno=1494" in (attr(page, "#sourceCurrent a.source-link", "href") or ""), attr(page, "#sourceCurrent a.source-link", "href"))
        ok("출처 카드: 공식몰 확인 문구", "코웨이 공식몰에서 확인" in txt(page, "#sourceCurrent"), txt(page, "#sourceCurrent"))
        eq("출처 카드: 전체 모델 출처 10개", page.locator("#sourceList li").count(), 10)
        eq("출처 카드: 전체 출처접힘", page.eval_on_selector("#sourceAll", "e => e.open"), False)
        ok("제휴 고지 문구", "제휴" in txt(page, "#affiliateDisclosure") and "쿠팡 파트너스" in txt(page, "#affiliateDisclosure") and "수수료" in txt(page, "#affiliateDisclosure"), txt(page, "#affiliateDisclosure"))

        ok("390px 가로 넘침 없음(초기)", no_horizontal_overflow(page))
        ok("카드 내부 가로 넘침 없음(초기)", no_card_overflow(page))
        page.screenshot(path=str(PREVIEW_DIR / "webapp_mobile_390_initial.png"), full_page=True)
        page.screenshot(path=str(PREVIEW_DIR / "webapp_mobile_390_first_screen.png"), full_page=False)

        # ─────────────────────────────────────────────────────
        # Phase 2 — 조건 조절 → 바로 위 결과 실시간 갱신 (일반 모드)
        # ─────────────────────────────────────────────────────
        print("■ Phase 2 — 조건 조절 실시간 갱신")
        click_seg(page, "yearsSeg", "3")
        eq("3년 선택 → 판정 문장 갱신", txt(page, "#verdictLine"), "일시불이 248,400원 저렴해요")
        ok("3년 선택 → 상세 조건 요약 갱신", "3년 · 방문관리 · 카드 미사용" in txt(page, "#condSummary"), txt(page, "#condSummary"))
        click_seg(page, "manageSeg", "self")
        eq("자가관리 → 판정 문장 갱신", txt(page, "#verdictLine"), "일시불이 140,400원 저렴해요")
        set_range(page, "#cashGift", 100000)
        eq("사은품 표시 10만 원", txt(page, "#cashGiftOut"), "10만 원")
        eq("사은품 10만 → 판정 문장", txt(page, "#verdictLine"), "일시불이 40,400원 저렴해요")
        set_range(page, "#cashGift", 200000)
        eq("사은품 20만 → 렌탈 유리로 반전", txt(page, "#verdictBadge"), "렌탈 유리")
        eq("사은품 20만 → 판정 문장", txt(page, "#verdictLine"), "렌탈이 59,600원 저렴해요")
        ok("렌탈 유리 → CTA 1순위 = 렌탈(공식몰 조건 확인)", "cta-primary is-rental" in (attr(page, "#ctaStack .cta:first-child", "class") or "") and "공식몰에서 렌탈 조건 확인" in txt(page, "#ctaStack .cta:first-child"), txt(page, "#ctaStack .cta:first-child"))
        ok("렌탈 유리 → CTA 2순위 = 일시불 준비 중", "is-pending" in (attr(page, "#ctaStack .cta:nth-child(2)", "class") or "") and "준비 중" in txt(page, "#ctaStack .cta:nth-child(2)"))
        click_seg(page, "waterSeg", "family")
        ok("생수 4만 참고선 표시", not page.eval_on_selector("#waterLine", "e => e.hidden"))
        ok("생수 4만: 36개월 1,440,000원", "1,440,000원" in txt(page, "#waterLine"), txt(page, "#waterLine"))
        ok("생수 4만: 막대 추가", page.locator("#bars .bar-water").count() == 1)
        ok("URL에 조건 반영(3년·자가·사은품·생수)", "years=3" in page.url and "manage=self" in page.url and "gift=200000" in page.url and "waterPreset=family" in page.url, page.url)
        ok("390px 가로 넘침 없음(조건 조절 후)", no_horizontal_overflow(page))
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 3 — 빠른 선택 칩 · 미운영 조건 안내
        # ─────────────────────────────────────────────────────
        print("■ Phase 3 — 빠른 선택 칩 & 미운영 조건")
        ctx, page = open_page()
        page.click("#quickChips .chip[data-model-id='lg-wu923as']")
        eq("LG듀얼 칩 → 모델 변경", page.eval_on_selector("#modelSelect", "e => e.value"), "lg-wu923as")
        eq("LG듀얼 5년 판정", txt(page, "#verdictLine"), "일시불이 640,000원 저렴해요")
        ok("LG듀얼: 3년 버튼 '미운영' 표시", "미운영" in txt(page, "#yearsSeg button[data-value='3']") and "is-unavailable" in (attr(page, "#yearsSeg button[data-value='3']", "class") or ""), txt(page, "#yearsSeg button[data-value='3']"))
        eq("약정 힌트 = 일부 약정 미운영", txt(page, "#yearsHint"), "일부 약정 미운영")
        click_seg(page, "yearsSeg", "3")
        eq("LG듀얼 3년 → 조건 확인 필요", txt(page, "#verdictBadge"), "조건 확인 필요")
        eq("LG듀얼 3년 → 안내 문장", txt(page, "#verdictLine"), "선택한 조건의 렌탈 요금이 없어요")
        ok("LG듀얼 3년 → 막대 대신 안내", page.locator("#bars .bars-empty").count() == 1 and "약정기간이나 관리방식을 바꿔" in txt(page, "#bars"))
        ok("LG듀얼 3년 → 매트릭스 안내", "약정기간·관리방식을 바꿔" in txt(page, "#cardMatrixNote"), txt(page, "#cardMatrixNote"))
        ok("LG듀얼 3년 → 경고에 '선택한 조건의 렌탈 요금 없음'", "선택한 조건의 렌탈 요금 없음" in txt(page, "#warnList"))

        page.click("#quickChips .chip[data-model-id='cuckoo-cp-abs100g']")
        eq("쿠쿠끓인물 칩 → 모델 변경", page.eval_on_selector("#modelSelect", "e => e.value"), "cuckoo-cp-abs100g")
        eq("쿠쿠끓인물 3년 방문 판정 = 렌탈 유리", txt(page, "#verdictBadge"), "렌탈 유리")
        eq("쿠쿠끓인물 3년 방문 판정 문장", txt(page, "#verdictLine"), "렌탈이 381,600원 저렴해요")
        click_seg(page, "yearsSeg", "5")
        eq("쿠쿠끓인물 5년 방문 판정 = 일시불 유리", txt(page, "#verdictLine"), "일시불이 504,000원 저렴해요")

        page.click("#quickChips .chip[data-model-id='coway-chpi-7400n']")
        eq("아이콘얼음 칩 → 모델 변경", page.eval_on_selector("#modelSelect", "e => e.value"), "coway-chpi-7400n")
        ok("아이콘얼음: 자가관리 '미운영' 표시", "미운영" in txt(page, "#manageSeg button[data-value='self']"))
        click_seg(page, "manageSeg", "self")
        eq("아이콘얼음 자가관리 → 조건 확인 필요", txt(page, "#verdictBadge"), "조건 확인 필요")
        eq("아이콘얼음 자가관리 → 안내 문장", txt(page, "#verdictLine"), "선택한 조건의 렌탈 요금이 없어요")
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 4 — ?all=1 (미확인 10종 포함) & ?all=1&test=1
        # ─────────────────────────────────────────────────────
        print("■ Phase 4 — ?all=1 / ?test=1 / ?admin=1 모드")
        ctx, page = open_page("/index.html?all=1")
        eq("?all=1 → 모델 20종 노출", page.locator("#modelSelect option").count(), 20)
        ok("?all=1 → 미확인 모델 옵션에 '가격 확인 전' 표기", "가격 확인 전" in txt(page, "#modelSelect"))
        eq("?all=1 → 미검증 배너 여전히 숨김", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"), True)
        eq("?all=1 → 테스트 입력 여전히 숨김", page.eval_on_selector("#testInputDetails", "e => e.hidden"), True)
        page.select_option("#modelSelect", "lg-wd507aw")
        eq("미확인 모델 선택 → 배지 '가격 확인 전'", txt(page, "#verdictBadge"), "가격 확인 전")
        eq("미확인 모델 선택 → 모델 검증 배지", txt(page, "#modelVerified"), "가격 확인 전")
        ok("미확인 모델 → 방문자용 안내 문구", "공식몰 확인이 끝난 다른 모델을 선택해 주세요" in txt(page, "#verdictDiff"), txt(page, "#verdictDiff"))
        ok("미확인 모델 → CTA 둘 다 '준비 중'", page.locator("#ctaStack .cta.is-pending").count() == 2)
        ok("미확인 모델 → 출처 카드 안내", "공식몰 가격·출처가 아직 확인되지 않았습니다" in txt(page, "#sourceCurrent"), txt(page, "#sourceCurrent"))
        ok("?all=1 URL 파라미터 유지", "all=1" in page.url and "model=lg-wd507aw" in page.url, page.url)

        cta_pending = page.locator("#ctaStack .cta.is-pending").first
        cta_pending.click()
        page.wait_for_selector("#toast:not([hidden])")
        ok("준비 중 CTA 클릭 → 자연스러운 안내 토스트", "제휴 연결을 준비 중" in txt(page, "#toast") and "링크가 아직 입력되지" not in txt(page, "#toast"), txt(page, "#toast"))
        ok("390px 가로 넘침 없음(?all=1)", no_horizontal_overflow(page))
        ctx.close()

        ctx, page = open_page("/index.html?all=1&test=1")
        eq("?all=1&test=1 → 테스트 입력 표시", page.eval_on_selector("#testInputDetails", "e => e.hidden"), False)
        eq("?all=1&test=1 → 개발 메타 표시", page.eval_on_selector("#footerMeta", "e => e.hidden"), False)
        page.select_option("#modelSelect", "lg-wd507aw")
        ok("?all=1&test=1 미확인 모델 → 미검증 배너 표시", not page.eval_on_selector("#unverifiedBanner", "e => e.hidden"))
        ok("미검증 배너 문구", "아직 공식몰에서 확인한 가격이 입력되지 않아" in txt(page, "#unverifiedText"), txt(page, "#unverifiedText"))
        page.click("#openTestInput")
        ok("'테스트 가격 입력해 보기' → details 열림", page.eval_on_selector("#testInputDetails", "e => e.open"))
        ok("URL에 all=1·test=1 유지", "all=1" in page.url and "test=1" in page.url, page.url)
        ctx.close()

        ctx, page = open_page("/index.html?admin=1")
        ok("?admin=1 → 테스트 입력 표시", not page.eval_on_selector("#testInputDetails", "e => e.hidden"))
        eq("?admin=1 → 관리자 칩 표시", page.eval_on_selector("#adminChip", "e => e.hidden"), False)
        ok("?admin=1 URL 유지", "admin=1" in page.url, page.url)
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 5 — ?test=1 테스트 입력 계산 (임시 가격 · 샘플)
        # ─────────────────────────────────────────────────────
        print("■ Phase 5 — 테스트 입력 & 상호작용 (?test=1)")
        ctx, page = open_page("/index.html?test=1")
        ok("테스트 입력 표시", not page.eval_on_selector("#testInputDetails", "e => e.hidden"))
        eq("검증완료 모델·입력 전에는 미검증 배너 숨김", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"), True)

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
        ok("테스트 입력 중 → 미검증 배너 표시", not page.eval_on_selector("#unverifiedBanner", "e => e.hidden"))
        ok("손익분기 3년 3개월 (39개월)", "3년 3개월 (39개월)" in txt(page, "#beValue"), txt(page, "#beValue"))
        ok("CTA 1순위 = 일시불(공식몰 구매가 확인)", "cta-primary is-lump" in attr(page, "#ctaStack .cta:first-child", "class") and "공식몰에서 구매가 확인" in txt(page, "#ctaStack .cta:first-child"))
        ok("CTA 2순위 = 렌탈(준비 중)", "is-pending" in attr(page, "#ctaStack .cta:nth-child(2)", "class") and "준비 중" in txt(page, "#ctaStack .cta:nth-child(2)"))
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

        # 5-a. 제휴카드 30만 실적 선택 → 렌탈 유리
        click_seg(page, "cardTierSeg", "300k")
        eq("30만: 배지 = 렌탈 유리", txt(page, "#verdictBadge"), "렌탈 유리")
        eq("30만: 판정 문장", txt(page, "#verdictLine"), "렌탈이 290,000원 저렴해요")
        ok("30만: 판정 카드 is-rental", "is-rental" in attr(page, "#verdictCard", "class"))
        ok("30만: CTA 1순위 = 렌탈(공식몰 조건 확인)", "cta-primary is-rental" in attr(page, "#ctaStack .cta:first-child", "class") and "공식몰에서 렌탈 조건 확인" in txt(page, "#ctaStack .cta:first-child"))
        ok("30만: CTA 2순위 = 일시불(준비 중)", "is-pending" in attr(page, "#ctaStack .cta:nth-child(2)", "class"))
        ok("30만: 활성 행 = 30만 실적", "30만 실적" in rows.nth(1).inner_text() and "is-active" in (rows.nth(1).get_attribute("class") or ""))
        ok("30만: 매트릭스 안내 800,000원 증가", "800,000원 늘어납니다" in txt(page, "#cardMatrixNote"), txt(page, "#cardMatrixNote"))
        ok("30만: 경고 전월 실적 미달", "전월 실적 미달 시 할인 제외" in txt(page, "#warnList"))
        ok("30만: 상세표 카드 할인 15,000원 × 60개월", "15,000원 × 60개월" in txt(page, "#detailTable"))
        ok("30만: 상세표 연회비 20,000원 × 5년", "20,000원 × 5년" in txt(page, "#detailTable"))
        ok("30만: 막대에 카드 미사용 참고 2,100,000원", "2,100,000원" in txt(page, "#bars"))
        ok("30만: 손익분기 107개월 (8년 11개월)", "8년 11개월 (107개월)" in txt(page, "#beValue"), txt(page, "#beValue"))

        # 5-b. '전월 실적 미달 → 할인 0원 재계산' 스위치 ON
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

        # 5-c. 현금 사은품 슬라이더 10만 원
        set_range(page, "#cashGift", 100000)
        eq("사은품 표시 10만 원", txt(page, "#cashGiftOut"), "10만 원")
        # 렌탈 1,300,000 − 100,000 = 1,200,000 → 390,000원 저렴
        eq("사은품 10만: 판정 문장", txt(page, "#verdictLine"), "렌탈이 390,000원 저렴해요")
        ok("사은품 10만: 판정 조건 표기", "사은품 10만 원" in txt(page, "#verdictDiff"), txt(page, "#verdictDiff"))
        ok("사은품 10만: 막대 부가설명", "사은품 100,000원" in txt(page, "#bars"))
        ok("사은품 10만: 경고 사은품 반영", "현금 사은품 100,000원 반영" in txt(page, "#warnList"))

        # 5-d. 생수 월 지출 토글 (프리셋 3~4인 4만)
        ok("생수 참고선 기본 숨김", page.eval_on_selector("#waterLine", "e => e.hidden"))
        click_seg(page, "waterSeg", "family")
        ok("생수 4만: 참고선 표시", not page.eval_on_selector("#waterLine", "e => e.hidden"))
        wt = txt(page, "#waterLine")
        ok("생수 4만: 60개월 2,400,000원", "2,400,000원" in wt, wt)
        ok("생수 4만: 일시불 810,000원 절약", "일시불: 810,000원 절약" in wt, wt)
        ok("생수 4만: 렌탈 1,200,000원 절약", "렌탈: 1,200,000원 절약" in wt, wt)
        ok("생수 4만: 막대 추가", page.locator("#bars .bar-water").count() == 1)
        ok("생수 4만: URL 쿼리 반영", "waterPreset=family" in page.url and "test=1" in page.url, page.url)

        # 5-e. 생수 직접 입력
        click_seg(page, "waterSeg", "custom")
        ok("생수 직접 입력창 표시", not page.eval_on_selector("#waterDirectWrap", "e => e.hidden"))
        page.fill("#waterDirect", "27500")
        wt = txt(page, "#waterLine")
        ok("생수 직접 27,500원: 60개월 1,650,000원", "1,650,000원" in wt, wt)
        ok("생수 직접: URL water=27500", "water=27500" in page.url, page.url)
        click_seg(page, "waterSeg", "family")  # 스크린샷용으로 4만 원 프리셋 복귀

        # 5-f. 준비 중 CTA 클릭 → 토스트 / 가로 넘침
        ok("390px 가로 넘침 없음(샘플 상태)", no_horizontal_overflow(page))
        ok("카드 내부 가로 넘침 없음(샘플 상태)", no_card_overflow(page))
        page.screenshot(path=str(PREVIEW_DIR / "webapp_mobile_390_sample.png"), full_page=True)
        pending = page.locator("#ctaStack .cta.is-pending").first
        if pending.count():
            pending.click()
            page.wait_for_selector("#toast:not([hidden])")
            ok("준비 중 CTA 토스트", "제휴 연결을 준비 중" in txt(page, "#toast"), txt(page, "#toast"))

        # 5-g. 약정기간 3년으로 변경 → 해당 조건 월 렌탈료 테스트값 초기화 → 공식 3년 방문 렌탈료(41,900원) 적용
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
        ctx.close()

        # 5-h. 모델 변경 시 테스트 입력 초기화 (새 페이지 · ?test=1)
        ctx, page = open_page("/index.html?test=1")
        page.click("#testInputDetails summary")
        page.fill("#tLump", "890000")
        page.fill("#tFee", "35000")
        eq("테스트 입력 반영", txt(page, "#verdictLine"), "일시불이 1,210,000원 저렴해요")
        page.click("#quickChips .chip[data-model-id='cuckoo-cp-abs100g']")
        eq("모델 변경 시 테스트 입력 초기화", page.eval_on_selector("#tLump", "e => e.value"), "")
        eq("쿠쿠 모델명", txt(page, "#modelName"), "인스퓨어 스팀 100 끓인물 (CP-ABS100G)")
        eq("테스트 입력 초기화 후 = 공식 데이터로 계산(일시불 유리)", txt(page, "#verdictBadge"), "일시불 유리")
        eq("쿠쿠 공식 데이터 판정 문장", txt(page, "#verdictLine"), "일시불이 504,000원 저렴해요")
        eq("쿠쿠 모델 검증 배지", txt(page, "#modelVerified"), "공식몰 확인")
        eq("초기화 후 미검증 배너 숨김", page.eval_on_selector("#unverifiedBanner", "e => e.hidden"), True)
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 6 — URL 쿼리 파라미터 딥링크
        # ─────────────────────────────────────────────────────
        print("■ Phase 6 — URL 딥링크")
        ctx, page = open_page("/index.html?model=cuckoo-cp-ahs100h&years=6&manage=self&card=700k&gift=20000&waterPreset=small")
        eq("딥링크: 모델", page.eval_on_selector("#modelSelect", "e => e.value"), "cuckoo-cp-ahs100h")
        eq("딥링크: 모델명", txt(page, "#modelName"), "인스퓨어 제로 100 슬림 얼음 (CP-AHS100H)")
        eq("딥링크: 6년", attr(page, "#yearsSeg button[data-value='6']", "aria-pressed"), "true")
        eq("딥링크: 자가관리", attr(page, "#manageSeg button[data-value='self']", "aria-pressed"), "true")
        eq("딥링크: 70만", attr(page, "#cardTierSeg button[data-value='700k']", "aria-pressed"), "true")
        eq("딥링크: 사은품 20,000원", page.eval_on_selector("#cashGift", "e => e.value"), "20000")
        eq("딥링크: 사은품 표시 2만 원", txt(page, "#cashGiftOut"), "2만 원")
        eq("딥링크: 생수 1~2인 프리셋", attr(page, "#waterSeg button[data-value='small']", "aria-pressed"), "true")
        ok("딥링크: 생수 72개월 1,440,000원 (20,000×72)", "1,440,000원" in txt(page, "#waterLine"), txt(page, "#waterLine"))
        ok("딥링크: 390px 가로 넘침 없음", no_horizontal_overflow(page))
        ctx.close()

        # 미확인 모델 딥링크(일반 모드) → 기본 확인 모델로 폴백
        ctx, page = open_page("/index.html?model=lg-wd507aw")
        eq("미확인 모델 딥링크(일반) → 확인 모델로 폴백", page.eval_on_selector("#modelSelect", "e => e.value"), "coway-chp-7211n")
        ok("폴백 후 URL에도 확인 모델 반영", "model=coway-chp-7211n" in page.url, page.url)
        ctx.close()

        # ─────────────────────────────────────────────────────
        # Phase 7 — 좁은 화면(320px) 가로 넘침 확인
        # ─────────────────────────────────────────────────────
        print("■ Phase 7 — 320px 좁은 화면")
        ctx, page = open_page("/index.html", width=320, height=700)
        ok("320px 가로 넘침 없음", no_horizontal_overflow(page))
        ok("320px 카드 내부 넘침 없음", no_card_overflow(page))
        eq("320px 기본 판정", txt(page, "#verdictBadge"), "일시불 유리")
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
