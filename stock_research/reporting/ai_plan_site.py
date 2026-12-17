"""独立版「AI 建仓方案测算器」页面渲染。

与旧版 build_plan_site.py 的区别：
- 独立页面（ai_plan.html），不加载全站密集导航，手机优先；
- 信息分层：一句话输入 → 选股 → 关键结论 → 阶梯计划 → 收益/红线可视化 → 执行清单；
- 所有数值计算在浏览器本地完成；数据来自 build_plan_universe 生成的真实快照。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

from .search_overlay import _load_directory

_HERE = Path(__file__).resolve().parent
_JS_PATH = _HERE / "ai_plan_app.js"

_CSS = r"""
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
:root{
  --bg:#f2f5f9; --surface:#ffffff; --surface-2:#f8fafc; --ink:#0f1f33; --ink-2:#334155;
  --muted:#64748b; --muted-2:#94a3b8; --line:#e2e8f0; --line-2:#edf2f7;
  --navy:#123b66; --navy-2:#0f4c81; --teal:#0f766e; --teal-soft:#ecfdf5;
  --blue:#2563eb; --blue-soft:#eff6ff; --amber:#b45309; --amber-soft:#fffbeb;
  --red:#dc2626; --red-soft:#fef2f2; --green:#15803d; --green-soft:#f0fdf4;
  --purple:#6d28d9; --purple-soft:#f5f3ff;
  --radius:18px; --shadow:0 6px 22px rgba(15,31,51,.06);
  --font:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;
}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--font);font-size:14.5px;line-height:1.65;overflow-x:hidden;}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer}
a{color:inherit;text-decoration:none}
.hidden{display:none!important}
.num{font-variant-numeric:tabular-nums}
.up{color:#dc2626}.down{color:#15803d}
.wrap{max-width:1180px;margin:0 auto;padding:0 18px 56px}
.topbar{position:sticky;top:0;z-index:50;background:rgba(255,255,255,.92);backdrop-filter:blur(10px);border-bottom:1px solid var(--line);}
.topbar-inner{max-width:1180px;margin:0 auto;padding:10px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;}
.brand{display:flex;align-items:center;gap:10px;min-width:0;}
.brand-mark{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,#0b2545,#0f766e);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:15px;flex:0 0 auto;letter-spacing:.5px;}
.brand-txt b{display:block;font-size:15px;line-height:1.25;white-space:nowrap;}
.brand-txt span{display:block;font-size:11px;color:var(--muted);white-space:nowrap;}
.top-links{display:flex;align-items:center;gap:8px;flex:0 0 auto;}
.top-links a{font-size:13px;font-weight:700;color:var(--ink-2);padding:8px 11px;border-radius:10px;border:1px solid var(--line);background:#fff;}
.top-links a:hover{border-color:#bfdbfe;color:var(--navy-2);}
.hero{margin-top:16px;border-radius:24px;padding:26px 26px 22px;background:radial-gradient(900px 400px at 88% -10%,rgba(45,212,191,.28),transparent 60%),linear-gradient(135deg,#0b2545 0%,#123b66 55%,#0f4c81 100%);color:#fff;box-shadow:0 16px 38px rgba(11,37,69,.22);}
.hero-top{display:flex;align-items:center;gap:10px;flex-wrap:wrap;}
.hero-badge{font-size:11.5px;font-weight:700;letter-spacing:.4px;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);padding:4px 10px;border-radius:999px;}
.hero h1{margin:10px 0 4px;font-size:28px;line-height:1.25;letter-spacing:.2px;}
.hero-sub{margin:0;color:rgba(255,255,255,.76);font-size:13.5px;max-width:780px;}
.nl-card{margin-top:16px;background:#fff;color:var(--ink);border-radius:16px;padding:14px;box-shadow:0 12px 28px rgba(0,0,0,.14);}
.nl-label{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:12.5px;font-weight:800;color:var(--ink-2);margin-bottom:7px;}
.nl-label span{font-weight:500;color:var(--muted);font-size:11.5px;}
#nl{width:100%;min-height:74px;resize:vertical;border:1.5px solid #cbd5e1;border-radius:12px;padding:11px 12px;font-size:16px;line-height:1.55;outline:none;background:#fff;}
#nl:focus{border-color:var(--blue);box-shadow:0 0 0 3px rgba(37,99,235,.13);}
.nl-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:42px;padding:0 16px;border-radius:11px;border:1px solid var(--line);background:#fff;color:var(--ink-2);font-weight:800;font-size:14px;line-height:1;transition:.15s;white-space:nowrap;}
.btn:hover{border-color:#93c5fd;color:var(--navy-2);}
.btn.primary{background:var(--navy-2);border-color:var(--navy-2);color:#fff;}
.btn.primary:hover{background:#0d4373;color:#fff;}
.btn.voice{background:#ecfdf5;border-color:#a7f3d0;color:#065f46;}
.btn.voice.on{background:#fee2e2;border-color:#fecaca;color:#991b1b;}
.btn.ghost{background:transparent;color:var(--muted);}
.btn.small{min-height:34px;padding:0 11px;border-radius:9px;font-size:12.5px;}
.btn-row{display:flex;gap:8px;flex-wrap:wrap;}
.examples{display:flex;flex-wrap:wrap;align-items:center;gap:7px;margin-top:10px;}
.examples>span{font-size:12px;color:var(--muted);}
.chip{border:1px solid var(--line);background:var(--surface-2);color:var(--ink-2);border-radius:999px;padding:6px 11px;font-size:12px;font-weight:600;min-height:32px;}
.chip:hover{border-color:#93c5fd;color:var(--navy-2);background:#eff6ff;}
.nl-msg{margin-top:8px;font-size:12.5px;color:var(--muted);min-height:18px;}
.nl-msg.err{color:#b91c1c;}
.nl-msg.ok{color:#166534;}
.card{margin-top:16px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:20px;box-shadow:var(--shadow);}
.sec-head{display:flex;align-items:flex-start;gap:11px;margin-bottom:14px;}
.sec-num{width:28px;height:28px;border-radius:9px;background:#e8f0fb;color:var(--navy-2);font-weight:900;font-size:13px;display:flex;align-items:center;justify-content:center;flex:0 0 auto;margin-top:1px;}
.sec-head h2{margin:0;font-size:18px;line-height:1.35;}
.sec-head p{margin:2px 0 0;color:var(--muted);font-size:12.5px;}
.search-card{padding:18px 20px;}
.search-row{display:flex;gap:8px;align-items:stretch;}
.search-row .btn{flex:0 0 auto;}
.search-box{position:relative;flex:1;min-width:0;}
#stock-search,#hist-stock-search,#hold-stock-search{width:100%;height:46px;border:1.5px solid #cbd5e1;border-radius:12px;padding:0 13px;font-size:16px;outline:none;background:#fff;}
#stock-search:focus,#hist-stock-search:focus,#hold-stock-search:focus{border-color:var(--blue);box-shadow:0 0 0 3px rgba(37,99,235,.12);}
.sug{position:absolute;left:0;right:0;top:calc(100% + 6px);background:#fff;border:1px solid var(--line);border-radius:12px;box-shadow:0 18px 40px rgba(15,31,51,.16);z-index:40;max-height:310px;overflow:auto;display:none;}
.sug.on{display:block;}
.sug-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 13px;border-bottom:1px solid var(--line-2);cursor:pointer;}
.sug-row:last-child{border-bottom:none;}
.sug-row:hover,.sug-row:active{background:#f1f6ff;}
.sug-row b{font-size:14.5px;}
.sug-row .code{color:var(--muted);font-size:12px;margin-left:5px;}
.sug-row .st{font-size:11.5px;font-weight:700;white-space:nowrap;color:var(--teal);}
.sug-row .st.off{color:var(--muted);}
.sug-empty{padding:12px 13px;color:var(--muted);font-size:13px;}
.quick{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin-top:10px;}
.quick-label{font-size:12px;color:var(--muted);}
.stock-tabs{display:flex;gap:8px;overflow-x:auto;padding:12px 0 2px;margin-top:4px;-webkit-overflow-scrolling:touch;}
.stock-tabs .tab{flex:0 0 auto;display:inline-flex;align-items:center;gap:7px;border:1px solid var(--line);background:#fff;border-radius:12px;padding:8px 11px;font-weight:800;font-size:13.5px;}
.stock-tabs .tab.on{background:var(--navy);border-color:var(--navy);color:#fff;}
.stock-tabs .tab .tcode{font-size:11px;font-weight:600;opacity:.65;}
.stock-tabs .tab .x{font-size:11px;opacity:.65;padding:2px 4px;border-radius:6px;}
.stock-tabs .tab .x:hover{background:rgba(0,0,0,.08);opacity:1;}
.multi-note{margin-top:8px;font-size:12px;color:var(--muted);}
.stock-head{display:flex;justify-content:space-between;align-items:flex-start;gap:14px;flex-wrap:wrap;}
.stock-id{min-width:220px;}
.stock-name{font-size:24px;font-weight:900;line-height:1.3;letter-spacing:.2px;}
.stock-name .code{font-size:13px;color:var(--muted);font-weight:600;margin-left:8px;letter-spacing:0;}
.stock-tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}
.tag{display:inline-flex;align-items:center;font-size:11.5px;font-weight:700;padding:3px 9px;border-radius:999px;border:1px solid var(--line);background:var(--surface-2);color:var(--ink-2);}
.tag.ok{background:var(--green-soft);border-color:#bbf7d0;color:#166534;}
.tag.warn{background:var(--amber-soft);border-color:#fde68a;color:#92400e;}
.tag.bad{background:var(--red-soft);border-color:#fecaca;color:#b91c1c;}
.tag.blue{background:var(--blue-soft);border-color:#bfdbfe;color:#1d4ed8;}
.stock-price-wrap{text-align:right;}
.stock-price{font-size:28px;font-weight:900;line-height:1.15;}
.stock-price small{font-size:13px;font-weight:600;color:var(--muted);}
.stock-chg{font-size:13px;font-weight:800;}
.stock-meta{font-size:12.5px;color:var(--muted);margin-top:2px;}
.action-band{margin-top:12px;padding:10px 12px;border-radius:12px;background:#f0f7ff;border:1px solid #dbeafe;color:#1e3a8a;font-size:13px;font-weight:600;line-height:1.55;}
.action-band.wait{background:#fffbeb;border-color:#fde68a;color:#92400e;}
.action-band.go{background:#f0fdf4;border-color:#bbf7d0;color:#166534;}
.warn-box{margin-top:10px;padding:10px 12px;border-radius:12px;background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;font-size:12.5px;line-height:1.6;}
.warn-box b{font-weight:800;}
.params{margin-top:14px;border:1px solid var(--line);background:#fbfdff;border-radius:14px;padding:14px;}
.params-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;}
.params-head b{font-size:14px;}
.params-head span{font-size:12px;color:var(--muted);}
.form-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;}
.field{display:flex;flex-direction:column;gap:4px;min-width:0;}
.field label{font-size:11.5px;font-weight:700;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.field input,.field select{width:100%;height:42px;border:1px solid #cbd5e1;border-radius:10px;padding:0 10px;background:#fff;font-size:15px;outline:none;min-width:0;}
.field input:focus,.field select:focus{border-color:var(--blue);box-shadow:0 0 0 3px rgba(37,99,235,.1);}
.field.span2{grid-column:span 2;}
.fold{margin-top:12px;border-top:1px dashed var(--line);padding-top:10px;}
.fold>summary{cursor:pointer;font-size:13px;font-weight:800;color:var(--navy-2);list-style:none;display:flex;align-items:center;gap:6px;min-height:34px;}
.fold>summary::-webkit-details-marker{display:none}
.fold>summary::before{content:'▸';font-size:12px;transition:.15s;display:inline-block;}
.fold[open]>summary::before{transform:rotate(90deg);}
.fold-body{padding-top:10px;}
.adv-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;}
.checks{display:flex;flex-wrap:wrap;gap:8px 14px;margin-top:10px;}
.check{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;color:var(--ink-2);cursor:pointer;}
.check input{width:17px;height:17px;accent-color:var(--navy-2);}
.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:11px;margin-top:14px;}
.kpi{position:relative;border:1px solid var(--line);border-radius:14px;padding:13px 14px 12px;background:linear-gradient(180deg,#ffffff,#fbfdff);overflow:hidden;}
.kpi::before{content:'';position:absolute;left:0;right:0;top:0;height:3px;background:var(--kc,#2563eb);opacity:.9;}
.kpi .k{font-size:12px;color:var(--muted);font-weight:700;}
.kpi .v{font-size:25px;font-weight:900;line-height:1.3;margin-top:3px;letter-spacing:-.2px;}
.kpi .v small{font-size:12px;font-weight:700;color:var(--muted);margin-left:2px;}
.kpi .n{font-size:11.5px;color:var(--muted);margin-top:2px;line-height:1.5;}
.alloc-box{margin-top:13px;border:1px solid var(--line);border-radius:14px;padding:13px 14px;background:#fff;}
.alloc-top{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap;}
.alloc-top b{font-size:13.5px;}
.alloc-top span{font-size:12px;color:var(--muted);}
.alloc-bar{display:flex;height:26px;border-radius:8px;overflow:hidden;background:#eef2f7;margin-top:9px;}
.alloc-seg{height:100%;min-width:2px;transition:width .25s;}
.alloc-legend{display:flex;flex-wrap:wrap;gap:6px 12px;margin-top:9px;}
.alloc-item{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;color:var(--ink-2);white-space:nowrap;}
.alloc-item i{width:9px;height:9px;border-radius:3px;display:inline-block;flex:0 0 auto;}
.callout{margin-top:11px;padding:10px 12px;border-radius:12px;background:var(--surface-2);border:1px solid var(--line);font-size:12.5px;color:var(--ink-2);line-height:1.65;}
.callout b{font-weight:800;}
.callout.good{background:var(--green-soft);border-color:#bbf7d0;color:#166534;}
.callout.warn{background:var(--amber-soft);border-color:#fde68a;color:#92400e;}
.callout.bad{background:var(--red-soft);border-color:#fecaca;color:#991b1b;}
.chart-wrap{margin-top:12px;width:100%;overflow:hidden;}
.chart-wrap svg{display:block;width:100%;height:auto;max-width:100%;}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:8px;font-size:11.5px;color:var(--muted);}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px;}
.tbl-wrap{margin-top:10px;width:100%;max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:12px;}
table.tbl{width:100%;border-collapse:collapse;min-width:620px;font-size:13px;}
table.tbl.compact{min-width:300px;}
.rl-cards{display:none;}
.scroll-hint{display:none;}
table.tbl th{background:#f8fafc;color:var(--muted);font-weight:800;font-size:11.5px;padding:9px 10px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap;}
table.tbl td{padding:9px 10px;border-bottom:1px solid var(--line-2);vertical-align:middle;}
table.tbl tr:last-child td{border-bottom:none;}
table.tbl .r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}
table.tbl tr.hl td{background:#eff6ff;}
table.tbl tr.hit td{background:#f0fdf4;}
.tbl-note{font-size:11.5px;color:var(--muted);margin-top:7px;line-height:1.6;}
.scn-tabs{display:inline-flex;gap:4px;padding:4px;background:#eef2f7;border-radius:11px;margin-bottom:11px;}
.scn-tabs button{border:none;background:transparent;border-radius:8px;padding:7px 13px;font-size:12.5px;font-weight:800;color:var(--muted);}
.scn-tabs button.on{background:#fff;color:var(--navy-2);box-shadow:0 1px 4px rgba(15,31,51,.12);}
.scn-cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;}
.scn-card{border:1px solid var(--line);border-radius:13px;padding:11px 12px;background:#fff;text-align:left;width:100%;}
.scn-card.on{border-color:#93c5fd;background:#f4f9ff;box-shadow:0 0 0 2px rgba(37,99,235,.08);}
.scn-card .s-k{font-size:11.5px;font-weight:700;color:var(--muted);line-height:1.45;}
.scn-card .s-v{font-size:21px;font-weight:900;line-height:1.35;margin-top:2px;}
.scn-card .s-n{font-size:11px;color:var(--muted);margin-top:1px;line-height:1.45;}
.rl-cell{font-weight:800;text-align:right;white-space:nowrap;}
.rl-cell.ok{background:#f0fdf4;color:#166534;}
.rl-cell.bad{background:#fef2f2;color:#b91c1c;}
.rl-cell small{display:block;font-weight:600;font-size:10.5px;opacity:.8;}
.steps{list-style:none;margin:8px 0 0;padding:0;display:grid;gap:8px;}
.steps li{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:#fff;font-size:13px;line-height:1.65;}
.steps li .n{width:22px;height:22px;border-radius:50%;background:var(--navy);color:#fff;font-size:11.5px;font-weight:900;display:flex;align-items:center;justify-content:center;flex:0 0 auto;margin-top:1px;}
.steps li b{font-weight:800;}
.rule-strip{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px;}
.sub-card{margin-top:12px;border:1px solid var(--line);border-radius:13px;padding:12px 13px;background:#fbfdff;}
.sub-card h3{margin:0 0 6px;font-size:14px;}
.sub-card p{margin:0;font-size:12.5px;color:var(--muted);line-height:1.65;}
.t-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin-top:8px;}
.t-item{border:1px solid var(--line);border-radius:11px;padding:9px 10px;background:#fff;}
.t-item .k{font-size:11px;color:var(--muted);font-weight:700;}
.t-item .v{font-size:15px;font-weight:900;margin-top:2px;}
.t-item .n{font-size:11px;color:var(--muted);margin-top:1px;}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:14px;}
.two-col>*{min-width:0;}
.muted{color:var(--muted)}
.bounds{background:linear-gradient(180deg,#fbfdff,#ffffff);}
.bounds-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;}
.bound{border:1px solid var(--line);border-radius:13px;padding:12px 13px;background:#fff;}
.bound h3{margin:0 0 5px;font-size:13.5px;}
.bound p,.bound ul{margin:0;font-size:12px;color:var(--muted);line-height:1.7;}
.bound ul{padding-left:17px;}
.ai-panel input{width:100%;height:40px;border:1px solid #cbd5e1;border-radius:9px;padding:0 10px;font-size:14px;background:#fff;min-width:0;}
.ai-grid{display:grid;grid-template-columns:1.4fr 1fr 1fr;gap:9px;}
.ai-box{margin-top:10px;padding:11px 12px;border-radius:11px;background:var(--surface-2);border:1px solid var(--line);font-size:13px;white-space:pre-wrap;line-height:1.7;}
.ai-err{color:#b91c1c;font-size:12.5px;margin-top:6px;}
.footer{margin-top:22px;color:var(--muted);font-size:11.5px;line-height:1.8;text-align:center;padding:0 10px;}
.empty{padding:26px 18px;text-align:center;color:var(--muted);font-size:13.5px;}
.exec-actions{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;}
.badge-mini{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 6px;border-radius:999px;background:#dcfce7;color:#166534;margin-left:4px;}
.err-banner{margin-top:12px;padding:12px;border-radius:12px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:13px;}
.mode-switch{display:inline-flex;gap:4px;margin-top:14px;padding:4px;border-radius:14px;background:#e6edf7;border:1px solid #d7e2f0;max-width:100%;}
.mode-btn{border:none;background:transparent;border-radius:10px;padding:9px 15px;font-size:13.5px;font-weight:800;color:#54657c;white-space:nowrap;display:inline-flex;align-items:center;gap:6px;min-height:40px;}
.mode-btn.on{background:#fff;color:var(--navy-2);box-shadow:0 2px 7px rgba(15,31,51,.12);}
.mode-btn .new-dot{font-size:10px;font-weight:800;background:#dcfce7;color:#166534;border-radius:999px;padding:1px 6px;line-height:1.5;}
.hist-hero{background:radial-gradient(900px 400px at 88% -10%,rgba(251,191,36,.22),transparent 60%),linear-gradient(135deg,#132238 0%,#1b3a5c 55%,#1e4d6b 100%);}
.hist-loading{display:flex;align-items:center;gap:12px;padding:18px 20px;}
.spin{width:22px;height:22px;border-radius:50%;border:3px solid #dbeafe;border-top-color:var(--navy-2);animation:spin 1s linear infinite;flex:0 0 auto;}
@keyframes spin{to{transform:rotate(360deg)}}
.hist-presets{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin-top:11px;}
.hist-presets .quick-label{font-size:12px;color:var(--muted);}
.hist-form{grid-template-columns:repeat(3,minmax(0,1fr));}
.hold-form{grid-template-columns:repeat(3,minmax(0,1fr));}
.hold-cost-strip{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px;}
.hold-cost-cell{border:1px solid #dbe7f5;border-radius:12px;padding:10px 12px;background:linear-gradient(180deg,#f8fbff,#fff);}
.hold-cost-cell.hl{background:linear-gradient(180deg,#eff6ff,#f8fbff);border-color:#bfdbfe;}
.hold-cost-cell .k{font-size:11.5px;color:var(--muted);font-weight:700;}
.hold-cost-cell .v{font-size:17px;font-weight:800;color:var(--navy-2);margin-top:3px;line-height:1.35;}
.hold-cost-cell .n{font-size:11px;color:var(--muted);margin-top:2px;line-height:1.5;}
.hold-chart-tabs{display:inline-flex;gap:3px;padding:3px;border-radius:11px;background:#eef2f7;margin-bottom:10px;}
.hold-ctab{border:none;background:transparent;border-radius:8px;padding:7px 13px;font-size:12.5px;font-weight:800;color:#52627a;min-height:34px;}
.hold-ctab.on{background:#fff;color:var(--navy-2);box-shadow:0 1px 4px rgba(15,31,51,.12);}
.kline-toolbar{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;justify-content:space-between;margin:2px 0 8px;}
.kline-seg{display:inline-flex;gap:3px;padding:2px;border-radius:9px;background:#f1f5f9;border:1px solid #e2e8f0;}
.kline-seg button{border:none;background:transparent;border-radius:7px;padding:5px 9px;font-size:11.5px;font-weight:800;color:#5b6b82;min-height:30px;}
.kline-seg button.on{background:#fff;color:#1d4ed8;box-shadow:0 1px 3px rgba(15,31,51,.12);}
.kline-tip{font-size:12px;color:#334155;background:#f8fafc;border:1px solid var(--line);border-radius:9px;padding:7px 10px;margin-bottom:7px;line-height:1.6;min-height:33px;}
.kline-tip b{color:var(--navy-2);}
.kline-legend{display:flex;flex-wrap:wrap;gap:8px 13px;font-size:11.5px;color:var(--muted);margin:4px 0 8px;align-items:center;}
.kline-legend span{display:inline-flex;align-items:center;gap:4px;}
.kline-legend i{display:inline-block;width:11px;height:11px;border-radius:3px;}
.kline-legend i.line{height:2px;width:14px;border-radius:1px;}
.kline-legend i.cost{background:transparent;border-top:2px dashed #b45309;border-radius:0;height:0;width:16px;}
.kline-legend i.hold{background:#bfdbfe;opacity:.85;}
.kline-box{width:100%;overflow:hidden;touch-action:pan-y;position:relative;}
.kline-box svg{display:block;width:100%;height:auto;max-width:100%;}
.kline-fail{padding:20px 10px;text-align:center;color:var(--muted);font-size:12.5px;line-height:1.8;}
.tbl tr.clickable{cursor:pointer;}
.tbl tr.clickable:hover td{background:#f8fafc;}
.tbl tr.sel td{background:#eff6ff;font-weight:700;}
.hold-target-tag{display:inline-block;font-size:11px;font-weight:700;padding:1px 6px;border-radius:999px;background:#eff6ff;color:#1d4ed8;margin-left:4px;}
.hist-stock-line{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:8px;}
.hist-pill{font-size:11.5px;font-weight:700;padding:3px 8px;border-radius:999px;background:#f1f5f9;color:#475569;border:1px solid var(--line);}
.hist-pill.good{background:#f0fdf4;border-color:#bbf7d0;color:#166534;}
.hist-pill.warn{background:#fffbeb;border-color:#fde68a;color:#92400e;}
.hist-mini-note{font-size:12px;color:var(--muted);margin-top:7px;line-height:1.65;}
.hist-chart-tip{font-size:11.5px;color:var(--muted);margin-top:6px;line-height:1.6;}
.hist-kpi-note{font-size:12px;color:var(--muted);margin-top:8px;}
.hist-empty-state{padding:20px 16px;text-align:center;color:var(--muted);font-size:13.5px;}
@media (max-width:960px){
  .form-grid{grid-template-columns:repeat(3,minmax(0,1fr));}
  .kpi-grid,.scn-cards{grid-template-columns:repeat(2,minmax(0,1fr));}
  .adv-grid{grid-template-columns:repeat(2,minmax(0,1fr));}
  .bounds-grid{grid-template-columns:1fr;}
  .ai-grid{grid-template-columns:1fr;}
  .hist-form{grid-template-columns:repeat(3,minmax(0,1fr));}
  .hold-form{grid-template-columns:repeat(2,minmax(0,1fr));}
}
@media (max-width:640px){
  body{font-size:14px;}
  .wrap{padding:0 12px 44px;}
  .topbar-inner{padding:9px 12px;}
  .brand-txt span{display:none;}
  .brand-mark{width:31px;height:31px;font-size:14px;}
  .top-links a{padding:7px 9px;font-size:12px;}
  .top-links .hide-sm{display:none;}
  .hero{margin-top:10px;border-radius:18px;padding:18px 14px 14px;}
  .hero h1{font-size:22px;}
  .hero-sub{font-size:12.5px;}
  .nl-card{padding:12px;border-radius:14px;}
  .nl-actions{gap:7px;}
  .nl-actions .btn{flex:1 1 auto;}
  .nl-label span{display:none;}
  #nl{min-height:88px;}
  .card{padding:15px 13px;border-radius:16px;margin-top:12px;}
  .search-card{padding:14px 13px;}
  .search-row{gap:7px;}
  .search-row .btn{flex:0 0 auto;padding:0 14px;}
  .sec-head h2{font-size:16.5px;}
  .stock-name{font-size:21px;}
  .stock-price{font-size:25px;}
  .stock-price-wrap{text-align:left;}
  .form-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;}
  .field.span2{grid-column:span 2;}
  .kpi-grid{gap:9px;}
  .kpi{padding:11px 11px 10px;}
  .kpi .v{font-size:21px;}
  .kpi .n{font-size:11px;}
  .scn-cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}
  .scn-card .s-v{font-size:19px;}
  .t-grid{grid-template-columns:1fr;}
  .two-col{grid-template-columns:1fr;}
  .adv-grid{grid-template-columns:repeat(2,minmax(0,1fr));}
  .hist-form,.hold-form{grid-template-columns:1fr;}
  .hold-cost-strip{grid-template-columns:repeat(2,minmax(0,1fr));}
  .hold-cost-cell{padding:9px 10px;}
  .hold-cost-cell .v{font-size:16px;}
  .hold-chart-tabs{width:100%;}
  .hold-ctab{flex:1 1 0;}
  .mode-switch{width:100%;display:flex;}
  .mode-btn{flex:1 1 0;justify-content:center;padding:8px 4px;font-size:12px;gap:3px;}
  .mode-btn .new-dot{display:none;}
  .hist-loading{padding:15px 13px;}
  .steps li{font-size:12.5px;padding:9px 10px;}
  .sug-row{padding:12px 11px;}
  .chart-wrap{margin-left:-4px;margin-right:-4px;}
  .alloc-seg{min-width:1px;}
  .scroll-hint{display:block;font-size:11px;color:var(--muted);margin:0 0 6px;text-align:right;}
  .rl-table-wrap{display:none;}
  .rl-cards{display:grid;gap:8px;margin-top:10px;}
  .rl-card{border:1px solid var(--line);border-radius:12px;padding:10px 11px;background:#fff;}
  .rl-card-head{display:flex;justify-content:space-between;align-items:center;gap:8px;}
  .rl-card-title{font-weight:800;font-size:13px;}
  .rl-card-sub{font-size:11px;color:var(--muted);}
  .rl-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin-top:8px;}
  .rl-mini{border-radius:8px;padding:6px 3px;text-align:center;border:1px solid var(--line);}
  .rl-mini .m{font-size:10px;color:var(--muted);font-weight:700;}
  .rl-mini .r{font-size:11.5px;font-weight:800;margin-top:1px;white-space:nowrap;}
  .rl-mini .f{font-size:9px;color:var(--muted);margin-top:1px;white-space:nowrap;}
  .rl-mini.ok{background:#f0fdf4;border-color:#bbf7d0;color:#166534;}
  .rl-mini.bad{background:#fef2f2;border-color:#fecaca;color:#b91c1c;}
}
@media print{
  body{background:#fff;}
  .topbar,.hero,.search-card,.params,.fold,.exec-actions,.ai-panel,.footer,.bounds,.warn-box,.mode-switch,.hist-presets{display:none!important;}
  .wrap{max-width:none;padding:0;}
  .card{box-shadow:none;border:1px solid #ddd;break-inside:avoid;margin-top:10px;padding:14px;}
  .kpi-grid{grid-template-columns:repeat(4,1fr);}
  .tbl-wrap{overflow:visible;}
  table.tbl{min-width:0;font-size:11px;}
  .chart-wrap svg{max-height:220px;}
  #plan.hidden{display:block!important;}
  .rl-table-wrap{display:block!important;}
  .rl-cards{display:none!important;}
}
"""

_HTML = r"""
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="index.html" aria-label="返回 AlphaScope 首页">
      <div class="brand-mark">AI</div>
      <div class="brand-txt"><b>AI 建仓方案测算器</b><span>好公司 · 好价格 · 长期持有</span></div>
    </a>
    <div class="top-links">
      <a href="quant_center.html" class="hide-sm" target="_blank" rel="noopener">量化模拟中心</a>
      <a href="index.html">← 返回首页</a>
    </div>
  </div>
</header>

<main class="wrap">
  <div class="mode-switch" role="tablist" aria-label="工具切换">
    <button type="button" class="mode-btn on" id="mode-btn-plan" data-mode="plan" role="tab" aria-selected="true" title="前瞻性分批建仓方案测算">📈 建仓测算</button>
    <button type="button" class="mode-btn" id="mode-btn-hold" data-mode="hold" role="tab" aria-selected="false" title="除权日尾盘买入、中间不操作、现金分红不再投">🏦 除权买持有 <span class="new-dot">新</span></button>
    <button type="button" class="mode-btn" id="mode-btn-hist" data-mode="hist" role="tab" aria-selected="false" title="任意日期买入、分红再投复利回测">🕰 分红再投</button>
  </div>
  <div id="mode-plan">
  <section class="hero">
    <div class="hero-top">
      <span class="hero-badge">本地代码精算</span>
      <span class="hero-badge">不自动交易 · 不预测股价</span>
    </div>
    <h1>说一句话，生成能照着执行的建仓方案</h1>
    <p class="hero-sub">输入股票和资金，自动算出每批买多少、什么价位买、预计年化与达标时间，并对照四条回撤红线。所有数字由本页代码计算，改参数立即重算。</p>
    <div class="nl-card">
      <div class="nl-label"><span style="font-size:12.5px;color:#334155;font-weight:800;">一句话说清需求</span><span>支持股票名称、6 位代码、资金、年化、批数、价格</span></div>
      <textarea id="nl" rows="2" aria-label="输入建仓需求" placeholder="例如：给光大银行和邮储银行各做600万，年化7%以上，分3批，从3.05元开始买，成本压到2.95元"></textarea>
      <div class="nl-actions">
        <button type="button" class="btn primary" id="run-nl">开始测算</button>
        <button type="button" class="btn voice" id="voice-btn">🎤 语音输入</button>
        <button type="button" class="btn ghost" id="nl-clear">清空</button>
      </div>
      <div class="examples" id="examples">
        <span>常用示例：</span>
        <button type="button" class="chip" data-ex="给光大银行和邮储银行各做600万，年化7%以上，按15%/25%/50%金字塔分3批，从3.05元开始买，成本压到2.95元">光大 + 邮储各600万</button>
        <button type="button" class="chip" data-ex="给贵州茅台600万，年化7%，分5批，从1450元开始买">茅台 600万·5批</button>
        <button type="button" class="chip" data-ex="给中国海油600万，目标年化7%以上，分3批">中海油 600万·3批</button>
        <button type="button" class="chip" data-ex="总投资额3000万，每只不超过20%，投资光大银行和邮储银行，年化7%以上">3000万·单只20%上限</button>
      </div>
      <div class="nl-msg" id="nl-msg"></div>
    </div>
  </section>

  <section class="card search-card">
    <div class="sec-head" style="margin-bottom:10px;">
      <div class="sec-num">＋</div>
      <div><h2>选择股票</h2><p>输入名称或代码，能搜到并切换多只股票，每只单独一份方案</p></div>
    </div>
    <div class="search-row">
      <div class="search-box">
        <input id="stock-search" type="search" inputmode="search" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" placeholder="输入股票名称或 6 位代码，例如：光大银行 / 601818" aria-label="搜索股票">
        <div id="sug" class="sug" role="listbox"></div>
      </div>
      <button type="button" class="btn primary" id="search-btn">搜索</button>
    </div>
    <div class="quick" id="quick">
      <span class="quick-label">常用：</span>
      <button type="button" class="chip" data-sym="601818">光大银行</button>
      <button type="button" class="chip" data-sym="601658">邮储银行</button>
      <button type="button" class="chip" data-sym="600519">贵州茅台</button>
      <button type="button" class="chip" data-sym="600938">中国海油</button>
      <button type="button" class="chip" data-sym="600036">招商银行</button>
      <button type="button" class="chip" data-sym="601398">工商银行</button>
    </div>
    <div class="stock-tabs" id="tabs"></div>
    <div class="multi-note" id="multi-note"></div>
  </section>

  <div class="card empty" id="empty">在上方输入一句话或选择一只股票，就可以开始测算。</div>

  <div id="plan" class="hidden">
    <section class="card" id="stock-card">
      <div id="stock-head"></div>
      <div class="action-band" id="action-band"></div>
      <div class="warn-box hidden" id="warn-box"></div>

      <div class="params">
        <div class="params-head">
          <b>调整参数</b><span>改完自动重算，每只股票单独保存</span>
        </div>
        <div class="form-grid">
          <div class="field"><label for="f-total">每只投入（万元）</label><input id="f-total" type="number" inputmode="decimal" min="1" step="10" value="600"></div>
          <div class="field"><label for="f-target">目标年化（%）</label><input id="f-target" type="number" inputmode="decimal" min="0.5" max="50" step="0.5" value="7"></div>
          <div class="field"><label for="f-preset">分批方式</label>
            <select id="f-preset">
              <option value="pyramid">金字塔 15%/25%/50%</option>
              <option value="3">分 3 批等分</option>
              <option value="5">分 5 批等分</option>
              <option value="10">分 10 批等分</option>
            </select>
          </div>
          <div class="field"><label for="f-start">首批触发价（元）</label><input id="f-start" type="number" inputmode="decimal" min="0.01" step="0.01"></div>
          <div class="field"><label for="f-cost">目标综合成本（元）</label><input id="f-cost" type="number" inputmode="decimal" min="0.01" step="0.01"></div>
        </div>
        <details class="fold" id="adv-fold">
          <summary>更多参数：分红/股价增速、回撤红线、做T、红利税与再投</summary>
          <div class="fold-body">
            <div class="adv-grid">
              <div class="field"><label for="f-dgrow">每股分红年增速（%，默认近5年+可持续约束）</label><input id="f-dgrow" type="number" inputmode="decimal" min="-20" max="40" step="0.5" value="2"></div>
              <div class="field"><label for="f-pgrow">股价年增速（基准%，默认ROE×留存率）</label><input id="f-pgrow" type="number" inputmode="decimal" min="-30" max="40" step="0.5" value="3"></div>
              <div class="field"><label for="f-r1">第1月回撤上限（%）</label><input id="f-r1" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="1"></div>
              <div class="field"><label for="f-r2">第2月回撤上限（%）</label><input id="f-r2" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="2"></div>
              <div class="field"><label for="f-r3">第3月回撤上限（%）</label><input id="f-r3" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="3"></div>
              <div class="field"><label for="f-tfrac">做T单次动用底仓（%）</label><input id="f-tfrac" type="number" inputmode="decimal" min="1" max="50" step="1" value="10"></div>
              <div class="field"><label for="f-tpm">做T次数（次/月）</label><input id="f-tpm" type="number" inputmode="decimal" min="0" max="30" step="0.5" value="2"></div>
            </div>
            <div class="tbl-note" id="growth-basis" style="margin-top:8px;"></div>
            <div class="checks">
              <label class="check"><input type="checkbox" id="f-r4" checked> 第4月必须保本盈利，否则按规则终止平仓</label>
              <label class="check"><input type="checkbox" id="f-tax" checked> 持有满1年免20%红利税（首年先按20%）</label>
              <label class="check"><input type="checkbox" id="f-reinvest" checked> 分红到账次日再投同一只股票</label>
              <label class="check"><input type="checkbox" id="f-dot"> 启用底仓做T/波段估算</label>
            </div>
            <div class="btn-row" style="margin-top:11px;">
              <button type="button" class="btn small primary" id="recalc-btn">重新计算</button>
              <button type="button" class="btn small ghost" id="reset-btn">恢复该股默认参数</button>
            </div>
          </div>
        </details>
      </div>

      <div class="kpi-grid" id="kpis"></div>
      <div class="alloc-box" id="alloc-box"></div>
    </section>

    <section class="card">
      <div class="sec-head">
        <div class="sec-num">1</div>
        <div><h2>分批买入计划</h2><p>按 A 股 100 股/手向下取整，照着挂条件单或设价格提醒</p></div>
      </div>
      <div class="callout" id="ladder-callout"></div>
      <div class="chart-wrap" id="ladder-chart"></div>
      <div class="tbl-wrap" id="ladder-table"></div>
      <div class="tbl-note" id="ladder-note"></div>
      <div id="ladder-warn"></div>
    </section>

    <section class="card">
      <div class="sec-head">
        <div class="sec-num">2</div>
        <div><h2>分红再投与达标时间</h2><p>假设各档按计划成交，以综合成本为起点；不是收益承诺</p></div>
      </div>
      <div id="scn-cards" class="scn-cards"></div>
      <div class="chart-wrap" id="cagr-chart"></div>
      <div class="legend">
        <span><i style="background:#94a3b8"></i>保守</span>
        <span><i style="background:#2563eb"></i>基准</span>
        <span><i style="background:#16a34a"></i>乐观</span>
        <span><i style="background:#dc2626"></i>目标年化</span>
      </div>
      <div class="callout" id="yearly-summary"></div>
      <details class="fold">
        <summary>查看逐年分红再投明细（前 10 年 · 当前情景）</summary>
        <div class="fold-body tbl-wrap" id="yearly-table"></div>
        <div class="tbl-note" id="yearly-basis" style="padding:0 14px;"></div>
        <div class="tbl-note" style="padding:0 14px 10px;">口径：首年分红按 20% 红利税，满 1 年后免税；分红到账次日按当年情景价再投、100 股整数倍；未买满 1 手的零钱和现金垫按年化 1.5% 计息。</div>
      </details>
    </section>

    <section class="card">
      <div class="sec-head">
        <div class="sec-num">3</div>
        <div><h2>回撤红线压力测试</h2><p>模拟不同月度跌幅下，第 1～4 月是否守住四条纪律红线</p></div>
      </div>
      <div class="callout" id="redline-banner"></div>
      <div id="redline-table"></div>
      <div class="tbl-note">口径：收益 = 已成交市值 + 剩余现金（按年化 1.5% 计息） − 总资金，相对总资金计算；假设跌到触发价即成交。红线只作纪律提醒，不是保本承诺，也不代表实际一定能按红线价成交。</div>
      <div class="sub-card" id="t-box"></div>
    </section>

    <section class="card">
      <div class="sec-head">
        <div class="sec-num">4</div>
        <div><h2>照着执行</h2><p>给父亲的执行清单，可打印或复制带走</p></div>
      </div>
      <div class="exec-actions">
        <button type="button" class="btn small primary" id="print-btn">🖨 打印 / 存为 PDF</button>
        <button type="button" class="btn small" id="copy-btn">复制执行清单</button>
        <span class="nl-msg" id="copy-msg" style="margin-top:8px;min-height:0;"></span>
      </div>
      <ol class="steps" id="steps"></ol>
      <div class="rule-strip" id="rule-strip"></div>
      <details class="fold">
        <summary>策略准入核对、近 5 年分红与历史走势</summary>
        <div class="fold-body" id="rules"></div>
      </details>
      <details class="fold">
        <summary>计算口径与假设（点开核对）</summary>
        <div class="fold-body" id="assumptions"></div>
      </details>
    </section>

    <section class="card ai-panel">
      <details class="fold" style="border-top:none;margin-top:0;padding-top:0;">
        <summary>接入大模型（可选）：只负责“听懂”和“解释”，数字仍由本地代码计算</summary>
        <div class="fold-body">
          <div class="ai-grid">
            <div class="field"><label for="ai-endpoint">接口地址（OpenAI 兼容 /chat/completions）</label><input id="ai-endpoint" type="url" placeholder="https://api.openai.com/v1/chat/completions"></div>
            <div class="field"><label for="ai-model">模型名称</label><input id="ai-model" type="text" placeholder="例如 gpt-4o-mini / deepseek-chat"></div>
            <div class="field"><label for="ai-key">API Key（只存在本机浏览器）</label><input id="ai-key" type="password" autocomplete="off" placeholder="不上传网站仓库"></div>
          </div>
          <div class="btn-row" style="margin-top:10px;">
            <button type="button" class="btn small primary" id="ai-save">保存到本机</button>
            <button type="button" class="btn small" id="ai-parse">AI 解析上面那句话</button>
            <button type="button" class="btn small" id="ai-explain">AI 解读当前方案</button>
            <button type="button" class="btn small ghost" id="ai-clear">清空密钥</button>
          </div>
          <div class="ai-box hidden" id="ai-box"></div>
          <div class="ai-err" id="ai-err"></div>
          <div class="tbl-note">大模型只负责把需求变成参数、把已算好的结果讲成大白话，改不了任何数字。API 不支持浏览器跨域时会报错，此时继续使用本地规则即可。</div>
        </div>
      </details>
    </section>
  </div>

  <section class="card bounds">
    <div class="sec-head">
      <div class="sec-num">📌</div>
      <div><h2>策略内核与边界</h2><p>写在工具里的硬规则，不跑偏</p></div>
    </div>
    <div class="bounds-grid">
      <div class="bound">
        <h3>只选什么</h3>
        <ul>
          <li>国央企：央企 / 地方国企，长期稳定盈利、几十年不倒闭</li>
          <li>连续近 5 年分红率 &gt; 3% 的高股息标的</li>
          <li>认可：贵州茅台、中国海油、国有大行、中国太平、中国平安</li>
        </ul>
      </div>
      <div class="bound">
        <h3>怎么买</h3>
        <ul>
          <li>好公司 + 好价格 + 长期持有；不追涨，等回调</li>
          <li>跌破 5 日均线且次日未收回，先减仓；回调再接回</li>
          <li>分红到账次日再投同一只；持有满 1 年免 20% 红利税</li>
        </ul>
      </div>
      <div class="bound">
        <h3>明确不做</h3>
        <ul>
          <li>不做科技股（商业模式未闭环、暴涨暴跌）</li>
          <li>不自动交易：只测算和提醒，下单由人决定</li>
          <li>不预测股价、不承诺收益；“保本”只是纪律线</li>
        </ul>
      </div>
    </div>
  </section>
  </div>

  <div id="mode-hold" class="hidden">
    <section class="hero hist-hero">
      <div class="hero-top">
        <span class="hero-badge">傻瓜投资法</span>
        <span class="hero-badge">除权日尾盘竞价买</span>
        <span class="hero-badge">中间不操作 · 现金分红不再投</span>
      </div>
      <h1>除权日买入持有回测</h1>
      <p class="hero-sub">两种用法：① 在分红除权当天按收盘价（尾盘竞价）一次性买入；② 直接填你想买入的价格，系统按真实历史日K自动找出哪天买到。中间不做买卖，现金分红拿在手里不再投；配真实K线图、买卖点和成本线，几月几号、每股成本、分红后成本一眼看清。</p>
    </section>

    <section class="card search-card">
      <div class="sec-head" style="margin-bottom:10px;">
        <div class="sec-num">＋</div>
        <div><h2>选择股票</h2><p>输入名称、代码或拼音；全池 598 只 A 股都能回测（除权日买入 / 按指定价买入）</p></div>
      </div>
      <div class="search-row">
        <div class="search-box">
          <input id="hold-stock-search" type="search" inputmode="search" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" placeholder="输入股票名称或 6 位代码，例如：光大银行 / 601818" aria-label="搜索要做除权持有回测的股票">
          <div id="hold-sug" class="sug" role="listbox"></div>
        </div>
        <button type="button" class="btn primary" id="hold-search-btn">搜索</button>
      </div>
      <div class="quick" id="hold-quick">
        <span class="quick-label">常用：</span>
        <button type="button" class="chip" data-holdsym="601818">光大银行</button>
        <button type="button" class="chip" data-holdsym="601658">邮储银行</button>
        <button type="button" class="chip" data-holdsym="600519">贵州茅台</button>
        <button type="button" class="chip" data-holdsym="600938">中国海油</button>
        <button type="button" class="chip" data-holdsym="600036">招商银行</button>
        <button type="button" class="chip" data-holdsym="601398">工商银行</button>
      </div>
    </section>

    <div class="card hist-empty-state" id="hold-empty">选择一只股票，按除权日收盘价买入，或直接填你想买入的价格；系统会用真实历史行情自动找出买入日期并计算成本。</div>

    <div class="card hist-loading hidden" id="hold-loading">
      <div class="spin"></div>
      <div><b>正在加载全市场历史行情…</b><div class="muted" id="hold-loading-msg">首次打开需下载约 8 MB 历史日线（前复权 + 不复权），之后会直接复用。</div></div>
    </div>

    <div id="hold-result" class="hidden">
      <section class="card" id="hold-stock-card">
        <div class="stock-head">
          <div class="stock-id" style="min-width:0;flex:1 1 260px;">
            <div class="stock-name" id="hold-name">—</div>
            <div class="stock-tags" id="hold-tags"></div>
            <div class="hist-mini-note" id="hold-range-note"></div>
          </div>
          <div class="stock-price-wrap">
            <div class="stock-price" id="hold-last-price">—</div>
            <div class="stock-meta" id="hold-last-date"></div>
          </div>
        </div>
        <div class="action-band" id="hold-band"></div>
        <div class="hold-cost-strip" id="hold-cost-strip"></div>

        <div class="params">
          <div class="params-head">
            <b>傻瓜持有条件</b><span id="hold-cond-sub">按除权日收盘价买入（不复权真实价），中间不交易；现金分红不再投</span>
          </div>
          <div class="form-grid hold-form">
            <div class="field"><label for="hold-buy-mode">买入方式</label><select id="hold-buy-mode"><option value="ex">按除权日收盘价买入（傻瓜法）</option><option value="price">按我指定的价格买入</option></select></div>
            <div class="field" id="hold-f-ex"><label for="hold-ex">除权日买入（尾盘收盘价）</label><select id="hold-ex"></select></div>
            <div class="field hidden" id="hold-f-buyprice"><label for="hold-buy-price">我想在多少钱买入（元）</label><input id="hold-buy-price" type="number" inputmode="decimal" min="0.01" step="0.01" placeholder="例如 3.05"></div>
            <div class="field hidden" id="hold-f-buystart"><label for="hold-buy-start">从哪天开始等这个价</label><input id="hold-buy-start" type="date"></div>
            <div class="field"><label for="hold-sell">最晚卖出日期（收盘价）</label><input id="hold-sell" type="date"></div>
            <div class="field"><label for="hold-target">目标价（选填，收盘首次≥就卖）</label><input id="hold-target" type="number" inputmode="decimal" min="0" step="0.01" placeholder="例如 4.25，留空按日期卖"></div>
            <div class="field"><label for="hold-capital">初始本金（万元）</label><input id="hold-capital" type="number" inputmode="decimal" min="1" step="10" value="365"></div>
          </div>
          <div class="hist-mini-note hidden" id="hold-price-hint">按指定价格买入：从「起始日期」起逐日查真实不复权日K，首次触及你的价格就买入——若当天开盘价 ≤ 想买价，按更便宜的开盘价成交；否则当天最低价 ≤ 想买价，按想买价成交。</div>
          <div class="hist-presets" id="hold-presets">
            <span class="quick-label">快捷案例：</span>
            <button type="button" class="chip" data-holdpreset="gd2024">光大 · 2024除权买 → 2025-06卖</button>
            <button type="button" class="chip" data-holdpreset="gd2024_425">光大 · 2024除权买 → 4.25卖</button>
            <button type="button" class="chip" data-holdpreset="gd2020">光大 · 2020除权买 → 2025-06卖</button>
            <button type="button" class="chip" data-holdpreset="gd2022">光大 · 2022除权买 → 2025-06卖</button>
            <button type="button" class="chip" data-holdpreset="gd_price305">光大 · 3.05元买 → 2025-06卖</button>
          </div>
          <div class="hist-mini-note" id="hold-note"></div>
        </div>

        <div class="kpi-grid" id="hold-kpis"></div>
        <div class="callout" id="hold-summary"></div>
        <div class="callout warn hidden" id="hold-warn"></div>
      </section>

      <section class="card" id="hold-ex-card">
        <div class="sec-head">
          <div class="sec-num">1</div>
          <div><h2>哪个除权日买最赚？</h2><p>每个除权日按当日收盘价买入，按上面的卖出规则卖出；点一行切换看该买点的详情、K线和成本</p></div>
        </div>
        <div class="scroll-hint">左右滑动查看完整表格</div>
        <div class="tbl-wrap" id="hold-ex-table"></div>
        <div class="tbl-note" id="hold-ex-note"></div>
      </section>

      <section class="card" id="hold-chart-card">
        <div class="sec-head">
          <div class="sec-num">2</div>
          <div><h2>K线图 · 买点与成本</h2><p>真实不复权日K（红涨绿跌），标出买入日、卖出日和分红后每股成本线；点一下或滑动K线，看当天几月几号、开高低收</p></div>
        </div>
        <div class="hold-chart-tabs" id="hold-chart-tabs">
          <button type="button" class="hold-ctab on" data-ktab="kline">K线图</button>
          <button type="button" class="hold-ctab" data-ktab="asset">资产走势</button>
        </div>
        <div id="hold-kline-panel">
          <div class="kline-toolbar">
            <div class="kline-seg" id="hold-kline-range">
              <button type="button" data-krange="holding" class="on">持有区间</button>
              <button type="button" data-krange="y1">近1年</button>
              <button type="button" data-krange="y3">近3年</button>
              <button type="button" data-krange="all">全部</button>
            </div>
            <div class="kline-seg" id="hold-kline-gran">
              <button type="button" data-kgran="day">日K</button>
              <button type="button" data-kgran="week">周K</button>
              <button type="button" data-kgran="month">月K</button>
              <button type="button" data-kgran="quarter">季K</button>
            </div>
          </div>
          <div class="kline-tip" id="hold-kline-tip">K线加载后，点或滑动K线查看当天日期、开盘、最高、最低、收盘。</div>
          <div class="kline-legend">
            <span><i style="background:#dc2626"></i>上涨</span>
            <span><i style="background:#15803d"></i>下跌</span>
            <span><i class="line" style="background:#f59e0b"></i>MA5</span>
            <span><i class="line" style="background:#2563eb"></i>MA20</span>
            <span><i class="cost"></i>分红后成本</span>
            <span><i class="hold"></i>持有区间</span>
          </div>
          <div class="kline-box" id="hold-kline"></div>
          <div class="hist-chart-tip" id="hold-kline-note"></div>
        </div>
        <div id="hold-asset-panel" class="hidden">
          <div class="chart-wrap" id="hold-chart"></div>
          <div class="legend">
            <span><i style="background:#2563eb"></i>总资产（万元）</span>
            <span><i style="background:#94a3b8"></i>初始本金</span>
          </div>
          <div class="hist-chart-tip" id="hold-chart-tip"></div>
        </div>
      </section>

      <section class="card">
        <div class="sec-head">
          <div class="sec-num">3</div>
          <div><h2>期间分红与口径</h2><p>买入除权日之后、卖出日之前实施的现金分红，拿现金不再投</p></div>
        </div>
        <details class="fold" id="hold-div-fold">
          <summary id="hold-div-summary">查看期间现金分红明细</summary>
          <div class="fold-body">
            <div class="tbl-wrap" id="hold-div-table"></div>
            <div class="tbl-note">分红事件来自东方财富历史分红表；买入除权日当天的那次分红不归买入方（当天除息），只计算之后实施的分红；表内为税前金额。</div>
          </div>
        </details>
        <details class="fold">
          <summary>计算口径与假设（点开核对）</summary>
          <div class="fold-body" id="hold-assumptions"></div>
        </details>
      </section>
    </div>
  </div>

  <div id="mode-hist" class="hidden">
    <section class="hero hist-hero">
      <div class="hero-top">
        <span class="hero-badge">历史真实数据</span>
        <span class="hero-badge">分红再投 · 复利年化</span>
        <span class="hero-badge">A 股池 598 只</span>
      </div>
      <h1>历史分红再投回测</h1>
      <p class="hero-sub">假设过去某天按收盘价一次性买入，把现金分红在除息日收盘价继续买入同一只股票，算清到今天赚了多少、复利年化多少。与前瞻建仓测算分开显示，不混口径。</p>
    </section>

    <section class="card search-card">
      <div class="sec-head" style="margin-bottom:10px;">
        <div class="sec-num">＋</div>
        <div><h2>选择股票</h2><p>输入名称、代码或拼音，支持常用标的快捷选择；全池 598 只都能回测</p></div>
      </div>
      <div class="search-row">
        <div class="search-box">
          <input id="hist-stock-search" type="search" inputmode="search" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" placeholder="输入股票名称或 6 位代码，例如：光大银行 / 601818" aria-label="搜索要回测的股票">
          <div id="hist-sug" class="sug" role="listbox"></div>
        </div>
        <button type="button" class="btn primary" id="hist-search-btn">搜索</button>
      </div>
      <div class="quick" id="hist-quick">
        <span class="quick-label">常用：</span>
        <button type="button" class="chip" data-hsym="601818">光大银行</button>
        <button type="button" class="chip" data-hsym="601658">邮储银行</button>
        <button type="button" class="chip" data-hsym="600519">贵州茅台</button>
        <button type="button" class="chip" data-hsym="600938">中国海油</button>
        <button type="button" class="chip" data-hsym="600036">招商银行</button>
        <button type="button" class="chip" data-hsym="601398">工商银行</button>
      </div>
    </section>

    <div class="card hist-empty-state" id="hist-empty">选择一只股票，输入起始日期和本金，就会按真实历史数据自动计算。</div>

    <div class="card hist-loading hidden" id="hist-loading">
      <div class="spin"></div>
      <div><b>正在加载全市场历史行情…</b><div class="muted" id="hist-loading-msg">首次打开需下载约 8 MB 历史日线数据（前复权 + 不复权），之后会直接复用。</div></div>
    </div>

    <div id="hist-result" class="hidden">
      <section class="card" id="hist-stock-card">
        <div class="stock-head">
          <div class="stock-id" style="min-width:0;flex:1 1 260px;">
            <div class="stock-name" id="hist-name">—</div>
            <div class="stock-tags" id="hist-tags"></div>
            <div class="hist-mini-note" id="hist-range-note"></div>
          </div>
          <div class="stock-price-wrap">
            <div class="stock-price" id="hist-last-price">—</div>
            <div class="stock-meta" id="hist-last-date"></div>
          </div>
        </div>
        <div class="action-band" id="hist-band"></div>

        <div class="params">
          <div class="params-head">
            <b>回测条件</b><span>改日期或本金立即重算；按起始日、结束日收盘价成交</span>
          </div>
          <div class="form-grid hist-form">
            <div class="field"><label for="h-start">起始日期（收盘价买入）</label><input id="h-start" type="date"></div>
            <div class="field"><label for="h-end">结束日期（收盘价卖出）</label><input id="h-end" type="date"></div>
            <div class="field"><label for="h-capital">初始本金（万元）</label><input id="h-capital" type="number" inputmode="decimal" min="1" step="10" value="365"></div>
          </div>
          <div class="hist-presets" id="hist-presets">
            <span class="quick-label">快捷案例：</span>
            <button type="button" class="chip" data-hpreset="gd2020">光大 · 2020年初 · 365万</button>
            <button type="button" class="chip" data-hpreset="gd2020mid">光大 · 2020年中 · 365万</button>
            <button type="button" class="chip" data-hpreset="yc2020">邮储 · 2020年初 · 365万</button>
            <button type="button" class="chip" data-hpreset="mt2020">茅台 · 2020年初 · 365万</button>
          </div>
          <div class="hist-mini-note" id="hist-clamp-note"></div>
        </div>

        <div class="kpi-grid" id="hist-kpis"></div>
        <div class="callout" id="hist-summary"></div>
        <div class="callout warn hidden" id="hist-warn"></div>
      </section>

      <section class="card">
        <div class="sec-head">
          <div class="sec-num">1</div>
          <div><h2>资产走势</h2><p>按月末采样展示从起点到终点的资产变化；虚线为本金</p></div>
        </div>
        <div class="chart-wrap" id="hist-chart"></div>
        <div class="legend">
          <span><i style="background:#2563eb"></i>期末总资产（万元）</span>
          <span><i style="background:#94a3b8"></i>初始本金</span>
        </div>
        <div class="hist-chart-tip" id="hist-chart-tip"></div>
      </section>

      <section class="card">
        <div class="sec-head">
          <div class="sec-num">2</div>
          <div><h2>逐年资产明细</h2><p>按自然年最后一个交易日结算；复利年化按截至该日的实际天数计算</p></div>
        </div>
        <div class="scroll-hint">左右滑动查看完整表格</div>
        <div class="tbl-wrap" id="hist-year-table"></div>
        <div class="tbl-note" id="hist-year-note"></div>
      </section>

      <section class="card">
        <div class="sec-head">
          <div class="sec-num">3</div>
          <div><h2>复利年化 vs 单利年化</h2><p>标准年化用复利；单利只作对照，不能把单利当年化收益</p></div>
        </div>
        <div class="two-col">
          <div class="sub-card" id="hist-compound-card"></div>
          <div class="sub-card" id="hist-simple-card"></div>
        </div>
        <div class="callout" id="hist-compare-note"></div>
      </section>

      <section class="card">
        <div class="sec-head">
          <div class="sec-num">4</div>
          <div><h2>期间分红与口径</h2><p>前复权收益已包含现金分红再投；下面列出期间现金分红事件供核对</p></div>
        </div>
        <details class="fold" id="hist-div-fold">
          <summary id="hist-div-summary">查看期间现金分红明细</summary>
          <div class="fold-body">
            <div class="tbl-wrap" id="hist-div-table"></div>
            <div class="tbl-note">分红事件来自东方财富历史分红表，仅展示除息日在回测区间内且每股现金分红大于 0 的记录；“名义每股合计”未考虑再投后股数增加，仅用于核对。</div>
          </div>
        </details>
        <details class="fold">
          <summary>计算口径与假设（点开核对）</summary>
          <div class="fold-body" id="hist-assumptions"></div>
        </details>
      </section>
    </div>
  </div>

  <div class="footer" id="foot"></div>
</main>
"""


def _directory_payload(stocks: Sequence[Dict[str, Any]] | None = None) -> List[List[str]]:
    """加载全市场股票名称/代码/拼音目录，用于搜索联想；失败时返回空列表。"""
    try:
        directory = _load_directory()
        return [[str(x[0]), str(x[1]), str(x[2] if len(x) > 2 else "")] for x in directory if x and x[0] and x[1]]
    except Exception:
        return []


def render_ai_plan_page(
    payload: Dict[str, Any],
    updated_at: str = "",
    directory: Sequence[Sequence[str]] | None = None,
    docs_dir: Path | str | None = None,
) -> str:
    """渲染独立版 AI 建仓方案测算器：HTML 壳 + 外置可缓存的 CSS/JS/启动数据资源。"""
    meta = payload.get("meta") or {}
    updated = updated_at or str(meta.get("updated_at") or "")
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    dir_src = directory if directory is not None else _directory_payload()
    dir_json = json.dumps([list(x) for x in dir_src], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    prelude = (
        "window.__BP_DATA=" + data_json + ";"
        "window.__AI_DIR=" + dir_json + ";"
        "window.__AI_UPDATED_AT=" + json.dumps(updated, ensure_ascii=False) + ";"
    )
    app_js = _JS_PATH.read_text(encoding="utf-8")
    # 把大块资源外置到 docs/assets，让浏览器分别缓存，ai_plan.html 壳降到几 KB
    target_docs = Path(docs_dir) if docs_dir is not None else (_HERE.parents[1] / "docs")
    assets_dir = target_docs / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "ai_plan_app.css").write_text(_CSS, encoding="utf-8")
    (assets_dir / "ai_plan_boot.js").write_text(prelude, encoding="utf-8")
    (assets_dir / "ai_plan_app.js").write_text(app_js, encoding="utf-8")
    return (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n"
        "<meta charset=\"utf-8\" />\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\" />\n"
        "<meta name=\"theme-color\" content=\"#123b66\" />\n"
        "<title>AI 建仓方案测算器 · 独立工具</title>\n"
        "<link rel=\"icon\" type=\"image/svg+xml\" href=\"favicon.svg\" />\n"
        "<link rel=\"stylesheet\" href=\"assets/ai_plan_app.css\" />\n"
        "<link rel=\"preload\" as=\"script\" href=\"assets/ai_plan_boot.js\" />\n"
        "<link rel=\"preload\" as=\"script\" href=\"assets/ai_plan_app.js\" />\n"
        "</head>\n<body>\n" + _HTML + "\n"
        "<script src=\"assets/ai_plan_boot.js\"></script>\n"
        "<script src=\"assets/ai_plan_app.js\"></script>\n"
        "</body>\n</html>\n"
    )


def render_legacy_redirect(target: str = "ai_plan.html") -> str:
    """旧地址兼容：保留查询参数并跳到独立新版页面。"""
    return (
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\" />"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />"
        "<title>AI 建仓方案测算器</title>"
        "<script>location.replace(" + json.dumps(target) + " + location.search + location.hash);</script>"
        "<style>body{font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;"
        "background:#f2f5f9;color:#0f1f33;padding:32px 18px;line-height:1.8;}a{color:#0f4c81;font-weight:700;}</style>"
        "</head><body><p>正在打开新版 AI 建仓方案测算器…</p>"
        "<p><a href=\"" + target + "\">如果页面没有自动跳转，请点这里 ›</a></p></body></html>"
    )