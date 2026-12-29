/* ============================================================
 * 정수기 일시불 vs 렌탈 실총액 비교 — 계산 코어 (브라우저 + Node 공용)
 * ------------------------------------------------------------
 * scripts/blog_precalc_and_card.py 의 calc_comparison() 과 100% 동일한 공식.
 * 모든 금액 단위: 원(KRW). 금액 계산은 전부 정수 연산만 사용해
 * 브라우저(JS)와 Python 결과가 부동소수점 오차 없이 같도록 맞췄다.
 *
 * 사용법 (브라우저): <script src="calc.js"></script> → window.RentalCalc
 * 사용법 (Node)    : const RentalCalc = require('./calc.js')
 * ============================================================ */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.RentalCalc = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const YEARS = [3, 5, 6];
  const MANAGE_TYPES = ['self', 'visit'];
  const CARD_TIERS = ['0', '300k', '700k'];

  const CARD_TIER_LABEL = {
    '0': '미사용·실적미달(0원)',
    '300k': '전월 30만 원',
    '700k': '전월 70만 원',
  };
  const CARD_TIER_SHORT = {
    '0': '미사용/실적미달',
    '300k': '30만 실적',
    '700k': '70만 실적',
  };
  const MANAGE_LABEL = { self: '자가관리', visit: '방문관리' };

  // 생수 월 지출 프리셋 (원/월)
  const WATER_PRESETS = [
    { key: 'none', label: '생수 안 마심', monthly: 0 },
    { key: 'small', label: '1~2인 · 2만', monthly: 20000 },
    { key: 'family', label: '3~4인 · 4만', monthly: 40000 },
    { key: 'custom', label: '직접 입력', monthly: null },
  ];

  const CASH_GIFT_MIN = 0;
  const CASH_GIFT_MAX = 500000;
  const CASH_GIFT_STEP = 10000;

  /** 음수가 아닌 정수로 안전 변환 (NaN/문자열 → 0) */
  function toNonNegInt(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return 0;
    return Math.max(0, Math.floor(n));
  }

  /** 옵션 정규화 — 잘못된 값이 들어와도 안전한 기본값으로 */
  function normalizeOptions(opts) {
    const o = opts || {};
    const years = YEARS.indexOf(Number(o.years)) >= 0 ? Number(o.years) : 5;
    const manageType = MANAGE_TYPES.indexOf(o.manageType) >= 0 ? o.manageType : 'visit';
    let cardTier = String(o.cardTier == null ? '0' : o.cardTier);
    if (CARD_TIERS.indexOf(cardTier) < 0) cardTier = '0';
    const cashGift = Math.min(CASH_GIFT_MAX, toNonNegInt(o.cashGift));
    const waterMonthly = toNonNegInt(o.waterMonthly);
    return { years, manageType, cardTier, cashGift, waterMonthly };
  }

  /**
   * 핵심 계산 — 계획서의 calcComparison() 공식 그대로.
   *
   * 1) 일시불 총액   = 일시불가 + (연간 필터유지비 × 약정년수)
   * 2) 렌탈 기본 총액 = (월 렌탈료 × 개월수) − 현금 사은품          [카드 미사용]
   * 3) 렌탈 카드 총액 = (max(0, 월 렌탈료 − 카드 월할인) × 개월수)
   *                    + (연회비 × 약정년수, 실적 tier일 때만) − 현금 사은품
   * 4) 손익분기점(개월) = ceil((일시불가 − 사은품) / (월 렌탈 순부담 − 월 필터비))
   *                      단, 분모(월 렌탈 순부담 − 월 필터비) ≤ 0 이면 null(무한대)
   * 5) 승자 = 렌탈 카드 총액 < 일시불 총액 → 'rental', 아니면 'lump_sum'
   *
   * @param {object} model rental_models.json 의 모델 1개
   * @param {object} opts  {years:3|5|6, manageType:'self'|'visit',
   *                        cardTier:'0'|'300k'|'700k', cashGift:원, waterMonthly:원/월}
   */
  function calcComparison(model, opts) {
    const m = model || {};
    const o = normalizeOptions(opts);
    const years = o.years;
    const months = years * 12;
    const manageType = o.manageType;
    const cardTier = o.cardTier;
    const cashGift = o.cashGift;
    const waterMonthly = o.waterMonthly;

    // ── 모델 금액 (0이면 미입력)
    const lumpSumPrice = toNonNegInt(m.lump_sum_price);
    const annualFilterCost = toNonNegInt(m.annual_filter_cost);
    const rental = m.rental || {};
    const rentalRow = rental[years + 'y'] || {};
    const monthlyFee = toNonNegInt(rentalRow[manageType]);

    // ── 1. 일시불 총액
    const totalLumpSum = lumpSumPrice + annualFilterCost * years;

    // ── 2. 렌탈 기본 총액 (카드 미사용)
    const totalRentalBase = Math.max(0, monthlyFee * months - cashGift);

    // ── 3. 제휴카드 적용 렌탈 총액
    const cards = Array.isArray(m.affiliate_cards) ? m.affiliate_cards : [];
    const card = cards[0] || {};
    const monthlyDiscount = toNonNegInt(card['discount_' + cardTier]);
    const annualFee = toNonNegInt(card.annual_fee);
    const annualFeeTotal = cardTier === '0' ? 0 : annualFee * years;
    const netMonthlyRental = Math.max(0, monthlyFee - monthlyDiscount);
    const totalRentalWithCard = Math.max(
      0,
      netMonthlyRental * months + annualFeeTotal - cashGift
    );

    // ── 4. 손익분기점(개월) — 정수 나눗셈 올림으로 JS/Python 완전 일치
    //    netMonthlyDiff = netMonthlyRental − annualFilterCost/12
    //    → 분모를 12배: den = netMonthlyRental*12 − annualFilterCost
    const den = netMonthlyRental * 12 - annualFilterCost;
    let breakEvenMonths = null; // null = 무한대(렌탈 월 부담이 필터비 이하 → 계속 렌탈 유리)
    if (den > 0) {
      const num = (lumpSumPrice - cashGift) * 12;
      breakEvenMonths = num <= 0 ? 0 : Math.floor((num + den - 1) / den);
    }

    // ── 5. 최종 판정
    const winner = totalRentalWithCard < totalLumpSum ? 'rental' : 'lump_sum';
    const diff = Math.abs(totalLumpSum - totalRentalWithCard);

    // ── 참고: 생수 월 지출 비교
    const waterTotal = waterMonthly * months;
    const lumpSumSavingVsWater = waterTotal - totalLumpSum;
    const rentalSavingVsWater = waterTotal - totalRentalWithCard;

    // ── 표시용 파생값
    const cardDiscountAppliedTotal = (monthlyFee - netMonthlyRental) * months;
    const hasPriceData = lumpSumPrice > 0 || monthlyFee > 0;

    return {
      years: years,
      months: months,
      manageType: manageType,
      cardTier: cardTier,
      cashGift: cashGift,
      waterMonthly: waterMonthly,

      lumpSumPrice: lumpSumPrice,
      annualFilterCost: annualFilterCost,
      monthlyFee: monthlyFee,

      monthlyDiscount: monthlyDiscount,
      annualFee: annualFee,
      annualFeeTotal: annualFeeTotal,
      netMonthlyRental: netMonthlyRental,
      cardDiscountAppliedTotal: cardDiscountAppliedTotal,

      totalLumpSum: totalLumpSum,
      totalRentalBase: totalRentalBase,
      totalRentalWithCard: totalRentalWithCard,

      breakEvenMonths: breakEvenMonths,
      winner: winner,
      diff: diff,

      waterTotal: waterTotal,
      lumpSumSavingVsWater: lumpSumSavingVsWater,
      rentalSavingVsWater: rentalSavingVsWater,

      hasPriceData: hasPriceData,
    };
  }

  /** 3·5·6년 전체를 같은 조건으로 한 번에 계산 (약정별 비교표용) */
  function calcAllYears(model, opts) {
    const base = normalizeOptions(opts);
    return YEARS.map(function (y) {
      const o = Object.assign({}, base, { years: y });
      return calcComparison(model, o);
    });
  }

  /** 제휴카드 실적 3단계(0원 / 30만 / 70만)를 한 번에 계산 (즉시 비교표용) */
  function calcCardMatrix(model, opts) {
    const base = normalizeOptions(opts);
    return CARD_TIERS.map(function (tier) {
      const o = Object.assign({}, base, { cardTier: tier });
      const r = calcComparison(model, o);
      r.tierKey = tier;
      r.tierLabel = CARD_TIER_LABEL[tier];
      r.deltaVsLumpSum = r.totalRentalWithCard - r.totalLumpSum; // +면 일시불이 저렴
      return r;
    });
  }

  /** 현재 약정에서 자가관리 vs 방문관리 즉시 비교 */
  function calcManageMatrix(model, opts) {
    const base = normalizeOptions(opts);
    return MANAGE_TYPES.map(function (mt) {
      const o = Object.assign({}, base, { manageType: mt });
      const r = calcComparison(model, o);
      r.manageType = mt;
      r.manageLabel = MANAGE_LABEL[mt];
      return r;
    });
  }

  /** 1,234,567원 */
  function formatWon(n) {
    const v = Math.round(Number(n) || 0);
    return v.toLocaleString('ko-KR') + '원';
  }

  /** 금액을 짧게: 90,000 → "9만 원", 123,456 → "123,456원" (만 원 단위가 깔끔할 때만) */
  function formatWonShort(n) {
    const v = Math.round(Number(n) || 0);
    if (v >= 10000 && v % 10000 === 0) return (v / 10000).toLocaleString('ko-KR') + '만 원';
    return formatWon(v);
  }

  /** 개월 수 → "2년 3개월 (27개월)" / 12개월 미만 → "7개월" */
  function formatMonths(months) {
    if (months == null) return null;
    const m = Math.max(0, Math.floor(Number(months) || 0));
    const y = Math.floor(m / 12);
    const r = m % 12;
    if (y === 0) return r + '개월';
    if (r === 0) return y + '년 (' + m + '개월)';
    return y + '년 ' + r + '개월 (' + m + '개월)';
  }

  /** 제휴 링크가 실제로 쓸 수 있는 주소인지 (빈 값·"https://검증필요"는 false) */
  function isUsableLink(url) {
    if (typeof url !== 'string') return false;
    const u = url.trim();
    if (!/^https?:\/\//i.test(u)) return false;
    if (u.indexOf('검증필요') >= 0) return false;
    if (u === 'https://' || u === 'http://') return false;
    if (/example\.(com|org)|WEBAPP_URL|배포주소|주소입력/i.test(u)) return false;
    return true;
  }

  return {
    YEARS: YEARS,
    MANAGE_TYPES: MANAGE_TYPES,
    CARD_TIERS: CARD_TIERS,
    CARD_TIER_LABEL: CARD_TIER_LABEL,
    CARD_TIER_SHORT: CARD_TIER_SHORT,
    MANAGE_LABEL: MANAGE_LABEL,
    WATER_PRESETS: WATER_PRESETS,
    CASH_GIFT_MIN: CASH_GIFT_MIN,
    CASH_GIFT_MAX: CASH_GIFT_MAX,
    CASH_GIFT_STEP: CASH_GIFT_STEP,
    toNonNegInt: toNonNegInt,
    normalizeOptions: normalizeOptions,
    calcComparison: calcComparison,
    calcAllYears: calcAllYears,
    calcCardMatrix: calcCardMatrix,
    calcManageMatrix: calcManageMatrix,
    formatWon: formatWon,
    formatWonShort: formatWonShort,
    formatMonths: formatMonths,
    isUsableLink: isUsableLink,
  };
});
