"""券商实盘接入准备页（docs/broker.html）。

本页只做接入说明与合规清单，不连接券商、不收集账号密码、不发送真实委托。
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from .sector_site import _CSS, _header
from .search_overlay import build_pool_search, render_search_overlay, write_search_data_asset

ROOT = Path(__file__).resolve().parents[2]

_BROKER_CSS = """
.cp-wrap{width:100%;max-width:1260px;margin:0 auto;padding:0 16px 36px;box-sizing:border-box;overflow-x:hidden;}
.bk-hero{background:linear-gradient(135deg,#111827 0%,#1e3a5f 55%,#92400e 100%);color:#fff;border-radius:18px;padding:22px 24px;margin:6px 0 14px;}
.bk-hero h1{margin:0 0 8px;font-size:25px;font-weight:800;line-height:1.35;}
.bk-hero .sub{font-size:12.5px;color:#cbd5e1;line-height:1.8;}
.bk-hero .verdict{font-size:13px;line-height:1.8;margin-top:9px;color:#e2e8f0;}
.bk-hero .verdict b{color:#fde68a;}
.bk-pill{display:inline-flex;align-items:center;gap:6px;padding:4px 11px;border-radius:999px;font-size:11.5px;font-weight:800;background:rgba(251,191,36,.18);color:#fde68a;border:1px solid rgba(251,191,36,.35);vertical-align:middle;margin-left:6px;}
.bk-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:12px 0 6px;}
@media(max-width:900px){.bk-kpis{grid-template-columns:repeat(2,minmax(0,1fr));}}
.bk-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:13px;padding:11px 12px;border-top:3px solid var(--c,#2563eb);}
.bk-kpi .k{font-size:11px;color:#64748b;font-weight:700;}
.bk-kpi .v{font-size:19px;font-weight:800;margin-top:4px;color:#0f172a;line-height:1.35;}
.bk-kpi .n{font-size:11px;color:#94a3b8;margin-top:3px;line-height:1.5;}
.bk-sec{background:#fff;border:1px solid #e6eaf2;border-radius:16px;padding:16px 18px;margin:14px 0;box-shadow:0 1px 2px rgba(15,23,42,.03);min-width:0;}
.bk-sec > h3{margin:0 0 4px;font-size:17px;font-weight:800;color:#0f172a;display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.bk-sec > .desc{font-size:12.5px;color:#64748b;line-height:1.75;margin:0 0 10px;}
.bk-warn{background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:11px 14px;font-size:12.5px;line-height:1.8;color:#78350f;margin:8px 0;}
.bk-danger{background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:11px 14px;font-size:12.5px;line-height:1.8;color:#991b1b;margin:8px 0;}
.bk-ok{background:#ecfdf5;border:1px solid #a7f3d0;border-radius:12px;padding:11px 14px;font-size:12.5px;line-height:1.8;color:#065f46;margin:8px 0;}
.bk-table-wrap{overflow:auto;border:1px solid #e2e8f0;border-radius:12px;margin-top:8px;}
table.bk-table{border-collapse:collapse;width:100%;min-width:900px;font-size:12px;table-layout:fixed;}
table.bk-table th:nth-child(1),table.bk-table td:nth-child(1){width:16%;}
table.bk-table th:nth-child(2),table.bk-table td:nth-child(2){width:14%;}
table.bk-table th:nth-child(3),table.bk-table td:nth-child(3){width:23%;}
table.bk-table th:nth-child(4),table.bk-table td:nth-child(4){width:25%;}
table.bk-table th:nth-child(5),table.bk-table td:nth-child(5){width:22%;}
table.bk-table td{word-break:break-word;white-space:normal !important;overflow-wrap:anywhere;}
table.bk-table th{white-space:normal !important;line-height:1.4;overflow-wrap:anywhere;}
table.bk-table th{background:#f1f5f9;color:#475569;font-weight:800;text-align:left;padding:9px 10px;border-bottom:1px solid #dbe3ee;white-space:nowrap;}
table.bk-table td{padding:9px 10px;border-bottom:1px solid #eef2f8;color:#334155;vertical-align:top;line-height:1.65;}
table.bk-table tr:last-child td{border-bottom:none;}
table.bk-table td b{color:#0f172a;}
.bk-grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:8px;}
@media(max-width:860px){.bk-grid2{grid-template-columns:1fr;}}
.bk-card{background:#fbfdff;border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;min-width:0;}
.bk-card h4{margin:0 0 6px;font-size:13.5px;font-weight:800;color:#0f172a;}
.bk-card p,.bk-card ul{margin:0;padding-left:18px;font-size:12px;line-height:1.85;color:#475569;}
.bk-card p{padding-left:0;}
.bk-card a{color:#1d4ed8;font-weight:700;word-break:break-all;}
.bk-card code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;background:#eef2f8;border-radius:4px;padding:1px 5px;color:#334155;word-break:break-all;}
.bk-flow{display:flex;align-items:stretch;gap:8px;flex-wrap:wrap;margin-top:9px;}
.bk-step{flex:1 1 160px;min-width:150px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:11px;padding:10px 11px;}
.bk-step .n{display:inline-flex;width:20px;height:20px;border-radius:50%;background:#0f766e;color:#fff;font-size:11px;font-weight:800;align-items:center;justify-content:center;margin-bottom:5px;}
.bk-step b{display:block;font-size:12.5px;color:#0f172a;}
.bk-step span{display:block;font-size:11px;color:#64748b;line-height:1.65;margin-top:3px;}
.bk-tag{display:inline-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:999px;background:#eef2f8;color:#475569;margin-right:4px;}
.bk-tag-red{background:#fee2e2;color:#b91c1c;}
.bk-tag-green{background:#dcfce7;color:#166534;}
.bk-tag-amber{background:#fef3c7;color:#92400e;}
.bk-btn{display:inline-flex;align-items:center;gap:6px;border:1px solid #0f766e;background:#0f766e;color:#fff;border-radius:999px;padding:7px 14px;font-size:12.5px;font-weight:800;cursor:pointer;text-decoration:none;font-family:inherit;}
.bk-btn.ghost{background:#f8fafc;color:#334155;border-color:#cbd5e1;}
.bk-btn:hover{opacity:.92;}
.bk-tools{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 2px;}
.bk-footer{font-size:11.5px;color:#94a3b8;line-height:1.7;margin-top:8px;}
@media(max-width:720px){.bk-hero{padding:18px 16px;}.bk-hero h1{font-size:21px;}.bk-sec{padding:13px 12px;}}
"""


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _load_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def render_broker_page(root: Path = ROOT) -> str:
    root = Path(root)
    snap = _load_json(root / "stock_research" / "data" / "validation_snapshot.json")
    summary = snap.get("summary") or {}
    total = int(summary.get("total") or 32)
    passed = int(summary.get("pass") or 0)
    forward = int(summary.get("forward_days") or 0)
    needed = int(summary.get("forward_days_needed") or 60)
    rt = _load_json(root / "stock_research" / "data" / "realtime_paper_state.json")
    totals = rt.get("totals") or {}
    accounts = len(rt.get("accounts") or {})
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    checklist = (
        "AlphaScope 券商实盘接入沟通清单：\n"
        "1. 请问贵司是否支持个人客户申请 QMT / miniQMT 或 PTrade 量化权限？\n"
        "2. 资产门槛、交易经验要求、软件费用与可选券商营业部是什么？\n"
        "3. 如何完成程序化交易报告、风险揭示和协议签署？\n"
        "4. 量化软件登录方式、是否支持本地 Python（xtquant）连接、交易时段与限流规则？\n"
        "5. 实盘账户是否支持独立的模拟/仿真环境？如何做小资金联调？\n"
        "6. 委托、成交、撤单、持仓回报的对账方式与异常处理联系人？"
    )

    body: List[str] = [
        f"<style>{_CSS}{_BROKER_CSS}</style>",
        _header("quant_center.html", "返回量化中心", "券商实盘接入"),
        '<div class="cp-wrap">',
        '<div class="bk-hero">',
        '<h1>🔌 券商实盘接入准备 <span class="bk-pill"><span>●</span>当前未连接</span></h1>',
        '<div class="sub">这一页是实盘接入的入口与准备清单：先研究清楚合规、券商权限和开源项目架构，再决定是否接入。'
        '当前网站不会连接任何券商、不会收集账号密码，也不会发送真实委托。</div>',
        '<div class="verdict">当前实盘闸门：<b>0 / 34 套策略通过</b> · 前向验证 <b>0 / 60 个交易日</b> · 真实委托 <b>0 笔</b>。'
        '在策略通过验证、券商权限和程序化交易报备完成前，系统只做模拟盘和干跑（dry-run）委托单。</div>',
        "</div>",
        '<div class="bk-danger"><b>安全提醒：</b>本页和本项目不会要求你输入券商账号、密码、短信验证码或交易密码；也不要把这些信息发给任何人或写进 GitHub。'
        '任何真实交易都必须由你本人在券商官方渠道申请权限、签署协议并操作；不要使用声称“绕过券商风控/代客理财/保证收益”的第三方服务。</div>',
        '<div class="bk-tools">'
        '<a class="bk-btn" href="realtime_paper.html">⚡ 返回盘中模拟盘</a>'
        '<a class="bk-btn ghost" href="validation.html">🛡 查看策略验证与闸门</a>'
        f'<button type="button" class="bk-btn ghost" id="bk-copy">📋 复制券商沟通清单</button>'
        "</div>",
        '<div class="bk-kpis">',
        f'<div class="bk-kpi" style="--c:#dc2626;"><div class="k">实盘策略闸门</div><div class="v">{passed} / {total} 通过</div><div class="n">未通过验证的策略不会生成实盘委托单</div></div>',
        f'<div class="bk-kpi" style="--c:#d97706;"><div class="k">前向验证进度</div><div class="v">{forward} / {needed} 交易日</div><div class="n">前向样本不足，历史回测不代表未来</div></div>',
        f'<div class="bk-kpi" style="--c:#2563eb;"><div class="k">模拟账户</div><div class="v">{accounts} 套 · {_money_short(totals.get("equity"))}</div><div class="n">虚拟资金，仅用于验证策略与流程</div></div>',
        '<div class="bk-kpi" style="--c:#0f766e;"><div class="k">真实委托</div><div class="v">0 笔</div><div class="n">当前版本只支持本地干跑，不会向券商发单</div></div>',
        "</div>",
        '<div class="bk-sec" id="why">',
        "<h3>为什么现在不能直接帮你买卖？</h3>",
        '<div class="desc">不是加一个按钮就能买：A 股个人实盘程序化交易要同时过四道关，缺一道都不应该接真实资金。</div>',
        '<div class="bk-grid2">',
        '<div class="bk-card"><h4>① 策略关：目前 0 套通过</h4><p>34 套里 16 套可回测，0 套通过全部实盘门槛；前向样本 0/60 个交易日。先让模拟盘跑出足够前向记录，再谈真钱。</p></div>',
        '<div class="bk-card"><h4>② 券商关：个人量化权限要申请</h4><p>QMT / miniQMT、PTrade 等通常要向开户券商申请，涉及资产、交易经验、协议与风险揭示，不同券商门槛不同（网上常见 10 万/50 万等口径，仅作参考，以你的券商为准）。</p></div>',
        '<div class="bk-card"><h4>③ 合规关：程序化交易要报告</h4><p>证监会《证券市场程序化交易管理规定（试行）》和交易所细则要求程序化交易投资者通过券商报告账户、资金、策略、软件等信息；券商对外部接入和交易行为承担管理责任。不得绕开券商风控或使用违规分仓软件。</p></div>',
        '<div class="bk-card"><h4>④ 技术关：接口只应在本机跑</h4><p>券商交易接口不能放在 GitHub Pages 静态网页里，也不能把账号密码写进前端。实盘执行器必须运行在你本机登录的券商官方客户端旁边，并且默认干跑、人工确认、逐笔对账。</p></div>',
        "</div></div>",
        '<div class="bk-sec" id="paths">',
        "<h3>券商实盘接口：四条常见路径对比</h3>",
        '<div class="desc">别人做个人量化实盘，基本都在这几条路里选；不用相信“一键直连所有券商”的宣传。</div>',
        '<div class="bk-table-wrap"><table class="bk-table"><thead><tr><th>路径</th><th>适合谁</th><th>开通/前提</th><th>怎么接本项目</th><th>风险与限制</th></tr></thead><tbody>',
        '<tr><td><b>券商 QMT / miniQMT</b><br><span class="bk-tag bk-tag-green">个人最常见</span></td><td>有券商量化权限的个人，Windows 电脑</td><td>向开户券商申请 QMT/miniQMT；券商提供官方客户端；需程序化交易报备与协议</td><td>本地 Windows 启动 QMT（极简/独立交易模式）→ Python 用 <code>xtquant</code> 或 easytrader 连接；可作为第一优先适配器</td><td>门槛因券商而异；依赖客户端登录；有接口频率、风控和合规要求</td></tr>',
        '<tr><td><b>券商 PTrade</b><br><span class="bk-tag">券商托管</span></td><td>不想自己维护本地交易客户端的人</td><td>券商申请开通；策略运行在券商提供的环境</td><td>把策略信号导出为规则或文件，按 PTrade 平台格式迁移；网页端不直连</td><td>不同券商功能/库受限；策略代码需适配平台；并非所有券商开放</td></tr>',
        '<tr><td><b>机构/专业交易网关</b><br>XTP、OST、HFT 等<br><span class="bk-tag bk-tag-amber">门槛较高</span></td><td>机构、高净值或专业交易者</td><td>通常需要机构/专业投资者资质、专线或券商特别审批</td><td>vn.py 等框架有部分网关，但普通个人一般拿不到</td><td>接入与运维成本高；不适合当前个人模拟盘阶段</td></tr>',
        '<tr><td><b>客户端自动化 / 人工执行</b><br><span class="bk-tag bk-tag-red">谨慎</span></td><td>只做低频、愿意人工确认的人</td><td>无需特殊接口，但不能绕过券商风控</td><td>先由 <code>live_trade.py</code> 生成干跑委托单，再到券商 APP 人工下单</td><td>easytrader 等旧式模拟点击方式稳定性和合规风险高；不建议接入真实资金</td></tr>',
        '</tbody></table></div>',
        "</div>",
        '<div class="bk-sec" id="projects">',
        "<h3>学习别人的项目：三个典型开源架构</h3>",
        '<div class="desc">参考它们的“分层”思路，而不是把别人的代码直接接上你的钱。</div>',
        '<div class="bk-grid2">',
        '<div class="bk-card"><h4>vn.py（VeighNa）</h4><ul>'
        '<li>核心思路：<b>Gateway 适配层</b>把不同券商/期货 API 隔离，上层策略只面对统一的行情、委托、成交、持仓对象。</li>'
        '<li>事件驱动引擎 + OMS（订单管理）+ 风控应用分离；支持 CTP、XTP、国泰君安 HFT、华鑫奇点等机构/专业网关。</li>'
        '<li>可借鉴：本项目也把 <code>BrokerAdapter</code> 独立出来，策略信号和券商接口不耦合；换券商只换适配器。</li>'
        '<li>链接：<a href="https://www.vnpy.com/docs/cn/community/info/introduction.html" target="_blank" rel="noopener">vn.py 功能介绍</a></li>'
        '</ul></div>',
        '<div class="bk-card"><h4>easytrader（miniqmt 接口）</h4><ul>'
        '<li>提供统一的 <code>connect / balance / position / buy / sell</code> 调用风格，连接本机 QMT 客户端的 <code>userdata_mini</code> 路径和资金账号。</li>'
        '<li>说明 QMT 必须勾选极简模式/独立交易模式；路径和账号属于本地隐私配置，不应提交到代码仓库。</li>'
        '<li>可借鉴：本地配置放隐藏目录（本项目用 <code>.cache/live/broker_config.json</code>，不提交）；交易前先查询资金与持仓。</li>'
        '<li>链接：<a href="https://easytrader.readthedocs.io/zh-cn/master/miniqmt/" target="_blank" rel="noopener">easytrader miniqmt 文档</a></li>'
        '</ul></div>',
        '<div class="bk-card"><h4>cytrade2（QMT/xtquant 项目骨架）</h4><ul>'
        '<li>完整链路：QMT 连接与重连、行情订阅、策略运行与状态恢复、订单追踪与成交回调、持仓与盈亏统计、Watchdog 告警、Web 控制台。</li>'
        '<li>安全做法：仓库默认不包含真实账号/密码/令牌/本地客户端路径，运行前由使用者本地配置。</li>'
        '<li>可借鉴：每个订单用本地 UUID 映射券商委托号；断线重连后恢复状态；任何异常先暂停而不是盲目重试下单。</li>'
        '<li>链接：<a href="https://pypi.org/project/cytrade2/" target="_blank" rel="noopener">cytrade2 项目说明</a></li>'
        '</ul></div>',
        '<div class="bk-card"><h4>监管与券商官方口径</h4><ul>'
        '<li><a href="https://www.gov.cn/gongbao/2024/issue_11426/202406/content_6959680.html" target="_blank" rel="noopener">证监会《证券市场程序化交易管理规定（试行）》</a>：明确程序化交易报告、异常交易监控等要求。</li>'
        '<li><a href="https://docs.static.szse.cn/www/lawrules/rule/trade/W020250403603802169453.pdf" target="_blank" rel="noopener">深交所程序化交易管理实施细则</a>：首次程序化交易前向券商报告，核查确认后方可进行。</li>'
        '<li><a href="https://emt.eastmoneysec.com/article/article-info/123025580" target="_blank" rel="noopener">券商量化权限开通条件示例</a>：不同券商对资产、经验、编程和报备要求不同，以开户券商为准。</li>'
        '</ul></div>',
        "</div></div>",
        '<div class="bk-sec" id="architecture">',
        "<h3>本项目的实盘接口设计（已落地安全骨架）</h3>",
        '<div class="desc">网页负责展示和研究；真正的实盘执行器只在本地运行。当前版本已加 <code>live_trade.py</code> 干跑入口和适配器接口，默认不会发送任何真实委托。</div>',
        '<div class="bk-flow">',
        '<div class="bk-step"><span class="n">1</span><b>策略信号</b><span>读取模拟盘 <code>paper_state.json</code> 的待执行委托</span></div>',
        '<div class="bk-step"><span class="n">2</span><b>实盘闸门</b><span>只放行通过验证且在前向观察名单的策略；当前 0 套，因此干跑单为 0</span></div>',
        '<div class="bk-step"><span class="n">3</span><b>风控检查</b><span>单只≤20%、现金充足、100 股整数手、涨跌停与 T+1 约束</span></div>',
        '<div class="bk-step"><span class="n">4</span><b>券商适配器</b><span><code>DryRunBroker</code> 只出委托单；QMT/PTrade 适配器待权限开通后接入</span></div>',
        '<div class="bk-step"><span class="n">5</span><b>人工确认 + 对账</b><span>本地确认后才可能发单；回报与券商成交逐笔对账</span></div>',
        "</div>",
        '<div class="bk-grid2" style="margin-top:12px;">',
        '<div class="bk-card"><h4>当前已提供</h4><ul>'
        '<li><code>live_trade.py --dry-run</code>：读取模拟盘信号，经过验证闸门与风控检查，只输出干跑委托单，不联网、不下单。</li>'
        '<li><code>stock_research/execution/broker_interface.py</code>：<code>BrokerAdapter</code> 抽象接口、委托单数据结构、<code>DryRunBroker</code> 与 QMT 适配器占位（未启用）。</li>'
        '<li><code>broker_config.example.json</code>：本地配置模板（不含任何账号/密码）；真实配置放 <code>.cache/live/broker_config.json</code>，不提交。</li>'
        '<li>本页面与首页入口：只提供说明、合规清单和跳转，不做券商登录。</li>'
        '</ul></div>',
        '<div class="bk-card"><h4>接通真实券商前需要你做的</h4><ol style="margin:0;padding-left:18px;font-size:12px;line-height:1.85;color:#475569;">'
        '<li>联系开户券商客户经理，确认是否支持 QMT/miniQMT 或 PTrade，以及资产/经验门槛和程序化报备流程。</li>'
        '<li>在官方渠道签署协议、完成风险测评和程序化交易报告；不要把账号密码交给任何第三方。</li>'
        '<li>本地安装券商官方客户端，申请仿真/小资金环境；把配置写到本地隐藏文件。</li>'
        '<li>先跑通 <code>live_trade.py --dry-run</code> 和成交回报对账，再由你本人明确确认开启小资金实盘。</li>'
        '</ol></div>',
        "</div></div>",
        '<div class="bk-sec" id="steps">',
        "<h3>券商申请与接入步骤（按顺序做）</h3>",
        '<div class="bk-card"><ol style="margin:0;padding-left:19px;font-size:12.5px;line-height:1.95;color:#334155;">'
        '<li><b>先跑模拟盘：</b>在盘中实时模拟盘观察至少 60 个交易日前向表现，至少 1 套策略通过全部实盘闸门。当前 0/32、0/60 日。</li>'
        '<li><b>问券商：</b>把本页“复制券商沟通清单”发给开户券商客户经理，确认 QMT/miniQMT/PTrade 是否可开、门槛、费用、软件下载地址。</li>'
        '<li><b>合规办理：</b>按券商要求完成程序化交易报告、协议签署、风险揭示；不要使用配资、分仓或绕开券商风控的软件。</li>'
        '<li><b>本地联调：</b>在 Windows 安装券商官方客户端并登录，配置本地 <code>.cache/live/broker_config.json</code>（只在本机，不提交），先使用仿真环境。</li>'
        '<li><b>干跑对账：</b>运行 <code>python live_trade.py --dry-run</code> 核对委托单；接入真实网关后先用最小资金验证成交、撤单、持仓和回报。</li>'
        '<li><b>小资金实盘：</b>只有你本人明确确认后才开启实盘发送；系统必须保留单日限额、熔断暂停和一键停止。</li>'
        '</ol></div></div>',
        '<div class="bk-footer">alphaScope 实盘接入准备页 · 页面生成 ' + _esc(now) + ' · 本页不构成投资建议，不提供代客理财或收益承诺；所有真实交易决策和风险由你本人承担。</div>',
        "</div>",
    ]

    copy_js = """
<script>
(function(){
  var btn = document.getElementById("bk-copy");
  if(!btn) return;
  btn.addEventListener("click", function(){
    var txt = __CHECKLIST_JSON__;
    function ok(){ btn.textContent = "✅ 已复制沟通清单"; setTimeout(function(){ btn.textContent = "📋 复制券商沟通清单"; }, 2000); }
    function fallback(){
      try {
        var ta = document.createElement("textarea"); ta.value = txt; ta.style.position = "fixed"; ta.style.left = "-9999px";
        document.body.appendChild(ta); ta.select(); document.execCommand("copy"); document.body.removeChild(ta); ok();
      } catch(e) { btn.textContent = "请手动复制清单"; }
    }
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(txt).then(ok, fallback);
    } else { fallback(); }
  });
})();
</script>
""".replace("__CHECKLIST_JSON__", json.dumps(checklist, ensure_ascii=False))

    html_doc = (
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8" />\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        '<title>券商实盘接入 · AlphaScope</title>\n'
        f'<style>{_CSS}{_BROKER_CSS}</style>\n</head>\n'
        '<body style="--sector-color:#0f766e;">\n'
        + "".join(body)
        + "\n<!--AS_SEARCH-->\n"
        + copy_js
        + "\n</body>\n</html>"
    )
    try:
        manifest = _load_json(Path(root) / "docs" / "manifest.json")
        stocks = manifest.get("stocks") or []
        pool = build_pool_search(stocks)
        write_search_data_asset(Path(root) / "docs", pool)
        overlay = render_search_overlay(pool, "")
        html_doc = html_doc.replace("<!--AS_SEARCH-->", overlay, 1)
    except Exception:
        pass
    return html_doc


def _money_short(v: Any) -> str:
    try:
        return f"{float(v) / 10000.0:,.0f} 万"
    except Exception:
        return "—"