#!/usr/bin/env python3
"""rental_models_template.csv → rental_models.json 동기화 스크립트.

엑셀/구글 시트에서 `rental_models_template.csv` 의 숫자 칸만 채운 뒤 실행하면
`rental_models.json` 이 그대로 갱신됩니다. (서버·DB 없음, 로컬 파일만 사용)

사용 예:
    python3 scripts/sync_csv_to_json.py                 # CSV → JSON 반영
    python3 scripts/sync_csv_to_json.py --dry-run       # 검증만 하고 미리보기
    python3 scripts/sync_csv_to_json.py --export-csv    # JSON → CSV 템플릿 다시 뽑기

CSV 열(헤더) 순서는 바꾸지 말고 그대로 두세요. 숫자 칸은 쉼표·'원'·공백을 허용합니다.
빈 숫자 칸은 0으로 처리합니다.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = PROJECT_ROOT / "rental_models_template.csv"
DEFAULT_JSON = PROJECT_ROOT / "rental_models.json"

YEARS = ("3", "5", "6")
MANAGE = ("self", "visit")

CSV_COLUMNS = [
    "id",
    "category",
    "brand",
    "model_name",
    "type",
    "verified",
    "price_note",
    "lump_sum_price",
    "annual_filter_cost",
    "rental_3y_self",
    "rental_3y_visit",
    "rental_5y_self",
    "rental_5y_visit",
    "rental_6y_self",
    "rental_6y_visit",
    "card_name",
    "card_annual_fee",
    "discount_0",
    "discount_300k",
    "discount_700k",
    "link_rental_cpa",
    "link_lump_sum_coupang",
    "unique_tip",
]

REQUIRED_TEXT = ["id", "brand", "model_name"]


class SyncError(Exception):
    """CSV 검증 실패 등 사용자가 고쳐야 하는 오류."""


def parse_bool(value: object, where: str) -> bool:
    text = str(value if value is not None else "").strip().lower()
    if text in ("true", "1", "y", "yes", "t", "예", "검증완료", "o", "ㅇ"):
        return True
    if text in ("false", "0", "n", "no", "f", "", "아니오", "검증필요", "x"):
        return False
    raise SyncError(f"{where}: verified 값은 true/false 로 적어 주세요 (받은 값: {value!r})")


def parse_int(value: object, where: str) -> int:
    """음수가 아닌 정수(원). 쉼표·공백·'원' 허용. 빈 값은 0."""
    if value is None:
        return 0
    if isinstance(value, bool):
        raise SyncError(f"{where}: 숫자 칸에 true/false 가 들어 있습니다")
    if isinstance(value, (int, float)):
        n = float(value)
    else:
        text = str(value).strip()
        for junk in (",", " ", "\u00a0", "원", "₩"):
            text = text.replace(junk, "")
        if text == "" or text == "-":
            return 0
        try:
            n = float(text)
        except ValueError:
            raise SyncError(f"{where}: 숫자가 아닙니다 (받은 값: {value!r})") from None
    if n != n or n in (float("inf"), float("-inf")):
        raise SyncError(f"{where}: 올바른 숫자가 아닙니다 (받은 값: {value!r})")
    if n < 0:
        raise SyncError(f"{where}: 음수는 넣을 수 없습니다 (받은 값: {value!r})")
    if abs(n - round(n)) > 1e-9:
        raise SyncError(f"{where}: 원 단위 정수로 적어 주세요 (받은 값: {value!r})")
    return int(round(n))


def clean_text(value: object) -> str:
    return str(value if value is not None else "").strip()


def row_to_model(row: dict, row_no: int) -> dict:
    where_base = f"CSV {row_no}행"
    mid = clean_text(row.get("id"))
    where = f"{where_base}({mid or 'id 없음'})"
    for col in REQUIRED_TEXT:
        if not clean_text(row.get(col)):
            raise SyncError(f"{where}: '{col}' 값이 비어 있습니다")

    verified = parse_bool(row.get("verified"), f"{where}.verified")
    price_note_raw = clean_text(row.get("price_note"))
    price_note = price_note_raw if price_note_raw else ("검증완료" if verified else "검증필요")

    def money(col: str) -> int:
        return parse_int(row.get(col), f"{where}.{col}")

    rental = {}
    for y in YEARS:
        rental[f"{y}y"] = {
            "self": money(f"rental_{y}y_self"),
            "visit": money(f"rental_{y}y_visit"),
        }

    card_name = clean_text(row.get("card_name")) or "검증필요"
    links = {
        "rental_cpa": clean_text(row.get("link_rental_cpa")) or "https://검증필요",
        "lump_sum_coupang": clean_text(row.get("link_lump_sum_coupang")) or "https://검증필요",
    }

    model = {
        "id": mid,
        "category": clean_text(row.get("category")) or "water_purifier",
        "brand": clean_text(row.get("brand")),
        "model_name": clean_text(row.get("model_name")),
        "type": clean_text(row.get("type")),
        "verified": verified,
        "price_note": price_note,
        "lump_sum_price": money("lump_sum_price"),
        "annual_filter_cost": money("annual_filter_cost"),
        "rental": rental,
        "affiliate_cards": [
            {
                "card_name": card_name,
                "annual_fee": money("card_annual_fee"),
                "discount_0": money("discount_0"),
                "discount_300k": money("discount_300k"),
                "discount_700k": money("discount_700k"),
            }
        ],
        "links": links,
        "unique_tip": clean_text(row.get("unique_tip")),
    }
    return model


def collect_warnings(models: list) -> list:
    warnings = []
    for m in models:
        fees = [m["rental"][f"{y}y"][mt] for y in YEARS for mt in MANAGE]
        any_price = any(
            [m["lump_sum_price"], m["annual_filter_cost"], *fees,
             m["affiliate_cards"][0]["annual_fee"],
             m["affiliate_cards"][0]["discount_300k"],
             m["affiliate_cards"][0]["discount_700k"]]
        )
        if m["verified"] and not any_price:
            warnings.append(f"[{m['id']}] verified=true 인데 가격이 전부 0원입니다.")
        if not m["verified"] and any_price:
            warnings.append(
                f"[{m['id']}] 가격이 입력됐는데 verified=false 입니다 — 공식몰 확인 후 true로 바꾸세요."
            )
        if m["verified"] and (m["lump_sum_price"] == 0 or all(v == 0 for v in fees)):
            warnings.append(
                f"[{m['id']}] verified=true 지만 일시불가 또는 렌탈료 한쪽이 0원입니다."
            )
        for key, url in m["links"].items():
            if not (url.startswith("http://") or url.startswith("https://")) or "검증필요" in url:
                if m["verified"]:
                    warnings.append(f"[{m['id']}] links.{key} 가 아직 '검증필요' 입니다.")
    return warnings


def read_csv_models(csv_path: Path) -> tuple[dict, list, list]:
    """CSV를 읽어 (data, warnings, blank_rows) 반환."""
    if not csv_path.is_file():
        raise SyncError(f"CSV 파일을 찾을 수 없습니다: {csv_path}")
    warnings: list = []
    models: list = []
    seen_ids: dict = {}
    blank_rows = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise SyncError("CSV 헤더가 비어 있습니다.")
        fields = [clean_text(x) for x in reader.fieldnames]
        missing = [c for c in CSV_COLUMNS if c not in fields]
        if missing:
            raise SyncError(
                "CSV 헤더에 빠진 열이 있습니다: " + ", ".join(missing) +
                "\n  ※ --export-csv 로 템플릿을 다시 뽑아 사용하세요."
            )
        for idx, raw in enumerate(reader, start=2):  # 1행은 헤더
            row = {clean_text(k): v for k, v in raw.items() if k is not None}
            if not any(clean_text(v) for v in row.values()):
                blank_rows += 1
                continue
            if None in raw:  # 헤더보다 칸이 많은 행(초과 칸은 무시)
                warnings.append(f"CSV {idx}행: 열이 헤더보다 많아 초과 칸을 무시했습니다.")
            model = row_to_model(row, idx)
            if model["id"] in seen_ids:
                raise SyncError(
                    f"CSV {idx}행: id '{model['id']}' 가 {seen_ids[model['id']]}행과 중복됩니다."
                )
            seen_ids[model["id"]] = idx
            models.append(model)
    if not models:
        raise SyncError("CSV에 모델 행이 하나도 없습니다.")

    # 기존 JSON 메타(description / schema_version / updated_at)는 유지
    data = {
        "schema_version": "1.0",
        "description": "정수기 일시불 vs 렌탈 실총액 비교 데이터. 초기 가격은 전부 0원(검증필요)이며, 공식몰에서 확인한 값만 입력하세요.",
        "updated_at": None,
        "models": models,
    }
    warnings.extend(collect_warnings(models))
    return data, warnings, blank_rows


def rows_from_json(json_path: Path) -> list:
    if not json_path.is_file():
        raise SyncError(f"JSON 파일을 찾을 수 없습니다: {json_path}")
    data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, list) or not models:
        raise SyncError("JSON에 models 목록이 없습니다.")
    rows = []
    for m in models:
        card = (m.get("affiliate_cards") or [{}])[0]
        rental = m.get("rental") or {}
        links = m.get("links") or {}
        row = {
            "id": m.get("id", ""),
            "category": m.get("category", "water_purifier"),
            "brand": m.get("brand", ""),
            "model_name": m.get("model_name", ""),
            "type": m.get("type", ""),
            "verified": "true" if m.get("verified") else "false",
            "price_note": m.get("price_note", "검증필요"),
            "lump_sum_price": m.get("lump_sum_price", 0),
            "annual_filter_cost": m.get("annual_filter_cost", 0),
        }
        for y in YEARS:
            row[f"rental_{y}y_self"] = (rental.get(f"{y}y") or {}).get("self", 0)
            row[f"rental_{y}y_visit"] = (rental.get(f"{y}y") or {}).get("visit", 0)
        row["card_name"] = card.get("card_name", "검증필요")
        row["card_annual_fee"] = card.get("annual_fee", 0)
        row["discount_0"] = card.get("discount_0", 0)
        row["discount_300k"] = card.get("discount_300k", 0)
        row["discount_700k"] = card.get("discount_700k", 0)
        row["link_rental_cpa"] = links.get("rental_cpa", "https://검증필요")
        row["link_lump_sum_coupang"] = links.get("lump_sum_coupang", "https://검증필요")
        row["unique_tip"] = m.get("unique_tip", "")
        rows.append(row)
    return rows


def export_csv(json_path: Path, csv_path: Path) -> int:
    rows = rows_from_json(json_path)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\r\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in CSV_COLUMNS})
    return len(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="rental_models CSV ↔ JSON 동기화")
    ap.add_argument("--csv", default=str(DEFAULT_CSV), help="CSV 경로 (기본: rental_models_template.csv)")
    ap.add_argument("--json", default=str(DEFAULT_JSON), help="JSON 경로 (기본: rental_models.json)")
    ap.add_argument("--dry-run", action="store_true", help="JSON에 쓰지 않고 검증·미리보기만")
    ap.add_argument("--export-csv", action="store_true", help="JSON → CSV 템플릿 새로 내보내기")
    args = ap.parse_args(argv)

    csv_path = Path(args.csv)
    json_path = Path(args.json)

    try:
        if args.export_csv:
            n = export_csv(json_path, csv_path)
            print(f"✅ CSV 템플릿 내보내기 완료: {csv_path} ({n}개 모델)")
            return 0

        data, warnings, blank = read_csv_models(csv_path)
        models = data["models"]
        verified_n = sum(1 for m in models if m["verified"])
        print(f"모델 {len(models)}개 · verified=true {verified_n}개 · 빈 행 {blank}개 무시")
        if warnings:
            print(f"⚠️ 경고 {len(warnings)}건:")
            for w in warnings[:40]:
                print("   -", w)
            if len(warnings) > 40:
                print(f"   ... 외 {len(warnings) - 40}건")
        if args.dry_run:
            print("(--dry-run: JSON 파일은 쓰지 않았습니다)")
            return 0
        tmp = json_path.with_suffix(json_path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        tmp.replace(json_path)
        print(f"✅ JSON 갱신 완료: {json_path}")
        return 0
    except SyncError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as e:
        print(f"❌ JSON 형식 오류: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
