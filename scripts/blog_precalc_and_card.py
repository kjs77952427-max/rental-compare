#!/usr/bin/env python3
"""블로그 자동화용 선계산 + 비교표 PNG + post_payload.json 생성기.

하는 일
  1) rental_models.json 에서 모델 1개를 읽어 `calc_comparison()` 으로 선계산
     (calc.js 의 calcComparison() 과 100% 동일한 공식 · 정수 연산)
  2) Pillow + NotoSansCJKkr-Regular.ttf 로 비교표 요약 PNG 1장 생성
  3) 4가지 글 템플릿(A/B/C/D) 중 1개로 `post_payload.json` 생성
     - 최상단 표시·광고법(경제적 이해관계) 고정 문구
     - 모델 unique_tip 주입
     - 웹앱 링크는 글 전체에 정확히 1개

사용 예
  python3 scripts/blog_precalc_and_card.py --model coway-chp-7211n --template A
  python3 scripts/blog_precalc_and_card.py --index 5 --template B --years 5 --manage visit \
      --card-tier 300k --cash-gift 100000 --water-monthly 40000 \
      --app-url https://kjs77952427-max.github.io/rental-compare --out-dir output/test
  python3 scripts/blog_precalc_and_card.py --list-models

템플릿
  A 일시불 비교형      : 일시불 vs 렌탈 실총액 + 약정기간(3/5/6년)별 비교
  B 제휴카드 검증형    : 카드 실적 0 / 30만 / 70만 · 연회비 · 실적 미달 시 재계산
  C 자가 vs 방문형     : 자가관리 / 방문관리 월 렌탈료·약정 총 차이
  D 생수 손익분기형    : 생수 월 지출 vs 일시불·렌탈 총액 · 회수 기간
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageDraw, ImageFont

# ──────────────────────────────────────────────────────────────
# 경로 · 상수
# ──────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODELS = PROJECT_ROOT / "rental_models.json"
DEFAULT_OUT_ROOT = PROJECT_ROOT / "output"
FONT_PATH = Path("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf")
# 폰트 자동 탐색 순서 (앞의 파일이 없으면 다음 후보 사용 · RENTAL_CARD_FONT 환경변수 우선)
FONT_CANDIDATES = [
    os.environ.get("RENTAL_CARD_FONT"),
    str(FONT_PATH),
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]

DEFAULT_APP_URL = "https://kjs77952427-max.github.io/rental-compare"

YEARS = (3, 5, 6)
MANAGE_TYPES = ("self", "visit")
CARD_TIERS = ("0", "300k", "700k")

CARD_TIER_LABEL = {
    "0": "미사용·실적미달(0원)",
    "300k": "전월 30만 원",
    "700k": "전월 70만 원",
}
CARD_TIER_SHORT = {
    "0": "카드 미사용/실적미달",
    "300k": "카드 30만 실적",
    "700k": "카드 70만 실적",
}
MANAGE_LABEL = {"self": "자가관리", "visit": "방문관리"}
TEMPLATE_NAMES = {
    "A": "일시불 비교형",
    "B": "제휴카드 검증형",
    "C": "자가 vs 방문형",
    "D": "생수 손익분기형",
}
TEMPLATES = ("A", "B", "C", "D")

CASH_GIFT_MAX = 500000
DEFAULT_WATER_FOR_D = 40000  # 3~4인 가구 월 생수 지출 가정(템플릿 D에서만 사용)

# 최상단 고정 표시·광고 고지 문구
DISCLOSURE_TOP = (
    "※ 표시·광고 고지(경제적 이해관계): 이 글은 「표시·광고의 공정화에 관한 법률」상 "
    "경제적 이해관계가 있는 제휴(CPA·쿠팡 파트너스) 링크를 포함하고 있으며, "
    "구매·상담 시 일정 수수료를 받을 수 있습니다. 가격·혜택은 게시 시점 기준이며 "
    "실제 조건은 공식몰·상담에서 확인하세요."
)

DISCLAIMER_BASE = (
    "※ 이 글의 금액은 공개된 조건을 바탕으로 자동 계산한 참고용 금액이며, "
    "실제 계약 조건·프로모션·설치 환경·부가세에 따라 달라질 수 있습니다. "
    "구매·계약 결정은 공식몰과 계약서에서 최종 확인하세요."
)
DISCLAIMER_UNVERIFIED_SUFFIX = " (이 글은 공식몰 가격 검증 전 샘플 데이터로 계산되었습니다.)"


# ──────────────────────────────────────────────────────────────
# 계산 (calc.js 와 100% 동일)
# ──────────────────────────────────────────────────────────────
def _nn_int(value) -> int:
    """음수가 아닌 정수로 안전 변환 (JS toNonNegInt 와 동일)."""
    if isinstance(value, bool):
        value = int(value)
    try:
        n = float(value)
    except (TypeError, ValueError):
        return 0
    if n != n or n in (float("inf"), float("-inf")):
        return 0
    if n <= 0:
        return 0
    return int(math.floor(n))


def normalize_options(years=5, manage_type="visit", card_tier="0", cash_gift=0, water_monthly=0) -> dict:
    try:
        y = int(years)
    except (TypeError, ValueError):
        y = 5
    if y not in YEARS:
        y = 5
    manage = manage_type if manage_type in MANAGE_TYPES else "visit"
    tier = str(card_tier if card_tier is not None else "0")
    if tier not in CARD_TIERS:
        tier = "0"
    gift = min(CASH_GIFT_MAX, _nn_int(cash_gift))
    water = _nn_int(water_monthly)
    return {
        "years": y,
        "manage_type": manage,
        "card_tier": tier,
        "cash_gift": gift,
        "water_monthly": water,
    }


def calc_comparison(model, years=5, manage_type="visit", card_tier="0", cash_gift=0, water_monthly=0) -> dict:
    """calc.js 의 calcComparison() 과 100% 동일한 공식.

    · 일시불 총액    = 일시불가 + (연간 필터유지비 × 약정년수)
    · 렌탈 기본 총액 = max(0, 월 렌탈료 × 개월수 − 현금 사은품)
    · 렌탈 카드 총액 = max(0, max(0, 월 렌탈료 − 카드 월할인) × 개월수
                            + (연회비 × 약정년수, tier≠'0' 일 때만) − 현금 사은품)
    · 손익분기(개월) = ceil((일시불가 − 사은품) × 12 / (월 렌탈 순부담×12 − 연간 필터비))
                       분모 ≤ 0 이면 None (무한대 = 렌탈이 계속 유리)
    · 승자           = 렌탈 카드 총액 < 일시불 총액 → 'rental', 아니면 'lump_sum'
    """
    m = model or {}
    o = normalize_options(years, manage_type, card_tier, cash_gift, water_monthly)
    yrs = o["years"]
    months = yrs * 12
    manage = o["manage_type"]
    tier = o["card_tier"]
    gift = o["cash_gift"]
    water = o["water_monthly"]

    lump = _nn_int(m.get("lump_sum_price"))
    annual_filter = _nn_int(m.get("annual_filter_cost"))
    rental = m.get("rental") or {}
    row = rental.get(f"{yrs}y") or {}
    monthly_fee = _nn_int(row.get(manage))

    total_lump = lump + annual_filter * yrs
    total_rental_base = max(0, monthly_fee * months - gift)

    cards = m.get("affiliate_cards") if isinstance(m.get("affiliate_cards"), list) else []
    card = cards[0] if cards else {}
    monthly_discount = _nn_int(card.get(f"discount_{tier}"))
    annual_fee = _nn_int(card.get("annual_fee"))
    annual_fee_total = 0 if tier == "0" else annual_fee * yrs
    net_monthly = max(0, monthly_fee - monthly_discount)
    total_rental_card = max(0, net_monthly * months + annual_fee_total - gift)

    # 손익분기 — JS 와 같이 정수 나눗셈 올림
    den = net_monthly * 12 - annual_filter
    break_even = None
    if den > 0:
        num = (lump - gift) * 12
        break_even = 0 if num <= 0 else (num + den - 1) // den

    winner = "rental" if total_rental_card < total_lump else "lump_sum"
    diff = abs(total_lump - total_rental_card)

    water_total = water * months
    lump_saving = water_total - total_lump
    rental_saving = water_total - total_rental_card

    return {
        "years": yrs,
        "months": months,
        "manage_type": manage,
        "card_tier": tier,
        "cash_gift": gift,
        "water_monthly": water,

        "lump_sum_price": lump,
        "annual_filter_cost": annual_filter,
        "monthly_fee": monthly_fee,

        "monthly_discount": monthly_discount,
        "annual_fee": annual_fee,
        "annual_fee_total": annual_fee_total,
        "net_monthly_rental": net_monthly,
        "card_discount_applied_total": (monthly_fee - net_monthly) * months,

        "total_lump_sum": total_lump,
        "total_rental_base": total_rental_base,
        "total_rental_with_card": total_rental_card,

        "break_even_months": break_even,
        "winner": winner,
        "diff": diff,

        "water_total": water_total,
        "lump_sum_saving_vs_water": lump_saving,
        "rental_saving_vs_water": rental_saving,

        "has_price_data": lump > 0 or monthly_fee > 0,
    }


def calc_years_matrix(model, opts: dict) -> list:
    out = []
    for y in YEARS:
        r = calc_comparison(model, years=y, manage_type=opts["manage_type"], card_tier=opts["card_tier"],
                            cash_gift=opts["cash_gift"], water_monthly=opts["water_monthly"])
        r["tierKey"] = str(y) + "y"
        out.append(r)
    return out


def calc_card_matrix(model, opts: dict) -> list:
    out = []
    for t in CARD_TIERS:
        r = calc_comparison(model, years=opts["years"], manage_type=opts["manage_type"], card_tier=t,
                            cash_gift=opts["cash_gift"], water_monthly=opts["water_monthly"])
        r["tierKey"] = t
        out.append(r)
    return out


def calc_manage_matrix(model, opts: dict) -> list:
    """자가/방문 비교 — 카드 할인·사은품 영향은 동일하므로 카드 미사용(tier 0)·사은품 미반영으로 순수 차이만."""
    out = []
    for y in YEARS:
        row = {"years": y, "months": y * 12}
        for mt in MANAGE_TYPES:
            r = calc_comparison(model, years=y, manage_type=mt, card_tier="0", cash_gift=0, water_monthly=0)
            row[mt] = r
            row[f"monthly_{mt}"] = r["monthly_fee"]
        row["monthly_diff"] = row["monthly_visit"] - row["monthly_self"]
        row["total_diff"] = row["monthly_diff"] * row["months"]
        out.append(row)
    return out


# ──────────────────────────────────────────────────────────────
# 포맷 헬퍼
# ──────────────────────────────────────────────────────────────
def won(n) -> str:
    try:
        v = int(round(float(n)))
    except (TypeError, ValueError):
        v = 0
    return f"{v:,}원"


def won_short(n) -> str:
    v = int(round(float(n or 0)))
    if v >= 10000 and v % 10000 == 0:
        return f"{v // 10000:,}만 원"
    return f"{v:,}원"


def months_text(months) -> str:
    if months is None:
        return "없음"
    m = max(0, int(months))
    y, r = divmod(m, 12)
    if y == 0:
        return f"{r}개월"
    if r == 0:
        return f"{y}년 ({m}개월)"
    return f"{y}년 {r}개월 ({m}개월)"


def rental_delta_sentence(delta: int) -> str:
    """delta = 렌탈 총액 − 일시불 총액. 양수면 일시불이 저렴."""
    if delta > 0:
        return f"일시불이 {won(delta)} 저렴"
    if delta < 0:
        return f"렌탈이 {won(-delta)} 저렴"
    return "두 방법의 총액이 같음"


def saving_vs_water_text(saving: int) -> str:
    if saving >= 0:
        return f"{won(saving)} 절약"
    return f"오히려 {won(-saving)} 더 비쌈"


def condition_text(res: dict) -> str:
    if res["card_tier"] != "0":
        card = CARD_TIER_SHORT[res["card_tier"]]
    else:
        card = "카드 미사용"
    parts = [f"{res['years']}년 약정", MANAGE_LABEL[res["manage_type"]], card]
    if res["cash_gift"] > 0:
        parts.append(f"현금 사은품 {won(res['cash_gift'])}")
    if res["water_monthly"] > 0:
        parts.append(f"생수 월 {won(res['water_monthly'])}")
    return " · ".join(parts)


def break_even_short(res: dict) -> str:
    if not res["has_price_data"]:
        return "— (가격 입력 전)"
    be = res["break_even_months"]
    if be is None:
        return "손익분기 없음 (렌탈이 계속 유리)"
    if be == 0:
        return "0개월 (처음부터 일시불 유리)"
    return f"약 {months_text(be)} 후"


def build_webapp_url(app_url: str, model_id: str, opts: dict) -> str:
    base = app_url.strip().split("?")[0].rstrip("/")
    params = {
        "model": model_id,
        "years": str(opts["years"]),
        "manage": opts["manage_type"],
        "card": opts["card_tier"],
    }
    if opts["cash_gift"] > 0:
        params["gift"] = str(opts["cash_gift"])
    if opts["water_monthly"] > 0:
        params["water"] = str(opts["water_monthly"])
    return base + "?" + urlencode(params)


# ──────────────────────────────────────────────────────────────
# 글 템플릿 (A/B/C/D) — 섹션 형식은 blog-autopost post.json 과 호환
# ──────────────────────────────────────────────────────────────
def _cond_label(res: dict) -> str:
    card = CARD_TIER_SHORT[res["card_tier"]] if res["card_tier"] != "0" else "카드 미사용"
    return f"{res['years']}년 약정 · {MANAGE_LABEL[res['manage_type']]} · {card}"


def template_A(ctx: dict) -> dict:
    m, res, opts = ctx["model"], ctx["res"], ctx["opts"]
    brand, name, typ = m["brand"], m["model_name"], m.get("type", "")
    years, months = res["years"], res["months"]
    delta = res["total_rental_with_card"] - res["total_lump_sum"]
    be_txt = break_even_short(res)
    card_desc = CARD_TIER_SHORT[res["card_tier"]] if res["card_tier"] != "0" else "카드 미사용"

    title = f"{brand} {name} 일시불 vs {years}년 렌탈 실총액 비교 | 필터비·사은품 포함"

    intro = (
        f"{brand} {name}, {typ} 모델을 일시불로 살지, {years}년 렌탈로 갈지 고민하는 분이 많습니다. "
        "렌탈은 월 납입액만 보면 부담이 작아 보이지만, 약정기간 동안 내는 렌탈료에 제휴카드 연회비와 "
        "필터·방문관리 비용, 현금 사은품까지 더하면 결론이 달라집니다. "
        f"이 글에서는 {condition_text(res)} 조건으로 일시불 총액과 렌탈 총액을 나란히 계산했습니다."
    )

    if res["card_tier"] != "0":
        rental_calc = (
            f"(월 {won(res['monthly_fee'])} − 카드 할인 {won(res['monthly_discount'])}) × {months}개월"
            f" + 연회비 {won(res['annual_fee_total'])}"
            + (f" − 사은품 {won(res['cash_gift'])}" if res["cash_gift"] > 0 else "")
        )
    else:
        rental_calc = (
            f"월 렌탈료 {won(res['monthly_fee'])} × {months}개월"
            + (f" − 사은품 {won(res['cash_gift'])}" if res["cash_gift"] > 0 else "")
        )

    summary_table = {
        "type": "table",
        "headers": ["구분", "계산 내역", "금액"],
        "rows": [
            ["일시불 총액",
             f"일시불가 {won(res['lump_sum_price'])} + 필터 유지비 {won(res['annual_filter_cost'])}×{years}년",
             won(res["total_lump_sum"])],
            ["렌탈 총액", rental_calc, won(res["total_rental_with_card"])],
            ["차액", "렌탈 총액 − 일시불 총액", f"{won(abs(delta))} · {rental_delta_sentence(delta)}"],
            ["손익분기점", "일시불 초기 지출을 렌탈 순부담 차액으로 따라잡는 시점", be_txt],
        ],
    }

    if delta > 0:
        verdict_para = (
            f"결론부터 말하면, {_cond_label(res)} 조건에서는 일시불이 유리합니다. "
            f"일시불 총액은 {won(res['total_lump_sum'])}, 렌탈 총액은 {won(res['total_rental_with_card'])}으로 "
            f"일시불이 {won(delta)} 더 저렴합니다."
        )
    elif delta < 0:
        verdict_para = (
            f"결론부터 말하면, {_cond_label(res)} 조건에서는 렌탈이 유리합니다. "
            f"렌탈 총액은 {won(res['total_rental_with_card'])}, 일시불 총액은 {won(res['total_lump_sum'])}으로 "
            f"렌탈이 {won(-delta)} 더 저렴합니다."
        )
    else:
        verdict_para = (
            f"{_cond_label(res)} 조건에서는 일시불과 렌탈 총액이 모두 {won(res['total_lump_sum'])}으로 같습니다."
        )

    rows_years = []
    for r in ctx["years_matrix"]:
        d = r["total_rental_with_card"] - r["total_lump_sum"]
        rows_years.append([
            f"{r['years']}년",
            f"{won(r['monthly_fee'])}/월",
            won(r["total_rental_with_card"]),
            won(r["total_lump_sum"]),
            rental_delta_sentence(d),
        ])
    years_table = {
        "type": "table",
        "headers": ["약정", "월 렌탈료", "렌탈 총액", "일시불 총액", "차이"],
        "rows": rows_years,
    }

    guide = {
        "type": "checkpoint",
        "title": "선택 가이드",
        "items": [
            "렌탈이 유리한 경우: 초기 목돈 부담이 적고 방문관리·AS를 받으며 쓰고 싶을 때. 단, 약정기간 중 해지하면 위약금이 생깁니다.",
            "일시불이 유리한 경우: 장기간 같은 모델을 쓸 계획이거나 카드 실적을 채우기 어려울 때. 필터 교체와 고장 대응은 직접 해야 합니다.",
            f"이 모델의 특징: {m.get('unique_tip') or '공식몰 스펙에서 설치 조건과 필터 교체 주기를 확인하세요.'}",
        ],
    }

    checklist = {
        "type": "checkpoint",
        "title": "계약 전 체크리스트",
        "items": [
            "제휴카드 전월 실적을 매달 채울 수 있는지 (못 채우면 할인 0원으로 다시 계산)",
            "카드 연회비와 할인 한도 — 할인 총액보다 연회비가 크면 카드가 오히려 손해",
            "현금 사은품 지급 조건과 중도해지 시 반환 조건",
            "필터 교체 주기·비용과 자가관리 가능 여부",
            "약정기간 중 이사·해지 계획과 위약금 조항",
        ],
    }

    sections = [
        {"type": "paragraph", "text": intro},
        {"type": "image", "file": ctx["png_name"], "alt": f"{brand} {name} 일시불 vs 렌탈 총액 비교표"},
        {"type": "heading", "text": f"{years}년 실총액 한눈에 보기"},
        summary_table,
        {"type": "paragraph", "text": verdict_para},
        {"type": "heading", "text": "약정기간을 3년·5년·6년으로 바꾸면?"},
        {"type": "paragraph",
         "text": f"같은 {card_desc}·{MANAGE_LABEL[res['manage_type']]}·현금 사은품 {won(res['cash_gift'])} 조건에서 "
                 "약정기간만 바꿔 계산한 표입니다. 일시불 총액은 약정기간에 맞춰 필터 유지비를 더한 값입니다."},
        years_table,
        {"type": "heading", "text": "어떤 경우 렌탈, 어떤 경우 일시불?"},
        {"type": "paragraph",
         "text": "총액만 보면 답이 갈리지만, 실제 선택은 생활 방식에 따라 달라집니다. "
                 "초기 목돈을 아끼고 방문 점검을 원하면 렌탈, 같은 모델을 오래 쓸 계획이면 일시불이 편합니다."},
        guide,
        checklist,
    ]
    return {"title": title, "sections": sections}


def template_B(ctx: dict) -> dict:
    m, res, opts = ctx["model"], ctx["res"], ctx["opts"]
    brand, name, typ = m["brand"], m["model_name"], m.get("type", "")
    years, months = res["years"], res["months"]
    matrix = ctx["card_matrix"]
    t0, t30, t70 = matrix[0], matrix[1], matrix[2]
    chosen = next((r for r in matrix if r["tierKey"] == res["card_tier"]), t0)
    chosen_label = CARD_TIER_SHORT[res["card_tier"]]

    title = f"{brand} {name} 제휴카드 실적별 실총액 | 30만·70만·실적 미달 비교"

    intro = (
        "제휴카드 할인은 월 렌탈료를 크게 낮춰 보이지만, 조건이 세 가지 있습니다. "
        "전월 실적을 채워야 할인이 들어가고, 카드 연회비가 따로 나가며, 실적을 못 채우면 할인이 0원으로 돌아갑니다. "
        f"{brand} {name}, {typ} 모델을 {years}년 약정·{MANAGE_LABEL[res['manage_type']]} 기준으로 두고 "
        "카드 실적 0원(미사용·실적 미달) / 30만 원 / 70만 원을 전부 계산해 비교했습니다."
    )

    rows = []
    for r in matrix:
        d = r["total_rental_with_card"] - r["total_lump_sum"]
        rows.append([
            CARD_TIER_LABEL[r["tierKey"]],
            won(r["monthly_discount"]) + "/월",
            "0원 (카드 미사용)" if r["tierKey"] == "0" else won(r["annual_fee_total"]),
            won(r["total_rental_with_card"]),
            rental_delta_sentence(d),
        ])
    matrix_table = {
        "type": "table",
        "headers": ["전월 실적", "월 할인액", "연회비 합계", "렌탈 총액", "일시불 총액 대비"],
        "rows": rows,
    }

    benefit_items = []
    for r in matrix[1:]:
        discount_total = r["monthly_discount"] * months
        net = discount_total - r["annual_fee_total"]
        verdict = f"순혜택 {won(net)}" if net >= 0 else f"연회비가 더 커서 {won(-net)} 손해"
        benefit_items.append(
            f"{CARD_TIER_LABEL[r['tierKey']]}: 월 할인 {won(r['monthly_discount'])} × {months}개월 = {won(discount_total)} − "
            f"연회비 {won(r['annual_fee'])} × {years}년 = {won(r['annual_fee_total'])} → {verdict}"
        )
    benefit_items += [
        "할인 제외 항목(세금·상품권·보험료·무이자할부 등)은 카드사 약관에서 확인하세요.",
        "전월 실적 기준은 카드사·월별로 달라질 수 있어 결제 전 이번 달 실적을 꼭 확인하세요.",
    ]

    missed_delta_chosen = chosen["total_rental_with_card"] - t0["total_rental_with_card"]
    if res["card_tier"] == "0":
        chosen_para = (
            f"현재 계산은 카드 미사용·실적 미달(0원) 기준입니다. 렌탈 총액은 {won(t0['total_rental_with_card'])}이고, "
            f"30만 실적을 채우면 {won(t30['total_rental_with_card'])}, 70만 실적이면 {won(t70['total_rental_with_card'])}입니다. "
            "할인액이 연회비보다 큰지 위 표에서 꼭 확인하세요."
        )
    elif missed_delta_chosen < 0:
        chosen_para = (
            f"{chosen_label} 기준 렌탈 총액은 {won(chosen['total_rental_with_card'])}입니다. "
            f"전월 실적을 못 채우면 할인이 0원으로 돌아가 총액이 {won(t0['total_rental_with_card'])}으로 "
            f"{won(-missed_delta_chosen)} 늘어납니다. 실적을 매달 채울 자신이 없다면 카드 미사용 총액을 기준으로 판단하세요."
        )
    elif missed_delta_chosen > 0:
        chosen_para = (
            f"{chosen_label} 기준 렌탈 총액은 {won(chosen['total_rental_with_card'])}으로, "
            f"실적 미달(0원) 기준 {won(t0['total_rental_with_card'])}보다 오히려 {won(missed_delta_chosen)} 더 비쌉니다. "
            "할인 혜택이 연회비를 넘지 못하는 조건이니 카드 미사용 기준으로 판단하세요."
        )
    else:
        chosen_para = (
            f"{chosen_label} 기준 렌탈 총액은 {won(chosen['total_rental_with_card'])}으로 "
            f"실적 미달(0원) 기준과 같습니다."
        )

    ref_para = (
        f"비교 기준이 되는 일시불 총액은 일시불가 {won(res['lump_sum_price'])} + 필터 유지비 "
        f"{won(res['annual_filter_cost'])} × {years}년 = {won(res['total_lump_sum'])}입니다. "
        f"렌탈 총액에는 현금 사은품 {won(res['cash_gift'])}이 반영되어 있습니다."
    )

    sections = [
        {"type": "paragraph", "text": intro},
        {"type": "image", "file": ctx["png_name"], "alt": f"{brand} {name} 제휴카드 실적별 렌탈 총액 비교표"},
        {"type": "heading", "text": "일시불 총액 기준 먼저 잡기"},
        {"type": "paragraph", "text": ref_para},
        {"type": "heading", "text": "제휴카드 실적별 즉시 비교"},
        matrix_table,
        {"type": "paragraph", "text": chosen_para},
        {"type": "heading", "text": "카드 혜택의 진짜 수익 = 할인 총액 − 연회비"},
        {"type": "checkpoint", "title": "실적별 순혜택 계산", "items": benefit_items},
        {"type": "heading", "text": "실적 미달 리스크 체크"},
        {"type": "checkpoint", "title": "카드 할인 받기 전 확인", "items": [
            f"실적 미달 시 총액: {won(t0['total_rental_with_card'])} (할인 0원 · 연회비 미적용)",
            f"30만 실적 총액: {won(t30['total_rental_with_card'])} / 70만 실적 총액: {won(t70['total_rental_with_card'])}",
            f"이 모델의 특징: {m.get('unique_tip') or '공식몰 스펙에서 설치 조건과 필터 교체 주기를 확인하세요.'}",
        ]},
    ]
    return {"title": title, "sections": sections}


def template_C(ctx: dict) -> dict:
    m, res = ctx["model"], ctx["res"]
    brand, name, typ = m["brand"], m["model_name"], m.get("type", "")
    years, months = res["years"], res["months"]
    mm = ctx["manage_matrix"]
    current = next(r for r in mm if r["years"] == years)
    self_month = current["monthly_self"]
    visit_month = current["monthly_visit"]
    diff_month = current["monthly_diff"]
    diff_total = current["total_diff"]

    title = f"{brand} {name} 자가관리 vs 방문관리 | {years}년 유지비 총액 비교"

    intro = (
        "같은 정수기라도 자가관리와 방문관리는 월 렌탈료가 다릅니다. "
        "자가관리는 필터를 직접 교체하는 대신 월 렌탈료가 낮고, 방문관리는 기사가 정기 방문해 점검해 주는 대신 "
        "월 렌탈료가 높습니다. "
        f"{brand} {name}, {typ} 모델의 {years}년 약정 기준 자가·방문 월 렌탈료와 약정 총 차이를 계산했습니다."
    )

    rows = []
    for r in mm:
        rows.append([
            f"{r['years']}년",
            f"{won(r['monthly_self'])}/월",
            f"{won(r['monthly_visit'])}/월",
            won(r["monthly_diff"]),
            won(r["total_diff"]),
        ])
    manage_table = {
        "type": "table",
        "headers": ["약정", "자가 월 렌탈료", "방문 월 렌탈료", "월 차이", "약정 총 차이"],
        "rows": rows,
    }

    if diff_month > 0:
        cur_para = (
            f"{years}년 약정 기준 자가관리는 월 {won(self_month)}, 방문관리는 월 {won(visit_month)}으로 "
            f"매달 {won(diff_month)} 차이입니다. {months}개월 약정이면 총 {won(diff_total)}을 더 내는 셈입니다."
        )
    elif diff_month < 0:
        cur_para = (
            f"{years}년 약정 기준 자가관리 월 {won(self_month)}, 방문관리 월 {won(visit_month)}으로 "
            f"방문관리가 매달 {won(-diff_month)}, 총 {won(-diff_total)} 더 저렴합니다."
        )
    else:
        cur_para = f"{years}년 약정 기준 자가관리와 방문관리의 월 렌탈료가 모두 {won(self_month)}으로 같습니다."

    self_res = calc_comparison(ctx["model"], years=years, manage_type="self", card_tier=res["card_tier"],
                               cash_gift=res["cash_gift"], water_monthly=res["water_monthly"])
    lump_para = (
        f"일시불과 비교하면 일시불 총액은 {won(res['total_lump_sum'])}(일시불가 {won(res['lump_sum_price'])} + 필터 유지비 "
        f"{won(res['annual_filter_cost'])} × {years}년)입니다. 같은 조건({_cond_label(res)})에서 자가관리 렌탈 총액은 "
        f"{won(self_res['total_rental_with_card'])}, 방문관리 렌탈 총액은 {won(res['total_rental_with_card'])}입니다. "
        "위 자가·방문 비교표는 카드 할인·사은품이 두 방식에 똑같이 적용되므로 카드 미사용 기준으로 순수 차이만 담았습니다."
    )

    self_items = [
        "필터 교체 주기와 교체 난이도 — 모델마다 필터 개수와 잠금 방식이 다릅니다.",
        "교체 후 누수·잠금 확인과 UV 살균 주기 관리",
        "직접 교체에 실패했을 때 출장비가 따로 드는지 확인",
        "정품 필터 구매처와 1회 교체 비용(연간 필터 유지비에 반영)",
        "고장·누수 시 AS 접수 방법과 무상 수리 기간",
    ]
    visit_items = [
        "방문 주기(보통 2~4개월)와 방문 시 점검 항목",
        "약정기간 내 방문 횟수와 추가 작업비가 있는지",
        "방문 일정 조율 방식(평일 / 주말 가능 여부)",
        "기사 방문 없이도 자가 점검이 필요한 부분",
        f"이 모델의 특징: {m.get('unique_tip') or '공식몰 스펙에서 설치 조건과 필터 교체 주기를 확인하세요.'}",
    ]

    sections = [
        {"type": "paragraph", "text": intro},
        {"type": "image", "file": ctx["png_name"], "alt": f"{brand} {name} 자가관리 vs 방문관리 비교표"},
        {"type": "heading", "text": "약정별 자가관리 vs 방문관리"},
        manage_table,
        {"type": "paragraph", "text": cur_para},
        {"type": "heading", "text": "일시불·렌탈 총액과 함께 보기"},
        {"type": "paragraph", "text": lump_para},
        {"type": "heading", "text": "자가관리가 맞는 경우"},
        {"type": "checkpoint", "title": "자가관리 체크포인트", "items": self_items},
        {"type": "heading", "text": "방문관리가 맞는 경우"},
        {"type": "checkpoint", "title": "방문관리 체크포인트", "items": visit_items},
    ]
    return {"title": title, "sections": sections}


def template_D(ctx: dict) -> dict:
    m, res = ctx["model"], ctx["res"]
    brand, name, typ = m["brand"], m["model_name"], m.get("type", "")
    years, months = res["years"], res["months"]
    water = res["water_monthly"]
    water_total = res["water_total"]
    lump_save = res["lump_sum_saving_vs_water"]
    rental_save = res["rental_saving_vs_water"]
    w_short = won_short(water)

    title = f"{brand} {name} 생수값 vs 정수기 {years}년 손익분기 | 월 {w_short} 기준"

    intro = (
        f"생수를 사 마시면 한 달에 얼마나 쓰고 있을까요? 월 {won(water)}을 쓴다고 가정하면 {years}년 동안 "
        f"{won(water_total)}이 생수값으로 나갑니다. 같은 돈으로 {brand} {name}, {typ} 모델을 일시불로 사거나 렌탈하면 "
        "어느 쪽이 유리한지, 생수값을 기준선에 놓고 비교했습니다."
    )

    rows = [
        ["생수 구매", won(water_total), "기준"],
        ["일시불 정수기", won(res["total_lump_sum"]), saving_vs_water_text(lump_save)],
        ["렌탈 정수기", won(res["total_rental_with_card"]), saving_vs_water_text(rental_save)],
    ]
    water_table = {
        "type": "table",
        "headers": ["구분", f"{years}년 총액", "생수 대비"],
        "rows": rows,
    }

    payback_para = ""
    if water > 0:
        pb_lump = math.ceil(res["total_lump_sum"] / water) if res["total_lump_sum"] > 0 else 0
        pb_rental = math.ceil(res["total_rental_with_card"] / water) if res["total_rental_with_card"] > 0 else 0
        payback_para = (
            f"월 생수 지출 {won(water)} 기준으로 누적 생수값이 정수기 총액과 같아지는 시점은 "
            f"일시불 약 {pb_lump}개월, 렌탈 약 {pb_rental}개월입니다. "
        )
        if lump_save >= 0:
            payback_para += f"{months}개월 동안 일시불 정수기가 생수보다 {won(lump_save)} 저렴합니다."
        else:
            payback_para += f"{months}개월 동안 일시불 정수기는 생수보다 오히려 {won(-lump_save)} 더 듭니다."

    be_para = (
        f"손익분기점은 {break_even_short(res)}입니다. "
        f"일시불 정수기는 일시불가 {won(res['lump_sum_price'])}에 필터 유지비 {won(res['annual_filter_cost'])} × {years}년을 "
        f"더한 {won(res['total_lump_sum'])}이고, 렌탈은 월 {won(res['monthly_fee'])} 기준"
        + (f"({CARD_TIER_SHORT[res['card_tier']]}, 연회비 {won(res['annual_fee_total'])} 포함)" if res["card_tier"] != "0" else "(카드 미사용)")
        + f" 총 {won(res['total_rental_with_card'])}입니다."
    )

    sections = [
        {"type": "paragraph", "text": intro},
        {"type": "image", "file": ctx["png_name"], "alt": f"{brand} {name} 생수값 vs 정수기 총액 비교표"},
        {"type": "heading", "text": f"생수만 마실 때 {years}년 총액은?"},
        water_table,
        {"type": "heading", "text": "생수값으로 정수기 값 회수하기"},
        {"type": "paragraph", "text": payback_para + " " + be_para},
        {"type": "heading", "text": "생수 대신 정수기, 놓치기 쉬운 점"},
        {"type": "checkpoint", "title": "생수 비교 전 체크", "items": [
            "생수 가격은 인상될 수 있어 미래 지출은 더 커질 수 있습니다. 반대로 생수를 안 사고 수돗물을 끓여 마시면 이 비교는 의미가 작아집니다.",
            "생수는 배달·보관 공간과 폐기물이 따릅니다. 정수기는 설치 공간과 전원이 필요합니다.",
            "정수기 쪽 금액에는 필터 유지비·관리 방식·카드 연회비·사은품이 이미 반영되어 있습니다.",
            "1~2인 가구는 월 생수 지출이 2만 원 안팎으로 작아 정수기와의 차이가 줄어듭니다.",
            f"이 모델의 특징: {m.get('unique_tip') or '공식몰 스펙에서 설치 조건과 필터 교체 주기를 확인하세요.'}",
        ]},
    ]
    return {"title": title, "sections": sections}


TEMPLATE_FUNCS = {"A": template_A, "B": template_B, "C": template_C, "D": template_D}


# ──────────────────────────────────────────────────────────────
# 태그 · 링크 집계
# ──────────────────────────────────────────────────────────────
def build_tags(model: dict, template: str) -> list:
    brand = str(model.get("brand") or "").strip()
    name = str(model.get("model_name") or "").strip()
    short = re.sub(r"\s*\(.*?\)", "", name).strip()
    short_ns = re.sub(r"\s+", "", short)
    brand_ns = re.sub(r"\s+", "", brand)

    candidates = [
        f"{brand_ns}{short_ns}",
        f"{brand_ns}{short_ns}렌탈",
        f"{short_ns}렌탈",
        f"{short_ns}일시불",
        f"{brand_ns}정수기",
        f"{brand_ns}정수기렌탈",
        "정수기렌탈",
        "정수기일시불",
        "정수기렌탈비용",
        "일시불렌탈비교",
        "정수기필터비용",
        "정수기렌탈총액",
        "정수기유지비",
        "가전렌탈비교",
        "약정기간위약금",
        "정수기구매팁",
        "정수기렌탈후기",
        "정수기할부",
    ]
    template_tags = {
        "A": ["일시불렌탈총액비교", "정수기일시불가격"],
        "B": ["제휴카드할인", "카드실적정수기"],
        "C": ["자가관리방문관리", "정수기자가관리"],
        "D": ["생수값비교", "생수대신정수기"],
    }
    candidates = template_tags.get(template, []) + candidates

    out = []
    for raw in candidates:
        tag = str(raw).replace("#", "").replace(" ", "").strip()
        if not tag or len(tag) > 30:
            tag = tag[:30]
        if tag and tag not in out:
            out.append(tag)
        if len(out) >= 15:
            break
    if len(out) < 12:
        for extra in ["생활정보", "리빙가전", "가전구매가이드", "정수기추천"]:
            if extra not in out:
                out.append(extra)
            if len(out) >= 12:
                break
    return out


def _iter_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _iter_strings(v)


def count_link_occurrences(sections: list, url: str) -> int:
    if not url:
        return 0
    return sum(text.count(url) for text in _iter_strings(sections))


# ──────────────────────────────────────────────────────────────
# PNG 비교표 생성 (Pillow)
# ──────────────────────────────────────────────────────────────
_FONT_CACHE: dict = {}

# 색상
C_TEAL = "#0D9488"
C_TEAL_DARK = "#0F766E"
C_TEAL_BG = "#F0FDFA"
C_TEAL_LINE = "#5EEAD4"
C_ORANGE = "#EA580C"
C_ORANGE_DARK = "#C2410C"
C_ORANGE_BG = "#FFF7ED"
C_ORANGE_LINE = "#FDBA74"
C_BLUE = "#2563EB"
C_BLUE_BG = "#EFF6FF"
C_BLUE_LINE = "#BFDBFE"
C_INK = "#0F172A"
C_INK2 = "#334155"
C_MUTED = "#64748B"
C_LINE = "#E2E8F0"
C_HEAD_BG = "#F1F5F9"


def _font(size: int):
    size = int(size)
    if size not in _FONT_CACHE:
        resolved = None
        for cand in FONT_CANDIDATES:
            if cand and os.path.isfile(cand):
                resolved = cand
                break
        if not resolved:
            raise FileNotFoundError(
                "한글 폰트를 찾을 수 없습니다. RENTAL_CARD_FONT 환경변수로 TTF 경로를 지정하세요. "
                f"(기본 경로: {FONT_PATH})"
            )
        _FONT_CACHE[size] = ImageFont.truetype(resolved, size)
    return _FONT_CACHE[size]


def _gradient_v(img, box, c1, c2):
    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    h = max(1, y1 - y0)
    for i in range(h):
        t = i / max(1, h - 1)
        col = tuple(int(round(c1[k] + (c2[k] - c1[k]) * t)) for k in range(3))
        draw.line([(x0, y0 + i), (x1, y0 + i)], fill=col)


def _hex(c: str):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _text(draw, xy, s, size, fill=C_INK, bold=False, anchor="la"):
    f = _font(size)
    if bold:
        draw.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=1, stroke_fill=fill)
    else:
        draw.text(xy, s, font=f, fill=fill, anchor=anchor)


def _fit_size(draw, s, max_size, max_width, bold=False, min_size=14):
    for size in range(int(max_size), int(min_size) - 1, -1):
        w = draw.textlength(s, font=_font(size)) + (1 if bold else 0)
        if w <= max_width:
            return size
    return int(min_size)


def _draw_pill(draw, x, y, s, size, fill_bg, fill_text, bold=True):
    f = _font(size)
    w = int(draw.textlength(s, font=f)) + (1 if bold else 0)
    h = int(size * 1.55)
    pad = int(size * 0.72)
    draw.rounded_rectangle([x, y, x + w + pad * 2, y + h], radius=h // 2, fill=fill_bg)
    _text(draw, (x + pad, y + h // 2 - 1), s, size, fill=fill_text, bold=bold, anchor="lm")
    return w + pad * 2, h


def _png_table_spec(template: str, ctx: dict):
    """템플릿별 PNG 비교표 (제목, 헤더, 행, 정렬, 강조 인덱스, 열 가중치)"""
    res = ctx["res"]
    if template == "A":
        rows = []
        highlight = None
        for i, r in enumerate(ctx["years_matrix"]):
            d = r["total_rental_with_card"] - r["total_lump_sum"]
            if d > 0:
                v = f"일시불 {won_short(d)}↓"
            elif d < 0:
                v = f"렌탈 {won_short(-d)}↓"
            else:
                v = "동일"
            rows.append([f"{r['years']}년 약정", won(r["monthly_fee"]), won(r["total_rental_with_card"]),
                         won(r["total_lump_sum"]), v])
            if r["years"] == res["years"]:
                highlight = i
        return ("약정기간별 총액 비교", ["약정", "월 렌탈료", "렌탈 총액", "일시불 총액", "차액"],
                rows, ["l", "r", "r", "r", "r"], highlight, [1.15, 1.0, 1.2, 1.2, 1.3])
    if template == "B":
        rows = []
        highlight = None
        for i, r in enumerate(ctx["card_matrix"]):
            d = r["total_rental_with_card"] - r["total_lump_sum"]
            if d > 0:
                v = f"일시불 {won_short(d)}↓"
            elif d < 0:
                v = f"렌탈 {won_short(-d)}↓"
            else:
                v = "동일"
            rows.append([CARD_TIER_LABEL[r["tierKey"]], won(r["monthly_discount"]) + "/월",
                         won(r["total_rental_with_card"]), v])
            if r["tierKey"] == res["card_tier"]:
                highlight = i
        return ("제휴카드 실적별 렌탈 총액", ["전월 실적", "월 할인", "렌탈 총액", "일시불 대비"],
                rows, ["l", "r", "r", "r"], highlight, [1.5, 1.0, 1.2, 1.2])
    if template == "C":
        rows = []
        highlight = None
        for i, r in enumerate(ctx["manage_matrix"]):
            rows.append([f"{r['years']}년 약정", won(r["monthly_self"]), won(r["monthly_visit"]),
                         won(r["monthly_diff"]) + "/월", won(r["total_diff"])])
            if r["years"] == res["years"]:
                highlight = i
        return ("자가관리 vs 방문관리 (카드 미사용 기준)", ["약정", "자가 월 렌탈료", "방문 월 렌탈료", "월 차이", "약정 총 차이"],
                rows, ["l", "r", "r", "r", "r"], highlight, [1.0, 1.25, 1.25, 0.95, 1.15])
    # D
    wt = res["water_total"]
    rows = [
        ["생수 구매", won(wt), "기준"],
        ["일시불 정수기", won(res["total_lump_sum"]), saving_vs_water_text(res["lump_sum_saving_vs_water"])],
        ["렌탈 정수기", won(res["total_rental_with_card"]), saving_vs_water_text(res["rental_saving_vs_water"])],
    ]
    return (f"생수 구매 vs 정수기 ({res['years']}년 총액)", ["구분", f"{res['years']}년 총액", "생수 대비"],
            rows, ["l", "r", "r"], 2, [1.0, 1.2, 1.5])


def render_card_png(ctx: dict, out_path: Path, sample_label: str | None = None) -> Path:
    """비교표 요약 PNG 1장 생성 (1000px 폭 · 높이는 내용에 맞게 자동 크롭)."""
    model, res, template = ctx["model"], ctx["res"], ctx["template"]
    W = 1000
    PAD = 56
    CW = W - PAD * 2
    INIT_H = 1900
    img = Image.new("RGB", (W, INIT_H), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    # ── 1. 헤더 (틸 그라데이션)
    HEAD_H = 226
    _gradient_v(img, (0, 0, W, HEAD_H), _hex("#0F766E"), _hex("#0D9488"))
    draw = ImageDraw.Draw(img)

    badge_text = None
    if sample_label:
        badge_text = sample_label
    elif model.get("verified") is not True:
        badge_text = "공식몰 가격 검증 전 · 샘플 데이터"
    elif model.get("verified") is True:
        badge_text = "✓ 공식몰 확인 가격"

    if badge_text:
        size = _fit_size(draw, badge_text, 20, 430, bold=True)
        f = _font(size)
        bw = int(draw.textlength(badge_text, font=f)) + 1 + 32
        bh = int(size * 1.55)
        bx = W - PAD - bw
        draw.rounded_rectangle([bx, 34, bx + bw, 34 + bh], radius=bh // 2,
                               fill=_hex("#FEF3C7") if "✓" not in badge_text else _hex("#DCFCE7"))
        _text(draw, (bx + 16, 34 + bh // 2 - 1), badge_text, size,
              fill=_hex("#92400E") if "✓" not in badge_text else _hex("#166534"), bold=True, anchor="lm")

    _text(draw, (PAD, 34), "일시불 vs 렌탈 · 실총액 비교표", 23, fill=_hex("#CCFBF1"))

    title_full = f"{model.get('brand', '')} {model.get('model_name', '')}".strip()
    ts = _fit_size(draw, title_full, 44, CW, bold=True, min_size=26)
    _text(draw, (PAD, 78), title_full, ts, fill=_hex("#FFFFFF"), bold=True)

    card_desc = CARD_TIER_SHORT[res["card_tier"]] if res["card_tier"] != "0" else "카드 미사용"
    sub = f"{model.get('type', '')} · {res['years']}년 약정 · {MANAGE_LABEL[res['manage_type']]} · {card_desc}"
    if res["cash_gift"] > 0:
        sub += f" · 사은품 {won(res['cash_gift'])}"
    ss = _fit_size(draw, sub, 24, CW, min_size=17)
    _text(draw, (PAD, 158), sub, ss, fill=_hex("#D1FAE5"))
    draw.line([(PAD, HEAD_H - 1), (W - PAD, HEAD_H - 1)], fill=_hex("#0F766E"), width=1)

    y = HEAD_H + 38

    # ── 2. 판정 배지 + 한 줄 결론
    incomplete = not res["has_price_data"]
    if incomplete:
        pill_text, pill_bg = "가격 입력 전", "#64748B"
        head_line = "공식몰 가격 입력 전 (샘플 계산 불가)"
    elif res["diff"] == 0:
        pill_text, pill_bg = "동일 비용", "#475569"
        head_line = "일시불과 렌탈 총액이 같음"
    elif res["winner"] == "rental":
        pill_text, pill_bg = "렌탈 유리", C_TEAL
        head_line = f"렌탈이 {won_short(res['diff'])} 더 저렴"
    else:
        pill_text, pill_bg = "일시불 유리", C_ORANGE
        head_line = f"일시불이 {won_short(res['diff'])} 더 저렴"

    pw, ph = _draw_pill(draw, PAD, y, pill_text, 32, _hex(pill_bg), _hex("#FFFFFF"), bold=True)
    hx = PAD + pw + 22
    hs = _fit_size(draw, head_line, 40, CW - pw - 22, bold=True, min_size=24)
    _text(draw, (hx, y + ph // 2 - 2), head_line, hs, fill=_hex(C_INK), bold=True, anchor="lm")

    cond_line = f"{res['years']}년 약정 · {MANAGE_LABEL[res['manage_type']]} · {card_desc} · 현금 사은품 {won(res['cash_gift'])}"
    if res["water_monthly"] > 0:
        cond_line += f" · 생수 월 {won(res['water_monthly'])}"
    cs = _fit_size(draw, cond_line, 22, CW, min_size=16)
    _text(draw, (PAD, y + ph + 16), cond_line, cs, fill=_hex(C_MUTED))
    y += ph + 16 + 32 + 28

    # ── 3. 두 칼럼 박스 (일시불 vs 렌탈)
    GAP = 20
    BOX_W = (CW - GAP) // 2
    BOX_H = 262
    box_top = y

    # 왼쪽: 일시불
    lx = PAD
    draw.rounded_rectangle([lx, box_top, lx + BOX_W, box_top + BOX_H], radius=22,
                           fill=_hex(C_ORANGE_BG), outline=_hex(C_ORANGE_LINE), width=2)
    _text(draw, (lx + 24, box_top + 22), "일시불 총액", 24, fill=_hex(C_ORANGE_DARK), bold=True)
    amt_l = won(res["total_lump_sum"])
    asz = _fit_size(draw, amt_l, 42, BOX_W - 48, bold=True, min_size=26)
    _text(draw, (lx + 24, box_top + 64), amt_l, asz, fill=_hex(C_INK), bold=True)
    lines_l = [
        f"일시불 구매가 {won(res['lump_sum_price'])}",
        f"필터 유지비 {won(res['annual_filter_cost'])} × {res['years']}년",
    ]
    ly = box_top + 136
    for line in lines_l:
        s = _fit_size(draw, line, 20, BOX_W - 48, min_size=15)
        _text(draw, (lx + 24, ly), line, s, fill=_hex("#7C2D12"))
        ly += 32

    # 오른쪽: 렌탈
    rx = PAD + BOX_W + GAP
    draw.rounded_rectangle([rx, box_top, rx + BOX_W, box_top + BOX_H], radius=22,
                           fill=_hex(C_TEAL_BG), outline=_hex(C_TEAL_LINE), width=2)
    rtitle = "렌탈 총액 (카드 미사용)" if res["card_tier"] == "0" else f"렌탈 총액 ({CARD_TIER_SHORT[res['card_tier']]})"
    rt_size = _fit_size(draw, rtitle, 24, BOX_W - 48, bold=True, min_size=17)
    _text(draw, (rx + 24, box_top + 22), rtitle, rt_size, fill=_hex(C_TEAL_DARK), bold=True)
    amt_r = won(res["total_rental_with_card"])
    asz = _fit_size(draw, amt_r, 42, BOX_W - 48, bold=True, min_size=26)
    _text(draw, (rx + 24, box_top + 64), amt_r, asz, fill=_hex(C_INK), bold=True)
    lines_r = [f"월 렌탈료 {won(res['monthly_fee'])} × {res['months']}개월"]
    if res["card_tier"] != "0":
        lines_r.append(f"카드 할인 −{won(res['monthly_discount'])}/월")
        lines_r.append(f"카드 연회비 +{won(res['annual_fee_total'])}")
    else:
        lines_r.append("제휴카드 할인 0원 (미사용·실적 미달)")
    if res["cash_gift"] > 0:
        lines_r.append(f"현금 사은품 −{won(res['cash_gift'])}")
    ly = box_top + (136 if len(lines_r) <= 3 else 128)
    step = 32 if len(lines_r) <= 3 else 28
    for line in lines_r[:4]:
        s = _fit_size(draw, line, 20 if len(lines_r) <= 3 else 18, BOX_W - 48, min_size=14)
        _text(draw, (rx + 24, ly), line, s, fill=_hex("#134E4A"))
        ly += step

    # 가운데 VS 원
    cx, cy = PAD + BOX_W + GAP // 2, box_top + BOX_H // 2
    r = 24
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_hex("#E2E8F0"))
    _text(draw, (cx, cy - 1), "VS", 18, fill=_hex("#475569"), bold=True, anchor="mm")

    y = box_top + BOX_H + 38

    # ── 4. 템플릿별 미니 비교표
    t_title, headers, rows, aligns, highlight, weights = _png_table_spec(template, ctx)
    _text(draw, (PAD, y), t_title, 27, fill=_hex(C_INK), bold=True)
    y += 46

    ncol = len(headers)
    wsum = sum(weights)
    col_w = [CW * wgt / wsum for wgt in weights]
    col_x = [PAD]
    for cw in col_w[:-1]:
        col_x.append(col_x[-1] + cw)

    H_HEAD = 46
    ROW_H = 50
    draw.rounded_rectangle([PAD, y, PAD + CW, y + H_HEAD], radius=12, fill=_hex(C_HEAD_BG))
    for ci, htxt in enumerate(headers):
        cell_w = col_w[ci] - 24
        sz = _fit_size(draw, htxt, 19, cell_w, bold=True, min_size=13)
        if aligns[ci] == "r":
            _text(draw, (col_x[ci] + col_w[ci] - 16, y + H_HEAD // 2 - 1), htxt, sz, fill=_hex("#475569"), bold=True, anchor="rm")
        else:
            _text(draw, (col_x[ci] + 16, y + H_HEAD // 2 - 1), htxt, sz, fill=_hex("#475569"), bold=True, anchor="lm")
    y += H_HEAD

    for ri, row in enumerate(rows):
        rh = ROW_H
        if highlight is not None and ri == highlight:
            draw.rounded_rectangle([PAD, y + 1, PAD + CW, y + rh - 1], radius=10, fill=_hex(C_TEAL_BG))
        for ci, cell in enumerate(row):
            cell_w = col_w[ci] - 24
            sz = _fit_size(draw, str(cell), 20, cell_w, bold=(highlight is not None and ri == highlight), min_size=13)
            fill = _hex(C_INK)
            if ci == ncol - 1 and ("↓" in str(cell)):
                fill = _hex(C_ORANGE_DARK) if "일시불" in str(cell) else _hex(C_TEAL_DARK)
            if aligns[ci] == "r":
                _text(draw, (col_x[ci] + col_w[ci] - 16, y + rh // 2 - 1), str(cell), sz, fill=fill,
                      bold=(highlight is not None and ri == highlight), anchor="rm")
            else:
                _text(draw, (col_x[ci] + 16, y + rh // 2 - 1), str(cell), sz, fill=fill,
                      bold=(highlight is not None and ri == highlight), anchor="lm")
        if ri < len(rows) - 1:
            draw.line([(PAD + 12, y + rh), (PAD + CW - 12, y + rh)], fill=_hex(C_LINE), width=1)
        y += rh
    y += 34

    # ── 5. 손익분기 박스
    be_h = 158 if res["water_monthly"] > 0 else 126
    draw.rounded_rectangle([PAD, y, PAD + CW, y + be_h], radius=18,
                           fill=_hex(C_BLUE_BG), outline=_hex(C_BLUE_LINE), width=2)
    _text(draw, (PAD + 26, y + 16), "손익분기점", 21, fill=_hex("#1D4ED8"), bold=True)
    be_val = break_even_short(res)
    bv_size = _fit_size(draw, be_val, 30, CW - 52, bold=True, min_size=20)
    _text(draw, (PAD + 26, y + 46), be_val, bv_size, fill=_hex(C_INK), bold=True)
    if res["has_price_data"]:
        if res["break_even_months"] is None:
            be_note = "월 렌탈 순부담이 월 필터 유지비 이하라 렌탈 누적 지출이 일시불을 앞지르지 않습니다."
        else:
            be_note = "매달 '렌탈 순부담 − 필터비' 차액으로 (일시불가 − 사은품)을 따라잡는 개월 수입니다."
    else:
        be_note = "공식몰 가격을 입력하면 손익분기점이 자동 계산됩니다."
    ns = _fit_size(draw, be_note, 19, CW - 52, min_size=14)
    _text(draw, (PAD + 26, y + 90), be_note, ns, fill=_hex("#475569"))
    if res["water_monthly"] > 0:
        wtxt = (f"생수 {won(res['water_monthly'])}/월 × {res['months']}개월 = {won(res['water_total'])} · "
                f"생수 대비 일시불 {saving_vs_water_text(res['lump_sum_saving_vs_water'])} / 렌탈 {saving_vs_water_text(res['rental_saving_vs_water'])}")
        ws = _fit_size(draw, wtxt, 19, CW - 52, min_size=13)
        _text(draw, (PAD + 26, y + 122), wtxt, ws, fill=_hex("#1E40AF"))
    y += be_h + 26

    # ── 6. 푸터
    draw.line([(PAD, y), (PAD + CW, y)], fill=_hex(C_LINE), width=1)
    y += 16
    _text(draw, (PAD, y), "참고용 계산입니다. 실제 조건은 공식몰·상담·계약서에서 확인하세요.", 19, fill=_hex("#94A3B8"))
    y += 28
    notes = []
    if model.get("verified") is not True:
        notes.append("※ 공식몰 가격 검증 전 샘플 데이터로 계산했습니다.")
    if sample_label:
        notes.append("※ SAMPLE — 실제 가격이 아닌 테스트용 가상 금액입니다.")
    if notes:
        _text(draw, (PAD, y), " ".join(notes), 18, fill=_hex("#B45309"))
        y += 28

    end_y = min(INIT_H, y + 44)
    final = img.crop((0, 0, W, end_y))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final.save(out_path, format="PNG", optimize=True)
    return out_path


# ──────────────────────────────────────────────────────────────
# post_payload 조립
# ──────────────────────────────────────────────────────────────
def build_post_payload(model: dict, opts: dict, template: str, app_url: str, png_name: str,
                       date_str: str, sample_label: str | None = None, warnings: list | None = None) -> dict:
    warnings = list(warnings or [])
    res = calc_comparison(model, **opts)
    card_matrix = calc_card_matrix(model, opts)
    years_matrix = calc_years_matrix(model, opts)
    manage_matrix = calc_manage_matrix(model, opts)
    url = build_webapp_url(app_url, model["id"], opts)

    ctx = {
        "model": model, "opts": opts, "res": res, "template": template,
        "card_matrix": card_matrix, "years_matrix": years_matrix,
        "manage_matrix": manage_matrix, "png_name": png_name, "app_url": app_url, "url": url,
    }
    built = TEMPLATE_FUNCS[template](ctx)
    title = built["title"]
    if len(title) > 100:
        title = title[:99].rstrip() + "…"

    cta_block = {
        "type": "checkpoint",
        "title": "내 조건으로 30초 만에 계산해 보기",
        "items": [
            f"정수기 일시불 vs 렌탈 실총액 계산기 → {url}",
            "약정기간·자가/방문·카드 실적·현금 사은품·생수 지출을 바꿔 내 조건 그대로 비교할 수 있습니다. (로그인·개인정보 입력 없음)",
        ],
    }
    verified = model.get("verified") is True
    disclaimer = DISCLAIMER_BASE + ("" if verified else DISCLAIMER_UNVERIFIED_SUFFIX)
    disclaimer_block = {"type": "disclaimer", "text": disclaimer}

    sections = (
        [{"type": "paragraph", "text": DISCLOSURE_TOP}]
        + built["sections"]
        + [cta_block, disclaimer_block]
    )

    link_count = count_link_occurrences(sections, url)
    if link_count != 1:
        raise RuntimeError(f"웹앱 링크가 글에 정확히 1개여야 하는데 {link_count}개입니다: {url}")

    tags = build_tags(model, template)

    payload = {
        "schema": "rental-blog-post-payload/1.0",
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "date": date_str,
        "template": template,
        "template_name": TEMPLATE_NAMES[template],
        "title": title,
        "tags": tags,
        "images": [png_name],
        "image_file": png_name,
        "disclosure_top": DISCLOSURE_TOP,
        "webapp_link": url,
        "link_count": link_count,
        "disclaimer": disclaimer,
        "model": {
            "id": model.get("id"),
            "category": model.get("category"),
            "brand": model.get("brand"),
            "model_name": model.get("model_name"),
            "type": model.get("type"),
            "verified": verified,
            "price_note": model.get("price_note"),
            "unique_tip": model.get("unique_tip"),
        },
        "conditions": {
            "years": res["years"],
            "manage": res["manage_type"],
            "manage_label": MANAGE_LABEL[res["manage_type"]],
            "card_tier": res["card_tier"],
            "card_tier_label": CARD_TIER_LABEL[res["card_tier"]],
            "cash_gift": res["cash_gift"],
            "water_monthly": res["water_monthly"],
        },
        "precalc": res,
        "precalc_card_matrix": card_matrix,
        "precalc_years_matrix": years_matrix,
        "sections": sections,
        "meta": {
            "verified": verified,
            "sample_label": sample_label,
            "publish_ready": bool(verified and link_count == 1 and res["has_price_data"]),
            "warnings": warnings,
            "note": "sections 는 blog-autopost post.json 형식과 호환됩니다(paragraph/heading/table/checkpoint/image/quote/disclaimer).",
        },
    }
    return payload


# ──────────────────────────────────────────────────────────────
# 모델 로드 · 검증
# ──────────────────────────────────────────────────────────────
def load_models(models_path: Path) -> tuple:
    path = Path(models_path)
    if not path.is_file():
        raise FileNotFoundError(f"모델 JSON을 찾을 수 없습니다: {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list) or not models:
        raise ValueError(f"models 목록이 비어 있습니다: {path}")
    return data, models


def collect_warnings(model: dict, opts: dict, res: dict, app_url: str, extra: list) -> list:
    warnings = list(extra)
    if model.get("verified") is not True:
        warnings.append("미검증 모델(verified=false)입니다 — 공식몰 확인 후 verified=true로 바꾸세요. PNG·본문에 '검증 전' 안내가 들어갑니다.")
    if not res["has_price_data"]:
        warnings.append("가격이 0원입니다 — rental_models.json(또는 CSV)에 공식몰 확인 가격을 입력하세요.")
    else:
        if res["lump_sum_price"] == 0:
            warnings.append("일시불 구매가가 0원입니다.")
        if res["monthly_fee"] == 0:
            warnings.append(f"{res['years']}년 {MANAGE_LABEL[res['manage_type']]} 월 렌탈료가 0원입니다.")
    if opts["card_tier"] != "0" and res["monthly_discount"] == 0:
        warnings.append(f"선택한 카드 실적({CARD_TIER_LABEL[opts['card_tier']]})의 월 할인액이 0원입니다.")
    if opts["card_tier"] != "0" and res["annual_fee"] == 0:
        warnings.append("제휴카드 연회비가 0원으로 입력되어 있습니다 — 연회비가 있다면 입력하세요.")
    low = app_url.lower()
    if ("example.com" in low) or ("검증필요" in app_url) or not low.startswith(("http://", "https://")):
        warnings.append(f"웹앱 주소가 자리표시자입니다 — --app-url 로 실제 배포 주소를 넣으세요. (현재: {app_url})")
    links = model.get("links") or {}
    for k in ("rental_cpa", "lump_sum_coupang"):
        v = str(links.get(k) or "")
        if (not v.startswith(("http://", "https://"))) or ("검증필요" in v):
            warnings.append(f"links.{k} 가 아직 '검증필요' 입니다 — 제휴 링크를 입력하세요.")
    return warnings


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="정수기 렌탈 비교 — 블로그 선계산 · 비교표 PNG · post_payload 생성")
    ap.add_argument("--models", default=str(DEFAULT_MODELS), help="rental_models.json 경로")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--model", help="모델 id (예: coway-chp-7211n)")
    g.add_argument("--index", type=int, help="모델 번호 1~N (1부터)")
    ap.add_argument("--list-models", action="store_true", help="모델 목록을 출력하고 종료")
    ap.add_argument("--template", default="auto", help="A | B | C | D | auto (기본 auto: 날짜+모델순환)")
    ap.add_argument("--years", type=int, default=5, choices=list(YEARS), help="약정기간 (기본 5)")
    ap.add_argument("--manage", default="visit", choices=list(MANAGE_TYPES), help="관리방식 (기본 visit)")
    ap.add_argument("--card-tier", default="0", choices=list(CARD_TIERS), help="제휴카드 전월 실적 (기본 0)")
    ap.add_argument("--cash-gift", type=int, default=0, help="현금 사은품(원, 0~500000, 기본 0)")
    ap.add_argument("--water-monthly", type=int, default=0, help="생수 월 지출(원, 기본 0)")
    ap.add_argument("--app-url", default=DEFAULT_APP_URL, help="배포된 웹앱 주소")
    ap.add_argument("--out-dir", help="출력 폴더 (기본: output/{date}_{model}_{template})")
    ap.add_argument("--date", default=_dt.date.today().isoformat(), help="글 날짜 YYYY-MM-DD (기본 오늘)")
    ap.add_argument("--sample-label", default=None, help="PNG에 SAMPLE 라벨 추가 (테스트 미리보기용)")
    ap.add_argument("--quiet", action="store_true", help="요약 출력 최소화")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        data, models = load_models(Path(args.models))
    except (FileNotFoundError, ValueError) as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1

    if args.list_models:
        for i, m in enumerate(models, start=1):
            flag = "검증완료" if m.get("verified") else "검증필요"
            print(f"{i:2d}. {m.get('id'):28s} {m.get('brand'):6s} {m.get('model_name')} [{flag}]")
        return 0

    # 모델 선택
    model = None
    if args.model:
        model = next((m for m in models if m.get("id") == args.model), None)
        if model is None:
            print(f"❌ 모델 id를 찾을 수 없습니다: {args.model}", file=sys.stderr)
            return 1
    elif args.index:
        if not (1 <= args.index <= len(models)):
            print(f"❌ --index 는 1~{len(models)} 사이여야 합니다.", file=sys.stderr)
            return 1
        model = models[args.index - 1]
    else:
        model = models[0]

    try:
        _dt.date.fromisoformat(args.date)
    except ValueError:
        print(f"❌ --date 형식이 YYYY-MM-DD 가 아닙니다: {args.date}", file=sys.stderr)
        return 1

    model_index = models.index(model)
    template = args.template.upper()
    if template == "AUTO":
        template = TEMPLATES[(_dt.date.fromisoformat(args.date).toordinal() + model_index) % len(TEMPLATES)]
    if template not in TEMPLATES:
        print("❌ --template 은 A/B/C/D/auto 중 하나여야 합니다.", file=sys.stderr)
        return 1

    opts = normalize_options(args.years, args.manage, args.card_tier, args.cash_gift, args.water_monthly)
    extra_warnings = []
    if opts["cash_gift"] != args.cash_gift or _nn_int(args.cash_gift) > CASH_GIFT_MAX:
        extra_warnings.append(f"현금 사은품은 0~{CASH_GIFT_MAX:,}원 범위로 보정했습니다: {opts['cash_gift']:,}원")
    if template == "D" and opts["water_monthly"] == 0:
        opts["water_monthly"] = DEFAULT_WATER_FOR_D
        extra_warnings.append("템플릿 D는 생수 월 지출이 필요해 3~4인 가구 기본 가정(월 40,000원)을 적용했습니다. --water-monthly 로 바꿀 수 있습니다.")

    res = calc_comparison(model, **opts)
    warnings = collect_warnings(model, opts, res, args.app_url, extra_warnings)

    png_name = f"card_{model.get('id')}_{template}.png"
    out_dir = Path(args.out_dir) if args.out_dir else (DEFAULT_OUT_ROOT / f"{args.date}_{model.get('id')}_{template}")
    out_dir.mkdir(parents=True, exist_ok=True)

    payload = build_post_payload(model, opts, template, args.app_url, png_name, args.date,
                                 sample_label=args.sample_label, warnings=warnings)
    payload_path = out_dir / "post_payload.json"
    payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # PNG용 ctx
    ctx = {
        "model": model, "opts": opts, "res": res, "template": template,
        "card_matrix": calc_card_matrix(model, opts),
        "years_matrix": calc_years_matrix(model, opts),
        "manage_matrix": calc_manage_matrix(model, opts),
        "png_name": png_name,
    }
    png_path = render_card_png(ctx, out_dir / png_name, sample_label=args.sample_label)

    if not args.quiet:
        print(f"✅ 템플릿 {template} ({TEMPLATE_NAMES[template]}) · 모델 {model.get('brand')} {model.get('model_name')}")
        print(f"   조건: {condition_text(res)}")
        print(f"   일시불 {won(res['total_lump_sum'])} vs 렌탈 {won(res['total_rental_with_card'])} → "
              f"{'렌탈' if res['winner'] == 'rental' else '일시불'} 유리 ({won(res['diff'])}) · 손익분기 {break_even_short(res)}")
        print(f"   제목: {payload['title']}")
        print(f"   링크 수: {payload['link_count']} · 태그 {len(payload['tags'])}개 · 웹앱 링크: {payload['webapp_link']}")
        print(f"   PNG : {png_path}")
        print(f"   JSON: {payload_path}")
        if warnings:
            print(f"⚠️ 경고 {len(warnings)}건:")
            for w in warnings:
                print("   -", w)
        else:
            print("⚠️ 경고 없음")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
