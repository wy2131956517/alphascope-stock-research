"""量化模拟盘页面（paper.html）。

把 strategies/paper_trading.py 的结果渲染成静态页面：
- 结论先行 + 模拟盘当前状态；
- 下一交易日开盘要执行的模拟委托（直接告诉系统明天会怎么操作）；
- 全部策略历史回测对比与净值曲线（起点归一为 1.0）；
- 每个策略的当前持仓、成交记录、月度收益；
- 每日自动运行流程、规则与局限。
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional

from .capital_site import _EXTRA_CSS
from .sector_site import _header, _page

_PAPER_CSS = """
.pp-hero{background:linear-gradient(135deg,#0b1f3a 0%,#12324a 45%,#0f766e 100%);color:#fff;border-radius:18px;padding:22px 24px;margin:6px 0 16px;}
.pp-hero h1{margin:0 0 6px;font-size:25px;font-weight:800;letter-spacing:-.3px;line-height:1.35;}
.pp-hero .sub{font-size:12.5px;color:#cbd5e1;line-height:1.7;}
.pp-hero .verdict{font-size:13.5px;font-weight:600;line-height:1.85;margin-top:10px;color:#e2e8f0;}
.pp-hero .verdict b{color:#fde68a;}
.pp-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:12px 0 4px;}
@media(max-width:1080px){.pp-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:640px){.pp-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.pp-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:11px 12px;box-shadow:0 1px 2px rgba(15,23,42,.04);border-top:3px solid var(--c,#2563eb);}
.pp-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.pp-kpi .v{font-size:19px;font-weight:800;margin-top:4px;color:#0f172a;font-variant-numeric:tabular-nums;line-height:1.35;}
.pp-kpi .n{font-size:11px;color:#94a3b8;margin-top:3px;line-height:1.5;}
.pp-sec{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.pp-sec > h3{margin:0 0 4px;font-size:17px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.pp-sec > .desc{font-size:12.5px;color:#64748b;line-height:1.7;margin:0 0 10px;}
.pp-live-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:10px 0 4px;}
@media(max-width:960px){.pp-live-grid{grid-template-columns:1fr;}}
.pp-live-card{border:1px solid #e2e8f0;border-radius:14px;padding:12px 13px;background:#fbfdff;border-top:3px solid var(--c,#2563eb);}
.pp-live-card .lh{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;}
.pp-live-card .nm{font-size:14px;font-weight:800;color:#0f172a;}
.pp-live-card .tag{font-size:10.5px;color:#64748b;font-weight:600;margin-top:2px;}
.pp-live-card .eq{font-size:21px;font-weight:800;margin-top:8px;color:#0f172a;font-variant-numeric:tabular-nums;}
.pp-live-card .eqs{font-size:11.5px;color:#64748b;margin-top:2px;line-height:1.6;}
.pp-live-card .orders{margin-top:8px;padding-top:8px;border-top:1px dashed #e2e8f0;font-size:11.5px;color:#475569;line-height:1.65;}
.pp-order-buy{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;background:#fee2e2;color:#b91c1c;margin-right:4px;}
.pp-order-sell{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;background:#dcfce7;color:#166534;margin-right:4px;}
.pp-tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0;}
.pp-legend{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#475569;margin:2px 0 4px;}
.pp-dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:-1px;}
.pp-svg{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:8px 10px;margin:8px 0;}
.pp-svg svg{width:100%;height:auto;display:block;}
.pp-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start;}
@media(max-width:960px){.pp-grid2{grid-template-columns:1fr;}}
.pp-box{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;}
.pp-box h4{margin:0 0 7px;font-size:13.5px;font-weight:800;color:#0f172a;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;}
.pp-box h4 span{font-size:11px;font-weight:600;color:#94a3b8;}
table.pp-mini{border-collapse:collapse;width:100%;font-size:11.5px;}
table.pp-mini th{color:#64748b;font-weight:700;text-align:left;padding:5px;border-bottom:1px solid #e2e8f0;white-space:nowrap;background:#f8fafc;}
table.pp-mini td{padding:5px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:top;line-height:1.5;}
table.pp-mini tr:last-child td{border-bottom:none;}
table.pp-mini td.r,table.pp-mini th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.pp-mini tr.hl td{background:#eff6ff;font-weight:700;}
.pp-empty{font-size:12px;color:#64748b;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:10px;padding:12px;text-align:center;line-height:1.7;}
.pp-warnbox{background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.75;color:#991b1b;margin:8px 0;}
.pp-rule{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:10px 13px;font-size:12px;line-height:1.8;color:#78350f;margin-top:10px;}
.pp-rule b{color:#7c2d12;}
.pp-code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#64748b;}
.pp-name{font-weight:800;color:#0f172a;text-decoration:none;}
.pp-name:hover{text-decoration:underline;}
.pp-sub{font-size:10.5px;color:#94a3b8;line-height:1.45;}
.pp-stratum{border-left:4px solid var(--c,#2563eb);}
.pp-stratum .head{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;flex-wrap:wrap;}
.pp-stratum .nm{font-size:17px;font-weight:800;color:#0f172a;}
.pp-stratum .tag{font-size:11.5px;color:#64748b;font-weight:600;margin-top:2px;}
.pp-stratum .rule{font-size:12.5px;color:#475569;line-height:1.75;margin:8px 0 10px;}
.pp-month{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px;}
.pp-month span{font-size:10.5px;padding:2px 6px;border-radius:6px;background:#f1f5f9;color:#475569;font-variant-numeric:tabular-nums;}
.pp-month span.up{background:#fef2f2;color:#b91c1c;}
.pp-month span.down{background:#ecfdf5;color:#047857;}
.pp-details{margin-top:10px;}
.pp-details summary{cursor:pointer;font-size:12px;font-weight:700;color:#475569;padding:4px 0;}
.pp-steps{counter-reset:s;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;}
@media(max-width:960px){.pp-steps{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:600px){.pp-steps{grid-template-columns:1fr;}}
.pp-step{background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:11px 12px;position:relative;}
.pp-step:before{counter-increment:s;content:counter(s);position:absolute;right:10px;top:8px;font-size:22px;font-weight:800;color:#e2e8f0;}
.pp-step .t{font-size:12px;font-weight:800;color:#0f172a;margin-bottom:4px;}
.pp-step p{margin:0;font-size:12px;line-height:1.7;color:#475569;}
.pp-chips{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0 8px;}
.pp-chip{font-size:11px;font-weight:700;padding:3px 8px;border-radius:999px;background:#eef2f8;color:#475569;}
.pp-chip.buy{background:#fee2e2;color:#b91c1c;}
.pp-chip.ok{background:#dcfce7;color:#166534;}
.pp-group-title{display:flex;align-items:center;gap:8px;margin:14px 0 2px;font-size:13.5px;font-weight:800;color:#334155;}
.pp-group-title:before{content:"";width:4px;height:14px;border-radius:2px;background:#0f766e;display:inline-block;}
.pp-group-title span{font-size:11px;font-weight:600;color:#94a3b8;}
.pp-refs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:8px;}
@media(max-width:860px){.pp-refs{grid-template-columns:1fr;}}
.pp-ref{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;font-size:12px;line-height:1.7;color:#475569;}
.pp-ref a{font-weight:800;color:#0f766e;text-decoration:none;}
.pp-ref a:hover{text-decoration:underline;}
.pp-ref p{margin:4px 0 0;}
.pp-sel-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:10px 0 12px;}
@media(max-width:900px){.pp-sel-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:560px){.pp-sel-kpis{grid-template-columns:1fr;}}
.pp-sel-kpi{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:10px 12px;border-top:3px solid var(--c,#2563eb);}
.pp-sel-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.pp-sel-kpi .v{font-size:19px;font-weight:800;margin-top:3px;color:#0f172a;font-variant-numeric:tabular-nums;}
.pp-sel-kpi .n{font-size:11px;color:#94a3b8;line-height:1.55;margin-top:3px;}
.pp-sel-grid{display:grid;grid-template-columns:1.05fr .95fr;gap:12px;align-items:start;margin:8px 0 4px;}
@media(max-width:960px){.pp-sel-grid{grid-template-columns:1fr;}}
.pp-sel-latest{background:linear-gradient(135deg,#f0fdfa,#eff6ff);border:1px solid #99f6e4;border-radius:14px;padding:12px 14px;}
.pp-sel-latest h4{margin:0 0 4px;font-size:13.5px;font-weight:800;color:#0f172a;}
.pp-sel-latest .d{font-size:11.5px;color:#475569;line-height:1.7;margin-bottom:8px;}
.pp-sel-picks{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 8px;}
.pp-sel-picks span{font-size:12px;font-weight:800;color:#115e59;background:#fff;border:1px solid #99f6e4;border-radius:999px;padding:4px 10px;}
.pp-sel-table{overflow-x:auto;}
.pp-sel-tag{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:5px;background:#e2e8f0;color:#475569;white-space:nowrap;}
.pp-sel-tag.main{background:#dcfce7;color:#166534;}
.pp-sel-tag.warn{background:#fef3c7;color:#92400e;}
.pp-sel-note{font-size:11.5px;color:#64748b;line-height:1.75;margin:8px 0 0;}
.pp-sel-bluf{background:#f0fdf4;border:1px solid #bbf7d0;border-radius:14px;padding:12px 14px;margin:8px 0 12px;}
.pp-sel-bluf .t{font-size:12px;font-weight:800;color:#166534;margin-bottom:4px;}
.pp-sel-bluf p{margin:0 0 6px;font-size:13px;line-height:1.85;color:#14532d;}
.pp-sel-bluf p.small{font-size:11.5px;color:#3f6212;margin-bottom:0;}
.pp-sel-verdict{background:#eff6ff;border:1px solid #bfdbfe;border-radius:12px;padding:10px 13px;font-size:12.5px;line-height:1.8;color:#1e3a8a;margin-top:8px;}
.pp-sel-verdict b{color:#1d4ed8;}
.pp-sel-read{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:8px 0 2px;}
@media(max-width:900px){.pp-sel-read{grid-template-columns:1fr;}}
.pp-sel-read > div{background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:8px 10px;font-size:11.5px;line-height:1.7;color:#475569;}
.pp-sel-read b{color:#0f172a;}
.pp-sel-gloss{display:grid;gap:8px;}
.pp-sel-gloss > div{display:flex;gap:8px;align-items:flex-start;font-size:11.5px;line-height:1.7;color:#475569;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:7px 9px;}
.pp-sel-gloss b{flex:0 0 62px;color:#0f172a;}
.pp-sel-gloss span{flex:1;min-width:0;}
.pp-sel-score{display:flex;align-items:center;gap:6px;min-width:110px;}
.pp-sel-score .bar{flex:1;height:7px;border-radius:999px;background:#e2e8f0;overflow:hidden;}
.pp-sel-score .bar i{display:block;height:100%;border-radius:999px;background:#0f766e;}
.pp-sel-score small{font-size:10.5px;color:#64748b;white-space:nowrap;font-variant-numeric:tabular-nums;}
.pp-overview-scroll{max-height:540px;overflow:auto;border:1px solid #e2e8f0;border-radius:12px;}
.pp-overview-scroll table.pp-mini thead th{position:sticky;top:0;z-index:1;background:#f8fafc;}
.pp-tag{display:inline-block;font-size:10.5px;font-weight:800;padding:2px 7px;border-radius:999px;white-space:nowrap;}
.pp-tag.back{background:#e0f2fe;color:#075985;}
.pp-tag.forward{background:#fef3c7;color:#92400e;}
.pp-group-links{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 10px;}
.pp-group-links a{font-size:11.5px;font-weight:700;color:#334155;background:#f1f5f9;border:1px solid #e2e8f0;border-radius:999px;padding:4px 10px;text-decoration:none;}
.pp-group-links a:hover{background:#e0f2fe;border-color:#7dd3fc;color:#075985;}
.pp-orders-scroll{max-height:580px;overflow:auto;border:1px solid #e2e8f0;border-radius:12px;}
.pp-orders-scroll table.pp-mini thead th{position:sticky;top:0;z-index:1;background:#f8fafc;}
.pp-acc{padding:0;overflow:hidden;}
.pp-acc > summary{cursor:pointer;list-style:none;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:13px 16px;background:#fff;}
.pp-acc > summary::-webkit-details-marker{display:none;}
.pp-acc > summary:before{content:"▸";font-size:12px;color:#94a3b8;margin-right:2px;transition:transform .15s ease;}
.pp-acc[open] > summary:before{transform:rotate(90deg);}
.pp-acc-sum-main{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;flex:1;min-width:220px;}
.pp-acc-sum-main .nm{font-size:14.5px;font-weight:800;color:#0f172a;}
.pp-acc-sum-main .tag{font-size:11px;color:#64748b;font-weight:600;}
.pp-acc-sum-side{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:#475569;font-variant-numeric:tabular-nums;}
.pp-acc-body{padding:2px 16px 16px;border-top:1px dashed #e2e8f0;}
.pp-acc-body .rule{margin-top:12px;}
.pp-acc .pp-grid2{margin-top:10px;}

/* ===== 2026-12 小白友好改版 ===== */
body{overflow-x:hidden}
.pp-new{max-width:100%;overflow-x:clip}
.pp-top{background:linear-gradient(135deg,#0b1f3a 0%,#12324a 50%,#0f766e 100%);color:#fff;border-radius:20px;padding:22px 24px 20px;margin:6px 0 14px;}
.pp-top .eyebrow{font-size:11.5px;font-weight:800;letter-spacing:.08em;color:#99f6e4;text-transform:uppercase;}
.pp-top h1{margin:6px 0 8px;font-size:25px;line-height:1.35;font-weight:800;letter-spacing:-.3px;}
.pp-top p{margin:0;font-size:13px;line-height:1.8;color:#dbeafe;max-width:900px;}
.pp-top-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;}
.pp-btn{display:inline-flex;align-items:center;gap:5px;padding:8px 14px;border-radius:999px;font-size:12.5px;font-weight:800;text-decoration:none;line-height:1.4;white-space:nowrap;}
.pp-btn.primary{background:#fde68a;color:#78350f;}
.pp-btn.ghost{background:rgba(255,255,255,.12);color:#fff;border:1px solid rgba(255,255,255,.25);}
.pp-btn:hover{filter:brightness(1.04);}
.pp-overview{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:15px;}
.pp-stat{background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.18);border-radius:13px;padding:10px 12px;min-width:0;}
.pp-stat .k{font-size:11px;color:#bfdbfe;font-weight:700;}
.pp-stat .v{font-size:20px;font-weight:800;line-height:1.35;margin-top:3px;color:#fff;font-variant-numeric:tabular-nums;word-break:break-word;}
.pp-stat .n{font-size:10.5px;color:#cbd5e1;line-height:1.5;margin-top:2px;}
@media(max-width:860px){.pp-overview{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:520px){.pp-top{padding:18px 16px;border-radius:16px;}.pp-top h1{font-size:21px;}.pp-overview{gap:8px;}.pp-stat{padding:9px 10px;}.pp-stat .v{font-size:17px;}.pp-btn{padding:7px 11px;font-size:12px;}}
.pp-softnote{background:#fff7ed;border:1px solid #fed7aa;border-radius:12px;padding:9px 13px;font-size:12px;line-height:1.7;color:#9a3412;margin:0 0 14px;}
.pp-softnote a{color:#9a3412;font-weight:800;text-decoration:underline;}
.pp-newbox{background:#fff;border:1px solid #fecdd3;border-radius:16px;padding:14px 16px;margin:0 0 14px;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.pp-newbox h2{margin:0 0 4px;font-size:16px;font-weight:800;color:#881337;}
.pp-newbox .lead{font-size:12px;color:#64748b;line-height:1.7;margin:0 0 10px;}
.pp-newgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;}
@media(max-width:820px){.pp-newgrid{grid-template-columns:1fr;}}
.pp-newcard{background:#fff7f8;border:1px solid #fecdd3;border-radius:13px;padding:11px 12px;min-width:0;}
.pp-newcard h3{margin:0 0 4px;font-size:13.5px;font-weight:800;color:#9f1239;}
.pp-newcard p{margin:0;font-size:11.5px;line-height:1.7;color:#475569;}
.pp-stockchips{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0 4px;}
.pp-stockchips span{font-size:11px;font-weight:700;color:#9f1239;background:#fff;border:1px solid #fecdd3;border-radius:999px;padding:2px 8px;line-height:1.5;}
.pp-card{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:0 0 14px;box-shadow:0 1px 2px rgba(15,23,42,.03);}
.pp-card-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;margin-bottom:6px;}
.pp-card-head h2{margin:0;font-size:17px;font-weight:800;color:#0f172a;}
.pp-card-head .hint{font-size:11.5px;color:#94a3b8;font-weight:600;}
.pp-card .lead{font-size:12.5px;color:#64748b;line-height:1.75;margin:0 0 10px;}
.pp-planbox{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:10px 0;}
@media(max-width:680px){.pp-planbox{grid-template-columns:1fr;}}
.pp-planbox > div{background:#f8fafc;border:1px solid #e2e8f0;border-radius:11px;padding:9px 11px;min-width:0;}
.pp-planbox .k{font-size:11px;color:#64748b;font-weight:700;}
.pp-planbox .v{font-size:16px;font-weight:800;color:#0f172a;margin-top:2px;line-height:1.4;font-variant-numeric:tabular-nums;}
.pp-planbox .n{font-size:10.5px;color:#94a3b8;margin-top:2px;line-height:1.5;}
.pp-scrollx{overflow-x:auto;max-width:100%;border:1px solid #e2e8f0;border-radius:12px;background:#fff;}
table.pp-clean{border-collapse:collapse;width:100%;font-size:12px;background:#fff;}
table.pp-clean th{text-align:left;padding:8px 9px;color:#64748b;font-weight:700;background:#f8fafc;border-bottom:1px solid #e2e8f0;white-space:nowrap;position:sticky;top:0;z-index:1;}
table.pp-clean td{padding:8px 9px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:middle;line-height:1.55;}
table.pp-clean tr:last-child td{border-bottom:none;}
table.pp-clean td.r,table.pp-clean th.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
.pp-scrollhint{font-size:11px;color:#94a3b8;margin:4px 0 0;}
.pp-rankname{font-weight:800;color:#0f172a;line-height:1.45;}
.pp-ranksub{font-size:10.5px;color:#94a3b8;margin-top:1px;line-height:1.45;}
.pp-medal{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:8px;background:#f1f5f9;color:#475569;font-size:11px;font-weight:800;}
.pp-medal.top{background:#fef3c7;color:#92400e;}
.pp-fold{background:#fff;border:1px solid #e6eaf2;border-radius:14px;margin:8px 0;padding:0 15px;box-shadow:0 1px 2px rgba(15,23,42,.02);}
.pp-fold > summary{cursor:pointer;list-style:none;padding:13px 0;font-size:14px;font-weight:800;color:#334155;display:flex;justify-content:space-between;align-items:center;gap:10px;}
.pp-fold > summary::-webkit-details-marker{display:none;}
.pp-fold > summary:after{content:"展开 ▾";font-size:11px;color:#94a3b8;font-weight:600;white-space:nowrap;}
.pp-fold[open] > summary:after{content:"收起 ▴";}
.pp-fold[open] > summary{border-bottom:1px dashed #e2e8f0;margin-bottom:8px;}
.pp-fold > .pp-sec{border:none;box-shadow:none;padding:0 0 10px;margin:0;background:transparent;}
.pp-fold > .pp-sec > h3{font-size:14px;}
.pp-advtitle{margin:18px 0 7px;font-size:14px;font-weight:800;color:#334155;display:flex;align-items:center;gap:7px;}
.pp-advtitle:before{content:"";width:4px;height:14px;border-radius:2px;background:#94a3b8;display:inline-block;}
.pp-advhint{font-size:11.5px;color:#94a3b8;margin:0 0 6px;line-height:1.65;}
"""


def _esc(v: Any) -> str:
    return html.escape("" if v is None else str(v))


def _num(v: Any, nd: int = 2) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):,.{nd}f}"
    except Exception:
        return "—"


def _money(v: Any) -> str:
    if v is None:
        return "—"
    try:
        return f"¥{float(v):,.2f}"
    except Exception:
        return "—"


def _wan(v: Any) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
        return f"{x / 10000.0:,.2f} 万"
    except Exception:
        return "—"


def _pct(v: Any, nd: int = 2, plus: bool = True, cls: bool = True) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except Exception:
        return "—"
    sign = "+" if (plus and x > 0) else ""
    txt = f"{sign}{x:.{nd}f}%"
    if cls and abs(x) > 1e-9:
        return f'<span class="{"up" if x > 0 else "down"}">{txt}</span>'
    return txt


def _code_link(code: str, name: str, href: str = "") -> str:
    nm = _esc(name or code)
    if href:
        return f'<a class="pp-name" href="{_esc(href)}">{nm}</a><div class="pp-code">{_esc(code)}</div>'
    return f'<span class="pp-name">{nm}</span><div class="pp-code">{_esc(code)}</div>'


def _side_badge(side: str) -> str:
    side = (side or "").upper()
    if side == "BUY":
        return '<span class="pp-order-buy">买入</span>'
    if side == "SELL":
        return '<span class="pp-order-sell">卖出</span>'
    return _esc(side)


def _svg_equity(rep: Dict[str, Any]) -> str:
    strategies = [s for s in (rep.get("strategies") or []) if (s.get("history") or {}).get("equity")]
    if not strategies:
        return ""
    strategies = sorted(
        strategies,
        key=lambda s: (((s.get("history") or {}).get("metrics") or {}).get("total_ret") or -999),
        reverse=True,
    )[:6]
    eq0 = ((strategies[0].get("history") or {}).get("equity")) or []
    dates = [p.get("date") for p in eq0 if p.get("date")]
    if len(dates) < 2:
        return ""
    series: List[Dict[str, Any]] = []
    for s in strategies:
        vals = {str(p.get("date")): float(p.get("nav") or 0) for p in ((s.get("history") or {}).get("equity") or [])}
        series.append({"name": s.get("name"), "color": s.get("color") or "#2563eb", "map": vals})
    bench_curve = ((rep.get("benchmark") or {}).get("curve")) or []
    bench_map = {str(p.get("date")): float(p.get("nav") or 0) for p in bench_curve}
    series.append({"name": (rep.get("benchmark") or {}).get("name") or "基准", "color": "#94a3b8", "map": bench_map, "dash": True})

    all_vals = [v for s in series for v in s["map"].values() if v and v > 0]
    if not all_vals:
        return ""
    lo = min(all_vals)
    hi = max(all_vals)
    span = max(hi - lo, 0.05)
    lo = lo - span * 0.10
    hi = hi + span * 0.10
    W, H = 1120, 340
    pl, pr, pt, pb = 52, 18, 20, 30
    iw, ih = W - pl - pr, H - pt - pb
    n = len(dates)
    idx = {d: i for i, d in enumerate(dates)}

    def X(i: int) -> float:
        return pl + (i / max(n - 1, 1)) * iw

    def Y(v: float) -> float:
        return pt + (hi - v) / (hi - lo) * ih

    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="量化策略历史净值曲线">']
    # grid + y labels
    for k in range(5):
        val = lo + (hi - lo) * k / 4.0
        yy = Y(val)
        out.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{W-pr}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{pl-6}" y="{yy+4:.1f}" text-anchor="end" font-size="10.5" fill="#94a3b8">{val:.2f}</text>')
    # x labels
    for i in sorted({0, n // 2, n - 1}):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        tx = pl if i == 0 else (W - pr if i == n - 1 else X(i))
        out.append(f'<text x="{tx:.1f}" y="{H-8}" text-anchor="{anchor}" font-size="10.5" fill="#94a3b8">{_esc(dates[i])}</text>')
    # baseline 1.0
    if lo < 1.0 < hi:
        out.append(f'<line x1="{pl}" y1="{Y(1.0):.1f}" x2="{W-pr}" y2="{Y(1.0):.1f}" stroke="#cbd5e1" stroke-dasharray="3 4" stroke-width="1"/>')
    for s in series:
        pts = []
        last = None
        for i, d in enumerate(dates):
            v = s["map"].get(d)
            if v is None:
                v = last
            else:
                last = v
            if v is not None and v > 0:
                pts.append((X(i), Y(v)))
        if not pts:
            continue
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        dash = ' stroke-dasharray="6 4"' if s.get("dash") else ""
        out.append(f'<polyline points="{path}" fill="none" stroke="{s["color"]}" stroke-width="2.4"{dash} stroke-linejoin="round" stroke-linecap="round"/>')
        # 末端标签
        lx, ly = pts[-1]
        out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.2" fill="{s["color"]}"/>')
    out.append(f'<text x="{pl}" y="13" font-size="10.5" fill="#94a3b8">净值（{_esc(dates[0])} = 1.00；仅显示历史收益前 6 名 + 基准）</text>')
    out.append("</svg>")
    legend = "".join(
        f'<span><i class="pp-dot" style="background:{s["color"]};"></i>{_esc(s["name"])}'
        + (f' <b>{s["map"].get(dates[-1], 0):.2f}</b>' if s["map"].get(dates[-1]) else "")
        + "</span>"
        for s in series
    )
    return f'<div class="pp-svg">{"".join(out)}</div><div class="pp-legend">{legend}</div>'


def _render_kpis(rep: Dict[str, Any]) -> str:
    live = rep.get("live_summary") or {}
    strat = rep.get("strategies") or []
    n_strat = live.get("strategy_count") or len(strat)
    hist_strats = [s for s in strat if ((s.get("history") or {}).get("metrics"))]
    n_hist = live.get("history_backtest_count") or len(hist_strats)
    n_fwd = live.get("forward_only_count") or max(n_strat - n_hist, 0)
    bench = (rep.get("benchmark") or {}).get("metrics") or {}
    hist_best = max(hist_strats, key=lambda s: ((s.get("history") or {}).get("metrics") or {}).get("total_ret") or -999) if hist_strats else {}
    hb = (hist_best.get("history") or {}).get("metrics") or {}
    worst_dd = min([((s.get("history") or {}).get("metrics") or {}).get("max_dd") or 0 for s in hist_strats] or [0])
    pending = live.get("pending_orders") or 0
    cards = [
        ("#2563eb", "全策略模拟总权益", _money(live.get("equity")), f"{n_strat} 个独立账户 × 100 万（{n_hist} 套可回测 + {n_fwd} 套仅前向）"),
        ("#0f766e", "模拟盘累计收益", _pct(live.get("total_ret")), f"前向模拟盘自 {_esc(live.get('created_date') or '—')} 启动，仅统计启动后的真实行情"),
        ("#dc2626", f"历史回测最佳 · {hist_best.get('name', '—')}", _pct(hb.get("total_ret")), f"年化 {_pct(hb.get('ann_ret'))} · 最大回撤 {_pct(hb.get('max_dd'))}" + (" · ⚠含后视镜偏差" if hist_best.get("bias_note") else "")),
        ("#64748b", "同期沪深300ETF", _pct(bench.get("total_ret")), f"年化 {_pct(bench.get('ann_ret'))} · 最大回撤 {_pct(bench.get('max_dd'))}"),
        ("#b45309", f"历史最大回撤（可回测 {n_hist} 套最差）", _pct(worst_dd), "仅统计有历史回测的规则；高收益往往伴随高波动"),
        ("#7c3aed", "下一交易日模拟指令", f"{pending} 单", "全部账户统一在下一交易日开盘按规则模拟执行"),
    ]
    html_cards = "".join(
        f'<div class="pp-kpi" style="--c:{c};"><div class="k">{_esc(k)}</div><div class="v">{v}</div><div class="n">{n}</div></div>'
        for c, k, v, n in cards
    )
    return f'<div class="pp-kpis">{html_cards}</div>'


_GROUP_ORDER = [
    "核心量化策略", "策略库·价格类", "策略库·财务与事件",
    "三视角评分", "首页联动策略", "因子验证三方案", "固定大资金方案",
    "短期博弈", "中期波段", "长期价值",
]


def _group_strategies(strat: List[Dict[str, Any]]) -> List[tuple]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for s in strat:
        key = str(s.get("group") or s.get("horizon_label") or s.get("horizon") or "其他")
        groups.setdefault(key, []).append(s)
    out = [(g, groups[g]) for g in _GROUP_ORDER if g in groups]
    out.extend((g, v) for g, v in groups.items() if g not in _GROUP_ORDER)
    return out


def _render_live_cards(rep: Dict[str, Any]) -> str:
    strat = rep.get("strategies") or []
    live_sum = rep.get("live_summary") or {}
    n_strat = live_sum.get("strategy_count") or len(strat)
    n_hist = live_sum.get("history_backtest_count") or sum(1 for s in strat if s.get("history_available"))
    n_fwd = live_sum.get("forward_only_count") or max(n_strat - n_hist, 0)
    groups = _group_strategies(strat)
    group_idx = {g: i for i, (g, _) in enumerate(groups)}

    def _sort_key(s: Dict[str, Any]) -> tuple:
        lv = s.get("live") or {}
        g = str(s.get("group") or "")
        return (-float(lv.get("total_ret") or 0), group_idx.get(g, 99))

    ranked = sorted(strat, key=_sort_key)
    out = ['<div class="pp-sec" id="live">']
    out.append(f'<h3>全部策略前向模拟总览（{n_strat} 套账户）</h3>')
    out.append(
        f'<p class="desc">同一套真实行情、同一交易日历、同一个起点（{_esc(live_sum.get("created_date") or "—")}），'
        f'每套策略独立 100 万虚拟资金并行运行。表格按前向累计收益从高到低排序；'
        '点击策略名跳到下方折叠明细。刚启动时首批委托在下一交易日开盘成交后才会产生盈亏，后续每天盘后自动更新净值、持仓和委托。</p>'
    )
    out.append('<div class="pp-group-links">' + "".join(
        f'<a href="#grp-{i}">{_esc(g)} · {len(items)}套</a>' for i, (g, items) in enumerate(groups)
    ) + "</div>")
    out.append('<div class="pp-overview-scroll"><table class="pp-mini" style="min-width:900px;"><thead><tr>'
               '<th>策略</th><th>分组</th><th class="r">前向权益</th><th class="r">前向累计</th>'
               '<th class="r">持仓</th><th class="r">待执行</th><th class="r">历史回测</th><th>数据性质</th></tr></thead><tbody>')
    for s in ranked:
        lv = s.get("live") or {}
        hm = (s.get("history") or {}).get("metrics") or {}
        pos_n = len(lv.get("positions") or [])
        order_n = len(lv.get("pending_orders") or [])
        color = s.get("color") or "#2563eb"
        hist_txt = _pct(hm.get("total_ret")) if hm else "—"
        nature = (
            '<span class="pp-tag back">可回测</span>' if s.get("history_available")
            else '<span class="pp-tag forward">仅前向</span>'
        )
        out.append(
            f'<tr style="border-left:4px solid {_esc(color)};">'
            f'<td><a class="pp-name" href="#s-{_esc(s.get("id"))}" style="color:{_esc(color)};">{_esc(s.get("name"))}</a>'
            f'<div class="pp-sub">{_esc(s.get("tag"))}</div></td>'
            f'<td><span class="pp-sub">{_esc(s.get("group") or "")}</span></td>'
            f'<td class="r"><b>{_wan(lv.get("equity"))}</b></td>'
            f'<td class="r"><b>{_pct(lv.get("total_ret"))}</b></td>'
            f'<td class="r">{pos_n}</td><td class="r">{order_n}</td>'
            f'<td class="r">{hist_txt}</td><td>{nature}</td></tr>'
        )
    out.append("</tbody></table></div>")
    out.append(
        f'<div class="pp-rule"><b>怎么理解这个榜单：</b>{n_hist} 套价格/核心规则有历史回测作参照；'
        f'其余 {n_fwd} 套依赖当前财务/评分快照或固定四股组合，缺少历史快照，<b>只记录启动后的真实前向表现</b>，'
        '不用当前快照回填过去制造虚假的好收益。前向时间还短时，排名先后只代表波动，不代表策略有效。</div>'
    )
    out.append("</div>")
    return "".join(out)


def _render_orders(rep: Dict[str, Any]) -> str:
    rows: List[str] = []
    total_buy = 0.0
    total_sell = 0.0
    for s in rep.get("strategies") or []:
        lv = s.get("live") or {}
        for o in lv.get("pending_orders") or []:
            side = str(o.get("side") or "").upper()
            amt = float(o.get("amount") or o.get("est_amount") or 0)
            if side == "BUY":
                total_buy += amt
                qty = f'买入金额 {_wan(o.get("amount"))}'
                if o.get("gap_max") is not None:
                    rule = f'T+1 开盘涨幅 0~{float(o.get("gap_max") or 0) * 100:.0f}% 且非涨停才成交；不符合则放弃'
                else:
                    rule = "下一交易日开盘价成交；一字涨停买不到则跳过"
            else:
                total_sell += amt
                qty = f'{_num(o.get("shares"), 0)} 股（约 {_wan(o.get("est_amount"))}）'
                rule = "下一交易日开盘价成交；一字跌停卖不出则顺延"
            rows.append(
                f'<tr><td><b style="color:{_esc(s.get("color"))};">{_esc(s.get("name"))}</b></td>'
                f'<td>{_side_badge(side)}</td>'
                f'<td><span class="pp-name">{_esc(o.get("name"))}</span><div class="pp-code">{_esc(o.get("code"))}</div></td>'
                f'<td class="r">{_esc(qty)}</td>'
                f'<td class="r">{_num(o.get("price_hint"))}</td>'
                f'<td>{_esc(o.get("reason"))}</td>'
                f'<td><span class="pp-sub">{_esc(rule)}</span></td></tr>'
            )
    out = ['<div class="pp-sec" id="orders">']
    out.append('<h3>下一交易日开盘操作清单（系统自动模拟执行）</h3>')
    out.append(
        f'<p class="desc">信号日 {_esc((rep.get("asof") or "—"))} 收盘生成，下一交易日 09:30 开盘按前复权开盘价成交'
        f'（买价加 0.05% 滑点、卖价减 0.05% 滑点），并扣佣金、印花税和过户费。'
        f'本批合计：买入约 <b>{_wan(total_buy)}</b>，卖出约 <b>{_wan(total_sell)}</b>。</p>'
    )
    if rows:
        out.append(
            '<div class="pp-orders-scroll"><table class="cp-t" style="min-width:980px;"><thead><tr>'
            '<th>策略账户</th><th>操作</th><th>股票</th><th class="r">委托数量 / 金额</th><th class="r">参考价</th>'
            '<th>触发原因</th><th>执行规则</th></tr></thead><tbody>'
            + "".join(rows)
            + "</tbody></table></div>"
        )
        out.append(
            '<div class="pp-rule"><b>注意：</b>以上全部是模拟盘委托，不是实盘下单。账户保留现金是策略的一部分：'
            '沪深300ETF 跌破某策略对应的均线时，该策略自动把最多持仓数降到 2~3 只；'
            '龙虎榜跟单还必须满足次日高开 0~5%，因此经常只有部分账户出手，并非满仓梭哈；'
            '后续调仓日会重新计算。</div>'
        )
    else:
        out.append('<div class="pp-empty">下一交易日没有待执行委托。持仓按规则继续持有，直到下一次定期调仓或触发止损。</div>')
    out.append("</div>")
    return "".join(out)


def _render_comparison(rep: Dict[str, Any]) -> str:
    strat = rep.get("strategies") or []
    hist_strats = [s for s in strat if (s.get("history") or {}).get("metrics")]
    n_hist = len(hist_strats)
    n_fwd = len(strat) - n_hist
    bench = (rep.get("benchmark") or {}).get("metrics") or {}
    rows = []
    for s in hist_strats:
        m = (s.get("history") or {}).get("metrics") or {}
        is_lhb = str(s.get("kind") or "") == "lhb"
        reb = "事件驱动" if is_lhb else f'{int(s.get("rebalance_days") or 0)} 日'
        stop_txt = "不设固定" if not float(s.get("stop_loss") or 0) else f'-{_num(float(s.get("stop_loss") or 0) * 100, 0)}%'
        rows.append(
            f'<tr style="border-left:4px solid {_esc(s.get("color"))};">'
            f'<td><b style="color:{_esc(s.get("color"))};">{_esc(s.get("name"))}</b><div class="pp-sub">{_esc(s.get("horizon_label") or "")} · {_esc(s.get("group") or "")}</div></td>'
            f'<td>{reb}</td>'
            f'<td class="r">{stop_txt}</td>'
            f'<td class="r"><b>{_pct(m.get("total_ret"))}</b></td>'
            f'<td class="r">{_pct(m.get("ann_ret"))}</td>'
            f'<td class="r">{_pct(m.get("max_dd"))}</td>'
            f'<td class="r">{_num(m.get("sharpe"))}</td>'
            f'<td class="r">{_num(m.get("win_rate"), 1)}%</td>'
            f'<td class="r">{_num(m.get("trades"), 0)}</td>'
            f'<td class="r">{_num(m.get("profit_factor"))}</td>'
            f'<td class="r">{_money(m.get("final_equity"))}</td></tr>'
        )
    rows.append(
        f'<tr style="border-left:4px solid #94a3b8;background:#f8fafc;">'
        f'<td><b>{_esc((rep.get("benchmark") or {}).get("name") or "沪深300ETF")}（买入持有）</b>'
        f'<div class="pp-sub">{_esc((rep.get("benchmark") or {}).get("code") or "510300")} · 前复权</div></td>'
        f'<td>不调仓</td><td class="r">—</td>'
        f'<td class="r"><b>{_pct(bench.get("total_ret"))}</b></td>'
        f'<td class="r">{_pct(bench.get("ann_ret"))}</td>'
        f'<td class="r">{_pct(bench.get("max_dd"))}</td>'
        f'<td class="r">{_num(bench.get("sharpe"))}</td>'
        f'<td class="r">—</td><td class="r">—</td><td class="r">—</td>'
        f'<td class="r">{_money(bench.get("final_equity"))}</td></tr>'
    )
    win = rep.get("window") or {}
    out = ['<div class="pp-sec" id="history">']
    out.append(f'<h3>历史回测对比：{n_hist} 套可回测规则（另有 {n_fwd} 套仅前向）</h3>')
    out.append(
        f'<p class="desc">回测区间 {_esc(win.get("start", "—"))} ~ {_esc(win.get("end", "—"))}'
        f'（{win.get("trading_days", "—")} 个交易日），每套从 100 万开始，T+1 开盘成交、扣全部成本。'
        '胜率 = 已平仓交易中盈利笔数占比；夏普按无风险利率 2% 估算。'
        '另有 ' + str(n_fwd) + ' 套（策略库财务信号、三视角评分、因子验证、固定组合）缺少历史快照，不参与本表，只在上方前向榜单和下方明细中跟踪。</p>'
    )
    out.append(
        '<div class="cp-scroll"><table class="cp-t" style="min-width:1080px;"><thead><tr>'
        '<th>策略</th><th>调仓周期</th><th class="r">止损</th><th class="r">累计收益</th><th class="r">年化</th>'
        '<th class="r">最大回撤</th><th class="r">夏普</th><th class="r">平仓胜率</th><th class="r">平仓笔数</th>'
        '<th class="r">盈亏比</th><th class="r">期末权益</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )
    out.append(f"<h3 style='margin-top:18px;'>历史回测收益前 6 名净值曲线（归一为 1.0）</h3>")
    out.append(_svg_equity(rep))
    if hist_strats:
        ranked = sorted(hist_strats, key=lambda s: ((s.get("history") or {}).get("metrics") or {}).get("total_ret") or -999, reverse=True)
        parts = []
        for s in ranked[:3]:
            mm = (s.get("history") or {}).get("metrics") or {}
            parts.append(
                f"<b>{_esc(s.get('name'))}</b> 累计 {_pct(mm.get('total_ret'))}、最大回撤 {_pct(mm.get('max_dd'))}、"
                f"平仓胜率 {_num(mm.get('win_rate'), 1)}%"
            )
        worst = ranked[-1] if ranked else {}
        wm = (worst.get("history") or {}).get("metrics") or {}
        out.append(
            '<div class="pp-rule"><b>怎么读：</b>历史回测前三名：'
            + "；".join(parts)
            + f"；同期垫底是 <b>{_esc(worst.get('name'))} {_pct(wm.get('total_ret'))}</b>。"
            + "收益越高往往回撤越大，没有“全都最好”的策略；也不要用历史冠军直接替代前向结果。</div>"
        )
    out.append("</div>")
    return "".join(out)


def _render_holdings_table(s: Dict[str, Any], universe_href: Dict[str, str]) -> str:
    pos = ((s.get("live") or {}).get("positions")) or []
    if not pos:
        return '<div class="pp-empty">尚未持仓。首批信号已生成，下一交易日开盘后才会出现持仓。</div>'
    rows = []
    for p in pos:
        href = universe_href.get(str(p.get("code")), "")
        rows.append(
            f'<tr><td>{_code_link(str(p.get("code")), str(p.get("name")), href)}</td>'
            f'<td class="r">{_num(p.get("shares"), 0)}</td>'
            f'<td class="r">{_num(p.get("cost_price"))}</td>'
            f'<td class="r">{_num(p.get("price"))}</td>'
            f'<td class="r">{_wan(p.get("market_value"))}</td>'
            f'<td class="r">{_num(p.get("weight"), 1)}%</td>'
            f'<td class="r">{_pct(p.get("pnl_pct"))}</td>'
            f'<td class="r">{_num(p.get("hold_days"), 0)} 日</td></tr>'
        )
    return (
        '<div class="cp-scroll"><table class="pp-mini" style="min-width:640px;"><thead><tr>'
        '<th>股票</th><th class="r">股数</th><th class="r">成本价</th><th class="r">最新价</th>'
        '<th class="r">市值</th><th class="r">占比</th><th class="r">盈亏</th><th class="r">持有</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_trades_table(trades: List[Dict[str, Any]], universe_href: Dict[str, str], label: str = "") -> str:
    if not trades:
        return '<div class="pp-empty">暂无成交记录。</div>'
    rows = []
    for t in trades:
        href = universe_href.get(str(t.get("code")), "")
        pnl = f'<span class="{"up" if float(t.get("pnl") or 0) > 0 else "down"}">{_pct(t.get("pnl_pct"))}</span>' if t.get("pnl_pct") is not None else "—"
        rows.append(
            f'<tr><td class="r">{_esc(t.get("date"))}</td>'
            f'<td>{_side_badge(str(t.get("side") or ""))}</td>'
            f'<td>{_code_link(str(t.get("code")), str(t.get("name")), href)}</td>'
            f'<td class="r">{_num(t.get("price"), 3)}</td>'
            f'<td class="r">{_num(t.get("shares"), 0)}</td>'
            f'<td class="r">{pnl}</td>'
            f'<td style="word-break:break-word;"><span class="pp-sub">{_esc(t.get("reason"))}</span></td></tr>'
        )
    return (
        '<div class="cp-scroll"><table class="pp-mini" style="width:100%;">'
        '<thead><tr><th>日期</th><th>方向</th><th>股票</th><th class="r">成交价</th><th class="r">股数</th>'
        '<th class="r">盈亏</th><th>原因</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _render_strategies(rep: Dict[str, Any], universe_href: Dict[str, str]) -> str:
    strat = rep.get("strategies") or []
    out: List[str] = []
    for gi, (gname, items) in enumerate(_group_strategies(strat)):
        out.append(
            f'<div class="pp-group-title" id="grp-{gi}" style="margin-top:18px;">{_esc(gname)}'
            f'<span>{len(items)} 套策略 · 点击展开明细</span></div>'
        )
        for s in items:
            sid = s.get("id")
            lv = s.get("live") or {}
            hist = s.get("history") or {}
            m = hist.get("metrics") or {}
            has_hist = bool(s.get("history_available") and m)
            color = s.get("color") or "#2563eb"
            pos_n = len(lv.get("positions") or [])
            order_n = len(lv.get("pending_orders") or [])
            nature = (
                '<span class="pp-tag back">可回测</span>' if has_hist
                else '<span class="pp-tag forward">仅前向</span>'
            )
            out.append(f'<details class="pp-sec pp-stratum pp-acc" id="s-{_esc(sid)}" style="--c:{color};">')
            out.append(
                '<summary>'
                f'<span class="pp-acc-sum-main"><span class="nm" style="color:{_esc(color)};">{_esc(s.get("name"))}</span>'
                f'<span class="tag">{_esc(s.get("tag"))}</span></span>'
                f'<span class="pp-acc-sum-side"><span>前向 <b>{_money(lv.get("equity"))}</b></span>'
                f'<span>{_pct(lv.get("total_ret"))}</span>'
                f'<span>{pos_n} 只持仓</span><span>{order_n} 单待执行</span>{nature}</span>'
                '</summary>'
            )
            out.append('<div class="pp-acc-body">')
            out.append(
                f'<div class="rule"><b>选股/信号：</b>{_esc(s.get("rule"))}<br>'
                f'<b>风控：</b>{_esc(s.get("regime_rule"))} {_esc(s.get("stop_rule"))}</div>'
            )
            if has_hist:
                out.append(
                    '<div class="pp-chips" style="margin-top:8px;">'
                    f'<span class="pp-chip">历史回测 {_pct(m.get("total_ret"))}</span>'
                    f'<span class="pp-chip">年化 {_pct(m.get("ann_ret"))}</span>'
                    f'<span class="pp-chip">回撤 {_pct(m.get("max_dd"))}</span>'
                    f'<span class="pp-chip">胜率 {_num(m.get("win_rate"), 1)}%</span></div>'
                )
            else:
                out.append(
                    '<div class="pp-chips" style="margin-top:8px;">'
                    '<span class="pp-chip">仅前向模拟</span>'
                    f'<span class="pp-chip">启动 {_esc(lv.get("created_date") or "—")}</span>'
                    '<span class="pp-chip">不回填历史</span></div>'
                )
            if s.get("bias_note"):
                out.append(f'<div class="pp-warnbox"><b>偏差提示：</b>{_esc(s.get("bias_note"))}</div>')
            cov = s.get("coverage") or {}
            if cov:
                fields = "、".join(cov.get("required_fields") or [])
                out.append(
                    '<div class="pp-chips" style="margin-top:8px;">'
                    f'<span class="pp-chip">财务覆盖 {_num(cov.get("coverage_pct"), 1)}%</span>'
                    f'<span class="pp-chip">缺失弃权 {int(cov.get("abstained") or 0)} 只</span>'
                    f'<span class="pp-chip">必需字段：{_esc(fields)}</span></div>'
                )
            out.append('<div class="pp-grid2">')
            out.append(
                '<div class="pp-box"><h4>当前模拟持仓<span>'
                + _money(lv.get("equity"))
                + ' · 现金 ' + _wan(lv.get("cash"))
                + '</span></h4>'
                + _render_holdings_table(s, universe_href)
                + "</div>"
            )
            live_trades = lv.get("trades_recent") or []
            if live_trades:
                out.append(
                    '<div class="pp-box"><h4>模拟盘成交记录<span>前向模拟，最近 ' + str(len(live_trades)) + ' 笔</span></h4>'
                    + _render_trades_table(live_trades, universe_href)
                    + "</div>"
                )
            elif has_hist:
                out.append(
                    '<div class="pp-box"><h4>历史回测最近交易<span>示例，真实模拟盘成交后这里会显示模拟盘记录</span></h4>'
                    + _render_trades_table(hist.get("recent_trades") or [], universe_href)
                    + "</div>"
                )
            else:
                out.append(
                    '<div class="pp-box"><h4>模拟盘成交记录<span>仅前向模拟</span></h4>'
                    '<div class="pp-empty">尚未成交。首批信号已生成，下一交易日开盘后才会有模拟成交记录。</div></div>'
                )
            out.append("</div>")
            months = hist.get("monthly") or []
            if months:
                chips = "".join(
                    f'<span class="{"up" if float(mo.get("ret") or 0) > 0 else ("down" if float(mo.get("ret") or 0) < 0 else "")}">'
                    f'{_esc(mo.get("month"))} {_pct(mo.get("ret"), 1, plus=False, cls=False)}</span>'
                    for mo in months
                )
                out.append(f'<div class="pp-details"><details><summary>查看历史回测月度收益（{len(months)} 个月）</summary><div class="pp-month">{chips}</div></details></div>')
            out.append("</div></details>")
    return "".join(out)


def _render_selector_chart(sel: Dict[str, Any]) -> str:
    ports = {p.get("id"): p for p in (sel.get("portfolios") or []) if isinstance(p, dict)}
    method = sel.get("method") or {}
    n_tr = len(sel.get("pool_trusted") or [])
    rb = int(method.get("rebalance_days") or 20)
    topk = int(method.get("top_k") or 3)
    friendly = {
        "trusted_top3": f"主方案：每{rb}日挑前{topk}",
        "equal_trusted": f"对照：平均买{n_tr}套",
        "benchmark": "对照：买沪深300ETF",
        "all_top3": "含偏差全策略（仅参考）",
    }
    specs = [
        ("trusted_top3", "#2563eb", False),
        ("equal_trusted", "#0f766e", False),
        ("benchmark", "#94a3b8", True),
        ("all_top3", "#d97706", True),
    ]
    series = []
    for pid, color, dash in specs:
        p = ports.get(pid) or {}
        curve = p.get("curve") or []
        if not curve:
            continue
        mp = {str(e.get("date")): float(e.get("nav") or 0.0) * 10000.0 for e in curve}
        series.append({
            "name": friendly.get(pid) or p.get("name") or pid,
            "color": color,
            "dash": dash,
            "bold": pid == "trusted_top3",
            "map": mp,
        })
    if not series:
        return ""
    dates = [str(e.get("date")) for e in (ports.get("trusted_top3") or {}).get("curve") or []]
    if len(dates) < 2:
        return ""
    all_vals = [v for s in series for v in s["map"].values() if v and v > 0]
    lo, hi = min(all_vals), max(all_vals)
    span = max(hi - lo, 500.0)
    lo -= span * 0.10
    hi += span * 0.12
    W, H = 1120, 350
    pl, pr, pt, pb = 74, 20, 26, 32
    iw, ih = W - pl - pr, H - pt - pb
    n = len(dates)

    def X(i: int) -> float:
        return pl + (i / max(n - 1, 1)) * iw

    def Y(v: float) -> float:
        return pt + (hi - v) / (hi - lo) * ih

    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="1万元本金在滚动优选与对照方案中的变化曲线">']
    for k in range(5):
        val = lo + (hi - lo) * k / 4.0
        yy = Y(val)
        out.append(f'<line x1="{pl}" y1="{yy:.1f}" x2="{W-pr}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        out.append(f'<text x="{pl-8}" y="{yy+4:.1f}" text-anchor="end" font-size="11.5" fill="#64748b">{val/10000:.2f} 万</text>')
    for i in sorted({0, n // 2, n - 1}):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        tx = pl if i == 0 else (W - pr if i == n - 1 else X(i))
        out.append(f'<text x="{tx:.1f}" y="{H-9}" text-anchor="{anchor}" font-size="11.5" fill="#64748b">{_esc(dates[i])}</text>')
    if lo < 10000.0 < hi:
        out.append(f'<line x1="{pl}" y1="{Y(10000.0):.1f}" x2="{W-pr}" y2="{Y(10000.0):.1f}" stroke="#94a3b8" stroke-dasharray="4 4" stroke-width="1"/>')
        out.append(f'<text x="{W-pr-2}" y="{Y(10000.0)-5:.1f}" text-anchor="end" font-size="10.5" fill="#64748b">本金 1 万元</text>')
    for s in series:
        pts = []
        last = None
        for i, d in enumerate(dates):
            v = s["map"].get(d, last)
            if v is not None and v > 0:
                last = v
                pts.append((X(i), Y(v)))
        if not pts:
            continue
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        dash = ' stroke-dasharray="6 4"' if s.get("dash") else ""
        width = "3.2" if s.get("bold") else "2.2"
        out.append(f'<polyline points="{path}" fill="none" stroke="{s["color"]}" stroke-width="{width}"{dash} stroke-linejoin="round" stroke-linecap="round"/>')
        lx, ly = pts[-1]
        out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.4" fill="{s["color"]}"/>')
    out.append(f'<text x="{pl}" y="16" font-size="11.5" fill="#64748b">把 1 万元放进去，后面变成多少钱（起点 {_esc(dates[0])} = 1.00 万）</text>')
    out.append("</svg>")
    legend = "".join(
        f'<span><i class="pp-dot" style="background:{s["color"]};"></i>{_esc(s["name"])}'
        + (f' <b>{s["map"].get(dates[-1], 0) / 10000:.2f} 万</b>' if s["map"].get(dates[-1]) else "")
        + "</span>"
        for s in series
    )
    return f'<div class="pp-svg">{"".join(out)}</div><div class="pp-legend">{legend}</div>'

def _render_selector(rep: Dict[str, Any]) -> str:
    sel = rep.get("strategy_selector") or {}
    if not sel.get("ok"):
        return ""
    ports = [p for p in (sel.get("portfolios") or []) if isinstance(p, dict)]
    by_id = {p.get("id"): p for p in ports}
    main = by_id.get("trusted_top3") or {}
    eq_t = by_id.get("equal_trusted") or {}
    bench = by_id.get("benchmark") or {}
    champ = by_id.get("hindsight_best") or {}
    latest = sel.get("latest") or {}
    picks = latest.get("trusted_picks") or []
    sens = sel.get("sensitivity") or {}
    method = sel.get("method") or {}
    n_tr = len(sel.get("pool_trusted") or [])
    topk = int(method.get("top_k") or 3)
    rb = int(method.get("rebalance_days") or 20)
    lb = int(method.get("lookback") or 60)
    latest_lb = int(latest.get("lookback") or lb)

    def yuan(v: Any) -> str:
        try:
            return f"{10000.0 * (1.0 + float(v) / 100.0):,.0f} 元"
        except Exception:
            return "—"

    def gap_yuan(a: Any, b: Any) -> str:
        try:
            d = 10000.0 * (float(a) - float(b)) / 100.0
            return f"{'多' if d >= 0 else '少'} {abs(d):,.0f} 元"
        except Exception:
            return "—"

    def main_mdd_yuan() -> str:
        try:
            return f"{10000.0 * abs(float(main.get("max_dd"))) / 100.0:,.0f}"
        except Exception:
            return "—"

    out = ['<div class="pp-sec" id="selector">']
    out.append('<h3>历史数据自动筛选最优策略（滚动样本外优选） <span class="pp-sel-tag main">小白也能看懂</span></h3>')
    out.append(
        '<div class="pp-sel-bluf">'
        '<div class="t">先用一句话说清楚</div>'
        f'<p>假设从 {_esc(sel.get("oos_start"))} 拿出 <b>1 万元</b>，每 {rb} 个交易日从可信策略里挑最近 {lb} 日表现最好的 {topk} 套，'
        f'到 {_esc(sel.get("oos_end"))} 会变成 <b>{yuan(main.get("total_ret"))}</b>（{_pct(main.get("total_ret"))}）。'
        f'同样 1 万元如果平均买 {n_tr} 套是 {yuan(eq_t.get("total_ret"))}，买沪深300ETF是 {yuan(bench.get("total_ret"))}。</p>'
        '<p class="small">为什么不能直接看“过去一年谁最赚就买谁”？那等于考试前先看了答案。这里的做法是：每次只拿当时已经发生的数据挑策略，再去跑后面的行情，相当于“没提前看答案的模拟考试”。</p>'
        '</div>'
    )

    out.append('<div class="pp-sel-kpis">')
    cards = [
        ("#2563eb", f"主方案：每 {rb} 日挑前 {topk} 名", _pct(main.get("total_ret")),
         f'1 万元 → {yuan(main.get("total_ret"))} · 年化 {_pct(main.get("ann_ret"))} · 最难受时一度 {_pct(main.get("max_dd"))}'),
        ("#0f766e", f"对照：平均买 {n_tr} 套", _pct(eq_t.get("total_ret")),
         f'1 万元 → {yuan(eq_t.get("total_ret"))} · 不用挑，直接平均买 {n_tr} 套可信策略'),
        ("#64748b", "对照：买沪深300ETF", _pct(bench.get("total_ret")),
         f'1 万元 → {yuan(bench.get("total_ret"))} · 相当于同期直接买大盘'),
        ("#b45309", "事后冠军：不能当真", _pct(champ.get("total_ret")),
         f'1 万元 → {yuan(champ.get("total_ret"))} · 知道答案后才挑得出，事先买不到'),
    ]
    for c, k, v, n in cards:
        out.append(f'<div class="pp-sel-kpi" style="--c:{c};"><div class="k">{_esc(k)}</div><div class="v">{v}</div><div class="n">{n}</div></div>')
    out.append("</div>")
    out.append(
        f'<div class="pp-sel-verdict">📌 按 1 万元算：主方案比“平均买 {n_tr} 套”{gap_yuan(main.get("total_ret"), eq_t.get("total_ret"))}，'
        f'比“买沪深300ETF”{gap_yuan(main.get("total_ret"), bench.get("total_ret"))}。'
        f'但注意：这是过去 {int(sel.get("oos_days") or 0)} 个交易日的模拟结果，不代表以后一定赚钱。</div>'
    )

    # 全宽大图，小白先看趋势
    out.append('<div class="pp-box" style="margin-top:10px;"><h4>这张图怎么看 <span>所有线都从 1 万元开始，越往上越赚钱</span></h4>')
    out.append(_render_selector_chart(sel))
    try:
        main_ret = float(main.get("total_ret"))
        eq_ret = float(eq_t.get("total_ret"))
        bench_ret = float(bench.get("total_ret"))
    except Exception:
        main_ret = eq_ret = bench_ret = 0.0
    blue_vs_green = "最终蓝线高于绿线，说明这段时间挑策略有额外价值；中间也会有跑输的时候。" if main_ret > eq_ret else "最终蓝线没有跑赢绿线，说明这段时间挑策略没带来额外收益。"
    blue_vs_gray = "整段大盘在跌，所以蓝线跑赢大盘很明显。" if bench_ret < 0 else "这段时间大盘也在涨，要看蓝线有没有比灰线涨得更多。"
    out.append(
        '<div class="pp-sel-read">'
        f'<div><b>① 蓝线（主方案）</b>：每 {rb} 日挑前 {topk} 名，最后 1 万元变成约 '
        f'{yuan(main.get("total_ret"))}。</div>'
        f'<div><b>② 和绿线比</b>：绿线是“平均买 {n_tr} 套”。{blue_vs_green}</div>'
        f'<div><b>③ 和灰线比</b>：灰线是沪深300ETF。{blue_vs_gray}'
        '橙虚线是把有偏差的策略也放进来，只能参考，不能当作真实可复制的收益。</div>'
        '</div>'
    )
    out.append("</div>")

    # 最新信号 + 术语翻译
    out.append('<div class="pp-sel-grid" style="margin-top:10px;">')
    out.append('<div class="pp-box pp-sel-latest">')
    out.append(f'<h4>接下来重点看哪 {topk} 套？ <span>截至 {_esc(latest.get("signal_date"))} 收盘</span></h4>')
    out.append(
        f'<div class="d">用截至最新收盘的过去 {latest_lb} 个交易日成绩算出来，下一个观察周期的前 {topk} 名。'
        f'不是让你明天一把买入，只是一个重点观察名单；约 {rb} 个交易日后再重新算一次。</div>'
    )
    if picks:
        out.append('<div class="pp-sel-picks">' + "".join(f'<span>{i}. {_esc(p.get("name"))}</span>' for i, p in enumerate(picks, 1)) + "</div>")
        top_score = max([float(p.get("score") or 0) for p in picks] + [1e-9])
        out.append('<div class="pp-sel-table"><table class="pp-mini"><thead><tr><th>排名</th><th>策略</th><th class="r">近60日涨跌</th><th>综合得分</th></tr></thead><tbody>')
        for i, p in enumerate(picks, 1):
            sc = float(p.get("score") or 0)
            w = max(6.0, min(100.0, sc / top_score * 100.0))
            out.append(
                f'<tr><td><b>{i}</b></td><td><b>{_esc(p.get("name"))}</b>'
                f'<div class="pp-sub">夏普 {_num(p.get("sharpe"), 2)} · 最大回撤 {_pct(p.get("mdd"))}</div></td>'
                f'<td class="r">{_pct(p.get("ret"))}</td>'
                f'<td><div class="pp-sel-score"><div class="bar"><i style="width:{w:.1f}%"></i></div><small>{_num(sc, 2)} 分</small></div></td></tr>'
            )
        out.append("</tbody></table></div>")
        out.append(
            f'<p class="pp-sel-note">综合得分 = 近{latest_lb}日收益排名 40% + 夏普排名 35% + 回撤控制排名 25%；'
            '最高分归一成满分 100% 画成进度条，分数越高代表过去这段时间综合表现越好。</p>'
        )
    else:
        out.append('<div class="pp-empty">暂无最新信号</div>')
    out.append("</div>")

    out.append('<div class="pp-box"><h4>几个词听不懂？看这里 <span>大白话翻译</span></h4>')
    out.append('<div class="pp-sel-gloss">')
    out.append('<div><b>年化收益</b><span>把这段时间的收益折算成“一年能赚多少”，方便不同时间段比较，不是保证每年都赚这么多。</span></div>')
    out.append(f'<div><b>最大回撤</b><span>从最高点跌到最低点的最大幅度。{_pct(main.get("max_dd"))} 就是 1 万元最多一度少了约 {main_mdd_yuan()} 元，用来衡量过程中有多难受。</span></div>')
    out.append('<div><b>夏普比率</b><span>每承受 1 份波动，换来多少收益。数字越高越划算；但不能只看它，要结合最大回撤一起看。</span></div>')
    out.append('<div><b>样本外</b><span>策略是在某一天选出来的，选完之后才发生的行情叫样本外，相当于没提前看答案的考试。</span></div>')
    out.append("</div></div></div>")

    # 简化版对比表：加入“1万元变成”
    out.append('<div class="pp-sel-table" style="margin-top:10px;"><table class="pp-mini"><thead><tr>'
               '<th>方案</th><th>角色</th><th class="r">1万元变成</th><th class="r">收益</th>'
               '<th class="r">最大回撤</th><th>说明</th></tr></thead><tbody>')
    for p in ports:
        pid = str(p.get("id"))
        role = str(p.get("role") or "")
        tag_cls = "main" if pid == "trusted_top3" else ("warn" if ("偏乐观" in role or "不可复制" in role) else "")
        out.append(
            f'<tr class="{"hl" if pid == "trusted_top3" else ""}">'
            f'<td><b>{_esc(p.get("name"))}</b></td>'
            f'<td><span class="pp-sel-tag {tag_cls}">{_esc(role)}</span></td>'
            f'<td class="r"><b>{yuan(p.get("total_ret"))}</b></td>'
            f'<td class="r">{_pct(p.get("total_ret"))}</td>'
            f'<td class="r">{_pct(p.get("max_dd"))}</td>'
            f'<td>{_esc(p.get("note") or "")}</td></tr>'
        )
    out.append("</tbody></table></div>")

    # 进阶内容折叠，避免小白被信息淹没
    rebs = sel.get("rebalances") or []
    out.append(f'<div class="pp-details"><details><summary>给想深入的人看：滚动调仓记录（{len(rebs)} 次，从 {_esc(rebs[0].get("date") if rebs else "—")} 开始）</summary>')
    out.append('<div class="pp-sel-table"><table class="pp-mini"><thead><tr><th>决策日</th><th>当时选出的前 3</th><th>持有区间</th><th class="r">换手</th><th class="r">扣成本</th></tr></thead><tbody>')
    for tr in rebs:
        out.append(
            f'<tr><td>{_esc(tr.get("date"))}</td><td>{_esc("、".join(tr.get("names") or []))}</td>'
            f'<td>{_esc(tr.get("hold_from"))} ~ {_esc(tr.get("hold_to"))}</td>'
            f'<td class="r">{_num(tr.get("turnover"), 3)}</td><td class="r">{_num(tr.get("cost_pct"), 4)}%</td></tr>'
        )
    out.append("</tbody></table></div></details></div>")

    n_excluded = len(sel.get("pool_excluded") or [])
    n_fwd = sum(1 for s in (rep.get("strategies") or []) if s.get("forward_only"))
    if n_fwd:
        pool_note = (
            f'主方案只在 {n_tr} 套有完整历史回测且无/低偏差的价格策略里选。'
            f'其余 {n_excluded} 套不参与历史滚动优选（其中 {n_fwd} 套仅前向、没有历史净值；其余含快照后视镜偏差），只在前向模拟榜单中并行跟踪。'
        )
    else:
        excluded_names = "、".join(x.get("name", "") for x in (sel.get("pool_excluded") or []))
        pool_note = f'主方案只在 {n_tr} 套无偏差策略里选，已剔除：{excluded_names}。'

    out.append('<div class="pp-details"><details><summary>给想深入的人看：规则、参数敏感性、局限说明</summary>')
    out.append(
        f'<p class="pp-sel-note" style="margin-top:8px;">{_esc(pool_note)}'
        f'每个调仓日只看过去 {lb} 个交易日净值，选前 {topk} 名等权持有，'
        f'每 {rb} 个交易日调仓一次；换仓按单边 {_num(method.get("switch_cost_bps"), 1)}bp 扣成本。'
        '各策略内部买卖已各自扣过佣金、印花税、过户费和滑点，这里只额外计策略之间的切换成本。</p>'
    )
    out.append(
        f'<div class="pp-rule"><b>参数敏感性：</b>把“回看 40/60/90 日 × 选 2/3/4 套 × 10/20 日调仓”共 {int(sens.get("count") or 0)} 组常见组合都跑一遍，'
        f'有 {int(sens.get("positive") or 0)} 组样本外为正、{int(sens.get("beat_equal") or 0)} 组跑赢同期可信池等权，'
        f'中位收益 {_num(sens.get("median_ret"), 2)}%、中位最大回撤 {_num(sens.get("median_mdd"), 2)}%。'
        '主方案固定采用 60/3/20，不按回测最优去挑参数；敏感性只用来检查结论是不是只靠一组幸运参数。</div>'
    )
    out.append('<ul style="margin:8px 0 0;padding-left:20px;font-size:12px;line-height:1.8;color:#475569;">')
    for n in sel.get("notes") or []:
        out.append(f"<li>{_esc(n)}</li>")
    out.append("</ul></details></div></div>")
    return "".join(out)


def _render_sop(rep: Dict[str, Any]) -> str:
    asof = rep.get("asof") or "—"
    n_strat = len(rep.get("strategies") or [])
    out = ['<div class="pp-sec" id="sop">']
    out.append('<h3>这套量化模拟盘每天怎么运转</h3>')
    out.append('<p class="desc">目标是让每一步都可复现、可复盘：系统只做规则内的动作，不因为盘中的涨跌临时改变计划。</p>')
    steps = [
        ("盘后抓取数据", f"每个交易日收盘后（约 16:40 后）自动抓取 A 股池与龙虎榜扩展标的前复权日线，并增量更新龙虎榜精英信号，更新到最近交易日 {_esc(asof)}。"),
        ("收盘计算信号", f"按 {n_strat} 套策略各自的条件计算排名、目标持仓和止损名单；价量策略只看截至当日收盘的行情，行研/红利/财务/评分策略使用最新快照（仅向前跟踪），龙虎榜使用当日盘后公布数据。"),
        ("生成次日委托", "生成下一交易日开盘的买入/卖出委托：按各策略规则分配单只权重（常见 20%、Top10 10%、Top20 5%、Top30 约 3.3%，四股组合单只 20% 且保留约 20% 现金）；龙虎榜策略额外要求 T+1 开盘涨幅在 0~5%。"),
        ("次日开盘模拟成交", "下一交易日 09:30 按开盘价模拟成交并扣费；一字涨停买不到、一字跌停卖不出会自动跳过；龙虎榜仓位在 T+2 收盘卖出，随后更新全部账户净值、持仓与成交记录。"),
    ]
    out.append('<div class="pp-steps">')
    for t, p in steps:
        out.append(f'<div class="pp-step"><div class="t">{_esc(t)}</div><p>{_esc(p)}</p></div>')
    out.append("</div>")
    out.append(
        '<div class="pp-rule"><b>为什么不做“看着涨了就追”：</b>所有策略都是收盘后出信号、次日开盘执行，'
        '回测已经把这部分高开/滑点和交易成本扣掉；模拟盘继续按同样规则跑，才能看出规则未来是否还有效。'
        '如果连续 20 个交易日跑输基准或回撤超过历史最大回撤，先暂停加仓，只记录不下结论。</div>'
    )
    out.append("</div>")
    return "".join(out)


def _render_references(rep: Dict[str, Any]) -> str:
    refs = rep.get("github_references") or []
    if not refs:
        return ""
    out = ['<div class="pp-sec" id="refs">']
    out.append('<h3>借鉴的 GitHub 开源量化项目</h3>')
    out.append(
        '<p class="desc">持续检索 GitHub 上的量化回测/模拟盘项目，只借鉴规则和验证方法，不整套接入外部框架；'
        '策略保持规则公开、参数固定，便于之后复盘。本次从 AlphaSift 学到的一级行业分散约束已用于首页联动两套策略。</p>'
    )
    out.append('<div class="pp-refs">')
    for r in refs:
        out.append(
            f'<div class="pp-ref"><a href="{_esc(r.get("url") or "#")}" target="_blank" rel="noopener noreferrer">{_esc(r.get("repo"))}</a>'
            f'<p>{_esc(r.get("learned"))}</p></div>'
        )
    out.append("</div></div>")
    return "".join(out)


def _render_rules(rep: Dict[str, Any]) -> str:
    out = ['<div class="pp-sec" id="rules">']
    out.append('<h3>规则、成本与局限（请先读完再使用）</h3>')
    out.append('<ol style="margin:4px 0 0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;">')
    for a in rep.get("assumptions") or []:
        out.append(f"<li>{_esc(a)}</li>")
    out.append("</ol>")
    extra = [
        "历史回测收益不等于未来收益，也不代表这套规则在实盘一定有效；策略参数（20/60/120 日等）是常用先验值，未按今年数据反复调参。",
        "模拟盘不接券商、不会发真实委托、不构成投资建议。数据源或网络异常时会沿用上一份快照，并在页面顶部显示降级提示。",
        "单只股票上限 20%、多数策略最多 5 只（Top10 策略 10 只、Top20 策略 20 只、Top30 策略 30 只、小市值 10 只），行业集中度可能偏高；ST 股已从股票池剔除，但若持仓期间被 ST 或停牌，模拟成交可能无法按理想价格完成。",
        "龙虎榜策略按 T+1 开盘买、T+2 收盘卖，不设固定止损；一字跌停卖不出时会在下一交易日收盘继续尝试卖出。",
        "策略库财务与事件类（9 套）、三视角评分（3 套）、因子验证三方案（3 套）和 3000万四股组合（1 套）共 16 套缺少历史财务/评分快照，只从启动日起做前向模拟，不用当前快照回填历史；行研精选与红利价值虽有历史回测，也含后视镜偏差，未来表现只看前向结果。",
        "3000万四股组合为简化前向版本：只按开盘价执行固定四股等权和 4.5% 止损，不模拟盘中做T、分批建仓与分红再投资。",
    ]
    out.append('<ul style="margin:8px 0 0;padding-left:20px;font-size:12.5px;line-height:1.85;color:#475569;">')
    for e in extra:
        out.append(f"<li>{_esc(e)}</li>")
    out.append("</ul></div>")
    return "".join(out)


def _pending_order_items(rep: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in rep.get("strategies") or []:
        lv = s.get("live") or {}
        for o in lv.get("pending_orders") or []:
            side = str(o.get("side") or "").upper()
            amt = float(o.get("amount") or o.get("est_amount") or 0)
            out.append({
                "strategy_id": s.get("id"),
                "strategy": s.get("name") or s.get("id"),
                "color": s.get("color") or "#2563eb",
                "side": side,
                "code": str(o.get("code") or ""),
                "name": str(o.get("name") or o.get("code") or ""),
                "amount": amt,
                "shares": o.get("shares"),
                "price": o.get("price_hint"),
                "reason": str(o.get("reason") or ""),
                "gap_max": o.get("gap_max"),
            })
    return out


def _render_clean_pending(rep: Dict[str, Any]) -> str:
    rows = _pending_order_items(rep)
    buys = [x for x in rows if x["side"] == "BUY"]
    sells = [x for x in rows if x["side"] == "SELL"]
    buy_amt = sum(x["amount"] for x in buys)
    sell_amt = sum(x["amount"] for x in sells)
    out = ['<div class="pp-card" id="today-plan">']
    out.append(
        '<div class="pp-card-head"><h2>下一交易日会自动做什么</h2>'
        f'<span class="hint">信号日 {_esc(rep.get("asof") or "—")} 收盘 · 下一交易日开盘模拟成交</span></div>'
    )
    out.append(
        '<p class="lead">系统按策略规则自动模拟买卖：收盘后算好名单，下一交易日 09:30 按开盘价成交，'
        '扣除佣金、印花税、过户费和滑点。你不需要手动下单，这里只是展示模拟盘明天准备做什么。</p>'
    )
    out.append(
        '<div class="pp-planbox">'
        f'<div><div class="k">准备买入</div><div class="v">{len(buys)} 笔</div><div class="n">合计约 {_wan(buy_amt)}</div></div>'
        f'<div><div class="k">准备卖出</div><div class="v">{len(sells)} 笔</div><div class="n">合计约 {_wan(sell_amt)}</div></div>'
        f'<div><div class="k">合计委托</div><div class="v">{len(rows)} 单</div><div class="n">全部虚拟账户自动模拟</div></div>'
        '</div>'
    )
    if buys:
        top_buys = sorted(buys, key=lambda x: -x["amount"])[:6]
        out.append('<div class="pp-scrollx"><table class="pp-clean" style="min-width:560px;"><thead><tr>'
                   '<th>策略</th><th>方向</th><th>股票</th><th class="r">拟买入金额</th><th class="r">参考价</th></tr></thead><tbody>')
        for x in top_buys:
            out.append(
                f'<tr><td><b style="color:{_esc(x["color"])};">{_esc(x["strategy"])}</b></td>'
                f'<td>{_side_badge(x["side"])}</td>'
                f'<td><span class="pp-name">{_esc(x["name"])}</span><div class="pp-code">{_esc(x["code"])}</div></td>'
                f'<td class="r">{_wan(x["amount"])}</td><td class="r">{_num(x["price"])}</td></tr>'
            )
        out.append('</tbody></table></div><div class="pp-scrollhint">先展示拟买入金额最大的 6 笔；完整清单在下方折叠里。</div>')
    elif not rows:
        out.append('<div class="pp-empty">暂时没有待执行委托，持仓按规则继续等待调仓或止损。</div>')
    if rows:
        out.append(f'<details class="pp-fold" style="margin-top:10px;"><summary>查看全部 {len(rows)} 条模拟委托（含买入、卖出和触发原因）</summary>')
        out.append('<div class="pp-scrollx" style="max-height:460px;"><table class="pp-clean" style="min-width:760px;"><thead><tr>'
                   '<th>策略</th><th>方向</th><th>股票</th><th class="r">金额 / 股数</th><th class="r">参考价</th><th>为什么操作</th></tr></thead><tbody>')
        for x in rows:
            qty = f'约 {_wan(x["amount"])}' if x["side"] == "BUY" else f'{_num(x["shares"], 0)} 股（约 {_wan(x["amount"])}）'
            out.append(
                f'<tr><td><b style="color:{_esc(x["color"])};">{_esc(x["strategy"])}</b></td>'
                f'<td>{_side_badge(x["side"])}</td>'
                f'<td><span class="pp-name">{_esc(x["name"])}</span><div class="pp-code">{_esc(x["code"])}</div></td>'
                f'<td class="r">{_esc(qty)}</td><td class="r">{_num(x["price"])}</td><td>{_esc(x["reason"])}</td></tr>'
            )
        out.append('</tbody></table></div></details>')
    out.append('</div>')
    return "".join(out)


def _render_clean_new_strategies(rep: Dict[str, Any]) -> str:
    by_id = {str(s.get("id")): s for s in (rep.get("strategies") or [])}
    specs = [
        ("home_today_buy", "照首页『今日精选买入 Top5』操作：每天收盘重算名单，下一交易日开盘等权买入；跌出名单或跌破 8% 止损就卖出。"),
        ("hz_action_buy", "从首页短/中/长三视角里挑 A 级且「已经回踩到计划买点」的股票，避免只看高分却在追高；取前 10 只等权，每 10 个交易日调仓。"),
    ]
    cards = []
    for sid, desc in specs:
        s = by_id.get(sid)
        if not s:
            continue
        lv = s.get("live") or {}
        po = [o for o in (lv.get("pending_orders") or []) if str(o.get("side") or "").upper() == "BUY"]
        chips = "".join(f'<span>{_esc(o.get("name") or o.get("code"))}</span>' for o in po[:10])
        if not chips:
            chips = '<span>当前暂无买入信号</span>'
        cards.append(
            '<div class="pp-newcard">'
            f'<h3>{_esc(s.get("name"))}</h3>'
            f'<p>{desc}</p>'
            f'<div class="pp-stockchips">{chips}</div>'
            f'<div class="pp-ranksub">首批 {len(po)} 只 · 每套 100 万独立账户 · 仅前向模拟，不回填历史</div>'
            '</div>'
        )
    if not cards:
        return ""
    return (
        '<div class="pp-newbox">'
        '<h2>本次新增 2 套「首页联动」策略</h2>'
        '<p class="lead">之前只有三视角评分策略，没有直接照首页操作提示下单的策略；现在补上了，仍然各用 100 万虚拟资金独立跑。</p>'
        f'<div class="pp-newgrid">{"".join(cards)}</div>'
        '</div>'
    )


def _render_clean_ranking(rep: Dict[str, Any]) -> str:
    strat = rep.get("strategies") or []
    ranked = sorted(strat, key=lambda s: -float((s.get("live") or {}).get("total_ret") or 0))
    out = ['<div class="pp-card" id="ranking">']
    out.append(
        '<div class="pp-card-head"><h2>策略成绩单</h2>'
        f'<span class="hint">共 {len(ranked)} 套 · 每套独立 100 万 · 按前向累计收益排序</span></div>'
    )
    all_zero = all(abs(float((s.get("live") or {}).get("total_ret") or 0)) < 1e-9 for s in ranked)
    if all_zero:
        out.append('<p class="lead">刚起步：首批委托还没在日频账本里成交，所以目前所有策略收益都是 0%。先看规则和名单，等成交后再比较谁更稳。</p>')
    else:
        out.append('<p class="lead">这是模拟盘启动后的真实前向结果，不是历史回测；刚开始的短期排名波动很大，至少观察 20 个交易日再下结论。</p>')
    top = ranked[:5]
    out.append('<div class="pp-scrollx"><table class="pp-clean" style="min-width:620px;"><thead><tr>'
               '<th>排名</th><th>策略</th><th class="r">当前权益</th><th class="r">累计收益</th><th class="r">持仓</th><th class="r">待执行</th></tr></thead><tbody>')
    for i, s in enumerate(top, 1):
        lv = s.get("live") or {}
        medal = f'<span class="pp-medal{" top" if i <= 3 else ""}">{i}</span>'
        out.append(
            f'<tr><td>{medal}</td>'
            f'<td><div class="pp-rankname" style="color:{_esc(s.get("color"))};">{_esc(s.get("name"))}</div>'
            f'<div class="pp-ranksub">{_esc(s.get("tag"))}</div></td>'
            f'<td class="r">{_wan(lv.get("equity"))}</td><td class="r"><b>{_pct(lv.get("total_ret"))}</b></td>'
            f'<td class="r">{len(lv.get("positions") or [])}</td><td class="r">{len(lv.get("pending_orders") or [])}</td></tr>'
        )
    out.append('</tbody></table></div><div class="pp-scrollhint">只展示前 5 名；手机可左右滑动表格。</div>')
    out.append(f'<details class="pp-fold" style="margin-top:10px;"><summary>展开全部 {len(ranked)} 套策略排行</summary>')
    out.append('<div class="pp-scrollx" style="max-height:520px;"><table class="pp-clean" style="min-width:700px;"><thead><tr>'
               '<th>排名</th><th>策略</th><th class="r">当前权益</th><th class="r">累计收益</th><th class="r">持仓</th><th class="r">待执行</th><th>数据</th></tr></thead><tbody>')
    for i, s in enumerate(ranked, 1):
        lv = s.get("live") or {}
        nature = '<span class="pp-tag back">可回测</span>' if s.get("history_available") else '<span class="pp-tag forward">仅前向</span>'
        cov = s.get("coverage") or {}
        cov_txt = (
            f' · 财务覆盖 {_num(cov.get("coverage_pct"), 1)}% / 弃权 {int(cov.get("abstained") or 0)} 只'
            if cov else ""
        )
        out.append(
            f'<tr><td>{i}</td><td><div class="pp-rankname" style="color:{_esc(s.get("color"))};">{_esc(s.get("name"))}</div>'
            f'<div class="pp-ranksub">{_esc(s.get("group") or "")} · {_esc(s.get("tag"))}{cov_txt}</div></td>'
            f'<td class="r">{_wan(lv.get("equity"))}</td><td class="r"><b>{_pct(lv.get("total_ret"))}</b></td>'
            f'<td class="r">{len(lv.get("positions") or [])}</td><td class="r">{len(lv.get("pending_orders") or [])}</td>'
            f'<td>{nature}</td></tr>'
        )
    out.append('</tbody></table></div></details>')
    out.append('<div class="pp-rule" style="margin-top:10px;"><b>怎么看：</b>「可回测」表示有过去一年历史回测作参考，'
               '「仅前向」表示依赖当前评分/财务/首页快照，只能从启动日起真实记录。历史回测好不代表未来一定好，'
               '前向时间太短也不能说明策略有效。</div>')
    out.append('</div>')
    return "".join(out)


def _fmt_return_cell(v: Any, excess: Any, status: str) -> str:
    if v is not None:
        txt = f'<b>{_pct(v)}</b>'
        if excess is not None:
            txt += f'<div class="pp-ranksub">超额 {_pct(excess)}</div>'
        return txt
    labels = {
        "pending": "待成熟",
        "unbuyable": "不可买",
        "missing_price": "缺价格",
    }
    return f'<span style="color:#94a3b8;">{labels.get(status, "待成熟")}</span>'


def _render_clean_forward_ledger(rep: Dict[str, Any]) -> str:
    fl = rep.get("forward_ledger") or {}
    if not fl.get("ok"):
        return ""
    sm = fl.get("summary") or {}
    t5 = sm.get("t5") or {}
    t20 = sm.get("t20") or {}
    records = fl.get("records") or []
    by_strat = sorted(fl.get("by_strategy") or [], key=lambda x: (-(x.get("signals") or 0), x.get("strategy") or ""))
    out = ['<div class="pp-card" id="forward-ledger">']
    out.append(
        '<div class="pp-card-head"><h2>公开前向账本（T+5 / T+20）</h2>'
        f'<span class="hint">累计 {len(records)} 条买入信号 · 截至 {_esc(fl.get("asof") or "—")}</span></div>'
    )
    out.append(
        '<p class="lead">每次实际买入信号都留一条公开记录（已持有不动的持仓不重复记）：信号日 T 收盘选出，按 T+1 开盘参考价观察是否可买；'
        'T+5 / T+20 只记录已经真实走完的交易日，没到期就显示“待成熟”，不回填、不预测。'
        '<a href="forward_ledger.json" target="_blank" rel="noopener" style="color:#0f766e;font-weight:700;">下载完整账本 →</a></p>'
    )
    out.append(
        '<div class="pp-chips">'
        f'<span class="pp-chip">累计选股 {len(records)} 条</span>'
        f'<span class="pp-chip">次日可买 {int(sm.get("buyable") or 0)}</span>'
        f'<span class="pp-chip">不可买 {int(sm.get("unbuyable") or 0)}</span>'
        f'<span class="pp-chip">待开盘 {int(sm.get("pending_open") or 0)}</span>'
        f'<span class="pp-chip">T+5 已到期 {int(t5.get("n") or 0)}</span>'
        f'<span class="pp-chip">T+20 已到期 {int(t20.get("n") or 0)}</span>'
        '</div>'
    )
    if not int(t5.get("n") or 0) and not int(t20.get("n") or 0):
        out.append(
            '<div class="pp-softnote" style="margin-top:10px;"><b>当前还没有到期样本：</b>'
            f'最新信号日为 {_esc(sm.get("latest_signal_date") or "—")}，T+5 需要信号日后至少 5 个交易日、T+20 需要 20 个交易日才能结算。'
            '系统会在后续每日刷新时自动补齐胜率、平均收益和相对沪深300ETF的超额收益。</div>'
        )
    if records:
        recent = records[:8]
        out.append(
            '<div class="pp-scrollx" style="margin-top:10px;"><table class="pp-clean" style="min-width:680px;"><thead><tr>'
            '<th>信号日</th><th>策略 / 股票</th><th class="r">次日开盘参考</th><th>可买性</th><th class="r">T+5 收益</th><th class="r">T+20 收益</th></tr></thead><tbody>'
        )
        for r in recent:
            buyable = r.get("buyable")
            if buyable is True:
                buy_txt = '<span class="pp-tag back">可买</span>'
            elif buyable is False:
                reason = _esc(r.get("skip_reason") or "不可买")
                buy_txt = f'<span class="pp-tag" style="background:#fee2e2;color:#b91c1c;">不可买</span><div class="pp-ranksub">{reason}</div>'
            else:
                buy_txt = '<span class="pp-tag forward">待开盘</span>'
            op = r.get("open_ref_price")
            out.append(
                f'<tr><td>{_esc(r.get("signal_date"))}</td>'
                f'<td><div class="pp-rankname">{_esc(r.get("name"))} <span style="font-weight:400;color:#64748b;">{_esc(r.get("code"))}</span></div>'
                f'<div class="pp-ranksub">{_esc(r.get("strategy"))}</div></td>'
                f'<td class="r">{_num(op, 2) if op is not None else "—"}</td><td>{buy_txt}</td>'
                f'<td class="r">{_fmt_return_cell(r.get("ret_5"), r.get("excess_5"), str(r.get("t5_status") or ""))}</td>'
                f'<td class="r">{_fmt_return_cell(r.get("ret_20"), r.get("excess_20"), str(r.get("t20_status") or ""))}</td></tr>'
            )
        out.append('</tbody></table></div><div class="pp-scrollhint">展示最近 8 条信号；手机可左右滑动查看。</div>')
    out.append(
        f'<details class="pp-fold" style="margin-top:10px;"><summary>展开 {len(by_strat)} 套策略的 T+5 / T+20 汇总</summary>'
        '<div class="pp-scrollx" style="max-height:420px;"><table class="pp-clean" style="min-width:760px;"><thead><tr>'
        '<th>策略</th><th class="r">信号</th><th class="r">可买/不可买</th>'
        '<th class="r">T+5 样本</th><th class="r">T+5 胜率</th><th class="r">T+5 均收益/超额</th>'
        '<th class="r">T+20 样本</th><th class="r">T+20 胜率</th><th class="r">T+20 均收益/超额</th></tr></thead><tbody>'
    )
    for s in by_strat:
        a5 = s.get("t5") or {}
        a20 = s.get("t20") or {}
        def _cell_pair(a: Dict[str, Any]) -> str:
            if not int(a.get("n") or 0):
                return '<span style="color:#94a3b8;">待成熟</span>'
            return f'{_pct(a.get("avg_ret"))} / {_pct(a.get("avg_excess")) if a.get("avg_excess") is not None else "—"}'
        out.append(
            f'<tr><td>{_esc(s.get("strategy"))}</td><td class="r">{int(s.get("signals") or 0)}</td>'
            f'<td class="r">{int(s.get("buyable") or 0)} / {int(s.get("unbuyable") or 0)}</td>'
            f'<td class="r">{int(a5.get("n") or 0)}</td><td class="r">{_num(a5.get("win_rate"), 1) + "%" if a5.get("win_rate") is not None else "—"}</td>'
            f'<td class="r">{_cell_pair(a5)}</td>'
            f'<td class="r">{int(a20.get("n") or 0)}</td><td class="r">{_num(a20.get("win_rate"), 1) + "%" if a20.get("win_rate") is not None else "—"}</td>'
            f'<td class="r">{_cell_pair(a20)}</td></tr>'
        )
    out.append('</tbody></table></div></details>')

    dc = rep.get("data_coverage") or {}
    by_cov = dc.get("by_strategy") or {}
    if by_cov:
        name_by_id = {str(s.get("id") or ""): str(s.get("name") or "") for s in (rep.get("strategies") or [])}
        cov_items = sorted(by_cov.values(), key=lambda x: (x.get("coverage_pct") if x.get("coverage_pct") is not None else 100, str(x.get("name") or "")))
        min_cov = min(float(x.get("coverage_pct") or 0) for x in cov_items)
        max_abs = max(int(x.get("abstained") or 0) for x in cov_items)
        rows = []
        for sid, x in by_cov.items():
            miss = "、".join(f"{k} {v}只" for k, v in (x.get("missing_by_field") or {}).items() if v) or "无"
            rows.append(
                f'<tr><td>{_esc(x.get("name") or name_by_id.get(str(sid)) or sid)}</td><td>{_esc("、".join(x.get("required_fields") or []))}</td>'
                f'<td class="r">{int(x.get("complete") or 0)} / {int(x.get("total") or 0)}</td>'
                f'<td class="r">{int(x.get("abstained") or 0)}</td><td class="r">{_num(x.get("coverage_pct"), 1)}%</td>'
                f'<td>{_esc(miss)}</td></tr>'
            )
        out.append(
            '<div class="pp-softnote" style="margin-top:10px;"><b>财务数据覆盖：</b>'
            f'{len(cov_items)} 套财务/评分策略启用“缺失字段即弃权、不按 0 分排序”；'
            f'覆盖率最低 {min_cov:.1f}%，单套最多弃权 {max_abs} 只。'
            '<details style="margin-top:6px;"><summary style="cursor:pointer;font-weight:700;">查看各策略覆盖率与缺失字段</summary>'
            '<div class="pp-scrollx" style="max-height:360px;margin-top:6px;"><table class="pp-clean" style="min-width:700px;">'
            '<thead><tr><th>策略</th><th>必需字段</th><th class="r">完整 / 总数</th><th class="r">缺失弃权</th><th class="r">覆盖率</th><th>缺失字段</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></details></div>'
        )
    out.append('</div>')
    return "".join(out)


def render_paper_page(rep: Dict[str, Any]) -> str:
    """把 paper_trading.build_paper_report() 的结果渲染成小白也能看懂的分层页面。"""
    if not rep or not rep.get("ok"):
        reason = _esc((rep or {}).get("reason") or "行情数据暂时不可用")
        body = (
            f"<style>{_EXTRA_CSS}{_PAPER_CSS}</style>"
            + _header("quant_center.html", "返回量化中心", "量化模拟盘", show_back=False)
            + f'<div class="cp-wrap"><div class="pp-sec"><h3>量化模拟盘数据暂时不可用</h3>'
            f'<p class="cp-note">原因：{reason}。本地行情缓存缺失或上游接口临时失败时会出现此提示；'
            f'重新运行一次数据更新即可恢复，门户其他页面不受影响。</p></div></div>'
        )
        return _page("量化模拟盘 · AlphaScope", body, "#0f766e")

    live = rep.get("live_summary") or {}
    strat = rep.get("strategies") or []
    hist_strats = [s for s in strat if ((s.get("history") or {}).get("metrics"))]
    n_hist = live.get("history_backtest_count") or len(hist_strats)
    n_fwd = live.get("forward_only_count") or max(len(strat) - len(hist_strats), 0)
    asof = rep.get("asof") or "—"
    n_strat = live.get("strategy_count") or len(strat)
    pending_items = _pending_order_items(rep)
    pending = live.get("pending_orders") if live.get("pending_orders") is not None else len(pending_items)
    n_buy = sum(1 for x in pending_items if x["side"] == "BUY")
    n_sell = sum(1 for x in pending_items if x["side"] == "SELL")
    buy_amt = sum(x["amount"] for x in pending_items if x["side"] == "BUY")
    sell_amt = sum(x["amount"] for x in pending_items if x["side"] == "SELL")
    n_pos = sum(len((s.get("live") or {}).get("positions") or []) for s in strat)

    body = [
        f"<style>{_EXTRA_CSS}{_PAPER_CSS}</style>",
        _header("quant_center.html", "返回量化中心", "量化模拟盘", show_back=False),
        '<div class="cp-wrap pp-new">',
        '<div class="pp-top">',
        '<div class="eyebrow">量化模拟盘 · 全部虚拟资金，不接实盘</div>',
        f'<h1>{n_strat} 套策略，各用 100 万虚拟资金每天比赛</h1>',
        f'<p>数据截至 {_esc(asof)}。系统收盘后按规则选股，下一交易日开盘自动模拟成交；先看结论，再按需展开明细。'
        f'当前 {n_hist} 套有历史回测，{n_fwd} 套仅做前向模拟。</p>',
        '<div class="pp-top-actions">'
        '<a class="pp-btn primary" href="realtime_paper.html">⚡ 看盘中实时模拟</a>'
        '<a class="pp-btn ghost" href="#today-plan">📋 下一交易日操作</a>'
        '<a class="pp-btn ghost" href="#ranking">🏆 策略排行</a>'
        '</div>',
        '<div class="pp-overview">',
        f'<div class="pp-stat"><div class="k">模拟总资产</div><div class="v">{_money(live.get("equity"))}</div>'
        f'<div class="n">{n_strat} 套独立账户 × 100 万</div></div>',
        f'<div class="pp-stat"><div class="k">累计收益</div><div class="v">{_pct(live.get("total_ret"))}</div>'
        f'<div class="n">自 {_esc(live.get("created_date") or asof)} 收盘开始计算</div></div>',
        f'<div class="pp-stat"><div class="k">下一交易日委托</div><div class="v">{pending} 单</div>'
        f'<div class="n">买 {n_buy} 笔约 {_wan(buy_amt)} · 卖 {n_sell} 笔约 {_wan(sell_amt)}</div></div>',
        f'<div class="pp-stat"><div class="k">当前已持仓</div><div class="v">{n_pos} 只</div>'
        f'<div class="n">开盘成交后才会产生持仓和盈亏</div></div>',
        '</div>',
        '</div>',
        '<div class="pp-softnote"><b>先提醒：</b>这里是纸面模拟，不是实盘，不会向券商发真实委托，也不构成投资建议。'
        '当前还没有策略通过全部实盘门槛，先把它当成每天的“策略实验记录”。'
        '<a href="validation.html">查看策略验证与实盘闸门 →</a></div>',
    ]
    if rep.get("degraded"):
        body.append(
            f'<div class="pp-warnbox">当前展示的是仓库快照降级版本（原因：{_esc(rep.get("degraded_reason") or "本地行情缓存不可用")}），数据可能不是最新。</div>'
        )
    body.append(_render_clean_new_strategies(rep))
    body.append(_render_clean_pending(rep))
    body.append(_render_clean_ranking(rep))
    body.append(_render_clean_forward_ledger(rep))

    universe_href: Dict[str, str] = {}
    body.append('<div class="pp-advtitle">想深入再看（默认收起，点开才展开）</div>')
    body.append('<p class="pp-advhint">下面保留历史回测、滚动优选、逐套策略明细、规则和开源参考；第一次看可以完全不用展开。</p>')
    body.append(
        '<details class="pp-fold"><summary>📈 历史回测对比：哪些策略有过去一年的成绩</summary>'
        + _render_comparison(rep) + '</details>'
    )
    selector_html = _render_selector(rep)
    if selector_html:
        body.append(
            '<details class="pp-fold"><summary>🔎 滚动样本外优选：历史挑策略的方法靠谱吗</summary>'
            + selector_html + '</details>'
        )
    body.append(
        f'<details class="pp-fold"><summary>🧩 全部 {n_strat} 套策略逐套明细：规则、持仓、成交</summary>'
        + _render_strategies(rep, universe_href) + '</details>'
    )
    body.append(
        '<details class="pp-fold"><summary>📚 规则、费用与局限（想认真用之前再看）</summary>'
        + _render_rules(rep) + '</details>'
    )
    body.append(
        '<details class="pp-fold"><summary>🛠 这套模拟盘每天怎么运转</summary>'
        + _render_sop(rep) + '</details>'
    )
    refs_html = _render_references(rep)
    if refs_html:
        body.append(
            '<details class="pp-fold"><summary>⭐ 借鉴的 GitHub 开源量化项目</summary>'
            + refs_html + '</details>'
        )
    body.append(
        f'<div class="cp-foot">页面生成：{_esc(rep.get("generated_at", "—"))} · AlphaScope 量化模拟盘 · '
        f'每个交易日盘后更新 · 历史回测与模拟盘均不构成投资建议。</div>'
    )
    body.append("</div>")
    return _page("量化模拟盘 · AlphaScope", "".join(body), "#0f766e")


def build_paper_html(rep: Dict[str, Any]) -> str:
    return render_paper_page(rep)