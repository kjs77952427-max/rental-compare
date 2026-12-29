#!/usr/bin/env node
/* ============================================================
 * calc.js 단위 테스트 (Node 18+, 의존성 없음)
 * 실행: node tests/test_calc.mjs
 *       node tests/test_calc.mjs --dump <out.json>   ← Python 교차검증용 결과 덤프
 * ============================================================ */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const RC = require('../calc.js');

const data = JSON.parse(fs.readFileSync(path.join(__dirname, 'cases.json'), 'utf8'));
const models = data.models;
const cases = data.cases;

let passed = 0;
let failed = 0;
const failures = [];

function ok(name, cond, detail) {
  if (cond) {
    passed++;
  } else {
    failed++;
    failures.push(name + (detail ? ' — ' + detail : ''));
  }
}

function eq(name, actual, expected) {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  ok(name, a === e, `actual=${a} expected=${e}`);
}

function section(title) {
  console.log('\n■ ' + title);
}

// ──────────────────────────────────────────────────────────
// 1. 손으로 계산한 기대값 (models[0] = m1-basic)
// ──────────────────────────────────────────────────────────
section('기대값 단위 테스트');

// 케이스 1: 5년 방문, 카드 30만, 사은품 100,000, 생수 0
{
  const r = RC.calcComparison(models[0], { years: 5, manageType: 'visit', cardTier: '300k', cashGift: 100000, waterMonthly: 0 });
  eq('c1 months', r.months, 60);
  eq('c1 totalLumpSum', r.totalLumpSum, 1950000);          // 1,200,000 + 150,000×5
  eq('c1 totalRentalBase', r.totalRentalBase, 2840000);     // 49,000×60 − 100,000
  eq('c1 monthlyDiscount', r.monthlyDiscount, 15000);
  eq('c1 annualFeeTotal', r.annualFeeTotal, 100000);        // 20,000×5
  eq('c1 netMonthlyRental', r.netMonthlyRental, 34000);     // 49,000 − 15,000
  eq('c1 totalRentalWithCard', r.totalRentalWithCard, 2040000); // 34,000×60 + 100,000 − 100,000
  eq('c1 breakEvenMonths', r.breakEvenMonths, 52);          // ceil(13,200,000 / 258,000)
  eq('c1 winner', r.winner, 'lump_sum');
  eq('c1 diff', r.diff, 90000);
  eq('c1 hasPriceData', r.hasPriceData, true);
}

// 케이스 2: 5년 자가, 카드 미사용, 사은품 100,000
{
  const r = RC.calcComparison(models[0], { years: 5, manageType: 'self', cardTier: '0', cashGift: 100000 });
  eq('c2 totalRentalBase', r.totalRentalBase, 2240000);      // 39,000×60 − 100,000
  eq('c2 totalRentalWithCard', r.totalRentalWithCard, 2240000);
  eq('c2 annualFeeTotal', r.annualFeeTotal, 0);              // 카드 미사용이면 연회비 0
  eq('c2 breakEvenMonths', r.breakEvenMonths, 42);           // ceil(13,200,000 / 318,000) = ceil(41.51)
  eq('c2 winner', r.winner, 'lump_sum');
  eq('c2 diff', r.diff, 290000);
}

// 케이스 3: 3년 자가, 카드 70만, 사은품 0, 생수 40,000
{
  const r = RC.calcComparison(models[0], { years: 3, manageType: 'self', cardTier: '700k', cashGift: 0, waterMonthly: 40000 });
  eq('c3 totalLumpSum', r.totalLumpSum, 1650000);            // 1,200,000 + 150,000×3
  eq('c3 totalRentalBase', r.totalRentalBase, 1260000);      // 35,000×36
  eq('c3 netMonthlyRental', r.netMonthlyRental, 10000);      // 35,000 − 25,000
  eq('c3 totalRentalWithCard', r.totalRentalWithCard, 420000); // 10,000×36 + 20,000×3
  eq('c3 breakEvenMonths (분모≤0→null)', r.breakEvenMonths, null);
  eq('c3 winner', r.winner, 'rental');
  eq('c3 diff', r.diff, 1230000);
  eq('c3 waterTotal', r.waterTotal, 1440000);                // 40,000×36
  eq('c3 lumpSumSavingVsWater', r.lumpSumSavingVsWater, -210000);
  eq('c3 rentalSavingVsWater', r.rentalSavingVsWater, 1020000);
}

// 카드 목록이 비어 있는 모델 (m2)
{
  const r = RC.calcComparison(models[1], { years: 5, manageType: 'visit', cardTier: '300k', cashGift: 0 });
  eq('m2 monthlyDiscount', r.monthlyDiscount, 0);
  eq('m2 annualFeeTotal', r.annualFeeTotal, 0);
  eq('m2 totalRentalWithCard', r.totalRentalWithCard, 27000 * 60);
  eq('m2 totalLumpSum', r.totalLumpSum, 700000 + 90000 * 5);
}

// 할인이 월 렌탈료보다 큰 모델 (m3) → 순부담 0, 연회비만
{
  const r = RC.calcComparison(models[2], { years: 5, manageType: 'self', cardTier: '300k', cashGift: 0 });
  eq('m3 netMonthlyRental', r.netMonthlyRental, 0);
  eq('m3 totalRentalWithCard', r.totalRentalWithCard, 30000 * 5); // 연회비만 150,000
  eq('m3 breakEvenMonths', r.breakEvenMonths, null);
  eq('m3 winner', r.winner, 'rental');
}

// 사은품 > 일시불가 → 손익분기 0개월 (m4)
{
  const r = RC.calcComparison(models[3], { years: 5, manageType: 'visit', cardTier: '0', cashGift: 100000 });
  eq('m4 totalLumpSum', r.totalLumpSum, 50000);
  eq('m4 totalRentalBase', r.totalRentalBase, 12000 * 60 - 100000);
  eq('m4 breakEvenMonths', r.breakEvenMonths, 0);
  eq('m4 winner', r.winner, 'lump_sum');
  eq('m4 diff', r.diff, 620000 - 50000);
}

// 전부 0원 모델 (m5)
{
  const r = RC.calcComparison(models[4], { years: 5, manageType: 'visit', cardTier: '0', cashGift: 0 });
  eq('m5 hasPriceData', r.hasPriceData, false);
  eq('m5 totals', [r.totalLumpSum, r.totalRentalBase, r.totalRentalWithCard, r.diff], [0, 0, 0, 0]);
  eq('m5 breakEvenMonths', r.breakEvenMonths, null);
  eq('m5 winner(동률→lump_sum)', r.winner, 'lump_sum');
}

// 필터비가 12로 안 나눠지는 모델 (m6): 정수 올림 확인
{
  const r = RC.calcComparison(models[5], { years: 5, manageType: 'visit', cardTier: '0', cashGift: 0 });
  // den = 20,000×12 − 100,000 = 140,000; num = (800,000−0)×12 = 9,600,000 → 68.571… → 69
  eq('m6 breakEvenMonths(정수 올림)', r.breakEvenMonths, 69);
}

// 정규화
{
  const r = RC.calcComparison(models[0], { years: 4, manageType: 'x', cardTier: 'bogus', cashGift: 999999, waterMonthly: 0 });
  eq('norm years', r.years, 5);
  eq('norm manageType', r.manageType, 'visit');
  eq('norm cardTier', r.cardTier, '0');
  eq('norm cashGift clamp', r.cashGift, 500000);
  const r2 = RC.calcComparison(models[0], { years: 5, manageType: 'visit', cardTier: '300k', cashGift: -5000, waterMonthly: -10 });
  eq('norm negative gift/water', [r2.cashGift, r2.waterMonthly], [0, 0]);
}

// ──────────────────────────────────────────────────────────
// 2. 전 케이스 불변식 + 카드/관리 매트릭스 + 포맷 헬퍼
// ──────────────────────────────────────────────────────────
section('전 케이스 불변식 (' + cases.length + '개)');
function caseOpts(c) {
  return { years: c.years, manageType: c.manage, cardTier: c.cardTier, cashGift: c.cashGift, waterMonthly: c.waterMonthly };
}

for (let i = 0; i < cases.length; i++) {
  const c = cases[i];
  const m = models[c.model];
  const r = RC.calcComparison(m, caseOpts(c));
  ok(`case${i} diff == |lump − rental|`, r.diff === Math.abs(r.totalLumpSum - r.totalRentalWithCard), c.note);
  ok(`case${i} winner 일관성`, (r.winner === 'rental') === (r.totalRentalWithCard < r.totalLumpSum), c.note);
  ok(`case${i} 금액 비음수`, [r.totalLumpSum, r.totalRentalBase, r.totalRentalWithCard, r.netMonthlyRental, r.diff].every(v => v >= 0 && Number.isInteger(v)), c.note);
  ok(`case${i} breakEven 정수|null`, r.breakEvenMonths === null || (Number.isInteger(r.breakEvenMonths) && r.breakEvenMonths >= 0), c.note);
  ok(`case${i} months == years*12`, r.months === r.years * 12, c.note);
  const opts = RC.normalizeOptions(caseOpts(c));
  ok(`case${i} 정규화 옵션`, r.years === opts.years && r.manageType === opts.manageType && r.cardTier === opts.cardTier && r.cashGift === opts.cashGift && r.waterMonthly === opts.waterMonthly, c.note);
  // 모델 원본 불변
  ok(`case${i} 원본 모델 불변`, m.lump_sum_price === models[c.model].lump_sum_price, c.note);
}

// 3·5·6년 매트릭스 / 카드 3단계 매트릭스 / 자가·방문 매트릭스
{
  const all = RC.calcAllYears(models[0], { manageType: 'visit', cardTier: '300k', cashGift: 0 });
  eq('calcAllYears 길이', all.length, 3);
  eq('calcAllYears years', all.map(r => r.years), [3, 5, 6]);
  const cm = RC.calcCardMatrix(models[0], { years: 5, manageType: 'visit', cashGift: 0 });
  eq('calcCardMatrix tiers', cm.map(r => r.tierKey), ['0', '300k', '700k']);
  eq('calcCardMatrix delta', cm.map(r => r.deltaVsLumpSum), cm.map(r => r.totalRentalWithCard - r.totalLumpSum));
  eq('calcCardMatrix tier0 == base', cm[0].totalRentalWithCard, RC.calcComparison(models[0], { years: 5, manageType: 'visit', cardTier: '0', cashGift: 0 }).totalRentalBase);
  const mm = RC.calcManageMatrix(models[0], { years: 5, cardTier: '0', cashGift: 0 });
  eq('calcManageMatrix types', mm.map(r => r.manageType), ['self', 'visit']);
  eq('calcManageMatrix fee diff', mm[1].monthlyFee - mm[0].monthlyFee, 10000);
}

section('포맷 · 링크 헬퍼');
eq('formatWon', RC.formatWon(1234567), '1,234,567원');
eq('formatWonShort 만원', RC.formatWonShort(90000), '9만 원');
eq('formatWonShort 비-만원', RC.formatWonShort(123456), '123,456원');
eq('formatMonths 27', RC.formatMonths(27), '2년 3개월 (27개월)');
eq('formatMonths 12', RC.formatMonths(12), '1년 (12개월)');
eq('formatMonths 7', RC.formatMonths(7), '7개월');
eq('formatMonths null', RC.formatMonths(null), null);
eq('isUsableLink 검증필요', RC.isUsableLink('https://검증필요'), false);
eq('isUsableLink 빈값', RC.isUsableLink(''), false);
eq('isUsableLink example', RC.isUsableLink('https://example.com/x'), false);
eq('isUsableLink 정상', RC.isUsableLink('https://rental-compare.vercel.app'), true);
eq('isUsableLink 쿠팡', RC.isUsableLink('https://link.coupang.com/a/abcd'), true);

// ──────────────────────────────────────────────────────────
// 3. --dump (Python 교차검증용)
// ──────────────────────────────────────────────────────────
const MAP = {
  years: 'years', months: 'months', manageType: 'manage_type', cardTier: 'card_tier',
  cashGift: 'cash_gift', waterMonthly: 'water_monthly',
  lumpSumPrice: 'lump_sum_price', annualFilterCost: 'annual_filter_cost', monthlyFee: 'monthly_fee',
  monthlyDiscount: 'monthly_discount', annualFee: 'annual_fee', annualFeeTotal: 'annual_fee_total',
  netMonthlyRental: 'net_monthly_rental', cardDiscountAppliedTotal: 'card_discount_applied_total',
  totalLumpSum: 'total_lump_sum', totalRentalBase: 'total_rental_base', totalRentalWithCard: 'total_rental_with_card',
  breakEvenMonths: 'break_even_months', winner: 'winner', diff: 'diff',
  waterTotal: 'water_total', lumpSumSavingVsWater: 'lump_sum_saving_vs_water',
  rentalSavingVsWater: 'rental_saving_vs_water', hasPriceData: 'has_price_data',
};

const dumpIdx = process.argv.indexOf('--dump');
if (dumpIdx >= 0 && process.argv[dumpIdx + 1]) {
  const out = cases.map((c) => {
    const r = RC.calcComparison(models[c.model], caseOpts(c));
    const o = {};
    for (const k of Object.keys(MAP)) o[MAP[k]] = r[k] === undefined ? null : r[k];
    return o;
  });
  fs.writeFileSync(process.argv[dumpIdx + 1], JSON.stringify(out, null, 2), 'utf8');
  console.log('\n📝 dumped ' + out.length + ' results → ' + process.argv[dumpIdx + 1]);
}

// ──────────────────────────────────────────────────────────
console.log('\n────────────────────────────────────────');
console.log(`결과: ${passed} passed, ${failed} failed`);
if (failed) {
  console.log('실패 목록:');
  failures.forEach(f => console.log('  ✗ ' + f));
  process.exit(1);
}
console.log('✅ calc.js 단위 테스트 전부 통과');
