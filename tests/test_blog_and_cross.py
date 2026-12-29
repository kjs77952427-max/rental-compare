#!/usr/bin/env python3
"""Python 쪽 검증 스위트.

  1) blog_precalc_and_card.py 의 calc_comparison() 단위 테스트 (JS 와 같은 기대값)
  2) JS ↔ Python 교차검증 — tests/cases.json 26개 케이스를 calc.js(Node)와 비교 (완전 일치)
  3) rental_models.json 실제 데이터 검증 (20개 · 5브랜드×4 · 공식몰 확인 10종 verified=true / 미확인 10종 0원)
  4) rental_models_template.csv ↔ JSON 왕복 + sync_csv_to_json.py 검증(값 반영·오류 처리)
  5) blog_precalc_and_card.py CLI 로 4가지 템플릿(A/B/C/D) 실행
     → post_payload.json 구조 · 최상단 표시광고 고지 · 링크 1개 · 선계산 일치 · PNG 정상 생성
  6) 미리보기 PNG 를 tests/preview/ 로 복사

실행:
    python3 tests/test_blog_and_cross.py
    python3 tests/test_blog_and_cross.py --keep-tmp     # 중간 산출물 보관
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

TEST_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TEST_DIR.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "blog_precalc_and_card.py"
SYNC_PATH = PROJECT_ROOT / "scripts" / "sync_csv_to_json.py"
MODELS_PATH = PROJECT_ROOT / "rental_models.json"
CSV_PATH = PROJECT_ROOT / "rental_models_template.csv"
CASES_PATH = TEST_DIR / "cases.json"
TMP_DIR = TEST_DIR / "_tmp"
PREVIEW_DIR = TEST_DIR / "preview"

NODE_CANDIDATES = [
    os.environ.get("NODE_BIN"),
    "/workspace/.tools/node-v22.14.0-linux-x64/bin/node",
    shutil.which("node"),
]


def find_node() -> str:
    for cand in NODE_CANDIDATES:
        if cand and Path(cand).is_file():
            return cand
    raise RuntimeError("node 실행 파일을 찾을 수 없습니다. NODE_BIN 환경변수로 지정하세요.")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


BLOG = load_module("blog_precalc_and_card", SCRIPT_PATH)
SYNC = load_module("sync_csv_to_json", SYNC_PATH)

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


def section(title: str):
    print("\n■ " + title)


def flatten_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from flatten_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from flatten_strings(v)


def make_fixture(verified: bool = False) -> dict:
    """테스트 전용 가상 가격 모델 (실제 rental_models.json 과 무관)."""
    return {
        "schema_version": "1.0",
        "description": "TEST ONLY — 가상 가격 샘플(테스트 전용, 실제 가격 아님)",
        "models": [{
            "id": "sample-test-purifier",
            "category": "water_purifier",
            "brand": "테스트브랜드",
            "model_name": "샘플 정수기 (TST-100)",
            "type": "냉온정 직수",
            "verified": verified,
            "price_note": "검증완료" if verified else "검증필요",
            "lump_sum_price": 890000,
            "annual_filter_cost": 140000,
            "rental": {
                "3y": {"self": 33000, "visit": 39000},
                "5y": {"self": 29000, "visit": 35000},
                "6y": {"self": 27000, "visit": 33000},
            },
            "affiliate_cards": [{
                "card_name": "테스트카드", "annual_fee": 20000,
                "discount_0": 0, "discount_300k": 15000, "discount_700k": 25000,
            }],
            "links": {
                "rental_cpa": "https://rental-demo.example.org/cpa",
                "lump_sum_coupang": "https://rental-demo.example.org/coupang",
            },
            "unique_tip": "테스트용 가상 모델 · 실제 가격 아님",
        }],
    }


# ──────────────────────────────────────────────────────────────
# 1) Python 단위 테스트
# ──────────────────────────────────────────────────────────────
def test_python_unit():
    section("1) Python calc_comparison 단위 테스트")
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    models = cases["models"]
    cc = BLOG.calc_comparison

    r = cc(models[0], 5, "visit", "300k", 100000, 0)
    eq("c1 total_lump_sum", r["total_lump_sum"], 1950000)
    eq("c1 total_rental_base", r["total_rental_base"], 2840000)
    eq("c1 monthly_discount", r["monthly_discount"], 15000)
    eq("c1 annual_fee_total", r["annual_fee_total"], 100000)
    eq("c1 net_monthly_rental", r["net_monthly_rental"], 34000)
    eq("c1 total_rental_with_card", r["total_rental_with_card"], 2040000)
    eq("c1 break_even_months", r["break_even_months"], 52)
    eq("c1 winner", r["winner"], "lump_sum")
    eq("c1 diff", r["diff"], 90000)
    eq("c1 has_price_data", r["has_price_data"], True)

    r = cc(models[0], 5, "self", "0", 100000, 0)
    eq("c2 break_even_months", r["break_even_months"], 42)
    eq("c2 total_rental_with_card", r["total_rental_with_card"], 2240000)

    r = cc(models[0], 3, "self", "700k", 0, 40000)
    eq("c3 total_lump_sum", r["total_lump_sum"], 1650000)
    eq("c3 total_rental_with_card", r["total_rental_with_card"], 420000)
    eq("c3 break_even_months (None)", r["break_even_months"], None)
    eq("c3 winner", r["winner"], "rental")
    eq("c3 diff", r["diff"], 1230000)
    eq("c3 water_total", r["water_total"], 1440000)
    eq("c3 lump_sum_saving_vs_water", r["lump_sum_saving_vs_water"], -210000)
    eq("c3 rental_saving_vs_water", r["rental_saving_vs_water"], 1020000)

    eq("m2 no card total", cc(models[1], 5, "visit", "300k", 0, 0)["total_rental_with_card"], 27000 * 60)
    eq("m3 net zero", cc(models[2], 5, "self", "300k", 0, 0)["net_monthly_rental"], 0)
    eq("m3 annual fee only", cc(models[2], 5, "self", "300k", 0, 0)["total_rental_with_card"], 150000)
    eq("m4 break_even 0", cc(models[3], 5, "visit", "0", 100000, 0)["break_even_months"], 0)
    eq("m5 has_price_data false", cc(models[4], 5, "visit", "0", 0, 0)["has_price_data"], False)
    eq("m5 break_even None", cc(models[4], 5, "visit", "0", 0, 0)["break_even_months"], None)
    eq("m6 정수 올림", cc(models[5], 5, "visit", "0", 0, 0)["break_even_months"], 69)

    r = cc(models[0], years=4, manage_type="x", card_tier="bogus", cash_gift=999999, water_monthly=-5)
    eq("normalize years", r["years"], 5)
    eq("normalize manage", r["manage_type"], "visit")
    eq("normalize card", r["card_tier"], "0")
    eq("normalize gift clamp", r["cash_gift"], 500000)
    eq("normalize water", r["water_monthly"], 0)

    # 원본 모델 불변
    eq("모델 불변", models[0]["lump_sum_price"], 1200000)

    # 포맷 헬퍼
    eq("won", BLOG.won(1234567), "1,234,567원")
    eq("won_short", BLOG.won_short(90000), "9만 원")
    eq("months_text", BLOG.months_text(27), "2년 3개월 (27개월)")
    eq("rental_delta_sentence +", BLOG.rental_delta_sentence(90000), "일시불이 90,000원 저렴")
    eq("rental_delta_sentence -", BLOG.rental_delta_sentence(-5000), "렌탈이 5,000원 저렴")
    eq("rental_delta_sentence 0", BLOG.rental_delta_sentence(0), "두 방법의 총액이 같음")


# ──────────────────────────────────────────────────────────────
# 2) JS ↔ Python 교차검증
# ──────────────────────────────────────────────────────────────
def test_cross_check(node_bin: str):
    section("2) JS(calc.js) ↔ Python(calc_comparison) 교차검증")
    dump_path = TMP_DIR / "js_dump.json"
    proc = subprocess.run(
        [node_bin, str(TEST_DIR / "test_calc.mjs"), "--dump", str(dump_path)],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("node test_calc.mjs exit 0", proc.returncode == 0, proc.stderr[-500:] + proc.stdout[-300:])
    if proc.returncode != 0:
        return
    js_results = json.loads(dump_path.read_text(encoding="utf-8"))
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    eq("JS 결과 개수 == 케이스 개수", len(js_results), len(cases["cases"]))
    mismatches = []
    for i, (c, jr) in enumerate(zip(cases["cases"], js_results)):
        m = cases["models"][c["model"]]
        pr = BLOG.calc_comparison(m, c["years"], c["manage"], c["cardTier"], c["cashGift"], c["waterMonthly"])
        if set(pr.keys()) != set(jr.keys()):
            mismatches.append(f"case{i}: key set differs py={sorted(set(pr)-set(jr))} js={sorted(set(jr)-set(pr))}")
            continue
        for k in pr:
            if pr[k] != jr[k] or type(pr[k]) is not type(jr[k]):
                mismatches.append(f"case{i}.{k}: py={pr[k]!r} js={jr[k]!r}")
    ok("26개 케이스 · 24개 필드 완전 일치 (JS == Python)", not mismatches,
       "; ".join(mismatches[:6]) if mismatches else "")
    if mismatches:
        for mm in mismatches[:10]:
            print("   mismatch:", mm)
    else:
        print(f"   → {len(js_results)} cases × {len(js_results[0])} fields = {len(js_results) * len(js_results[0])} comparisons identical")


# ──────────────────────────────────────────────────────────────
# 3) rental_models.json 실제 데이터 검증
#    (제조사 공식몰·고객센터 제품정보에서 확인한 10종 verified=true / 미확인 10종 0원)
# ──────────────────────────────────────────────────────────────
VERIFIED_IDS = {
    "coway-chp-7211n", "coway-cp-7211n", "coway-chpi-7400n", "lg-wu923as",
    "cuckoo-cp-abs100g", "cuckoo-cp-ahs100h", "cuckoo-cp-ts100s", "cuckoo-cp-ss011w",
    "chungho-wi-60c9560m", "chungho-chp-5351d",
}
UNVERIFIED_IDS = {
    "coway-chp-8300r", "lg-wd507aw", "lg-wd505as", "lg-wd721aw",
    "skm-wpu-jac104s", "skm-wpu-iac405s", "skm-wpu-a1100c", "skm-wpu-i220c",
    "chungho-wp-20c9560n", "chungho-chp-5341d",
}


def test_real_data():
    section("3) rental_models.json 실제 데이터 검증")
    data = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    eq("schema_version", data.get("schema_version"), "1.0")
    models = data.get("models", [])
    eq("모델 수 20", len(models), 20)
    brands = {}
    for m in models:
        brands[m["brand"]] = brands.get(m["brand"], 0) + 1
    eq("브랜드 구성", brands, {"코웨이": 4, "LG 퓨리케어": 4, "SK매직": 4, "쿠쿠": 4, "청호나이스": 4})
    eq("id 중복 없음", len({m["id"] for m in models}), 20)

    verified_ids = {m["id"] for m in models if m["verified"] is True}
    eq("verified=true 모델 10종", verified_ids, VERIFIED_IDS)
    eq("verified=false 모델 10종", {m["id"] for m in models} - verified_ids, UNVERIFIED_IDS)
    eq("verified 카운터", sum(1 for m in models if m["verified"] is True), 10)

    required = ["id", "category", "brand", "model_name", "type", "verified", "price_note",
                "lump_sum_price", "annual_filter_cost", "rental", "affiliate_cards", "links", "unique_tip"]
    for m in models:
        missing = [k for k in required if k not in m]
        ok(f"{m['id']} 필수 필드", not missing, str(missing))
        eq(f"{m['id']} category", m["category"], "water_purifier")
        for y in ("3y", "5y", "6y"):
            row = m["rental"].get(y)
            ok(f"{m['id']} rental {y} 구조",
               isinstance(row, dict) and set(row.keys()) == {"self", "visit"}
               and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in row.values()),
               str(row))
        cards = m["affiliate_cards"]
        ok(f"{m['id']} 카드 1개 이상", isinstance(cards, list) and len(cards) >= 1)
        if cards:
            c = cards[0]
            eq(f"{m['id']} card_name", c["card_name"], "검증필요")
            eq(f"{m['id']} 카드 금액 0",
               [c["annual_fee"], c["discount_0"], c["discount_300k"], c["discount_700k"]], [0, 0, 0, 0])
        eq(f"{m['id']} links", m["links"], {"rental_cpa": "https://검증필요", "lump_sum_coupang": "https://검증필요"})
        ok(f"{m['id']} unique_tip", isinstance(m["unique_tip"], str) and len(m["unique_tip"].strip()) > 0)
        if m["verified"] is True:
            # 공식몰 확인 모델 — 출처 URL·검증 메모, 일시불가·렌탈료 입력됨
            ok(f"{m['id']} price_note 공식몰 확인 메모", "공식몰 확인" in m["price_note"], m["price_note"])
            ok(f"{m['id']} price_note 출처 URL", "http" in m["price_note"], m["price_note"])
            ok(f"{m['id']} 일시불가 > 0", m["lump_sum_price"] > 0, str(m["lump_sum_price"]))
            fees = [m["rental"][y][mt] for y in ("3y", "5y", "6y") for mt in ("self", "visit")]
            ok(f"{m['id']} 렌탈료 1개 이상 > 0", any(v > 0 for v in fees), str(fees))
        else:
            # 미확인 모델 — 0원 · 검증필요 유지
            eq(f"{m['id']} verified false", m["verified"], False)
            eq(f"{m['id']} price_note", m["price_note"], "검증필요")
            eq(f"{m['id']} 가격 0", [m["lump_sum_price"], m["annual_filter_cost"]], [0, 0])
            for y in ("3y", "5y", "6y"):
                eq(f"{m['id']} rental {y}", m["rental"].get(y), {"self": 0, "visit": 0})
            nums = [v for v in flatten_numbers(m)]
            ok(f"{m['id']} 모든 숫자 0", all(v == 0 for v in nums), str(nums))

    # 미확인(0원) 모델: 실제 데이터로 블로그 스크립트가 크래시하지 않고 '가격 입력 전' 안내
    out_dir = TMP_DIR / "zero_real"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(MODELS_PATH), "--model", "coway-chp-8300r",
         "--template", "A", "--out-dir", str(out_dir), "--quiet"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("실데이터(0원 모델) 스크립트 exit 0", proc.returncode == 0, proc.stderr[-400:])
    if proc.returncode == 0:
        payload = json.loads((out_dir / "post_payload.json").read_text(encoding="utf-8"))
        eq("0원 모델 precalc has_price_data false", payload["precalc"]["has_price_data"], False)
        ok("0원 모델 publish_ready false", payload["meta"]["publish_ready"] is False)
        ok("0원 모델 경고 포함", any("0원" in w or "미검증" in w for w in payload["meta"]["warnings"]))
        ok("0원 모델 본문에 '가격 입력 전' 안내", any("가격 입력 전" in s for s in flatten_strings(payload["sections"])))
        ok("0원 모델 PNG 생성", (out_dir / payload["image_file"]).is_file())

    # 공식몰 확인 모델(코웨이 CHP-7211N): 공식 가격으로 계산·'검증 완료' 표기
    out_dir2 = TMP_DIR / "verified_real"
    proc2 = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(MODELS_PATH), "--model", "coway-chp-7211n",
         "--template", "A", "--out-dir", str(out_dir2), "--quiet"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("실데이터(검증완료 모델) 스크립트 exit 0", proc2.returncode == 0, proc2.stderr[-400:])
    if proc2.returncode == 0:
        payload2 = json.loads((out_dir2 / "post_payload.json").read_text(encoding="utf-8"))
        ok("검증완료 모델 precalc has_price_data true", payload2["precalc"]["has_price_data"] is True)
        eq("검증완료 모델 precalc lump_sum_price", payload2["precalc"]["lump_sum_price"], 1260000)
        eq("검증완료 모델 precalc monthly_fee(5년 방문)", payload2["precalc"]["monthly_fee"], 38900)
        ok("검증완료 모델 publish_ready true", payload2["meta"]["publish_ready"] is True)
        ok("검증완료 모델 미검증 경고 없음", not any("미검증" in w for w in payload2["meta"]["warnings"]),
           str(payload2["meta"]["warnings"]))
        ok("검증완료 모델 링크 미입력 경고 포함",
           any("links." in w and "검증필요" in w for w in payload2["meta"]["warnings"]),
           str(payload2["meta"]["warnings"]))
        ok("검증완료 모델 PNG 생성", (out_dir2 / payload2["image_file"]).is_file())


def flatten_numbers(obj):
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from flatten_numbers(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from flatten_numbers(v)


# ──────────────────────────────────────────────────────────────
# 4) CSV 템플릿 ↔ JSON 동기화
# ──────────────────────────────────────────────────────────────
def test_csv_sync():
    section("4) rental_models_template.csv ↔ JSON 동기화")
    ok("CSV 템플릿 존재", CSV_PATH.is_file())
    header = CSV_PATH.read_text(encoding="utf-8-sig").splitlines()[0].split(",")
    eq("CSV 헤더", header, SYNC.CSV_COLUMNS)

    # CSV로 읽은 모델 == rental_models.json 의 models (완전 왕복)
    data_json, _ = BLOG.load_models(MODELS_PATH)
    data_csv, warnings, blank = SYNC.read_csv_models(CSV_PATH)
    eq("CSV 행 수 20", len(data_csv["models"]), 20)
    eq("CSV → 모델 완전 일치", data_csv["models"], data_json["models"])
    expected_warnings = []
    for mid in sorted(VERIFIED_IDS):
        expected_warnings += [
            f"[{mid}] links.rental_cpa 가 아직 '검증필요' 입니다.",
            f"[{mid}] links.lump_sum_coupang 가 아직 '검증필요' 입니다.",
        ]
    eq("CSV 경고 = 검증완료 모델 링크 미입력 20건", sorted(warnings), sorted(expected_warnings))
    eq("빈 행", blank, 0)

    # --export-csv 왕복 (JSON → CSV → 모델)
    tmp_csv = TMP_DIR / "export_test.csv"
    eq("export_csv 반환값", SYNC.export_csv(MODELS_PATH, tmp_csv), 20)
    data_export, _, _ = SYNC.read_csv_models(tmp_csv)
    eq("export CSV 왕복 일치", data_export["models"], data_json["models"])

    # 값을 채운 CSV → JSON 반영
    rows = list(__import__("csv").DictReader(CSV_PATH.open(encoding="utf-8-sig", newline="")))
    r0 = dict(rows[0])
    r0.update({
        "verified": "true", "price_note": "검증완료",
        "lump_sum_price": "1,200,000", "annual_filter_cost": "150000원",
        "rental_5y_self": "39000", "rental_5y_visit": "49,000",
        "card_annual_fee": "20,000", "discount_300k": "15,000", "discount_700k": "25000",
        "link_rental_cpa": "https://rental-demo.example.org/cpa",
        "link_lump_sum_coupang": "https://rental-demo.example.org/coupang",
    })
    rows[0] = r0
    mod_csv = TMP_DIR / "modified.csv"
    with mod_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = __import__("csv").DictWriter(f, fieldnames=SYNC.CSV_COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    mod_json = TMP_DIR / "modified.json"
    shutil.copy(MODELS_PATH, mod_json)
    rc = SYNC.main(["--csv", str(mod_csv), "--json", str(mod_json)])
    eq("sync main exit 0", rc, 0)
    mod_data = json.loads(mod_json.read_text(encoding="utf-8"))
    m0 = mod_data["models"][0]
    eq("CSV 숫자 파싱(쉼표·원)", m0["lump_sum_price"], 1200000)
    eq("CSV 숫자 파싱(원 suffix)", m0["annual_filter_cost"], 150000)
    eq("CSV rental 파싱", m0["rental"]["5y"], {"self": 39000, "visit": 49000})
    eq("CSV verified 파싱", m0["verified"], True)
    eq("CSV 카드 파싱", m0["affiliate_cards"][0]["discount_300k"], 15000)
    eq("CSV 링크 파싱", m0["links"]["rental_cpa"], "https://rental-demo.example.org/cpa")
    eq("다른 모델은 그대로", mod_data["models"][1], data_json["models"][1])

    # 잘못된 값 → SyncError
    bad_rows = [dict(r) for r in rows]
    bad_rows[1]["lump_sum_price"] = "-100"
    bad_csv = TMP_DIR / "bad_negative.csv"
    with bad_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = __import__("csv").DictWriter(f, fieldnames=SYNC.CSV_COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(bad_rows)
    try:
        SYNC.read_csv_models(bad_csv)
        ok("음수 가격 거부", False, "SyncError 가 나지 않음")
    except SYNC.SyncError as e:
        ok("음수 가격 거부", "음수" in str(e), str(e))

    bad_rows2 = [dict(r) for r in rows]
    bad_rows2[1]["rental_5y_visit"] = "사만원"
    bad_csv2 = TMP_DIR / "bad_text.csv"
    with bad_csv2.open("w", encoding="utf-8-sig", newline="") as f:
        w = __import__("csv").DictWriter(f, fieldnames=SYNC.CSV_COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(bad_rows2)
    try:
        SYNC.read_csv_models(bad_csv2)
        ok("숫자 아닌 값 거부", False, "SyncError 가 나지 않음")
    except SYNC.SyncError as e:
        ok("숫자 아닌 값 거부", "숫자가 아닙니다" in str(e), str(e))

    bad_rows3 = [dict(r) for r in rows]
    bad_rows3[1]["id"] = bad_rows3[0]["id"]
    bad_csv3 = TMP_DIR / "bad_dup.csv"
    with bad_csv3.open("w", encoding="utf-8-sig", newline="") as f:
        w = __import__("csv").DictWriter(f, fieldnames=SYNC.CSV_COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(bad_rows3)
    try:
        SYNC.read_csv_models(bad_csv3)
        ok("중복 id 거부", False, "SyncError 가 나지 않음")
    except SYNC.SyncError as e:
        ok("중복 id 거부", "중복" in str(e), str(e))

    # 원본 rental_models.json 은 이 테스트로 바뀌지 않았어야 함
    after = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    eq("원본 rental_models.json 불변", after, data_json)


# ──────────────────────────────────────────────────────────────
# 5) 블로그 스크립트 CLI — 4가지 템플릿
# ──────────────────────────────────────────────────────────────
ALLOWED_SECTION_TYPES = {"paragraph", "heading", "table", "checkpoint", "quote", "image", "disclaimer"}
TEMPLATE_ARGS = {
    "A": {"card": "0", "gift": "100000", "water": "40000", "manage": "visit", "years": "5"},
    "B": {"card": "300k", "gift": "100000", "water": "0", "manage": "visit", "years": "5"},
    "C": {"card": "0", "gift": "0", "water": "0", "manage": "visit", "years": "5"},
    "D": {"card": "300k", "gift": "100000", "water": "40000", "manage": "visit", "years": "5"},
}
APP_URL = "https://rental-demo.vercel.app"


def run_blog_cli(fixture: Path, template: str, out_dir: Path, **overrides) -> subprocess.CompletedProcess:
    args = {
        "years": "5", "manage": "visit", "card": "0", "gift": "0", "water": "0",
    }
    args.update(TEMPLATE_ARGS.get(template, {}))
    args.update(overrides)
    cmd = [
        sys.executable, str(SCRIPT_PATH),
        "--models", str(fixture),
        "--model", "sample-test-purifier",
        "--template", template,
        "--years", args["years"], "--manage", args["manage"],
        "--card-tier", args["card"], "--cash-gift", args["gift"],
        "--app-url", APP_URL,
        "--out-dir", str(out_dir),
        "--date", "2026-12-29",
        "--sample-label", "SAMPLE · 테스트용 가상 가격",
        "--quiet",
    ]
    if args.get("water") and args["water"] != "0":
        cmd += ["--water-monthly", args["water"]]
    if args.get("extra"):
        cmd += args["extra"]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT))


def validate_payload(tpl: str, out_dir: Path, fixture_model: dict, opts: dict):
    payload = json.loads((out_dir / "post_payload.json").read_text(encoding="utf-8"))
    p = f"[{tpl}]"

    eq(f"{p} template", payload["template"], tpl)
    eq(f"{p} template_name", payload["template_name"], BLOG.TEMPLATE_NAMES[tpl])
    ok(f"{p} 제목 비어있지 않고 ≤100자", 0 < len(payload["title"]) <= 100 and "\n" not in payload["title"], payload["title"][:120])
    ok(f"{p} 제목에 브랜드·모델 포함", fixture_model["brand"] in payload["title"] and "TST-100" in payload["title"])
    tags = payload["tags"]
    ok(f"{p} 태그 12~15개", 12 <= len(tags) <= 15, f"{len(tags)}개: {tags}")
    ok(f"{p} 태그 중복 없음", len(set(tags)) == len(tags))
    ok(f"{p} 태그 길이 ≤30·# 없음", all(0 < len(t) <= 30 and "#" not in t for t in tags))

    sections = payload["sections"]
    ok(f"{p} 섹션 8개 이상", len(sections) >= 8, str(len(sections)))
    ok(f"{p} 최상단 = 표시·광고 고지", sections[0].get("type") == "paragraph" and sections[0].get("text") == BLOG.DISCLOSURE_TOP)
    ok(f"{p} 고지 문구에 표시·광고 + 경제적 이해관계", "표시·광고" in sections[0]["text"] and "경제적 이해관계" in sections[0]["text"])
    ok(f"{p} 고지는 글 전체에서 1회", sum(s.count(BLOG.DISCLOSURE_TOP) for s in flatten_strings(sections)) == 1)
    eq(f"{p} 마지막 섹션 disclaimer", sections[-1].get("type"), "disclaimer")
    ok(f"{p} 마지막 disclaimer == payload.disclaimer", sections[-1].get("text") == payload["disclaimer"])

    types = [s.get("type") for s in sections]
    ok(f"{p} 모든 섹션 type 허용값", all(t in ALLOWED_SECTION_TYPES for t in types), str(types))
    ok(f"{p} 표 포함", types.count("table") >= 1)
    ok(f"{p} 체크포인트 포함", types.count("checkpoint") >= 2)
    ok(f"{p} 이미지 블록 1개", types.count("image") == 1)
    img_blocks = [s for s in sections if s.get("type") == "image"]
    eq(f"{p} 이미지 파일명", img_blocks[0].get("file"), payload["image_file"])
    eq(f"{p} images 목록", payload["images"], [payload["image_file"]])

    url = payload["webapp_link"]
    ok(f"{p} 웹앱 링크가 앱 URL 로 시작", url.startswith(APP_URL), url)
    ok(f"{p} 웹앱 링크에 model/years/manage/card 쿼리", all(k in url for k in ["model=sample-test-purifier", f"years={opts['years']}", f"manage={opts['manage']}", f"card={opts['card']}"]), url)
    ok(f"{p} link_count == 1", payload["link_count"] == 1)
    actual_count = sum(s.count(url) for s in flatten_strings(sections))
    eq(f"{p} 본문 내 링크 실제 등장 횟수 1", actual_count, 1)
    containing = [i for i, s in enumerate(sections) if url in " ".join(flatten_strings(s))]
    eq(f"{p} 링크는 정확히 한 섹션에만", len(containing), 1)
    ok(f"{p} 링크가 제목·태그에는 없음", url not in payload["title"] and url not in " ".join(tags))

    # 선계산 일치
    expected_precalc = BLOG.calc_comparison(
        fixture_model, opts["years"], opts["manage"], opts["card"], int(opts["gift"]), int(opts["water"])
    )
    eq(f"{p} precalc == calc_comparison", payload["precalc"], expected_precalc)
    cond = payload["conditions"]
    eq(f"{p} conditions", [cond["years"], cond["manage"], cond["card_tier"], cond["cash_gift"], cond["water_monthly"]],
       [int(opts["years"]), opts["manage"], opts["card"], int(opts["gift"]), int(opts["water"])])
    eq(f"{p} card matrix 3줄", [r["tierKey"] for r in payload["precalc_card_matrix"]], ["0", "300k", "700k"])
    eq(f"{p} years matrix 3줄", [r["years"] for r in payload["precalc_years_matrix"]], [3, 5, 6])

    # unique_tip 주입
    all_text = " ".join(flatten_strings(sections))
    ok(f"{p} unique_tip 본문 주입", fixture_model["unique_tip"] in all_text)

    # 미검증 모델 → 경고 + 검증 전 disclaimer
    ok(f"{p} 미검증 경고", any("미검증" in w for w in payload["meta"]["warnings"]))
    ok(f"{p} publish_ready false", payload["meta"]["publish_ready"] is False)
    ok(f"{p} disclaimer 에 검증 전 안내", "검증 전" in payload["disclaimer"])
    eq(f"{p} model.verified false", payload["model"]["verified"], False)

    # 본문 분량 (정보형 글 최소 길이)
    ok(f"{p} 본문 텍스트 800자 이상", len(all_text) >= 800, f"{len(all_text)}자")

    # PNG 검수
    png_path = out_dir / payload["image_file"]
    ok(f"{p} PNG 존재", png_path.is_file())
    if png_path.is_file():
        size_kb = png_path.stat().st_size / 1024
        ok(f"{p} PNG 30KB 이상", size_kb > 30, f"{size_kb:.1f}KB")
        with Image.open(png_path) as im:
            im.load()
            ok(f"{p} PNG 정상 디코딩 RGB·폭 1000", im.format == "PNG" and im.mode == "RGB" and im.width == 1000, f"{im.format} {im.mode} {im.size}")
            ok(f"{p} PNG 높이 1000 이상", im.height >= 1000, str(im.size))
            small = im.resize((120, 120)).convert("RGB")
            colors = small.getcolors(maxcolors=120 * 120)
            ok(f"{p} PNG 색상 25종 이상 (빈 이미지 아님)", len(colors) >= 25, str(len(colors)))
            px = im.load()
            header = px[20, 20]
            ok(f"{p} 헤더 틸 색상", header[1] > 90 and header[0] < 60, str(header))
            # 본문 영역 흰색 비율이 대부분인지(깨진 덩어리 방지)
            crop = im.crop((0, 260, im.width, im.height)).resize((100, 100)).convert("L")
            bright = sum(1 for v in crop.tobytes() if v > 235)
            ok(f"{p} 본문 흰 배경 비율 50~99%", 0.5 <= bright / 10000 <= 0.995, f"{bright / 100:.1f}%")
        ok(f"{p} PNG 깨짐 없음 (verify)", verify_png(png_path))

    return payload


def verify_png(path: Path) -> bool:
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except Exception:
        return False


def test_blog_templates(fixture: Path, verified_fixture: Path):
    section("5) blog_precalc_and_card.py — 4가지 템플릿 + 옵션")
    fixture_model = json.loads(fixture.read_text(encoding="utf-8"))["models"][0]
    payloads = {}
    for tpl in ("A", "B", "C", "D"):
        out_dir = TMP_DIR / f"tpl_{tpl}"
        proc = run_blog_cli(fixture, tpl, out_dir)
        ok(f"[{tpl}] CLI exit 0", proc.returncode == 0, proc.stderr[-500:])
        if proc.returncode != 0:
            continue
        args = dict(TEMPLATE_ARGS[tpl])
        opts = {"years": int(args["years"]), "manage": args["manage"], "card": args["card"],
                "gift": args["gift"], "water": args["water"]}
        payloads[tpl] = validate_payload(tpl, out_dir, fixture_model, opts)

    # 템플릿별 특징 검증
    if "A" in payloads:
        a = payloads["A"]
        text = " ".join(flatten_strings(a["sections"]))
        ok("[A] 템플릿 특징: 3/5/6년 약정별 비교표", "약정기간을 3년·5년·6년" in text and "약정기간만 바꿔 계산한 표" in text)
        years_tbl = [s for s in a["sections"] if s.get("type") == "table" and s["headers"][0] == "약정"][0]
        eq("[A] 약정 표 3행", len(years_tbl["rows"]), 3)
        ok("[A] 일시불 총액 1,590,000원", "1,590,000원" in text)
        ok("[A] 렌탈 총액 2,000,000원 (사은품 10만 반영)", "2,000,000원" in text)
        ok("[A] 손익분기 34개월", "2년 10개월 (34개월)" in text)
        eq("[A] verdict = lump_sum", a["precalc"]["winner"], "lump_sum")
        ok("[A] PNG 파일명", (TMP_DIR / "tpl_A" / "card_sample-test-purifier_A.png").is_file())
    if "B" in payloads:
        b = payloads["B"]
        text = " ".join(flatten_strings(b["sections"]))
        ok("[B] 템플릿 특징: 제휴카드 실적별 비교", "제휴카드 실적별 즉시 비교" in text)
        mt = [s for s in b["sections"] if s.get("type") == "table" and "전월 실적" in s["headers"]][0]
        eq("[B] 카드 표 3행", len(mt["rows"]), 3)
        ok("[B] 실적 미달 경고 문구", "실적을 못 채우면" in text)
        ok("[B] 30만·70만 순혜택", "순혜택" in text)
        eq("[B] verdict = rental (카드 30만)", b["precalc"]["winner"], "rental")
        ok("[B] 렌탈 1,200,000원", "1,200,000원" in text)
    if "C" in payloads:
        c = payloads["C"]
        text = " ".join(flatten_strings(c["sections"]))
        ok("[C] 템플릿 특징: 자가 vs 방문", "자가관리 vs 방문관리" in text)
        mt = [s for s in c["sections"] if s.get("type") == "table" and s["headers"][0] == "약정"][0]
        eq("[C] 자가 vs 방문 표 3행", len(mt["rows"]), 3)
        eq("[C] 5년 자가 행", mt["rows"][1][1:], ["29,000원/월", "35,000원/월", "6,000원", "360,000원"])
        ok("[C] 카드 미사용 기준 안내", "카드 미사용 기준" in text)
        ok("[C] 방문 체크포인트", "방문 주기" in text)
    if "D" in payloads:
        d = payloads["D"]
        text = " ".join(flatten_strings(d["sections"]))
        ok("[D] 템플릿 특징: 생수 vs 정수기", "생수값" in text and "생수 구매" in text)
        mt = [s for s in d["sections"] if s.get("type") == "table" and "생수 대비" in s["headers"]][0]
        eq("[D] 생수 표 3행", len(mt["rows"]), 3)
        ok("[D] 생수 60개월 2,400,000원", "2,400,000원" in text)
        ok("[D] 생수 대비 절약 계산", "810,000원 절약" in text and "1,200,000원 절약" in text)
        ok("[D] 회수 개월 안내", "회수" in text)
        ok("[D] 카드 30만 기준 렌탈 총액 1,200,000원", "1,200,000원" in text)
        eq("[D] precalc water_total", d["precalc"]["water_total"], 2400000)

    if len(payloads) == 4:
        titles = [p["title"] for p in payloads.values()]
        eq("4개 템플릿 제목 모두 다름", len(set(titles)), 4)

    # 템플릿 D: --water-monthly 생략 → 기본 가정 40,000원 적용 + 경고
    out_d0 = TMP_DIR / "tpl_D_default"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(fixture), "--model", "sample-test-purifier",
         "--template", "D", "--app-url", APP_URL, "--out-dir", str(out_d0), "--date", "2026-12-29", "--quiet"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("[D-default] exit 0", proc.returncode == 0, proc.stderr[-300:])
    if proc.returncode == 0:
        p = json.loads((out_d0 / "post_payload.json").read_text(encoding="utf-8"))
        eq("[D-default] water_monthly 40000", p["conditions"]["water_monthly"], 40000)
        ok("[D-default] 기본 가정 경고", any("기본 가정" in w for w in p["meta"]["warnings"]))

    # --template auto
    out_auto = TMP_DIR / "tpl_auto"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(fixture), "--model", "sample-test-purifier",
         "--template", "auto", "--app-url", APP_URL, "--out-dir", str(out_auto), "--date", "2026-12-29", "--quiet"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("[auto] exit 0", proc.returncode == 0, proc.stderr[-300:])
    if proc.returncode == 0:
        p = json.loads((out_auto / "post_payload.json").read_text(encoding="utf-8"))
        ok("[auto] A~D 중 하나 선택", p["template"] in ("A", "B", "C", "D"), p["template"])
        # 같은 날짜·모델이면 항상 같은 템플릿 (결정적)
        out_auto2 = TMP_DIR / "tpl_auto2"
        subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--models", str(fixture), "--model", "sample-test-purifier",
             "--template", "auto", "--app-url", APP_URL, "--out-dir", str(out_auto2), "--date", "2026-12-29", "--quiet"],
            capture_output=True, text=True, cwd=str(PROJECT_ROOT),
        )
        p2 = json.loads((out_auto2 / "post_payload.json").read_text(encoding="utf-8"))
        eq("[auto] 결정적 선택", p2["template"], p["template"])

    # 검증 완료 모델 (verified=true) → publish_ready true, 검증 전 안내 없음
    out_v = TMP_DIR / "tpl_verified"
    proc = run_blog_cli(verified_fixture, "A", out_v)
    ok("[verified] exit 0", proc.returncode == 0, proc.stderr[-300:])
    if proc.returncode == 0:
        p = json.loads((out_v / "post_payload.json").read_text(encoding="utf-8"))
        ok("[verified] publish_ready true", p["meta"]["publish_ready"] is True, str(p["meta"]))
        ok("[verified] 미검증 경고 없음", not any("미검증" in w for w in p["meta"]["warnings"]))
        ok("[verified] disclaimer 에 검증 전 없음", "검증 전" not in p["disclaimer"])
        eq("[verified] model.verified true", p["model"]["verified"], True)

    # --app-url 기본값은 실제 GitHub Pages 주소 — 자리표시자 경고 없음
    eq("[app-url 기본값] GitHub Pages 주소", BLOG.DEFAULT_APP_URL, "https://kjs77952427-max.github.io/rental-compare")
    out_def = TMP_DIR / "tpl_default_url"
    subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(fixture), "--model", "sample-test-purifier",
         "--template", "C", "--out-dir", str(out_def), "--date", "2026-12-29", "--quiet"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    p = json.loads((out_def / "post_payload.json").read_text(encoding="utf-8"))
    ok("[app-url 기본값] 링크가 GitHub Pages 로 시작", p["webapp_link"].startswith("https://kjs77952427-max.github.io/rental-compare?"), p["webapp_link"])
    ok("[app-url 기본값] 자리표시자 경고 없음", not any("웹앱 주소" in w for w in p["meta"]["warnings"]), str(p["meta"]["warnings"]))

    # --app-url 에 자리표시자(example.com)를 주면 경고
    out_ph = TMP_DIR / "tpl_placeholder_url"
    subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(fixture), "--model", "sample-test-purifier",
         "--template", "C", "--app-url", "https://example.com/rental-compare",
         "--out-dir", str(out_ph), "--date", "2026-12-29", "--quiet"],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    p = json.loads((out_ph / "post_payload.json").read_text(encoding="utf-8"))
    ok("[app-url 자리표시자] 경고", any("웹앱 주소가 자리표시자" in w for w in p["meta"]["warnings"]), str(p["meta"]["warnings"]))

    # --list-models (실데이터) · 잘못된 모델 id
    proc = subprocess.run([sys.executable, str(SCRIPT_PATH), "--list-models"], capture_output=True, text=True, cwd=str(PROJECT_ROOT))
    ok("--list-models exit 0 · 20줄", proc.returncode == 0 and len([l for l in proc.stdout.splitlines() if l.strip()]) == 20)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--model", "no-such-model", "--out-dir", str(TMP_DIR / "none")],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("없는 모델 id → exit 1", proc.returncode == 1)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--models", str(fixture), "--template", "Z", "--out-dir", str(TMP_DIR / "bad_tpl")],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT),
    )
    ok("잘못된 템플릿 → exit 1", proc.returncode == 1)

    # 미리보기 복사
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    copied = []
    for tpl in ("A", "B", "D"):
        src = TMP_DIR / f"tpl_{tpl}" / f"card_sample-test-purifier_{tpl}.png"
        if src.is_file():
            dst = PREVIEW_DIR / f"blog_card_preview_SAMPLE_{tpl}.png"
            shutil.copy(src, dst)
            copied.append(dst)
        src_json = TMP_DIR / f"tpl_{tpl}" / "post_payload.json"
        if src_json.is_file():
            shutil.copy(src_json, PREVIEW_DIR / f"post_payload_SAMPLE_{tpl}.json")
    ok("미리보기 PNG 복사 (A/B/D)", len(copied) == 3, str(copied))
    print("   preview →", ", ".join(str(p.relative_to(PROJECT_ROOT)) for p in copied))


# ──────────────────────────────────────────────────────────────
def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    keep = "--keep-tmp" in argv

    if TMP_DIR.exists():
        shutil.rmtree(TMP_DIR)
    TMP_DIR.mkdir(parents=True)

    models_hash_before = hashlib.sha256(MODELS_PATH.read_bytes()).hexdigest()
    csv_hash_before = hashlib.sha256(CSV_PATH.read_bytes()).hexdigest()

    node_bin = find_node()
    print("node:", node_bin)

    fixture = TMP_DIR / "fixture_sample_TEST_ONLY.json"
    fixture.write_text(json.dumps(make_fixture(False), ensure_ascii=False, indent=2), encoding="utf-8")
    verified_fixture = TMP_DIR / "fixture_verified_TEST_ONLY.json"
    verified_fixture.write_text(json.dumps(make_fixture(True), ensure_ascii=False, indent=2), encoding="utf-8")

    test_python_unit()
    test_cross_check(node_bin)
    test_real_data()
    test_csv_sync()
    test_blog_templates(fixture, verified_fixture)

    section("원본 파일 불변 확인")
    eq("rental_models.json 불변", hashlib.sha256(MODELS_PATH.read_bytes()).hexdigest(), models_hash_before)
    eq("rental_models_template.csv 불변", hashlib.sha256(CSV_PATH.read_bytes()).hexdigest(), csv_hash_before)

    if not keep:
        shutil.rmtree(TMP_DIR, ignore_errors=True)

    print("\n────────────────────────────────────────")
    print(f"결과: {passed} passed, {failed} failed")
    if failed:
        print("실패 목록:")
        for f in failures:
            print("  ✗ " + f)
        return 1
    print("✅ Python 검증 스위트 전부 통과")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
