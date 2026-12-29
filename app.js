/* ============================================================
 * 살림계산기 · 정수기 일시불 vs 렌탈 실총액 비교기 — UI 로직
 * · 순수 정적: 서버·DB·로그인·개인정보 수집 없음
 * · 데이터: 같은 폴더의 rental_models.json (fetch)
 * · 계산: calc.js (window.RentalCalc) — Python 선계산과 동일 공식
 * · 일반 방문자 화면에는 공식몰 확인(verified:true) 모델 10종만 노출
 *   ?all=1   → 전체 20종(미확인 포함) 노출
 *   ?test=1 / ?admin=1 → 테스트 입력 아코디언·미검증 배너·개발 메타 표시
 * ============================================================ */
(function () {
  'use strict';

  var RC = window.RentalCalc;
  function $(id) { return document.getElementById(id); }

  var TEST_INPUT_IDS = ['tLump', 'tFilter', 'tFee', 'tCardFee', 'tD300', 'tD700'];

  // 인기 모델 빠른 선택 칩 (공식몰 확인 모델일 때만 표시)
  var POPULAR_MODELS = [
    { id: 'coway-chp-7211n', label: '아이콘2' },
    { id: 'coway-chpi-7400n', label: '아이콘얼음' },
    { id: 'lg-wu923as', label: 'LG듀얼' },
    { id: 'cuckoo-cp-abs100g', label: '쿠쿠끓인물' },
  ];

  var state = {
    data: null,
    models: [],
    modelId: null,
    years: 5,
    manage: 'visit',
    cardTier: '0',      // '0' | '300k' | '700k' (사용자가 고른 실적)
    cardMissed: false,  // 실적 미달 → 0원 재계산 스위치
    cashGift: 0,
    waterKey: 'none',   // 'none' | 'small' | 'family' | 'custom'
    waterDirect: 0,
    override: emptyOverride(),
    testMode: false,    // ?test=1 | ?admin=1
    modeParam: null,    // 'test' | 'admin' | null
    showAll: false,     // ?all=1
  };

  function emptyOverride() {
    return { lump: null, filter: null, fee: null, feeKey: null, cardFee: null, d300: null, d700: null };
  }

  // ──────────────────────────────────────────────────────────
  // 유틸
  // ──────────────────────────────────────────────────────────
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  var toastTimer = null;
  function showToast(message) {
    var t = $('toast');
    t.textContent = message;
    t.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, 3200);
  }

  function currentFeeKey() { return state.years + 'y_' + state.manage; }

  /** 기본 노출 모델 목록 — 일반 방문자에게는 verified:true 만 (?all=1 이면 전체) */
  function listedModels() {
    if (state.showAll) return state.models;
    var v = state.models.filter(function (m) { return m.verified === true; });
    return v.length ? v : state.models;
  }

  function getBaseModel() {
    for (var i = 0; i < state.models.length; i++) {
      if (state.models[i].id === state.modelId) return state.models[i];
    }
    var listed = listedModels();
    return listed[0] || state.models[0];
  }

  /** price_note 안의 공식몰 URL·확인일·가격 메모 분리 */
  function parsePriceNote(note) {
    var text = String(note || '');
    var urlMatch = text.match(/https?:\/\/[^\s·]+/);
    var url = urlMatch ? urlMatch[0].replace(/[),.]+$/, '') : null;
    var detail = text
      .replace(/^공식몰\s*확인\s*\([^)]*\)\s*·?\s*/, '')
      .replace(/출처:[^·]*·?/, '')
      .replace(/^[\s·]+|[\s·]+$/g, '')
      .replace(/\s*·\s*·\s*/g, ' · ');
    if (detail === '검증필요') detail = '';
    return { url: url, detail: detail };
  }

  /** 기본 모델을 복사한 뒤 '테스트 입력' 값을 덮어쓴 계산용 모델 */
  function getEffectiveModel(base) {
    var m = JSON.parse(JSON.stringify(base));
    var o = state.override;
    if (o.lump !== null) m.lump_sum_price = o.lump;
    if (o.filter !== null) m.annual_filter_cost = o.filter;
    if (!Array.isArray(m.affiliate_cards) || !m.affiliate_cards.length) {
      m.affiliate_cards = [{ card_name: '검증필요', annual_fee: 0, discount_0: 0, discount_300k: 0, discount_700k: 0 }];
    }
    if (m.affiliate_cards[0]) {
      if (o.cardFee !== null) m.affiliate_cards[0].annual_fee = o.cardFee;
      if (o.d300 !== null) m.affiliate_cards[0].discount_300k = o.d300;
      if (o.d700 !== null) m.affiliate_cards[0].discount_700k = o.d700;
    }
    if (o.fee !== null && o.feeKey === currentFeeKey() && m.rental && m.rental[state.years + 'y']) {
      m.rental[state.years + 'y'][state.manage] = o.fee;
    }
    return m;
  }

  function overrideInUse() {
    var o = state.override;
    return o.lump !== null || o.filter !== null || o.cardFee !== null || o.d300 !== null || o.d700 !== null ||
      (o.fee !== null && o.feeKey === currentFeeKey());
  }

  function effectiveCardTier() { return state.cardMissed ? '0' : state.cardTier; }

  function waterMonthly() {
    if (state.waterKey === 'none') return 0;
    if (state.waterKey === 'small') return 20000;
    if (state.waterKey === 'family') return 40000;
    return RC.toNonNegInt(state.waterDirect);
  }

  function currentOptions() {
    return {
      years: state.years,
      manageType: state.manage,
      cardTier: effectiveCardTier(),
      cashGift: state.cashGift,
      waterMonthly: waterMonthly(),
    };
  }

  function cardConditionLabel(res) {
    if (res.cardTier !== '0') return '카드 ' + RC.CARD_TIER_SHORT[res.cardTier];
    return state.cardMissed && state.cardTier !== '0' ? '실적 미달(0원)' : '카드 미사용';
  }

  function conditionSummary(res) {
    var parts = [res.years + '년', RC.MANAGE_LABEL[res.manageType], cardConditionLabel(res)];
    if (res.cashGift > 0) parts.push('사은품 ' + RC.formatWonShort(res.cashGift));
    if (res.waterMonthly > 0) parts.push('생수 ' + RC.formatWonShort(res.waterMonthly) + '/월');
    return parts.join(' · ');
  }

  // ──────────────────────────────────────────────────────────
  // 초기 로드 & URL 파라미터
  // ──────────────────────────────────────────────────────────
  function applyQuery() {
    var p = new URLSearchParams(window.location.search);
    if (p.get('admin') === '1') { state.testMode = true; state.modeParam = 'admin'; }
    else if (p.get('test') === '1') { state.testMode = true; state.modeParam = 'test'; }
    if (p.get('all') === '1') state.showAll = true;

    if (p.has('model')) state.modelId = p.get('model');
    if (p.has('years') && RC.YEARS.indexOf(Number(p.get('years'))) >= 0) state.years = Number(p.get('years'));
    if (p.has('manage') && RC.MANAGE_TYPES.indexOf(p.get('manage')) >= 0) state.manage = p.get('manage');
    if (p.has('card') && RC.CARD_TIERS.indexOf(p.get('card')) >= 0) state.cardTier = p.get('card');
    if (p.has('missed') && p.get('missed') === '1') state.cardMissed = true;
    if (p.has('gift')) {
      var g = RC.toNonNegInt(p.get('gift'));
      state.cashGift = Math.min(RC.CASH_GIFT_MAX, Math.round(g / RC.CASH_GIFT_STEP) * RC.CASH_GIFT_STEP);
    }
    if (p.has('water')) {
      state.waterKey = 'custom';
      state.waterDirect = RC.toNonNegInt(p.get('water'));
    } else if (p.has('waterPreset')) {
      var wp = p.get('waterPreset');
      if (['none', 'small', 'family'].indexOf(wp) >= 0) state.waterKey = wp;
    }
  }

  function syncUrl() {
    try {
      var p = new URLSearchParams();
      p.set('model', state.modelId);
      p.set('years', String(state.years));
      p.set('manage', state.manage);
      p.set('card', state.cardTier);
      if (state.cardMissed) p.set('missed', '1');
      if (state.cashGift > 0) p.set('gift', String(state.cashGift));
      if (state.waterKey === 'custom' && state.waterDirect > 0) p.set('water', String(state.waterDirect));
      else if (state.waterKey === 'small' || state.waterKey === 'family') p.set('waterPreset', state.waterKey);
      if (state.showAll) p.set('all', '1');
      if (state.modeParam === 'admin') p.set('admin', '1');
      else if (state.modeParam === 'test') p.set('test', '1');
      window.history.replaceState(null, '', window.location.pathname + '?' + p.toString());
    } catch (e) { /* file:// 등에서 실패해도 무시 */ }
  }

  async function init() {
    try {
      var response = await fetch('rental_models.json', { cache: 'no-store' });
      if (!response.ok) throw new Error('HTTP ' + response.status);
      var data = await response.json();
      var models = (data && Array.isArray(data.models)) ? data.models.filter(function (m) { return m && m.id; }) : [];
      if (!models.length) throw new Error('models empty');
      state.data = data;
      state.models = models;
      applyQuery();

      // 개발자용 UI는 ?test=1 / ?admin=1 일 때만
      document.body.classList.toggle('is-test-mode', state.testMode);
      $('testInputDetails').hidden = !state.testMode;
      $('footerMeta').hidden = !state.testMode;
      $('adminChip').hidden = !state.testMode;

      var listed = listedModels();
      if (!listed.some(function (m) { return m.id === state.modelId; })) state.modelId = listed[0].id;

      buildModelSelect();
      buildQuickChips();
      buildSegments();
      bindEvents();
      syncControlValues();
      render();
    } catch (err) {
      $('loadError').hidden = false;
      $('verdictBadge').textContent = '데이터 없음';
      $('verdictBadge').className = 'verdict-badge is-neutral';
      $('verdictLine').textContent = 'rental_models.json을 불러오지 못했습니다';
      $('verdictDiff').textContent = '배포된 주소로 접속하거나 로컬 서버(python3 -m http.server)로 열어 주세요.';
      if (window.console) console.error('[rental-compare] load failed:', err);
    }
  }

  // ──────────────────────────────────────────────────────────
  // 정적 컨트롤 생성
  // ──────────────────────────────────────────────────────────
  function brandsInOrder(models) {
    var out = [];
    models.forEach(function (m) { if (out.indexOf(m.brand) < 0) out.push(m.brand); });
    return out;
  }

  function buildModelSelect() {
    var sel = $('modelSelect');
    var listed = listedModels();
    sel.textContent = '';
    var brands = brandsInOrder(listed);
    var groups = {};
    brands.forEach(function (b) { groups[b] = []; });
    listed.forEach(function (m) { groups[m.brand].push(m); });
    brands.forEach(function (brand) {
      var og = document.createElement('optgroup');
      og.label = brand;
      groups[brand].forEach(function (m) {
        var opt = document.createElement('option');
        opt.value = m.id;
        opt.textContent = m.model_name + (m.verified === true ? '' : ' · 가격 확인 전');
        og.appendChild(opt);
      });
      sel.appendChild(og);
    });
  }

  function buildQuickChips() {
    var wrap = $('quickChips');
    wrap.textContent = '';
    var listed = listedModels();
    POPULAR_MODELS.forEach(function (item) {
      var model = listed.filter(function (m) { return m.id === item.id; })[0];
      if (!model) return;
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chip chip-quick';
      btn.dataset.modelId = model.id;
      btn.textContent = item.label;
      btn.addEventListener('click', function () { selectModel(model.id); });
      wrap.appendChild(btn);
    });
  }

  function makeSegButton(container, value, mainText, subText) {
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.dataset.value = value;
    btn.appendChild(el('span', null, mainText));
    if (subText) btn.appendChild(el('small', null, subText));
    container.appendChild(btn);
    return btn;
  }

  function buildSegments() {
    var ySeg = $('yearsSeg');
    ySeg.textContent = '';
    RC.YEARS.forEach(function (y) { makeSegButton(ySeg, String(y), y + '년', (y * 12) + '개월'); });

    var mSeg = $('manageSeg');
    mSeg.textContent = '';
    makeSegButton(mSeg, 'self', '자가관리', '필터 직접 교체');
    makeSegButton(mSeg, 'visit', '방문관리', '기사 정기 방문');

    var cSeg = $('cardTierSeg');
    cSeg.textContent = '';
    makeSegButton(cSeg, '0', '미사용', '실적 미달 포함');
    makeSegButton(cSeg, '300k', '30만 원', '전월 실적');
    makeSegButton(cSeg, '700k', '70만 원', '전월 실적');

    var wSeg = $('waterSeg');
    wSeg.textContent = '';
    var shortWaterLabels = { none: '안 마심', small: '1~2인 2만', family: '3~4인 4만', custom: '직접 입력' };
    RC.WATER_PRESETS.forEach(function (preset) {
      makeSegButton(wSeg, preset.key, shortWaterLabels[preset.key] || preset.label, null);
    });
  }

  // ──────────────────────────────────────────────────────────
  // 이벤트
  // ──────────────────────────────────────────────────────────
  function bindEvents() {
    $('modelSelect').addEventListener('change', function (e) { selectModel(e.target.value); });

    $('yearsSeg').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-value]');
      if (!btn) return;
      var y = Number(btn.dataset.value);
      if (state.years === y) return;
      state.years = y;
      clearFeeOverride();
      syncControlValues();
      render();
    });

    $('manageSeg').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-value]');
      if (!btn) return;
      var v = btn.dataset.value;
      if (state.manage === v) return;
      state.manage = v;
      clearFeeOverride();
      syncControlValues();
      render();
    });

    $('cardTierSeg').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-value]');
      if (!btn) return;
      state.cardTier = btn.dataset.value;
      render();
    });

    $('cardMissed').addEventListener('change', function (e) {
      state.cardMissed = !!e.target.checked;
      render();
    });

    $('cashGift').addEventListener('input', function (e) {
      state.cashGift = RC.toNonNegInt(e.target.value);
      render();
    });

    $('waterSeg').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-value]');
      if (!btn) return;
      state.waterKey = btn.dataset.value;
      render();
      if (state.waterKey === 'custom') {
        var input = $('waterDirect');
        if (input && !input.value && state.waterDirect > 0) input.value = String(state.waterDirect);
      }
    });

    $('waterDirect').addEventListener('input', function (e) {
      state.waterDirect = RC.toNonNegInt(e.target.value);
      render();
    });

    var testMap = {
      tLump: 'lump', tFilter: 'filter', tFee: 'fee',
      tCardFee: 'cardFee', tD300: 'd300', tD700: 'd700',
    };
    TEST_INPUT_IDS.forEach(function (id) {
      $(id).addEventListener('input', function (e) {
        var key = testMap[id];
        var raw = e.target.value.trim();
        var val = raw === '' ? null : Math.max(0, Math.floor(Number(raw) || 0));
        state.override[key] = val;
        if (key === 'fee') state.override.feeKey = val === null ? null : currentFeeKey();
        render();
      });
    });

    $('resetTest').addEventListener('click', function () {
      resetOverride();
      render();
    });

    $('openTestInput').addEventListener('click', function () {
      var details = $('testInputDetails');
      if (details.hidden) return;
      details.open = true;
      details.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  }

  function clearFeeOverride() {
    state.override.fee = null;
    state.override.feeKey = null;
    var feeInput = $('tFee');
    if (feeInput) feeInput.value = '';
  }

  function resetOverride() {
    state.override = emptyOverride();
    TEST_INPUT_IDS.forEach(function (id) {
      var input = $(id);
      if (input) input.value = '';
    });
  }

  function selectModel(id) {
    if (state.modelId === id) return;
    state.modelId = id;
    resetOverride();
    render();
    var sel = $('modelSelect');
    if (sel.scrollIntoView && window.scrollY > 0) {
      // 모델을 바꾼 뒤 결과가 첫 화면 안에 있으니 스크롤은 건드리지 않음
    }
  }

  /** input 요소들의 현재 state 반영 (모델 변경 시 테스트 입력은 비움) */
  function syncControlValues() {
    var cash = $('cashGift');
    if (cash) cash.value = String(state.cashGift);
    var wd = $('waterDirect');
    if (wd && state.waterKey === 'custom') wd.value = state.waterDirect > 0 ? String(state.waterDirect) : '';
  }

  // ──────────────────────────────────────────────────────────
  // 렌더링
  // ──────────────────────────────────────────────────────────
  function render() {
    if (!state.models.length) return;
    var base = getBaseModel();
    var model = getEffectiveModel(base);
    var opts = currentOptions();
    var res = RC.calcComparison(model, opts);
    var incomplete = !res.hasPriceData;
    var overrideOn = overrideInUse();
    var feeOverridden = state.override.fee !== null && state.override.feeKey === currentFeeKey();
    // 일시불가는 있는데 선택한 약정·관리 조건의 렌탈 요금이 0원(공식몰 미운영)인 경우
    var noRental = !incomplete && res.monthlyFee === 0 && res.lumpSumPrice > 0 && !feeOverridden;

    renderControls(base);
    var cs = $('condSummary');
    if (cs) cs.textContent = conditionSummary(res);
    renderBanner(base, overrideOn);
    renderVerdict(base, res, incomplete, overrideOn, noRental);
    renderCTA(base, res, incomplete, noRental);
    renderBars(res, incomplete, noRental);
    renderDetailTable(res, noRental);
    renderBreakEven(res, incomplete, noRental);
    renderWaterLine(res, incomplete, noRental);
    renderCardMatrix(model, res, incomplete, noRental);
    renderWarnings(base, res, model, incomplete, overrideOn, noRental);
    renderSource(base);
    renderFooter(base);

    syncUrl();
  }

  function setSegSmall(container, value, text) {
    var btn = container.querySelector('button[data-value="' + value + '"] small');
    if (btn) btn.textContent = text;
  }

  function renderControls(base) {
    var sel = $('modelSelect');
    if (sel.value !== base.id) sel.value = base.id;

    Array.prototype.forEach.call($('quickChips').children, function (chip) {
      chip.setAttribute('aria-pressed', chip.dataset.modelId === base.id ? 'true' : 'false');
    });

    function setPressed(segId, value) {
      Array.prototype.forEach.call($(segId).children, function (btn) {
        btn.setAttribute('aria-pressed', btn.dataset.value === String(value) ? 'true' : 'false');
      });
    }
    setPressed('yearsSeg', state.years);
    setPressed('manageSeg', state.manage);
    setPressed('cardTierSeg', state.cardTier);
    setPressed('waterSeg', state.waterKey);

    // 약정·관리방식 중 공식몰에 없는(0원) 조합 표시
    var rental = base.rental || {};
    var anyYearFee = RC.YEARS.some(function (y) {
      var row = rental[y + 'y'] || {};
      return RC.toNonNegInt(row.self) + RC.toNonNegInt(row.visit) > 0;
    });
    RC.YEARS.forEach(function (y) {
      var row = rental[y + 'y'] || {};
      var none = base.verified === true && anyYearFee && (RC.toNonNegInt(row.self) + RC.toNonNegInt(row.visit)) === 0;
      var btn = $('yearsSeg').querySelector('button[data-value="' + y + '"]');
      if (btn) btn.classList.toggle('is-unavailable', none);
      setSegSmall($('yearsSeg'), String(y), none ? '미운영' : (y * 12) + '개월');
    });
    var curRow = rental[state.years + 'y'] || {};
    var curTotal = RC.toNonNegInt(curRow.self) + RC.toNonNegInt(curRow.visit);
    RC.MANAGE_TYPES.forEach(function (mt) {
      var orig = mt === 'self' ? '필터 직접 교체' : '기사 정기 방문';
      var none = base.verified === true && curTotal > 0 && RC.toNonNegInt(curRow[mt]) === 0;
      var btn = $('manageSeg').querySelector('button[data-value="' + mt + '"]');
      if (btn) btn.classList.toggle('is-unavailable', none);
      setSegSmall($('manageSeg'), mt, none ? '미운영' : orig);
    });

    var yh = $('yearsHint');
    if (yh) yh.textContent = (base.verified === true && anyYearFee && RC.YEARS.some(function (y) {
      var row = rental[y + 'y'] || {};
      return (RC.toNonNegInt(row.self) + RC.toNonNegInt(row.visit)) === 0;
    })) ? '일부 약정 미운영' : '';

    $('cardMissed').checked = state.cardMissed;
    $('cashGift').value = String(state.cashGift);
    var pct = RC.CASH_GIFT_MAX > 0 ? (state.cashGift / RC.CASH_GIFT_MAX) * 100 : 0;
    $('cashGift').style.setProperty('--fill', pct + '%');
    $('cashGiftOut').textContent = state.cashGift === 0 ? '0원' : (state.cashGift / 10000) + '만 원';

    $('waterDirectWrap').hidden = state.waterKey !== 'custom';
    if (state.waterKey === 'custom') {
      var wd = $('waterDirect');
      if (document.activeElement !== wd) wd.value = state.waterDirect > 0 ? String(state.waterDirect) : '';
    }

    // 모델 정보
    $('modelBrand').textContent = base.brand;
    $('modelType').textContent = base.type || '유형 미입력';
    var ver = $('modelVerified');
    if (base.verified === true) {
      ver.textContent = '공식몰 확인';
      ver.className = 'pill pill-verified';
    } else {
      ver.textContent = '가격 확인 전';
      ver.className = 'pill pill-unverified';
    }
    $('modelName').textContent = base.model_name;
    $('modelTip').textContent = base.unique_tip ? base.unique_tip : '';

    // 카드 실적 힌트
    var hint = $('cardTierHint');
    var cards = base.affiliate_cards || [];
    var cardData = cards[0] || {};
    var hasCardData = RC.toNonNegInt(cardData.annual_fee) > 0 || RC.toNonNegInt(cardData.discount_300k) > 0 || RC.toNonNegInt(cardData.discount_700k) > 0;
    if (state.cardMissed && state.cardTier !== '0') {
      hint.textContent = '실적 미달 스위치 ON → 0원 기준 계산 중';
      hint.classList.add('is-on');
    } else if (overrideInUse() && (state.override.d300 !== null || state.override.d700 !== null || state.override.cardFee !== null)) {
      hint.textContent = '';
      hint.classList.remove('is-on');
    } else if (!hasCardData) {
      hint.textContent = '제휴카드 할인 미반영';
      hint.classList.remove('is-on');
    } else {
      hint.textContent = '';
      hint.classList.remove('is-on');
    }

    // 테스트 입력 라벨
    $('tFeeLabel').textContent = '월 렌탈료 (원 · ' + state.years + '년 ' + RC.MANAGE_LABEL[state.manage] + ')';
  }

  function renderBanner(base, overrideOn) {
    // 미검증 경고 배너는 개발자 모드(?test=1 / ?admin=1)에서만
    var verifiedCount = state.models.filter(function (m) { return m.verified === true; }).length;
    var show = state.testMode && (base.verified !== true || overrideOn);
    $('unverifiedBanner').hidden = !show;
    if (!show) return;
    $('unverifiedCount').textContent = '공식몰 확인 ' + verifiedCount + ' / ' + state.models.length + ' 모델';
    var textEl = $('unverifiedText');
    if (overrideOn) {
      textEl.innerHTML = '지금은 <b>테스트 입력값</b>으로 계산한 샘플 결과입니다. 공식몰에서 확인한 가격이 <code>rental_models.json</code>에 입력되면 정확한 판정이 됩니다.';
    } else {
      textEl.innerHTML = '이 모델은 아직 공식몰에서 확인한 가격이 입력되지 않아 0원 기준입니다. <b>테스트 입력</b>에서 임시 가격을 넣어 계산해 볼 수 있어요.';
    }
  }

  function renderVerdict(base, res, incomplete, overrideOn, noRental) {
    var card = $('verdictCard');
    card.classList.remove('is-rental', 'is-lump', 'is-neutral');
    var badge = $('verdictBadge');
    var line = $('verdictLine');
    var diff = $('verdictDiff');
    var sample = $('verdictSample');
    var kicker = $('verdictKicker');

    if (incomplete) {
      card.classList.add('is-neutral');
      badge.className = 'verdict-badge is-neutral';
      badge.textContent = '가격 확인 전';
      if (kicker) kicker.textContent = '공식몰 가격이 확인되면 바로 비교해 드려요';
      line.textContent = '아직 공식몰 가격이 확인되지 않은 모델이에요';
      diff.textContent = state.testMode
        ? "위 '🧪 테스트 입력'에서 임시 가격을 넣어 보거나, rental_models.json(또는 CSV)에 공식몰 확인 가격을 입력하면 바로 판정됩니다."
        : '공식몰 확인이 끝난 다른 모델을 선택해 주세요.';
      sample.hidden = true;
      return;
    }

    if (noRental) {
      card.classList.add('is-neutral');
      badge.className = 'verdict-badge is-neutral';
      badge.textContent = '조건 확인 필요';
      if (kicker) kicker.textContent = res.years + '년 ' + RC.MANAGE_LABEL[res.manageType] + ' 조건';
      line.textContent = '선택한 조건의 렌탈 요금이 없어요';
      diff.textContent = '이 모델은 ' + res.years + '년 ' + RC.MANAGE_LABEL[res.manageType] + ' 조건의 렌탈료가 공식몰에 없습니다. 약정기간이나 관리방식을 바꿔 비교해 보세요.';
      sample.hidden = !overrideOn;
      return;
    }

    sample.hidden = !overrideOn;
    var head = conditionSummary(res) + ' 기준';
    if (kicker) kicker.textContent = res.years + '년간 총액 비교';

    if (res.diff === 0) {
      card.classList.add('is-neutral');
      badge.className = 'verdict-badge is-tie';
      badge.textContent = '동일 비용';
      line.textContent = '일시불과 렌탈 총액이 같아요';
      diff.textContent = head + ' · 두 방법 모두 ' + RC.formatWon(res.totalLumpSum);
    } else if (res.winner === 'rental') {
      card.classList.add('is-rental');
      badge.className = 'verdict-badge is-rental';
      badge.textContent = '렌탈 유리';
      line.textContent = '렌탈이 ' + RC.formatWon(res.diff) + ' 저렴해요';
      diff.textContent = head + ' · 일시불 ' + RC.formatWon(res.totalLumpSum) + ' vs 렌탈 ' + RC.formatWon(res.totalRentalWithCard);
    } else {
      card.classList.add('is-lump');
      badge.className = 'verdict-badge is-lump';
      badge.textContent = '일시불 유리';
      line.textContent = '일시불이 ' + RC.formatWon(res.diff) + ' 저렴해요';
      diff.textContent = head + ' · 일시불 ' + RC.formatWon(res.totalLumpSum) + ' vs 렌탈 ' + RC.formatWon(res.totalRentalWithCard);
    }
  }

  function makeCta(item, route, isPrimary, officialUrl) {
    var colorClass = item.key === 'rental' ? 'rental' : 'lump';
    var cls = 'cta ' + (isPrimary ? 'cta-primary ' : 'cta-secondary ') + 'is-' + colorClass;
    var node;
    if (route === 'linked') {
      node = document.createElement('a');
      node.href = item.href;
      node.target = '_blank';
      node.rel = 'noopener noreferrer sponsored';
      cls += ' is-ready';
    } else if (route === 'official') {
      node = document.createElement('a');
      node.href = officialUrl;
      node.target = '_blank';
      node.rel = 'noopener noreferrer';
      cls += ' is-official';
    } else {
      node = document.createElement('button');
      node.type = 'button';
      cls += ' is-pending';
      node.addEventListener('click', function () {
        showToast('이 경로의 제휴 연결을 준비 중이에요. 지금은 공식몰에서 최신 조건을 확인해 주세요.');
      });
    }
    node.className = cls;

    var main = el('span', 'cta-main');
    var labelText = route === 'official' ? item.officialLabel : item.label;
    main.appendChild(el('span', 'cta-label', labelText));
    if (route === 'linked') main.appendChild(el('span', 'cta-arrow', isPrimary ? '→' : '↗'));
    else if (route === 'official') main.appendChild(el('span', 'cta-arrow', '↗'));
    else main.appendChild(el('span', 'cta-chip', '준비 중'));
    node.appendChild(main);

    var subText = route === 'linked' ? item.subLinked
      : route === 'official' ? item.subOfficial
        : item.subPending;
    node.appendChild(el('span', 'cta-sub', subText));
    return node;
  }

  function renderCTA(base, res, incomplete, noRental) {
    var stack = $('ctaStack');
    stack.textContent = '';
    var links = base.links || {};
    var officialUrl = parsePriceNote(base.price_note).url;
    var items = [
      {
        key: 'rental', linkKey: 'rental_cpa',
        label: '렌탈 상담·혜택 확인',
        officialLabel: '공식몰에서 렌탈 조건 확인',
        subLinked: '제휴(CPA) 링크 · 렌탈 혜택·방문관리 조건 확인',
        subOfficial: '제조사 공식몰 제품 페이지 · 최신 조건·프로모션 확인',
        subPending: '제휴 상담 연결 준비 중 · 공식몰에서 조건을 확인하세요',
        href: links.rental_cpa, usable: RC.isUsableLink(links.rental_cpa),
      },
      {
        key: 'lump_sum', linkKey: 'lump_sum_coupang',
        label: '일시불 최저가 확인',
        officialLabel: '공식몰에서 구매가 확인',
        subLinked: '쿠팡 파트너스 · 공식몰 최저가 확인',
        subOfficial: '제조사 공식몰 제품 페이지 · 구매가는 공식몰 기준',
        subPending: '최저가 링크 연결 준비 중 · 공식몰 구매가를 확인하세요',
        href: links.lump_sum_coupang, usable: RC.isUsableLink(links.lump_sum_coupang),
      },
    ];

    var primaryKey = (!incomplete && !noRental && res.diff > 0) ? res.winner : null;
    var ordered = items.slice();
    if (primaryKey) {
      ordered.sort(function (a, b) {
        if (a.key === primaryKey) return -1;
        if (b.key === primaryKey) return 1;
        return 0;
      });
    }
    var officialUsed = false;
    ordered.forEach(function (item) {
      var route = 'pending';
      if (item.usable) route = 'linked';
      else if (officialUrl && !officialUsed) { route = 'official'; officialUsed = true; }
      stack.appendChild(makeCta(item, route, item.key === primaryKey, officialUrl));
    });

    if (incomplete) {
      var note = el('p', 'field-hint', '공식몰 가격이 확인된 모델을 선택하면 더 저렴한 쪽을 강조해 드립니다.');
      note.style.margin = '2px 0 0';
      stack.appendChild(note);
    } else if (noRental) {
      var note2 = el('p', 'field-hint', '선택한 조건의 렌탈 요금이 없어 추천 방향을 정할 수 없습니다.');
      note2.style.margin = '2px 0 0';
      stack.appendChild(note2);
    }
  }

  function barRow(className, label, value, sub, val, maxVal) {
    var row = el('div', 'bar-row ' + className);
    var head = el('div', 'bar-head');
    head.appendChild(el('span', 'bar-label', label));
    head.appendChild(el('span', 'bar-value', value));
    row.appendChild(head);
    if (sub) row.appendChild(el('div', 'bar-sub', sub));
    var track = el('div', 'bar-track');
    var fill = el('div', 'bar-fill');
    var width = maxVal > 0 && val > 0 ? Math.max(3, Math.min(100, Math.round((val / maxVal) * 100))) : 0;
    fill.style.width = width + '%';
    track.appendChild(fill);
    row.appendChild(track);
    return row;
  }

  function renderBars(res, incomplete, noRental) {
    var wrap = $('bars');
    wrap.textContent = '';
    if (noRental) {
      var noR = el('div', 'bars-empty');
      noR.innerHTML = '선택한 조건(' + res.years + '년 ' + RC.MANAGE_LABEL[res.manageType] + ')의 렌탈 요금이 없어 막대를 표시할 수 없어요.<br>약정기간이나 관리방식을 바꿔 보세요.';
      wrap.appendChild(noR);
      return;
    }
    if (incomplete) {
      var empty = el('div', 'bars-empty');
      empty.innerHTML = state.testMode
        ? '가격 입력 전이라 막대를 표시할 수 없어요.<br>위 <b>🧪 테스트 입력</b>에 임시 가격을 넣어 보세요.'
        : '공식몰 가격이 확인된 모델을 선택하면 비교 막대가 표시됩니다.';
      wrap.appendChild(empty);
      return;
    }

    var maxVal = Math.max(res.totalLumpSum, res.totalRentalWithCard, res.cardTier !== '0' ? res.totalRentalBase : 0, res.waterMonthly > 0 ? res.waterTotal : 0);

    wrap.appendChild(barRow(
      'bar-lump', '일시불 총액', RC.formatWon(res.totalLumpSum),
      '일시불가 ' + RC.formatWon(res.lumpSumPrice) + ' + 필터 유지비 ' + RC.formatWon(res.annualFilterCost) + ' × ' + res.years + '년',
      res.totalLumpSum, maxVal
    ));

    var rentalLabel = res.cardTier !== '0' ? '렌탈 총액 (카드 ' + RC.CARD_TIER_SHORT[res.cardTier] + ')' : '렌탈 총액 (카드 미사용 · 실적 미달 포함)';
    var rentalSub = '월 ' + RC.formatWon(res.monthlyFee) + ' − 할인 ' + RC.formatWon(res.monthlyDiscount) + ' = ' + RC.formatWon(res.netMonthlyRental) +
      ' × ' + res.months + '개월' + (res.annualFeeTotal > 0 ? ' + 연회비 ' + RC.formatWon(res.annualFeeTotal) : '') +
      (res.cashGift > 0 ? ' − 사은품 ' + RC.formatWon(res.cashGift) : '');
    wrap.appendChild(barRow('bar-rental', rentalLabel, RC.formatWon(res.totalRentalWithCard), rentalSub, res.totalRentalWithCard, maxVal));

    if (res.cardTier !== '0') {
      wrap.appendChild(barRow(
        'bar-rental-base', '렌탈 총액 (카드 미사용)', RC.formatWon(res.totalRentalBase),
        '월 ' + RC.formatWon(res.monthlyFee) + ' × ' + res.months + '개월' + (res.cashGift > 0 ? ' − 사은품 ' + RC.formatWon(res.cashGift) : ''),
        res.totalRentalBase, maxVal
      ));
    }

    if (res.waterMonthly > 0) {
      wrap.appendChild(barRow(
        'bar-water', '생수 구입 참고 (' + res.months + '개월)', RC.formatWon(res.waterTotal),
        '월 ' + RC.formatWon(res.waterMonthly) + ' × ' + res.months + '개월 · 정수기 없이 생수를 살 때',
        res.waterTotal, maxVal
      ));
    }
  }

  function renderDetailTable(res, noRental) {
    var table = $('detailTable');
    table.textContent = '';
    var thead = document.createElement('thead');
    var htr = document.createElement('tr');
    ['구분', '계산 내역', '금액'].forEach(function (h, i) {
      var th = el('th', null, h);
      if (i === 2) th.style.textAlign = 'right';
      htr.appendChild(th);
    });
    thead.appendChild(htr);
    table.appendChild(thead);

    var tbody = document.createElement('tbody');
    var lastKind = '';
    function row(kind, text, amount, cls, numCls) {
      var tr = document.createElement('tr');
      if (cls) tr.className = cls;
      var showKind = kind && (kind !== lastKind || cls === 'is-total');
      var kindCls = kind === '일시불' ? 'kind-lump' : kind === '렌탈' ? 'kind-rental' : 'kind-ref';
      tr.appendChild(el('td', 'kind ' + kindCls, showKind ? kind : ''));
      lastKind = kind;
      tr.appendChild(el('td', null, text));
      var td = el('td', 'num' + (numCls ? ' ' + numCls : ''), amount);
      tr.appendChild(td);
      tbody.appendChild(tr);
    }

    row('일시불', '구매가', RC.formatWon(res.lumpSumPrice));
    row('일시불', '필터 유지비 (연 ' + RC.formatWon(res.annualFilterCost) + ' × ' + res.years + '년)', '+' + RC.formatWon(res.annualFilterCost * res.years));
    row('일시불', '총액', RC.formatWon(res.totalLumpSum), 'is-total');

    if (noRental) {
      row('렌탈', res.years + '년 ' + RC.MANAGE_LABEL[res.manageType] + ' 요금 없음 (공식몰 미운영)', '—');
      table.appendChild(tbody);
      return;
    }

    row('렌탈', '월 렌탈료 (' + RC.formatWon(res.monthlyFee) + ' × ' + res.months + '개월)', RC.formatWon(res.monthlyFee * res.months));
    if (res.cardTier !== '0') {
      row('렌탈', '제휴카드 할인 (' + RC.formatWon(res.monthlyDiscount) + ' × ' + res.months + '개월)', '−' + RC.formatWon(res.monthlyDiscount * res.months), null, 'neg');
      row('렌탈', '제휴카드 연회비 (' + RC.formatWon(res.annualFee) + ' × ' + res.years + '년)', '+' + RC.formatWon(res.annualFeeTotal));
    } else {
      row('렌탈', '제휴카드 할인 (미사용 · 실적 미달 포함 0원)', '−' + RC.formatWon(0));
    }
    if (res.cashGift > 0) {
      row('렌탈', '현금 사은품', '−' + RC.formatWon(res.cashGift), null, 'neg');
    }
    row('렌탈', '총액 (' + (res.cardTier === '0' ? '카드 미사용' : '카드 적용') + ')', RC.formatWon(res.totalRentalWithCard), 'is-total');

    if (res.cardTier !== '0') {
      row('참고', '렌탈 총액 (카드 미사용)', RC.formatWon(res.totalRentalBase));
    }
    if (res.waterMonthly > 0) {
      row('참고', '생수 구입 (월 ' + RC.formatWon(res.waterMonthly) + ' × ' + res.months + '개월)', RC.formatWon(res.waterTotal));
    }
    table.appendChild(tbody);
  }

  function renderBreakEven(res, incomplete, noRental) {
    var value = $('beValue');
    var note = $('beNote');
    if (incomplete) {
      value.textContent = '—';
      note.textContent = '가격을 입력하면 손익분기점이 자동으로 계산됩니다.';
      return;
    }
    if (noRental) {
      value.textContent = '—';
      note.textContent = '선택한 조건의 렌탈 요금이 없어 손익분기점을 계산할 수 없어요.';
      return;
    }
    if (res.breakEvenMonths === null) {
      value.textContent = '손익분기 없음';
      note.textContent = '월 렌탈 순부담(' + RC.formatWon(res.netMonthlyRental) + ')이 월 필터 유지비(' + RC.formatWon(Math.round(res.annualFilterCost / 12)) + ') 이하라, 렌탈 누적 지출이 일시불을 앞지르지 않는 구조입니다.';
      return;
    }
    if (res.breakEvenMonths === 0) {
      value.textContent = '0개월 (처음부터)';
      note.textContent = '일시불 구매가에서 사은품을 뺀 금액이 0원 이하라 처음부터 일시불이 앞섭니다.';
      return;
    }
    value.textContent = '약 ' + RC.formatMonths(res.breakEvenMonths) + ' 후';
    var monthlyDiff = Math.round(res.netMonthlyRental - res.annualFilterCost / 12);
    var within = res.breakEvenMonths <= res.months;
    note.textContent = "매달 '렌탈 순부담 − 필터비' 차액(약 " + RC.formatWon(monthlyDiff) + ")으로 (일시불가 − 사은품)을 따라잡는 개월 수입니다. 약정 " + res.months + '개월 안에는 ' + (within ? '이 시점이 옵니다.' : '이 시점이 오지 않습니다.');
  }

  function savingText(saving) {
    if (saving >= 0) return RC.formatWon(saving) + ' 절약';
    return '오히려 ' + RC.formatWon(-saving) + ' 더 비쌈';
  }

  function renderWaterLine(res, incomplete, noRental) {
    var box = $('waterLine');
    if (res.waterMonthly <= 0) {
      box.hidden = true;
      box.textContent = '';
      return;
    }
    box.hidden = false;
    box.textContent = '';
    var head = el('div');
    head.appendChild(el('b', null, '생수 참고선'));
    head.appendChild(document.createTextNode(' · 월 ' + RC.formatWon(res.waterMonthly) + ' × ' + res.months + '개월 = ' + RC.formatWon(res.waterTotal)));
    box.appendChild(head);
    if (!incomplete && !noRental) {
      var detail = el('div');
      detail.appendChild(document.createTextNode('생수 대비 — 일시불: ' + savingText(res.lumpSumSavingVsWater)));
      detail.appendChild(el('span', 'water-sep', '|'));
      detail.appendChild(document.createTextNode('렌탈: ' + savingText(res.rentalSavingVsWater)));
      box.appendChild(detail);
    }
  }

  function renderCardMatrix(model, res, incomplete, noRental) {
    var table = $('cardMatrixTable');
    table.textContent = '';
    var matrix = RC.calcCardMatrix(model, {
      years: state.years,
      manageType: state.manage,
      cardTier: effectiveCardTier(),
      cashGift: state.cashGift,
      waterMonthly: 0,
    });
    var blank = incomplete || noRental;

    var thead = document.createElement('thead');
    var htr = document.createElement('tr');
    [['전월 실적', 'left'], ['월 할인', 'right'], ['렌탈 총액', 'right'], ['더 저렴한 쪽', 'right']].forEach(function (pair) {
      var th = el('th', null, pair[0]);
      th.style.textAlign = pair[1];
      htr.appendChild(th);
    });
    thead.appendChild(htr);
    table.appendChild(thead);

    var compactTierLabel = { '0': '미사용·실적미달', '300k': '30만 실적', '700k': '70만 실적' };
    var tbody = document.createElement('tbody');
    var activeTier = effectiveCardTier();
    matrix.forEach(function (entry) {
      var tr = document.createElement('tr');
      if (entry.tierKey === activeTier) tr.className = 'is-active';
      tr.appendChild(el('td', null, compactTierLabel[entry.tierKey] || entry.tierLabel));
      tr.appendChild(el('td', 'num', RC.formatWon(entry.monthlyDiscount)));
      tr.appendChild(el('td', 'num', blank ? '—' : RC.formatWon(entry.totalRentalWithCard)));
      var deltaCell;
      if (blank) {
        deltaCell = el('td', 'num muted', '—');
      } else if (entry.deltaVsLumpSum > 0) {
        deltaCell = el('td', 'num bad', '일시불 ' + RC.formatWonShort(entry.deltaVsLumpSum) + ' 저렴');
      } else if (entry.deltaVsLumpSum < 0) {
        deltaCell = el('td', 'num good', '렌탈 ' + RC.formatWonShort(-entry.deltaVsLumpSum) + ' 저렴');
      } else {
        deltaCell = el('td', 'num muted', '동일');
      }
      tr.appendChild(deltaCell);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);

    var note = $('cardMatrixNote');
    var tier0 = matrix[0];
    if (noRental) {
      note.textContent = '선택한 조건의 렌탈 요금이 없어 실적별 비교를 표시할 수 없어요. 약정기간·관리방식을 바꿔 보세요.';
    } else if (incomplete) {
      note.textContent = '공식몰 가격이 확인되면 각 실적별 차이가 표시됩니다.';
    } else if (res.cardTier !== '0') {
      var lossIfMissed = res.totalRentalWithCard - tier0.totalRentalWithCard;
      note.textContent = RC.CARD_TIER_SHORT[res.cardTier] + ' 기준입니다(연회비 ' + RC.formatWon(res.annualFeeTotal) + ' 포함). 실적을 못 채우면 렌탈 총액이 ' + RC.formatWon(lossIfMissed) + ' 늘어납니다.';
    } else if (state.cardMissed && state.cardTier !== '0') {
      var chosen = matrix.filter(function (e) { return e.tierKey === state.cardTier; })[0];
      note.textContent = "'실적 미달' 스위치가 켜져 있어 0원 기준으로 계산 중입니다. 실적(" + RC.CARD_TIER_SHORT[state.cardTier] + ")을 채우면 렌탈 총액이 " + RC.formatWon(chosen.totalRentalWithCard) + ' 가 됩니다.';
    } else {
      note.textContent = '현재 카드 미사용·실적 미달(0원) 기준입니다. 제휴카드 할인을 받으려면 전월 실적별 총액을 위 표에서 비교해 보세요.';
    }
  }

  function warnItem(title, body, danger) {
    var li = el('li', danger ? 'is-danger' : null);
    li.appendChild(el('b', null, title));
    li.appendChild(document.createTextNode(body));
    return li;
  }

  function renderWarnings(base, res, model, incomplete, overrideOn, noRental) {
    var list = $('warnList');
    list.textContent = '';

    list.appendChild(warnItem(
      '중도해지 위약금',
      '렌탈은 약정기간 중 해지하면 남은 기간 렌탈료·설치비 반환금 등 위약금이 발생할 수 있습니다. 이사·해외이주·일시불 전환 계획이 있다면 약정기간(현재 ' + res.years + '년)을 짧게 잡는 편이 안전합니다.',
      true
    ));

    // 카드 경고
    var matrix = RC.calcCardMatrix(model, {
      years: state.years, manageType: state.manage, cardTier: effectiveCardTier(),
      cashGift: state.cashGift, waterMonthly: 0,
    });
    var tier0 = matrix[0];
    if (res.cardTier !== '0') {
      list.appendChild(warnItem(
        '전월 실적 미달 시 할인 제외',
        '제휴카드 할인은 전월 실적을 채워야 받는 조건입니다. 실적을 못 채우면 할인이 0원으로 돌아가 렌탈 총액이 ' + RC.formatWon(res.totalRentalWithCard - tier0.totalRentalWithCard) + ' 늘어납니다. 연회비 ' + RC.formatWon(res.annualFee) + ' × ' + res.years + '년 = ' + RC.formatWon(res.annualFeeTotal) + '은 할인과 별개로 나가는 돈입니다.'
      ));
    } else if (state.cardMissed && state.cardTier !== '0') {
      var chosen = matrix.filter(function (e) { return e.tierKey === state.cardTier; })[0];
      list.appendChild(warnItem(
        '실적 미달 → 할인 0원 재계산 중',
        "스위치가 켜져 있어 할인 0원 기준으로 계산했습니다. 실적(" + RC.CARD_TIER_SHORT[state.cardTier] + ")을 채우면 렌탈 총액이 " + RC.formatWon(chosen.totalRentalWithCard) + ' 로 줄어들지만, 연회비 ' + RC.formatWon(chosen.annualFeeTotal) + '이 별도로 나갑니다.'
      ));
    } else {
      list.appendChild(warnItem(
        '전월 실적·카드 연회비',
        "지금은 제휴카드를 쓰지 않는 조건입니다. 카드 할인을 받으려면 전월 실적·연회비·할인 한도를 확인하고 위에서 '30만 원' 또는 '70만 원'을 선택해 다시 계산해 보세요."
      ));
    }

    // 가격 검증 / 샘플 (테스트 입력을 쓰는 중이면 검증 여부와 무관하게 샘플 경고)
    if (overrideOn) {
      list.appendChild(warnItem(
        '샘플 계산 (테스트 입력값)',
        '지금 금액은 화면에서 직접 입력한 임시 가격으로 계산한 결과입니다. 실제 계약 전 반드시 공식몰·상담에서 가격을 확인하세요. (입력값은 저장·전송되지 않습니다.)'
      ));
    } else if (base.verified !== true) {
      list.appendChild(warnItem(
        '공식몰 가격 확인 전',
        state.testMode
          ? '이 모델은 아직 공식몰에서 확인한 가격이 rental_models.json에 입력되지 않았습니다(0원). 테스트 입력으로 미리 계산해 보거나, CSV에 실제 가격을 채워 반영해 주세요.'
          : '이 모델은 아직 공식몰 가격이 확인되지 않았어요. 공식몰 확인이 끝난 다른 모델을 선택해 주세요.'
      ));
    }
    if (noRental) {
      list.appendChild(warnItem(
        '선택한 조건의 렌탈 요금 없음',
        '이 모델은 ' + res.years + '년 ' + RC.MANAGE_LABEL[res.manageType] + ' 조건을 운영하지 않거나 공식몰에 요금이 없습니다. 약정기간·관리방식을 바꿔 다시 확인하세요.'
      ));
    } else if (!incomplete) {
      var zeros = [];
      if (res.lumpSumPrice === 0) zeros.push('일시불 구매가');
      if (res.monthlyFee === 0) zeros.push(res.years + '년 ' + RC.MANAGE_LABEL[res.manageType] + ' 월 렌탈료');
      if (zeros.length) {
        list.appendChild(warnItem(
          '0원으로 입력된 항목',
          zeros.join(', ') + '가 0원입니다. 미입력이거나 테스트 값이라면 실제 금액을 넣어 다시 확인하세요.'
        ));
      }
    }

    // 사은품
    if (res.cashGift > 0) {
      list.appendChild(warnItem(
        '현금 사은품 ' + RC.formatWon(res.cashGift) + ' 반영',
        '사은품은 가입 조건·카드·프로모션에 따라 달라지고, 중도해지·약정 만료 시 반환·정산 조건이 붙을 수 있습니다.'
      ));
    } else {
      list.appendChild(warnItem(
        '현금 사은품 미반영',
        '사은품을 받는 조건이라면 위 슬라이더로 0~50만 원을 조절해 실총액을 다시 확인하세요.'
      ));
    }

    list.appendChild(warnItem(
      '총액에 안 들어가는 비용',
      '부가세·설치비·철거비·추가 옵션(얼음통, 커피 캡슐 등)은 위 계산에 포함되지 않았습니다. 계약서에서 총 부담금과 위약금 조항을 꼭 확인하세요.'
    ));
  }

  function renderSource(base) {
    var parsed = parsePriceNote(base.price_note);
    var updated = state.data && state.data.updated_at ? String(state.data.updated_at).replace(/-/g, '.') : '';
    $('sourceMeta').textContent = (updated ? '가격 확인일 ' + updated + ' · ' : '') +
      '제조사 공식몰·고객센터 공개 가격 기준 · 프로모션·설치 조건에 따라 달라질 수 있습니다';

    var cur = $('sourceCurrent');
    cur.textContent = '';
    if (base.verified === true) {
      var head = el('div', 'source-current-head');
      head.appendChild(el('span', 'source-badge', '현재 모델'));
      head.appendChild(el('span', 'source-model', base.model_name));
      cur.appendChild(head);
      if (parsed.url) {
        var link = document.createElement('a');
        link.className = 'source-link';
        link.href = parsed.url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.appendChild(el('span', 'source-link-label', base.brand + ' 공식몰에서 확인'));
        link.appendChild(el('span', 'source-arrow', '↗'));
        link.appendChild(el('span', 'source-host', parsed.url.replace(/^https?:\/\//, '').split('/')[0]));
        cur.appendChild(link);
      } else {
        cur.appendChild(el('p', 'source-none', '공식몰 출처 URL이 확인되지 않았습니다.'));
      }
      if (parsed.detail) cur.appendChild(el('p', 'source-note', parsed.detail));
    } else {
      cur.appendChild(el('p', 'source-none', '이 모델은 공식몰 가격·출처가 아직 확인되지 않았습니다.'));
    }

    var verifiedModels = state.models.filter(function (m) { return m.verified === true; });
    var list = $('sourceList');
    list.textContent = '';
    verifiedModels.forEach(function (m) {
      var p = parsePriceNote(m.price_note);
      var li = el('li');
      li.appendChild(el('span', 'source-list-name', m.brand + ' · ' + m.model_name));
      if (p.url) {
        var a = document.createElement('a');
        a.href = p.url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.textContent = '공식몰 ↗';
        li.appendChild(a);
      }
      list.appendChild(li);
    });
    $('sourceAllCount').textContent = '(' + verifiedModels.length + '개)';
  }

  function renderFooter(base) {
    var verifiedCount = state.models.filter(function (m) { return m.verified === true; }).length;
    var sv = state.data && state.data.schema_version ? state.data.schema_version : '1.0';
    $('footerMeta').textContent = '데이터 schema v' + sv + ' · 모델 ' + state.models.length + '개 · 공식몰 확인 ' + verifiedCount + '/' + state.models.length +
      ' · 현재 모델 ' + base.id + (state.showAll ? ' · 전체 노출(?all=1)' : '') + (state.testMode ? ' · 테스트 모드' : '');
  }

  document.addEventListener('DOMContentLoaded', init);
})();
