# -*- coding: utf-8 -*-
"""AI 建仓测算器页面（build_plan.html）。

纯静态页面：所有数值计算由前端 JS 完成（同一套规则、可复用、每只股票单独一份方案）；
大模型仅做两件事：把自然语言解析成参数（解析后仍由本地代码匹配与计算）、把计算结果解释成大白话。
密钥只保存在用户本机浏览器 localStorage，不写入仓库。
"""

from __future__ import annotations

import json
from html import escape as _esc
from typing import Any, Dict

from .sector_site import _header, _page

_BP_CSS = r"""
.bp-wrap{max-width:1120px;margin:0 auto;padding:14px 14px 64px;}
.bp-hero{background:linear-gradient(135deg,#0f3d7a 0%,#0e7490 100%);color:#fff;border-radius:18px;padding:20px 20px 18px;box-shadow:0 12px 32px rgba(15,61,122,.22);}
.bp-h1{font-size:26px;font-weight:900;letter-spacing:-.01em;line-height:1.25;}
.bp-sub{font-size:13px;line-height:1.7;opacity:.94;margin-top:6px;}
.bp-nl-box{margin-top:14px;background:#fff;border-radius:14px;padding:12px;color:#0f172a;}
.bp-nl-box label{display:block;font-size:13px;font-weight:800;margin-bottom:6px;color:#1e3a8a;}
.bp-nl-box textarea{width:100%;box-sizing:border-box;border:2px solid #bfdbfe;border-radius:10px;padding:10px 12px;font-size:16px;line-height:1.6;font-family:inherit;color:#0f172a;resize:vertical;min-height:62px;}
.bp-nl-box textarea:focus{outline:none;border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.15);}
.bp-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;align-items:center;}
.bp-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:44px;padding:10px 16px;border-radius:10px;border:1px solid #cbd5e1;background:#fff;color:#0f172a;font-family:inherit;font-size:14px;font-weight:800;cursor:pointer;text-decoration:none;box-sizing:border-box;}
.bp-btn:hover{filter:brightness(.97);}
.bp-btn.primary{background:#2563eb;border-color:#2563eb;color:#fff;}
.bp-btn.voice{background:#fff7ed;border-color:#fdba74;color:#9a3412;}
.bp-btn.voice.on{background:#ef4444;border-color:#ef4444;color:#fff;animation:bpPulse 1s infinite;}
@keyframes bpPulse{0%,100%{box-shadow:0 0 0 0 rgba(239,68,68,.4)}50%{box-shadow:0 0 0 7px rgba(239,68,68,0)}}
.bp-btn.ghost{background:#f8fafc;color:#475569;}
.bp-btn.small{min-height:36px;padding:6px 12px;font-size:12.5px;}
.bp-hint{font-size:12px;color:#64748b;line-height:1.6;margin-top:6px;}
.bp-hero .bp-hint{color:#475569;}
.bp-examples{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;align-items:center;font-size:12px;opacity:.96;}
.bp-examples button{border:1px solid rgba(255,255,255,.5);background:rgba(255,255,255,.14);color:#fff;border-radius:999px;padding:5px 10px;font-family:inherit;font-size:12px;cursor:pointer;}
.bp-examples button:hover{background:rgba(255,255,255,.28);}
.bp-sec{background:var(--surface,#fff);border:1px solid var(--line,#e2e8f0);border-radius:14px;padding:14px 16px;margin-top:14px;box-shadow:0 2px 8px rgba(15,23,42,.03);}
.bp-sec h3{font-size:16px;font-weight:900;margin:0 0 10px;}
.bp-search-card{background:#fff;border:2px solid #bfdbfe;border-radius:14px;padding:12px 14px;margin-top:12px;}
.bp-search-card label{display:block;font-size:14px;font-weight:900;color:#1e3a8a;margin-bottom:6px;}
.bp-search-row{display:flex;gap:8px;}
.bp-search-row input{flex:1;min-width:0;box-sizing:border-box;border:2px solid #cbd5e1;border-radius:10px;padding:11px 12px;font-size:16px;font-family:inherit;color:#0f172a;background:#fff;}
.bp-search-row input:focus{outline:none;border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.15);}
.bp-suggest{display:none;margin-top:6px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;background:#fff;}
.bp-suggest.on{display:block;}
.bp-sg-row{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:11px 12px;border-bottom:1px solid #f1f5f9;cursor:pointer;font-size:14px;}
.bp-sg-row:last-child{border-bottom:none;}
.bp-sg-row:hover{background:#eff6ff;}
.bp-sg-row b{font-weight:800;}
.bp-sg-row span{font-size:12px;color:#64748b;}
.bp-quick{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px;align-items:center;font-size:12px;color:#64748b;}
.bp-quick button{border:1px solid #e2e8f0;background:#f8fafc;color:#334155;border-radius:999px;padding:7px 12px;font-family:inherit;font-size:12.5px;font-weight:700;cursor:pointer;min-height:36px;}
.bp-quick button:hover{background:#eff6ff;border-color:#93c5fd;color:#1d4ed8;}
.bp-tabs{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;}
.bp-tab{display:inline-flex;align-items:center;gap:7px;min-height:44px;padding:8px 14px;border-radius:11px;border:1px solid #cbd5e1;background:#fff;color:#334155;font-family:inherit;font-size:14px;font-weight:800;cursor:pointer;}
.bp-tab.on{background:#0f766e;border-color:#0f766e;color:#fff;}
.bp-tab .x{border:none;background:transparent;color:inherit;opacity:.65;font-size:15px;cursor:pointer;padding:0 0 0 3px;}
.bp-total{font-size:12.5px;color:#475569;margin-top:8px;line-height:1.7;}
.bp-empty{background:#fffbeb;border:1px solid #fde68a;color:#92400e;border-radius:12px;padding:14px;margin-top:14px;font-size:13px;line-height:1.7;}
.bp-stock-head{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start;}
.bp-stock-name{font-size:21px;font-weight:900;}
.bp-stock-meta{font-size:12.5px;color:#64748b;line-height:1.75;margin-top:4px;}
.bp-price{text-align:right;font-size:22px;font-weight:900;font-variant-numeric:tabular-nums;}
.bp-price small{font-size:12px;color:#64748b;font-weight:600;}
.bp-up{color:#dc2626;}
.bp-down{color:#16a34a;}
.bp-pill{display:inline-block;font-size:11.5px;font-weight:800;padding:2px 8px;border-radius:999px;background:#eff6ff;color:#1d4ed8;margin-left:4px;}
.bp-pill.warn{background:#fef3c7;color:#92400e;}
.bp-pill.bad{background:#fee2e2;color:#b91c1c;}
.bp-pill.ok{background:#dcfce7;color:#166534;}
.bp-form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px;}
.bp-field label{display:block;font-size:12px;font-weight:800;color:#475569;margin-bottom:4px;line-height:1.4;}
.bp-field input,.bp-field select{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:9px 10px;font-size:15px;font-family:inherit;color:#0f172a;background:#fff;min-height:42px;}
.bp-field input:focus,.bp-field select:focus{outline:none;border-color:#2563eb;box-shadow:0 0 0 2px rgba(37,99,235,.15);}
.bp-fchecks{display:flex;flex-wrap:wrap;gap:8px 16px;margin-top:10px;}
.bp-check{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:700;color:#334155;cursor:pointer;min-height:32px;}
.bp-check input{width:18px;height:18px;accent-color:#2563eb;}
.bp-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:10px;margin-top:14px;}
.bp-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:12px 13px;border-left:4px solid #2563eb;}
.bp-kpi .k{font-size:12px;color:#64748b;font-weight:700;}
.bp-kpi .v{font-size:20px;font-weight:900;margin-top:3px;font-variant-numeric:tabular-nums;line-height:1.25;}
.bp-kpi .n{font-size:11.5px;color:#64748b;line-height:1.55;margin-top:4px;}
.bp-warn{background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;border-radius:11px;padding:10px 12px;font-size:12.5px;line-height:1.75;margin-top:12px;}
.bp-note{font-size:12px;color:#64748b;line-height:1.75;margin-top:8px;}
.bp-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;}
@media(max-width:760px){.bp-scroll::after{content:"← 左右滑动查看完整表格 →";display:block;font-size:11px;color:#94a3b8;text-align:center;padding:4px 0 0;}}
table.bp-t{width:100%;border-collapse:collapse;font-size:13px;min-width:640px;}
table.bp-t th{background:#f8fafc;color:#475569;font-size:12px;font-weight:800;text-align:left;padding:9px 8px;border-bottom:1px solid #e2e8f0;white-space:nowrap;}
table.bp-t td{padding:9px 8px;border-bottom:1px solid #f1f5f9;vertical-align:top;line-height:1.55;}
table.bp-t th.r,table.bp-t td.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.bp-t tr.hl td{background:#eff6ff;}
table.bp-t tr.done td{background:#f0fdf4;}
table.bp-t tr.fail td{background:#fef2f2;}
table.bp-t td b{font-weight:800;}
.bp-subhead{font-size:13px;font-weight:900;color:#334155;margin:10px 0 4px;}
.bp-tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}
.bp-tag{font-size:12px;font-weight:800;padding:4px 9px;border-radius:8px;background:#f1f5f9;color:#334155;}
.bp-tag.ok{background:#dcfce7;color:#166534;}
.bp-tag.bad{background:#fee2e2;color:#b91c1c;}
.bp-tag.warn{background:#fef3c7;color:#92400e;}
.bp-reach{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-bottom:10px;}
.bp-reach-card{border:1px solid #e2e8f0;border-radius:12px;padding:11px 12px;background:#f8fafc;}
.bp-reach-card .k{font-size:12px;color:#64748b;font-weight:700;}
.bp-reach-card .v{font-size:20px;font-weight:900;margin-top:2px;}
.bp-reach-card .n{font-size:11.5px;color:#64748b;line-height:1.55;margin-top:3px;}
.bp-scn{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 8px;}
.bp-scn button{border:1px solid #cbd5e1;background:#fff;color:#334155;border-radius:999px;padding:7px 14px;font-family:inherit;font-size:13px;font-weight:800;cursor:pointer;min-height:38px;}
.bp-scn button.on{background:#1d4ed8;border-color:#1d4ed8;color:#fff;}
.bp-steps{margin:0;padding-left:22px;font-size:13.5px;line-height:1.95;color:#1e293b;}
.bp-steps li{margin-bottom:4px;}
.bp-steps b{color:#0f172a;}
.bp-chart{width:100%;height:auto;display:block;margin-top:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;}
.bp-settings summary{cursor:pointer;font-size:14px;font-weight:900;color:#334155;}
.bp-settings[open] summary{margin-bottom:10px;}
.bp-ai-box{background:#f0f9ff;border-color:#bae6fd;}
.bp-ai-box .bp-ai-text{white-space:pre-wrap;font-size:13.5px;line-height:1.9;color:#0c4a6e;}
.bp-ai-err{color:#b91c1c;font-size:12.5px;line-height:1.7;margin-top:6px;}
.bp-charter ul{margin:0;padding-left:20px;font-size:13px;line-height:1.9;color:#334155;}
.bp-foot{font-size:12px;color:#94a3b8;line-height:1.75;margin-top:16px;text-align:center;}
.bp-two{display:grid;grid-template-columns:1fr 1fr;gap:12px;}
@media(max-width:760px){
  .bp-wrap{padding:10px 10px 60px;}
  .bp-h1{font-size:22px;}
  .bp-hero{padding:16px 13px 14px;border-radius:14px;}
  .bp-sec{padding:12px 11px;}
  .bp-price{text-align:left;font-size:20px;}
  .bp-kpi .v{font-size:18px;}
  .bp-two{grid-template-columns:1fr;}
  .bp-actions .bp-btn{flex:1 1 auto;}
  .bp-search-row{flex-direction:column;}
  .bp-search-row .bp-btn{width:100%;}
  table.bp-t{font-size:12.5px;}
}
"""

_BP_HTML = r"""
{HEADER}
<style>{CSS}</style>
<div class="bp-wrap">
  <section class="bp-hero">
    <div class="bp-h1">🧮 AI 建仓测算器</div>
    <div class="bp-sub">说一句话或填数字，自动算出：分批买入价位与股数、分红再投后的年化、多久达到 7% 目标、四条回撤红线压力测试。每只股票单独一份方案，所有参数都可以改，改完马上重算。</div>
    <div class="bp-nl-box">
      <label for="bp-nl">① 用一句话说需求（也可以直接打字）</label>
      <textarea id="bp-nl" rows="2" placeholder="例：给光大银行和邮储银行各做600万，年化7%以上，按15%/25%/50%金字塔分3批，从3.05元开始买"></textarea>
      <div class="bp-actions">
        <button type="button" class="bp-btn primary" id="bp-parse">开始测算</button>
        <button type="button" class="bp-btn voice" id="bp-voice">🎤 点这里说话</button>
        <button type="button" class="bp-btn ghost" id="bp-clear">清空</button>
        <button type="button" class="bp-btn small" id="bp-ai-parse">🤖 用 AI 解析（可选）</button>
      </div>
      <div class="bp-hint" id="bp-voice-msg">直接打字最稳；点“开始测算”会先按本地规则解析，不联网也能用。语音在华为/部分手机浏览器可能不支持，会自动提示改用键盘语音或打字。</div>
    </div>
    <div class="bp-examples">
      <span>点一下试试：</span>
      <button type="button" data-ex="给光大银行和邮储银行各做600万，年化7%以上，按15%/25%/50%金字塔分3批，从3.05元开始买，成本压到2.95元">光大+邮储 600万·金字塔</button>
      <button type="button" data-ex="给贵州茅台600万，年化7%，分5批，从1450元开始买">茅台 600万·5批</button>
      <button type="button" data-ex="给中国海油600万，目标年化7%以上，分3批">中海油 600万·3批</button>
      <button type="button" data-ex="总投资额3000万，每只不超过20%，投资光大银行和邮储银行，年化7%以上">3000万·单只20%上限</button>
    </div>
  </section>

  <section class="bp-search-card">
    <label for="bp-stock-search">🔎 搜索股票（输入名称、6 位代码或拼音首字母）</label>
    <div class="bp-search-row">
      <input id="bp-stock-search" type="search" inputmode="search" autocomplete="off" spellcheck="false" placeholder="例如：光大银行、601818、邮储银行、茅台">
      <button type="button" class="bp-btn primary" id="bp-search-btn">搜索股票</button>
    </div>
    <div class="bp-suggest" id="bp-suggest"></div>
    <div class="bp-quick" id="bp-quick">
      <span>常用：</span>
      <button type="button" data-sym="601818">光大银行</button>
      <button type="button" data-sym="601658">邮储银行</button>
      <button type="button" data-sym="600519">贵州茅台</button>
      <button type="button" data-sym="600938">中国海油</button>
      <button type="button" data-sym="600036">招商银行</button>
      <button type="button" data-sym="601398">工商银行</button>
    </div>
  </section>

  <div class="bp-tabs" id="bp-tabs"></div>
  <div class="bp-total" id="bp-total"></div>
  <div class="bp-empty" id="bp-empty">先输入一句话，或在上面搜索股票，或点一个常用股票，开始测算。</div>

  <div id="bp-main" style="display:none;">
    <section class="bp-sec" id="bp-stock-card"></section>

    <section class="bp-sec">
      <h3>② 参数（都可以改，改完自动重算）</h3>
      <div class="bp-form-grid">
        <div class="bp-field"><label for="bp-total-wan">每只投入资金（万元）</label><input id="bp-total-wan" type="number" inputmode="decimal" min="1" step="10" value="600"></div>
        <div class="bp-field"><label for="bp-target">目标年化收益（%）</label><input id="bp-target" type="number" inputmode="decimal" min="1" max="50" step="0.5" value="7"></div>
        <div class="bp-field"><label for="bp-preset">分批方式</label>
          <select id="bp-preset">
            <option value="pyramid">3 层金字塔 15% / 25% / 50%（留 10% 现金）</option>
            <option value="3">分 3 批等分（每批约 33.3%）</option>
            <option value="5">分 5 批等分（每批 20%）</option>
            <option value="10">分 10 批等分（每批 10%）</option>
          </select>
        </div>
        <div class="bp-field"><label for="bp-start">首批触发价（元）</label><input id="bp-start" type="number" inputmode="decimal" min="0.01" step="0.01"></div>
        <div class="bp-field"><label for="bp-cost">目标综合成本（元）</label><input id="bp-cost" type="number" inputmode="decimal" min="0.01" step="0.01"></div>
        <div class="bp-field"><label for="bp-dgrow">每股分红年增速（%）</label><input id="bp-dgrow" type="number" inputmode="decimal" min="0" max="30" step="0.5" value="2"></div>
        <div class="bp-field"><label for="bp-pgrow">股价年增速（基准情景 %）</label><input id="bp-pgrow" type="number" inputmode="decimal" min="-20" max="30" step="0.5" value="3"></div>
        <div class="bp-field"><label for="bp-r1">第 1 月回撤上限（%）</label><input id="bp-r1" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="1"></div>
        <div class="bp-field"><label for="bp-r2">第 2 月回撤上限（%）</label><input id="bp-r2" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="2"></div>
        <div class="bp-field"><label for="bp-r3">第 3 月回撤上限（%）</label><input id="bp-r3" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="3"></div>
        <div class="bp-field"><label for="bp-tfrac">做T单次动用底仓（%）</label><input id="bp-tfrac" type="number" inputmode="decimal" min="1" max="50" step="1" value="10"></div>
        <div class="bp-field"><label for="bp-tpm">做T次数（次/月）</label><input id="bp-tpm" type="number" inputmode="decimal" min="0" max="30" step="0.5" value="2"></div>
      </div>
      <div class="bp-fchecks">
        <label class="bp-check"><input type="checkbox" id="bp-r4" checked> 第 4 个月必须保本盈利，否则按规则终止平仓</label>
        <label class="bp-check"><input type="checkbox" id="bp-tax" checked> 持有满 1 年免 20% 红利税（首年先按 20% 扣）</label>
        <label class="bp-check"><input type="checkbox" id="bp-reinvest" checked> 分红到账次日再投同一只股票</label>
        <label class="bp-check"><input type="checkbox" id="bp-dot"> 启用底仓做T/波段（可选）</label>
      </div>
      <div class="bp-actions" style="margin-top:10px;">
        <button type="button" class="bp-btn primary" id="bp-recalc">重新计算</button>
        <button type="button" class="bp-btn ghost" id="bp-reset">恢复该股默认参数</button>
      </div>
      <div class="bp-note">规则说明：分红再投按“到账次日买入同一只股票、100 股整数倍、不够 1 手留现金”；现金垫按年化 1.5% 估算；所有结果都是规则测算，不是收益承诺。</div>
    </section>

    <section class="bp-kpis" id="bp-kpis"></section>
    <section class="bp-warn" id="bp-warn" style="display:none;"></section>

    <section class="bp-sec">
      <h3>③ 分批买入计划（照着挂条件单）</h3>
      <div id="bp-ladder"></div>
    </section>

    <section class="bp-sec">
      <h3>④ 分红再投：多久能做到年化 7%？</h3>
      <div class="bp-reach" id="bp-reach"></div>
      <div class="bp-scn" id="bp-scn">
        <button type="button" data-scn="cons">保守情景</button>
        <button type="button" data-scn="base">基准情景</button>
        <button type="button" data-scn="opt">乐观情景</button>
      </div>
      <div id="bp-forward"></div>
    </section>

    <section class="bp-sec">
      <h3>⑤ 回撤四条红线压力测试（规则模拟，不是预测）</h3>
      <div id="bp-redline"></div>
    </section>

    <section class="bp-sec">
      <h3>⑥ 做T / 波段降成本（可选，不强制）</h3>
      <div id="bp-tbox"></div>
    </section>

    <section class="bp-sec">
      <h3>⑦ 照着执行：给爸爸的操作清单</h3>
      <ol class="bp-steps" id="bp-steps"></ol>
    </section>

    <section class="bp-sec">
      <h3>⑧ 策略规则核对 & 历史数据</h3>
      <div id="bp-rules"></div>
      <div id="bp-history"></div>
    </section>
  </div>

  <details class="bp-sec bp-settings">
    <summary>⚙️ 高级：接入大模型（可选，不填也能用）</summary>
    <div class="bp-form-grid">
      <div class="bp-field" style="grid-column:span 2;"><label for="bp-ai-endpoint">接口地址（OpenAI 兼容 /chat/completions）</label><input id="bp-ai-endpoint" type="url" placeholder="https://api.openai.com/v1/chat/completions"></div>
      <div class="bp-field"><label for="bp-ai-model">模型名称</label><input id="bp-ai-model" type="text" placeholder="例如 gpt-4o-mini / deepseek-chat"></div>
      <div class="bp-field"><label for="bp-ai-key">API Key（只存在本机浏览器）</label><input id="bp-ai-key" type="password" autocomplete="off" placeholder="不会上传到网站仓库"></div>
    </div>
    <div class="bp-actions">
      <button type="button" class="bp-btn primary small" id="bp-ai-save">保存到本机</button>
      <button type="button" class="bp-btn small" id="bp-ai-parse2">用 AI 解析上面那句话</button>
      <button type="button" class="bp-btn small" id="bp-ai-explain">用 AI 解读当前方案</button>
      <button type="button" class="bp-btn ghost small" id="bp-ai-clear">清空密钥</button>
    </div>
    <div class="bp-note">大模型只负责“听懂需求”和“把结果讲成大白话”，所有数字都由本页代码计算，模型改不了结果。密钥只保存在这台设备，不会写入代码仓库；如果接口不支持浏览器跨域，会给出错误提示，此时继续用本地规则即可。</div>
  </details>

  <section class="bp-sec bp-ai-box" id="bp-ai-box" style="display:none;">
    <h3>🤖 AI 文字解读（只解释，不改数字）</h3>
    <div class="bp-ai-text" id="bp-ai-text"></div>
    <div class="bp-ai-err" id="bp-ai-err"></div>
  </section>

  <section class="bp-sec bp-charter">
    <h3>📜 策略内核与边界（写在工具里，不跑偏）</h3>
    <ul>
      <li><b>准入：</b>只选国央企（央企/地方国企），连续近 5 年分红率 &gt; 3%，长期稳定盈利、几十年不倒闭；看不懂的、需人工核实实控人的，先核实再买。</li>
      <li><b>认可标的：</b>贵州茅台（理想建仓价 1350 元，需按当年财报复核）、中国海油、国有大行（工行/建行/农行/中行/交行/邮储/光大等）、中国太平、中国平安。</li>
      <li><b>排除：</b>科技股（未形成稳定商业闭环，暴涨暴跌），本页会自动标记科技行业并提示回避。</li>
      <li><b>理念：</b>好公司 + 好价格 + 长期持有；不追涨，等回调；跌破 5 日均线且次日未收回先减仓，等回调再接回。</li>
      <li><b>税务：</b>持有满 1 年免 20% 企业分红所得税（简化模型：首年分红按 20% 扣，满 1 年后免税；实际以券商与税务规则为准）。</li>
      <li><b>明确不做：</b>不自动交易、不预测股价；回撤红线和第 4 月保本只做规则模拟与提醒，不承诺收益；任何“保本”都只是纪律，不是保证。</li>
    </ul>
  </section>

  <div class="bp-foot" id="bp-foot"></div>
</div>
<script>__DATA__</script>
<script>__JS__</script>
"""

_BP_JS = r"""
(function(){
  if (window.__BP_READY) return; window.__BP_READY = true;
  var BP = window.__BP_DATA || {plans:[]};
  var PLANS = BP.plans || [];
  var BY = {};
  PLANS.forEach(function(p){ BY[p.s] = p; });
  var LS_KEY = 'as_bp_ai_cfg_v1';

  var app = {
    syms: [],
    active: '',
    st: {},
    scn: 'base',
    aiCfg: loadCfg()
  };
  var composing = false;

  function $(id){ return document.getElementById(id); }
  function esc(s){ return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];}); }
  function num(v, d){ v = Number(v); if(!isFinite(v)) return d||0; return v; }
  function f2(x){ x=Number(x); return isFinite(x)?x.toFixed(2):'—'; }
  function f1(x){ x=Number(x); return isFinite(x)?x.toFixed(1):'—'; }
  function f0(x){ x=Number(x); return isFinite(x)?Math.round(x).toLocaleString('zh-CN'):'—'; }
  function pct(x, d, sign){ x=Number(x); if(!isFinite(x)) return '—'; d=(d==null?1:d); return (sign===false?'':(x>0?'+':''))+x.toFixed(d)+'%'; }
  function wan(x){ x=Number(x); return isFinite(x)?(x/10000).toFixed(1):'—'; }
  function round2(x){ return Math.round(Number(x)*100)/100; }
  function clamp(v,a,b){ return Math.max(a, Math.min(b, v)); }
  function norm(s){ return String(s==null?'':s).replace(/[\u200B-\u200D\uFEFF]/g,'').replace(/\s+/g,' ').trim(); }

  function loadCfg(){
    try { return JSON.parse(localStorage.getItem(LS_KEY) || '{}') || {}; }
    catch(e){ return {}; }
  }
  function saveCfg(c){
    try { localStorage.setItem(LS_KEY, JSON.stringify(c)); } catch(e){}
  }

  function weightsOf(preset){
    if (preset === '3') return [100/3, 100/3, 100/3];
    if (preset === '5') return [20,20,20,20,20];
    if (preset === '10') return [10,10,10,10,10,10,10,10,10,10];
    return [15,25,50]; // 金字塔，剩 10% 现金垫
  }

  function defaultState(p){
    var tpm = (p.t && p.t.tpm) ? Math.max(1, Math.round(p.t.tpm)) : 2;
    return {
      sym: p.s,
      totalWan: 600,
      target: 7,
      preset: 'pyramid',
      start: p.start_def,
      cost: p.cost_def,
      dgrow: 2,
      pgrow: 3,
      r1: 1, r2: 2, r3: 3, r4: true,
      tax1y: true, reinvest: true, doT: false,
      tfrac: 10, tpm: tpm,
      scn: 'base'
    };
  }
  function ensureState(p){
    if (!app.st[p.s]) app.st[p.s] = defaultState(p);
    return app.st[p.s];
  }

  // ---------- 核心计算：阶梯建仓 ----------
  function buildLadder(p, st){
    var total = num(st.totalWan, 600) * 10000;
    var weights = weightsOf(st.preset);
    var n = weights.length;
    var sw = weights.reduce(function(a,b){return a+b;}, 0);
    var price = p.price;
    var startRaw = num(st.start, p.start_def);
    var start = Math.min(startRaw, price);
    if (!(start > 0)) start = p.start_def;
    var costRaw = num(st.cost, p.cost_def);
    var cost = costRaw;
    if (!(cost > 0)) cost = round2(start * 0.967);
    var costAdjusted = false;
    if (cost >= start * 0.999) { cost = round2(start * 0.967); costAdjusted = true; }
    var idxSum = 0;
    for (var i=0;i<n;i++) idxSum += i * weights[i];
    var denom = idxSum / sw;
    var d = denom > 0 ? (start - cost) / denom : 0;
    if (!(d > 0)) d = start * 0.015;
    var batches = [];
    var invested = 0, sharesTotal = 0, cash = total;
    for (var k=0;k<n;k++){
      var trigger = round2(Math.max(0.01, start - d * k));
      if (k > 0 && trigger >= batches[k-1].price) trigger = round2(Math.max(0.01, batches[k-1].price - 0.01));
      var alloc = total * weights[k] / 100;
      var lots = Math.floor(alloc / (trigger * 100 + 1e-9));
      var shares = Math.max(0, lots) * 100;
      var amt = shares * trigger;
      if (amt > cash + 0.01) { shares = Math.floor(cash / (trigger*100)) * 100; amt = shares * trigger; }
      cash -= amt;
      invested += amt;
      sharesTotal += shares;
      batches.push({
        no: k + 1,
        weight: weights[k],
        price: trigger,
        alloc: alloc,
        shares: shares,
        amount: amt,
        cashAfter: cash,
        distPct: (trigger / price - 1) * 100,
        triggeredNow: price <= trigger + 1e-9
      });
    }
    var avgCost = sharesTotal > 0 ? invested / sharesTotal : 0;
    var annualDiv = sharesTotal * (num(p.dps, 0));
    var annualDivAfterTax = annualDiv * (st.tax1y ? 0.8 : 1);
    var annualDivYieldOnCost = invested > 0 ? annualDiv / invested * 100 : 0;
    return {
      total: total, weights: weights, sumW: sw, startInput: startRaw, start: start,
      costTarget: costRaw, costUsed: cost, costAdjusted: costAdjusted,
      d: d, batches: batches, invested: invested, cash: cash, sharesTotal: sharesTotal,
      avgCost: avgCost, annualDiv: annualDiv, annualDivAfterTax: annualDivAfterTax,
      annualDivYieldOnCost: annualDivYieldOnCost,
      investedPct: total > 0 ? invested / total * 100 : 0,
      costGapPct: costRaw > 0 ? (avgCost / costRaw - 1) * 100 : 0,
      vsPricePct: avgCost > 0 ? (avgCost / price - 1) * 100 : 0,
      lastPrice: batches.length ? batches[batches.length-1].price : 0,
      belowStop: batches.length ? batches[batches.length-1].price < p.stop : false
    };
  }

  // ---------- 分红再投 / 年化路径 ----------
  function simulate(p, st, L, pg, dg, maxYears){
    maxYears = maxYears || 30;
    var shares = L.sharesTotal;
    var price = L.avgCost > 0 ? L.avgCost : p.price; // 假设各档全部成交后，以持仓成本为起点
    var cash = L.cash;
    var rows = [];
    var hitYear = null;
    for (var y=1; y<=maxYears; y++){
      price = price * (1 + pg/100);
      var dps = num(p.dps, 0) * Math.pow(1 + dg/100, y - 1);
      var divGross = shares * dps;
      var taxRate = (st.tax1y && y > 1) ? 0 : 0.20;
      var tax = divGross * taxRate;
      var divNet = divGross - tax;
      var newShares = 0, reinvestAmt = 0;
      if (st.reinvest){
        var lotCost = price * 100;
        if (lotCost > 0){
          newShares = Math.floor(divNet / lotCost) * 100;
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
      var cumRet = (equity / L.total - 1) * 100;
      var cagr = (Math.pow(equity / L.total, 1 / y) - 1) * 100;
      if (hitYear === null && cagr >= num(st.target, 7)) hitYear = y;
      rows.push({
        year: y, price: price, shares: shares, dps: dps,
        divGross: divGross, tax: tax, divNet: divNet,
        newShares: newShares, reinvestAmt: reinvestAmt,
        cash: cash, equity: equity, cumRet: cumRet, cagr: cagr
      });
    }
    return {rows: rows, hitYear: hitYear};
  }
  function scenarios(st){
    return {
      cons: {label:'保守', pg: Math.max(-20, num(st.pgrow,3) - 3), dg: Math.max(0, num(st.dgrow,2) - 2)},
      base: {label:'基准', pg: num(st.pgrow,3), dg: num(st.dgrow,2)},
      opt: {label:'乐观', pg: num(st.pgrow,3) + 2, dg: num(st.dgrow,2) + 2}
    };
  }

  // ---------- 四条红线：月度压力测试 ----------
  function redlineSim(p, st, L, monthlyPct){
    var filled = 0, shares = 0, spent = 0, remain = L.total;
    var months = [];
    var priceM = p.price;
    var firstBreach = null;
    for (var m=1; m<=4; m++){
      priceM = priceM * (1 + monthlyPct/100);
      while (filled < L.batches.length && priceM <= L.batches[filled].price + 1e-9){
        var b = L.batches[filled];
        if (b.shares > 0){
          shares += b.shares;
          spent += b.amount;
          remain -= b.amount;
        }
        filled++;
      }
      var equity = shares * priceM + remain * (1 + 0.015/12*m);
      var ret = (equity / L.total - 1) * 100;
      var limit = m === 1 ? num(st.r1,1) : (m === 2 ? num(st.r2,2) : (m === 3 ? num(st.r3,3) : 0));
      var ok = m === 4 ? (st.r4 ? ret >= -1e-9 : true) : (ret >= -limit - 1e-9);
      if (!ok && firstBreach === null) firstBreach = m;
      months.push({m:m, price:priceM, filled:filled, shares:shares, equity:equity, ret:ret, limit:limit, ok:ok, empty:shares===0});
    }
    return {months: months, firstBreach: firstBreach};
  }

  // ---------- 做T ----------
  function tPlan(p, st, L, totalLots){
    var step = (p.t && p.t.step) ? p.t.step : round2(p.atr * 0.4);
    if (!(step > 0)) step = round2(p.price * 0.01);
    var tick = 0.01;
    step = Math.max(round2(Math.round(step / tick) * tick), 0.03);
    var tLots = totalLots > 0 ? Math.min(totalLots, Math.max(1, Math.round(totalLots * num(st.tfrac,10) / 100))) : 0;
    var tShares = tLots * 100;
    var buy = round2(p.price - step), sell = round2(p.price + step);
    var gross = tShares * step;
    var cr = (p.t && p.t.cost_rate != null) ? p.t.cost_rate : 0.14;
    var cost = tShares * p.price * cr / 100;
    var net = Math.max(0, gross - cost);
    var tpm = Math.max(0, num(st.tpm, 2));
    return {step:step, buy:buy, sell:sell, tLots:tLots, tShares:tShares, gross:gross, cost:cost, net:net, tpm:tpm, annual: net * tpm * 12};
  }

  // ---------- 渲染：参数与标签 ----------
  function fillParams(){
    var p = BY[app.active];
    if (!p) return;
    var st = ensureState(p);
    $('bp-total-wan').value = st.totalWan;
    $('bp-target').value = st.target;
    $('bp-preset').value = st.preset;
    $('bp-start').value = round2(st.start);
    $('bp-cost').value = round2(st.cost);
    $('bp-dgrow').value = st.dgrow;
    $('bp-pgrow').value = st.pgrow;
    $('bp-r1').value = st.r1;
    $('bp-r2').value = st.r2;
    $('bp-r3').value = st.r3;
    $('bp-r4').checked = !!st.r4;
    $('bp-tax').checked = !!st.tax1y;
    $('bp-reinvest').checked = !!st.reinvest;
    $('bp-dot').checked = !!st.doT;
    $('bp-tfrac').value = st.tfrac;
    $('bp-tpm').value = st.tpm;
  }
  function readParams(){
    var p = BY[app.active];
    if (!p) return;
    var st = ensureState(p);
    st.totalWan = Math.max(1, num($('bp-total-wan').value, 600));
    st.target = clamp(num($('bp-target').value, 7), 0.5, 50);
    st.preset = $('bp-preset').value || 'pyramid';
    st.start = Math.max(0.01, num($('bp-start').value, p.start_def));
    st.cost = Math.max(0.01, num($('bp-cost').value, p.cost_def));
    st.dgrow = clamp(num($('bp-dgrow').value, 2), -20, 40);
    st.pgrow = clamp(num($('bp-pgrow').value, 3), -30, 40);
    st.r1 = Math.max(0, num($('bp-r1').value, 1));
    st.r2 = Math.max(0, num($('bp-r2').value, 2));
    st.r3 = Math.max(0, num($('bp-r3').value, 3));
    st.r4 = $('bp-r4').checked;
    st.tax1y = $('bp-tax').checked;
    st.reinvest = $('bp-reinvest').checked;
    st.doT = $('bp-dot').checked;
    st.tfrac = clamp(num($('bp-tfrac').value, 10), 1, 50);
    st.tpm = clamp(num($('bp-tpm').value, 2), 0, 30);
  }

  function renderTabs(){
    var html = '';
    app.syms.forEach(function(sym){
      var p = BY[sym]; if (!p) return;
      html += '<button type="button" class="bp-tab' + (sym===app.active?' on':'') + '" data-tab="' + sym + '">'
        + esc(p.n) + ' <span style="font-size:11.5px;opacity:.75;">' + esc(sym) + '</span>'
        + (app.syms.length>1 ? '<span class="x" data-close="' + sym + '">✕</span>' : '')
        + '</button>';
    });
    $('bp-tabs').innerHTML = html;
    var totalPlan = 0;
    app.syms.forEach(function(sym){ var st=app.st[sym]; if (st) totalPlan += num(st.totalWan,0); });
    if (app.syms.length > 1){
      $('bp-total').innerHTML = '当前共 <b>' + app.syms.length + '</b> 只股票，每只单独一份方案 · 每只投入合计 <b>' + f1(totalPlan) + ' 万元</b>（单只上限 20% 的约束由你输入的总资金决定）';
    } else {
      $('bp-total').innerHTML = '';
    }
  }

  function renderStockCard(p, st, L){
    var chgCls = (p.chg||0) > 0 ? 'bp-up' : ((p.chg||0) < 0 ? 'bp-down' : '');
    var pills = '';
    if (p.soe) pills += '<span class="bp-pill ok">策略认可：' + esc(p.soe_label) + '</span>';
    else pills += '<span class="bp-pill warn">国央企属性需人工核实</span>';
    if (p.div5_ok) pills += '<span class="bp-pill ok">近5年分红率均 &gt;3%</span>';
    else if (p.div5_n >= 3) pills += '<span class="bp-pill warn">近5年仅 ' + p.div5_n + '/5 年 &gt;3%</span>';
    else pills += '<span class="bp-pill warn">近5年分红率数据不足/未达标</span>';
    if (p.tech) pills += '<span class="bp-pill bad">科技行业：策略建议回避</span>';
    var actionNote = L.startInput > p.price * 1.001
      ? '你设定的首批价高于现价，实际会按现价附近执行首批'
      : (p.price <= L.start + 1e-9 ? '现价已进入首批区间，可按现价附近执行首批' : '现价高于首批触发价 ' + pct((L.start / p.price - 1) * 100, 2) + '，不追涨，等回调');
    $('bp-stock-card').innerHTML =
      '<div class="bp-stock-head">'
      + '<div><div class="bp-stock-name">' + esc(p.n) + ' <span style="font-size:13px;color:#64748b;font-weight:600;">' + esc(p.s) + '</span></div>'
      + '<div class="bp-stock-meta">' + esc(p.industry || p.sector || '') + ' · PE ' + f2(p.pe) + ' · PB ' + f2(p.pb) + ' · 综合分 ' + f1(p.score) + ' · 评级 ' + esc(p.rating || '—') + ' · 股息率(TTM) <b>' + f2(p.dy) + '%</b> · 每股分红 <b>' + f2(p.dps) + ' 元</b></div>'
      + '<div class="bp-tags">' + pills + '</div></div>'
      + '<div class="bp-price">' + f2(p.price) + ' <small>元</small> <span class="' + chgCls + '" style="font-size:13px;">' + pct(p.chg, 2) + '</span></div>'
      + '</div>'
      + '<div class="bp-note" style="margin-top:8px;">' + esc(actionNote) + ' · 研报买入区 ' + f2(p.zl) + ' ~ ' + f2(p.zh) + ' · 研报止损位 ' + f2(p.stop) + ' · MA5 ' + f2(p.ma5) + ' / MA20 ' + f2(p.ma20) + '</div>';
  }

  function renderKpis(p, st, L, simBase, scnMap, reachYears, tp){
    var target = num(st.target, 7);
    var baseHit = reachYears.base;
    var consHit = reachYears.cons;
    var optHit = reachYears.opt;
    var reachNote = '保守 ' + (consHit ? consHit + ' 年' : '30 年+') + ' · 基准 ' + (baseHit ? baseHit + ' 年' : '30 年+') + ' · 乐观 ' + (optHit ? optHit + ' 年' : '30 年+') + '（含分红再投）';
    var startNote = p.price <= L.start + 1e-9
      ? '距现价 ' + pct((L.start / p.price - 1) * 100, 2) + ' · 现价已到首批区间，可按现价附近执行'
      : '距现价 ' + pct((L.start / p.price - 1) * 100, 2) + ' · 现价高于首批价，不追涨等回调';
    var divText = wan(L.annualDiv) + ' 万/年';
    var divNote = '税前；首年税后约 ' + wan(L.annualDivAfterTax) + ' 万（按成本股息率 ' + f2(L.annualDivYieldOnCost) + '%）';
    if (p.next_unex && p.next_unex.ex) divNote += ' · 最近待除息 ' + p.next_unex.ex + '（每股 ' + f2(p.next_unex.dps) + ' 元）';
    var items = [
      ['计划投入 / 每只资金', wan(L.invested) + ' 万', '总资金 ' + f1(st.totalWan) + ' 万 · 实际投入 ' + f1(L.investedPct) + '% · 留现金 ' + wan(L.cash) + ' 万（按 1.5% 计息）', '#2563eb'],
      ['综合持仓成本', f2(L.avgCost) + ' 元', '目标成本 ' + f2(st.cost) + ' 元 · 较现价 ' + pct(L.vsPricePct, 2) + ' · ' + (L.batches.length ? L.batches.length + ' 批' : '0 批'), '#7c3aed'],
      ['首批触发价', f2(L.start) + ' 元', startNote, '#0891b2'],
      ['预计年分红', divText, divNote, '#059669'],
      ['达到年化 ' + f2(target) + '%', baseHit ? ('基准约 ' + baseHit + ' 年') : '基准 30 年+', reachNote, '#d97706'],
      ['历史 5 年年化', p.stats.cagr5 == null ? '—' : pct(p.stats.cagr5, 1), '前复权价含分红再投近似 · 近1年最大回撤 ' + (p.stats.mdd1y == null ? '—' : pct(p.stats.mdd1y, 1)) + ' · 波动率 ' + (p.stats.vol1y == null ? '—' : f1(p.stats.vol1y) + '%'), '#475569'],
      ['红线历史通过率', p.stats.rl_pass == null ? '—' : f1(p.stats.rl_pass) + '%', '过去 3 年任意日买入并持 4 个月，同时不破 1%/2%/3%/第4月保本的占比（' + (p.stats.rl_n||0) + ' 个样本）', '#dc2626'],
      [st.doT ? '做T年增厚（估算）' : '做T / 波段', st.doT ? (wan(tp.annual) + ' 万/年') : '未启用', st.doT ? ('每次动用 ' + tp.tLots + ' 手 · 买 ' + f2(tp.buy) + ' / 卖 ' + f2(tp.sell) + ' · 单次净约 ' + f0(tp.net) + ' 元') : '可在下方勾选启用；不启用不影响主方案', '#b45309']
    ];
    $('bp-kpis').innerHTML = items.map(function(it){
      return '<div class="bp-kpi" style="border-left-color:' + it[3] + ';"><div class="k">' + esc(it[0]) + '</div><div class="v">' + esc(it[1]) + '</div><div class="n">' + esc(it[2]) + '</div></div>';
    }).join('');
  }

  function renderLadder(p, st, L){
    var rows = '';
    var totalPlannedShares = 0;
    L.batches.forEach(function(b){
      totalPlannedShares += b.shares;
      var cls = b.triggeredNow ? ' class="hl"' : '';
      rows += '<tr' + cls + '><td><b>第 ' + b.no + ' 批</b>' + (b.triggeredNow ? ' <span class="bp-pill ok">可现价执行</span>' : '') + '</td>'
        + '<td class="r">' + f2(b.weight) + '%</td>'
        + '<td class="r"><b>' + f2(b.price) + '</b></td>'
        + '<td class="r">' + pct(b.distPct, 2) + '</td>'
        + '<td class="r">' + f1(b.alloc/10000) + ' 万</td>'
        + '<td class="r"><b>' + f0(b.shares) + ' 股</b><br><span style="font-size:11px;color:#64748b;">' + f0(b.shares/100) + ' 手</span></td>'
        + '<td class="r">' + f1(b.amount/10000) + ' 万</td>'
        + '<td class="r">' + f1(b.cashAfter/10000) + ' 万</td></tr>';
    });
    var warn = '';
    if (L.belowStop) warn += '<div class="bp-warn" style="margin-top:8px;">最后一档触发价 ' + f2(L.lastPrice) + ' 低于研报止损位 ' + f2(p.stop) + '：这是「越跌越买」的左侧计划；若你严格执行研报止损，则最后一档不成交，需要把资金留作现金或改成右侧确认再买。</div>';
    if (L.costAdjusted) warn += '<div class="bp-warn" style="margin-top:8px;">目标成本高于/等于首批触发价，已自动改按首批价下方约 3.3% 计算；请检查“目标综合成本”。</div>';
    if (L.startInput < p.price * 0.5) warn += '<div class="bp-warn" style="margin-top:8px;">首批触发价远低于现价（' + pct((L.startInput/p.price-1)*100,1) + '），可能长期等不到成交；确认是否输入错价格。</div>';
    $('bp-ladder').innerHTML =
      '<div class="bp-scroll"><table class="bp-t"><thead><tr><th>批次</th><th class="r">资金比例</th><th class="r">触发价（元）</th><th class="r">距现价</th><th class="r">分配资金</th><th class="r">可买数量</th><th class="r">实际花费</th><th class="r">买后剩余现金</th></tr></thead><tbody>' + rows + '</tbody></table></div>'
      + '<div class="bp-note">合计可买 <b>' + f0(totalPlannedShares) + ' 股（' + f0(totalPlannedShares/100) + ' 手）</b> · 实际投入 <b>' + f1(L.invested/10000) + ' 万</b> · 综合成本 <b>' + f2(L.avgCost) + ' 元</b>（目标 ' + f2(st.cost) + ' 元）· 留现金 <b>' + f1(L.cash/10000) + ' 万</b>。按 A 股 100 股/手向下取整，金额不含交易费用（约 0.03% 买入佣金，实际以券商为准）。</div>'
      + warn;
  }

  function renderReach(p, st, L, scnMap, reachYears, sims){
    var target = num(st.target, 7);
    function card(k, v, n, color){
      return '<div class="bp-reach-card" style="border-left:4px solid ' + color + ';"><div class="k">' + k + '</div><div class="v">' + v + '</div><div class="n">' + n + '</div></div>';
    }
    var cards = '';
    cards += card('保守情景（股价 ' + pct(scnMap.cons.pg,1,false) + ' / 分红 ' + pct(scnMap.cons.dg,1,false) + '）', reachYears.cons ? reachYears.cons + ' 年' : '30 年+', '目标年化 ' + f2(target) + '%，分红再投', '#64748b');
    cards += card('基准情景（股价 ' + pct(scnMap.base.pg,1,false) + ' / 分红 ' + pct(scnMap.base.dg,1,false) + '）', reachYears.base ? reachYears.base + ' 年' : '30 年+', '按你当前填的增速假设', '#2563eb');
    cards += card('乐观情景（股价 ' + pct(scnMap.opt.pg,1,false) + ' / 分红 ' + pct(scnMap.opt.dg,1,false) + '）', reachYears.opt ? reachYears.opt + ' 年' : '30 年+', '更好情况，不是承诺', '#16a34a');
    cards += card('只靠分红、股价 0 增长', (function(){ var r = simulate(p, st, L, 0, 0, 30); return r.hitYear ? r.hitYear + ' 年' : '30 年+'; })(), '分红不再增长的最保守下限', '#b45309');
    $('bp-reach').innerHTML = cards;
    var scn = scnMap[app.scn] || scnMap.base;
    var sim = sims[app.scn] || simulate(p, st, L, scn.pg, scn.dg, 30);
    var rows = '';
    for (var i=0; i<Math.min(10, sim.rows.length); i++){
      var r = sim.rows[i];
      rows += '<tr' + (sim.hitYear === r.year ? ' class="done"' : '') + '>'
        + '<td>第 ' + r.year + ' 年' + (sim.hitYear === r.year ? ' <span class="bp-pill ok">达标</span>' : '') + '</td>'
        + '<td class="r">' + f2(r.price) + '</td>'
        + '<td class="r">' + f2(r.dps) + '</td>'
        + '<td class="r">' + f1(r.divNet/10000) + ' 万</td>'
        + '<td class="r">' + f0(r.newShares) + ' 股</td>'
        + '<td class="r">' + f0(r.shares) + ' 股</td>'
        + '<td class="r"><b>' + f1(r.equity/10000) + ' 万</b></td>'
        + '<td class="r">' + pct(r.cumRet, 1) + '</td>'
        + '<td class="r"><b>' + pct(r.cagr, 1) + '</b></td></tr>';
    }
    $('bp-forward').innerHTML =
      '<div class="bp-subhead">' + scn.label + '情景：股价年增速 ' + pct(scn.pg,1,false) + '、每股分红年增速 ' + pct(scn.dg,1,false) + '（假设各档全部成交后以成本 ' + f2(L.avgCost) + ' 元为起点）</div>'
      + '<div class="bp-scroll"><table class="bp-t"><thead><tr><th>年度</th><th class="r">股价</th><th class="r">每股分红</th><th class="r">税后分红</th><th class="r">再投股数</th><th class="r">总股数</th><th class="r">总市值</th><th class="r">累计收益</th><th class="r">年化</th></tr></thead><tbody>' + rows + '</tbody></table></div>'
      + '<div class="bp-note">首年分红按 20% 红利税估算，持有满 1 年后免税；再投按当年股价、100 股整数倍；未买满 1 手的零钱与现金垫按年化 1.5% 计息。测算以各档全部成交后的综合成本为起点，不把现价到成本价之间的浮盈算进去；实际能否成交取决于市场是否给到触发价。</div>';
  }

  function renderRedline(p, st, L){
    var scens = [
      {label:'横盘微跌', r:-0.3},
      {label:'温和回调', r:-1.2},
      {label:'明显回调', r:-2.5},
      {label:'快速下跌', r:-5.0},
      {label:'黑天鹅急跌', r:-10.0}
    ];
    var rows = '';
    scens.forEach(function(sc){
      var res = redlineSim(p, st, L, sc.r);
      var cells = '';
      res.months.forEach(function(m){
        var cls = m.ok ? '' : ' style="background:#fef2f2;color:#b91c1c;font-weight:800;"';
        cells += '<td class="r"' + cls + '>' + pct(m.ret, 2) + '<br><span style="font-size:10.5px;font-weight:600;">' + (m.empty ? '空仓' : '已成交 ' + m.filled + ' 批') + '</span></td>';
      });
      var concl;
      if (res.firstBreach === null) concl = '<b style="color:#166534;">红线内：按计划继续</b>';
      else if (res.firstBreach === 4) concl = '<b style="color:#b91c1c;">第 4 月未保本 → 按规则终止平仓</b>';
      else concl = '<b style="color:#b91c1c;">第 ' + res.firstBreach + ' 月触红线 → 暂停加仓、按规则减仓/终止</b>';
      rows += '<tr><td><b>' + sc.label + '</b><br><span style="font-size:11px;color:#64748b;">约 ' + pct(sc.r,1) + '/月</span></td>'
        + cells + '<td>' + concl + '</td></tr>';
    });
    $('bp-redline').innerHTML =
      '<div class="bp-scroll"><table class="bp-t" style="min-width:760px;"><thead><tr><th>情景</th><th class="r">第 1 月<br><span style="font-weight:600;">红线 -' + f1(st.r1) + '%</span></th><th class="r">第 2 月<br><span style="font-weight:600;">红线 -' + f1(st.r2) + '%</span></th><th class="r">第 3 月<br><span style="font-weight:600;">红线 -' + f1(st.r3) + '%</span></th><th class="r">第 4 月<br><span style="font-weight:600;">要求保本' + (st.r4 ? '' : '（已关）') + '</span></th><th>结论</th></tr></thead><tbody>' + rows + '</tbody></table></div>'
      + '<div class="bp-note">模拟口径：假设股价每月按同一幅度下跌，跌到哪一档就成交哪一档；收益 = 已成交市值 + 剩余现金 − 总资金。红线只作纪律提醒：实际可能跳空低开、无法在红线价成交。<b>不预测股价，也不承诺第 4 月一定保本。</b>历史基线（过去 3 年一次性买入持 4 个月同时满足四条红线的比例）：' + (p.stats.rl_pass == null ? '—' : f1(p.stats.rl_pass) + '%') + '。</div>';
  }

  function renderTBox(p, st, L, tp){
    if (!st.doT){
      $('bp-tbox').innerHTML = '<div class="bp-note" style="margin-top:0;">当前未启用做T/波段。勾选上方“启用底仓做T/波段”后，会按 ATR 算出正T/反T价位与单次净收益；不勾选不影响主建仓方案。</div>'
        + '<div class="bp-note"><b>波段纪律（始终有效）：</b>不追涨；收盘跌破 5 日均线且次日未收回，先减仓一部分；等回调到买入区再接回。财报日、除权除息日、重大公告日不做T。</div>';
      return;
    }
    var totalLots = Math.floor(L.sharesTotal / 100);
    var histT = (p.t && p.t.tpm != null) ? p.t.tpm : null;
    $('bp-tbox').innerHTML =
      '<div class="bp-scroll"><table class="bp-t"><thead><tr><th>项目</th><th class="r">价位</th><th>操作</th></tr></thead><tbody>'
      + '<tr><td><b>正T · 先买后卖</b></td><td class="r">买 ' + f2(tp.buy) + ' → 卖 ' + f2(tp.sell) + '</td><td>回踩 ' + f2(tp.buy) + ' 买 ' + f0(tp.tShares) + ' 股，反弹到 ' + f2(tp.sell) + ' 卖等量底仓</td></tr>'
      + '<tr><td><b>反T · 先卖后买</b></td><td class="r">卖 ' + f2(tp.sell) + ' → 买回 ' + f2(tp.buy) + '</td><td>冲高 ' + f2(tp.sell) + ' 先卖 ' + f0(tp.tShares) + ' 股，回落到 ' + f2(tp.buy) + ' 买回</td></tr>'
      + '<tr><td>单次动用</td><td class="r">' + tp.tLots + ' 手（' + f0(tp.tShares) + ' 股）</td><td>约 ' + f1(tp.tShares * p.price / 10000) + ' 万元，占计划持仓 ' + f1(L.sharesTotal>0 ? tp.tShares/L.sharesTotal*100 : 0) + '%</td></tr>'
      + '<tr><td>单次毛收益 − 来回成本</td><td class="r bp-up"><b>≈ ' + f0(tp.net) + ' 元</b></td><td>步长 ' + f2(tp.step) + ' 元（约 ' + f2(tp.step/p.price*100) + '%）· 毛 ' + f0(tp.gross) + ' 元 − 成本 ' + f0(tp.cost) + ' 元</td></tr>'
      + '<tr><td>按每月 ' + f1(tp.tpm) + ' 次估算</td><td class="r"><b>' + f1(tp.annual/10000) + ' 万元/年</b></td><td>历史双向触格频率约 ' + (histT == null ? '—' : f1(histT) + ' 次/月') + '，日均振幅 ' + (p.t && p.t.amp120 != null ? f1(p.t.amp120) + '%' : '—') + '；实际看分时执行，不是稳定收入</td></tr>'
      + '</tbody></table></div><div class="bp-note">做T只动用底仓一小部分，A 股 T+1 必须用底仓做；做T失败时尾盘卖回/买回等量，不增加隔夜仓位。做T收益只是额外增厚，主方案达标测算默认不包含做T。</div>';
  }

  function renderSteps(p, st, L, tp, simBase){
    var target = num(st.target, 7);
    var hit = simBase.hitYear;
    var steps = [];
    steps.push('<b>准备资金：</b>这只股票单独准备 <b>' + f1(st.totalWan) + ' 万元</b>；计划实际投入 <b>' + f1(L.invested/10000) + ' 万元</b>（' + f1(L.investedPct) + '%），剩余 <b>' + f1(L.cash/10000) + ' 万元</b> 留作现金垫（不能再买满，除非按计划触发下一档）。');
    var batchTxt = L.batches.map(function(b){ return '第' + b.no + '批 ' + f2(b.price) + ' 元买 ' + f0(b.shares) + ' 股'; }).join('；');
    steps.push('<b>挂条件单/设提醒：</b>' + batchTxt + '。现价 ' + f2(p.price) + '，首批 ' + f2(L.start) + '（' + (p.price <= L.start + 1e-9 ? '已到价，可现价附近执行' : '比现价低 ' + f1(Math.abs((L.start/p.price-1)*100)) + '%，不追涨，等回调') + '）。');
    steps.push('<b>成交后核对：</b>全部成交后综合成本约 <b>' + f2(L.avgCost) + ' 元</b>（目标 ' + f2(st.cost) + ' 元），总股数约 <b>' + f0(L.sharesTotal) + ' 股</b>；如果实际成交价不同，把参数里的价格改成实际成交价重算。');
    steps.push('<b>分红处理：</b>预计年分红税前约 <b>' + f1(L.annualDiv/10000) + ' 万元</b>；首年扣 20% 红利税后约 <b>' + f1(L.annualDivAfterTax/10000) + ' 万元</b>。分红到账次日买回同一只股票，按 100 股整数倍，不够 1 手留现金；持有满 1 年再卖可免 20% 红利税。');
    steps.push('<b>达到年化 ' + f2(target) + '%：</b>基准情景约 <b>' + (hit ? hit + ' 年' : '30 年以上') + '</b>；保守/乐观区间可看上面“分红再投”表。这里靠的是「股息 + 分红再投 + 股价温和增长」，不是猜短期涨跌。');
    if (st.doT) steps.push('<b>做T/波段：</b>可用底仓 ' + tp.tLots + ' 手，回踩 ' + f2(tp.buy) + ' 买、反弹 ' + f2(tp.sell) + ' 卖等量；冲高反过来做反T。财报日、除权日、重大公告日不做T；不追涨。');
    else steps.push('<b>做T/波段：</b>当前未启用；平时遵守 5 日均线纪律——收盘跌破 5 日均线且次日未收回先减仓，等回调再接回，不追涨。');
    steps.push('<b>四条红线（每月底核对）：</b>第1月回撤不超过 ' + f1(st.r1) + '%、第2月不超过 ' + f1(st.r2) + '%、第3月不超过 ' + f1(st.r3) + '%' + (st.r4 ? '；第4月必须保本盈利，否则按规则终止平仓' : '') + '。红线只做纪律模拟，不保证实际能按该价格卖出。');
    steps.push('<b>复核：</b>每年财报/分红公告后、或股价偏离首批价 10% 以上时，回到本页改参数重算；大模型只做解释，不改数字。');
    $('bp-steps').innerHTML = steps.map(function(s){ return '<li>' + s + '</li>'; }).join('');
  }

  function renderRules(p, st, L){
    var dyRows = '';
    (p.div_years || []).forEach(function(it){
      var y = it[0], dps = it[1], yld = it[2];
      var cls = yld == null ? '' : (yld > 3 ? ' ok' : ' bad');
      dyRows += '<tr><td>' + y + ' 年</td><td class="r">' + (dps == null ? '—' : f2(dps)) + ' 元/股</td><td class="r">' + (yld == null ? '—' : f2(yld) + '%') + '</td><td><span class="bp-tag' + cls + '">' + (yld == null ? '无数据' : (yld > 3 ? '>3% 达标' : '≤3% 未达标')) + '</span></td></tr>';
    });
    var curVsStart = p.price <= L.start + 1e-9 ? '现价已到首批区间，可执行首批' : '现价高于首批价 ' + f1(Math.abs((L.start/p.price-1)*100)) + '%，等待回调，不追涨';
    var ma5now = (p.ma5 && p.price < p.ma5) ? '现价低于 MA5，按纪律：若次日未收回先减仓/暂缓加仓' : '现价高于 MA5，仍以跌破 5 日均线且次日未收回作为减仓提醒';
    var finTxt = '';
    if (p.np_yoy != null) finTxt += '最新净利润同比 ' + pct(p.np_yoy, 1) + '；';
    if (p.roe != null) finTxt += 'ROE ' + f1(p.roe) + '%；';
    finTxt += 'PE ' + f2(p.pe) + ' / PB ' + f2(p.pb);
    $('bp-rules').innerHTML =
      '<div class="bp-two"><div><div class="bp-subhead">近 5 年分红率（按年度分红 ÷ 当年均价）</div><div class="bp-scroll"><table class="bp-t" style="min-width:360px;"><thead><tr><th>年度</th><th class="r">每股分红</th><th class="r">分红率</th><th>规则</th></tr></thead><tbody>' + (dyRows || '<tr><td colspan="4">暂无历史分红数据</td></tr>') + '</tbody></table></div></div>'
      + '<div><div class="bp-subhead">规则核对</div><div class="bp-tags">'
      + '<span class="bp-tag ' + (p.soe ? 'ok' : 'warn') + '">' + (p.soe ? '国央企/认可：' + esc(p.soe_label) : '国央企属性：需人工核实') + '</span>'
      + '<span class="bp-tag ' + (p.div5_ok ? 'ok' : 'warn') + '">连续5年分红率>3%：' + (p.div5_ok ? '达标' : (p.div5_n + '/5 年达标，需核对')) + '</span>'
      + '<span class="bp-tag ' + (p.tech ? 'bad' : 'ok') + '">' + (p.tech ? '科技股：策略排除' : '非科技行业：通过') + '</span>'
      + '<span class="bp-tag ' + (p.np_yoy != null && p.np_yoy < -20 ? 'bad' : 'ok') + '">盈利：' + esc(finTxt) + '</span>'
      + '</div><div class="bp-note">① ' + esc(curVsStart) + '。<br>② ' + esc(ma5now) + '。<br>③ 5 年均价与分红记录来自东方财富历史分红与新浪前复权日线；有缺失年份时显示“需核对”。</div></div></div>';
  }

  function renderHistory(p){
    var hist = p.hist || [];
    if (hist.length < 3){ $('bp-history').innerHTML = ''; return; }
    var mn = Math.min.apply(null, hist), mx = Math.max.apply(null, hist);
    var w = 640, h = 150, pad = 18;
    var pts = hist.map(function(v,i){
      var x = pad + (w - pad*2) * (i / (hist.length - 1));
      var y = h - pad - (h - pad*2) * ((v - mn) / Math.max(0.0001, mx - mn));
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    var first = hist[0], last = hist[hist.length-1];
    var chg = (last/first - 1)*100;
    $('bp-history').innerHTML =
      '<div class="bp-subhead" style="margin-top:14px;">近 5 年股价走势（前复权月线，近似含分红再投）</div>'
      + '<svg class="bp-chart" viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" role="img" aria-label="股价走势">'
      + '<polyline fill="none" stroke="#2563eb" stroke-width="2.2" points="' + pts + '"></polyline></svg>'
      + '<div class="bp-note">区间：' + hist.length + ' 个月，最高 ' + f2(mx) + ' 元 / 最低 ' + f2(mn) + ' 元，首尾变化 ' + pct(chg,1) + '；近1年最大回撤 ' + (p.stats.mdd1y == null ? '—' : pct(p.stats.mdd1y,1)) + '，近3年年化 ' + (p.stats.cagr3 == null ? '—' : pct(p.stats.cagr3,1)) + '。历史不代表未来。</div>';
  }

  // ---------- 主渲染 ----------
  function renderAll(){
    var p = BY[app.active];
    if (!p){
      $('bp-main').style.display = 'none';
      $('bp-empty').style.display = 'block';
      renderTabs();
      return;
    }
    ensureState(p);
    var st = app.st[p.s];
    st.scn = app.scn;
    var L = buildLadder(p, st);
    var scnMap = scenarios(st);
    var sims = {
      cons: simulate(p, st, L, scnMap.cons.pg, scnMap.cons.dg, 30),
      base: simulate(p, st, L, scnMap.base.pg, scnMap.base.dg, 30),
      opt: simulate(p, st, L, scnMap.opt.pg, scnMap.opt.dg, 30)
    };
    var reachYears = {cons: sims.cons.hitYear, base: sims.base.hitYear, opt: sims.opt.hitYear};
    var totalLots = Math.floor(L.sharesTotal / 100);
    var tp = tPlan(p, st, L, totalLots);
    var warns = [];
    if (!L.sharesTotal) warns.push('按当前资金和价格，连 1 手（100 股）都买不到：请提高每只资金，或检查触发价是否输错。');
    if (p.tech) warns.push('该股属于科技行业，按通话中确定的策略只选国央企高股息、排除科技股；请优先换成认可标的。');
    if (p.np_yoy != null && p.np_yoy < -20) warns.push('最新净利润同比 ' + pct(p.np_yoy,1) + '，盈利明显下滑：先核对财报，再决定是否继续建仓。');
    if (st.start > p.price * 1.005) warns.push('首批触发价高于现价，实际首批会按现价附近成交（不会按更贵的价格买）。');
    if (L.belowStop) warns.push('最后一档 ' + f2(L.lastPrice) + ' 低于研报止损位 ' + f2(p.stop) + '：如严格执行止损，最后一档不成交。');
    if (L.startInput < p.price*0.5) warns.push('首批价远低于现价，可能长期空仓等不到；请确认价格。');
    if (st.doT && totalLots <= 0) warns.push('当前没有可买底仓，做T参数不生效。');
    $('bp-warn').style.display = warns.length ? 'block' : 'none';
    $('bp-warn').innerHTML = warns.map(function(w){ return '⚠ ' + esc(w); }).join('<br>');

    $('bp-main').style.display = 'block';
    $('bp-empty').style.display = 'none';
    renderTabs();
    renderStockCard(p, st, L);
    renderKpis(p, st, L, sims.base, scnMap, reachYears, tp);
    renderLadder(p, st, L);
    renderReach(p, st, L, scnMap, reachYears, sims);
    // 高亮当前情景按钮
    Array.prototype.forEach.call(document.querySelectorAll('#bp-scn button'), function(b){
      b.classList.toggle('on', b.getAttribute('data-scn') === app.scn);
    });
    renderRedline(p, st, L);
    renderTBox(p, st, L, tp);
    renderSteps(p, st, L, tp, sims.base);
    renderRules(p, st, L);
    renderHistory(p);
    $('bp-foot').textContent = '数据快照：' + (BP.meta && BP.meta.updated_at ? BP.meta.updated_at : '') + ' · 覆盖 ' + (BP.meta ? BP.meta.count : 0) + ' 只 A 股（本地研报池）· 行情/研报/分红来自公开数据，计算全部由本页代码完成；不自动交易、不预测股价、不构成投资建议。';
  }

  // ---------- 股票搜索 / 自然语言解析 ----------
  function allDirectory(){
    var dir = window.__AS_DIR;
    if (dir && dir.length) return dir;
    return PLANS.map(function(p){ return [p.s, p.n, '']; });
  }
  function searchDir(q){
    q = norm(q).toLowerCase();
    if (!q) return [];
    var rev = q.split('').reverse().join('');
    var dir = allDirectory();
    var out = [];
    for (var i=0;i<dir.length;i++){
      var code = String(dir[i][0]||''), name = String(dir[i][1]||''), py = String(dir[i][2]||'');
      var nlow = name.toLowerCase();
      var score = -1;
      if (code === q) score = 100;
      else if (nlow === q || nlow === rev) score = 95;
      else if (nlow.indexOf(q) === 0 || nlow.indexOf(rev) === 0) score = 85;
      else if (code.indexOf(q) === 0) score = 80;
      else if (nlow.indexOf(q) >= 0 || nlow.indexOf(rev) >= 0) score = 70;
      else if (q.length >= 2 && nlow.length === q.length && q.split('').sort().join('') === nlow.split('').sort().join('')) score = 55;
      else if (py && py.indexOf(q) === 0) score = 60;
      else if (py && py.indexOf(q) >= 0) score = 50;
      if (score >= 0){
        out.push({code:code, name:name, py:py, score:score, inPlan: !!BY[code]});
      }
    }
    out.sort(function(a,b){ return (b.score - a.score) || ((b.inPlan?1:0)-(a.inPlan?1:0)) || a.code.localeCompare(b.code); });
    return out.slice(0, 12);
  }
  var ALIASES = {
    '茅台':'600519', '中海油':'600938', '海油':'600938', '光大':'601818', '邮储':'601658',
    '招行':'600036', '工行':'601398', '建行':'601939', '农行':'601288', '中行':'601988',
    '交行':'601328', '神华':'601088', '长电':'600900', '平安':'601318', '移动':'600941'
  };
  function findStocks(text){
    var raw = String(text||'');
    var found = [];
    function push(code, name){
      if (!code) return;
      code = String(code).trim();
      if (BY[code] || allDirectory().some(function(d){ return d[0] === code; })){
        if (!found.some(function(x){ return x.code === code; })) found.push({code:code, name:name || code});
      }
    }
    // 6 位代码
    var cm, cre = /(?:^|[^0-9])((?:60|68|00|30|83|87|92)\d{4})(?![0-9])/g;
    while ((cm = cre.exec(raw))){
      var c = cm[1]; var nm = c;
      var rows = allDirectory();
      for (var i=0;i<rows.length;i++){ if (rows[i][0] === c){ nm = rows[i][1]; break; } }
      push(c, nm);
    }
    var dir = allDirectory();
    // 全称匹配（先长后短，避免“银行”之类短词误配）
    var sorted = dir.slice().sort(function(a,b){ return String(b[1]).length - String(a[1]).length; });
    var occupied = [];
    for (var j=0;j<sorted.length;j++){
      var nm2 = String(sorted[j][1] || '').replace(/\s+/g,'');
      if (nm2.length < 3) continue;
      var idx = raw.replace(/\s+/g,'').indexOf(nm2);
      if (idx >= 0){
        var overlap = occupied.some(function(o){ return !(idx + nm2.length <= o[0] || idx >= o[1]); });
        if (!overlap){ occupied.push([idx, idx + nm2.length]); push(sorted[j][0], sorted[j][1]); }
      }
    }
    // 常见简称
    Object.keys(ALIASES).forEach(function(a){
      if (raw.indexOf(a) >= 0 && !found.some(function(x){ return x.code === ALIASES[a]; })){
        var nm3 = ALIASES[a];
        for (var k=0;k<dir.length;k++){ if (dir[k][0] === ALIASES[a]) { nm3 = dir[k][1]; break; } }
        push(ALIASES[a], nm3);
      }
    });
    // 按原话出现的先后顺序排序，保证“光大银行和邮储银行”先显示光大
    var compact = raw.replace(/\s+/g, '');
    found.sort(function(a,b){
      var pa = compact.indexOf(String(a.name||'').replace(/\s+/g,''));
      if (pa < 0) pa = raw.indexOf(a.code);
      var pb = compact.indexOf(String(b.name||'').replace(/\s+/g,''));
      if (pb < 0) pb = raw.indexOf(b.code);
      if (pa < 0) pa = 9999; if (pb < 0) pb = 9999;
      return pa - pb;
    });
    return found;
  }
  function parseNatural(text){
    var raw = String(text||'');
    var normTxt = raw.replace(/\s+/g,' ');
    var res = {symbols:[], perStockWan:null, totalWan:null, target:null, preset:null, start:null, cost:null, dgrow:null, pgrow:null};
    res.symbols = findStocks(raw).map(function(x){ return x.code; });
    var m;
    m = normTxt.match(/(?:每只|单只|各|每个|单票|每次)[^0-9]{0,8}([0-9]+(?:\.[0-9]+)?)\s*(万|亿)/);
    if (m){ res.perStockWan = Number(m[1]) * (m[2]==='亿'?10000:1); }
    if (res.perStockWan == null){
      m = normTxt.match(/(?:总资金|总投资额|总投资|总投入|资金总额|总额)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)\s*(万|亿)/);
      if (m){ res.totalWan = Number(m[1]) * (m[2]==='亿'?10000:1); }
    }
    if (res.perStockWan == null && res.totalWan == null){
      var allm = normTxt.match(/([0-9]+(?:\.[0-9]+)?)\s*万/g);
      if (allm && allm.length){ res.perStockWan = Number(String(allm[0]).replace(/[^0-9.]/g,'')); }
    }
    var pctCap = normTxt.match(/(?:不超过|最多|上限|封顶|每只)[^0-9]{0,8}([0-9]+(?:\.[0-9]+)?)\s*%/);
    if (res.totalWan && res.perStockWan == null){ res.perStockWan = res.totalWan * ((pctCap ? Number(pctCap[1]) : 20) / 100); }
    m = normTxt.match(/(?:年化|目标收益|目标年化|收益|回报)[^0-9]{0,6}([0-9]+(?:\.[0-9]+)?)\s*%/);
    if (!m) m = normTxt.match(/([0-9]+(?:\.[0-9]+)?)\s*%以上/);
    if (m) res.target = Number(m[1]);
    if (/15\s*[%/、,，]\s*25\s*[%/、,，]\s*50|金字塔/.test(normTxt)) res.preset = 'pyramid';
    else {
      m = normTxt.match(/(?:分|按)\s*([0-9]+)\s*(?:批|次|档)/) || normTxt.match(/([0-9]+)\s*(?:批|次|档)/);
      if (m){ var nb = Number(m[1]); if (nb === 3) res.preset='3'; else if (nb === 5) res.preset='5'; else if (nb === 10) res.preset='10'; }
    }
    m = normTxt.match(/(?:从|在|到)?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:元|块)?\s*(?:开始|起)(?:买)?/);
    if (!m) m = normTxt.match(/开始买[^0-9]{0,3}([0-9]+(?:\.[0-9]+)?)/);
    if (m) res.start = Number(m[1]);
    m = normTxt.match(/(?:成本|均价)[^0-9]{0,8}(?:压到|降到|做到|到|在|为)?\s*([0-9]+(?:\.[0-9]+)?)/);
    if (m) res.cost = Number(m[1]);
    m = normTxt.match(/分红[^0-9]{0,6}(?:增长|增速)[^0-9]{0,3}([0-9]+(?:\.[0-9]+)?)\s*%/);
    if (m) res.dgrow = Number(m[1]);
    m = normTxt.match(/(?:股价|价格)[^0-9]{0,6}(?:增长|增速)[^0-9]{0,3}([0-9]+(?:\.[0-9]+)?)\s*%/);
    if (m) res.pgrow = Number(m[1]);
    return res;
  }

  function applyParsed(parsed, rawText){
    var syms = parsed.symbols || [];
    if (!syms.length){
      showNlMsg('没有识别到股票名称或代码。请用全称（如：光大银行、邮储银行、贵州茅台）或 6 位代码；也可以点下面的常用股票。');
      return false;
    }
    // 只保留在本地完整数据池的股票；不在池里的给出提示
    var okSyms = [], miss = [];
    syms.forEach(function(s){ if (BY[s]) okSyms.push(s); else miss.push(s); });
    if (!okSyms.length){
      var names = miss.map(function(s){ var d=allDirectory().filter(function(x){return x[0]===s;})[0]; return d ? d[1]+'('+s+')' : s; }).join('、');
      showNlMsg('识别到 ' + names + '，但它们不在本地完整测算池（' + PLANS.length + ' 只 A 股）里；可以点全局“搜索股票”去即时诊股，或换一只池内高股息标的。');
      return false;
    }
    app.syms = okSyms.slice(0, 4);
    app.syms.forEach(function(sym){
      var p = BY[sym];
      var st = ensureState(p);
      if (parsed.perStockWan && parsed.perStockWan >= 1) st.totalWan = Math.round(parsed.perStockWan * 10) / 10;
      if (parsed.target && parsed.target > 0 && parsed.target <= 50) st.target = parsed.target;
      if (parsed.preset) st.preset = parsed.preset;
      if (parsed.dgrow != null) st.dgrow = parsed.dgrow;
      if (parsed.pgrow != null) st.pgrow = parsed.pgrow;
      // 价格只在和该股现价量级相符时套用，避免“3.05元”套到 5.55 元的邮储银行
      if (parsed.start && parsed.start > 0){
        var rel = Math.abs(parsed.start / p.price - 1);
        if (rel <= 0.35) st.start = round2(parsed.start);
      }
      if (parsed.cost && parsed.cost > 0){
        var rel2 = Math.abs(parsed.cost / p.price - 1);
        if (rel2 <= 0.45 && parsed.cost < st.start) st.cost = round2(parsed.cost);
      }
    });
    app.active = app.syms[0];
    fillParams();
    renderAll();
    var msg = '已生成 ' + app.syms.length + ' 只股票各自的方案，当前显示 ' + BY[app.active].n + '。';
    if (miss.length) msg += ' 其中 ' + miss.length + ' 只不在本地完整数据池，已跳过。';
    if (app.syms.length > 1) msg += ' 点上方股票标签可逐只查看和修改参数。';
    showNlMsg(msg);
    return true;
  }
  function showNlMsg(txt){
    var el = $('bp-voice-msg');
    if (el) el.textContent = txt || '';
  }

  // ---------- AI（可选） ----------
  function fillAiCfg(){
    var c = app.aiCfg || {};
    $('bp-ai-endpoint').value = c.endpoint || 'https://api.openai.com/v1/chat/completions';
    $('bp-ai-model').value = c.model || 'gpt-4o-mini';
    $('bp-ai-key').value = c.key || '';
  }
  function readAiCfg(){
    return {
      endpoint: norm($('bp-ai-endpoint').value) || 'https://api.openai.com/v1/chat/completions',
      model: norm($('bp-ai-model').value) || 'gpt-4o-mini',
      key: norm($('bp-ai-key').value)
    };
  }
  function aiBox(show, txt, err){
    $('bp-ai-box').style.display = show ? 'block' : 'none';
    $('bp-ai-text').textContent = txt || '';
    $('bp-ai-err').textContent = err || '';
  }
  function callAI(messages){
    var cfg = readAiCfg();
    if (!cfg.key){ return Promise.reject(new Error('还没有填 API Key：请展开上面“高级：接入大模型”，填好接口地址、模型和 Key 后点“保存到本机”。')); }
    return fetch(cfg.endpoint, {
      method:'POST',
      headers:{'Content-Type':'application/json','Authorization':'Bearer ' + cfg.key},
      body: JSON.stringify({model: cfg.model, temperature: 0, messages: messages})
    }).then(function(r){
      if (!r.ok) return r.text().then(function(t){ throw new Error('接口返回 ' + r.status + '：' + String(t||'').slice(0,180)); });
      return r.json();
    }).then(function(j){
      var c = j && j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content;
      if (!c) throw new Error('接口没有返回 choices[0].message.content');
      return String(c);
    }).catch(function(e){
      if (e && e.message && e.message.indexOf('Failed to fetch') >= 0){
        throw new Error('浏览器无法访问这个接口（可能是跨域限制或网络问题）。可以改用支持浏览器跨域的接口/本地代理，或直接用本地规则。');
      }
      throw e;
    });
  }
  function aiParse(){
    var text = norm($('bp-nl').value);
    if (!text){ showNlMsg('先在输入框写一句需求，再用 AI 解析。'); return; }
    aiBox(true, '正在请 AI 解析需求（数值仍由本地代码计算）…', '');
    var prompt = '你是股票建仓工具的参数解析器。只输出 JSON，不要输出解释，不要计算任何收益数字。把用户的一句话解析成如下字段（没有提到的用 null）：'
      + '{"stocks":["股票名称"],"per_stock_wan":数字或null,"total_wan":数字或null,"cap_pct":数字或null,"target_annual":数字或null,"batches":3或5或10或"pyramid"或null,"start_price":数字或null,"target_cost":数字或null,"dividend_growth":数字或null,"price_growth":数字或null}。'
      + '用户原话：' + text;
    callAI([{role:'system',content:'只输出合法 JSON。'},{role:'user',content:prompt}]).then(function(content){
      var m = content.match(/\{[\s\S]*\}/);
      if (!m) throw new Error('AI 没有返回 JSON：' + content.slice(0,160));
      var j = JSON.parse(m[0]);
      // 用本地目录把模型返回的股票名称解析成代码
      var txt = (j.stocks || []).join('，');
      var local = parseNatural('给' + txt + '做方案');
      var parsed = {
        symbols: local.symbols,
        perStockWan: j.per_stock_wan != null ? Number(j.per_stock_wan) : (j.total_wan != null ? Number(j.total_wan) * ((j.cap_pct != null ? Number(j.cap_pct) : 20)/100) : local.perStockWan),
        target: j.target_annual != null ? Number(j.target_annual) : local.target,
        preset: j.batches === 'pyramid' ? 'pyramid' : (j.batches === 3 || j.batches === 5 || j.batches === 10 ? String(j.batches) : local.preset),
        start: j.start_price != null ? Number(j.start_price) : local.start,
        cost: j.target_cost != null ? Number(j.target_cost) : local.cost,
        dgrow: j.dividend_growth != null ? Number(j.dividend_growth) : local.dgrow,
        pgrow: j.price_growth != null ? Number(j.price_growth) : local.pgrow
      };
      if (applyParsed(parsed, text)){
        aiBox(true, 'AI 已把需求解析成参数，并交给本地代码重新计算。', '');
      } else {
        aiBox(true, '', 'AI 返回的股票无法在本地目录匹配，请改用股票全称或 6 位代码。');
      }
    }).catch(function(e){ aiBox(true, '', e && e.message ? e.message : String(e)); });
  }
  function aiExplain(){
    var p = BY[app.active];
    if (!p){ showNlMsg('先选一只股票并算出方案，再用 AI 解读。'); return; }
    var st = app.st[p.s]; var L = buildLadder(p, st);
    var scnMap = scenarios(st);
    var sims = { cons: simulate(p, st, L, scnMap.cons.pg, scnMap.cons.dg, 30), base: simulate(p, st, L, scnMap.base.pg, scnMap.base.dg, 30), opt: simulate(p, st, L, scnMap.opt.pg, scnMap.opt.dg, 30) };
    var payload = {
      stock: p.n, code: p.s, price: p.price, target_annual: st.target,
      total_wan: st.totalWan, invested_wan: +(L.invested/10000).toFixed(1),
      avg_cost: +L.avgCost.toFixed(2), cost_target: st.cost,
      batches: L.batches.map(function(b){ return {no:b.no, pct:+b.weight.toFixed(1), price:b.price, shares:b.shares, amount_wan:+(b.amount/10000).toFixed(1)}; }),
      annual_dividend_wan: +(L.annualDiv/10000).toFixed(1), annual_dividend_after_tax_wan: +(L.annualDivAfterTax/10000).toFixed(1),
      reach_year_base: sims.base.hitYear, reach_year_cons: sims.cons.hitYear, reach_year_opt: sims.opt.hitYear,
      redline_hist_pass_pct: p.stats.rl_pass, cagr5_pct: p.stats.cagr5, mdd1y_pct: p.stats.mdd1y,
      rules: {div5_ok: p.div5_ok, soe_label: p.soe_label, tech: p.tech, ma5_now: p.ma5, price_now: p.price},
      notes: '以上数字由代码算好，严禁修改或重新计算；只做解释。'
    };
    aiBox(true, '正在请 AI 把计算结果讲成大白话…', '');
    var prompt = '请用通俗简体中文、面向没有金融基础的长辈，把下面这份已算好的股票建仓方案解释成 6 条以内的执行要点。'
      + '要求：1) 不得改动任何数字，不得自己重算；2) 说清每批买什么价、多少股；3) 说清分红再投、多久可能达到目标年化；4) 明确提示回撤红线只是纪律、不是保本承诺；5) 不推荐自动交易，不预测股价。\n方案数据：'
      + JSON.stringify(payload);
    callAI([{role:'system',content:'你只负责解释已给出的计算结果，绝不修改或重算数字。'},{role:'user',content:prompt}]).then(function(content){
      aiBox(true, content, '');
    }).catch(function(e){ aiBox(true, '', e && e.message ? e.message : String(e)); });
  }

  // ---------- 事件绑定 ----------
  function doSearch(){
    var q = norm($('bp-stock-search').value);
    var box = $('bp-suggest');
    if (!q){ box.classList.remove('on'); box.innerHTML = ''; return; }
    var res = searchDir(q);
    if (!res.length){
      box.innerHTML = '<div class="bp-sg-row"><span>没找到「' + esc(q) + '」，请检查名称或代码</span></div>';
      box.classList.add('on');
      return;
    }
    box.innerHTML = res.map(function(r){
      return '<div class="bp-sg-row" data-code="' + esc(r.code) + '" data-name="' + esc(r.name) + '"><div><b>' + esc(r.name) + '</b> <span>' + esc(r.code) + '</span></div><span>' + (r.inPlan ? '有完整方案 · 点击测算' : '不在测算池 · 仅目录') + '</span></div>';
    }).join('');
    box.classList.add('on');
  }
  function addStock(sym){
    var p = BY[sym];
    if (!p){
      var d = allDirectory().filter(function(x){ return x[0] === sym; })[0];
      showNlMsg((d ? d[1] : sym) + ' 不在本地完整测算池（' + PLANS.length + ' 只 A 股）里；可以打开全站“搜索股票”去即时诊股。');
      return;
    }
    if (app.syms.indexOf(sym) < 0) app.syms.push(sym);
    app.active = sym;
    ensureState(p);
    fillParams();
    renderAll();
    $('bp-suggest').classList.remove('on');
    $('bp-stock-search').value = '';
  }
  function bind(){
    fillAiCfg();
    // 示例
    Array.prototype.forEach.call(document.querySelectorAll('[data-ex]'), function(b){
      b.addEventListener('click', function(){
        $('bp-nl').value = b.getAttribute('data-ex') || '';
        doNlParse();
      });
    });
    // 解析按钮
    $('bp-parse').addEventListener('click', doNlParse);
    $('bp-clear').addEventListener('click', function(){ $('bp-nl').value=''; showNlMsg(''); $('bp-nl').focus(); });
    // 语音
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    var rec = null, listening = false;
    $('bp-voice').addEventListener('click', function(){
      if (!SR){
        showNlMsg('当前浏览器不支持网页语音识别（华为/部分手机浏览器常见）。请点输入框，用手机键盘自带的麦克风说话，或直接打字；打字同样能自动测算。');
        $('bp-nl').focus();
        return;
      }
      if (listening && rec){ try { rec.stop(); } catch(e){} return; }
      try {
        rec = new SR();
        rec.lang = 'zh-CN'; rec.interimResults = false; rec.maxAlternatives = 1;
        rec.onstart = function(){ listening = true; $('bp-voice').classList.add('on'); $('bp-voice').textContent='⏹ 正在听，点这里停止'; showNlMsg('请说话，例如：给光大银行和邮储银行各做600万，年化7%以上，分3批'); };
        rec.onresult = function(ev){
          var t = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : '';
          $('bp-nl').value = t;
          showNlMsg('语音识别结果：' + t + '（如有错字可直接改文字，然后点“开始测算”）');
        };
        rec.onerror = function(ev){ showNlMsg('语音识别不可用（' + (ev.error || '未知错误') + '）。请直接用键盘输入，或点输入框用手机键盘语音。'); };
        rec.onend = function(){ listening=false; $('bp-voice').classList.remove('on'); $('bp-voice').textContent='🎤 点这里说话'; };
        rec.start();
      } catch(e){ showNlMsg('启动语音失败，请直接用键盘输入。'); }
    });
    // NL 按钮
    function doNlParse(){
      var text = norm($('bp-nl').value);
      if (!text){ showNlMsg('请先写一句需求，例如：给光大银行和邮储银行各做600万，年化7%以上，分3批。'); return; }
      var parsed = parseNatural(text);
      applyParsed(parsed, text);
    }
    // 搜索框
    var si = $('bp-stock-search');
    si.addEventListener('compositionstart', function(){ composing = true; });
    si.addEventListener('compositionend', function(){ composing = false; doSearch(); });
    si.addEventListener('input', function(){ if (composing) return; doSearch(); });
    si.addEventListener('keydown', function(e){
      if (e.key === 'Enter'){
        e.preventDefault();
        if (composing) return;
        var first = $('bp-suggest').querySelector('.bp-sg-row[data-code]');
        if (first) addStock(first.getAttribute('data-code'));
        else doSearch();
      }
    });
    si.addEventListener('blur', function(){ setTimeout(function(){ $('bp-suggest').classList.remove('on'); }, 180); });
    $('bp-search-btn').addEventListener('click', function(){
      doSearch();
      var first = $('bp-suggest').querySelector('.bp-sg-row[data-code]');
      if (first) addStock(first.getAttribute('data-code'));
    });
    $('bp-suggest').addEventListener('click', function(e){
      var row = e.target && e.target.closest ? e.target.closest('.bp-sg-row[data-code]') : null;
      if (row) addStock(row.getAttribute('data-code'));
    });
    Array.prototype.forEach.call(document.querySelectorAll('#bp-quick [data-sym]'), function(b){
      b.addEventListener('click', function(){ addStock(b.getAttribute('data-sym')); });
    });
    // 标签切换
    $('bp-tabs').addEventListener('click', function(e){
      var t = e.target;
      if (!t || !t.closest) return;
      var closeBtn = t.closest('[data-close]');
      if (closeBtn){
        var sym = closeBtn.getAttribute('data-close');
        if (app.syms.length > 1){
          app.syms = app.syms.filter(function(s){ return s !== sym; });
          if (app.active === sym) app.active = app.syms[0];
          fillParams(); renderAll();
        }
        return;
      }
      var tab = t.closest('[data-tab]');
      if (tab){
        var s = tab.getAttribute('data-tab');
        if (BY[s]) { app.active = s; app.scn = ensureState(BY[s]).scn || 'base'; fillParams(); renderAll(); }
      }
    });
    // 参数联动
    ['bp-total-wan','bp-target','bp-preset','bp-start','bp-cost','bp-dgrow','bp-pgrow','bp-r1','bp-r2','bp-r3','bp-tfrac','bp-tpm'].forEach(function(id){
      $(id).addEventListener('change', function(){ readParams(); renderAll(); });
      $(id).addEventListener('input', function(){ readParams(); renderAll(); });
    });
    ['bp-r4','bp-tax','bp-reinvest','bp-dot'].forEach(function(id){
      $(id).addEventListener('change', function(){ readParams(); renderAll(); });
    });
    $('bp-recalc').addEventListener('click', function(){ readParams(); renderAll(); showNlMsg('已按当前参数重新计算。'); });
    $('bp-reset').addEventListener('click', function(){
      var p = BY[app.active]; if (!p) return;
      app.st[p.s] = defaultState(p);
      fillParams(); renderAll(); showNlMsg('已恢复 ' + p.n + ' 的默认参数。');
    });
    // 情景切换
    $('bp-scn').addEventListener('click', function(e){
      var b = e.target && e.target.closest ? e.target.closest('[data-scn]') : null;
      if (!b) return;
      app.scn = b.getAttribute('data-scn') || 'base';
      ensureState(BY[app.active]).scn = app.scn;
      renderAll();
    });
    // AI 设置
    $('bp-ai-save').addEventListener('click', function(){ app.aiCfg = readAiCfg(); saveCfg(app.aiCfg); aiBox(true, '已保存到本机浏览器（不会上传到网站）。', ''); });
    $('bp-ai-clear').addEventListener('click', function(){ app.aiCfg = {}; saveCfg({}); fillAiCfg(); aiBox(true, '已清空本机保存的接口配置与密钥。', ''); });
    $('bp-ai-parse').addEventListener('click', aiParse);
    $('bp-ai-parse2').addEventListener('click', aiParse);
    $('bp-ai-explain').addEventListener('click', aiExplain);
  }

  function init(){
    bind();
    // URL 参数：?symbol=601818 可直接打开某只股票
    try {
      var q = new URLSearchParams(location.search).get('symbol');
      if (q && BY[q]) { app.syms = [q]; app.active = q; ensureState(BY[q]); fillParams(); renderAll(); }
    } catch(e){}
    // 默认先给一个示例，老人打开就知道怎么用（不自动执行，只填入输入框）
    if (!$('bp-nl').value){
      $('bp-nl').value = '给光大银行和邮储银行各做600万，年化7%以上，按15%/25%/50%金字塔分3批，从3.05元开始买，成本压到2.95元';
    }
    if (!app.active){
      // 预置两只通话中提到的股票，但不自动打开结果；点开始测算即可
      app.syms = ['601818','601658'];
      app.active = '601818';
      ensureState(BY['601818']); ensureState(BY['601658']);
      renderTabs();
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def render_build_plan_page(payload: Dict[str, Any], updated_at: str = "") -> str:
    header = _header("index.html", "返回首页", "AI 建仓测算")
    data_js = "window.__BP_DATA=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";"
    body = (
        _BP_HTML.replace("{HEADER}", header)
        .replace("{CSS}", _BP_CSS)
        .replace("__DATA__", data_js)
        .replace("__JS__", _BP_JS)
    )
    # 确保更新时间可见
    if updated_at:
        body = body.replace("本页由本地量化引擎", "本页由本地量化引擎")
    return _page("AI 建仓测算器 · AlphaScope", body, "#0f3d7a")