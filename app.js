/* ============================================================
 * 정수기 일시불 vs 렌탈 실총액 비교기 — UI 로직
 * · 순수 정적: 서버·DB·로그인·개인정보 수집 없음
 * · 데이터: 같은 폴더의 rental_models.json (fetch)
 * · 계산: calc.js (window.RentalCalc) — Python 선계산과 동일 공식
 * ============================================================ */
(function () {
  'use strict';

  var RC = window.RentalCalc;
  function $(id) { return document.getElementById(id); }

  var TEST_INPUT_IDS = ['tLump', 'tFilter', 'tFee', 'tCardFee', 'tD300', 'tD700'];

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

  function getBaseModel() {
    for (var i = 0; i < state.models.length; i++) {
      if (state.models[i].id === state.modelId) return state.models[i];
    }
    return state.models[0];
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
      if (!state.models.some(function (m) { return m.id === state.modelId; })) state.modelId = state.models[0].id;

      buildModelSelect();
      buildBrandChips();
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
  function brandsInOrder() {
    var out = [];
    state.models.forEach(function (m) { if (out.indexOf(m.brand) < 0) out.push(m.brand); });
    return out;
  }

  function buildModelSelect() {
    var sel = $('modelSelect');
    sel.textContent = '';
    var groups = {};
    brandsInOrder().forEach(function (b) { groups[b] = []; });
    state.models.forEach(function (m) { groups[m.brand].push(m); });
    brandsInOrder().forEach(function (brand) {
      var og = document.createElement('optgroup');
      og.label = brand;
      groups[brand].forEach(function (m) {
        var opt = document.createElement('option');
        opt.value = m.id;
        opt.textContent = m.model_name;
        og.appendChild(opt);
      });
      sel.appendChild(og);
    });
  }

  function buildBrandChips() {
    var wrap = $('brandChips');
    wrap.textContent = '';
    brandsInOrder().forEach(function (brand) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chip';
      btn.dataset.brand = brand;
      btn.textContent = brand;
      btn.addEventListener('click', function () {
        var first = state.models.filter(function (m) { return m.brand === brand; })[0];
        if (first) selectModel(first.id);
      });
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

    renderControls(base);
    var cs = $('condSummary');
    if (cs) cs.textContent = conditionSummary(res);
    renderBanner(base, overrideOn);
    renderVerdict(base, res, incomplete, overrideOn);
    renderCTA(base, res, incomplete);
    renderBars(res, incomplete);
    renderDetailTable(res);
    renderBreakEven(res, incomplete);
    renderWaterLine(res, incomplete);
    renderCardMatrix(model, res, incomplete);
    renderWarnings(base, res, model, incomplete, overrideOn);
    renderFooter(base);

    syncUrl();
  }

  function renderControls(base) {
    var sel = $('modelSelect');
    if (sel.value !== base.id) sel.value = base.id;

    Array.prototype.forEach.call($('brandChips').children, function (chip) {
      chip.setAttribute('aria-pressed', chip.dataset.brand === base.brand ? 'true' : 'false');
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
      ver.textContent = '가격 검증 완료';
      ver.className = 'pill pill-verified';
    } else {
      ver.textContent = '가격 검증 전 · 샘플';
      ver.className = 'pill pill-unverified';
    }
    $('modelName').textContent = base.model_name;
    $('modelTip').textContent = base.unique_tip ? '💡 ' + base.unique_tip : '';

    var verifiedCount = state.models.filter(function (m) { return m.verified === true; }).length;
    $('dataStatus').textContent = '가격 검증 ' + verifiedCount + ' / ' + state.models.length;

    // 카드 실적 힌트
    var hint = $('cardTierHint');
    if (state.cardMissed && state.cardTier !== '0') {
      hint.textContent = '실적 미달 스위치 ON → 0원 기준 계산 중';
      hint.classList.add('is-on');
    } else if (state.cardMissed && state.cardTier === '0') {
      hint.textContent = '';
      hint.classList.remove('is-on');
    } else {
      hint.textContent = '';
      hint.classList.remove('is-on');
    }

    // 테스트 입력 라벨
    $('tFeeLabel').textContent = '월 렌탈료 (원 · ' + state.years + '년 ' + RC.MANAGE_LABEL[state.manage] + ')';
  }

  function renderBanner(base, overrideOn) {
    var verifiedCount = state.models.filter(function (m) { return m.verified === true; }).length;
    var show = base.verified !== true;
    $('unverifiedBanner').hidden = !show;
    if (!show) return;
    $('unverifiedCount').textContent = '가격 검증 ' + verifiedCount + ' / ' + state.models.length + ' 모델';
    var textEl = $('unverifiedText');
    if (overrideOn) {
      textEl.innerHTML = '지금은 <b>테스트 입력값</b>으로 계산한 샘플 결과입니다. 공식몰에서 확인한 가격이 <code>rental_models.json</code>에 입력되면 정확한 판정이 됩니다.';
    } else {
      textEl.innerHTML = '이 모델은 아직 공식몰에서 확인한 가격이 입력되지 않아 0원 기준입니다. <b>테스트 입력</b>에서 임시 가격을 넣어 계산해 볼 수 있어요.';
    }
  }

  function renderVerdict(base, res, incomplete, overrideOn) {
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
      badge.textContent = '가격 입력 전';
      if (kicker) kicker.textContent = '가격을 입력하면 바로 비교해 드려요';
      line.textContent = '아직 공식몰 가격이 입력되지 않았어요';
      diff.textContent = "위 '🧪 테스트 입력'에서 임시 가격을 넣어 보거나, rental_models.json(또는 CSV)에 공식몰 확인 가격을 입력하면 바로 판정됩니다.";
      sample.hidden = true;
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

  function makeCta(item, isPrimary) {
    var colorClass = item.key === 'rental' ? 'rental' : 'lump';
    var cls = 'cta ' + (isPrimary ? 'cta-primary ' : 'cta-secondary ') + 'is-' + colorClass;
    if (!item.usable) cls += ' is-unlinked';

    var node;
    if (item.usable) {
      node = document.createElement('a');
      node.href = item.href;
      node.target = '_blank';
      node.rel = 'noopener noreferrer sponsored';
    } else {
      node = document.createElement('button');
      node.type = 'button';
      node.addEventListener('click', function () {
        showToast('제휴 링크가 아직 입력되지 않았습니다. rental_models.json → links.' + item.linkKey + ' 에 주소를 넣어 주세요.');
      });
    }
    node.className = cls;

    var main = el('span', 'cta-main');
    main.appendChild(el('span', null, item.label));
    if (item.usable) {
      main.appendChild(el('span', 'cta-arrow', isPrimary ? '→' : '↗'));
    } else {
      main.appendChild(el('span', 'cta-chip', '링크 입력 전'));
    }
    node.appendChild(main);
    node.appendChild(el('span', 'cta-sub', item.sub));
    return node;
  }

  function renderCTA(base, res, incomplete) {
    var stack = $('ctaStack');
    stack.textContent = '';
    var links = base.links || {};
    var items = [
      {
        key: 'rental', linkKey: 'rental_cpa',
        label: '렌탈 상담·혜택 확인',
        sub: '제휴(CPA) 링크 · 렌탈 혜택·방문관리 조건 확인',
        href: links.rental_cpa, usable: RC.isUsableLink(links.rental_cpa),
      },
      {
        key: 'lump_sum', linkKey: 'lump_sum_coupang',
        label: '일시불 최저가 확인',
        sub: '쿠팡 파트너스 · 공식몰 최저가 확인',
        href: links.lump_sum_coupang, usable: RC.isUsableLink(links.lump_sum_coupang),
      },
    ];

    var primaryKey = (!incomplete && res.diff > 0) ? res.winner : null;
    var ordered = items.slice();
    if (primaryKey) {
      ordered.sort(function (a, b) {
        if (a.key === primaryKey) return -1;
        if (b.key === primaryKey) return 1;
        return 0;
      });
    }
    ordered.forEach(function (item) {
      stack.appendChild(makeCta(item, item.key === primaryKey));
    });

    if (incomplete) {
      var note = el('p', 'field-hint', '가격 입력 전에는 추천 방향을 정할 수 없어 두 버튼 모두 강조하지 않았습니다.');
      note.style.margin = '2px 0 0';
      stack.appendChild(note);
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

  function renderBars(res, incomplete) {
    var wrap = $('bars');
    wrap.textContent = '';
    if (incomplete) {
      var empty = el('div', 'bars-empty');
      empty.innerHTML = '가격 입력 전이라 막대를 표시할 수 없어요.<br>위 <b>🧪 테스트 입력</b>에 임시 가격을 넣어 보세요.';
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

  function renderDetailTable(res) {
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

  function renderBreakEven(res, incomplete) {
    var value = $('beValue');
    var note = $('beNote');
    if (incomplete) {
      value.textContent = '—';
      note.textContent = '가격을 입력하면 손익분기점이 자동으로 계산됩니다.';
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

  function renderWaterLine(res, incomplete) {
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
    if (!incomplete) {
      var detail = el('div');
      detail.appendChild(document.createTextNode('생수 대비 — 일시불: ' + savingText(res.lumpSumSavingVsWater)));
      detail.appendChild(el('span', 'water-sep', '|'));
      detail.appendChild(document.createTextNode('렌탈: ' + savingText(res.rentalSavingVsWater)));
      box.appendChild(detail);
    }
  }

  function renderCardMatrix(model, res, incomplete) {
    var table = $('cardMatrixTable');
    table.textContent = '';
    var matrix = RC.calcCardMatrix(model, {
      years: state.years,
      manageType: state.manage,
      cardTier: effectiveCardTier(),
      cashGift: state.cashGift,
      waterMonthly: 0,
    });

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
      tr.appendChild(el('td', 'num', incomplete ? '—' : RC.formatWon(entry.totalRentalWithCard)));
      var deltaCell;
      if (incomplete) {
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
    if (incomplete) {
      note.textContent = '가격 입력 후 각 실적별 차이가 표시됩니다.';
    } else if (res.cardTier !== '0') {
      var lossIfMissed = res.totalRentalWithCard - tier0.totalRentalWithCard;
      note.textContent = RC.CARD_TIER_SHORT[res.cardTier] + ' 기준입니다(연회비 ' + RC.formatWon(res.annualFeeTotal) + ' 포함). 실적을 못 채우면 렌탈 총액이 ' + RC.formatWon(lossIfMissed) + ' 늘어납니다.';
    } else if (state.cardMissed && state.cardTier !== '0') {
      var chosen = matrix.filter(function (e) { return e.tierKey === state.cardTier; })[0];
      note.textContent = "'실적 미달' 스위치가 켜져 있어 0원 기준으로 계산 중입니다. 실적(" + RC.CARD_TIER_SHORT[state.cardTier] + ")을 채우면 렌탈 총액이 " + RC.formatWon(chosen.totalRentalWithCard) + ' 가 됩니다.';
    } else {
      note.textContent = '현재 카드 미사용·실적 미달(0원) 기준입니다. 카드를 쓰려면 위 표에서 실적별 총액을 먼저 비교해 보세요.';
    }
  }

  function warnItem(title, body, danger) {
    var li = el('li', danger ? 'is-danger' : null);
    li.appendChild(el('b', null, title));
    li.appendChild(document.createTextNode(body));
    return li;
  }

  function renderWarnings(base, res, model, incomplete, overrideOn) {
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
        '지금 금액은 화면에서 직접 입력한 임시 가격으로 계산한 결과입니다. 실제 계약 전 반드시 공식몰·상담에서 가격을 확인하고, rental_models.json에 반영해 주세요. (입력값은 저장·전송되지 않습니다.)'
      ));
    } else if (base.verified !== true) {
      list.appendChild(warnItem(
        '공식몰 가격 검증 전',
        '이 모델은 아직 공식몰에서 확인한 가격이 rental_models.json에 입력되지 않았습니다(0원). 테스트 입력으로 미리 계산해 보거나, CSV에 실제 가격을 채워 반영해 주세요.'
      ));
    }
    if (!incomplete) {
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

  function renderFooter(base) {
    var verifiedCount = state.models.filter(function (m) { return m.verified === true; }).length;
    var sv = state.data && state.data.schema_version ? state.data.schema_version : '1.0';
    $('footerMeta').textContent = '데이터 schema v' + sv + ' · 모델 ' + state.models.length + '개 · 가격 검증 ' + verifiedCount + '/' + state.models.length +
      ' · 현재 모델 ' + base.id;
  }

  document.addEventListener('DOMContentLoaded', init);
})();
