<template>
  <main class="home-wrap">
    <section class="hero">
      <h1>AlphaScope 工作台</h1>
      <p class="lead muted">
        基于研报快照的多视角评分、条件选股与策略跟踪；数据由后端契约导出为静态 JSON，随构建一起进入页面。
      </p>
    </section>

    <section v-if="overview" class="kpis">
      <div class="kpi">
        <div class="k-label">研报快照标的</div>
        <div class="k-value num">{{ overview.total }}</div>
        <div class="k-sub">数据截止 {{ overview.data_asof || '—' }}</div>
      </div>
      <div class="kpi">
        <div class="k-label">概览生成时间</div>
        <div class="k-value k-value-sm">{{ overview.generated_at || '—' }}</div>
        <div class="k-sub">schema v{{ overview.schema_version }}</div>
      </div>
      <div class="kpi kpi-wide">
        <div class="k-label">市场分布</div>
        <div class="chips">
          <span v-for="[market, count] in marketEntries" :key="market" class="chip">
            {{ market }} <b class="num">{{ count }}</b>
          </span>
          <span v-if="!marketEntries.length" class="muted">—</span>
        </div>
      </div>
    </section>
    <p v-else class="muted empty">概览静态数据尚未导出，迁移完成后这里展示全池统计。</p>

    <section class="block">
      <h2 class="sec-title">
        <span>工具入口 <span class="sec-hint">{{ totalTools }} 项 · 点击分组展开/收起</span></span>
        <a class="sec-more" :href="href('tools')">全部工具 →</a>
      </h2>
      <details v-for="(g, gi) in toolGroups" :key="g.name" class="tool-group" :open="gi < 2">
        <summary>
          <span class="g-name">{{ g.icon }} {{ g.name }}</span>
          <span class="g-count">{{ g.items.length }} 项</span>
        </summary>
        <div class="entry-grid">
          <a
            v-for="e in g.items"
            :key="e.href"
            :href="href(e.href)"
            class="entry"
          >
            <div class="entry-name">{{ e.label }}</div>
            <div class="entry-desc">{{ e.desc }}</div>
          </a>
        </div>
      </details>
    </section>

    <p class="foot muted">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源，静态产物回退 public/data 导出 JSON。</p>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { PortalOverview } from '~/types/portal'

useHead({ title: '工作台 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p: string) => `${base}${p.replace(/^\/+/, '')}`

// 首页核心只依赖 overview.json；其余页面各自接入对应契约。
const { data: overview } = usePortalData<PortalOverview>('overview')

const marketEntries = computed(() =>
  Object.entries(overview.value?.markets || {}).sort((a, b) => b[1] - a[1]),
)

interface ToolEntry { href: string; label: string; desc: string }

// 按使用场景分组：首页默认只展开前两组，其余折叠，避免入口过长。
const toolGroups: { name: string; icon: string; items: ToolEntry[] }[] = [
  {
    name: '选股与研判',
    icon: '🔎',
    items: [
      { href: 'horizons', label: '三视角评分', desc: '短期博弈 / 中期波段 / 长期价值三套独立评分，含多评分分歧榜与全池总表。' },
      { href: 'screener', label: '条件选股', desc: '644 只标的行情、评分、估值、风险与三视角信号同表，支持搜索、筛选与排序。' },
      { href: 'valuation-map', label: '估值地图', desc: '质量 × 估值散点矩阵，按板块与象限筛选 644 只标的。' },
      { href: 'report-index', label: '研报库', desc: '644 份逐股深度研报索引，支持按代码/名称/行业搜索与市场、板块、评级筛选。' },
      { href: 'sectors', label: '板块研究', desc: '22 个板块的均分、买入数与完整成分股列表。' },
      { href: 'history', label: '历史复盘', desc: '评分快照时间线、按档位事后对账与评分变迁。' },
    ],
  },
  {
    name: '个股与建仓',
    icon: '🎯',
    items: [
      { href: 'ai-plan', label: 'AI 建仓测算', desc: '598 只 A 股建仓计划：买入区、止损、目标价、股息率与回撤统计。' },
      { href: 'stock-calc', label: '建仓做T测算', desc: '输入总资金与单股上限，估算分批手数、金额与做 T 单次收益。' },
      { href: 'stock-opt', label: '单股策略回测', desc: '587 只股票的最优策略、样本外收益、回撤与可信度说明。' },
      { href: 'capital', label: '3000万方案', desc: '资金计划总览、个股分批建仓与做 T 价位、三档情景测算。' },
    ],
  },
  {
    name: '量化与模拟',
    icon: '📈',
    items: [
      { href: 'quant-center', label: '量化中心', desc: '历史验证分档、基准对照、策略榜单与单股策略优选。' },
      { href: 'paper-trading', label: '纸面交易', desc: '各策略历史回测与实盘权益、挂单跟踪及基准对照。' },
      { href: 'realtime-paper', label: '盘中模拟实盘', desc: '34 套策略账户的实时模拟表现、合并持仓与委托成交。' },
      { href: 'strategies', label: '策略榜单', desc: '区间收益、超额收益与胜率排名，以及各信号策略最新条目。' },
      { href: 'validation', label: '历史验证', desc: '验证门禁进度、资金阶段、未来函数审计与基准对照。' },
      { href: 'optimizer', label: '因子有效性验证', desc: '因子 IC、规则网格回测、分市场对比与局限说明。' },
      { href: 'portfolio', label: '组合风险', desc: '三种权重方案净值、相对基准归因、板块集中度与高相关对。' },
      { href: 'lhb', label: '龙虎榜跟单', desc: '今日榜单与买卖席位、elite 席位组合模拟与席位表现。' },
    ],
  },
  {
    name: '资料与数据',
    icon: '🏢',
    items: [
      { href: 'company-data', label: '公司资料库', desc: '全市场公司档案：行情快照、主营简介、研报与分红。' },
      { href: 'ths-data', label: '同花顺数据', desc: '研报摘要、盘中快讯与问财条件选股快照。' },
    ],
  },
  {
    name: '云端与接入',
    icon: '☁️',
    items: [
      { href: 'cloud-report', label: '云端完整研报', desc: '输入股票代码，通过 GitHub Actions 生成完整研报。' },
      { href: 'broker', label: '券商接入准备', desc: '实盘前四道关、接口路径对比与上线检查清单。' },
      { href: 'tradingview', label: 'TradingView 信号', desc: 'Webhook 警报账本、去重记录、CSV 导出与前向评估。' },
    ],
  },
]

const totalTools = computed(() => toolGroups.reduce((n, g) => n + g.items.length, 0))
</script>

<style scoped>
.home-wrap { max-width: 1080px; margin: 0 auto; padding: 26px 22px 60px; }
.hero h1 { font-size: 26px; font-weight: 800; letter-spacing: -.4px; margin: 6px 0 8px; }
.lead { font-size: 13.5px; line-height: 1.75; max-width: 900px; }

.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 20px 0 6px; }
.kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.kpi-wide { grid-column: span 2; }
.k-label { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.k-value { font-size: 22px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.k-value-sm { font-size: 15px; line-height: 1.5; }
.k-sub { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.chip { font-size: 11.5px; padding: 3px 9px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--line); color: var(--ink-2); white-space: nowrap; }
.chip b { color: var(--ink); }

.empty { margin: 20px 0; }

.block { margin-top: 26px; }
.sec-title { font-size: 15px; font-weight: 800; margin: 0 0 10px; color: var(--ink); display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.sec-hint { font-size: 11.5px; font-weight: 500; color: var(--muted-2); margin-left: 8px; }
.sec-more { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }

.tool-group { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); margin-bottom: 10px; padding: 0 14px; }
.tool-group summary { list-style: none; cursor: pointer; display: flex; align-items: center; justify-content: space-between; padding: 12px 2px; font-size: 13.5px; font-weight: 800; color: var(--ink); }
.tool-group summary::-webkit-details-marker { display: none; }
.tool-group summary::after { content: '展开 ▾'; font-size: 11.5px; font-weight: 600; color: var(--muted-2); margin-left: 10px; }
.tool-group[open] summary::after { content: '收起 ▴'; }
.g-name { flex: 1; }
.g-count { font-size: 11.5px; font-weight: 600; color: var(--muted-2); }
.tool-group[open] summary { border-bottom: 1px solid var(--line); margin-bottom: 12px; }
.tool-group .entry-grid { margin-bottom: 14px; }

.entry-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 10px; }
.entry { display: block; background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; padding: 11px 13px; transition: border-color .12s, transform .12s; }
.entry:hover { border-color: var(--brand); transform: translateY(-1px); }
.entry-name { font-size: 13px; font-weight: 800; color: var(--ink); }
.entry-desc { font-size: 11.5px; color: var(--muted); line-height: 1.55; margin-top: 3px; }

.foot { font-size: 11.5px; color: var(--muted-2); margin-top: 26px; }

@media (max-width: 720px) {
  .hero h1 { font-size: 21px; }
  .kpi-wide { grid-column: span 1; }
  .entry-grid { grid-template-columns: 1fr; }
}
</style>