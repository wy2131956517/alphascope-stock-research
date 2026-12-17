(function () {
  'use strict';
  if (window.__AI_PLAN_READY) return;
  window.__AI_PLAN_READY = true;

  var BP = window.__BP_DATA || { plans: [], meta: {} };
  var PLANS = BP.plans || [];
  var META = BP.meta || {};
  var UPDATED_AT = window.__AI_UPDATED_AT || META.updated_at || '';
  var BY = {};
  PLANS.forEach(function (p) { if (p && p.s != null) BY[String(p.s)] = p; });

  var RAW_DIR = window.__AI_DIR && window.__AI_DIR.length ? window.__AI_DIR : PLANS.map(function (p) { return [p.s, p.n, '']; });
  var DIR = [];
  var DIR_BY_CODE = {};
  for (var di = 0; di < RAW_DIR.length; di++) {
    var d = RAW_DIR[di];
    if (!d || !d[0] || !d[1]) continue;
    var row = { code: String(d[0]).trim(), name: String(d[1]).replace(/\s+/g, ''), py: String(d[2] || '').trim() };
    DIR.push(row);
    DIR_BY_CODE[row.code] = row;
  }
  if (!DIR.length) {
    PLANS.forEach(function (p) {
      var row2 = { code: String(p.s), name: String(p.n), py: '' };
      DIR.push(row2); DIR_BY_CODE[row2.code] = row2;
    });
  }

  var ALIASES = {
    '茅台': '600519', '中海油': '600938', '海油': '600938', '光大': '601818', '邮储': '601658',
    '招行': '600036', '工行': '601398', '建行': '601939', '农行': '601288', '中行': '601988',
    '交行': '601328', '神华': '601088', '长电': '600900', '平安': '601318', '移动': '600941',
    '太平': '601319', '人保': '601319', '中石油': '601857', '中石化': '600028', '比亚迪': '002594'
  };
  var COLORS = ['#1d4ed8', '#2563eb', '#3b82f6', '#60a5fa', '#93c5fd', '#bfdbfe', '#7dd3fc', '#38bdf8', '#0ea5e9', '#0284c7'];
  var CASH_COLOR = '#eab308';
  var LS_KEY = 'as_ai_plan_ai_cfg_v1';

  var app = {
    syms: [],
    active: '',
    st: {},
    scn: 'base',
    aiCfg: loadCfg()
  };
  var composing = false;
  var searchTimer = null;
  var renderTimer = null;
  var histComposing = false;
  var histSearchTimer = null;
  var histRenderTimer = null;
  var HIST = {
    loaded: false, loading: false, data: null, dv: null, rawDv: null, dateIdx: null,
    queue: [], sym: '', start: '', end: '', capital: 365, mode: 'plan',
    footPlan: '', footHist: '', urlApplied: false
  };
  var HOLD = {
    sym: '', ex: '', sell: '', target: '', capital: 365, foot: '', last: null, forceEx: '',
    buyMode: 'ex', buyPrice: '', buyStart: '', ktab: 'kline', krange: 'holding', kgran: ''
  };
  var KLINE = {
    cache: {}, sym: '', rows: [], loading: false, err: '', seq: 0, view: null
  };
  var KLINE_RANGES = [
    ['2014-12-01', '2017-06-30'], ['2017-06-01', '2019-12-31'], ['2019-12-01', '2022-06-30'],
    ['2022-06-01', '2025-01-31'], ['2024-12-01', '2026-12-31']
  ];
  var HOLD_PRESETS = {
    gd2024: { sym: '601818', ex: '2024-07-24', sell: '2025-06-30', target: '', capital: 365 },
    gd2024_425: { sym: '601818', ex: '2024-07-24', sell: '2025-06-30', target: '4.25', capital: 365 },
    gd2020: { sym: '601818', ex: '2020-06-24', sell: '2025-06-30', target: '', capital: 365 },
    gd2022: { sym: '601818', ex: '2022-06-29', sell: '2025-06-30', target: '', capital: 365 },
    gd_price305: { sym: '601818', buyMode: 'price', buyPrice: '3.05', buyStart: '2023-01-01', sell: '2025-06-30', target: '', capital: 365 }
  };
  var holdComposing = false;
  var holdSearchTimer = null;
  var holdRenderTimer = null;
  var HIST_PRESETS = {
    gd2020: { sym: '601818', start: '2020-01-02', capital: 365 },
    gd2020mid: { sym: '601818', start: '2020-06-23', capital: 365 },
    yc2020: { sym: '601658', start: '2020-01-02', capital: 365 },
    mt2020: { sym: '600519', start: '2020-01-02', capital: 365 }
  };

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function norm(s) {
    return String(s == null ? '' : s).replace(/[\u200B-\u200D\uFEFF]/g, '').replace(/\s+/g, ' ').trim();
  }
  function num(v, d) { v = Number(v); return isFinite(v) ? v : (d == null ? 0 : d); }
  function round2(x) { return Math.round(Number(x) * 100) / 100; }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function f0(x) { x = Number(x); return isFinite(x) ? Math.round(x).toLocaleString('zh-CN') : '—'; }
  function f1(x) { x = Number(x); return isFinite(x) ? x.toFixed(1) : '—'; }
  function f2(x) { x = Number(x); return isFinite(x) ? x.toFixed(2) : '—'; }
  function pct(x, d, sign) {
    x = Number(x); if (!isFinite(x)) return '—'; d = d == null ? 1 : d;
    return (sign === false ? '' : (x > 0 ? '+' : '')) + x.toFixed(d) + '%';
  }
  function wan(x) { x = Number(x); return isFinite(x) ? (x / 10000).toFixed(1) : '—'; }
  function safePct(x, d) { x = Number(x); return isFinite(x) ? (x > 0 ? '+' : '') + x.toFixed(d == null ? 1 : d) + '%' : '—'; }

  function loadCfg() {
    try { return JSON.parse(localStorage.getItem(LS_KEY) || '{}') || {}; }
    catch (e) { return {}; }
  }
  function saveCfg(c) {
    try { localStorage.setItem(LS_KEY, JSON.stringify(c || {})); } catch (e) {}
  }

  // ==================== 状态 ====================
  function weightsOf(preset) {
    if (preset === '3') return [100 / 3, 100 / 3, 100 / 3];
    if (preset === '5') return [20, 20, 20, 20, 20];
    if (preset === '10') return [10, 10, 10, 10, 10, 10, 10, 10, 10, 10];
    return [15, 25, 50]; // 金字塔，合计 90%，留 10% 现金垫
  }
  function growthBasis(p) {
    var price = num(p.price, 0), roe = num(p.roe, NaN), pe = num(p.pe, NaN), dps = num(p.dps, 0);
    var payout = null;
    if (price > 0 && pe > 0 && dps > 0) {
      payout = dps * pe / price;
      if (!(payout >= 0 && payout <= 1)) payout = null;
    }
    var sus = null;
    if (isFinite(roe) && roe > 0 && payout != null) sus = roe * (1 - payout);
    var cagr5 = (p.stats && p.stats.cagr5 != null && isFinite(Number(p.stats.cagr5))) ? Number(p.stats.cagr5) : null;
    var rawP = sus != null ? sus : (cagr5 != null ? cagr5 : 0);
    var pgrow = clamp(Math.round(rawP * 10) / 10, -5, 15);
    var dgHist = (p.div_growth5 != null && isFinite(Number(p.div_growth5))) ? Number(p.div_growth5) : null;
    var rawD = dgHist != null ? (sus != null ? Math.min(dgHist, sus) : dgHist) : (sus != null ? sus : 0);
    var dgrow = clamp(Math.round(rawD * 10) / 10, -10, 15);
    var pgText, dgText;
    if (sus != null) {
      pgText = '最新 ROE ' + f1(roe) + '% × 留存率 ' + f1((1 - payout) * 100) + '%（分红率 ' + f1(payout * 100) + '%）≈ ' + f1(sus) + '%';
    } else if (cagr5 != null) {
      pgText = '近5年前复权年化 ' + pct(cagr5, 1) + '（ROE/分红率缺失，回退历史）';
    } else {
      pgText = '缺少 ROE 与历史年化，保守取 0%';
    }
    if (dgHist != null) {
      dgText = '近5年每股分红复合增速 ' + pct(dgHist, 1) + (sus != null ? '，并受可持续增速 ' + f1(sus) + '% 约束' : '');
    } else if (sus != null) {
      dgText = '缺少历史分红增速，暂按可持续增速 ' + f1(sus) + '%';
    } else {
      dgText = '缺少历史分红增速，保守取 0%';
    }
    return { pgrow: pgrow, dgrow: dgrow, sus: sus, payout: payout, cagr5: cagr5, dgHist: dgHist, pgText: pgText, dgText: dgText };
  }
  function defaultState(p) {
    var tpm = (p.t && p.t.tpm != null) ? Math.max(0, Math.round(num(p.t.tpm, 2) * 2) / 2) : 2;
    var gb = growthBasis(p);
    return {
      totalWan: 600, target: 7, preset: 'pyramid',
      start: num(p.start_def, round2(p.price * 0.96)),
      cost: num(p.cost_def, round2(p.price * 0.93)),
      dgrow: gb.dgrow, pgrow: gb.pgrow,
      r1: 1, r2: 2, r3: 3, r4: true,
      tax1y: true, reinvest: true, dot: false,
      tfrac: 10, tpm: tpm
    };
  }
  function ensureState(p) {
    if (!app.st[p.s]) app.st[p.s] = defaultState(p);
    return app.st[p.s];
  }
  function fillParams() {
    var p = BY[app.active]; if (!p) return;
    var st = ensureState(p);
    $('f-total').value = st.totalWan;
    $('f-target').value = st.target;
    $('f-preset').value = st.preset;
    $('f-start').value = round2(st.start);
    $('f-cost').value = round2(st.cost);
    $('f-dgrow').value = st.dgrow;
    $('f-pgrow').value = st.pgrow;
    $('f-r1').value = st.r1;
    $('f-r2').value = st.r2;
    $('f-r3').value = st.r3;
    $('f-tfrac').value = st.tfrac;
    $('f-tpm').value = st.tpm;
    $('f-r4').checked = !!st.r4;
    $('f-tax').checked = !!st.tax1y;
    $('f-reinvest').checked = !!st.reinvest;
    $('f-dot').checked = !!st.dot;
  }
  function readParams() {
    var p = BY[app.active]; if (!p) return;
    var st = ensureState(p);
    st.totalWan = Math.max(1, num($('f-total').value, 600));
    st.target = clamp(num($('f-target').value, 7), 0.5, 50);
    st.preset = $('f-preset').value || 'pyramid';
    st.start = Math.max(0.01, num($('f-start').value, p.start_def));
    st.cost = Math.max(0.01, num($('f-cost').value, p.cost_def));
    st.dgrow = clamp(num($('f-dgrow').value, 2), -20, 40);
    st.pgrow = clamp(num($('f-pgrow').value, 3), -30, 40);
    st.r1 = Math.max(0, num($('f-r1').value, 1));
    st.r2 = Math.max(0, num($('f-r2').value, 2));
    st.r3 = Math.max(0, num($('f-r3').value, 3));
    st.r4 = !!$('f-r4').checked;
    st.tax1y = !!$('f-tax').checked;
    st.reinvest = !!$('f-reinvest').checked;
    st.dot = !!$('f-dot').checked;
    st.tfrac = clamp(num($('f-tfrac').value, 10), 1, 50);
    st.tpm = clamp(num($('f-tpm').value, 2), 0, 30);
  }

  // ==================== 计算引擎 ====================
  function buildLadder(p, st) {
    var total = num(st.totalWan, 600) * 10000;
    var weights = weightsOf(st.preset);
    var n = weights.length;
    var sw = 0; for (var wi = 0; wi < n; wi++) sw += weights[wi];
    var price = num(p.price, 0);
    var startRaw = num(st.start, p.start_def);
    var start = Math.min(startRaw, price);
    if (!(start > 0)) start = num(p.start_def, round2(price * 0.96));
    var costRaw = num(st.cost, p.cost_def);
    var costUsed = costRaw;
    if (!(costUsed > 0)) costUsed = round2(start * 0.967);
    var costAdjusted = false;
    if (costUsed >= start * 0.999) { costUsed = round2(start * 0.967); costAdjusted = true; }
    var idxSum = 0;
    for (var ii = 0; ii < n; ii++) idxSum += ii * weights[ii];
    var denom = sw > 0 ? idxSum / sw : 0;
    var d = denom > 0 ? (start - costUsed) / denom : 0;
    if (!(d > 0)) d = start * 0.015;
    var batches = [], invested = 0, sharesTotal = 0, cash = total;
    for (var k = 0; k < n; k++) {
      var trigger = round2(Math.max(0.01, start - d * k));
      if (k > 0 && trigger >= batches[k - 1].price) trigger = round2(Math.max(0.01, batches[k - 1].price - 0.01));
      var alloc = total * weights[k] / 100;
      var lots = Math.floor(alloc / (trigger * 100 + 1e-9));
      var shares = Math.max(0, lots) * 100;
      if (shares * trigger > cash + 0.01) shares = Math.floor(cash / (trigger * 100 + 1e-9)) * 100;
      if (shares < 0) shares = 0;
      var amt = shares * trigger;
      if (amt > cash) amt = cash;
      cash -= amt; invested += amt; sharesTotal += shares;
      batches.push({
        no: k + 1, weight: weights[k], price: trigger, alloc: alloc,
        shares: shares, amount: amt, cashAfter: cash,
        distPct: price > 0 ? (trigger / price - 1) * 100 : 0,
        triggeredNow: price <= trigger + 1e-9
      });
    }
    var avgCost = sharesTotal > 0 ? invested / sharesTotal : 0;
    var baseDps = num(p.dps, 0) || (num(p.dy, 0) * price / 100);
    var annualDiv = sharesTotal * baseDps;
    var annualDivAfterTax = annualDiv * (st.tax1y ? 0.8 : 1);
    var lastB = batches.length ? batches[batches.length - 1] : null;
    return {
      total: total, weights: weights, sumW: sw,
      startInput: startRaw, start: start,
      costTarget: costRaw, costUsed: costUsed, costAdjusted: costAdjusted,
      d: d, batches: batches, invested: invested, cash: cash,
      sharesTotal: sharesTotal, avgCost: avgCost,
      annualDiv: annualDiv, annualDivAfterTax: annualDivAfterTax,
      annualDivYieldOnCost: invested > 0 ? annualDiv / invested * 100 : 0,
      investedPct: total > 0 ? invested / total * 100 : 0,
      vsPricePct: avgCost > 0 && price > 0 ? (avgCost / price - 1) * 100 : 0,
      lastPrice: lastB ? lastB.price : 0,
      belowStop: !!(lastB && p.stop && lastB.price < p.stop - 1e-9)
    };
  }

  function simulate(p, st, L, pg, dg, maxYears) {
    maxYears = maxYears || 30;
    var shares = L.sharesTotal;
    var price = L.avgCost > 0 ? L.avgCost : num(p.price, 0);
    var cash = L.cash;
    var baseDps = num(p.dps, 0) || (num(p.dy, 0) * num(p.price, 0) / 100);
    var rows = [], hitYear = null;
    for (var y = 1; y <= maxYears; y++) {
      price = price * (1 + pg / 100);
      var dps = baseDps * Math.pow(1 + dg / 100, y - 1);
      var divGross = shares * dps;
      var taxRate = (st.tax1y && y === 1) ? 0.20 : 0;
      var tax = divGross * taxRate;
      var divNet = divGross - tax;
      var newShares = 0, reinvestAmt = 0;
      if (st.reinvest) {
        var lotCost = price * 100;
        if (lotCost > 0) {
          newShares = Math.floor(divNet / lotCost + 1e-9) * 100;
          reinvestAmt = newShares * price;
          cash += divNet - reinvestAmt;
          shares += newShares;
        } else {
          cash += divNet;
        }
      } else {
        cash += divNet;
      }
      cash = cash * 1.015;
      var equity = shares * price + cash;
      var cumRet = L.total > 0 ? (equity / L.total - 1) * 100 : 0;
      var cagr = (L.total > 0 && equity > 0) ? (Math.pow(equity / L.total, 1 / y) - 1) * 100 : 0;
      if (hitYear === null && cagr >= num(st.target, 7) - 1e-9) hitYear = y;
      rows.push({
        year: y, price: price, shares: shares, dps: dps, divGross: divGross, tax: tax, divNet: divNet,
        newShares: newShares, reinvestAmt: reinvestAmt, cash: cash,
        equity: equity, cumRet: cumRet, cagr: cagr
      });
    }
    return { rows: rows, hitYear: hitYear };
  }

  function scenarioMap(st) {
    var pg = num(st.pgrow, 3), dg = num(st.dgrow, 2);
    return {
      cons: { key: 'cons', label: '保守', pg: Math.max(-20, pg - 3), dg: Math.max(0, dg - 2), note: '股价 ' + safePct(Math.max(-20, pg - 3), 1) + ' / 分红 ' + safePct(Math.max(0, dg - 2), 1) },
      base: { key: 'base', label: '基准', pg: pg, dg: dg, note: '股价 ' + safePct(pg, 1) + ' / 分红 ' + safePct(dg, 1) },
      opt: { key: 'opt', label: '乐观', pg: pg + 2, dg: dg + 2, note: '股价 ' + safePct(pg + 2, 1) + ' / 分红 ' + safePct(dg + 2, 1) },
      zero: { key: 'zero', label: '只靠分红', pg: 0, dg: 0, note: '股价 0% / 分红 0%' }
    };
  }

  function redlineSim(p, st, L, monthlyPct) {
    var filled = 0, shares = 0, cash = L.total;
    var priceM = num(p.price, 0);
    function fillAt(px) {
      while (filled < L.batches.length && px <= L.batches[filled].price + 1e-9) {
        var b = L.batches[filled];
        if (b.shares > 0 && b.amount <= cash + 0.01) {
          shares += b.shares; cash -= b.amount;
        }
        filled++;
      }
    }
    fillAt(priceM);
    var months = [];
    var firstBreach = null;
    var monthlyRate = 0.015 / 12;
    for (var m = 1; m <= 4; m++) {
      priceM = priceM * (1 + monthlyPct / 100);
      fillAt(priceM);
      cash = cash * (1 + monthlyRate);
      var equity = shares * priceM + cash;
      var ret = L.total > 0 ? (equity / L.total - 1) * 100 : 0;
      var limit = m === 1 ? num(st.r1, 1) : (m === 2 ? num(st.r2, 2) : (m === 3 ? num(st.r3, 3) : 0));
      var ok = m === 4 ? (st.r4 ? ret >= -1e-9 : true) : (ret >= -limit - 1e-9);
      if (!ok && firstBreach === null) firstBreach = m;
      months.push({ m: m, price: priceM, filled: filled, shares: shares, equity: equity, ret: ret, limit: limit, ok: ok, empty: shares === 0 });
    }
    return { months: months, firstBreach: firstBreach };
  }

  function tPlan(p, st, L, totalLots) {
    var step = (p.t && p.t.step) ? num(p.t.step, 0) : num(p.atr, 0) * 0.4;
    if (!(step > 0)) step = num(p.price, 0) * 0.01;
    step = Math.max(round2(Math.round(step / 0.01) * 0.01), 0.03);
    var tLots = totalLots > 0 ? Math.min(totalLots, Math.max(1, Math.round(totalLots * num(st.tfrac, 10) / 100))) : 0;
    var tShares = tLots * 100;
    var buy = round2(Math.max(0.01, num(p.price, 0) - step));
    var sell = round2(num(p.price, 0) + step);
    var gross = tShares * step;
    var cr = (p.t && p.t.cost_rate != null) ? num(p.t.cost_rate, 0.14) : 0.14;
    var cost = tShares * num(p.price, 0) * cr / 100;
    var net = Math.max(0, gross - cost);
    var tpm = Math.max(0, num(st.tpm, 2));
    return { step: step, buy: buy, sell: sell, tLots: tLots, tShares: tShares, gross: gross, cost: cost, net: net, tpm: tpm, annual: net * tpm * 12 };
  }

  // ==================== 搜索 ====================
  function directSearch(q) {
    q = norm(q).toLowerCase();
    if (!q) return [];
    var out = [];
    for (var i = 0; i < DIR.length; i++) {
      var d = DIR[i];
      var c = d.code.toLowerCase(), n = d.name.toLowerCase(), py = d.py.toLowerCase();
      var score = -1;
      if (c === q) score = 100;
      else if (n === q) score = 98;
      else if (n.indexOf(q) === 0) score = 92 - Math.min(8, n.length - q.length) * 0.3;
      else if (n.indexOf(q) >= 0) score = 84;
      else if (c.indexOf(q) === 0) score = 80;
      else if (py && py === q) score = 76;
      else if (py && py.indexOf(q) === 0) score = 70;
      else if (py && py.indexOf(q) >= 0) score = 56;
      if (score >= 0) out.push({ code: d.code, name: d.name, py: d.py, score: score, inPlan: !!BY[d.code] });
    }
    out.sort(function (a, b) {
      return (b.score - a.score) || ((b.inPlan ? 1 : 0) - (a.inPlan ? 1 : 0)) || a.code.localeCompare(b.code);
    });
    return out.slice(0, 12);
  }
  function sameChars(a, b) {
    if (a.length !== b.length) return false;
    return a.split('').sort().join('') === b.split('').sort().join('');
  }
  function lookupStocks(raw) {
    var q = norm(raw);
    if (!q) return { rows: [], corrected: '' };
    var rows = directSearch(q);
    if (rows.length) return { rows: rows, corrected: '' };
    var rev = q.split('').reverse().join('');
    if (rev && rev !== q) {
      var rr = directSearch(rev);
      if (rr.length) return { rows: rr, corrected: rev };
    }
    // 手机输入法偶尔把字序打乱（如“大银行光”），仅在完全搜不到时按同字异序纠错
    if (q.length >= 2) {
      var ql = q.toLowerCase(), hit = null;
      for (var i = 0; i < DIR.length; i++) {
        var nm = String(DIR[i].name || '').toLowerCase();
        if (sameChars(ql, nm)) {
          if (!hit || (BY[DIR[i].code] && !BY[hit.code])) hit = DIR[i];
        }
      }
      if (hit) {
        var r2 = directSearch(hit.name);
        return { rows: r2, corrected: hit.name };
      }
    }
    return { rows: [], corrected: '' };
  }

  function doSearch(pickFirst) {
    var inp = $('stock-search'), box = $('sug');
    var raw = inp.value;
    var q = norm(raw);
    if (!q) { box.classList.remove('on'); box.innerHTML = ''; return; }
    var res = lookupStocks(q);
    if (res.corrected) {
      inp.value = res.corrected;
      q = res.corrected;
      try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (e) {}
      res = lookupStocks(q);
    }
    if (!res.rows.length) {
      box.innerHTML = '<div class="sug-empty">没找到「' + esc(q) + '」。请检查名称或直接输入 6 位代码（如 601818）。</div>';
      box.classList.add('on');
      return;
    }
    var html = '';
    for (var i = 0; i < res.rows.length; i++) {
      var r = res.rows[i];
      html += '<div class="sug-row" data-code="' + esc(r.code) + '" role="option">'
        + '<div><b>' + esc(r.name) + '</b><span class="code">' + esc(r.code) + '</span></div>'
        + '<span class="st' + (r.inPlan ? '' : ' off') + '">' + (r.inPlan ? '✓ 可测算' : '未收录完整数据') + '</span></div>';
    }
    box.innerHTML = html;
    box.classList.add('on');
    if (pickFirst) {
      var first = res.rows.filter(function (x) { return x.inPlan; })[0] || res.rows[0];
      addStock(first.code);
    }
  }
  function closeSuggest() {
    var box = $('sug'); if (box) { box.classList.remove('on'); }
  }
  function addStock(sym) {
    sym = String(sym || '').trim();
    var p = BY[sym];
    if (!p) {
      var d = DIR_BY_CODE[sym];
      showMsg((d ? d.name + '（' + sym + '）' : sym) + ' 暂不在本工具的 ' + PLANS.length + ' 只完整测算池里，可返回首页用全局搜索查看即时诊股。', 'err');
      closeSuggest();
      return false;
    }
    if (app.syms.indexOf(sym) < 0) {
      if (app.syms.length >= 6) app.syms.shift();
      app.syms.push(sym);
    }
    app.active = sym;
    ensureState(p);
    fillParams();
    renderAll();
    closeSuggest();
    var inp = $('stock-search'); if (inp) inp.value = '';
    showMsg('已选择 ' + p.n + '（' + sym + '），并生成独立方案。', 'ok');
    if (window.innerWidth <= 700) {
      try { $('stock-card').scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {}
    }
    return true;
  }

  function findStocks(text) {
    var raw = String(text || '');
    var compact = raw.replace(/\s+/g, '');
    var found = [];
    function push(code, name) {
      code = String(code || '').trim();
      if (!code) return;
      if (!BY[code] && !DIR_BY_CODE[code]) return;
      for (var i = 0; i < found.length; i++) if (found[i].code === code) return;
      var nm = name || (DIR_BY_CODE[code] ? DIR_BY_CODE[code].name : code);
      found.push({ code: code, name: nm });
    }
    var cm;
    var cre = /(?:^|[^0-9])((?:60|68|00|30|83|87|92)\d{4})(?![0-9])/g;
    while ((cm = cre.exec(raw))) push(cm[1], DIR_BY_CODE[cm[1]] ? DIR_BY_CODE[cm[1]].name : cm[1]);
    var sorted = DIR.slice().sort(function (a, b) { return b.name.length - a.name.length; });
    var occupied = [];
    for (var j = 0; j < sorted.length; j++) {
      var nm = sorted[j].name;
      if (nm.length < 2) continue;
      var idx = compact.indexOf(nm);
      if (idx < 0) continue;
      var overlap = false;
      for (var o = 0; o < occupied.length; o++) {
        if (!(idx + nm.length <= occupied[o][0] || idx >= occupied[o][1])) { overlap = true; break; }
      }
      if (!overlap) {
        occupied.push([idx, idx + nm.length]);
        push(sorted[j].code, nm);
      }
    }
    Object.keys(ALIASES).forEach(function (a) {
      var idx = compact.indexOf(a);
      if (idx >= 0) push(ALIASES[a], DIR_BY_CODE[ALIASES[a]] ? DIR_BY_CODE[ALIASES[a]].name : a);
    });
    found.sort(function (a, b) {
      var pa = compact.indexOf(a.name.replace(/\s+/g, ''));
      if (pa < 0) pa = raw.indexOf(a.code);
      var pb = compact.indexOf(b.name.replace(/\s+/g, ''));
      if (pb < 0) pb = raw.indexOf(b.code);
      if (pa < 0) pa = 99999; if (pb < 0) pb = 99999;
      return pa - pb;
    });
    return found;
  }

  function parseNatural(text) {
    var raw = String(text || '');
    var txt = raw.replace(/\s+/g, ' ');
    var compact = raw.replace(/\s+/g, '');
    var res = { symbols: [], perStockWan: null, totalWan: null, capPct: null, target: null, preset: null, start: null, cost: null, dgrow: null, pgrow: null };
    res.symbols = findStocks(raw).map(function (x) { return x.code; });
    var m;
    m = txt.match(/(?:每只|单只|各|每个|单票|每票)[^0-9]{0,10}(\d+(?:\.\d+)?)\s*(万|亿)/);
    if (m) res.perStockWan = Number(m[1]) * (m[2] === '亿' ? 10000 : 1);
    if (res.perStockWan == null) {
      m = txt.match(/(?:总资金|总投资额|总投资|总投入|资金总额|总金额|总额|总资金额)[^0-9]{0,10}(\d+(?:\.\d+)?)\s*(万|亿)/);
      if (m) res.totalWan = Number(m[1]) * (m[2] === '亿' ? 10000 : 1);
    }
    var capM = txt.match(/(?:每只|单只|单票)[^0-9]{0,10}(?:不超过|最多|不高于|上限|封顶)?[^0-9]{0,4}(\d+(?:\.\d+)?)\s*%/);
    if (!capM) capM = txt.match(/(?:不超过|最多|不高于|上限|封顶)[^0-9]{0,6}(\d+(?:\.\d+)?)\s*%/);
    if (capM) res.capPct = Number(capM[1]);
    if (res.perStockWan == null && res.totalWan != null) {
      if (res.capPct != null) res.perStockWan = res.totalWan * res.capPct / 100;
      else if (res.symbols.length > 0) res.perStockWan = res.totalWan / res.symbols.length;
    }
    if (res.perStockWan == null && res.totalWan == null) {
      m = txt.match(/(\d+(?:\.\d+)?)\s*(万|亿)/);
      if (m) res.perStockWan = Number(m[1]) * (m[2] === '亿' ? 10000 : 1);
    }
    m = txt.match(/(?:目标年化|年化收益|年化|目标收益|预期收益|收益率|回报率|盈利)[^0-9]{0,8}(\d+(?:\.\d+)?)\s*%/);
    if (!m) m = txt.match(/(\d+(?:\.\d+)?)\s*%[^，。；,;]{0,6}(?:以上|年化|收益|回报)/);
    if (m) res.target = Number(m[1]);
    if (/金字塔|15\s*[%/、,，]\s*25\s*[%/、,，]\s*50/.test(txt)) res.preset = 'pyramid';
    else {
      m = txt.match(/(?:分|按|做)\s*([0-9]+)\s*(?:批|次|档)/) || txt.match(/([0-9]+)\s*(?:批|次|档)/);
      if (m) {
        var nb = Number(m[1]);
        if (nb === 3 || nb === 5 || nb === 10) res.preset = String(nb);
      }
    }
    m = compact.match(/(?:从|首批|首次|第一笔|在|于)[^0-9]{0,5}(\d+(?:\.\d+)?)\s*(?:元|块)?\s*(?:开始|起|买入|买|建仓)?/);
    if (!m) m = compact.match(/(\d+(?:\.\d+)?)\s*(?:元|块)\s*(?:开始|起|买入|买|建仓)/);
    if (m) res.start = Number(m[1]);
    m = compact.match(/(?:目标成本|综合成本|成本价|成本|均价)[^0-9]{0,8}(\d+(?:\.\d+)?)/);
    if (m) res.cost = Number(m[1]);
    m = compact.match(/分红[^0-9]{0,6}(?:增长|增速)[^0-9]{0,3}(\d+(?:\.\d+)?)\s*%/);
    if (m) res.dgrow = Number(m[1]);
    m = compact.match(/(?:股价|价格)[^0-9]{0,6}(?:增长|增速)[^0-9]{0,3}(\d+(?:\.\d+)?)\s*%/);
    if (m) res.pgrow = Number(m[1]);
    return res;
  }

  function applyParsed(parsed, rawText) {
    var syms = parsed.symbols || [];
    if (!syms.length) {
      showMsg('没有识别到股票名称或代码。请用全称（如：光大银行、邮储银行、贵州茅台）或 6 位代码，也可以点上面的常用股票。', 'err');
      return false;
    }
    var okSyms = [], miss = [];
    syms.forEach(function (s) { if (BY[s]) okSyms.push(s); else miss.push(s); });
    if (!okSyms.length) {
      var names = miss.map(function (s) { return DIR_BY_CODE[s] ? DIR_BY_CODE[s].name + '(' + s + ')' : s; }).join('、');
      showMsg('识别到 ' + names + '，但暂不在本工具的 ' + PLANS.length + ' 只完整测算池里；可换一只高股息标的，或回首页用全局搜索查看即时诊股。', 'err');
      return false;
    }
    app.syms = okSyms.slice(0, 6);
    okSyms.forEach(function (sym) {
      var p = BY[sym];
      var st = defaultState(p);
      app.st[sym] = st;
      if (parsed.perStockWan && parsed.perStockWan >= 1) st.totalWan = Math.round(parsed.perStockWan * 10) / 10;
      if (parsed.target && parsed.target > 0 && parsed.target <= 50) st.target = parsed.target;
      if (parsed.preset) st.preset = parsed.preset;
      if (parsed.dgrow != null && parsed.dgrow >= -20 && parsed.dgrow <= 40) st.dgrow = parsed.dgrow;
      if (parsed.pgrow != null && parsed.pgrow >= -30 && parsed.pgrow <= 40) st.pgrow = parsed.pgrow;
      if (parsed.start && parsed.start > 0) {
        var rel = Math.abs(parsed.start / p.price - 1);
        if (rel <= 0.35) st.start = round2(parsed.start);
      }
      if (parsed.cost && parsed.cost > 0) {
        var rel2 = Math.abs(parsed.cost / p.price - 1);
        if (rel2 <= 0.45 && parsed.cost < st.start) st.cost = round2(parsed.cost);
      }
    });
    app.active = app.syms[0];
    app.scn = 'base';
    fillParams();
    renderAll();
    var parts = [];
    if (parsed.perStockWan) parts.push('每只 ' + f1(parsed.perStockWan) + ' 万');
    if (parsed.target) parts.push('目标年化 ' + f1(parsed.target) + '%');
    if (parsed.preset) parts.push(parsed.preset === 'pyramid' ? '金字塔分批' : '分 ' + parsed.preset + ' 批');
    var msg = '已生成 ' + app.syms.length + ' 只股票各自的方案' + (parts.length ? '（' + parts.join('，') + '）' : '') + '，当前显示 ' + BY[app.active].n + '。';
    if (miss.length) msg += ' 另有 ' + miss.length + ' 只不在完整测算池，已跳过。';
    if (app.syms.length > 1) msg += ' 点上方股票标签可逐只查看和改参数。';
    showMsg(msg, 'ok');
    return true;
  }

  function showMsg(text, cls) {
    var el = $('nl-msg'); if (!el) return;
    el.className = 'nl-msg' + (cls ? ' ' + cls : '');
    el.textContent = text || '';
  }

  // ==================== 图表 ====================
  function svgText(x, y, text, anchor, size, fill, weight, stroke) {
    return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" text-anchor="' + (anchor || 'start')
      + '" font-size="' + (size || 13) + '" font-weight="' + (weight || 600) + '" fill="' + (fill || '#64748b') + '"'
      + (stroke ? ' paint-order="stroke" stroke="#fff" stroke-width="' + stroke + '"' : '') + '>' + esc(text) + '</text>';
  }

  function chartLadder(p, L) {
    var batches = L.batches;
    if (!batches.length) return '';
    var W = 720, H = 250, pl = 58, pr = 26, pt = 42, pb = 46;
    var vals = [num(p.price, 0), L.avgCost || num(p.price, 0)];
    batches.forEach(function (b) { vals.push(b.price); });
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
    var span = (mx - mn) || (mx * 0.05) || 1;
    var lo = Math.max(0, mn - span * 0.28), hi = mx + span * 0.30;
    function y(v) { return pt + (H - pt - pb) * (1 - (v - lo) / (hi - lo)); }
    var n = batches.length;
    var x0 = pl + 54, x1 = W - pr - 58;
    var xs = [];
    for (var i = 0; i < n; i++) xs.push(n === 1 ? (x0 + x1) / 2 : x0 + (x1 - x0) * i / (n - 1));
    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="分批买入阶梯图" xmlns="http://www.w3.org/2000/svg">';
    s += '<defs><linearGradient id="ladFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#dbeafe" stop-opacity=".65"/><stop offset="100%" stop-color="#eff6ff" stop-opacity=".05"/></linearGradient></defs>';
    // horizontal grid
    var ticks = 3;
    for (var g = 0; g <= ticks; g++) {
      var gv = lo + (hi - lo) * g / ticks;
      var gy = y(gv);
      s += '<line x1="' + pl + '" y1="' + gy.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + gy.toFixed(1) + '" stroke="#e2e8f0" stroke-width="1"/>';
      s += svgText(pl - 8, gy + 4, f2(gv), 'end', 14, '#94a3b8', 600);
    }
    // step path
    var d = 'M ' + pl + ' ' + y(p.price).toFixed(1) + ' H ' + xs[0].toFixed(1);
    for (var k = 0; k < n; k++) {
      d += ' V ' + y(batches[k].price).toFixed(1);
      if (k < n - 1) d += ' H ' + xs[k + 1].toFixed(1);
      else d += ' H ' + (W - pr);
    }
    s += '<path d="' + d + '" fill="none" stroke="#2563eb" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>';
    // area under path
    var dArea = d + ' L ' + (W - pr) + ' ' + (H - pb) + ' L ' + pl + ' ' + (H - pb) + ' Z';
    s += '<path d="' + dArea + '" fill="url(#ladFill)"/>';
    // current price line
    var yc = y(p.price);
    s += '<line x1="' + pl + '" y1="' + yc.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + yc.toFixed(1) + '" stroke="#94a3b8" stroke-width="1.4" stroke-dasharray="5 5"/>';
    s += svgText(W - pr - 4, yc - 7, '现价 ' + f2(p.price), 'end', 14.5, '#64748b', 700, 3);
    // avg cost line
    if (L.avgCost > 0) {
      var ya = y(L.avgCost);
      s += '<line x1="' + pl + '" y1="' + ya.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + ya.toFixed(1) + '" stroke="#6d28d9" stroke-width="1.3" stroke-dasharray="3 5"/>';
      s += svgText(pl + 4, ya + 18, '综合成本 ' + f2(L.avgCost), 'start', 14, '#6d28d9', 700, 3);
    }
    // dots and labels
    for (var t = 0; t < n; t++) {
      var b = batches[t];
      var x = xs[t], yy = y(b.price);
      s += '<line x1="' + x.toFixed(1) + '" y1="' + yy.toFixed(1) + '" x2="' + x.toFixed(1) + '" y2="' + (H - pb) + '" stroke="#cbd5e1" stroke-width="1" stroke-dasharray="3 5"/>';
      s += '<circle cx="' + x.toFixed(1) + '" cy="' + yy.toFixed(1) + '" r="6" fill="' + COLORS[t % COLORS.length] + '" stroke="#fff" stroke-width="2"/>';
      var lab = f2(b.price) + '元';
      s += svgText(x, yy - 26, lab, 'middle', 16, '#0f1f33', 800, 4);
      s += svgText(x, yy - 9, '占' + f1(b.weight) + '%', 'middle', 13.5, '#64748b', 600, 3);
      s += svgText(x, H - 19, '第' + (t + 1) + '批', 'middle', 14.5, '#334155', 700);
      s += svgText(x, H - 3, f1(b.amount / 10000) + '万', 'middle', 12.5, '#64748b', 500);
    }
    s += '</svg>';
    return s;
  }

  function chartCagr(sims, target, reachYears) {
    var W = 720, H = 252, pl = 52, pr = 24, pt = 26, pb = 36;
    var N = 15;
    var series = [
      { key: 'cons', color: '#94a3b8', vals: sims.cons.rows.slice(0, N).map(function (r) { return r.cagr; }) },
      { key: 'base', color: '#2563eb', vals: sims.base.rows.slice(0, N).map(function (r) { return r.cagr; }) },
      { key: 'opt', color: '#16a34a', vals: sims.opt.rows.slice(0, N).map(function (r) { return r.cagr; }) }
    ];
    var all = [target];
    series.forEach(function (sr) { all = all.concat(sr.vals); });
    var mn = Math.min.apply(null, all), mx = Math.max.apply(null, all);
    if (!isFinite(mn)) mn = 0; if (!isFinite(mx)) mx = 10;
    if (mx - mn < 2) { mx += 1; mn -= 1; }
    var span = mx - mn;
    var lo = Math.min(0, mn - span * 0.12), hi = mx + span * 0.16;
    function x(year) { return pl + (W - pl - pr) * (year - 1) / (N - 1); }
    function y(v) { return pt + (H - pt - pb) * (1 - (v - lo) / (hi - lo)); }
    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="年化收益率走势图" xmlns="http://www.w3.org/2000/svg">';
    for (var g = 0; g <= 4; g++) {
      var gv = lo + (hi - lo) * g / 4;
      var gy = y(gv);
      s += '<line x1="' + pl + '" y1="' + gy.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + gy.toFixed(1) + '" stroke="#e2e8f0" stroke-width="1"/>';
      s += svgText(pl - 8, gy + 4, f1(gv) + '%', 'end', 14, '#94a3b8', 600);
    }
    var xTicks = [1, 5, 10, 15];
    xTicks.forEach(function (yr) {
      var xx = x(yr);
      s += '<line x1="' + xx.toFixed(1) + '" y1="' + pt + '" x2="' + xx.toFixed(1) + '" y2="' + (H - pb) + '" stroke="#f1f5f9" stroke-width="1"/>';
      s += svgText(xx, H - 12, '第' + yr + '年', 'middle', 14, '#64748b', 600);
    });
    // target line
    var yt = y(target);
    s += '<line x1="' + pl + '" y1="' + yt.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + yt.toFixed(1) + '" stroke="#dc2626" stroke-width="1.6" stroke-dasharray="6 4"/>';
    s += svgText(W - pr - 4, yt - 7, '目标 ' + f1(target) + '%', 'end', 14.5, '#dc2626', 800, 3);
    // lines
    series.forEach(function (sr) {
      var pts = [];
      for (var i = 0; i < sr.vals.length; i++) pts.push(x(i + 1).toFixed(1) + ',' + y(sr.vals[i]).toFixed(1));
      s += '<polyline fill="none" stroke="' + sr.color + '" stroke-width="' + (sr.key === 'base' ? 3 : 2.2) + '" stroke-linejoin="round" stroke-linecap="round" points="' + pts.join(' ') + '"/>';
    });
    // hit markers
    ['cons', 'base', 'opt'].forEach(function (key) {
      var hy = reachYears[key];
      if (hy && hy <= N) {
        var hiVal = sims[key].rows[hy - 1].cagr;
        s += '<circle cx="' + x(hy).toFixed(1) + '" cy="' + y(hiVal).toFixed(1) + '" r="' + (key === 'base' ? 5.5 : 4) + '" fill="' + (key === 'base' ? '#2563eb' : (key === 'opt' ? '#16a34a' : '#94a3b8')) + '" stroke="#fff" stroke-width="2"/>';
      }
    });
    var bh = reachYears.base;
    if (bh && bh <= N) {
      s += svgText(x(bh), Math.max(pt + 14, y(sims.base.rows[bh - 1].cagr) - 13), '基准第' + bh + '年达标', 'middle', 14.5, '#1d4ed8', 800, 4);
    }
    s += '</svg>';
    return s;
  }

  function chartHistory(p) {
    var hist = p.hist || [];
    if (hist.length < 3) return '';
    var W = 720, H = 176, pl = 18, pr = 18, pt = 14, pb = 18;
    var mn = Math.min.apply(null, hist), mx = Math.max.apply(null, hist);
    var span = (mx - mn) || (mx * 0.05) || 1;
    var pts = [], area = [];
    for (var i = 0; i < hist.length; i++) {
      var x = pl + (W - pl - pr) * i / (hist.length - 1);
      var y = pt + (H - pt - pb) * (1 - (hist[i] - mn) / span);
      pts.push(x.toFixed(1) + ',' + y.toFixed(1));
      area.push(x.toFixed(1) + ',' + y.toFixed(1));
    }
    var first = hist[0], last = hist[hist.length - 1];
    var chg = (last / first - 1) * 100;
    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="近5年股价走势" xmlns="http://www.w3.org/2000/svg">';
    s += '<defs><linearGradient id="histFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#60a5fa" stop-opacity=".28"/><stop offset="100%" stop-color="#eff6ff" stop-opacity=".02"/></linearGradient></defs>';
    s += '<polyline fill="none" stroke="#2563eb" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round" points="' + pts.join(' ') + '"/>';
    s += '<polygon fill="url(#histFill)" points="' + pl + ',' + (H - pb) + ' ' + area.join(' ') + ' ' + (W - pr) + ',' + (H - pb) + '"/>';
    s += '</svg>';
    return '<div class="sub-card"><h3 style="font-size:13px;">近 5 年股价走势（前复权月线，近似含分红再投）</h3>'
      + s
      + '<p style="margin-top:4px;">区间：' + hist.length + ' 个月 · 最高 ' + f2(mx) + ' 元 / 最低 ' + f2(mn) + ' 元 · 首尾 ' + safePct(chg, 1)
      + ' · 近 1 年最大回撤 ' + (p.stats && p.stats.mdd1y != null ? pct(p.stats.mdd1y, 1) : '—') + '。历史不代表未来。</p></div>';
  }

  // ==================== 渲染 ====================
  function renderTabs() {
    var html = '';
    app.syms.forEach(function (sym) {
      var p = BY[sym]; if (!p) return;
      html += '<button type="button" class="tab' + (sym === app.active ? ' on' : '') + '" data-tab="' + esc(sym) + '">'
        + '<span>' + esc(p.n) + '</span><span class="tcode">' + esc(sym) + '</span>'
        + (app.syms.length > 1 ? '<span class="x" data-close="' + esc(sym) + '" aria-label="移除">✕</span>' : '')
        + '</button>';
    });
    $('tabs').innerHTML = html;
    if (app.syms.length > 1) {
      var totalPlan = 0;
      app.syms.forEach(function (sym) { var st = app.st[sym]; if (st) totalPlan += num(st.totalWan, 0); });
      $('multi-note').textContent = '共 ' + app.syms.length + ' 只股票，每只单独一份方案；每只资金合计 ' + f1(totalPlan) + ' 万元。';
    } else {
      $('multi-note').textContent = '';
    }
  }

  function renderStockHead(p, st, L) {
    var chgCls = (p.chg || 0) > 0 ? 'up' : ((p.chg || 0) < 0 ? 'down' : '');
    var tags = '';
    if (p.soe) tags += '<span class="tag ok">策略认可：' + esc(p.soe_label || '国央企') + '</span>';
    else tags += '<span class="tag warn">国央企属性需核实</span>';
    if (p.div5_ok) tags += '<span class="tag ok">近5年分红率 &gt;3%</span>';
    else tags += '<span class="tag warn">近5年仅 ' + (p.div5_n || 0) + '/5 年 &gt;3%</span>';
    if (p.tech) tags += '<span class="tag bad">科技行业：策略回避</span>';
    else tags += '<span class="tag ok">非科技行业</span>';
    var meta = [];
    if (p.industry || p.sector) meta.push(esc(p.industry || p.sector));
    meta.push('PE ' + f2(p.pe));
    meta.push('PB ' + f2(p.pb));
    meta.push('股息率 ' + f2(p.dy) + '%');
    meta.push('每股分红 ' + f2(p.dps) + ' 元');
    $('stock-head').innerHTML =
      '<div class="stock-head">'
      + '<div class="stock-id"><div class="stock-name">' + esc(p.n) + '<span class="code">' + esc(p.s) + '</span></div>'
      + '<div class="stock-tags">' + tags + '</div></div>'
      + '<div class="stock-price-wrap"><div class="stock-price">' + f2(p.price) + ' <small>元</small></div>'
      + '<div class="stock-chg ' + chgCls + '">' + safePct(p.chg, 2) + '　<span class="stock-meta">现价快照</span></div>'
      + '<div class="stock-meta">' + meta.join(' · ') + '</div></div>'
      + '</div>';
    var band = $('action-band');
    if (L.startInput > p.price * 1.001) {
      band.className = 'action-band wait';
      band.innerHTML = '设定的首批价 ' + f2(L.startInput) + ' 高于现价 ' + f2(p.price) + '，实际会按现价附近执行首批，不追高。';
    } else if (p.price <= L.start + 1e-9) {
      band.className = 'action-band go';
      band.innerHTML = '现价 ' + f2(p.price) + ' 已进入首批区间（首批价 ' + f2(L.start) + '）：第 1 批可买约 <b>' + f0(L.batches[0].shares) + ' 股</b>，约 <b>' + f1(L.batches[0].amount / 10000) + ' 万元</b>。';
    } else {
      var back = (L.start / p.price - 1) * 100;
      band.className = 'action-band wait';
      band.innerHTML = '现价 ' + f2(p.price) + ' 高于首批价 ' + f2(L.start) + '（需回调 ' + f1(Math.abs(back)) + '%）：不追涨，等回调到价再执行第 1 批（约 ' + f0(L.batches[0].shares) + ' 股 / ' + f1(L.batches[0].amount / 10000) + ' 万元）。';
    }
    // warnings
    var warns = [];
    if (!L.sharesTotal) warns.push('按当前资金和价格，连 1 手（100 股）都买不到：请提高每只资金，或检查价格。');
    if (p.tech) warns.push('该股属于科技行业，按策略只选国央企高股息，建议换成认可标的。');
    if (p.np_yoy != null && p.np_yoy < -20) warns.push('最新净利润同比 ' + safePct(p.np_yoy, 1) + '，盈利明显下滑，先核对财报复核。');
    if (L.belowStop) warns.push('最后一档触发价 ' + f2(L.lastPrice) + ' 低于研报止损位 ' + f2(p.stop) + '：如严格执行止损，最后一档不成交。');
    if (L.startInput < p.price * 0.5) warns.push('首批触发价远低于现价（' + safePct((L.startInput / p.price - 1) * 100, 1) + '），可能长期等不到成交，请确认价格。');
    if (L.costAdjusted) warns.push('目标综合成本高于或等于首批价，已自动按首批价下方约 3.3% 计算，请检查目标成本。');
    var wb = $('warn-box');
    if (warns.length) { wb.classList.remove('hidden'); wb.innerHTML = warns.map(function (w) { return '⚠ ' + esc(w); }).join('<br>'); }
    else { wb.classList.add('hidden'); wb.innerHTML = ''; }
  }

  function renderKpis(p, st, L, sims, reachYears) {
    var base10 = sims.base.rows[9] || sims.base.rows[sims.base.rows.length - 1] || null;
    var cagr10 = base10 ? base10.cagr : NaN;
    var target = num(st.target, 7);
    var baseHit = reachYears.base, consHit = reachYears.cons, optHit = reachYears.opt;
    var notes = '';
    if (p.next_unex && p.next_unex.ex) notes = ' · 最近除息 ' + p.next_unex.ex;
    var items = [
      {
        k: '综合持仓成本', v: f2(L.avgCost) + '<small>元</small>',
        n: '现价 ' + f2(p.price) + ' · 目标 ' + f2(st.cost) + ' 元 · 较现价 ' + safePct(L.vsPricePct, 1),
        c: '#6d28d9'
      },
      {
        k: '10 年预期年化（基准）', v: (isFinite(cagr10) ? f1(cagr10) : '—') + '<small>%</small>',
        n: '目标 ' + f1(target) + '% · ' + (isFinite(cagr10) && cagr10 >= target ? '高于目标' : '低于目标') + ' · 含分红再投',
        c: '#0f766e'
      },
      {
        k: '达到目标年化', v: baseHit ? ('约 ' + baseHit + ' 年') : '30 年+',
        n: '保守 ' + (consHit ? consHit + ' 年' : '30 年+') + ' · 乐观 ' + (optHit ? optHit + ' 年' : '30 年+'),
        c: '#b45309'
      },
      {
        k: '预计年分红（税前）', v: wan(L.annualDiv) + '<small>万/年</small>',
        n: '首年税后约 ' + wan(L.annualDivAfterTax) + ' 万 · 成本股息率 ' + f2(L.annualDivYieldOnCost) + '%' + notes,
        c: '#15803d'
      }
    ];
    $('kpis').innerHTML = items.map(function (it) {
      return '<div class="kpi" style="--kc:' + it.c + ';"><div class="k">' + esc(it.k) + '</div><div class="v">' + it.v + '</div><div class="n">' + esc(it.n) + '</div></div>';
    }).join('');
  }

  function renderAlloc(st, L) {
    var total = L.total || 1;
    var segs = '', legend = '';
    L.batches.forEach(function (b, i) {
      var w = Math.max(0, b.amount / total * 100);
      if (b.amount > 0) segs += '<div class="alloc-seg" style="width:' + w.toFixed(3) + '%;background:' + COLORS[i % COLORS.length] + ';" title="第' + b.no + '批 ' + f1(b.amount / 10000) + '万"></div>';
      legend += '<span class="alloc-item"><i style="background:' + COLORS[i % COLORS.length] + ';"></i>第' + b.no + '批 ' + f1(b.amount / 10000) + '万（' + f1(b.weight) + '%）</span>';
    });
    var cashW = Math.max(0, L.cash / total * 100);
    if (L.cash > 0) {
      segs += '<div class="alloc-seg" style="width:' + cashW.toFixed(3) + '%;background:' + CASH_COLOR + ';" title="现金垫 ' + f1(L.cash / 10000) + '万"></div>';
      legend += '<span class="alloc-item"><i style="background:' + CASH_COLOR + ';"></i>现金垫 ' + f1(L.cash / 10000) + '万（' + f1(cashW) + '%）</span>';
    }
    $('alloc-box').innerHTML =
      '<div class="alloc-top"><b>资金分配</b><span>每只资金 ' + f1(st.totalWan) + ' 万 · 计划投入 ' + f1(L.invested / 10000) + ' 万（' + f1(L.investedPct) + '%）</span></div>'
      + '<div class="alloc-bar">' + segs + '</div>'
      + '<div class="alloc-legend">' + legend + '</div>';
  }

  function renderLadder(p, st, L) {
    var b0 = L.batches[0];
    var callout = $('ladder-callout');
    if (L.sharesTotal > 0) {
      if (p.price <= L.start + 1e-9) {
        callout.className = 'callout good';
        callout.innerHTML = '第 1 批已到价：<b>' + f2(b0.price) + ' 元</b> 买入约 <b>' + f0(b0.shares) + ' 股</b>（' + f0(b0.shares / 100) + ' 手，约 ' + f1(b0.amount / 10000) + ' 万）。全部成交后综合成本约 <b>' + f2(L.avgCost) + ' 元</b>，留现金 ' + f1(L.cash / 10000) + ' 万。';
      } else {
        callout.className = 'callout warn';
        callout.innerHTML = '现价 ' + f2(p.price) + ' 还没到首批价 <b>' + f2(b0.price) + ' 元</b>，需再回调 <b>' + f1(Math.abs((b0.price / p.price - 1) * 100)) + '%</b>；不追涨，等回调。全部成交后综合成本约 <b>' + f2(L.avgCost) + ' 元</b>，留现金 ' + f1(L.cash / 10000) + ' 万。';
      }
    } else {
      callout.className = 'callout bad';
      callout.innerHTML = '当前资金不足以买入 1 手（100 股），请提高每只投入资金。';
    }
    $('ladder-chart').innerHTML = chartLadder(p, L);
    var rows = '';
    L.batches.forEach(function (b) {
      rows += '<tr' + (b.triggeredNow ? ' class="hl"' : '') + '>'
        + '<td><b>第 ' + b.no + ' 批</b>' + (b.triggeredNow ? '<span class="badge-mini">已到价</span>' : '') + '</td>'
        + '<td class="r">' + f1(b.weight) + '%</td>'
        + '<td class="r"><b>' + f2(b.price) + '</b></td>'
        + '<td class="r">' + safePct(b.distPct, 2) + '</td>'
        + '<td class="r">' + f1(b.alloc / 10000) + ' 万</td>'
        + '<td class="r">' + f0(b.shares) + ' 股<br><span class="muted" style="font-size:11px;">' + f0(b.shares / 100) + ' 手</span></td>'
        + '<td class="r">' + f1(b.amount / 10000) + ' 万</td>'
        + '<td class="r">' + f1(b.cashAfter / 10000) + ' 万</td></tr>';
    });
    $('ladder-table').innerHTML = '<div class="scroll-hint">← 左右滑动查看完整表格 →</div><table class="tbl"><thead><tr>'
      + '<th>批次</th><th class="r">资金比例</th><th class="r">触发价（元）</th><th class="r">距现价</th><th class="r">分配资金</th><th class="r">可买数量</th><th class="r">实际金额</th><th class="r">买后现金</th>'
      + '</tr></thead><tbody>' + rows + '</tbody></table>';
    $('ladder-note').innerHTML = '合计约 <b>' + f0(L.sharesTotal) + ' 股（' + f0(L.sharesTotal / 100) + ' 手）</b> · 实际投入 <b>' + f1(L.invested / 10000) + ' 万</b> · 综合成本 <b>' + f2(L.avgCost) + ' 元</b>（目标 ' + f2(st.cost) + ' 元）· 留现金 <b>' + f1(L.cash / 10000) + ' 万</b>。按 A 股 100 股/手向下取整；金额未计佣金（实际约 0.03%，以券商为准）。';
    var ws = '';
    if (L.belowStop) ws += '<div class="warn-box">最后一档 ' + f2(L.lastPrice) + ' 低于研报止损位 ' + f2(p.stop) + '：这是左侧“越跌越买”计划；如严格执行研报止损，最后一档不成交，可改右侧确认再买。</div>';
    if (L.costAdjusted) ws += '<div class="warn-box">目标综合成本高于/等于首批触发价，已按首批价下方约 3.3% 自动计算，请检查“目标综合成本”。</div>';
    $('ladder-warn').innerHTML = ws;
  }

  function renderReach(p, st, L, sims, scnMap, reachYears) {
    var target = num(st.target, 7);
    var order = ['cons', 'base', 'opt', 'zero'];
    var cards = '';
    order.forEach(function (key) {
      var sc = scnMap[key];
      var hy = reachYears[key];
      cards += '<button type="button" class="scn-card' + (app.scn === key ? ' on' : '') + '" data-scn="' + key + '">'
        + '<div class="s-k">' + sc.label + '</div>'
        + '<div class="s-v">' + (hy ? hy + ' 年' : '30 年+') + '</div>'
        + '<div class="s-n">' + esc(sc.note) + '</div></button>';
    });
    $('scn-cards').innerHTML = cards;
    $('cagr-chart').innerHTML = chartCagr(sims, target, reachYears);
    var selKey = sims[app.scn] ? app.scn : 'base';
    var sim = sims[selKey];
    var row10 = sim.rows[9] || sim.rows[sim.rows.length - 1];
    var hit = sim.hitYear;
    var scName = scnMap[selKey].label;
    var summaryClass = hit ? 'callout good' : 'callout';
    $('yearly-summary').className = summaryClass;
    $('yearly-summary').innerHTML = scName + '情景：' + (hit ? '第 <b>' + hit + ' 年</b>达到年化 <b>' + f1(target) + '%</b>' : '30 年内未达到年化 <b>' + f1(target) + '%</b>')
      + '；第 10 年预期年化 <b>' + f1(row10 ? row10.cagr : NaN) + '%</b>，总资产约 <b>' + f1(row10 ? row10.equity / 10000 : NaN) + ' 万元</b>（初始 ' + f1(L.total / 10000) + ' 万，含未投入现金）。';
    var rows = '';
    for (var i = 0; i < Math.min(10, sim.rows.length); i++) {
      var r = sim.rows[i];
      rows += '<tr' + (hit === r.year ? ' class="hit"' : '') + '>'
        + '<td>第 ' + r.year + ' 年' + (hit === r.year ? '<span class="badge-mini">达标</span>' : '') + '</td>'
        + '<td class="r">' + f2(r.price) + '</td>'
        + '<td class="r">' + f2(r.dps) + '</td>'
        + '<td class="r">' + f1(r.divNet / 10000) + ' 万</td>'
        + '<td class="r">' + f0(r.newShares) + ' 股</td>'
        + '<td class="r">' + f0(r.shares) + ' 股</td>'
        + '<td class="r"><b>' + f1(r.equity / 10000) + ' 万</b></td>'
        + '<td class="r">' + safePct(r.cumRet, 1) + '</td>'
        + '<td class="r"><b>' + f1(r.cagr) + '%</b></td></tr>';
    }
    $('yearly-table').innerHTML = '<div class="scroll-hint">← 左右滑动查看完整表格 →</div><table class="tbl"><thead><tr>'
      + '<th>年度</th><th class="r" title="情景假设价，不是真实股价或预测价">情景假设价</th><th class="r">每股分红</th><th class="r">税后分红</th><th class="r">再投股数</th><th class="r">总股数</th><th class="r">总资产</th><th class="r">累计收益</th><th class="r">年化</th>'
      + '</tr></thead><tbody>' + rows + '</tbody></table>';
    var yb = $('yearly-basis');
    if (yb) {
      var gb = growthBasis(p);
      var startCost = L.avgCost > 0 ? L.avgCost : num(p.price, 0);
      yb.innerHTML = '“情景假设价”不是真实股价或预测价：以分批建仓综合成本 <b>' + f2(startCost) + ' 元</b> 为第 0 年起点，第 1 年起按当前情景“股价年增速”复利（' + esc(scnMap[selKey].label) + ' ' + safePct(scnMap[selKey].pg, 1) + '，第 1 年 = 综合成本 × (1 + 增速)）。基准默认依据：' + esc(gb.pgText) + '，假设 PE 不变；可在“更多参数”修改。';
    }
  }

  function renderRedline(p, st, L, tp) {
    var scens = [
      { label: '横盘微跌', r: -0.3 },
      { label: '温和回调', r: -1.2 },
      { label: '明显回调', r: -2.5 },
      { label: '快速下跌', r: -5.0 },
      { label: '急跌', r: -10.0 }
    ];
    var results = scens.map(function (sc) {
      var res = redlineSim(p, st, L, sc.r);
      return { sc: sc, res: res, pass: res.firstBreach === null };
    });
    var passCount = results.filter(function (x) { return x.pass; }).length;
    var banner = $('redline-banner');
    banner.className = 'callout ' + (passCount === results.length ? 'good' : (passCount === 0 ? 'bad' : 'warn'));
    banner.innerHTML = '5 种压力情景中，<b>' + passCount + ' 种</b>全程守住红线。' + (passCount < results.length ? '触发红线的情景会给出纪律动作；红线只是纪律提醒，不预测股价。' : '仍不承诺未来一定守住。');
    var head = '<tr><th>情景（每月跌幅）</th>'
      + '<th class="r">第 1 月<br><span style="font-weight:600;">≤ -' + f1(st.r1) + '%</span></th>'
      + '<th class="r">第 2 月<br><span style="font-weight:600;">≤ -' + f1(st.r2) + '%</span></th>'
      + '<th class="r">第 3 月<br><span style="font-weight:600;">≤ -' + f1(st.r3) + '%</span></th>'
      + '<th class="r">第 4 月<br><span style="font-weight:600;">' + (st.r4 ? '必须保本 ≥0%' : '已关闭') + '</span></th>'
      + '<th>结论</th></tr>';
    var cardsHtml = '';
    results.forEach(function (item) {
      var minis = '';
      item.res.months.forEach(function (m) {
        minis += '<div class="rl-mini ' + (m.ok ? 'ok' : 'bad') + '">'
          + '<div class="m">第' + m.m + '月</div><div class="r">' + safePct(m.ret, 2) + '</div>'
          + '<div class="f">' + (m.empty ? '空仓' : '成交' + m.filled + '批') + '</div></div>';
      });
      var conc2;
      if (item.res.firstBreach === null) conc2 = '<span class="tag ok">✓ 守住红线</span>';
      else if (item.res.firstBreach === 4) conc2 = '<span class="tag bad">第4月未保本</span>';
      else conc2 = '<span class="tag bad">第' + item.res.firstBreach + '月触线</span>';
      cardsHtml += '<div class="rl-card"><div class="rl-card-head"><div><span class="rl-card-title">' + item.sc.label + '</span>'
        + '<span class="rl-card-sub">　' + safePct(item.sc.r, 1) + ' / 月</span></div>' + conc2 + '</div>'
        + '<div class="rl-grid">' + minis + '</div></div>';
    });
    var body = '';
    results.forEach(function (item) {
      var cells = '';
      item.res.months.forEach(function (m) {
        cells += '<td class="rl-cell ' + (m.ok ? 'ok' : 'bad') + '">' + safePct(m.ret, 2)
          + '<small>' + (m.empty ? '空仓' : '已成交 ' + m.filled + ' 批') + '</small></td>';
      });
      var concl;
      if (item.res.firstBreach === null) concl = '<span class="tag ok">✓ 守住红线</span>';
      else if (item.res.firstBreach === 4) concl = '<span class="tag bad">第4月未保本</span>';
      else concl = '<span class="tag bad">第' + item.res.firstBreach + '月触线</span>';
      body += '<tr><td><b>' + item.sc.label + '</b><br><span class="muted" style="font-size:11px;">' + safePct(item.sc.r, 1) + ' / 月</span></td>'
        + cells + '<td>' + concl + '</td></tr>';
    });
    $('redline-table').innerHTML = '<div class="rl-cards">' + cardsHtml + '</div>'
      + '<div class="tbl-wrap rl-table-wrap"><table class="tbl"><thead>' + head + '</thead><tbody>' + body + '</tbody></table></div>';

    var tb = $('t-box');
    if (!st.doT) {
      tb.innerHTML = '<h3>做T / 波段（可选，当前未启用）</h3>'
        + '<p>主方案不依赖做T。想估算做T参考价位，可展开上方「更多参数」勾选“启用底仓做T/波段估算”。</p>';
    } else if (!L.sharesTotal) {
      tb.innerHTML = '<h3>做T / 波段</h3><p>当前没有可买底仓，做T参数不生效。</p>';
    } else {
      var histT = (p.t && p.t.tpm != null) ? p.t.tpm : null;
      tb.innerHTML = '<h3>做T / 波段参考（仅额外增厚，不计入主方案收益）</h3>'
        + '<div class="t-grid">'
        + '<div class="t-item"><div class="k">正T · 先买后卖</div><div class="v">' + f2(tp.buy) + ' → ' + f2(tp.sell) + '</div><div class="n">回踩 ' + f2(tp.buy) + ' 买，反弹 ' + f2(tp.sell) + ' 卖等量</div></div>'
        + '<div class="t-item"><div class="k">单次动用底仓</div><div class="v">' + tp.tLots + ' 手 / ' + f0(tp.tShares) + ' 股</div><div class="n">约 ' + f1(tp.tShares * p.price / 10000) + ' 万元</div></div>'
        + '<div class="t-item"><div class="k">单次净收益估算</div><div class="v">≈ ' + f0(tp.net) + ' 元</div><div class="n">毛 ' + f0(tp.gross) + ' − 成本 ' + f0(tp.cost) + ' · 步长 ' + f2(tp.step) + ' 元</div></div>'
        + '</div>'
        + '<p style="margin-top:7px;">按每月 ' + f1(tp.tpm) + ' 次估算，一年约增厚 <b>' + f1(tp.annual / 10000) + ' 万元</b>（历史双向触格约 ' + (histT == null ? '—' : f1(histT)) + ' 次/月，实际不稳定）。做T失败尾盘恢复原仓位；财报日、除权除息日、重大公告日不做T。</p>';
    }
  }

  function renderSteps(p, st, L, tp, sims, reachYears) {
    var target = num(st.target, 7);
    var n = L.batches.length;
    var batchTxt = '';
    if (n <= 5) {
      batchTxt = L.batches.map(function (b) { return '第' + b.no + '批 ' + f2(b.price) + ' 元买 ' + f0(b.shares) + ' 股'; }).join('；');
    } else {
      batchTxt = '共 ' + n + ' 批，从 ' + f2(L.batches[0].price) + ' 元开始，逐档下跌买入，详见上方计划表';
    }
    var steps = [];
    steps.push('<b>准备资金：</b>' + esc(p.n) + ' 单独准备 <b>' + f1(st.totalWan) + ' 万元</b>；计划实际投入 <b>' + f1(L.invested / 10000) + ' 万元</b>（' + f1(L.investedPct) + '%），剩余 <b>' + f1(L.cash / 10000) + ' 万元</b> 留作现金垫。');
    steps.push('<b>挂条件单 / 设提醒：</b>' + batchTxt + '。现价 ' + f2(p.price) + '，首批 ' + f2(L.start) + '（' + (p.price <= L.start + 1e-9 ? '已到价，可按现价附近执行' : '比现价低 ' + f1(Math.abs((L.start / p.price - 1) * 100)) + '%，不追涨，等回调') + '）。');
    steps.push('<b>成交后核对：</b>全部成交后约 <b>' + f0(L.sharesTotal) + ' 股</b>，综合成本约 <b>' + f2(L.avgCost) + ' 元</b>（目标 ' + f2(st.cost) + ' 元）；实际成交价不同，回到本页改参数重算。');
    steps.push('<b>分红处理：</b>预计年分红税前 <b>' + f1(L.annualDiv / 10000) + ' 万元</b>，首年税后约 <b>' + f1(L.annualDivAfterTax / 10000) + ' 万元</b>。到账次日再投同一只股票，按 100 股整数倍，不够 1 手留现金；持有满 1 年免税（以券商税务规则为准）。');
    steps.push('<b>达标与复核：</b>按基准情景约 <b>' + (reachYears.base ? reachYears.base + ' 年' : '30 年+') + '</b> 达到年化 ' + f1(target) + '%（保守 ' + (reachYears.cons ? reachYears.cons + ' 年' : '30 年+') + ' · 乐观 ' + (reachYears.opt ? reachYears.opt + ' 年' : '30 年+') + '）。每年财报 / 分红公告后，或股价偏离首批价 10% 以上时复核。');
    steps.push('<b>四条红线（每月底核对）：</b>第 1 月回撤不超过 ' + f1(st.r1) + '%、第 2 月不超过 ' + f1(st.r2) + '%、第 3 月不超过 ' + f1(st.r3) + '%' + (st.r4 ? '；第 4 月必须保本盈利，否则按规则终止平仓' : '') + '。');
    steps.push('<b>均线纪律：</b>不追涨；收盘跌破 5 日均线且次日未收回，先减仓一部分；等回调到买入区再接回。');
    if (st.doT) steps.push('<b>做T / 波段：</b>回踩 ' + f2(tp.buy) + ' 买、反弹 ' + f2(tp.sell) + ' 卖等量 ' + f0(tp.tShares) + ' 股（约 ' + tp.tLots + ' 手）；失败时尾盘恢复原仓位，财报 / 除权日不做T。');
    $('steps').innerHTML = steps.map(function (s, i) { return '<li><span class="n">' + (i + 1) + '</span><div>' + s + '</div></li>'; }).join('');

    var strip = '';
    strip += '<span class="tag ' + (p.soe ? 'ok' : 'warn') + '">' + (p.soe ? '认可：' + esc(p.soe_label || '国央企') : '国央企属性需核实') + '</span>';
    strip += '<span class="tag ' + (p.div5_ok ? 'ok' : 'warn') + '">近5年分红率>3%：' + (p.div5_ok ? '达标' : (p.div5_n || 0) + '/5年') + '</span>';
    strip += '<span class="tag ' + (p.tech ? 'bad' : 'ok') + '">' + (p.tech ? '科技行业：策略回避' : '非科技行业') + '</span>';
    if (p.ma5 != null) strip += '<span class="tag ' + (p.price < p.ma5 ? 'warn' : 'blue') + '">现价 ' + (p.price < p.ma5 ? '低于' : '高于') + ' MA5（' + f2(p.ma5) + '）</span>';
    if (p.zl && p.zh) strip += '<span class="tag">研报买入区 ' + f2(p.zl) + ' ~ ' + f2(p.zh) + '</span>';
    if (p.stop) strip += '<span class="tag">研报止损位 ' + f2(p.stop) + '</span>';
    $('rule-strip').innerHTML = strip;
  }

  function renderRules(p, st, L) {
    var dyRows = '';
    (p.div_years || []).forEach(function (it) {
      var y = it[0], dps = it[1], yld = it[2];
      var cls = yld == null ? '' : (yld > 3 ? 'ok' : 'bad');
      dyRows += '<tr><td>' + y + ' 年</td><td class="r">' + (dps == null ? '—' : f2(dps)) + ' 元/股</td>'
        + '<td class="r">' + (yld == null ? '—' : f2(yld) + '%') + '</td>'
        + '<td><span class="tag ' + cls + '">' + (yld == null ? '无数据' : (yld > 3 ? '>3% 达标' : '≤3% 未达标')) + '</span></td></tr>';
    });
    var tags = '';
    tags += '<span class="tag ' + (p.soe ? 'ok' : 'warn') + '">' + (p.soe ? '国央企/认可：' + esc(p.soe_label || '') : '国央企属性：需人工核实') + '</span>';
    tags += '<span class="tag ' + (p.div5_ok ? 'ok' : 'warn') + '">连续5年分红率>3%：' + (p.div5_ok ? '达标' : (p.div5_n || 0) + '/5 年达标，需核对') + '</span>';
    tags += '<span class="tag ' + (p.tech ? 'bad' : 'ok') + '">' + (p.tech ? '科技股：策略排除' : '非科技行业：通过') + '</span>';
    var fin = '';
    if (p.np_yoy != null) fin += '最新净利润同比 ' + safePct(p.np_yoy, 1) + '；';
    if (p.roe != null) fin += 'ROE ' + f1(p.roe) + '%；';
    fin += 'PE ' + f2(p.pe) + ' / PB ' + f2(p.pb);
    var maTxt = (p.ma5 != null && p.price < p.ma5)
      ? '现价低于 MA5（' + f2(p.ma5) + '）：按纪律若次日未收回先减仓 / 暂缓加仓。'
      : '现价高于 MA5（' + f2(p.ma5) + '）：仍以跌破 5 日均线且次日未收回作为减仓提醒。';
    var html = '<div class="two-col">'
      + '<div><h3 style="margin:0 0 6px;font-size:13.5px;">近 5 年分红率（年度每股分红 ÷ 当年均价）</h3>'
      + '<div class="tbl-wrap" style="margin-top:0;"><table class="tbl compact"><thead><tr><th>年度</th><th class="r">每股分红</th><th class="r">分红率</th><th>规则</th></tr></thead><tbody>'
      + (dyRows || '<tr><td colspan="4">暂无历史分红数据</td></tr>') + '</tbody></table></div></div>'
      + '<div><h3 style="margin:0 0 6px;font-size:13.5px;">规则核对</h3><div class="stock-tags" style="margin-top:0;">' + tags + '</div>'
      + '<div class="callout" style="margin-top:9px;">盈利与估值：' + esc(fin) + '。<br>' + esc(maTxt) + '</div></div>'
      + '</div>' + chartHistory(p);
    $('rules').innerHTML = html;
  }

  function renderAssumptions(p, st) {
    var basisHtml = '';
    if (p && st) {
      var gb = growthBasis(p);
      basisHtml = '<b>0) 增长假设（默认按该股真实数据推导，可手动改）：</b>股价基准增速 ' + f1(st.pgrow) + '%（默认依据：' + esc(gb.pgText) + '，限制在 -5%~15%，假设 PE 不变）；每股分红增速 ' + f1(st.dgrow) + '%（默认依据：' + esc(gb.dgText) + '，限制在 -10%~15%）。<br>';
    }
    $('assumptions').innerHTML = '<div class="callout" style="margin-top:0;line-height:1.85;">'
      + basisHtml
      + '<b>1) 分批价格：</b>按各批资金权重反推触发价，使加权综合成本贴近目标成本；A 股 100 股/手向下取整，金额未计佣金（实际约 0.03%）。<br>'
      + '<b>2) 分红再投：</b>假设各档全部成交后以综合成本为起点；首年按 20% 红利税、持有满 1 年后免税；分红到账次日按当年情景价再投、100 股整数倍；零钱与现金垫按年化 1.5% 计息。<br>'
      + '<b>3) 情景假设：</b>保守 = 基准股价增速 −3%、分红增速 −2%；乐观 = 基准股价增速 +2%、分红增速 +2%；只靠分红 = 股价与分红均 0 增长。仅为规则推演，不是预测。<br>'
      + '<b>4) 回撤红线：</b>按每月固定跌幅逐月模拟，跌到触发价即成交；第 4 月保本按相对总资金收益率 ≥0 检查。跳空、停牌、流动性不足都可能让实际结果偏离。<br>'
      + '<b>5) 边界：</b>不自动交易、不构成投资建议；所有税务与券商规则以实际为准。</div>';
  }

  function renderAll() {
    var p = BY[app.active];
    if (!p) {
      $('plan').classList.add('hidden');
      $('empty').classList.remove('hidden');
      renderTabs();
      return;
    }
    var st = ensureState(p);
    var L = buildLadder(p, st);
    var scnMap = scenarioMap(st);
    var sims = {
      cons: simulate(p, st, L, scnMap.cons.pg, scnMap.cons.dg, 30),
      base: simulate(p, st, L, scnMap.base.pg, scnMap.base.dg, 30),
      opt: simulate(p, st, L, scnMap.opt.pg, scnMap.opt.dg, 30),
      zero: simulate(p, st, L, 0, 0, 30)
    };
    var reachYears = { cons: sims.cons.hitYear, base: sims.base.hitYear, opt: sims.opt.hitYear, zero: sims.zero.hitYear };
    var tp = tPlan(p, st, L, Math.floor(L.sharesTotal / 100));
    $('empty').classList.add('hidden');
    $('plan').classList.remove('hidden');
    renderTabs();
    renderStockHead(p, st, L);
    renderKpis(p, st, L, sims, reachYears);
    renderAlloc(st, L);
    renderLadder(p, st, L);
    renderReach(p, st, L, sims, scnMap, reachYears);
    renderRedline(p, st, L, tp);
    renderSteps(p, st, L, tp, sims, reachYears);
    renderRules(p, st, L);
    renderAssumptions(p, st);
    var gbEl = $('growth-basis');
    if (gbEl) {
      var gbNow = growthBasis(p);
      gbEl.innerHTML = '<b>默认增长依据：</b>股价基准增速 ' + f1(gbNow.pgrow) + '%（' + esc(gbNow.pgText) + '）；分红基准增速 ' + f1(gbNow.dgrow) + '%（' + esc(gbNow.dgText) + '）。当前参数：股价 ' + f1(st.pgrow) + '% / 分红 ' + f1(st.dgrow) + '%。';
    }
    var footPlan = '数据快照：' + esc(UPDATED_AT || '—') + ' · 覆盖 ' + (META.count || PLANS.length) + ' 只 A 股（本地完整测算池）· '
      + esc(META.data_note || '行情/研报/分红来自公开数据') + '<br>计算全部由本页代码完成；不自动交易、不预测股价、不构成投资建议。'
      + '首页与旧版入口保持可访问：<a href="index.html" style="text-decoration:underline;">返回首页</a>';
    HIST.footPlan = footPlan;
    if (HIST.mode === 'plan') $('foot').innerHTML = footPlan;
  }

  function scheduleRender() {
    clearTimeout(renderTimer);
    renderTimer = setTimeout(function () { readParams(); renderAll(); }, 70);
  }

  function buildCopyText(p, st, L, sims, reachYears) {
    var lines = [];
    lines.push('【AI 建仓方案测算器】' + p.n + '（' + p.s + '）');
    lines.push('现价 ' + f2(p.price) + ' 元；每只资金 ' + f1(st.totalWan) + ' 万元；目标年化 ' + f1(st.target) + '%');
    lines.push('分批计划：');
    L.batches.forEach(function (b) {
      lines.push('  第' + b.no + '批：' + f2(b.price) + ' 元买 ' + f0(b.shares) + ' 股（' + f1(b.weight) + '%，约 ' + f1(b.amount / 10000) + ' 万）');
    });
    lines.push('合计 ' + f0(L.sharesTotal) + ' 股，实际投入 ' + f1(L.invested / 10000) + ' 万，综合成本 ' + f2(L.avgCost) + ' 元，留现金 ' + f1(L.cash / 10000) + ' 万。');
    lines.push('预计年分红税前 ' + f1(L.annualDiv / 10000) + ' 万；基准 ' + (reachYears.base || '30年+') + ' 年达到目标年化，保守 ' + (reachYears.cons || '30年+') + ' 年，乐观 ' + (reachYears.opt || '30年+') + ' 年。');
    lines.push('纪律：第1月回撤≤' + f1(st.r1) + '%、第2月≤' + f1(st.r2) + '%、第3月≤' + f1(st.r3) + '%' + (st.r4 ? '，第4月必须保本盈利，否则按规则终止平仓' : '') + '。');
    lines.push('以上为规则测算，不是收益承诺；不自动交易、不构成投资建议。');
    return lines.join('\n');
  }

  // ==================== AI 可选层 ====================
  function fillAiCfg() {
    var c = app.aiCfg || {};
    $('ai-endpoint').value = c.endpoint || 'https://api.openai.com/v1/chat/completions';
    $('ai-model').value = c.model || 'gpt-4o-mini';
    $('ai-key').value = c.key || '';
  }
  function readAiCfg() {
    return {
      endpoint: norm($('ai-endpoint').value) || 'https://api.openai.com/v1/chat/completions',
      model: norm($('ai-model').value) || 'gpt-4o-mini',
      key: norm($('ai-key').value)
    };
  }
  function aiShow(txt, err) {
    var box = $('ai-box');
    if (txt) { box.classList.remove('hidden'); box.textContent = txt; } else { box.classList.add('hidden'); box.textContent = ''; }
    $('ai-err').textContent = err || '';
  }
  function callAI(messages) {
    var cfg = readAiCfg();
    if (!cfg.key) return Promise.reject(new Error('还没有填 API Key：请在下面填好接口地址、模型和 Key，点“保存到本机”。'));
    return fetch(cfg.endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + cfg.key },
      body: JSON.stringify({ model: cfg.model, temperature: 0, messages: messages })
    }).then(function (r) {
      if (!r.ok) return r.text().then(function (t) { throw new Error('接口返回 ' + r.status + '：' + String(t || '').slice(0, 160)); });
      return r.json();
    }).then(function (j) {
      var c = j && j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content;
      if (!c) throw new Error('接口没有返回内容。');
      return String(c);
    }).catch(function (e) {
      if (e && e.message && e.message.indexOf('Failed to fetch') >= 0) {
        throw new Error('浏览器无法访问这个接口（可能是跨域限制或网络问题）。可改用支持跨域的接口，或直接用本地规则。');
      }
      throw e;
    });
  }
  function aiParse() {
    var text = norm($('nl').value);
    if (!text) { showMsg('先在输入框写一句需求，再用 AI 解析。', 'err'); return; }
    aiShow('正在请 AI 解析需求（数值仍由本地代码计算）…', '');
    var prompt = '你是股票建仓工具的参数解析器。只输出 JSON，不要解释，不要计算任何收益数字。字段没有提到用 null：'
      + '{"stocks":["股票名称"],"per_stock_wan":数字或null,"total_wan":数字或null,"cap_pct":数字或null,"target_annual":数字或null,"batches":3或5或10或"pyramid"或null,"start_price":数字或null,"target_cost":数字或null,"dividend_growth":数字或null,"price_growth":数字或null}。'
      + '用户原话：' + text;
    callAI([{ role: 'system', content: '只输出合法 JSON。' }, { role: 'user', content: prompt }]).then(function (content) {
      var m = content.match(/\{[\s\S]*\}/);
      if (!m) throw new Error('AI 没有返回 JSON：' + content.slice(0, 120));
      var j = JSON.parse(m[0]);
      var txt = (j.stocks || []).join('，');
      var local = parseNatural('给' + txt + '做方案');
      var per = j.per_stock_wan != null ? Number(j.per_stock_wan) : null;
      if (per == null && j.total_wan != null) per = Number(j.total_wan) * ((j.cap_pct != null ? Number(j.cap_pct) : (local.capPct != null ? local.capPct : 20)) / 100);
      if (per == null) per = local.perStockWan;
      var parsed = {
        symbols: local.symbols, perStockWan: per,
        target: j.target_annual != null ? Number(j.target_annual) : local.target,
        preset: (j.batches === 'pyramid' || j.batches === 3 || j.batches === 5 || j.batches === 10) ? String(j.batches) : local.preset,
        start: j.start_price != null ? Number(j.start_price) : local.start,
        cost: j.target_cost != null ? Number(j.target_cost) : local.cost,
        dgrow: j.dividend_growth != null ? Number(j.dividend_growth) : local.dgrow,
        pgrow: j.price_growth != null ? Number(j.price_growth) : local.pgrow
      };
      if (applyParsed(parsed, text)) aiShow('AI 已把需求解析成参数，并交给本地代码重新计算。', '');
      else aiShow('', 'AI 返回的股票名称无法在本地目录匹配，请改用股票全称或 6 位代码。');
    }).catch(function (e) { aiShow('', e && e.message ? e.message : String(e)); });
  }
  function aiExplain() {
    var p = BY[app.active];
    if (!p) { showMsg('先选一只股票并算出方案，再用 AI 解读。', 'err'); return; }
    var st = ensureState(p);
    var L = buildLadder(p, st);
    var scnMap = scenarioMap(st);
    var sims = { cons: simulate(p, st, L, scnMap.cons.pg, scnMap.cons.dg, 30), base: simulate(p, st, L, scnMap.base.pg, scnMap.base.dg, 30), opt: simulate(p, st, L, scnMap.opt.pg, scnMap.opt.dg, 30) };
    var payload = {
      stock: p.n, code: p.s, price: p.price, target_annual: st.target, total_wan: st.totalWan,
      invested_wan: +(L.invested / 10000).toFixed(1), avg_cost: +L.avgCost.toFixed(2), cost_target: st.cost,
      batches: L.batches.map(function (b) { return { no: b.no, pct: +b.weight.toFixed(1), price: b.price, shares: b.shares, amount_wan: +(b.amount / 10000).toFixed(1) }; }),
      annual_dividend_wan: +(L.annualDiv / 10000).toFixed(1), annual_dividend_after_tax_wan: +(L.annualDivAfterTax / 10000).toFixed(1),
      reach_year_base: sims.base.hitYear, reach_year_cons: sims.cons.hitYear, reach_year_opt: sims.opt.hitYear,
      redline_hist_pass_pct: p.stats && p.stats.rl_pass, cagr5_pct: p.stats && p.stats.cagr5, mdd1y_pct: p.stats && p.stats.mdd1y,
      rules: { div5_ok: p.div5_ok, soe_label: p.soe_label, tech: p.tech, ma5_now: p.ma5, price_now: p.price },
      notes: '以上数字由代码算好，严禁修改或重新计算；只做解释。'
    };
    aiShow('正在请 AI 把计算结果讲成大白话…', '');
    var prompt = '请用通俗简体中文、面向没有金融基础的长辈，把下面这份已算好的股票建仓方案解释成 6 条以内的执行要点。'
      + '要求：1) 不得改动任何数字，不得自己重算；2) 说清每批买什么价、多少股；3) 说清分红再投、多久可能达到目标年化；4) 明确提示回撤红线只是纪律、不是保本承诺；5) 不推荐自动交易，不预测股价。\n方案数据：' + JSON.stringify(payload);
    callAI([{ role: 'system', content: '你只负责解释已给出的计算结果，绝不修改或重算数字。' }, { role: 'user', content: prompt }]).then(function (content) {
      aiShow(content, '');
    }).catch(function (e) { aiShow('', e && e.message ? e.message : String(e)); });
  }

  // ==================== 事件 ====================
  function doNlParse() {
    var text = norm($('nl').value);
    if (!text) { showMsg('请先写一句需求，例如：给光大银行和邮储银行各做600万，年化7%以上，分3批。', 'err'); return; }
    var parsed = parseNatural(text);
    applyParsed(parsed, text);
  }

  function bindVoice() {
    var btn = $('voice-btn');
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    var rec = null, listening = false;
    btn.addEventListener('click', function () {
      if (!SR) {
        showMsg('当前浏览器不支持网页语音识别。请点上面的输入框，用手机键盘自带的麦克风说话，或直接打字；打字同样会自动测算。', 'err');
        $('nl').focus();
        return;
      }
      if (listening && rec) { try { rec.stop(); } catch (e) {} return; }
      try {
        rec = new SR();
        rec.lang = 'zh-CN';
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        rec.continuous = false;
        rec.onstart = function () {
          listening = true; btn.classList.add('on'); btn.textContent = '⏹ 正在听，点这里停止';
          showMsg('请说话，例如：给光大银行和邮储银行各做600万，年化7%以上，分3批。', '');
        };
        rec.onresult = function (ev) {
          var t = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : '';
          $('nl').value = t;
          showMsg('语音识别结果：' + t + '（如有错字可直接改文字）', '');
          if (t) setTimeout(doNlParse, 180);
        };
        rec.onerror = function (ev) {
          var code = ev && ev.error ? ev.error : '未知错误';
          var msg = code === 'not-allowed' ? '没有麦克风权限，请在浏览器地址栏允许麦克风后重试。' : '语音识别不可用（' + code + '）。请直接打字，或点输入框用手机键盘语音。';
          showMsg(msg, 'err');
        };
        rec.onend = function () { listening = false; btn.classList.remove('on'); btn.textContent = '🎤 语音输入'; };
        rec.start();
      } catch (e) {
        showMsg('启动语音失败，请直接用键盘输入。', 'err');
      }
    });
  }

  // ==================== 历史分红再投回测 ====================
  function histIntToDate(v) {
    var s = String(v == null ? '' : v);
    if (s.length !== 8) return s;
    return s.slice(0, 4) + '-' + s.slice(4, 6) + '-' + s.slice(6, 8);
  }
  function histDateToInt(s) {
    var t = String(s == null ? '' : s).replace(/[^\d]/g, '');
    return t.length === 8 ? parseInt(t, 10) : 0;
  }
  function histDays(a, b) {
    var sa = String(a), sb = String(b);
    if (sa.length !== 8 || sb.length !== 8) return 0;
    var da = Date.UTC(Number(sa.slice(0, 4)), Number(sa.slice(4, 6)) - 1, Number(sa.slice(6, 8)));
    var db = Date.UTC(Number(sb.slice(0, 4)), Number(sb.slice(4, 6)) - 1, Number(sb.slice(6, 8)));
    return Math.round((db - da) / 86400000);
  }
  function histSetLoading(on, msg) {
    var holdMode = HIST.mode === 'hold';
    var el = $(holdMode ? 'hold-loading' : 'hist-loading');
    var emp = $(holdMode ? 'hold-empty' : 'hist-empty');
    var res = $(holdMode ? 'hold-result' : 'hist-result');
    if (!el) return;
    el.classList.toggle('hidden', !on);
    if (msg) {
      var lm = $(holdMode ? 'hold-loading-msg' : 'hist-loading-msg');
      if (lm) lm.textContent = msg;
    }
    if (on) {
      if (emp) emp.classList.add('hidden');
      if (res) res.classList.add('hidden');
    }
  }
  function histShowEmpty(msg) {
    var holdMode = HIST.mode === 'hold';
    var emp = $(holdMode ? 'hold-empty' : 'hist-empty');
    var res = $(holdMode ? 'hold-result' : 'hist-result');
    var defMsg = holdMode ? '选择一只股票，按除权日收盘价买入，或直接填你想买入的价格，就会用真实历史行情自动计算并画出K线。' : '选择一只股票，输入起始日期和本金，就会按真实历史数据自动计算。';
    if (emp) { emp.textContent = msg || defMsg; emp.classList.remove('hidden'); }
    if (res) res.classList.add('hidden');
  }
  function histDecodePayload() {
    var d = window.__HIST_BACKTEST;
    if (!d || !d.buf || !d.stocks || !d.dates) return false;
    try {
      var bin = atob(d.buf);
      var len = bin.length;
      var raw = new Uint8Array(len);
      for (var i = 0; i < len; i++) raw[i] = bin.charCodeAt(i);
      HIST.rawDv = null;
      if (d.rbuf) {
        var rbin = atob(d.rbuf);
        var rlen = rbin.length;
        var rbuf = new ArrayBuffer(rlen);
        var rbytes = new Uint8Array(rbuf);
        for (var k = 0; k < rlen; k++) rbytes[k] = rbin.charCodeAt(k);
        HIST.rawDv = new DataView(rbuf);
      }
      HIST.data = d;
      HIST.dv = new DataView(raw.buffer);
      HIST.dateIdx = {};
      for (var j = 0; j < d.dates.length; j++) HIST.dateIdx[d.dates[j]] = j;
      HIST.loaded = true;
      return true;
    } catch (e) {
      return false;
    }
  }
  function histEnsureData(cb) {
    if (HIST.loaded) { if (cb) cb(); return; }
    if (cb) HIST.queue.push(cb);
    if (HIST.loading) return;
    HIST.loading = true;
    histSetLoading(true, '正在加载全市场历史行情（约 8 MB），首次需要几秒…');
    var s = document.createElement('script');
    s.src = 'assets/hist_backtest_data.js';
    s.async = true;
    s.onload = function () {
      HIST.loading = false;
      if (!histDecodePayload()) {
        histSetLoading(false);
        histShowEmpty('历史行情文件格式异常，请刷新重试。');
        HIST.queue = [];
        return;
      }
      histSetLoading(false);
      var q = HIST.queue || [];
      HIST.queue = [];
      for (var i = 0; i < q.length; i++) {
        try { q[i](); } catch (e) {}
      }
      if (HIST.mode === 'hist' && !HIST.sym) histInitDefault();
    };
    s.onerror = function () {
      HIST.loading = false;
      histSetLoading(false);
      histShowEmpty('加载历史行情失败：请检查网络后刷新重试。');
      HIST.queue = [];
    };
    document.head.appendChild(s);
  }
  function histStock(sym) {
    return (HIST.data && HIST.data.stocks) ? HIST.data.stocks[sym] : null;
  }
  function histLastIdxSt(st) {
    return HIST.dateIdx[st.l];
  }
  function histQ(st, idx) {
    if (!HIST.dv) return 0;
    var fi = Number(st.f), li = histLastIdxSt(st);
    if (idx < fi || idx > li) return 0;
    return HIST.dv.getUint16((Number(st.o) + idx - fi) * 2, true);
  }
  function histPrice(st, idx) {
    var q = histQ(st, idx);
    if (!q) return 0;
    return Number(st.lo) + q * (Number(st.hi) - Number(st.lo)) / 65535;
  }
  function histRawPrice(st, idx) {
    if (!HIST.rawDv || !st || !st.raw || st.ro == null) return 0;
    var rf = Number(st.rf), rl = Number(st.rl);
    if (idx < rf || idx > rl) return 0;
    var off = (Number(st.ro) + idx - rf) * 2;
    if (off < 0 || off + 2 > HIST.rawDv.byteLength) return 0;
    var q = HIST.rawDv.getUint16(off, true);
    if (!q) return 0;
    return Number(st.rlo) + q * (Number(st.rhi) - Number(st.rlo)) / 65535;
  }
  function histLowerIdx(v) {
    var dates = HIST.data.dates, lo = 0, hi = dates.length;
    while (lo < hi) {
      var mid = (lo + hi) >> 1;
      if (dates[mid] < v) lo = mid + 1; else hi = mid;
    }
    return lo;
  }
  function histUpperIdx(v) {
    var dates = HIST.data.dates, lo = 0, hi = dates.length;
    while (lo < hi) {
      var mid = (lo + hi) >> 1;
      if (dates[mid] <= v) lo = mid + 1; else hi = mid;
    }
    return lo - 1;
  }
  function histFindForward(st, fromIdx) {
    var i0 = Math.max(Number(st.f), fromIdx), li = histLastIdxSt(st);
    for (var i = i0; i <= li; i++) if (histQ(st, i) > 0) return i;
    return -1;
  }
  function histFindBackward(st, toIdx) {
    var i0 = Math.min(histLastIdxSt(st), toIdx), fi = Number(st.f);
    for (var i = i0; i >= fi; i--) if (histQ(st, i) > 0) return i;
    return -1;
  }

  function histCompute(sym, startStr, endStr, capitalWan) {
    if (!HIST.loaded) return { error: '历史行情尚未加载' };
    var st = histStock(sym);
    if (!st) return { error: '这只股票暂无历史行情数据' };
    var dates = HIST.data.dates;
    var capital = Math.max(1, num(capitalWan, 365));
    var sReq = histDateToInt(startStr) || Number(st.d);
    var eReq = histDateToInt(endStr) || Number(st.l);
    var notes = [];
    if (sReq < Number(st.d)) {
      sReq = Number(st.d);
      notes.push('起始日期早于该股可用行情，已顺延至首个交易日 ' + histIntToDate(st.d));
    }
    if (sReq > Number(st.l)) sReq = Number(st.l);
    if (eReq > Number(st.l)) {
      eReq = Number(st.l);
      notes.push('结束日期晚于最新行情，已截到 ' + histIntToDate(st.l));
    }
    if (eReq < Number(st.d)) eReq = Number(st.d);
    if (eReq < sReq) {
      eReq = sReq;
      notes.push('结束日期早于起始日期，已按同一天处理');
    }
    var sIdx = histFindForward(st, histLowerIdx(sReq));
    var eIdx = histFindBackward(st, histUpperIdx(eReq));
    if (sIdx < 0 || eIdx < 0 || eIdx < sIdx) {
      return { error: '所选区间内没有可用的交易日行情，请调整日期。' };
    }
    var startDate = dates[sIdx], endDate = dates[eIdx];
    if (startDate !== sReq && notes.join('').indexOf('起始日期') < 0) {
      notes.push('起始日 ' + histIntToDate(sReq) + ' 不是交易日，已取之后首个交易日 ' + histIntToDate(startDate));
    }
    if (endDate !== eReq && notes.join('').indexOf('结束日期') < 0) {
      notes.push('结束日 ' + histIntToDate(eReq) + ' 不是交易日，已取之前最后一个交易日 ' + histIntToDate(endDate));
    }
    var p0 = histPrice(st, sIdx), p1 = histPrice(st, eIdx);
    if (!(p0 > 0) || !(p1 > 0)) return { error: '区间起止价格缺失' };
    var ratio = p1 / p0;
    var days = histDays(startDate, endDate);
    var years = days > 0 ? days / 365.25 : 0;
    var totalPct = (ratio - 1) * 100;
    var cagr = days > 0 ? (Math.pow(ratio, 365.25 / days) - 1) * 100 : 0;
    var simple = days > 0 ? totalPct / (days / 365.25) : 0;
    var endValue = capital * 10000 * ratio;
    var profit = endValue - capital * 10000;

    // 最大回撤（按前复权日线）
    var peak = p0, mdd = 0;
    for (var i = sIdx; i <= eIdx; i++) {
      var px = histPrice(st, i);
      if (!(px > 0)) continue;
      if (px > peak) peak = px;
      var dd = px / peak - 1;
      if (dd < mdd) mdd = dd;
    }

    // 月末资产采样（图表用）
    var points = [{ d: startDate, vWan: capital }];
    if (eIdx > sIdx) {
      var lastMonth = 0, lastI = -1;
      for (var j = sIdx + 1; j <= eIdx; j++) {
        var qj = histQ(st, j);
        if (!qj) continue;
        var ym = Math.floor(dates[j] / 100);
        if (lastI >= 0 && ym !== lastMonth) {
          points.push({ d: dates[lastI], vWan: capital * histPrice(st, lastI) / p0 });
        }
        lastMonth = ym;
        lastI = j;
      }
      if (lastI >= 0 && lastI !== sIdx) {
        points.push({ d: dates[lastI], vWan: capital * histPrice(st, lastI) / p0 });
      }
    }
    if (points.length === 1 || points[points.length - 1].d !== endDate) {
      points.push({ d: endDate, vWan: capital * ratio });
    }

    // 自然年逐年表
    var yearRows = [];
    yearRows.push({
      label: histIntToDate(startDate),
      date: startDate, valWan: capital, yearProfit: null,
      cumProfit: 0, cumPct: 0, cagr: null
    });
    var startYear = Math.floor(startDate / 10000);
    var endYear = Math.floor(endDate / 10000);
    var prevVal = capital;
    var lastRowDate = startDate;
    for (var y = startYear; y <= endYear; y++) {
      var yEnd = Math.min(y * 10000 + 1231, endDate);
      var yi = histFindBackward(st, Math.min(histUpperIdx(yEnd), eIdx));
      if (yi < sIdx) continue;
      var yd = dates[yi];
      if (yd === startDate) continue;
      var rateY = histPrice(st, yi) / p0;
      var valY = capital * rateY;
      var daysY = histDays(startDate, yd);
      var cagrY = (daysY > 0 && rateY > 0) ? (Math.pow(rateY, 365.25 / daysY) - 1) * 100 : 0;
      var isFinal = yi === eIdx;
      var yearLastIdx = histFindBackward(st, histUpperIdx(y * 10000 + 1231));
      var labelY = String(y) + ' 年末';
      if (yi === eIdx && yearLastIdx >= 0 && yi < yearLastIdx) {
        labelY = String(y) + ' 至 ' + histIntToDate(yd).slice(5);
      }
      yearRows.push({
        label: labelY,
        date: yd, valWan: valY, yearProfit: valY - prevVal,
        cumProfit: valY - capital, cumPct: (rateY - 1) * 100, cagr: cagrY, isFinal: isFinal
      });
      prevVal = valY;
      lastRowDate = yd;
      if (isFinal) break;
    }
    if (endDate !== startDate && lastRowDate !== endDate) {
      var valE = capital * ratio;
      var daysE = histDays(startDate, endDate);
      yearRows.push({
        label: '至 ' + histIntToDate(endDate),
        date: endDate, valWan: valE, yearProfit: valE - prevVal,
        cumProfit: valE - capital, cumPct: totalPct,
        cagr: daysE > 0 ? (Math.pow(ratio, 365.25 / daysE) - 1) * 100 : 0,
        isFinal: true
      });
    }

    // 期间现金分红事件（除息日在 (start, end]）
    var divs = [];
    var divSum = 0;
    (st.divs || []).forEach(function (it) {
      if (!it || it.length < 2) return;
      var ex = Number(it[0]), dps = Number(it[1]);
      if (ex > startDate && ex <= endDate && dps > 0) {
        divs.push({ ex: ex, dps: dps });
        divSum += dps;
      }
    });

    if (years < 1) {
      notes.push('持有不满 1 年，年化数字仅按区间折算，参考意义有限；未扣红利税（默认持有满 1 年免税口径）。');
    }

    var p = BY[sym];
    return {
      sym: sym, name: st.n || (p ? p.n : sym), st: st,
      startDate: startDate, endDate: endDate, days: days, years: years,
      startPrice: p0, endPrice: p1, ratio: ratio,
      totalPct: totalPct, cagr: cagr, simple: simple,
      capitalWan: capital, endValue: endValue, profit: profit,
      mdd: mdd, points: points, yearRows: yearRows,
      divs: divs, divSum: divSum, notes: notes,
      latestPrice: p ? num(p.price, 0) : histPrice(st, histLastIdxSt(st))
    };
  }

  function histChart(r) {
    var pts = r.points || [];
    if (!pts.length) return '';
    var narrow = (typeof window !== 'undefined' && (window.innerWidth || 900) <= 640);
    var W = narrow ? 430 : 760, H = narrow ? 245 : 280;
    var pl = narrow ? 44 : 58, pr = narrow ? 12 : 18, pt = 20, pb = narrow ? 28 : 34;
    var fs = narrow ? 11.5 : 10.5;
    var vals = pts.map(function (x) { return x.vWan; });
    vals.push(r.capitalWan);
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if (!(hi > lo)) { hi = lo * 1.05 + 1; lo = lo * 0.95; }
    var pad = (hi - lo) * 0.08;
    lo = Math.max(0, lo - pad); hi = hi + pad;
    function X(i) { return pl + (W - pl - pr) * (pts.length <= 1 ? 0 : i / (pts.length - 1)); }
    function Y(v) { return pt + (H - pt - pb) * (1 - (v - lo) / (hi - lo)); }
    var svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="历史资产走势">';
    for (var g = 0; g <= 4; g++) {
      var gy = lo + (hi - lo) * g / 4;
      var yy = Y(gy);
      svg += '<line x1="' + pl + '" y1="' + yy.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + yy.toFixed(1) + '" stroke="#e2e8f0" stroke-width="1"/>';
      svg += '<text x="' + (pl - 6) + '" y="' + (yy + 4).toFixed(1) + '" text-anchor="end" font-size="' + fs + '" fill="#64748b">' + (Math.abs(gy) >= 1000 ? f0(gy) : f1(gy)) + '</text>';
    }
    var capY = Y(r.capitalWan).toFixed(1);
    svg += '<line x1="' + pl + '" y1="' + capY + '" x2="' + (W - pr) + '" y2="' + capY + '" stroke="#94a3b8" stroke-width="1.3" stroke-dasharray="5 4"/>';
    svg += '<text x="' + (W - pr - 2) + '" y="' + (Number(capY) - 6) + '" text-anchor="end" font-size="' + fs + '" fill="#64748b">本金 ' + f1(r.capitalWan) + ' 万</text>';
    var line = '';
    for (var i = 0; i < pts.length; i++) line += (i ? ' L' : 'M') + X(i).toFixed(1) + ',' + Y(pts[i].vWan).toFixed(1);
    var area = line + ' L' + X(pts.length - 1).toFixed(1) + ',' + Y(lo).toFixed(1) + ' L' + X(0).toFixed(1) + ',' + Y(lo).toFixed(1) + ' Z';
    svg += '<path d="' + area + '" fill="#2563eb" opacity="0.07"/>';
    svg += '<path d="' + line + '" fill="none" stroke="#2563eb" stroke-width="' + (narrow ? 2.2 : 2.6) + '" stroke-linejoin="round" stroke-linecap="round"/>';
    var lx = X(pts.length - 1).toFixed(1), ly = Y(pts[pts.length - 1].vWan).toFixed(1);
    svg += '<circle cx="' + lx + '" cy="' + ly + '" r="' + (narrow ? 3.5 : 4) + '" fill="#2563eb" stroke="#fff" stroke-width="2"/>';
    svg += '<text x="' + (X(pts.length - 1) - 6).toFixed(1) + '" y="' + (Y(pts[pts.length - 1].vWan) - 7).toFixed(1) + '" text-anchor="end" font-size="' + (narrow ? 12.5 : 12) + '" font-weight="800" fill="#1d4ed8">' + f1(pts[pts.length - 1].vWan) + ' 万</text>';
    var tickCount = Math.min(5, pts.length);
    for (var t = 0; t < tickCount; t++) {
      var ti = tickCount === 1 ? 0 : Math.round(t * (pts.length - 1) / (tickCount - 1));
      var td = histIntToDate(pts[ti].d);
      var lab = r.years >= 1.5 ? td.slice(0, 4) : td.slice(2, 10);
      var anchor = t === 0 ? 'start' : (t === tickCount - 1 ? 'end' : 'middle');
      svg += '<text x="' + X(ti).toFixed(1) + '" y="' + (H - 7) + '" text-anchor="' + anchor + '" font-size="' + fs + '" fill="#64748b">' + esc(lab) + '</text>';
    }
    svg += '</svg>';
    return svg;
  }

  function histRenderAll() {
    if (!HIST.loaded || !HIST.sym) return;
    histReadInputs();
    var r = histCompute(HIST.sym, HIST.start, HIST.end, HIST.capital);
    if (r.error) { histShowEmpty(r.error); return; }
    $('hist-empty').classList.add('hidden');
    $('hist-result').classList.remove('hidden');
    var st = r.st, meta = HIST.data.meta || {};
    var firstD = histIntToDate(st.d), lastD = histIntToDate(st.l);
    $('hist-name').innerHTML = esc(r.name) + '<span class="code">' + esc(r.sym) + '</span>';
    $('hist-tags').innerHTML = '<span class="tag blue">A 股</span><span class="tag">前复权</span><span class="tag">除息日收盘再投</span><span class="tag">复利年化</span>';
    $('hist-range-note').innerHTML = '可用数据：' + esc(firstD) + ' 至 ' + esc(lastD) + '（前复权日线）· 回测区间：' + esc(histIntToDate(r.startDate)) + ' 至 ' + esc(histIntToDate(r.endDate)) + ' · 起点复权价 ' + f2(r.startPrice) + ' 元（已按历年分红调整，不是当年实际成交价）→ 终点复权价 ' + f2(r.endPrice) + ' 元';
    var latestPrice = num(r.latestPrice, 0);
    $('hist-last-price').innerHTML = f2(latestPrice) + '<small>元</small>';
    $('hist-last-date').textContent = '最新收盘 · ' + histIntToDate(meta.asof || st.l) + '（数据截止）';
    $('hist-band').className = 'action-band ' + (r.profit >= 0 ? 'go' : 'wait');
    $('hist-band').innerHTML = '从 <b>' + esc(histIntToDate(r.startDate)) + '</b> 收盘一次性投入 <b>' + f1(r.capitalWan) + ' 万元</b>，分红再投，到 <b>' + esc(histIntToDate(r.endDate)) + '</b> 变为 <b>' + f1(r.endValue / 10000) + ' 万元</b>；'
      + (r.profit >= 0 ? '赚了 ' : '亏了 ') + '<b>' + f1(Math.abs(r.profit) / 10000) + ' 万元</b>，总收益率 <b>' + pct(r.totalPct, 2, true) + '</b>，复利年化 <b>' + pct(r.cagr, 2, true) + '</b>，单利对照 ' + pct(r.simple, 2, true) + '。';

    var kpiItems = [
      { k: '期末总资产', v: f1(r.endValue / 10000) + '<small>万元</small>', n: '初始本金 ' + f1(r.capitalWan) + ' 万元', c: '#2563eb' },
      { k: '累计收益', v: (r.profit >= 0 ? '+' : '−') + f1(Math.abs(r.profit) / 10000) + '<small>万元</small>', n: '总收益率 ' + pct(r.totalPct, 2, true), c: r.profit >= 0 ? '#dc2626' : '#15803d' },
      { k: '复利年化（标准）', v: pct(r.cagr, 2, true), n: '单利对照 ' + pct(r.simple, 2, true) + '（仅参考）', c: '#0f766e' },
      { k: '最大回撤', v: (r.mdd * 100).toFixed(1) + '%', n: '持有 ' + f1(r.years) + ' 年' + (r.divs.length ? ' · 分红 ' + r.divs.length + ' 次' : ''), c: '#b45309' }
    ];
    $('hist-kpis').innerHTML = kpiItems.map(function (it) {
      return '<div class="kpi" style="--kc:' + it.c + '"><div class="k">' + esc(it.k) + '</div><div class="v">' + it.v + '</div><div class="n">' + esc(it.n) + '</div></div>';
    }).join('');

    $('hist-summary').innerHTML = '<b>怎么理解：</b>把 <b>' + f1(r.capitalWan) + ' 万元</b>放在 ' + esc(r.name) + ' 上，从 ' + esc(histIntToDate(r.startDate)) + ' 拿到 ' + esc(histIntToDate(r.endDate)) + '，期间现金分红全部在除息日收盘价继续买入，复利年化是 <b>' + pct(r.cagr, 2, true) + '</b>。前复权价格已经包含现金分红再投，所以不需要再手动把分红加一遍。';
    var warns = (r.notes || []).slice();
    if (warns.length) {
      $('hist-warn').innerHTML = warns.map(function (w) { return '⚠ ' + esc(w); }).join('<br>');
      $('hist-warn').classList.remove('hidden');
    } else {
      $('hist-warn').classList.add('hidden');
      $('hist-warn').innerHTML = '';
    }

    $('hist-chart').innerHTML = histChart(r);
    $('hist-chart-tip').textContent = '月末采样 ' + r.points.length + ' 个点；数据截至 ' + histIntToDate(meta.asof || st.l) + '。前复权口径，未计佣金、印花税和红利税；历史回测不代表未来收益。';

    var yhtml = '<table class="tbl"><thead><tr><th>日期</th><th class="r">期末资产（万元）</th><th class="r">当年收益（万元）</th><th class="r">累计收益（万元）</th><th class="r">累计收益率</th><th class="r">复利年化</th></tr></thead><tbody>';
    (r.yearRows || []).forEach(function (row) {
      var cls = row.isFinal ? ' class="hl"' : '';
      yhtml += '<tr' + cls + '><td>' + esc(row.label) + '</td>'
        + '<td class="r">' + f1(row.valWan) + '</td>'
        + '<td class="r">' + (row.yearProfit == null ? '—' : ((row.yearProfit >= 0 ? '+' : '−') + f1(Math.abs(row.yearProfit)))) + '</td>'
        + '<td class="r">' + ((row.cumProfit >= 0 ? '+' : '−') + f1(Math.abs(row.cumProfit))) + '</td>'
        + '<td class="r">' + pct(row.cumPct, 2, true) + '</td>'
        + '<td class="r">' + (row.cagr == null ? '—' : pct(row.cagr, 2, true)) + '</td></tr>';
    });
    yhtml += '</tbody></table>';
    $('hist-year-table').innerHTML = yhtml;
    $('hist-year-note').textContent = '首尾年度可能是不完整年度；年数按自然日÷365.25 计算；表内资产按前复权价格换算，已包含分红再投。';

    $('hist-compound-card').innerHTML = '<h3>复利年化（标准口径）</h3><div style="font-size:28px;font-weight:900;color:#0f766e;line-height:1.3;">' + pct(r.cagr, 2, true) + '</div><p>公式：（期末 ÷ 期初）<sup>365.25 ÷ 持有天数</sup> − 1。每一年的收益滚入下一年，这是通常所说的“年化收益率”。</p>';
    $('hist-simple-card').innerHTML = '<h3>单利年化（只作对照）</h3><div style="font-size:28px;font-weight:900;color:#64748b;line-height:1.3;">' + pct(r.simple, 2, true) + '</div><p>公式：总收益率 ÷ 持有年数。不把中间收益滚入，数值通常会偏高，不能把它当成标准年化。</p>';
    $('hist-compare-note').innerHTML = '<b>对照：</b>本区间总收益率 <b>' + pct(r.totalPct, 2, true) + '</b>，持有 <b>' + f1(r.years) + ' 年</b>。按复利年化是 <b>' + pct(r.cagr, 2, true) + '</b>，按单利是 ' + pct(r.simple, 2, true) + '，两者相差约 ' + Math.abs(r.simple - r.cagr).toFixed(2) + ' 个百分点。判断收益是否达标，应统一用复利年化。';

    var dsum = $('hist-div-summary');
    if (r.divs.length) {
      dsum.textContent = '查看期间现金分红明细（共 ' + r.divs.length + ' 次，名义每股合计 ' + r.divSum.toFixed(3) + ' 元）';
      var dh = '<table class="tbl"><thead><tr><th>序号</th><th>除息日</th><th class="r">每股现金分红（元）</th><th>说明</th></tr></thead><tbody>';
      r.divs.forEach(function (it, idx) {
        dh += '<tr><td>' + (idx + 1) + '</td><td>' + histIntToDate(it.ex) + '</td><td class="r">' + it.dps.toFixed(3) + '</td><td>除息日收盘价再投</td></tr>';
      });
      dh += '<tr class="hl"><td colspan="2"><b>合计</b></td><td class="r"><b>' + r.divSum.toFixed(3) + '</b></td><td>名义每股合计</td></tr></tbody></table>';
      $('hist-div-table').innerHTML = dh;
    } else {
      dsum.textContent = '查看期间现金分红明细（区间内 0 次）';
      $('hist-div-table').innerHTML = '<div class="hist-empty-state" style="padding:14px 8px;">区间内没有已实施的现金分红记录。</div>';
    }

    $('hist-assumptions').innerHTML = '<div class="callout" style="margin-top:0;line-height:1.85;">'
      + '<b>1) 数据来源：</b>' + esc(meta.source || '前复权日线') + '，数据区间 ' + esc(histIntToDate(meta.start || st.d)) + ' 至 ' + esc(histIntToDate(meta.asof || st.l)) + ' 收盘。<br>'
      + '<b>2) 买入与卖出：</b>起始日按当日收盘价一次性买入，结束日按当日收盘价卖出；非交易日自动取之后/之前最近的交易日；没有考虑 100 股/手的取整限制（按比例计算）。页面显示的起点价是前复权价，已按历年分红向下调整，低于当年实际股价是正常的，收益看区间比值。<br>'
      + '<b>3) 分红再投：</b>' + esc(meta.method || '前复权价格口径，等价于现金分红在除息日收盘价再投') + '；持有满 1 年通常免征红利税，因此本回测未扣红利税，也未扣佣金和印花税。<br>'
      + '<b>4) 年化口径：</b>复利年化 =（期末复权价 ÷ 期初复权价）<sup>365.25 ÷ 持有自然日</sup> − 1；单利年化 = 总收益率 ÷ 持有年数，仅作对照，不是标准年化。<br>'
      + '<b>5) 边界：</b>历史回测只说明过去，不代表未来收益，不构成投资建议；停牌、涨跌停无法成交、税费和券商规则以实际为准。</div>';

    var footHist = '历史回测数据：' + esc(meta.source || '前复权日线') + ' · 截止 ' + esc(histIntToDate(meta.asof || st.l)) + ' · 覆盖 ' + (meta.count || 0) + ' 只 A 股<br>'
      + '复利年化为标准口径；不自动交易、不预测股价、不构成投资建议。 <a href="index.html" style="text-decoration:underline;">返回首页</a>';
    HIST.footHist = footHist;
    if (HIST.mode === 'hist') $('foot').innerHTML = footHist;
  }

  function histReadInputs() {
    var s = $('h-start'), e = $('h-end'), c = $('h-capital');
    if (!s || !e || !c) return;
    HIST.start = s.value || '';
    HIST.end = e.value || '';
    var cv = String(c.value == null ? '' : c.value).trim();
    HIST.capital = Math.max(1, cv ? num(cv, 365) : 365);
  }
  function histScheduleRender() {
    clearTimeout(histRenderTimer);
    histRenderTimer = setTimeout(function () { histReadInputs(); histRenderAll(); }, 80);
  }
  function histApplyStockToInputs(code, opts) {
    var st = histStock(code);
    if (!st) return false;
    var first = histIntToDate(st.d), last = histIntToDate(st.l);
    var sEl = $('h-start'), eEl = $('h-end'), cEl = $('h-capital');
    if (!sEl || !eEl || !cEl) return false;
    sEl.min = first; sEl.max = last; eEl.min = first; eEl.max = last;
    var sVal = opts && opts.start ? opts.start : (sEl.value || '2020-01-02');
    if (histDateToInt(sVal) < Number(st.d) || histDateToInt(sVal) > Number(st.l)) {
      sVal = histDateToInt('2020-01-02') >= Number(st.d) ? '2020-01-02' : first;
    }
    var eVal = opts && opts.end ? opts.end : (eEl.value || last);
    if (!eVal || histDateToInt(eVal) > Number(st.l) || histDateToInt(eVal) < Number(st.d)) eVal = last;
    if (histDateToInt(eVal) < histDateToInt(sVal)) eVal = last;
    sEl.value = sVal; eEl.value = eVal;
    if (opts && opts.capital != null) cEl.value = opts.capital;
    else if (!cEl.value) cEl.value = 365;
    var inp = $('hist-stock-search');
    if (inp) inp.value = (st.n || (DIR_BY_CODE[code] ? DIR_BY_CODE[code].name : code)) + '（' + code + '）';
    HIST.sym = code;
    histReadInputs();
    return true;
  }
  function histPickStock(code) {
    code = norm(code);
    if (!code) return;
    if (HIST.data && !histStock(code)) {
      histShowEmpty('「' + code + '」暂无历史行情数据，请换一只股票。');
      return;
    }
    if (!HIST.loaded) {
      HIST.sym = code;
      histEnsureData(function () { histApplyStockToInputs(code); histRenderAll(); });
      return;
    }
    if (histApplyStockToInputs(code)) histRenderAll();
  }
  function histDoSearch(pickFirst) {
    var inp = $('hist-stock-search'), box = $('hist-sug');
    if (!inp || !box) return;
    var q = norm(inp.value);
    if (!q) { box.classList.remove('on'); box.innerHTML = ''; return; }
    var res = lookupStocks(q);
    if (res.corrected) {
      inp.value = res.corrected;
      q = res.corrected;
      try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (e) {}
      res = lookupStocks(q);
    }
    if (!res.rows.length) {
      box.innerHTML = '<div class="sug-empty">没找到「' + esc(q) + '」。请检查名称或直接输入 6 位代码（如 601818）。</div>';
      box.classList.add('on');
      return;
    }
    var html = '';
    for (var i = 0; i < res.rows.length; i++) {
      var r = res.rows[i];
      var ok = !!BY[r.code];
      html += '<div class="sug-row" data-hcode="' + esc(r.code) + '" role="option">'
        + '<div><b>' + esc(r.name) + '</b><span class="code">' + esc(r.code) + '</span></div>'
        + '<span class="st' + (ok ? '' : ' off') + '">' + (ok ? '✓ 可回测' : '未收录历史数据') + '</span></div>';
    }
    box.innerHTML = html;
    box.classList.add('on');
    if (pickFirst) {
      var first = res.rows.filter(function (x) { return !!BY[x.code]; })[0] || res.rows[0];
      if (first) histPickStock(first.code);
    }
  }
  function histApplyPreset(key) {
    var pr = HIST_PRESETS[key];
    if (!pr) return;
    histEnsureData(function () {
      var st = histStock(pr.sym);
      if (!st) return;
      var last = histIntToDate(st.l);
      var start = pr.start;
      if (histDateToInt(start) < Number(st.d)) start = histIntToDate(st.d);
      if (histDateToInt(start) > Number(st.l)) start = histIntToDate(st.d);
      histApplyStockToInputs(pr.sym, { start: start, end: last, capital: pr.capital });
      var box = $('hist-sug'); if (box) { box.classList.remove('on'); box.innerHTML = ''; }
      histRenderAll();
    });
  }
  function histInitDefault() {
    if (!HIST.loaded) return;
    var sym = norm(getParam('symbol'));
    if (!sym || !histStock(sym)) sym = '601818';
    var st = histStock(sym);
    if (!st) return;
    var last = histIntToDate(st.l);
    var sp = getParam('start'), ep = getParam('end'), cp = getParam('capital');
    var start = sp || '2020-01-02';
    if (histDateToInt(start) < Number(st.d)) start = histIntToDate(st.d);
    if (histDateToInt(start) > Number(st.l)) start = histIntToDate(st.d);
    var end = ep || last;
    if (histDateToInt(end) > Number(st.l)) end = last;
    if (histDateToInt(end) < histDateToInt(start)) end = last;
    var cv = String(cp == null ? '' : cp).trim();
    var capital = Math.max(1, cv ? num(cv, 365) : 365);
    histApplyStockToInputs(sym, { start: start, end: end, capital: capital });
    histRenderAll();
  }
  // ==================== 除权日尾盘买入 · 傻瓜持有回测 ====================
  function holdDateAdd(intD, years) {
    var y = Math.floor(intD / 10000), m = Math.floor(intD / 100) % 100, d = intD % 100;
    if (!y || !m || !d) return intD;
    var dt = new Date(Date.UTC(y + (years || 0), m - 1, d));
    return dt.getUTCFullYear() * 10000 + (dt.getUTCMonth() + 1) * 100 + dt.getUTCDate();
  }
  var klineVarSeq = 0;
  function holdKlineJsonp(url, varName) {
    return new Promise(function (resolve, reject) {
      var sc = document.createElement('script');
      var done = false;
      var timer = setTimeout(function () {
        if (done) return; done = true;
        try { sc.remove(); } catch (e) {}
        reject(new Error('请求超时'));
      }, 15000);
      sc.onload = function () {
        if (done) return; done = true;
        clearTimeout(timer);
        var val = window[varName];
        try { delete window[varName]; } catch (e) { try { window[varName] = undefined; } catch (e2) {} }
        try { sc.remove(); } catch (e3) {}
        resolve(val);
      };
      sc.onerror = function () {
        if (done) return; done = true;
        clearTimeout(timer);
        try { sc.remove(); } catch (e) {}
        reject(new Error('网络错误'));
      };
      sc.src = url;
      document.head.appendChild(sc);
    });
  }
  function holdKlineRequest(tc, rg, hostIdx) {
    var hosts = ['proxy.finance.qq.com/ifzqgtimg', 'ifzq.gtimg.cn'];
    var varName = '__hold_kline_' + (++klineVarSeq);
    var url = 'https://' + hosts[hostIdx] + '/appstock/app/fqkline/get?param=' + tc + ',day,' + rg[0] + ',' + rg[1] + ',640,bfq&_var=' + varName;
    return holdKlineJsonp(url, varName).then(function (val) {
      var root = val && val.data ? val.data[tc] : null;
      var arr = root ? (root.day || root.bfqday || root.qfqday || []) : [];
      if (!arr.length) {
        if (hostIdx === 0) return holdKlineRequest(tc, rg, 1);
        return [];
      }
      var out = [];
      for (var i = 0; i < arr.length; i++) {
        var x = arr[i];
        if (!x || x.length < 5) continue;
        var d = histDateToInt(String(x[0]));
        var o = parseFloat(x[1]), c = parseFloat(x[2]), h = parseFloat(x[3]), l = parseFloat(x[4]);
        if (d && o > 0 && c > 0 && h > 0 && l > 0) out.push({ d: d, o: o, h: h, l: l, c: c });
      }
      if (!out.length && hostIdx === 0) return holdKlineRequest(tc, rg, 1);
      return out;
    }, function () {
      if (hostIdx === 0) return holdKlineRequest(tc, rg, 1);
      return [];
    });
  }
  function holdKlineFetch(sym) {
    var tc = (String(sym).charAt(0) === '6' ? 'sh' : 'sz') + sym;
    var seq = ++KLINE.seq;
    KLINE.sym = sym; KLINE.rows = []; KLINE.loading = true; KLINE.err = ''; KLINE.view = null;
    var jobs = KLINE_RANGES.map(function (rg) {
      return holdKlineRequest(tc, rg, 0).catch(function () { return []; });
    });
    Promise.all(jobs).then(function (parts) {
      if (seq !== KLINE.seq || HOLD.sym !== sym) return;
      var map = {}, rows = [];
      parts.forEach(function (part) {
        (part || []).forEach(function (r) { map[r.d] = r; });
      });
      rows = Object.keys(map).map(function (k) { return map[k]; });
      rows.sort(function (a, b) { return a.d - b.d; });
      KLINE.loading = false;
      if (!rows.length) {
        KLINE.err = '没有拉到不复权日K数据，请检查网络后重试';
        if (HIST.mode === 'hold' && HOLD.sym === sym) holdKlineReady();
        return;
      }
      KLINE.cache[sym] = rows;
      var keys = Object.keys(KLINE.cache);
      if (keys.length > 4) {
        for (var ki = 0; ki < keys.length - 4; ki++) if (keys[ki] !== sym) delete KLINE.cache[keys[ki]];
      }
      KLINE.rows = rows;
      KLINE.err = '';
      if (HIST.mode === 'hold' && HOLD.sym === sym) holdKlineReady();
    }).catch(function (e) {
      if (seq !== KLINE.seq || HOLD.sym !== sym) return;
      KLINE.loading = false;
      KLINE.err = (e && e.message) ? e.message : 'K线加载失败';
      if (HIST.mode === 'hold' && HOLD.sym === sym) holdKlineReady();
    });
  }
  function holdEnsureKline(sym) {
    if (KLINE.cache[sym] && KLINE.cache[sym].length) {
      if (KLINE.sym !== sym || KLINE.err) {
        KLINE.sym = sym; KLINE.rows = KLINE.cache[sym]; KLINE.loading = false; KLINE.err = ''; KLINE.view = null;
      }
      return true;
    }
    if (KLINE.loading && KLINE.sym === sym) return false;
    if (KLINE.err && KLINE.sym === sym) return false;
    holdKlineFetch(sym);
    return false;
  }
  function holdKlineReady() {
    if (HIST.mode !== 'hold' || !HOLD.sym) return;
    if (HOLD.buyMode === 'price') holdRenderAll();
    else holdDrawKline();
  }
  function holdKlineAgg(rows, gran) {
    if (gran === 'day') return rows.map(function (r) { return { s: r.d, e: r.d, o: r.o, h: r.h, l: r.l, c: r.c }; });
    var out = [], cur = null, curKey = null;
    function keyOf(d) {
      var y = Math.floor(d / 10000), m = Math.floor(d / 100) % 100, dd = d % 100;
      if (gran === 'week') {
        var dt = new Date(Date.UTC(y, m - 1, dd));
        var wd = (dt.getUTCDay() + 6) % 7;
        dt.setUTCDate(dt.getUTCDate() - wd);
        return dt.getUTCFullYear() * 10000 + (dt.getUTCMonth() + 1) * 100 + dt.getUTCDate();
      }
      if (gran === 'quarter') return y * 10 + Math.floor((m - 1) / 3);
      return y * 100 + m;
    }
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i], key = keyOf(r.d);
      if (!cur || key !== curKey) {
        if (cur) out.push(cur);
        cur = { s: r.d, e: r.d, o: r.o, h: r.h, l: r.l, c: r.c }; curKey = key;
      } else {
        cur.e = r.d; cur.h = Math.max(cur.h, r.h); cur.l = Math.min(cur.l, r.l); cur.c = r.c;
      }
    }
    if (cur) out.push(cur);
    return out;
  }
  function holdSma(vals, period) {
    var out = [], sum = 0;
    for (var i = 0; i < vals.length; i++) {
      sum += vals[i];
      if (i >= period) sum -= vals[i - period];
      out.push(i >= period - 1 ? sum / period : null);
    }
    return out;
  }
  function holdFmtPx(v) {
    v = Number(v) || 0;
    if (Math.abs(v) >= 100) return v.toFixed(1);
    return v.toFixed(2);
  }
  function holdFmtCost(v) {
    v = Number(v) || 0;
    return (Math.round(v * 1000) / 1000).toFixed(3).replace(/0+$/, '').replace(/\.$/, '');
  }
  function holdDrawKlineLoading() {
    var box = $('hold-kline');
    if (box) box.innerHTML = '<div class="kline-fail">正在拉取真实不复权日K线…（首次约 1–2 秒）</div>';
    var note = $('hold-kline-note'); if (note) note.textContent = 'K 线数据来自腾讯行情不复权日线，按日期对齐买卖点与成本线。';
  }
  function holdDrawKline() {
    var box = $('hold-kline');
    if (!box || !HOLD.last || !HOLD.last.chosen) return;
    var sel = HOLD.last.chosen, st = HOLD.last.st;
    if (!holdEnsureKline(HOLD.sym)) {
      if (KLINE.err) {
        box.innerHTML = '<div class="kline-fail">K线拉取失败：' + esc(KLINE.err) + '。<br><button type="button" class="btn" id="hold-kline-retry" style="margin-top:8px;">重新加载K线</button></div>';
        var ne = $('hold-kline-note'); if (ne) ne.textContent = 'K线加载失败不影响收益计算；可点“重新加载K线”重试，或切到“资产走势”查看总资产曲线。';
      } else {
        holdDrawKlineLoading();
      }
      return;
    }
    var krows = KLINE.rows || [];
    if (!krows.length) return;
    var buyD = histDateToInt(sel.buyDate), sellD = histDateToInt(sel.sellDateStr);
    function lowerIdx(arr, d) {
      var a = 0, b = arr.length - 1, ans = arr.length;
      while (a <= b) { var m = (a + b) >> 1; if (arr[m].d >= d) { ans = m; b = m - 1; } else a = m + 1; }
      return ans;
    }
    function upperIdx(arr, d) {
      var a = 0, b = arr.length - 1, ans = -1;
      while (a <= b) { var m = (a + b) >> 1; if (arr[m].d <= d) { ans = m; a = m + 1; } else b = m - 1; }
      return ans;
    }
    var biRaw = lowerIdx(krows, buyD);
    if (biRaw >= krows.length) biRaw = krows.length - 1;
    var siRaw = upperIdx(krows, sellD);
    if (siRaw < 0) siRaw = 0;
    if (siRaw < biRaw) siRaw = biRaw;
    var startIdx = 0, endIdx = krows.length - 1;
    if (HOLD.krange === 'holding') {
      startIdx = Math.max(0, biRaw - 8);
      endIdx = Math.min(krows.length - 1, siRaw + 5);
    } else if (HOLD.krange === 'y1') {
      startIdx = lowerIdx(krows, holdDateAdd(sellD, -1));
      endIdx = siRaw;
    } else if (HOLD.krange === 'y3') {
      startIdx = lowerIdx(krows, holdDateAdd(sellD, -3));
      endIdx = siRaw;
    } else {
      startIdx = 0; endIdx = siRaw;
    }
    startIdx = Math.max(0, Math.min(startIdx, krows.length - 1));
    endIdx = Math.max(startIdx, Math.min(endIdx, krows.length - 1));
    var rawSlice = krows.slice(startIdx, endIdx + 1);
    var narrow = (typeof window !== 'undefined' && (window.innerWidth || 900) <= 640);
    var availW = box.clientWidth || (narrow ? Math.max(300, (window.innerWidth || 390) - 64) : 700);
    availW = Math.max(300, Math.min(920, Math.round(availW)));
    var maxBars = availW < 520 ? 90 : 160;
    var gran = HOLD.kgran || '';
    if (!gran) {
      if (rawSlice.length <= 90) gran = 'day';
      else if (rawSlice.length <= 520) gran = 'week';
      else if (rawSlice.length <= 2600) gran = 'month';
      else gran = 'quarter';
    }
    var bars = holdKlineAgg(rawSlice, gran);
    var autoNote = '';
    while (bars.length > maxBars && gran !== 'quarter') {
      gran = gran === 'day' ? 'week' : (gran === 'week' ? 'month' : 'quarter');
      bars = holdKlineAgg(rawSlice, gran);
      autoNote = '这个区间K线太密，已自动改用' + ({ day: '日K', week: '周K', month: '月K', quarter: '季K' }[gran]) + '显示';
    }
    if (!bars.length) { box.innerHTML = '<div class="kline-fail">当前区间没有K线数据。</div>'; return; }
    var buyBar = -1, sellBar = -1;
    for (var bi = 0; bi < bars.length; bi++) if (bars[bi].s <= buyD && bars[bi].e >= buyD) { buyBar = bi; break; }
    for (var si = 0; si < bars.length; si++) if (bars[si].s <= sellD && bars[si].e >= sellD) { sellBar = si; break; }
    var cost = Math.max(0, sel.buyPrice - sel.divSum);

    var W = availW, H = narrow ? 308 : 330;
    var pl = narrow ? 44 : 52, pr = 12, pt = 26, pb = 30;
    var plotW = W - pl - pr, plotH = H - pt - pb;
    var step = plotW / Math.max(1, bars.length);
    function X(i) { return pl + step * (i + 0.5); }
    var lo = Infinity, hi = -Infinity;
    bars.forEach(function (b) { if (b.l < lo) lo = b.l; if (b.h > hi) hi = b.h; });
    if (buyBar >= 0) { lo = Math.min(lo, sel.buyPrice); hi = Math.max(hi, sel.buyPrice); }
    if (sellBar >= 0) { lo = Math.min(lo, sel.sellPrice); hi = Math.max(hi, sel.sellPrice); }
    lo = Math.min(lo, cost); hi = Math.max(hi, cost);
    if (!(hi > lo)) { hi = lo * 1.05 + 0.01; lo = Math.max(0, lo * 0.95); }
    var padY = (hi - lo) * 0.09; lo = Math.max(0, lo - padY); hi += padY;
    function Y(v) { return pt + plotH * (1 - (v - lo) / (hi - lo)); }
    var ma5 = holdSma(bars.map(function (b) { return b.c; }), 5);
    var ma20 = holdSma(bars.map(function (b) { return b.c; }), 20);
    var fs = narrow ? 10.5 : 11;
    var svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="不复权日K线图">';
    // 网格与价格刻度
    for (var g = 0; g <= 4; g++) {
      var gy = lo + (hi - lo) * g / 4;
      var yy = Y(gy);
      svg += '<line x1="' + pl + '" y1="' + yy.toFixed(1) + '" x2="' + (W - pr) + '" y2="' + yy.toFixed(1) + '" stroke="#e2e8f0" stroke-width="1"/>';
      svg += '<text x="' + (pl - 5) + '" y="' + (yy + 3.5).toFixed(1) + '" text-anchor="end" font-size="' + fs + '" fill="#64748b">' + holdFmtPx(gy) + '</text>';
    }
    // 持有区间背景
    if (buyBar >= 0 && sellBar >= 0 && sellBar >= buyBar) {
      var x1 = Math.max(pl, X(buyBar) - step / 2), x2 = Math.min(W - pr, X(sellBar) + step / 2);
      svg += '<rect x="' + x1.toFixed(1) + '" y="' + pt + '" width="' + Math.max(1, x2 - x1).toFixed(1) + '" height="' + plotH + '" fill="#bfdbfe" opacity="0.32"/>';
    }
    // K线蜡烛
    var cw = Math.max(1.2, Math.min(narrow ? 7 : 9, step * 0.64));
    for (var i = 0; i < bars.length; i++) {
      var b = bars[i], up = b.c >= b.o;
      var col = up ? '#dc2626' : '#15803d';
      var cx = X(i);
      var yh = Y(b.h), yl = Y(b.l), yo = Y(b.o), yc = Y(b.c);
      var bodyTop = Math.min(yo, yc), bodyH = Math.max(1.2, Math.abs(yc - yo));
      svg += '<line x1="' + cx.toFixed(1) + '" y1="' + yh.toFixed(1) + '" x2="' + cx.toFixed(1) + '" y2="' + yl.toFixed(1) + '" stroke="' + col + '" stroke-width="' + Math.max(1, Math.min(2, cw * 0.22)).toFixed(2) + '"/>';
      if (up) {
        svg += '<rect x="' + (cx - cw / 2).toFixed(2) + '" y="' + bodyTop.toFixed(1) + '" width="' + cw.toFixed(2) + '" height="' + bodyH.toFixed(1) + '" fill="#fff" stroke="' + col + '" stroke-width="1.1"/>';
      } else {
        svg += '<rect x="' + (cx - cw / 2).toFixed(2) + '" y="' + bodyTop.toFixed(1) + '" width="' + cw.toFixed(2) + '" height="' + bodyH.toFixed(1) + '" fill="' + col + '" stroke="' + col + '" stroke-width="1"/>';
      }
    }
    // 均线
    function maPath(arr, color) {
      var dstr = '', started = false;
      for (var j = 0; j < arr.length; j++) {
        if (arr[j] == null) continue;
        dstr += (started ? ' L' : 'M') + X(j).toFixed(1) + ',' + Y(arr[j]).toFixed(1);
        started = true;
      }
      return dstr ? '<path d="' + dstr + '" fill="none" stroke="' + color + '" stroke-width="1.35" stroke-linejoin="round"/>' : '';
    }
    svg += maPath(ma5, '#f59e0b');
    svg += maPath(ma20, '#2563eb');
    // 成本线
    var cy = Y(cost).toFixed(1);
    svg += '<line x1="' + pl + '" y1="' + cy + '" x2="' + (W - pr) + '" y2="' + cy + '" stroke="#b45309" stroke-width="1.4" stroke-dasharray="5 4"/>';
    var cLab = '成本 ' + holdFmtCost(cost);
    svg += '<rect x="' + (W - pr - (narrow ? 75 : 88)) + '" y="' + (Math.max(pt + 1, Y(cost) - 16)).toFixed(1) + '" width="' + (narrow ? 73 : 86) + '" height="16" rx="4" fill="#fffbeb" opacity="0.94"/>';
    svg += '<text x="' + (W - pr - 4) + '" y="' + (Math.max(pt + 1, Y(cost) - 16) + 12).toFixed(1) + '" text-anchor="end" font-size="' + fs + '" font-weight="800" fill="#92400e">' + esc(cLab) + '</text>';
    // 买卖点标记
    function marker(idx, price, isBuy) {
      if (idx < 0) return '';
      var bb = bars[idx], cx = X(idx), out = '';
      var lab = (isBuy ? '买 ' : '卖 ') + holdFmtPx(price);
      var bw = lab.length * (narrow ? 7.1 : 7.6) + 12, bh = 18;
      var bx = Math.max(pl + 2, Math.min(W - pr - bw - 2, cx - bw / 2));
      var by;
      if (isBuy) {
        by = Math.max(pt + 2, Math.min(H - pb - bh - 2, Y(bb.l) + 13));
        out += '<line x1="' + cx.toFixed(1) + '" y1="' + Y(bb.l).toFixed(1) + '" x2="' + cx.toFixed(1) + '" y2="' + by.toFixed(1) + '" stroke="#2563eb" stroke-width="1.2" stroke-dasharray="2 2"/>';
      } else {
        by = Math.max(pt + 2, Math.min(H - pb - bh - 2, Y(bb.h) - bh - 13));
        out += '<line x1="' + cx.toFixed(1) + '" y1="' + Y(bb.h).toFixed(1) + '" x2="' + cx.toFixed(1) + '" y2="' + (by + bh).toFixed(1) + '" stroke="#dc2626" stroke-width="1.2" stroke-dasharray="2 2"/>';
      }
      out += '<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh + '" rx="5" fill="' + (isBuy ? '#2563eb' : '#dc2626') + '"/>';
      out += '<text x="' + (bx + bw / 2).toFixed(1) + '" y="' + (by + 12.6).toFixed(1) + '" text-anchor="middle" font-size="' + (narrow ? 10 : 10.5) + '" font-weight="800" fill="#fff">' + esc(lab) + '</text>';
      return out;
    }
    svg += marker(buyBar, sel.buyPrice, true) + marker(sellBar, sel.sellPrice, false);
    // 十字线
    svg += '<line id="hold-kline-cross" x1="0" y1="' + pt + '" x2="0" y2="' + (H - pb) + '" stroke="#334155" stroke-width="1" stroke-dasharray="3 3" opacity="0"/>';
    // X轴日期
    var tickCount = Math.min(narrow ? 4 : 5, bars.length);
    var spanDays = histDays(bars[0].s, bars[bars.length - 1].e);
    for (var t = 0; t < tickCount; t++) {
      var ti = tickCount === 1 ? 0 : Math.round(t * (bars.length - 1) / (tickCount - 1));
      var td = histIntToDate(bars[ti].e);
      var tlab = (gran === 'month' || gran === 'quarter' || spanDays > 500) ? td.slice(0, 7) : td.slice(2);
      var anchor = t === 0 ? 'start' : (t === tickCount - 1 ? 'end' : 'middle');
      var tx = Math.max(pl, Math.min(W - pr, X(ti)));
      svg += '<text x="' + tx.toFixed(1) + '" y="' + (H - 9) + '" text-anchor="' + anchor + '" font-size="' + fs + '" fill="#64748b">' + esc(tlab) + '</text>';
    }
    svg += '</svg>';
    KLINE.view = { W: W, H: H, pl: pl, pr: pr, pt: pt, pb: pb, step: step, bars: bars, gran: gran, cost: cost };
    box.innerHTML = svg;

    var granName = { day: '日K', week: '周K', month: '月K', quarter: '季K' }[gran];
    var rangeName = { holding: '持有区间（含前后少量K线）', y1: '近1年', y3: '近3年', all: '全部历史' }[HOLD.krange] || HOLD.krange;
    var note = $('hold-kline-note');
    if (note) note.textContent = '数据：腾讯行情不复权日K（' + histIntToDate(krows[0].d) + ' 至 ' + histIntToDate(krows[krows.length - 1].d) + '）；当前显示 ' + rangeName + ' · ' + granName + '，共 ' + bars.length + ' 根K线。'
      + (autoNote ? ' ' + autoNote + '。' : '')
      + ' 成本线 = 买入价 ' + f2(sel.buyPrice) + ' − 期间每股分红 ' + sel.divSum.toFixed(3) + ' = ' + holdFmtCost(cost) + ' 元；持有区间内收盘价/最低价触及成本线即视为回本参考，未计佣金和税费。';
    // 控制按钮高亮
    Array.prototype.forEach.call(document.querySelectorAll('#hold-kline-range [data-krange]'), function (b) {
      b.classList.toggle('on', b.getAttribute('data-krange') === HOLD.krange);
    });
    Array.prototype.forEach.call(document.querySelectorAll('#hold-kline-gran [data-kgran]'), function (b) {
      b.classList.toggle('on', b.getAttribute('data-kgran') === gran);
    });
    var tip = $('hold-kline-tip');
    if (tip) tip.innerHTML = '<b>' + esc(sel.buyDate) + '</b> 买入 <b>' + f2(sel.buyPrice) + ' 元</b> · <b>' + esc(sel.sellDateStr) + '</b> 卖出 <b>' + f2(sel.sellPrice) + ' 元</b> · 分红后成本 <b>' + holdFmtCost(cost) + ' 元</b>。点或滑动K线看当天几月几号、开高低收。';
  }
  function holdKlineTipAt(clientX) {
    var v = KLINE.view;
    if (!v || !v.bars || !v.bars.length) return;
    var svg = document.querySelector('#hold-kline svg');
    if (!svg) return;
    var rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    var vx = (clientX - rect.left) / rect.width * v.W;
    var idx = Math.round((vx - v.pl) / v.step - 0.5);
    idx = Math.max(0, Math.min(v.bars.length - 1, idx));
    var bar = v.bars[idx];
    var prev = idx > 0 ? v.bars[idx - 1].c : bar.o;
    var chg = prev > 0 ? (bar.c / prev - 1) * 100 : 0;
    var granName = { day: '日K', week: '周K', month: '月K', quarter: '季K' }[v.gran];
    var dateTxt = bar.s === bar.e ? histIntToDate(bar.e) : (histIntToDate(bar.s) + ' ~ ' + histIntToDate(bar.e) + '（' + granName + '）');
    var tip = $('hold-kline-tip');
    if (tip) {
      tip.innerHTML = '<b>' + esc(dateTxt) + '</b> · 开 ' + holdFmtPx(bar.o) + ' · 高 ' + holdFmtPx(bar.h) + ' · 低 ' + holdFmtPx(bar.l) + ' · 收 <b>' + holdFmtPx(bar.c) + '</b>'
        + ' · 涨跌 <b style="color:' + (chg >= 0 ? '#dc2626' : '#15803d') + '">' + pct(chg, 2, true) + '</b>'
        + (bar.l <= v.cost + 1e-9 ? ' · 盘中最低曾到分红后成本线，回本参考' : '');
    }
    var cross = $('hold-kline-cross');
    if (cross) {
      var x = (v.pl + v.step * (idx + 0.5)).toFixed(1);
      cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('opacity', '1');
    }
  }
  function holdSyncChartTab() {
    Array.prototype.forEach.call(document.querySelectorAll('#hold-chart-tabs [data-ktab]'), function (b) {
      b.classList.toggle('on', b.getAttribute('data-ktab') === HOLD.ktab);
    });
    var kp = $('hold-kline-panel'), ap = $('hold-asset-panel');
    if (kp) kp.classList.toggle('hidden', HOLD.ktab !== 'kline');
    if (ap) ap.classList.toggle('hidden', HOLD.ktab !== 'asset');
    if (HOLD.ktab === 'kline' && HOLD.last) holdDrawKline();
  }
  function holdApplyModeUI() {
    var priceMode = HOLD.buyMode === 'price';
    var fm = $('hold-buy-mode');
    if (fm && fm.value !== HOLD.buyMode) fm.value = HOLD.buyMode;
    var fex = $('hold-f-ex'), fbp = $('hold-f-buyprice'), fbs = $('hold-f-buystart'), hint = $('hold-price-hint');
    if (fex) fex.classList.toggle('hidden', priceMode);
    if (fbp) fbp.classList.toggle('hidden', !priceMode);
    if (fbs) fbs.classList.toggle('hidden', !priceMode);
    if (hint) hint.classList.toggle('hidden', !priceMode);
    var sub = $('hold-cond-sub');
    if (sub) sub.textContent = priceMode ? '按你填的价格从历史日K里找首次触价买入，中间不交易；现金分红不再投' : '按除权日收盘价买入（不复权真实价），中间不交易；现金分红不再投';
  }
  function holdReadInputs() {
    var exEl = $('hold-ex'), sEl = $('hold-sell'), tEl = $('hold-target'), cEl = $('hold-capital');
    var bmEl = $('hold-buy-mode'), bpEl = $('hold-buy-price'), bsEl = $('hold-buy-start');
    if (bmEl) HOLD.buyMode = bmEl.value === 'price' ? 'price' : 'ex';
    if (bpEl) HOLD.buyPrice = String(bpEl.value == null ? '' : bpEl.value).trim();
    if (bsEl) HOLD.buyStart = bsEl.value || '';
    if (exEl && exEl.options && exEl.options.length) HOLD.ex = exEl.value || '';
    if (sEl) HOLD.sell = sEl.value || '';
    if (tEl) HOLD.target = String(tEl.value == null ? '' : tEl.value).trim();
    if (cEl) {
      var cv = String(cEl.value == null ? '' : cEl.value).trim();
      HOLD.capital = Math.max(1, cv ? num(cv, 365) : 365);
    }
  }
  function holdScheduleRender() {
    clearTimeout(holdRenderTimer);
    holdRenderTimer = setTimeout(function () { holdReadInputs(); holdRenderAll(); }, 80);
  }
  function holdFindBackRaw(st, idx) {
    var rl = Number(st.rl != null ? st.rl : histLastIdxSt(st));
    var i0 = Math.min(rl, idx), rf = Number(st.rf != null ? st.rf : 0);
    for (var i = i0; i >= rf; i--) if (histRawPrice(st, i) > 0) return i;
    return -1;
  }
  function holdExList(st) {
    var out = [], rf = Number(st.rf != null ? st.rf : 0), rl = Number(st.rl != null ? st.rl : histLastIdxSt(st));
    (st.divs || []).forEach(function (it) {
      if (!it || it.length < 2) return;
      var ex = Number(it[0]), dps = Number(it[1]);
      if (!(dps > 0)) return;
      var idx = HIST.dateIdx[ex];
      if (idx == null || idx < rf || idx > rl) return;
      var px = histRawPrice(st, idx);
      if (!(px > 0)) return;
      out.push({ ex: ex, dps: dps, idx: idx, price: px });
    });
    out.sort(function (a, b) { return a.ex - b.ex; });
    return out;
  }
  function holdDivsBetween(st, buyExInt, sellInt) {
    var out = [], sum = 0;
    (st.divs || []).forEach(function (it) {
      if (!it || it.length < 2) return;
      var ex = Number(it[0]), dps = Number(it[1]);
      if (ex > buyExInt && ex <= sellInt && dps > 0) { out.push({ ex: ex, dps: dps }); sum += dps; }
    });
    out.sort(function (a, b) { return a.ex - b.ex; });
    return { items: out, sum: sum };
  }
  function holdComputeOne(st, exItem, sellMaxIdx, target, capitalWan) {
    var dates = HIST.data.dates;
    var buyIdx = exItem.idx, buyEx = exItem.ex, buyPrice = exItem.price;
    if (sellMaxIdx < buyIdx) return null;
    var sellIdx = -1, targetHit = false;
    if (target > 0) {
      for (var i = buyIdx + 1; i <= sellMaxIdx; i++) {
        var px = histRawPrice(st, i);
        if (px > 0 && px >= target - 1e-9) { sellIdx = i; targetHit = true; break; }
      }
    }
    if (sellIdx < 0) sellIdx = holdFindBackRaw(st, sellMaxIdx);
    if (sellIdx < buyIdx) return null;
    var sellPrice = histRawPrice(st, sellIdx);
    if (!(sellPrice > 0)) return null;
    var sellDate = dates[sellIdx];
    var days = histDays(buyEx, sellDate);
    var dv = holdDivsBetween(st, buyEx, sellDate);
    var divSum = dv.sum;
    var taxRate = days <= 30 ? 0.20 : (days <= 365 ? 0.10 : 0);
    var taxPerShare = divSum * taxRate;
    var totalPct = (sellPrice - buyPrice + divSum) / buyPrice * 100;
    var afterTaxPct = (sellPrice - buyPrice + divSum - taxPerShare) / buyPrice * 100;
    var cagr = days > 0 ? (Math.pow(Math.max(0.000001, 1 + totalPct / 100), 365.25 / days) - 1) * 100 : 0;
    var cap = capitalWan * 10000;
    var shares = Math.floor(cap / buyPrice / 100) * 100;
    var wholeLots = true;
    if (shares <= 0) { shares = cap / buyPrice; wholeLots = false; }
    var cashLeft = Math.max(0, cap - shares * buyPrice);
    var divCash = shares * divSum;
    var endValue = shares * sellPrice + cashLeft + divCash;
    var profit = endValue - cap;

    // 月末采样总资产走势（股票市值 + 已收现金分红 + 剩余现金）
    var points = [{ d: buyEx, vWan: capitalWan }];
    var lastI = -1, lastYm = 0;
    function pointAt(idx) {
      var v = shares * histRawPrice(st, idx) + cashLeft + shares * holdDivsBetween(st, buyEx, dates[idx]).sum;
      return { d: dates[idx], vWan: v / 10000 };
    }
    if (sellIdx > buyIdx) {
      for (var j = buyIdx + 1; j <= sellIdx; j++) {
        var pj = histRawPrice(st, j);
        if (!(pj > 0)) continue;
        var ym = Math.floor(dates[j] / 100);
        if (lastI >= 0 && ym !== lastYm) points.push(pointAt(lastI));
        lastYm = ym; lastI = j;
      }
      if (lastI >= 0 && dates[lastI] !== sellDate) points.push(pointAt(lastI));
      if (points[points.length - 1].d !== sellDate) points.push({ d: sellDate, vWan: endValue / 10000 });
    }
    return {
      ex: buyEx, buyDate: histIntToDate(buyEx), buyIdx: buyIdx, buyPrice: buyPrice, dpsAtEx: exItem.dps || 0,
      buyMode: exItem.priceMode ? 'price' : 'ex', buyTarget: exItem.targetBuy || 0, buyHow: exItem.how || '除权日尾盘按收盘价买入',
      sellDate: sellDate, sellDateStr: histIntToDate(sellDate), sellIdx: sellIdx, sellPrice: sellPrice,
      targetHit: targetHit, target: target, days: days, years: days / 365.25,
      divs: dv.items, divSum: divSum, costAfterDiv: Math.max(0, buyPrice - divSum), taxRate: taxRate, taxPerShare: taxPerShare,
      totalPct: totalPct, afterTaxPct: afterTaxPct, cagr: cagr,
      capitalWan: capitalWan, shares: shares, wholeLots: wholeLots, cashLeft: cashLeft,
      divCash: divCash, endValue: endValue, profit: profit, points: points
    };
  }
  function holdCompute(sym, exStr, sellStr, targetStr, capitalWan, opts) {
    if (!HIST.loaded) return { error: '历史行情尚未加载' };
    var st = histStock(sym);
    if (!st) return { error: '这只股票暂无历史行情数据' };
    if (!st.raw || !HIST.rawDv) return { error: '这只股票暂无不复权行情，无法做除权日买入回测。' };
    var rlast = Number(st.rlast || st.l);
    var rlastDate = histIntToDate(rlast);
    var sellReq = histDateToInt(sellStr) || rlast;
    var actualSellReq = sellReq;
    var notes = [];
    if (sellReq > rlast) { sellReq = rlast; notes.push('最晚卖出日超过可用行情，已截到 ' + rlastDate); }
    var sellMaxIdx = holdFindBackRaw(st, Math.min(histUpperIdx(sellReq), rlast));
    if (sellMaxIdx < 0) return { error: '所选卖出日期内没有可用的不复权收盘价。' };
    var sellMaxDate = HIST.data.dates[sellMaxIdx];
    var target = Number(targetStr);
    if (!isFinite(target) || target <= 0) target = 0;
    var latestPrice = histRawPrice(st, Number(st.rl != null ? st.rl : histLastIdxSt(st)));
    var buyMode = opts && opts.mode === 'price' ? 'price' : 'ex';

    if (buyMode === 'price') {
      var krows = (opts && opts.rows) ? opts.rows : (KLINE.cache[sym] || (KLINE.sym === sym ? KLINE.rows : []));
      if (!krows || !krows.length) return { loading: true, error: '正在加载不复权日K线，马上自动计算…' };
      var bp = Number(opts && opts.buyPrice);
      if (!isFinite(bp) || !(bp > 0)) return { error: '请输入你想买入的价格（元），例如 3.05' };
      var kfirst = krows[0].d, klast = krows[krows.length - 1].d;
      var startInt = histDateToInt(opts && opts.buyStart);
      if (!startInt) startInt = holdDefaultBuyStart(sellMaxDate);
      if (startInt < kfirst) startInt = kfirst;
      if (startInt > sellMaxDate) return { error: '「从哪天开始等这个价」晚于最晚卖出日期，请把开始日期调早或卖出日期调晚。' };
      var hit = null;
      for (var ki = 0; ki < krows.length; ki++) {
        var kr = krows[ki];
        if (kr.d < startInt) continue;
        if (kr.d > sellMaxDate) break;
        if (kr.o <= bp + 1e-9) {
          hit = { d: kr.d, price: kr.o, how: '当天开盘价 ' + f2(kr.o) + ' 元 ≤ 想买价，按更便宜的开盘价成交' };
          break;
        }
        if (kr.l <= bp + 1e-9) {
          hit = { d: kr.d, price: bp, how: '当天最低 ' + f2(kr.l) + ' 元触及想买价，按 ' + f2(bp) + ' 元成交' };
          break;
        }
      }
      if (!hit) {
        return { error: '在 ' + histIntToDate(startInt) + ' 至 ' + histIntToDate(sellMaxDate) + ' 之间没有触及 ' + f2(bp) + ' 元；可以把买入价调高、开始日期调早，或把卖出日期调晚。' };
      }
      var bidx = HIST.dateIdx[hit.d];
      if (bidx == null) {
        for (var dj = 0; dj < HIST.data.dates.length; dj++) if (HIST.data.dates[dj] === hit.d) { bidx = dj; break; }
      }
      if (bidx == null) return { error: '买点日期 ' + histIntToDate(hit.d) + ' 没有对齐到日线日期，请换一个开始日期或重试。' };
      var chosenP = { ex: hit.d, idx: bidx, price: hit.price, dps: 0, priceMode: true, targetBuy: bp, how: hit.how };
      var selP = holdComputeOne(st, chosenP, sellMaxIdx, target, capitalWan);
      if (!selP) return { error: '按这个价格买入后，在所选卖出日期内没有可用的交易数据。' };
      if (target > 0 && !selP.targetHit) {
        notes.push('目标价 ' + target.toFixed(2) + ' 元在 ' + histIntToDate(sellMaxDate) + ' 前没有收盘达到，已按最晚卖出日收盘价计算。');
      }
      return {
        st: st, sym: sym, name: st.n || sym, rows: [selP], bestTotal: null, bestCagr: null,
        availExDates: [hit.d], chosen: selP, sellMaxDate: sellMaxDate, target: target,
        sellReq: actualSellReq, notes: notes, latestPrice: latestPrice, buyMode: 'price',
        buyTarget: bp, buyStart: histIntToDate(startInt)
      };
    }

    var exAll = holdExList(st);
    if (!exAll.length) return { error: '这只股票在可用数据区间内没有可用的除权日记录；可以切到“按我指定的价格买入”来测算任意买点。' };
    if (sellReq < exAll[0].ex) return { error: '最晚卖出日期早于最早可用除权日（' + histIntToDate(exAll[0].ex) + '），请调晚卖出日期，或改用“按指定价格买入”。' };
    var availEx = exAll.filter(function (x) { return x.ex <= Number(sellMaxDate); });
    if (!availEx.length) return { error: '最晚卖出日期之前没有可用的除权日买点，请把卖出日期调晚，或改用“按指定价格买入”。' };
    var exIntReq = histDateToInt(exStr);
    var chosen = null;
    for (var i = availEx.length - 1; i >= 0; i--) if (availEx[i].ex === exIntReq) { chosen = availEx[i]; break; }
    if (!chosen) {
      chosen = availEx[availEx.length - 1];
      if (exIntReq) notes.push('所选除权日不在可买列表，已改用最近可用除权日 ' + histIntToDate(chosen.ex));
    }
    var sel = holdComputeOne(st, chosen, sellMaxIdx, target, capitalWan);
    if (!sel) return { error: '选定区间内没有可用的交易数据。' };
    if (target > 0 && !sel.targetHit) notes.push('目标价 ' + target.toFixed(2) + ' 元在 ' + histIntToDate(sellMaxDate) + ' 前没有收盘达到，已按最晚卖出日收盘价计算。');
    var rows = [];
    for (var j = 0; j < availEx.length; j++) {
      var row = holdComputeOne(st, availEx[j], sellMaxIdx, target, capitalWan);
      if (row) rows.push(row);
    }
    rows.sort(function (a, b) { return b.ex - a.ex; });
    var bestTotal = null, bestCagr = null;
    rows.forEach(function (r) {
      if (r.days <= 0) return;
      if (!bestTotal || r.totalPct > bestTotal.totalPct) bestTotal = r;
      if (r.days >= 30 && (!bestCagr || r.cagr > bestCagr.cagr)) bestCagr = r;
    });
    var availDates = rows.map(function (r) { return r.ex; });
    return {
      st: st, sym: sym, name: st.n || sym, rows: rows, bestTotal: bestTotal, bestCagr: bestCagr,
      availExDates: availDates, chosen: sel, sellMaxDate: sellMaxDate, target: target,
      sellReq: actualSellReq, notes: notes, latestPrice: latestPrice, buyMode: 'ex'
    };
  }
  function holdDefaultBuyStart(sellD) {
    var y = Math.floor(Number(sellD) / 10000) - 1;
    if (!(y > 1900)) return 0;
    return y * 10000 + 101;
  }
  function holdShowFormError(st, rfirst, rlast, msg) {
    var sym = HOLD.sym;
    HOLD.last = null;
    HOLD.ktab = 'kline';
    $('hold-empty').classList.add('hidden');
    $('hold-result').classList.remove('hidden');
    $('hold-name').innerHTML = esc(st.n || sym) + '<span class="code">' + esc(sym) + '</span>';
    $('hold-tags').innerHTML = '<span class="tag blue">A 股</span><span class="tag">不复权真实价</span>' + (HOLD.buyMode === 'price' ? '<span class="tag blue">按价格买入</span>' : '<span class="tag">除权日尾盘买</span>');
    $('hold-range-note').innerHTML = '可用不复权行情：' + esc(histIntToDate(rfirst)) + ' 至 ' + esc(histIntToDate(rlast)) + ' · 可在上面修改买入方式、价格或日期';
    $('hold-last-price').innerHTML = f2(histRawPrice(st, Number(st.rl != null ? st.rl : histLastIdxSt(st)))) + '<small>元</small>';
    $('hold-last-date').textContent = '最新收盘 · ' + histIntToDate(rlast) + '（数据截止）';
    $('hold-band').className = 'action-band wait';
    $('hold-band').innerHTML = esc(msg);
    $('hold-cost-strip').innerHTML = '';
    $('hold-kpis').innerHTML = '';
    $('hold-summary').innerHTML = '';
    $('hold-warn').classList.add('hidden'); $('hold-warn').innerHTML = '';
    $('hold-ex-card').classList.add('hidden');
    $('hold-chart-card').classList.remove('hidden');
    $('hold-kline-panel').classList.remove('hidden');
    $('hold-asset-panel').classList.add('hidden');
    $('hold-kline').innerHTML = '<div class="kline-fail">' + esc(msg) + '</div>';
    var kn = $('hold-kline-note'); if (kn) kn.textContent = '';
    var kt = $('hold-kline-tip'); if (kt) kt.textContent = '调整条件后会自动重新计算并画K线。';
    $('hold-chart').innerHTML = '';
    $('hold-chart-tip').textContent = '';
    $('hold-div-summary').textContent = '查看期间现金分红明细';
    $('hold-div-table').innerHTML = '';
    holdSyncChartTab();
  }
  function holdRenderAll() {
    if (!HIST.loaded || !HOLD.sym) return;
    var st = histStock(HOLD.sym);
    if (!st) { histShowEmpty('这只股票暂无历史行情数据，请换一只股票。'); return; }
    if (!st.raw || !HIST.rawDv) { histShowEmpty('这只股票暂无不复权行情，无法做除权日买入回测。'); return; }
    holdReadInputs();
    holdApplyModeUI();
    if (HOLD.forceEx) {
      HOLD.ex = HOLD.forceEx === '__auto__' ? '' : HOLD.forceEx;
      HOLD.forceEx = '';
    }
    var rlast = Number(st.rlast || st.l);
    var rfirst = Number(st.rfirst || st.d);
    var sEl = $('hold-sell');
    if (sEl) { sEl.min = histIntToDate(rfirst); sEl.max = histIntToDate(rlast); }
    var sellReq = histDateToInt(HOLD.sell) || rlast;
    if (sellReq < rfirst) sellReq = rfirst;
    if (sellReq > rlast) sellReq = rlast;
    HOLD.sell = histIntToDate(sellReq);
    if (sEl) sEl.value = HOLD.sell;

    var res, sel;
    if (HOLD.buyMode === 'price') {
      var bsEl = $('hold-buy-start');
      if (bsEl) { bsEl.min = histIntToDate(rfirst); bsEl.max = histIntToDate(rlast); }
      var bsVal = bsEl ? histDateToInt(bsEl.value) : histDateToInt(HOLD.buyStart);
      if (!bsVal) bsVal = holdDefaultBuyStart(sellReq);
      if (bsVal < rfirst) bsVal = rfirst;
      if (bsVal > rlast) bsVal = rlast;
      HOLD.buyStart = histIntToDate(bsVal);
      if (bsEl && bsEl.value !== HOLD.buyStart) bsEl.value = HOLD.buyStart;
      if (!holdEnsureKline(HOLD.sym)) {
        if (KLINE.err) holdShowFormError(st, rfirst, rlast, '不复权日K线拉取失败：' + KLINE.err + '。请检查网络；也可以先切回“按除权日收盘价买入”。');
        else holdShowFormError(st, rfirst, rlast, '正在拉取 ' + (st.n || HOLD.sym) + ' 的不复权日K线（首次约 1–2 秒），马上自动计算…');
        return;
      }
      res = holdCompute(HOLD.sym, HOLD.ex, HOLD.sell, HOLD.target, HOLD.capital, {
        mode: 'price', buyPrice: HOLD.buyPrice, buyStart: HOLD.buyStart, rows: KLINE.cache[HOLD.sym] || KLINE.rows
      });
      if (res.loading) { holdShowFormError(st, rfirst, rlast, res.error); return; }
      if (res.error) { holdShowFormError(st, rfirst, rlast, res.error); return; }
    } else {
      var exAll = holdExList(st);
      var avail = exAll.filter(function (x) { return x.ex <= sellReq; });
      if (!avail.length) {
        holdShowFormError(st, rfirst, rlast, '最晚卖出日期之前没有可用的除权日买点，请把卖出日期调晚，或改用“按我指定的价格买入”。');
        return;
      }
      var exReq = histDateToInt(HOLD.ex);
      var hasReq = avail.some(function (x) { return x.ex === exReq; });
      if (!hasReq) HOLD.ex = histIntToDate(avail[avail.length - 1].ex);
      var selEl = $('hold-ex');
      if (selEl) {
        var ohtml = '';
        for (var oi = avail.length - 1; oi >= 0; oi--) {
          var oa = avail[oi];
          ohtml += '<option value="' + histIntToDate(oa.ex) + '">' + histIntToDate(oa.ex) + '（每股分红 ' + oa.dps.toFixed(3) + ' 元）</option>';
        }
        selEl.innerHTML = ohtml;
        selEl.value = HOLD.ex;
      }
      res = holdCompute(HOLD.sym, HOLD.ex, HOLD.sell, HOLD.target, HOLD.capital, { mode: 'ex' });
      if (res.error) { holdShowFormError(st, rfirst, rlast, res.error); return; }
      holdEnsureKline(HOLD.sym);
    }
    HOLD.last = res;
    sel = res.chosen;
    var priceMode = res.buyMode === 'price';
    $('hold-empty').classList.add('hidden');
    $('hold-result').classList.remove('hidden');
    $('hold-name').innerHTML = esc(res.name) + '<span class="code">' + esc(res.sym) + '</span>';
    $('hold-tags').innerHTML = '<span class="tag blue">A 股</span><span class="tag">不复权真实价</span>'
      + (priceMode ? '<span class="tag blue">按指定价买入</span>' : '<span class="tag">除权日尾盘买</span>')
      + '<span class="tag">分红收现金不再投</span>';
    $('hold-range-note').innerHTML = '可用不复权行情：' + esc(histIntToDate(rfirst)) + ' 至 ' + esc(histIntToDate(rlast))
      + (priceMode ? ' · 想买价 ' + f2(res.buyTarget) + ' 元 · 买点从 ' + esc(res.buyStart) + ' 起找' : ' · 共 ' + holdExList(st).length + ' 个除权日')
      + ' · 当前显示 ' + esc(sel.buyDate) + ' 买入';
    $('hold-last-price').innerHTML = f2(res.latestPrice) + '<small>元</small>';
    $('hold-last-date').textContent = '最新收盘 · ' + histIntToDate(rlast) + '（数据截止）';

    if (priceMode) {
      $('hold-band').className = 'action-band ' + (sel.totalPct >= 0 ? 'go' : 'wait');
      $('hold-band').innerHTML = '按你想买的 <b>' + f2(sel.buyTarget) + ' 元</b>找买点：<b>' + esc(sel.buyDate) + '</b> ' + esc(sel.buyHow)
        + '，实际买入价 <b>' + f2(sel.buyPrice) + ' 元</b>；'
        + (sel.target > 0 && sel.targetHit ? '目标价 <b>' + f2(sel.target) + ' 元</b>在 <b>' + esc(sel.sellDateStr) + '</b> 收盘达到，按 <b>' + f2(sel.sellPrice) + ' 元</b>卖出' : '持有到 <b>' + esc(sel.sellDateStr) + '</b> 收盘 <b>' + f2(sel.sellPrice) + ' 元</b>卖出')
        + '，中间不操作；期间每股现金分红 <b>' + sel.divSum.toFixed(3) + ' 元</b>（不再投）；总收益 <b>' + pct(sel.totalPct, 2, true) + '</b>，复利年化 <b>' + (sel.days >= 30 ? pct(sel.cagr, 2, true) : '—') + '</b>。';
    } else {
      $('hold-band').className = 'action-band ' + (sel.totalPct >= 0 ? 'go' : 'wait');
      $('hold-band').innerHTML = '<b>' + esc(sel.buyDate) + '</b> 除权日收盘 <b>' + f2(sel.buyPrice) + ' 元</b>买入，'
        + (sel.target > 0 && sel.targetHit ? '目标价 <b>' + f2(sel.target) + ' 元</b>在 <b>' + esc(sel.sellDateStr) + '</b> 收盘达到，按 <b>' + f2(sel.sellPrice) + ' 元</b>卖出' : '持有到 <b>' + esc(sel.sellDateStr) + '</b> 收盘 <b>' + f2(sel.sellPrice) + ' 元</b>卖出')
        + '，中间不操作；期间每股收现金分红 <b>' + sel.divSum.toFixed(3) + ' 元</b>（不再投）；总收益 <b>' + pct(sel.totalPct, 2, true) + '</b>，复利年化 <b>' + (sel.days >= 30 ? pct(sel.cagr, 2, true) : '—') + '</b>。';
    }

    // 显眼展示：几月几号买、买了多少股、总成本、分红后每股成本
    function costCell(k, v, n, hl) {
      return '<div class="hold-cost-cell' + (hl ? ' hl' : '') + '"><div class="k">' + esc(k) + '</div><div class="v">' + v + '</div><div class="n">' + esc(n) + '</div></div>';
    }
    var shareN = sel.wholeLots ? f0(sel.shares) + ' 股' : f0(sel.shares) + ' 股（折算）';
    $('hold-cost-strip').innerHTML =
      costCell('买入日期', esc(sel.buyDate), priceMode ? '按指定价 ' + f2(sel.buyTarget) + ' 元找到的买点' : '除权日尾盘（收盘价）买入', false)
      + costCell('买入价 / 总成本', f2(sel.buyPrice) + '<small>元</small>', shareN + ' · 总成本 ' + f1(sel.capitalWan) + ' 万元', true)
      + costCell('分红后每股成本', holdFmtCost(sel.costAfterDiv) + '<small>元</small>', '买入价 ' + f2(sel.buyPrice) + ' − 每股分红 ' + sel.divSum.toFixed(3), true)
      + costCell('卖出日期 / 卖出价', esc(sel.sellDateStr), '收盘 ' + f2(sel.sellPrice) + ' 元 · 持有 ' + sel.days + ' 天', false);

    var taxNote = sel.taxRate > 0 ? '按持有 ' + sel.days + ' 天估算红利税 ' + Math.round(sel.taxRate * 100) + '%' : '持有满 1 年免红利税';
    var kpiItems = [
      { k: '买入价', v: f2(sel.buyPrice) + '<small>元</small>', n: sel.buyDate + (priceMode ? ' · 按指定价买入' : ' · 除权日收盘'), c: '#2563eb' },
      { k: '卖出价', v: f2(sel.sellPrice) + '<small>元</small>', n: sel.sellDateStr + (sel.target > 0 && sel.targetHit ? ' · 达到目标价' : ' 收盘'), c: '#0f766e' },
      { k: '现金分红（每股）', v: sel.divSum.toFixed(3) + '<small>元</small>', n: '税前 · ' + taxNote, c: '#b45309' },
      { k: '总收益 / 复利年化', v: pct(sel.totalPct, 2, true) + '<small>' + (sel.days >= 30 ? '年化 ' + pct(sel.cagr, 2, true) : '持有 ' + sel.days + ' 天') + '</small>', n: '税前；税后约 ' + pct(sel.afterTaxPct, 2, true), c: sel.totalPct >= 0 ? '#dc2626' : '#15803d' }
    ];
    $('hold-kpis').innerHTML = kpiItems.map(function (it) {
      return '<div class="kpi" style="--kc:' + it.c + '"><div class="k">' + esc(it.k) + '</div><div class="v">' + it.v + '</div><div class="n">' + esc(it.n) + '</div></div>';
    }).join('');

    var shareTxt = sel.wholeLots ? (f0(sel.shares) + ' 股（按 100 股整数倍）') : ('按比例折算 ' + f0(sel.shares) + ' 股（本金不足 1 手）');
    $('hold-summary').innerHTML = '<b>照着执行：</b>' + esc(sel.buyDate) + (priceMode ? ' 按 <b>' + f2(sel.buyPrice) + ' 元/股</b>买入 ' : ' 除权日尾盘按收盘价 <b>' + f2(sel.buyPrice) + ' 元</b>买入 ') + esc(shareTxt)
      + '，总成本 <b>' + f1(sel.capitalWan) + ' 万元</b>；分红后每股成本 <b>' + holdFmtCost(sel.costAfterDiv) + ' 元</b>。中间不做任何买卖；' + esc(sel.sellDateStr) + ' 按收盘价 <b>' + f2(sel.sellPrice) + ' 元</b>卖出。'
      + ' 卖出所得 <b>' + f1(sel.endValue / 10000) + ' 万元</b>（含期间现金分红 ' + f1(sel.divCash / 10000) + ' 万元，税前），净赚 <b>' + f1(sel.profit / 10000) + ' 万元</b>；税前总收益 <b>' + pct(sel.totalPct, 2, true) + '</b>'
      + (sel.taxRate > 0 ? '，按 ' + Math.round(sel.taxRate * 100) + '% 红利税估算税后约 <b>' + pct(sel.afterTaxPct, 2, true) + '</b>' : '（持有满 1 年免红利税）') + '。';

    var warns = (res.notes || []).slice();
    if (sel.days < 30) warns.push('持有不足 30 天，年化数字波动很大，表内年化以“—”显示，主要看总收益。');
    if (!sel.wholeLots) warns.push('本金不足以买入 1 手（100 股），已按比例折算股数，实际交易需至少买 1 手。');
    if (warns.length) { $('hold-warn').innerHTML = warns.map(function (w) { return '⚠ ' + esc(w); }).join('<br>'); $('hold-warn').classList.remove('hidden'); }
    else { $('hold-warn').classList.add('hidden'); $('hold-warn').innerHTML = ''; }

    // 全部除权买点对比表（仅除权日模式显示；按指定价买入时隐藏）
    if (priceMode) {
      $('hold-ex-card').classList.add('hidden');
    } else {
      $('hold-ex-card').classList.remove('hidden');
      var bestEx = res.bestTotal ? res.bestTotal.ex : 0;
      var th = '<table class="tbl"><thead><tr><th>除权买入日</th><th class="r">买入价</th><th class="r">分红后成本</th><th class="r">期间每股分红</th><th>卖出日</th><th class="r">卖出价</th><th class="r">持有</th><th class="r">总收益率</th><th class="r">复利年化</th><th class="r">期末资产(万)</th></tr></thead><tbody>';
      res.rows.forEach(function (rw) {
        var isSel = rw.ex === sel.ex;
        var isBest = rw.ex === bestEx;
        th += '<tr class="clickable' + (isSel ? ' sel' : '') + '" data-holdrow="' + histIntToDate(rw.ex) + '">'
          + '<td>' + esc(histIntToDate(rw.ex)) + (isBest ? '<span class="hold-target-tag">最高</span>' : '') + '</td>'
          + '<td class="r">' + f2(rw.buyPrice) + '</td>'
          + '<td class="r">' + holdFmtCost(rw.costAfterDiv) + '</td>'
          + '<td class="r">' + rw.divSum.toFixed(3) + '</td>'
          + '<td>' + esc(rw.sellDateStr) + (rw.targetHit ? '<span class="hold-target-tag">达标</span>' : '') + '</td>'
          + '<td class="r">' + f2(rw.sellPrice) + '</td>'
          + '<td class="r">' + (rw.days >= 365 ? (rw.years).toFixed(1) + ' 年' : rw.days + ' 天') + '</td>'
          + '<td class="r" style="color:' + (rw.totalPct >= 0 ? '#dc2626' : '#15803d') + ';font-weight:800;">' + pct(rw.totalPct, 2, true) + '</td>'
          + '<td class="r">' + (rw.days >= 30 ? pct(rw.cagr, 2, true) : '—') + '</td>'
          + '<td class="r">' + f1(rw.endValue / 10000) + '</td></tr>';
      });
      th += '</tbody></table>';
      $('hold-ex-table').innerHTML = th;
      $('hold-ex-note').textContent = '按最晚卖出日 ' + histIntToDate(res.sellMaxDate) + '（或目标价首次收盘达到）计算；共 ' + res.rows.length + ' 个除权买点，按买入日从新到旧排列；点一行切换详情、K线和成本。'
        + (res.bestTotal ? ' 总收益最高的是 ' + histIntToDate(res.bestTotal.ex) + ' 买入（' + pct(res.bestTotal.totalPct, 2, true) + '）。' : '')
        + (res.target > 0 ? ' 目标价规则：从买入次日开始，首次收盘价 ≥ ' + f2(res.target) + ' 元就按当日收盘卖出；未达到则按最晚卖出日收盘。' : '');
    }

    $('hold-chart').innerHTML = histChart({ points: sel.points, capitalWan: sel.capitalWan, years: sel.years });
    $('hold-chart-tip').textContent = '买入 ' + sel.buyDate + ' → 卖出 ' + sel.sellDateStr + '；' + sel.points.length + ' 个采样点；不含佣金、印花税，分红为税前。历史回测不代表未来收益。';

    var dsum = $('hold-div-summary');
    if (sel.divs.length) {
      dsum.textContent = '查看期间现金分红明细（共 ' + sel.divs.length + ' 次，每股税前合计 ' + sel.divSum.toFixed(3) + ' 元）';
      var dh = '<table class="tbl"><thead><tr><th>序号</th><th>除息日</th><th class="r">每股现金分红（元）</th><th>处理</th></tr></thead><tbody>';
      sel.divs.forEach(function (it, idx) {
        dh += '<tr><td>' + (idx + 1) + '</td><td>' + histIntToDate(it.ex) + '</td><td class="r">' + it.dps.toFixed(3) + '</td><td>收现金，不再买股票</td></tr>';
      });
      dh += '<tr class="hl"><td colspan="2"><b>合计</b></td><td class="r"><b>' + sel.divSum.toFixed(3) + '</b></td><td>税前每股合计</td></tr></tbody></table>';
      $('hold-div-table').innerHTML = dh;
    } else {
      dsum.textContent = '查看期间现金分红明细（区间内 0 次）';
      $('hold-div-table').innerHTML = '<div class="hist-empty-state" style="padding:14px 8px;">买入日之后、卖出日之前没有现金分红。</div>';
    }

    var rawMeta = HIST.data.meta || {};
    $('hold-assumptions').innerHTML = '<div class="callout" style="margin-top:0;line-height:1.85;">'
      + '<b>1) 数据来源：</b>' + esc(rawMeta.raw_source || '不复权日线（腾讯行情）') + '，可用区间 ' + esc(histIntToDate(rfirst)) + ' 至 ' + esc(histIntToDate(rlast)) + '；分红事件来自东方财富历史分红表；K线为腾讯行情不复权日K（开、高、低、收）。<br>'
      + '<b>2) 买入：</b>除权日模式按分红除权日当天收盘价（尾盘竞价）一次性买入；按指定价格模式从你选的起始日期起逐日查不复权日K，首个触及日买入——当天开盘价 ≤ 想买价按开盘价成交，否则当天最低价 ≤ 想买价按想买价成交。买入当天若恰逢除息，当天那笔分红不归买入方。<br>'
      + '<b>3) 卖出：</b>按「最晚卖出日期」收盘价卖出；若填了目标价，则从买入次日起找首次收盘价 ≥ 目标价的交易日，按当日收盘价卖出；一直没达到就按最晚卖出日收盘价计算。目标价按收盘价判断，不是盘中最高价。<br>'
      + '<b>4) 分红与成本：</b>现金分红拿现金、不再买入股票、不计利息；表内为税前。「分红后每股成本」= 买入价 − 期间每股现金分红，仅作回本参考。红利税按持有天数估算：≤30 天 20%，31–365 天 10%，超过 1 年 0%，实际以券商和税务规则为准。<br>'
      + '<b>5) 股数与费用：</b>按 100 股整数倍买入，剩余现金留存；未扣佣金、印花税、过户费；若期间发生送股/转增，本工具未自动增加股数，结果会偏低（光大、邮储、茅台、中海油等近年无送转）。<br>'
      + '<b>6) 边界：</b>复利年化 =（期末总资产 ÷ 本金）<sup>365.25 ÷ 持有天数</sup> − 1；持有不足 30 天不显示年化。历史回测不代表未来收益，不预测股价，不构成投资建议。</div>';

    HOLD.foot = '除权/按价买入持有回测数据：' + esc(rawMeta.raw_source || '不复权日线') + ' · 截止 ' + esc(histIntToDate(rlast)) + ' · 覆盖 ' + (rawMeta.raw_count || rawMeta.count || 0) + ' 只 A 股<br>'
      + '现金分红不再投；不自动交易、不预测股价、不构成投资建议。 <a href="index.html" style="text-decoration:underline;">返回首页</a>';
    if (HIST.mode === 'hold') $('foot').innerHTML = HOLD.foot;
    holdSyncChartTab();
  }
  function holdApplyStockToInputs(code, opts) {
    var st = histStock(code);
    if (!st) return false;
    var rfirst = histIntToDate(st.rfirst || st.d), rlast = histIntToDate(st.rlast || st.l);
    var sEl = $('hold-sell'), tEl = $('hold-target'), cEl = $('hold-capital');
    if (!sEl || !tEl || !cEl) return false;
    sEl.min = rfirst; sEl.max = rlast;
    var sellVal = opts && opts.sell ? opts.sell : (sEl.value || rlast);
    var sv = histDateToInt(sellVal);
    if (!sv || sv < histDateToInt(rfirst) || sv > histDateToInt(rlast)) sellVal = rlast;
    sEl.value = sellVal;
    if (opts && opts.target != null) tEl.value = opts.target;
    else if (!opts) tEl.value = '';
    if (opts && opts.capital != null) cEl.value = opts.capital;
    else if (!cEl.value) cEl.value = 365;
    var bmEl = $('hold-buy-mode'), bpEl = $('hold-buy-price'), bsEl = $('hold-buy-start');
    if (opts && opts.buyMode) HOLD.buyMode = opts.buyMode === 'price' ? 'price' : 'ex';
    if (bmEl) bmEl.value = HOLD.buyMode;
    if (bpEl) {
      if (opts && opts.buyPrice != null) bpEl.value = opts.buyPrice;
      else if (opts) bpEl.value = '';
    }
    if (bsEl) {
      if (opts && opts.buyStart) bsEl.value = opts.buyStart;
      else if (!bsEl.value) bsEl.value = histIntToDate(holdDefaultBuyStart(histDateToInt(sellVal)));
      bsEl.min = rfirst; bsEl.max = rlast;
    }
    HOLD.buyPrice = bpEl ? String(bpEl.value == null ? '' : bpEl.value).trim() : '';
    HOLD.buyStart = bsEl ? (bsEl.value || '') : '';
    HOLD.forceEx = (opts && opts.ex) ? String(opts.ex) : '__auto__';
    HOLD.ex = (opts && opts.ex) ? String(opts.ex) : '';
    if (code !== HOLD.sym) { HOLD.krange = 'holding'; HOLD.kgran = ''; HOLD.ktab = 'kline'; }
    var inp = $('hold-stock-search');
    if (inp) inp.value = (st.n || (DIR_BY_CODE[code] ? DIR_BY_CODE[code].name : code)) + '（' + code + '）';
    HOLD.sym = code;
    HOLD.sell = sellVal;
    HOLD.target = String(tEl.value == null ? '' : tEl.value).trim();
    var cv = String(cEl.value == null ? '' : cEl.value).trim();
    HOLD.capital = Math.max(1, cv ? num(cv, 365) : 365);
    return true;
  }
  function holdPickStock(code) {
    code = norm(code);
    if (!code) return;
    if (HIST.data && !histStock(code)) { histShowEmpty('「' + code + '」暂无历史行情数据，请换一只股票。'); return; }
    if (!HIST.loaded) {
      HOLD.sym = code;
      histEnsureData(function () { holdApplyStockToInputs(code); holdRenderAll(); });
      return;
    }
    if (holdApplyStockToInputs(code)) holdRenderAll();
  }
  function holdDoSearch(pickFirst) {
    var inp = $('hold-stock-search'), box = $('hold-sug');
    if (!inp || !box) return;
    var q = norm(inp.value);
    if (!q) { box.classList.remove('on'); box.innerHTML = ''; return; }
    var res = lookupStocks(q);
    if (res.corrected) {
      inp.value = res.corrected;
      q = res.corrected;
      try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (e) {}
      res = lookupStocks(q);
    }
    if (!res.rows.length) {
      box.innerHTML = '<div class="sug-empty">没找到「' + esc(q) + '」。请检查名称或直接输入 6 位代码（如 601818）。</div>';
      box.classList.add('on');
      return;
    }
    var html = '';
    for (var i = 0; i < res.rows.length; i++) {
      var r = res.rows[i];
      var ok = !!BY[r.code];
      html += '<div class="sug-row" data-holdcode="' + esc(r.code) + '" role="option">'
        + '<div><b>' + esc(r.name) + '</b><span class="code">' + esc(r.code) + '</span></div>'
        + '<span class="st' + (ok ? '' : ' off') + '">' + (ok ? '✓ 可回测' : '未收录历史数据') + '</span></div>';
    }
    box.innerHTML = html;
    box.classList.add('on');
    if (pickFirst) {
      var first = res.rows.filter(function (x) { return !!BY[x.code]; })[0] || res.rows[0];
      if (first) holdPickStock(first.code);
    }
  }
  function holdApplyPreset(key) {
    var pr = HOLD_PRESETS[key];
    if (!pr) return;
    histEnsureData(function () {
      var st = histStock(pr.sym);
      if (!st) return;
      var sell = pr.sell;
      var rfirst = histIntToDate(st.rfirst || st.d), rlast = histIntToDate(st.rlast || st.l);
      if (histDateToInt(sell) < histDateToInt(rfirst) || histDateToInt(sell) > histDateToInt(rlast)) sell = rlast;
      var isPrice = pr.buyMode === 'price';
      holdApplyStockToInputs(pr.sym, { ex: pr.ex || '', sell: sell, target: pr.target || '', capital: pr.capital, buyMode: isPrice ? 'price' : 'ex', buyPrice: isPrice ? (pr.buyPrice || '') : '', buyStart: isPrice ? (pr.buyStart || '') : '' });
      var box = $('hold-sug'); if (box) { box.classList.remove('on'); box.innerHTML = ''; }
      holdRenderAll();
    });
  }
  function holdInitDefault() {
    if (!HIST.loaded) return;
    var sym = norm(getParam('symbol'));
    if (!sym || !histStock(sym)) sym = '601818';
    var st = histStock(sym);
    if (!st) return;
    var rfirst = histIntToDate(st.rfirst || st.d), rlast = histIntToDate(st.rlast || st.l);
    var sp = getParam('sell'), ep = getParam('ex'), tp = getParam('target'), cp = getParam('capital');
    var isGd = (sym === '601818');
    var sell = sp || (isGd ? '2025-06-30' : rlast);
    if (histDateToInt(sell) < histDateToInt(rfirst) || histDateToInt(sell) > histDateToInt(rlast)) sell = rlast;
    var ex = ep || (isGd && !sp ? '2024-07-24' : '');
    var target = tp != null && tp !== '' ? tp : '';
    var cv = String(cp == null ? '' : cp).trim();
    var capital = Math.max(1, cv ? num(cv, 365) : 365);
    var bp = getParam('buyprice'), bs = getParam('buystart');
    var buyMode = (getParam('buymode') === 'price' || bp) ? 'price' : 'ex';
    holdApplyStockToInputs(sym, { ex: ex, sell: sell, target: target, capital: capital, buyMode: buyMode, buyPrice: bp || '', buyStart: bs || '' });
    holdRenderAll();
  }
  function setMode(mode) {
    mode = (mode === 'hist') ? 'hist' : ((mode === 'hold') ? 'hold' : 'plan');
    HIST.mode = mode;
    var planRoot = $('mode-plan'), histRoot = $('mode-hist'), holdRoot = $('mode-hold');
    if (planRoot) planRoot.classList.toggle('hidden', mode !== 'plan');
    if (histRoot) histRoot.classList.toggle('hidden', mode !== 'hist');
    if (holdRoot) holdRoot.classList.toggle('hidden', mode !== 'hold');
    var pb = $('mode-btn-plan'), hb = $('mode-btn-hist'), ob = $('mode-btn-hold');
    if (pb) { pb.classList.toggle('on', mode === 'plan'); pb.setAttribute('aria-selected', mode === 'plan' ? 'true' : 'false'); }
    if (ob) { ob.classList.toggle('on', mode === 'hold'); ob.setAttribute('aria-selected', mode === 'hold' ? 'true' : 'false'); }
    if (hb) { hb.classList.toggle('on', mode === 'hist'); hb.setAttribute('aria-selected', mode === 'hist' ? 'true' : 'false'); }
    if (mode === 'hist') {
      if (HIST.footHist) $('foot').innerHTML = HIST.footHist;
      histEnsureData(function () {
        if (!HIST.sym) histInitDefault();
        else histRenderAll();
      });
    } else if (mode === 'hold') {
      if (HOLD.foot) $('foot').innerHTML = HOLD.foot;
      histEnsureData(function () {
        if (!HOLD.sym) holdInitDefault();
        else holdRenderAll();
      });
    } else {
      if (HIST.footPlan) $('foot').innerHTML = HIST.footPlan;
    }
  }

  function bind() {
    fillAiCfg();
    bindVoice();

    Array.prototype.forEach.call(document.querySelectorAll('#examples [data-ex]'), function (b) {
      b.addEventListener('click', function () {
        $('nl').value = b.getAttribute('data-ex') || '';
        doNlParse();
      });
    });
    $('run-nl').addEventListener('click', doNlParse);
    $('nl-clear').addEventListener('click', function () { $('nl').value = ''; showMsg('', ''); $('nl').focus(); });

    // 搜索
    var si = $('stock-search');
    si.addEventListener('compositionstart', function () { composing = true; });
    si.addEventListener('compositionend', function () {
      composing = false;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () { doSearch(false); }, 80);
    });
    si.addEventListener('input', function () {
      if (composing) return;
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () { doSearch(false); }, 120);
    });
    si.addEventListener('keydown', function (e) {
      var key = e.key || '';
      if (key === 'Enter' && !composing && e.keyCode !== 229) {
        e.preventDefault();
        var first = $('sug').querySelector('.sug-row');
        if (first && $('sug').classList.contains('on')) addStock(first.getAttribute('data-code'));
        else doSearch(true);
      } else if (key === 'Escape') closeSuggest();
    });
    si.addEventListener('blur', function () { setTimeout(closeSuggest, 220); });
    $('sug').addEventListener('click', function (e) {
      var t = e.target;
      while (t && t !== $('sug') && !(t.getAttribute && t.getAttribute('data-code'))) t = t.parentNode;
      if (t && t.getAttribute) addStock(t.getAttribute('data-code'));
    });
    $('search-btn').addEventListener('click', function () { doSearch(true); });
    Array.prototype.forEach.call(document.querySelectorAll('#quick [data-sym]'), function (b) {
      b.addEventListener('click', function () { addStock(b.getAttribute('data-sym')); });
    });

    // 股票标签
    $('tabs').addEventListener('click', function (e) {
      var t = e.target; if (!t || !t.closest) return;
      var closeBtn = t.closest('[data-close]');
      if (closeBtn) {
        var sym = closeBtn.getAttribute('data-close');
        if (app.syms.length > 1) {
          app.syms = app.syms.filter(function (s) { return s !== sym; });
          if (app.active === sym) app.active = app.syms[0];
          fillParams(); renderAll();
        }
        return;
      }
      var tab = t.closest('[data-tab]');
      if (tab) {
        var s = tab.getAttribute('data-tab');
        if (BY[s]) { app.active = s; app.scn = 'base'; fillParams(); renderAll(); }
      }
    });

    // 参数联动
    ['f-total', 'f-target', 'f-preset', 'f-start', 'f-cost', 'f-dgrow', 'f-pgrow', 'f-r1', 'f-r2', 'f-r3', 'f-tfrac', 'f-tpm'].forEach(function (id) {
      var el = $(id);
      el.addEventListener('change', function () { readParams(); renderAll(); });
      el.addEventListener('input', scheduleRender);
    });
    ['f-r4', 'f-tax', 'f-reinvest', 'f-dot'].forEach(function (id) {
      $(id).addEventListener('change', function () { readParams(); renderAll(); });
    });
    $('recalc-btn').addEventListener('click', function () { readParams(); renderAll(); showMsg('已按当前参数重新计算。', 'ok'); });
    $('reset-btn').addEventListener('click', function () {
      var p = BY[app.active]; if (!p) return;
      app.st[p.s] = defaultState(p);
      fillParams(); renderAll(); showMsg('已恢复 ' + p.n + ' 的默认参数。', 'ok');
    });

    // 情景切换
    $('scn-cards').addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('[data-scn]') : null;
      if (!b) return;
      app.scn = b.getAttribute('data-scn') || 'base';
      renderAll();
    });

    // 打印 / 复制
    $('print-btn').addEventListener('click', function () { try { window.print(); } catch (e) {} });
    $('copy-btn').addEventListener('click', function () {
      var p = BY[app.active]; if (!p) return;
      var st = ensureState(p);
      var L = buildLadder(p, st);
      var scnMap = scenarioMap(st);
      var sims = { cons: simulate(p, st, L, scnMap.cons.pg, scnMap.cons.dg, 30), base: simulate(p, st, L, scnMap.base.pg, scnMap.base.dg, 30), opt: simulate(p, st, L, scnMap.opt.pg, scnMap.opt.dg, 30) };
      var years = { cons: sims.cons.hitYear, base: sims.base.hitYear, opt: sims.opt.hitYear };
      var txt = buildCopyText(p, st, L, sims, years);
      var done = function () { $('copy-msg').className = 'nl-msg ok'; $('copy-msg').textContent = '已复制执行清单。'; };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(done, function () { fallbackCopy(txt); done(); });
      } else { fallbackCopy(txt); done(); }
    });

    // AI
    $('ai-save').addEventListener('click', function () { app.aiCfg = readAiCfg(); saveCfg(app.aiCfg); aiShow('已保存到本机浏览器（不会上传到网站）。', ''); });
    $('ai-clear').addEventListener('click', function () { app.aiCfg = {}; saveCfg({}); fillAiCfg(); aiShow('已清空本机保存的接口配置与密钥。', ''); });
    $('ai-parse').addEventListener('click', aiParse);
    $('ai-explain').addEventListener('click', aiExplain);

    // ===== 模式切换：建仓测算 / 除权日买持有 / 分红再投回测 =====
    var mbPlan = $('mode-btn-plan'), mbHist = $('mode-btn-hist'), mbHold = $('mode-btn-hold');
    if (mbPlan) mbPlan.addEventListener('click', function () { setMode('plan'); });
    if (mbHist) mbHist.addEventListener('click', function () { setMode('hist'); });
    if (mbHold) mbHold.addEventListener('click', function () { setMode('hold'); });

    // ===== 除权日买持有：搜索与参数 =====
    var os = $('hold-stock-search');
    if (os) {
      os.addEventListener('compositionstart', function () { holdComposing = true; });
      os.addEventListener('compositionend', function () {
        holdComposing = false;
        clearTimeout(holdSearchTimer);
        holdSearchTimer = setTimeout(function () { holdDoSearch(false); }, 80);
      });
      os.addEventListener('input', function () {
        if (holdComposing) return;
        clearTimeout(holdSearchTimer);
        holdSearchTimer = setTimeout(function () { holdDoSearch(false); }, 120);
      });
      os.addEventListener('keydown', function (e) {
        var key = e.key || '';
        if (key === 'Enter' && !holdComposing && e.keyCode !== 229) {
          e.preventDefault();
          var first = $('hold-sug') ? $('hold-sug').querySelector('.sug-row') : null;
          if (first && $('hold-sug').classList.contains('on')) holdPickStock(first.getAttribute('data-holdcode'));
          else holdDoSearch(true);
        } else if (key === 'Escape') {
          var box = $('hold-sug'); if (box) { box.classList.remove('on'); box.innerHTML = ''; }
        }
      });
      os.addEventListener('blur', function () {
        setTimeout(function () { var box = $('hold-sug'); if (box) box.classList.remove('on'); }, 220);
      });
    }
    var oSug = $('hold-sug');
    if (oSug) {
      oSug.addEventListener('click', function (e) {
        var t = e.target;
        while (t && t !== oSug && !(t.getAttribute && t.getAttribute('data-holdcode'))) t = t.parentNode;
        if (t && t.getAttribute) holdPickStock(t.getAttribute('data-holdcode'));
      });
    }
    var oSearchBtn = $('hold-search-btn');
    if (oSearchBtn) oSearchBtn.addEventListener('click', function () { holdDoSearch(true); });
    Array.prototype.forEach.call(document.querySelectorAll('#hold-quick [data-holdsym]'), function (b) {
      b.addEventListener('click', function () { holdPickStock(b.getAttribute('data-holdsym')); });
    });
    Array.prototype.forEach.call(document.querySelectorAll('#hold-presets [data-holdpreset]'), function (b) {
      b.addEventListener('click', function () { holdApplyPreset(b.getAttribute('data-holdpreset')); });
    });
    ['hold-ex', 'hold-sell', 'hold-target', 'hold-capital'].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('change', function () { holdReadInputs(); holdRenderAll(); });
      if (id !== 'hold-ex') el.addEventListener('input', holdScheduleRender);
    });
    var oBm = $('hold-buy-mode');
    if (oBm) oBm.addEventListener('change', function () {
      holdReadInputs();
      holdApplyModeUI();
      holdRenderAll();
    });
    ['hold-buy-price', 'hold-buy-start'].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('change', function () { holdReadInputs(); holdRenderAll(); });
      el.addEventListener('keydown', function (e) { if ((e.key || '') === 'Enter') { e.preventDefault(); holdReadInputs(); holdRenderAll(); } });
    });
    var oTabs = $('hold-chart-tabs');
    if (oTabs) oTabs.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('[data-ktab]') : null;
      if (!b) return;
      HOLD.ktab = b.getAttribute('data-ktab') === 'asset' ? 'asset' : 'kline';
      holdSyncChartTab();
    });
    var oRange = $('hold-kline-range');
    if (oRange) oRange.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('[data-krange]') : null;
      if (!b) return;
      HOLD.krange = b.getAttribute('data-krange') || 'holding';
      HOLD.kgran = '';
      holdDrawKline();
    });
    var oGran = $('hold-kline-gran');
    if (oGran) oGran.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('[data-kgran]') : null;
      if (!b) return;
      HOLD.kgran = b.getAttribute('data-kgran') || '';
      holdDrawKline();
    });
    var oKl = $('hold-kline');
    if (oKl) {
      var onKlMove = function (e) {
        if (e.target && e.target.id === 'hold-kline-retry') return;
        var cx = e.clientX;
        if (e.touches && e.touches[0]) cx = e.touches[0].clientX;
        if (cx == null) return;
        holdKlineTipAt(cx);
      };
      oKl.addEventListener('mousemove', onKlMove);
      oKl.addEventListener('click', function (e) {
        if (e.target && e.target.id === 'hold-kline-retry') {
          delete KLINE.cache[HOLD.sym];
          KLINE.seq++;
          KLINE.loading = false; KLINE.sym = ''; KLINE.err = ''; KLINE.view = null;
          if (HOLD.buyMode === 'price') holdRenderAll(); else holdDrawKline();
          return;
        }
        onKlMove(e);
      });
      oKl.addEventListener('touchstart', onKlMove, { passive: true });
      oKl.addEventListener('touchmove', onKlMove, { passive: true });
    }
    var oTable = $('hold-ex-table');
    if (oTable) {
      oTable.addEventListener('click', function (e) {
        var t = e.target;
        while (t && t !== oTable && !(t.getAttribute && t.getAttribute('data-holdrow'))) t = t.parentNode;
        if (!t || !t.getAttribute) return;
        var dv = t.getAttribute('data-holdrow');
        if (!dv) return;
        var selEl = $('hold-ex');
        if (selEl) selEl.value = dv;
        HOLD.ex = dv;
        holdRenderAll();
      });
    }

    // ===== 历史回测搜索与参数 =====
    var hs = $('hist-stock-search');
    if (hs) {
      hs.addEventListener('compositionstart', function () { histComposing = true; });
      hs.addEventListener('compositionend', function () {
        histComposing = false;
        clearTimeout(histSearchTimer);
        histSearchTimer = setTimeout(function () { histDoSearch(false); }, 80);
      });
      hs.addEventListener('input', function () {
        if (histComposing) return;
        clearTimeout(histSearchTimer);
        histSearchTimer = setTimeout(function () { histDoSearch(false); }, 120);
      });
      hs.addEventListener('keydown', function (e) {
        var key = e.key || '';
        if (key === 'Enter' && !histComposing && e.keyCode !== 229) {
          e.preventDefault();
          var first = $('hist-sug') ? $('hist-sug').querySelector('.sug-row') : null;
          if (first && $('hist-sug').classList.contains('on')) histPickStock(first.getAttribute('data-hcode'));
          else histDoSearch(true);
        } else if (key === 'Escape') {
          var box = $('hist-sug'); if (box) { box.classList.remove('on'); box.innerHTML = ''; }
        }
      });
      hs.addEventListener('blur', function () {
        setTimeout(function () { var box = $('hist-sug'); if (box) box.classList.remove('on'); }, 220);
      });
    }
    var hSug = $('hist-sug');
    if (hSug) {
      hSug.addEventListener('click', function (e) {
        var t = e.target;
        while (t && t !== hSug && !(t.getAttribute && t.getAttribute('data-hcode'))) t = t.parentNode;
        if (t && t.getAttribute) histPickStock(t.getAttribute('data-hcode'));
      });
    }
    var hSearchBtn = $('hist-search-btn');
    if (hSearchBtn) hSearchBtn.addEventListener('click', function () { histDoSearch(true); });
    Array.prototype.forEach.call(document.querySelectorAll('#hist-quick [data-hsym]'), function (b) {
      b.addEventListener('click', function () { histPickStock(b.getAttribute('data-hsym')); });
    });
    ['h-start', 'h-end', 'h-capital'].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener('change', function () { histReadInputs(); histRenderAll(); });
      el.addEventListener('input', histScheduleRender);
    });
    Array.prototype.forEach.call(document.querySelectorAll('#hist-presets [data-hpreset]'), function (b) {
      b.addEventListener('click', function () { histApplyPreset(b.getAttribute('data-hpreset')); });
    });
  }
  function fallbackCopy(txt) {
    try {
      var ta = document.createElement('textarea');
      ta.value = txt; ta.style.position = 'fixed'; ta.style.left = '-9999px';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta);
    } catch (e) {}
  }

  function getParam(name) {
    try {
      var m = new RegExp('[?&]' + name + '=([^&#]*)').exec(location.search || '');
      return m ? decodeURIComponent(m[1].replace(/\+/g, ' ')) : '';
    } catch (e) { return ''; }
  }

  function init() {
    try {
      bind();
      var sym = getParam('symbol');
      var symsParam = getParam('symbols');
      var qParam = getParam('q');
      var defaultText = '给光大银行和邮储银行各做600万，年化7%以上，按15%/25%/50%金字塔分3批，从3.05元开始买，成本压到2.95元';
      if (qParam) {
        $('nl').value = qParam;
        doNlParse();
      } else if (symsParam) {
        var list = symsParam.split(',').map(function (x) { return norm(x); }).filter(function (x) { return !!BY[x]; }).slice(0, 6);
        if (list.length) {
          app.syms = list; app.active = list[0];
          list.forEach(function (s) { ensureState(BY[s]); });
          fillParams(); renderAll();
          $('nl').value = defaultText;
        } else {
          $('nl').value = defaultText; doNlParse();
        }
      } else if (sym && BY[sym]) {
        app.syms = [sym]; app.active = sym; ensureState(BY[sym]); fillParams(); renderAll();
        $('nl').value = defaultText;
      } else {
        $('nl').value = defaultText;
        doNlParse();
      }
      var modeParam = getParam('mode');
      if (modeParam === 'hold' || location.hash === '#hold') setMode('hold');
      else if (modeParam === 'hist' || location.hash === '#hist') setMode('hist');
      else setMode('plan');
    } catch (e) {
      try {
        $('empty').classList.remove('hidden');
        $('empty').textContent = '页面初始化遇到问题：' + (e && e.message ? e.message : String(e));
      } catch (e2) {}
    }
  }

  // 调试/测试钩子（不影响页面使用）
  window.__AI_PLAN_DEBUG = {
    parseNatural: parseNatural,
    lookupStocks: lookupStocks,
    buildLadder: buildLadder,
    simulate: simulate,
    redlineSim: redlineSim,
    getActive: function () { return app.active; },
    histCompute: histCompute,
    histPickStock: histPickStock,
    histApplyPreset: histApplyPreset,
    holdCompute: holdCompute,
    holdPickStock: holdPickStock,
    holdApplyPreset: holdApplyPreset,
    setMode: setMode,
    holdState: function () {
      return { loaded: HIST.loaded, raw: !!HIST.rawDv, sym: HOLD.sym, ex: HOLD.ex, sell: HOLD.sell, target: HOLD.target, capital: HOLD.capital, mode: HIST.mode,
        buyMode: HOLD.buyMode, buyPrice: HOLD.buyPrice, buyStart: HOLD.buyStart, klineLoading: KLINE.loading, klineErr: KLINE.err, klineRows: (KLINE.rows || []).length,
        krange: HOLD.krange, kgran: HOLD.kgran, ktab: HOLD.ktab };
    },
    holdKlineReady: function () { return KLINE.view ? { gran: KLINE.view.gran, n: KLINE.view.bars.length, W: KLINE.view.W } : null; },
    histState: function () {
      return { loaded: HIST.loaded, sym: HIST.sym, start: HIST.start, end: HIST.end, capital: HIST.capital, mode: HIST.mode };
    }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();