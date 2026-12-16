"""AlphaScope「云端完整研报」页面。

纯静态前端 + GitHub Actions 云端流水线：
用户在网页输入任意 A 股 / 港股 / 美股代码或名称，点击生成后会打开预填好的 GitHub Issue；
仓库里的 ``.github/workflows/cloud-research.yml`` 检测到 Issue 后，在 GitHub 云端运行
``research.py`` 生成完整研报 + 重建门户并推送上线，完成后自动评论研报链接并关闭 Issue。
本页面轮询 GitHub 公开 API，自动展示进度与最终研报链接，不需要用户本地运行任何程序。
"""

from __future__ import annotations


def render_cloud_report_page() -> str:
    return r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>云端完整研报 · AlphaScope</title>
<style>
:root{
  --bg:#f4f7fb; --surface:#ffffff; --surface-2:#f1f5f9; --line:#e2e8f0;
  --ink:#0f172a; --ink-2:#334155; --muted:#64748b; --brand:#2563eb; --brand-2:#1d4ed8;
  --ok:#16a34a; --ok-bg:rgba(22,163,74,.12); --warn:#d97706; --warn-bg:rgba(217,119,6,.12);
  --bad:#dc2626; --bad-bg:rgba(220,38,38,.10); --shadow:0 10px 34px rgba(15,23,42,.08);
}
*{box-sizing:border-box;}
body{margin:0;background:radial-gradient(1200px 500px at 50% -160px,#dbeafe 0%,rgba(219,234,254,0) 70%),var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.65;}
a{color:var(--brand);}
.topbar{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.88);backdrop-filter:blur(10px);border-bottom:1px solid var(--line);}
.topbar-in{max-width:1040px;margin:0 auto;height:58px;padding:0 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;}
.brand{display:flex;align-items:center;gap:9px;font-weight:800;font-size:17px;color:var(--ink);text-decoration:none;}
.logo-mark{width:28px;height:28px;border-radius:8px;background:linear-gradient(135deg,#2563eb,#0ea5e9);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-weight:900;font-size:15px;}
.back{font-size:13px;font-weight:700;text-decoration:none;padding:7px 12px;border-radius:9px;border:1px solid var(--line);background:var(--surface);color:var(--ink-2);}
.back:hover{border-color:var(--brand);color:var(--brand);}
.wrap{max-width:1040px;margin:0 auto;padding:30px 18px 54px;}
.hero{text-align:center;margin:8px 0 24px;}
.hero .badge{display:inline-flex;align-items:center;gap:6px;background:rgba(37,99,235,.10);color:var(--brand-2);font-size:12px;font-weight:800;letter-spacing:.03em;padding:5px 12px;border-radius:999px;border:1px solid rgba(37,99,235,.18);}
.hero h1{margin:12px 0 8px;font-size:clamp(24px,4vw,36px);letter-spacing:-.02em;line-height:1.25;}
.hero p{margin:0 auto;max-width:720px;color:var(--muted);font-size:14.5px;}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);padding:22px;margin-top:18px;}
.form-row{display:flex;gap:10px;flex-wrap:wrap;}
#q{flex:1;min-width:220px;height:50px;border:1.5px solid var(--line);border-radius:12px;padding:0 16px;font-family:inherit;font-size:16px;font-weight:700;color:var(--ink);outline:none;background:var(--surface);}
#q:focus{border-color:var(--brand);box-shadow:0 0 0 4px rgba(37,99,235,.12);}
#go{height:50px;border:none;border-radius:12px;padding:0 22px;background:linear-gradient(135deg,#2563eb,#1d4ed8);color:#fff;font-family:inherit;font-size:15px;font-weight:800;cursor:pointer;box-shadow:0 8px 20px rgba(37,99,235,.25);white-space:nowrap;}
#go:hover{filter:brightness(1.05);} #go:disabled{opacity:.55;cursor:not-allowed;box-shadow:none;}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:center;}
.chips span{font-size:12px;color:var(--muted);}
.chip{border:1px solid var(--line);background:var(--surface-2);color:var(--ink-2);border-radius:999px;padding:5px 11px;font-family:inherit;font-size:12.5px;font-weight:700;cursor:pointer;}
.chip:hover{border-color:var(--brand);color:var(--brand);background:rgba(37,99,235,.07);}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:18px;}
.step{background:var(--surface-2);border:1px solid var(--line);border-radius:12px;padding:12px 13px;font-size:12.5px;color:var(--ink-2);}
.step b{display:flex;align-items:center;gap:6px;margin-bottom:4px;font-size:13px;color:var(--ink);}
.step i{font-style:normal;width:21px;height:21px;border-radius:50%;background:var(--brand);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;flex:none;}
.status-panel{margin-top:18px;border-radius:14px;border:1px solid var(--line);background:var(--surface);padding:16px 17px;display:none;}
.status-panel.on{display:block;}
.status-head{display:flex;align-items:center;gap:10px;font-weight:800;font-size:15px;}
.spinner{width:17px;height:17px;border:2.5px solid rgba(37,99,235,.20);border-top-color:var(--brand);border-radius:50%;display:inline-block;animation:spin .85s linear infinite;flex:none;}
@keyframes spin{to{transform:rotate(360deg);}}
.status-body{margin-top:10px;color:var(--ink-2);font-size:13.5px;line-height:1.85;}
.status-body .hint{color:var(--muted);font-size:12.5px;}
.status-body .row{display:flex;flex-wrap:wrap;gap:10px;margin-top:13px;align-items:center;}
.btn{display:inline-flex;align-items:center;gap:6px;border-radius:10px;padding:9px 15px;font-size:13.5px;font-weight:800;text-decoration:none;cursor:pointer;border:1px solid var(--line);background:var(--surface);color:var(--ink-2);font-family:inherit;}
.btn:hover{border-color:var(--brand);color:var(--brand);}
.btn.primary{background:var(--brand);border-color:var(--brand);color:#fff;box-shadow:0 6px 16px rgba(37,99,235,.22);}
.btn.primary:hover{background:var(--brand-2);color:#fff;}
.btn.ghost{background:transparent;}
.status-panel.ok{border-color:rgba(22,163,74,.35);background:linear-gradient(180deg,rgba(22,163,74,.07),#fff);}
.status-panel.err{border-color:rgba(220,38,38,.35);background:linear-gradient(180deg,rgba(220,38,38,.06),#fff);}
.pill{font-size:11px;font-weight:800;border-radius:999px;padding:2px 8px;background:var(--warn-bg);color:var(--warn);}
.pill.ok{background:var(--ok-bg);color:var(--ok);}
.pill.err{background:var(--bad-bg);color:var(--bad);}
.note{margin-top:18px;padding:12px 14px;border-radius:12px;background:var(--surface-2);border:1px dashed var(--line);color:var(--muted);font-size:12.5px;line-height:1.8;}
.note b{color:var(--ink-2);}
.foot{text-align:center;color:var(--muted);font-size:12px;margin-top:22px;}
@media(max-width:720px){
  .steps{grid-template-columns:1fr;}
  .panel{padding:16px;}
  #go{width:100%;}
  .topbar-in{height:52px;padding:0 12px;}
  .wrap{padding:20px 12px 42px;}
}
</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-in">
    <a class="brand" href="index.html"><span class="logo-mark">A</span>AlphaScope <span style="font-weight:500;color:var(--muted);font-size:12px;">云端完整研报</span></a>
    <a class="back" href="index.html">← 返回投研门户</a>
  </div>
</header>

<main class="wrap">
  <section class="hero">
    <span class="badge">☁️ 云端生成 · 无需本地运行</span>
    <h1>任意股票，云端生成完整研报</h1>
    <p>输入 A 股 / 港股 / 美股代码或名称，云端自动抓取实时行情、财务指标、技术面与多视角评分，生成完整研报并更新到 AlphaScope 门户。</p>
  </section>

  <section class="panel">
    <div class="form-row">
      <input id="q" type="search" autocomplete="off" spellcheck="false" list="cloud-suggest" placeholder="输入股票代码或名称，如 600519、贵州茅台、00700、AAPL" />
      <datalist id="cloud-suggest">
        <option value="600519">贵州茅台</option>
        <option value="600036">招商银行</option>
        <option value="600938">中国海油</option>
        <option value="601818">光大银行</option>
        <option value="601658">邮储银行</option>
        <option value="00700">腾讯控股</option>
        <option value="AAPL">苹果 Apple</option>
      </datalist>
      <button id="go" type="button">☁️ 生成完整研报</button>
    </div>
    <div class="chips" id="chips">
      <span>快速选择：</span>
      <button class="chip" data-v="600519">贵州茅台</button>
      <button class="chip" data-v="600036">招商银行</button>
      <button class="chip" data-v="600938">中国海油</button>
      <button class="chip" data-v="601818">光大银行</button>
      <button class="chip" data-v="601658">邮储银行</button>
      <button class="chip" data-v="00700">腾讯控股</button>
      <button class="chip" data-v="NVDA">英伟达</button>
    </div>

    <div class="steps">
      <div class="step"><b><i>1</i>提交云端任务</b>点击生成后打开预填好的 GitHub 任务页，点一次绿色「Create issue / 创建 Issue」即可提交。</div>
      <div class="step"><b><i>2</i>GitHub 云端计算</b>GitHub Actions 自动运行 AlphaScope 调研引擎与建站脚本，约 1–4 分钟完成。</div>
      <div class="step"><b><i>3</i>自动打开研报</b>完成后本页自动出现「打开完整研报」按钮，同时研报也会更新到门户。</div>
    </div>
  </section>

  <section id="status" class="status-panel" aria-live="polite"></section>

  <div class="note">
    <b>说明：</b>这是一个纯云端任务队列：计算全部在 GitHub Actions 上完成，不需要你的电脑开机。提交任务使用你自己的 GitHub 账号（wy2131956517）；如果浏览器未登录 GitHub，会先要求登录。
    首次运行需要安装 Python 依赖，可能稍慢（约 3–5 分钟）；之后通常 1–3 分钟即可生成。完成后 GitHub 也会给你发送 Issue 通知。
  </div>

  <div class="foot">
    也可以直接前往 <a href="https://github.com/wy2131956517/alphascope-stock-research/actions/workflows/cloud-research.yml" target="_blank" rel="noopener">GitHub Actions 页面</a> 查看全部云端任务记录 ·
    <a href="index.html">返回 AlphaScope</a>
  </div>
</main>

<script>
(function(){
  var REPO = 'wy2131956517/alphascope-stock-research';
  var PAGES_SITE = 'https://wy2131956517.github.io/alphascope-stock-research';
  var ISSUE_NEW = 'https://github.com/' + REPO + '/issues/new';
  var ACTIONS_PAGE = 'https://github.com/' + REPO + '/actions/workflows/cloud-research.yml';
  var API = 'https://api.github.com/repos/' + REPO;
  var MARKER = 'alphascope-cloud-research';
  var STORE_KEY = 'alphascope_cloud_job_v1';

  var $q = document.getElementById('q');
  var $go = document.getElementById('go');
  var $status = document.getElementById('status');
  var pollTimer = null;
  var pollBusy = false;

  var state = {
    target: '',
    startTs: 0,
    issueNumber: null,
    issueUrl: '',
    status: 'idle', // idle | waiting_issue | submitted | success | failed
    reportUrl: '',
    failMsg: '',
    updatedAt: 0
  };

  function nowSec(){ return Math.floor(Date.now() / 1000); }
  function esc(s){ return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  function normalizeTarget(raw){
    var t = String(raw == null ? '' : raw).trim();
    if (!t) return '';
    var m = t.match(/^(?:sh|sz|bj)(\d{6})$/i);
    if (m) return m[1];
    m = t.match(/^(\d{6})\.(?:sh|sz|bj)$/i);
    if (m) return m[1];
    m = t.match(/^hk(\d{1,5})$/i);
    if (m) return ('00000' + m[1]).slice(-5);
    m = t.match(/^(\d{1,5})\.hk$/i);
    if (m) return ('00000' + m[1]).slice(-5);
    return t;
  }
  function validTarget(t){
    return /^[0-9A-Za-z.\u4e00-\u9fa5]{1,20}$/.test(t);
  }
  function issueTitle(t){ return '[云端研报] ' + t; }
  function issueBody(t){
    return '<!-- ' + MARKER + ' -->\n'
      + '股票: ' + t + '\n\n'
      + '来源：AlphaScope 网页「云端完整研报」\n'
      + '提交时间：' + new Date().toLocaleString('zh-CN') + '\n'
      + '请保持本 Issue 打开，GitHub Actions 会自动生成完整研报并在回复链接后关闭。';
  }
  function issueUrlFor(t){
    return ISSUE_NEW
      + '?title=' + encodeURIComponent(issueTitle(t))
      + '&body=' + encodeURIComponent(issueBody(t));
  }

  function saveState(){
    state.updatedAt = nowSec();
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch(e) {}
  }
  function loadState(){
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (!raw) return false;
      var s = JSON.parse(raw);
      if (!s || typeof s !== 'object') return false;
      if (typeof s.startTs !== 'number' || !s.startTs) return false;
      if (nowSec() - s.startTs > 1800) return false; // 30 分钟以前的任务不再恢复
      if (!s.target || !validTarget(s.target)) return false;
      state = Object.assign(state, s);
      return true;
    } catch(e) { return false; }
  }

  function clearPoll(){ if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; } }

  function render(){
    if (state.status === 'idle') {
      $status.className = 'status-panel';
      $status.innerHTML = '';
      return;
    }
    var cls = 'status-panel on';
    if (state.status === 'success') cls += ' ok';
    if (state.status === 'failed') cls += ' err';
    $status.className = cls;

    var html = '';
    if (state.status === 'waiting_issue') {
      html += '<div class="status-head"><span class="spinner"></span>等待你在 GitHub 提交云端任务 <span class="pill">第 1 步</span></div>';
      html += '<div class="status-body">';
      html += '已打开 GitHub 预填任务页：<b>' + esc(issueTitle(state.target)) + '</b>。<br>';
      html += '请在 GitHub 页面底部点击绿色按钮 <b>Create issue / 创建 Issue</b>（如果浏览器未登录 GitHub，请先登录账号 <b>wy2131956517</b>）。提交后本页会自动识别并进入生成进度。';
      html += '<div class="row">';
      html += '<a class="btn primary" href="' + esc(state.issueUrl || issueUrlFor(state.target)) + '" target="_blank" rel="noopener">↗ 打开 GitHub 任务页</a>';
      html += '<button class="btn" type="button" id="btn-check">🔄 我已提交，立即检查</button>';
      html += '</div>';
      html += '<div class="hint" style="margin-top:8px;">提交前请确认任务页中的股票是 <b>' + esc(state.target) + '</b>；若填错，直接修改输入框重新点「生成完整研报」即可。</div>';
      html += '</div>';
    } else if (state.status === 'submitted') {
      html += '<div class="status-head"><span class="spinner"></span>云端已接单，正在生成完整研报… <span class="pill">第 2 步</span></div>';
      html += '<div class="status-body">';
      html += '任务 <b>#' + esc(state.issueNumber) + '</b> 已提交给 GitHub Actions，目标：<b>' + esc(state.target) + '</b>。<br>';
      html += '正在安装/启动环境、抓取实时行情与财务数据、运行评分引擎并重建门户页面。通常 1–4 分钟，首次可能 3–5 分钟；请保持本页打开，完成后会自动显示研报入口。';
      html += '<div class="row">';
      if (state.issueUrl) html += '<a class="btn" href="' + esc(state.issueUrl) + '" target="_blank" rel="noopener">查看任务 Issue #' + esc(state.issueNumber) + '</a>';
      html += '<a class="btn ghost" href="' + ACTIONS_PAGE + '" target="_blank" rel="noopener">查看 Actions 运行日志</a>';
      html += '</div>';
      html += '</div>';
    } else if (state.status === 'success') {
      html += '<div class="status-head">🎉 完整研报已生成并上线 <span class="pill ok">第 3 步完成</span></div>';
      html += '<div class="status-body">';
      html += '标的：<b>' + esc(state.target) + '</b>' + (state.issueNumber ? ' · 云端任务 #' + esc(state.issueNumber) : '') + '<br>';
      html += '研报已经更新到 AlphaScope 门户，可以直接打开查看完整内容（估值、技术面、三视角评分、建仓与做 T 计划等）。';
      html += '<div class="row">';
      html += '<a class="btn primary" href="' + esc(state.reportUrl || (PAGES_SITE + '/index.html')) + '" target="_blank" rel="noopener">📄 打开完整研报 →</a>';
      html += '<a class="btn" href="' + esc(PAGES_SITE + '/index.html') + '">返回投研门户</a>';
      if (state.issueUrl) html += '<a class="btn ghost" href="' + esc(state.issueUrl) + '" target="_blank" rel="noopener">查看云端任务记录</a>';
      html += '</div>';
      html += '<div class="hint" style="margin-top:9px;">如果研报链接短暂显示 404，是 GitHub Pages 正在部署，通常 30–60 秒后刷新即可。</div>';
      html += '</div>';
    } else if (state.status === 'failed') {
      html += '<div class="status-head">❌ 云端生成失败 <span class="pill err">需要重试</span></div>';
      html += '<div class="status-body">';
      html += '目标 <b>' + esc(state.target) + '</b> 的云端任务没有成功完成。' + (state.failMsg ? '<br>' + esc(state.failMsg) : '');
      html += '<div class="row">';
      html += '<button class="btn primary" type="button" id="btn-retry">重新提交云端任务</button>';
      if (state.issueUrl) html += '<a class="btn" href="' + esc(state.issueUrl) + '" target="_blank" rel="noopener">查看任务 Issue</a>';
      html += '<a class="btn ghost" href="' + ACTIONS_PAGE + '" target="_blank" rel="noopener">查看 Actions 日志</a>';
      html += '</div>';
      html += '<div class="hint" style="margin-top:8px;">常见原因：目标代码无法识别、数据源暂时不可达、或 GitHub Actions 首次安装依赖超时。可稍后重试。</div>';
      html += '</div>';
    }
    $status.innerHTML = html;
    var btnCheck = document.getElementById('btn-check');
    if (btnCheck) btnCheck.addEventListener('click', function(){ pollList(true); });
    var btnRetry = document.getElementById('btn-retry');
    if (btnRetry) btnRetry.addEventListener('click', function(){ submit(true); });
  }

  function schedule(fn, ms){
    clearPoll();
    pollTimer = setTimeout(fn, ms);
  }

  function fetchJson(url){
    return fetch(url + (url.indexOf('?') >= 0 ? '&' : '?') + 'ts=' + Date.now(), {
      headers: { 'Accept': 'application/vnd.github+json' },
      cache: 'no-store'
    }).then(function(r){
      if (r.status === 403) {
        var err = new Error('rate_limited');
        err.rateLimited = true;
        throw err;
      }
      if (!r.ok) throw new Error('http_' + r.status);
      return r.json();
    });
  }

  function pollList(manual){
    if (state.status !== 'waiting_issue') return;
    if (pollBusy) return;
    pollBusy = true;
    fetchJson(API + '/issues?state=all&sort=created&direction=desc&per_page=30')
      .then(function(list){
        pollBusy = false;
        if (!Array.isArray(list)) { schedule(function(){ pollList(false); }, 10000); return; }
        var title = issueTitle(state.target);
        var found = null;
        for (var i = 0; i < list.length; i++) {
          var it = list[i];
          if (!it || it.pull_request) continue;
          if (it.title !== title) continue;
          if (String(it.body || '').indexOf(MARKER) < 0) continue;
          var created = Date.parse(it.created_at) / 1000;
          if (created && created < state.startTs - 300) continue;
          found = it; break;
        }
        if (found) {
          state.issueNumber = found.number;
          state.issueUrl = found.html_url || ('https://github.com/' + REPO + '/issues/' + found.number);
          state.status = 'submitted';
          saveState();
          render();
          pollIssue();
          return;
        }
        if (manual) {
          var hint = document.createElement('div');
          hint.style.cssText = 'margin-top:10px;color:#d97706;font-size:12.5px;font-weight:700;';
          hint.textContent = '还没有检测到你提交的任务。请确认已在 GitHub 新标签页点击绿色「Create issue / 创建 Issue」。';
          var bodyEl = $status.querySelector('.status-body');
          if (bodyEl) {
            var old = bodyEl.querySelector('.manual-hint'); if (old) old.remove();
            hint.className = 'manual-hint'; bodyEl.appendChild(hint);
          }
        }
        schedule(function(){ pollList(false); }, 8000);
      })
      .catch(function(err){
        pollBusy = false;
        if (err && err.rateLimited) {
          var bodyEl = $status.querySelector('.status-body');
          if (bodyEl && !bodyEl.querySelector('.rate-hint')) {
            var d = document.createElement('div');
            d.className = 'rate-hint';
            d.style.cssText = 'margin-top:10px;color:#d97706;font-size:12.5px;';
            d.innerHTML = 'GitHub 公开接口暂时限流，自动检测会放慢；你仍可以直接 <a href="' + ACTIONS_PAGE + '" target="_blank" rel="noopener">打开 Actions 页面</a> 或稍等自动重试。';
            bodyEl.appendChild(d);
          }
        }
        schedule(function(){ pollList(false); }, 15000);
      });
  }

  function extractReportUrl(text){
    var m = String(text || '').match(/https:\/\/wy2131956517\.github\.io\/alphascope-stock-research\/reports\/[^\s)<>"']+\.html/);
    return m ? m[0] : '';
  }

  function pollIssue(){
    if (state.status !== 'submitted' || !state.issueNumber) return;
    if (pollBusy) return;
    pollBusy = true;
    var num = state.issueNumber;
    fetchJson(API + '/issues/' + num)
      .then(function(it){
        if (!it) throw new Error('empty');
        if (it.state === 'closed') {
          return fetchJson(API + '/issues/' + num + '/comments?per_page=50').then(function(comments){
            pollBusy = false;
            var reportUrl = '', failText = '';
            (comments || []).forEach(function(c){
              var b = String(c.body || '');
              var u = extractReportUrl(b);
              if (u) reportUrl = u;
              if (b.indexOf('云端完整研报生成失败') >= 0 || b.indexOf('云端生成失败') >= 0) failText = '云端任务运行失败，请查看 Actions 日志排查。';
            });
            if (reportUrl) {
              state.status = 'success';
              state.reportUrl = reportUrl;
              saveState(); render(); clearPoll(); return;
            }
            if (failText) {
              state.status = 'failed'; state.failMsg = failText;
              saveState(); render(); clearPoll(); return;
            }
            state.status = 'failed'; state.failMsg = '任务已关闭，但没有读取到研报链接。请查看任务 Issue 或 Actions 日志。';
            saveState(); render(); clearPoll();
          });
        }
        pollBusy = false;
        schedule(pollIssue, 10000);
      })
      .catch(function(err){
        pollBusy = false;
        schedule(pollIssue, 20000);
      });
  }

  function submit(retry){
    var t = normalizeTarget($q.value);
    if (!t) { $q.focus(); return; }
    if (!validTarget(t)) {
      alert('股票代码或名称格式不正确，请输入 6 位 A 股代码、5 位港股代码、美股代码或中文名称（最多 20 个字符）。');
      return;
    }
    clearPoll();
    state = { target: t, startTs: nowSec(), issueNumber: null, issueUrl: issueUrlFor(t), status: 'waiting_issue', reportUrl: '', failMsg: '', updatedAt: nowSec() };
    saveState();
    render();
    var url = state.issueUrl;
    var w = null;
    try { w = window.open(url, '_blank', 'noopener'); } catch(e) {}
    if (!w) { try { location.href = url; return; } catch(e) {} }
    // 开始轮询检测 Issue 是否创建
    schedule(function(){ pollList(false); }, 2500);
  }

  $go.addEventListener('click', function(){ submit(false); });
  $q.addEventListener('keydown', function(e){ if (e.key === 'Enter') { e.preventDefault(); submit(false); } });
  document.querySelectorAll('.chip').forEach(function(b){
    b.addEventListener('click', function(){ $q.value = b.getAttribute('data-v') || ''; $q.focus(); });
  });

  // 深链 ?q=600519 预填
  try {
    var sp = new URLSearchParams(location.search);
    var q0 = normalizeTarget(sp.get('q') || sp.get('target') || '');
    if (q0) $q.value = q0;
  } catch(e) {}

  // 恢复 30 分钟内未完成/刚完成的任务
  if (loadState()) {
    $q.value = state.target || $q.value;
    render();
    if (state.status === 'waiting_issue') schedule(function(){ pollList(false); }, 1000);
    else if (state.status === 'submitted') schedule(pollIssue, 1000);
  }
})();
</script>
</body>
</html>
"""