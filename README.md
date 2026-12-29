# 💧 정수기 일시불 vs 렌탈 실총액 비교기 (MVP)

가전 렌탈(1차: 정수기 20종)의 **일시불 구매 총액**과 **렌탈 실총액**을 같은 조건에서 비교하는
**순수 정적 웹앱** + **네이버 블로그 선계산·비교표 PNG·글 payload 생성기**입니다.

- **서버 · DB · 로그인 · 개인정보 수집 0** — HTML/CSS/JS + `rental_models.json` 1파일. 계산은 전부 브라우저 안에서.
- **가격 임의 생성 금지** — 공식몰에서 확인한 숫자만 넣습니다. 2026-12-29 기준 제조사 공식몰·고객센터 제품정보에서 확인한 **10종**은 `verified: true`로 일시불가·월 렌탈료(정상가 기준)가 입력되어 있고(출처 URL·프로모션 메모는 `price_note`), 확인하지 못한 **10종**은 0원·`verified: false`·`price_note: "검증필요"`입니다. 제휴 링크(`rental_cpa`·`lump_sum_coupang`)는 아직 전부 `"https://검증필요"`(미입력)입니다.
- **현금 사은품** — 고정값 없이 슬라이더(0 ~ 50만 원, 1만 원 단위, 기본 0)로 사용자가 조절.
- **양방향 분기 CTA** — 렌탈 유리 → `렌탈 상담·혜택 확인` / 일시불 유리 → `일시불 최저가 확인`.
  제휴 링크(`links.*`)가 아직 `"https://검증필요"`(미입력)이면, 유리한 쪽 버튼은 **제조사 공식몰 제품 페이지**로 연결되고
  다른 쪽 버튼은 `준비 중` 안내로 표시됩니다. 제휴 링크를 입력하면 해당 링크로 자동 전환됩니다.
  `"링크 입력 전"` 같은 개발자용 문구는 화면에 나오지 않습니다.
- **첫 화면(390×844) 구성** — 헤더(`살림계산기 · 정수기 실총액 비교` + `공식몰 기준 2026.12` 칩) → 인기 모델 빠른 선택 칩 + 모델 드롭다운 →
  **결과 히어로 카드(판정·가로 비교 막대·총액·버튼)** → 조건 조절 → 상세 내역 → 카드 실적표 → 주의사항 → 공식몰 기준 출처·제휴 고지.
  스크롤하지 않아도 첫 화면에서 어느 쪽이 얼마나 저렴한지 바로 보입니다.
- **일반 방문자 화면에는 공식몰 확인(`verified:true`) 10종만 노출** — 미확인·단종 10종은 `rental_models.json`에 보존되어 있고
  `?all=1` 일 때만 목록에 나옵니다. `🧪 테스트 입력` 아코디언과 미검증 경고 배너는 `?test=1` 또는 `?admin=1` 에서만 표시됩니다.
- **미운영 조건 안내** — 모델이 운영하지 않는 약정·관리 조합(예: LG듀얼 3년, 방문관리 전용 모델의 자가관리)은 버튼에 `미운영`으로 표시되고,
  선택하면 0원 기준으로 잘못 판정하지 않고 `조건 확인 필요` 안내로 멈춥니다.
- **추가 개선 2종** —
  1. **우리 집 생수 월 지출 비교 토글** (안 마심 / 1~2인 월 2만 / 3~4인 월 4만 / 직접 입력) → 약정기간 생수 지출 총액을 참고선·막대로 비교
  2. **제휴카드 실적 미달 → 0원 재계산 스위치** + **실적별(미사용·실적 미달 0원 / 30만 / 70만) 즉시 비교표**

---

## 1. 폴더 구성

```
rental-compare/
├── index.html                    화면 (진입점)
├── styles.css                    모바일 우선(390px 기준) 스타일
├── calc.js                       계산 코어 — 브라우저(window.RentalCalc) + Node(require) 공용
├── app.js                        UI 로직 (rental_models.json fetch → 렌더)
├── rental_models.json            모델 20개 데이터 (2026-12-29 공식몰 확인 10종 verified:true · 미확인 10종 0원)
├── official_rental_rates.json    공식몰 렌탈료 조사 원본 (2026-12-29 · 출처 URL·프로모션·불일치 메모)
├── rental_models_template.csv    엑셀/구글시트 편집용 시트 (utf-8-sig · BOM)
├── 1_패키지_설치.bat             Windows 더블클릭: Pillow 설치
├── 2_웹앱_로컬열기.bat           Windows 더블클릭: 로컬 서버 실행 + 브라우저 열기
├── 3_CSV가격_반영하기.bat        Windows 더블클릭: CSV → JSON 반영
├── 4_블로그_카드_생성.bat        Windows 더블클릭: 비교표 PNG + post_payload.json 생성
├── scripts/
│   ├── sync_csv_to_json.py       CSV → JSON 동기화 / JSON → CSV 템플릿 export
│   └── blog_precalc_and_card.py  블로그 선계산 + 비교표 PNG + post_payload.json 생성
├── tests/
│   ├── cases.json                테스트 전용 가상 케이스 26개 (실제 가격 아님)
│   ├── test_calc.mjs             calc.js 단위 테스트 (Node)
│   ├── test_blog_and_cross.py    Python 단위 + JS↔Python 교차검증 + CSV + 4템플릿/PNG 검증
│   ├── test_webapp.py            브라우저 E2E (Playwright · 선택)
│   └── preview/                  샘플 미리보기 (가상 가격 · SAMPLE 표시)
└── README.md
```

배포에 필요한 파일은 루트의 `index.html`, `styles.css`, `calc.js`, `app.js`, `rental_models.json` 5개뿐입니다.
(`scripts/`, `tests/` 는 배포해도 무해하지만 빼도 됩니다.)

---

## 2. 로컬에서 1초 만에 열기

```bash
cd projects/rental-compare
python3 -m http.server 8080
# 브라우저에서 http://localhost:8080 접속 (모바일 크기 390px 권장)
```

> `index.html` 을 파일 더블클릭(`file://`)으로 열면 브라우저가 `fetch('rental_models.json')` 을 막아
> "데이터를 불러오지 못했어요" 배너가 뜹니다. 로컬 서버나 배포 주소로 여세요.
>
> **URL 모드 파라미터** — `?all=1`(미확인 포함 20종 노출) · `?test=1` 또는 `?admin=1`(🧪 테스트 입력·미검증 배너·개발 메타 표시).
> 일반 방문자 화면에서는 세 가지 모두 숨겨져 있고, 공식몰 확인 10종만 보입니다.

### Windows PC — 명령어 없이 `.bat` 더블클릭

순서대로 더블클릭하면 됩니다. (파이썬이 없으면 1번이 `winget install Python.Python.3.12` 명령을 안내합니다)

| 파일 | 하는 일 |
|---|---|
| `1_패키지_설치.bat` | `python -m pip install pillow` 로 이미지 생성 패키지 설치 |
| `2_웹앱_로컬열기.bat` | `http://localhost:8000` 브라우저로 열고 로컬 서버 실행 (창을 닫으면 종료) |
| `3_CSV가격_반영하기.bat` | `scripts\sync_csv_to_json.py` 실행 → `rental_models_template.csv` 내용을 `rental_models.json` 에 반영 |
| `4_블로그_카드_생성.bat` | `scripts\blog_precalc_and_card.py` 실행 → `output\날짜_모델_템플릿\` 에 PNG·JSON 생성 후 폴더 열기 |

---

## 3. 1분 배포 (GitHub Pages / Vercel / Cloudflare Pages)

### GitHub Pages (현재 배포 주소)

`main` 브랜치를 `kjs77952427-max/rental-compare` 에 푸시하면 GitHub Pages 에 자동 반영됩니다.

- 주소: **https://kjs77952427-max.github.io/rental-compare**
- 블로그 생성기(`blog_precalc_and_card.py`)의 `--app-url` 기본값이 이 주소라서, 따로 지정하지 않아도 글 속 링크가 이 계산기로 연결됩니다.

### Vercel (CLI)

```bash
cd projects/rental-compare
npx vercel login          # 최초 1회
npx vercel --prod         # 질문에서 Framework Preset: Other, Output Directory: ./
```

또는 GitHub에 올린 뒤 Vercel → **Add New → Project → Import** (Build Command 없음, Output Directory `./`).

### Cloudflare Pages (폴더 업로드)

Cloudflare 대시보드 → **Workers & Pages → Create → Pages → Direct Upload** →
이 폴더(`rental-compare/`)를 그대로 드래그 → Deploy. 빌드 명령·출력 폴더 설정 없음.

다른 곳에 배포해 받은 주소(예: `https://rental-compare.vercel.app`)를 쓰려면 블로그 스크립트의 `--app-url` 에 넣으세요.
글 속 링크가 그대로 이 계산기로 연결됩니다. (URL 쿼리로 조건이 자동 세팅됩니다:
`?model=…&years=5&manage=visit&card=300k&gift=100000&water=40000`)

---

## 4. 가격 입력 방법 (공식몰 확인 후)

### 방법 A — CSV(엑셀/구글시트) 편집 → 자동 반영 (권장)

1. `rental_models_template.csv` 를 엑셀 또는 구글 시트에서 연다.
2. 각 모델 행의 숫자 칸을 **공식몰에서 확인한 값**으로 채운다. (쉼표·`원`·공백 허용, 빈 칸은 0)
3. 확인을 마친 모델은 `verified` 를 `true`, `price_note` 는 `검증완료` 로 바꾼다.
4. `link_rental_cpa`(렌탈 CPA 제휴 링크), `link_lump_sum_coupang`(쿠팡 파트너스/공식몰 링크) 도 실제 주소로 바꾼다.
5. 저장(CSV UTF-8) 후 실행:

```bash
python3 scripts/sync_csv_to_json.py --dry-run   # 먼저 검증만 (경고 확인)
python3 scripts/sync_csv_to_json.py             # rental_models.json 갱신
```

- `--dry-run`: JSON을 쓰지 않고 검증·경고만 출력
- `--export-csv`: 반대로 JSON → CSV 템플릿을 다시 뽑을 때 (`--csv`, `--json` 으로 경로 지정 가능)
- 음수·숫자 아닌 값·중복 id 는 오류로 거부하고 JSON을 건드리지 않습니다.
- `verified=true` 인데 가격이 0원이거나, 가격이 있는데 `verified=false` 이면 경고를 띄웁니다.

### 방법 B — `rental_models.json` 직접 편집

```jsonc
{
  "id": "coway-chp-7211n",
  "category": "water_purifier",
  "brand": "코웨이",
  "model_name": "아이콘 정수기 2 (CHP-7211N)",
  "type": "냉온정 직수",
  "verified": false,            // 공식몰 확인 후 true
  "price_note": "검증필요",
  "lump_sum_price": 0,          // 일시불 구매가(원)
  "annual_filter_cost": 0,      // 연간 필터 유지비(원)
  "rental": {
    "3y": { "self": 0, "visit": 0 },   // 월 렌탈료(원) — 자가관리 / 방문관리
    "5y": { "self": 0, "visit": 0 },
    "6y": { "self": 0, "visit": 0 }
  },
  "affiliate_cards": [
    { "card_name": "검증필요", "annual_fee": 0,
      "discount_0": 0,             // 카드 미사용·실적 미달 = 0
      "discount_300k": 0,         // 전월 30만 실적 시 월 할인액
      "discount_700k": 0 }        // 전월 70만 실적 시 월 할인액
  ],
  "links": {
    "rental_cpa": "https://검증필요",        // 렌탈 CPA 제휴 링크
    "lump_sum_coupang": "https://검증필요"   // 쿠팡 파트너스·공식몰 링크
  },
  "unique_tip": "…"               // 블로그 글·앱 모델 카드에 그대로 쓰이는 한 줄 포인트
}
```

### 방법 C — 화면의 「🧪 테스트 입력」 (임시 · 저장 안 됨 · 관리자 모드)

가격을 입력하기 전에도 계산기를 써 볼 수 있도록, 화면에서 일시불가·필터비·월 렌탈료·카드 연회비·월 할인을
직접 넣어 볼 수 있습니다. 이 값은 **브라우저 메모리에만** 쓰이며 `rental_models.json` 을 바꾸지 않고
어디로도 전송되지 않습니다. 테스트 값으로 계산하면 배지 옆에 **`샘플 계산`** 태그와 경고가 표시됩니다.

> 일반 방문자 화면(`/`)에는 테스트 입력이 보이지 않습니다. 주소 뒤에 **`?test=1`** 또는 **`?admin=1`** 을 붙이면
> `🧪 테스트 입력` 아코디언·미검증 경고 배너·개발 메타(footerMeta)가 표시됩니다.
> **`?all=1`** 을 붙이면 미확인 10종까지 포함한 전체 20종이 드롭다운에 나옵니다(기본은 공식몰 확인 10종만).
> 미확인 모델은 목록에서 `· 가격 확인 전` 으로 표시되며, 선택하면 판정 대신 「가격 확인 전」 안내가 나옵니다.

---

## 5. 계산 공식 (JS = Python 100% 동일)

`calc.js` 의 `calcComparison(model, opts)` 와 `scripts/blog_precalc_and_card.py` 의 `calc_comparison()` 은
같은 공식·같은 정수 연산을 씁니다. (`tests/cases.json` 26개 케이스 × 24개 필드 교차검증을 테스트에 포함)

| 항목 | 공식 |
| --- | --- |
| `months` | `years × 12` (약정 3 / 5 / 6년) |
| **일시불 총액** `totalLumpSum` | `lump_sum_price + annual_filter_cost × years` |
| **렌탈 기본 총액** `totalRentalBase` | `max(0, monthlyFee × months − cashGift)` |
| **렌탈 카드 총액** `totalRentalWithCard` | `max(0, max(0, monthlyFee − monthlyDiscount) × months + (tier≠'0' ? annualFee × years : 0) − cashGift)` |
| **손익분기점(개월)** `breakEvenMonths` | 분모 `netMonthlyRental×12 − annual_filter_cost` > 0 이면 `ceil((lumpSumPrice − cashGift)×12 / 분모)`, 아니면 `null`(무한대 = 렌탈이 계속 유리) |
| **최종 판정** `winner` | `totalRentalWithCard < totalLumpSum` → `"rental"`, 아니면 `"lump_sum"` (동률은 일시불) |
| **차액** `diff` | `|totalLumpSum − totalRentalWithCard|` |
| **생수 참고** | `waterTotal = waterMonthly × months` · `lumpSumSavingVsWater = waterTotal − totalLumpSum` · `rentalSavingVsWater = waterTotal − totalRentalWithCard` |

- `cardTier` 는 `"0"`(미사용·실적 미달) · `"300k"`(전월 30만) · `"700k"`(전월 70만).
- **실적 미달 스위치**를 켜면 사용자가 고른 실적과 무관하게 `cardTier = "0"` 으로 즉시 재계산합니다.
  (연회비도 0으로 계산 = 카드 미사용과 같은 총액)
- 금액은 모두 원(KRW) 정수, 범위 밖 값(사은품 50만 초과·음수 등)은 자동 보정합니다.

---

## 6. 블로그 자동화 — `scripts/blog_precalc_and_card.py`

### 흐름

```
rental_models.json ──▶ calc_comparison() 선계산(LLM 암산 금지)
        │
        ├─▶ Pillow 비교표 PNG 1장 (1000px 폭 · 템플릿별 표 · 손익분기 · 푸터)
        │
        └─▶ 4가지 템플릿(A/B/C/D) 중 1개 + unique_tip + 최상단 표시·광고 고지
                 + 웹앱 링크 1개  →  post_payload.json
```

### 실행 예

```bash
# 모델 목록 보기
python3 scripts/blog_precalc_and_card.py --list-models

# 템플릿 A · 5년 · 방문관리 · 카드 30만 실적 · 사은품 10만 · 생수 월 4만 · 배포 주소 지정
python3 scripts/blog_precalc_and_card.py \
  --model coway-chp-7211n --template A \
  --years 5 --manage visit --card-tier 300k \
  --cash-gift 100000 --water-monthly 40000

# 모델 번호(1~20) 로 지정 + 템플릿 자동 로테이션(날짜+모델 순환, 같은 날짜엔 항상 같은 결과)
python3 scripts/blog_precalc_and_card.py --index 5 --template auto
```

### 옵션

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--model <id>` / `--index <N>` | 첫 모델 | 모델 id 또는 1~20 번호 |
| `--template A\|B\|C\|D\|auto` | `auto` | 아래 4가지 글 템플릿 · `auto`는 `(날짜 일련번호 + 모델순번) % 4` |
| `--years 3\|5\|6` | `5` | 약정기간 |
| `--manage self\|visit` | `visit` | 자가관리 / 방문관리 |
| `--card-tier 0\|300k\|700k` | `0` | 제휴카드 전월 실적 |
| `--cash-gift <원>` | `0` | 현금 사은품 (0~500000, 1만 원 단위 권장) |
| `--water-monthly <원>` | `0` | 생수 월 지출(원). 템플릿 D는 0이면 3~4인 가구 가정 40,000원 적용(경고 출력) |
| `--app-url <주소>` | `https://kjs77952427-max.github.io/rental-compare` | 배포된 웹앱 주소 (자리표시자 `example.com` 이면 경고) |
| `--out-dir <폴더>` | `output/{날짜}_{모델id}_{템플릿}` | 출력 폴더 |
| `--date YYYY-MM-DD` | 오늘 | 글 날짜 |
| `--sample-label <문구>` | 없음 | PNG에 `SAMPLE` 라벨 강제 표시 (테스트 미리보기용) |
| `--quiet` | — | 요약 출력 최소화 |

### 4가지 글 템플릿

| 템플릿 | 이름 | 내용 | PNG 비교표 |
| --- | --- | --- | --- |
| **A** | 일시불 비교형 | 일시불 vs 렌탈 실총액 + **3·5·6년 약정별** 비교표 + 선택 가이드 + 체크리스트 | 약정기간별 총액 비교 |
| **B** | 제휴카드 검증형 | **미사용·실적미달 0원 / 30만 / 70만** 총액·연회비·실적 미달 시 증가액 · 순혜택 계산 | 제휴카드 실적별 렌탈 총액 |
| **C** | 자가 vs 방문형 | 3·5·6년 **자가관리 vs 방문관리** 월 렌탈료·약정 총 차이 · 일시불과 함께 보기 | 자가 vs 방문 (카드 미사용 기준) |
| **D** | 생수 손익분기형 | 생수 월 지출 vs 일시불·렌탈 총액 · 생수값 회수 개월 · 손익분기 | 생수 구매 vs 정수기 |

### 출력물 (`--out-dir` 안)

| 파일 | 설명 |
| --- | --- |
| `card_{모델id}_{템플릿}.png` | 네이버 블로그용 비교표 요약 이미지 1장 (1000px 폭 · Noto Sans CJK KR) |
| `post_payload.json` | 아래 구조의 글 payload. `sections` 는 `blog-autopost/post.schema.json` 의 `post.json` 블록 형식과 호환 |

`post_payload.json` 주요 필드:

```jsonc
{
  "schema": "rental-blog-post-payload/1.0",
  "date": "2026-12-29",
  "template": "A", "template_name": "일시불 비교형",
  "title": "코웨이 아이콘 정수기 2 (CHP-7211N) 일시불 vs 5년 렌탈 실총액 비교 | 필터비·사은품 포함",
  "tags": ["…", "…"],                     // 12~15개 · 중복 없음 · '#' 없음
  "images": ["card_coway-chp-7211n_A.png"], "image_file": "card_coway-chp-7211n_A.png",
  "disclosure_top": "※ 표시·광고 고지(경제적 이해관계): …",   // 글 최상단 sections[0] 와 동일
  "webapp_link": "https://내앱.vercel.app?model=…&years=5&manage=visit&card=300k&gift=100000&water=40000",
  "link_count": 1,                       // 글 전체에 웹앱 링크는 정확히 1개 (생성 시 강제 검증)
  "disclaimer": "…",
  "model": { "id": "…", "brand": "…", "model_name": "…", "verified": false, "unique_tip": "…", … },
  "conditions": { "years": 5, "manage": "visit", "card_tier": "300k", "cash_gift": 100000, "water_monthly": 40000, … },
  "precalc": { "total_lump_sum": 0, "total_rental_with_card": 0, "break_even_months": null, "winner": "…", "diff": 0, … },
  "precalc_card_matrix": [ … 3개 실적 … ],
  "precalc_years_matrix": [ … 3·5·6년 … ],
  "sections": [
    { "type": "paragraph", "text": "※ 표시·광고 고지(경제적 이해관계): …" },   // ← 항상 최상단 고정
    { "type": "paragraph", "text": "도입부…" },
    { "type": "image", "file": "card_….png", "alt": "…" },
    { "type": "heading", "text": "…" },
    { "type": "table", "headers": ["…"], "rows": [["…"]] },
    { "type": "checkpoint", "title": "…", "items": ["…"] },
    { "type": "checkpoint", "title": "내 조건으로 30초 만에 계산해 보기", "items": ["… → https://내앱.vercel.app?…"] },
    { "type": "disclaimer", "text": "…" }
  ],
  "meta": { "verified": false, "publish_ready": false, "warnings": ["…"] }
}
```

### blog-autopost 와 연결하는 법

1. `post_payload.json` 의 `sections`, `title`, `tags`, `disclaimer` 를 그대로 `blog-autopost/posts/YYYY-MM-DD/post.json` 에 넣고
   (해당 블로그의 `category` 만 추가), `card_*.png` 을 같은 폴더로 복사합니다.
2. `meta.publish_ready` 가 `true` 인 글만 발행하세요. (`verified:true` + 가격 입력 + 링크 1개 + 유효한 앱 주소일 때만 true)
3. `meta.warnings` 가 비어 있지 않으면 먼저 해결합니다.

### 표시·광고법 고정 문구

모든 글의 **최상단 `sections[0]`** 에 같은 문구가 고정으로 들어갑니다. (템플릿과 무관)

> ※ 표시·광고 고지(경제적 이해관계): 이 글은 「표시·광고의 공정화에 관한 법률」상 경제적 이해관계가 있는 제휴(CPA·쿠팡 파트너스) 링크를 포함하고 있으며, 구매·상담 시 일정 수수료를 받을 수 있습니다. 가격·혜택은 게시 시점 기준이며 실제 조건은 공식몰·상담에서 확인하세요.

---

## 7. 테스트 실행

```bash
# 1) JS 계산 공식 단위 테스트 (Node 18+, 의존성 없음)
node tests/test_calc.mjs

# 2) Python 단위 + JS↔Python 교차검증 + 초기 데이터 + CSV 동기화 + 4템플릿/PNG 검증
python3 tests/test_blog_and_cross.py

# 3) 웹앱 브라우저 E2E (선택 · Playwright + Chromium 필요 · 없으면 SKIP)
python3 tests/test_webapp.py
```

| 테스트 | 내용 |
| --- | --- |
| `test_calc.mjs` | 손계산 기대값 · 26개 케이스 불변식 · 3/5/6년·카드·관리 매트릭스 · 포맷 헬퍼 |
| `test_blog_and_cross.py` | `calc_comparison` 동일 기대값 · **26케이스 × 24필드 JS==Python 완전 일치** · `rental_models.json` 실제 데이터 검증(공식몰 확인 10종 `verified:true`·출처 메모·가격>0 / 미확인 10종 0원·`검증필요`) · CSV 왕복·오류 처리 · 템플릿 A/B/C/D 본문·표·링크 1개·고지 최상단·`unique_tip`·PNG 디코딩/깨짐 검증 |
| `test_webapp.py` | 390×844 첫 화면 배치(헤더·빠른 칩·결과 히어로가 모델 선택 바로 아래·스크롤 없이 첫 화면 안) · 검증 10종만 노출 · 일반 화면에서 테스트 입력/배너/개발 메타 숨김 · `?all=1`(20종) · `?test=1`/`?admin=1` 테스트 입력 계산 · 공식몰 CTA·준비 중 안내 · 출처 카드/제휴 고지 · 미운영 조건 안내 · 카드 30만/70만 · 실적 미달 스위치 · 사은품 슬라이더 · 생수 토글 · URL 딥링크 · 320px 가로 넘침 없음 · 콘솔 오류 없음 |

> `tests/cases.json` 과 `tests/preview/*` 의 금액은 **테스트 전용 가상 값**입니다. 실제 `rental_models.json` 에는 절대 섞지 마세요.
> (테스트는 `rental_models.json`·`rental_models_template.csv` 가 바뀌지 않았는지 해시로 확인합니다.)

### 미리보기 파일

- `tests/preview/blog_card_preview_SAMPLE_A.png` — 템플릿 A(일시불 유리) 비교표 PNG
- `tests/preview/blog_card_preview_SAMPLE_B.png` — 템플릿 B(렌탈 유리 · 카드 30만) 비교표 PNG
- `tests/preview/post_payload_SAMPLE_A.json` 외 — `post_payload.json` 예시
- `tests/preview/webapp_mobile_390_initial.png` — 390px 전체 페이지(일반 방문자 화면)
- `tests/preview/webapp_mobile_390_first_screen.png` — 390×844 첫 화면(스크롤 없이 보이는 영역)
- `tests/preview/webapp_mobile_390_sample.png` — `?test=1` 테스트 입력 샘플 계산 화면 전체

---

## 8. 운영·법적 주의사항

- **가격은 직접 확인한 값만 입력**하세요. 초기 데이터는 전부 0원이며, 이 저장소는 어떤 가격도 임의로 생성하지 않습니다.
- `verified: false` 모델은 앱 배너·PNG 상단 배지·본문 disclaimer·`meta.warnings`·`publish_ready:false` 로 계속 미검증 상태를 표시합니다.
- 링크(`links.rental_cpa`, `links.lump_sum_coupang`, `--app-url`)가 `"검증필요"`·예시 주소면 앱 CTA는 유리한 쪽이 **공식몰 제품 페이지**로 연결되고 다른 쪽은 `준비 중` 안내로 표시되며, 스크립트는 경고합니다.
- 제휴(CPA·쿠팡 파트너스) 링크가 포함된 글에는 **표시·광고 고지**가 최상단에 자동 삽입됩니다. 앱 하단에도 제휴 고지 문구가 있습니다.
- 앱은 참고용 계산기입니다. 실제 계약 조건·설치비·부가세·위약금은 공식몰과 계약서에서 확인해야 한다는 안내가 결과·경고 박스·푸터에 포함되어 있습니다.
- 개인정보를 수집·전송·저장하지 않습니다. (테스트 입력값은 화면 메모리에만 존재하며, URL 쿼리에 조건만 반영)

---

## 9. 환경 · 문제 해결

- 웹앱: 의존성 없음 (모던 브라우저). 정적 호스팅이면 어디든 배포 가능.
- Python 스크립트: Python 3.10+ · `Pillow` 1개
  ```bash
  pip install pillow
  ```
- 한글 폰트: 기본 `/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf`.
  없으면 `RENTAL_CARD_FONT=/경로/한글폰트.ttf` 로 지정하거나 Windows `malgun.ttf` 등 자동 후보를 씁니다.
- `rental_models.json` 을 못 불러옴 → `file://` 로 열지 말고 로컬 서버/배포 주소로 여세요.
- 카드 실적별 총액이 이상함 → 해당 모델의 `discount_300k`/`discount_700k`·`annual_fee` 입력 여부와 `--card-tier` 값을 확인하세요.
- PNG 글자가 깨짐 → `RENTAL_CARD_FONT` 로 한글 지원 TTF를 지정하세요.
- 복사한 `post_payload.json` 의 링크가 예시 주소(`example.com`) → `--app-url` 에 실제 배포 주소를 넣어 다시 생성하세요.
