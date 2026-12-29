/* AlphaScope 个股研报实时行情浮窗：腾讯实时快照 + 分时，JSONP 无跨域问题 */
(function () {
  if (window.__AS_LIVE_STOCK_READY) return;
  window.__AS_LIVE_STOCK_READY = true;

  var filename = '';
  try { filename = decodeURIComponent((location.pathname.split('/').pop() || '')); }
  catch (e) { filename = (location.pathname.split('/').pop() || ''); }
  if (!/^[A-Za-z0-9._-]+_(A|HK|US)_\d{8}\.html$/i.test(filename)) return;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function fmtPct(v) {
    if (v == null || !isFinite(v)) return '—';
    return (v > 0 ? '+' : '') + Number(v).toFixed(2) + '%';
  }
  function fmtPx(v) {
    if (v == null || !isFinite(v)) return '—';
    return Number(v).toFixed(2);
  }
  function fmtTime(t) {
    t = String(t || '');
    var m = t.match(/^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$/);
    if (m) return m[1] + '-' + m[2] + '-' + m[3] + ' ' + m[4] + ':' + m[5] + ':' + m[6];
    return t || '—';
  }
  function colorOf(v) { return v > 0 ? '#dc2626' : (v < 0 ? '#16a34a' : '#64748b'); }

  function init(meta) {
    var m = meta && meta[filename];
    if (!m || !m.tc) return;
    var code = String(m.tc);
    var isOpen = false;

    var css = document.createElement('style');
    css.textContent = [
      '#asl-panel{position:fixed;right:14px;bottom:14px;z-index:9998;width:auto;min-width:290px;max-width:calc(100vw - 20px);',
      'background:#fff;color:#0f172a;border:1px solid #cbd5e1;border-radius:12px;box-shadow:0 8px 26px rgba(15,23,42,.18);',
      "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;font-size:12px;overflow:hidden;}",
      '#asl-panel:not(.asl-closed){width:340px;}',
      '#asl-panel *{box-sizing:border-box;}',
      '#asl-head{display:flex;align-items:center;gap:6px;padding:7px 9px;border-bottom:1px solid #e2e8f0;background:#f8fafc;}',
      '#asl-panel.asl-closed #asl-head{border-bottom:0;}',
      '#asl-dot{width:8px;height:8px;border-radius:50%;background:#16a34a;flex:none;box-shadow:0 0 0 3px rgba(22,163,74,.16);}',
      '#asl-title{min-width:0;flex:1;line-height:1.25;}',
      '#asl-title b{display:block;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}',
      '#asl-title span{color:#64748b;font-size:10px;}',
      '#asl-px{text-align:right;line-height:1.2;flex:none;}',
      '#asl-price{display:block;font-size:14.5px;font-weight:800;font-variant-numeric:tabular-nums;}',
      '#asl-chg{font-size:10.5px;font-weight:700;font-variant-numeric:tabular-nums;}',
      '.asl-lnk{flex:none;border:1px solid #cbd5e1;background:#fff;color:#0f766e;text-decoration:none;border-radius:6px;font-size:11px;font-weight:700;padding:3px 6px;white-space:nowrap;}',
      '.asl-lnk:hover{border-color:#0f766e;background:#f0fdfa;}',
      '.asl-lnk-home{color:#475569;}',
      '#asl-toggle{flex:none;border:1px solid #cbd5e1;background:#fff;color:#475569;border-radius:6px;font-size:11px;padding:3px 6px;cursor:pointer;}',
      '#asl-body{padding:8px 10px 9px;}',
      '#asl-panel.asl-closed #asl-body{display:none;}',
      '#asl-time{color:#64748b;font-size:10.5px;margin-bottom:7px;line-height:1.5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}',
      '#asl-warn{margin-bottom:6px;padding:4px 7px;border-radius:6px;background:#fef3c7;color:#92400e;font-size:10.5px;line-height:1.4;display:none;}',
      '#asl-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin-bottom:7px;}',
      '#asl-grid>div{background:#f8fafc;border:1px solid #eef2f7;border-radius:8px;padding:5px 6px;min-width:0;}',
      '#asl-grid span{display:block;color:#64748b;font-size:10px;margin-bottom:2px;white-space:nowrap;}',
      '#asl-grid b{display:block;font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap;}',
      '#asl-chart{display:block;width:100%;height:92px;border-radius:8px;border:1px solid #eef2f7;background:#f8fafc;}',
      '#asl-note{margin-top:6px;color:#94a3b8;font-size:10px;line-height:1.5;}',
      '@media(max-width:640px){#asl-panel{right:8px;left:8px;bottom:8px;width:auto!important;min-width:0;}}',
      '@media print{#asl-panel{display:none!important;}}'
    ].join('');
    document.head.appendChild(css);

    var calcHref = '../stock-calc?symbol=' + encodeURIComponent(String(m.sy || ''));
    var panel = document.createElement('div');
    panel.id = 'asl-panel';
    panel.className = 'asl-closed';
    panel.innerHTML = [
      '<div id="asl-head">',
      '  <span id="asl-dot"></span>',
      '  <div id="asl-title"><b>' + esc(m.n || m.sy) + '</b><span>' + esc(m.sy) + (m.m ? ' · ' + esc(m.m) : '') + ' · 实时</span></div>',
      '  <div id="asl-px"><b id="asl-price">--</b><span id="asl-chg">加载中</span></div>',
      '  <a class="asl-lnk" href="' + calcHref + '">算仓位</a>',
      '  <a class="asl-lnk asl-lnk-home" href="../">工作台</a>',
      '  <button id="asl-toggle" type="button">展开</button>',
      '</div>',
      '<div id="asl-body">',
      '  <div id="asl-warn"></div>',
      '  <div id="asl-time">正在连接腾讯实时行情…</div>',
      '  <div id="asl-grid">',
      '    <div><span>距理想买区</span><b id="asl-buy">--</b></div>',
      '    <div><span>距止损位</span><b id="asl-stop">--</b></div>',
      '    <div><span>距保守目标</span><b id="asl-target">--</b></div>',
      '  </div>',
      '  <canvas id="asl-chart" width="560" height="180"></canvas>',
      '  <div id="asl-note">研报正文按 <b>' + esc(m.d || '最近交易日') + '</b> 快照生成；浮窗仅更新实时价与分时。</div>',
      '</div>'
    ].join('');
    document.body.appendChild(panel);

    var btn = document.getElementById('asl-toggle');
    if (btn) btn.addEventListener('click', function () {
      var closed = panel.classList.toggle('asl-closed');
      btn.textContent = closed ? '展开' : '收起';
    });

    var quote = null;
    var minutePts = [];

    function setStatus(text) {
      var el = document.getElementById('asl-time');
      if (el) el.textContent = text;
    }

    function updateQuote(q) {
      quote = q;
      var pxEl = document.getElementById('asl-price');
      var chgEl = document.getElementById('asl-chg');
      if (pxEl) pxEl.textContent = fmtPx(q.px);
      if (chgEl) {
        chgEl.textContent = fmtPct(q.chg);
        chgEl.style.color = colorOf(q.chg);
      }
      setStatus('行情时间 ' + fmtTime(q.time) + ' · 基准 ' + (m.d || '—'));
      var warnEl = document.getElementById('asl-warn');
      if (warnEl) {
        var qDate = fmtTime(q.time).slice(0, 10);
        if (m.d && qDate && qDate.length === 10 && qDate !== m.d) {
          warnEl.style.display = 'block';
          warnEl.textContent = '提示：研报快照日为 ' + m.d + '，实时行情日为 ' + qDate + '，买卖区与止损位请结合最新价复核。';
        } else {
          warnEl.style.display = 'none';
        }
      }
      var buyEl = document.getElementById('asl-buy');
      if (buyEl) {
        if (m.bl != null && m.bh != null) {
          if (q.px > m.bh) {
            buyEl.textContent = '高于买区 ' + fmtPct((q.px / m.bh - 1) * 100);
            buyEl.style.color = '#b45309';
          } else if (q.px >= m.bl) {
            buyEl.textContent = '在买区内';
            buyEl.style.color = '#16a34a';
          } else {
            buyEl.textContent = '低于买区 ' + fmtPct((q.px / m.bl - 1) * 100);
            buyEl.style.color = '#2563eb';
          }
        } else if (m.bl != null) {
          buyEl.textContent = fmtPct((q.px / m.bl - 1) * 100);
          buyEl.style.color = colorOf(q.px - m.bl);
        } else {
          buyEl.textContent = '—';
        }
      }
      var stopEl = document.getElementById('asl-stop');
      if (stopEl) {
        if (m.sl != null) {
          if (q.px <= m.sl) { stopEl.textContent = '已破止损'; stopEl.style.color = '#dc2626'; }
          else { stopEl.textContent = fmtPct((m.sl / q.px - 1) * 100); stopEl.style.color = '#475569'; }
        } else { stopEl.textContent = '—'; }
      }
      var tpEl = document.getElementById('asl-target');
      if (tpEl) {
        if (m.tp != null) {
          if (q.px >= m.tp) { tpEl.textContent = '已达目标'; tpEl.style.color = '#dc2626'; }
          else { tpEl.textContent = fmtPct((m.tp / q.px - 1) * 100); tpEl.style.color = '#16a34a'; }
        } else { tpEl.textContent = '—'; }
      }
      drawMinute(minutePts);
    }

    var quoteFails = 0;
    function pullQuote() {
      var sc = document.createElement('script');
      sc.charset = 'gbk';
      try { window['v_' + code] = undefined; } catch (e) {}
      sc.src = 'https://qt.gtimg.cn/q=' + encodeURIComponent(code) + '&_t=' + Date.now();
      sc.onload = function () {
        try { sc.remove(); } catch (e) {}
        var raw = window['v_' + code];
        if (!raw || typeof raw !== 'string') { quoteFails += 1; return; }
        var p = raw.split('~');
        var px = parseFloat(p[3]);
        var prev = parseFloat(p[4]);
        if (!px || px <= 0 || !isFinite(px)) { quoteFails += 1; return; }
        var chg = parseFloat(p[32]);
        if (!isFinite(chg)) chg = prev > 0 ? (px - prev) / prev * 100 : 0;
        quoteFails = 0;
        var dot = document.getElementById('asl-dot');
        if (dot) dot.style.background = '#16a34a';
        updateQuote({ px: px, prev: prev, chg: chg, time: p[30] || '' });
      };
      sc.onerror = function () {
        try { sc.remove(); } catch (e) {}
        quoteFails += 1;
        if (quoteFails >= 2) setStatus('实时行情暂不可用（保留历史分析基准 ' + (m.d || '—') + '）');
      };
      document.head.appendChild(sc);
    }

    function drawMinute(pts) {
      var cv = document.getElementById('asl-chart');
      if (!cv) return;
      var ctx = cv.getContext('2d');
      var W = cv.width, H = cv.height;
      ctx.clearRect(0, 0, W, H);
      ctx.fillStyle = '#f8fafc';
      ctx.fillRect(0, 0, W, H);
      if (!pts || !pts.length) {
        ctx.fillStyle = '#94a3b8';
        ctx.font = '22px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('暂无分时数据', W / 2, H / 2 + 8);
        return;
      }
      var prev = quote && quote.prev ? quote.prev : (m.bp || pts[0].px);
      var vals = pts.map(function (p) { return p.px; });
      if (prev) vals.push(prev);
      var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
      if (mx - mn < Math.max(prev * 0.002, 0.01)) {
        var pad0 = Math.max(prev * 0.002, 0.01);
        mn -= pad0; mx += pad0;
      } else {
        var pad = (mx - mn) * 0.08;
        mn -= pad; mx += pad;
      }
      var X = function (i) { return 38 + (pts.length > 1 ? i * (W - 48) / (pts.length - 1) : (W - 48) / 2); };
      var Y = function (v) { return 12 + (mx - v) / (mx - mn) * (H - 34); };

      ctx.strokeStyle = '#e2e8f0';
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(34, 10); ctx.lineTo(34, H - 20); ctx.lineTo(W - 8, H - 20); ctx.stroke();
      var yp = Y(prev);
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = '#94a3b8';
      ctx.beginPath(); ctx.moveTo(34, yp); ctx.lineTo(W - 8, yp); ctx.stroke();
      ctx.setLineDash([]);

      var last = pts[pts.length - 1].px;
      var main = last >= prev ? '#dc2626' : '#16a34a';
      ctx.beginPath();
      pts.forEach(function (p, i) {
        if (i === 0) ctx.moveTo(X(i), Y(p.px)); else ctx.lineTo(X(i), Y(p.px));
      });
      ctx.strokeStyle = main;
      ctx.lineWidth = 2.2;
      ctx.stroke();

      var hasAvg = false;
      ctx.beginPath();
      pts.forEach(function (p, i) {
        if (p.avg == null) return;
        if (!hasAvg) { ctx.moveTo(X(i), Y(p.avg)); hasAvg = true; }
        else ctx.lineTo(X(i), Y(p.avg));
      });
      if (hasAvg) {
        ctx.strokeStyle = '#f59e0b';
        ctx.lineWidth = 1.4;
        ctx.stroke();
      }

      ctx.fillStyle = '#64748b';
      ctx.font = '16px sans-serif';
      ctx.textAlign = 'left';
      ctx.fillText(mx.toFixed(2), 4, 16);
      ctx.fillText(mn.toFixed(2), 4, H - 8);
      ctx.fillStyle = '#94a3b8';
      ctx.textAlign = 'left';
      ctx.fillText('昨收 ' + prev.toFixed(2), 42, 16);
      ctx.textAlign = 'right';
      ctx.fillText(String(pts[pts.length - 1].t || ''), W - 10, H - 4);
    }

    function pullMinute() {
      var sc = document.createElement('script');
      sc.charset = 'utf-8';
      window.__as_min_data = null;
      sc.src = 'https://web.ifzq.gtimg.cn/appstock/app/minute/query?code=' + encodeURIComponent(code) + '&_var=__as_min_data&_t=' + Date.now();
      sc.onload = function () {
        try { sc.remove(); } catch (e) {}
        var res = window.__as_min_data;
        var box = res && res.data && res.data[code];
        var rows = box && box.data && box.data.data;
        if (!rows || !rows.length) { minutePts = []; drawMinute([]); return; }
        var pts = [];
        for (var i = 0; i < rows.length; i++) {
          var a = String(rows[i]).split(' ');
          var px = parseFloat(a[1]);
          if (!isFinite(px)) continue;
          var vol = parseFloat(a[2] || '0');
          var amt = parseFloat(a[3] || '0');
          var avg = null;
          if (amt > 0 && vol > 0) {
            var v = vol * (m.m === 'A' ? 100 : 1);
            var x = amt / v;
            if (isFinite(x) && x > px * 0.7 && x < px * 1.3) avg = x;
          }
          pts.push({ t: a[0] || '', px: px, avg: avg });
        }
        minutePts = pts;
        drawMinute(minutePts);
      };
      sc.onerror = function () { try { sc.remove(); } catch (e) {} };
      document.head.appendChild(sc);
    }

    function tickQuote() {
      if (!document.hidden) pullQuote();
      window.setTimeout(tickQuote, 6000);
    }
    function tickMinute() {
      if (!document.hidden) pullMinute();
      window.setTimeout(tickMinute, 15000);
    }
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) { pullQuote(); pullMinute(); }
    });
    pullQuote();
    pullMinute();
    window.setTimeout(tickQuote, 6000);
    window.setTimeout(tickMinute, 15000);
  }

  fetch('../assets/live_report_meta.json')
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (meta) { if (meta) init(meta); })
    .catch(function () {});
})();
