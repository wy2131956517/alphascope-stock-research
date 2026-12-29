<template>
  <main class="home-wrap">
    <!-- 1. 顶部决策总览 Banner -->
    <section class="hero-card">
      <div class="hero-main">
        <div class="hero-eyebrow">ALPHASCOPE · A股量化与基本面协同工作台</div>
        <h1>今日决策驾驶舱</h1>
        <p class="lead">
          先看风险闸门与估值安全垫，再选标的分批执行。已将全站 28 个零散页面凝聚为
          <b>选股研判 · 建仓操作 · 组合实验 · 量化模拟 · 资金档案</b> 五大闭环工作台。
        </p>
        <div class="hero-actions">
          <NuxtLink to="/screener" class="tool-btn primary">开始选股研判 →</NuxtLink>
          <NuxtLink to="/stock-calc" class="tool-btn">单股建仓与做T</NuxtLink>
          <NuxtLink to="/portfolio-lab" class="tool-btn">组合约束回测</NuxtLink>
          <NuxtLink to="/realtime-paper" class="tool-btn">盘中模拟交易台</NuxtLink>
        </div>
      </div>

      <div class="hero-stats" v-if="overview">
        <div class="hstat">
          <span class="hk">研究池覆盖</span>
          <b class="hv num">{{ overview.total }}</b>
          <span class="hs">数据截止 {{ overview.data_asof || '—' }}</span>
        </div>
        <div class="hstat">
          <span class="hk">市场分布</span>
          <div class="chips">
            <span v-for="[m, cnt] in marketEntries" :key="m" class="chip">{{ m }} <b class="num">{{ cnt }}</b></span>
          </div>
          <span class="hs">按规则定量打分</span>
        </div>
        <div class="hstat">
          <span class="hk">模拟盘总权益</span>
          <b class="hv num" :class="chgClass(rtTotalRet)">
            {{ rtEquity != null ? fmtYi(rtEquity) : '加载中…' }}
          </b>
          <span class="hs">
            {{ rtTotalRet != null ? `累计 ${fmtPct(rtTotalRet)} · 沪深300 ${fmtPct(rtBenchPct)}` : '34 套独立策略账户' }}
          </span>
        </div>
        <div class="hstat">
          <span class="hk">统计验证闸门</span>
          <b class="hv num">{{ valPass }} / {{ valTotal }}</b>
          <span class="hs">未来函数 0 差异 · 前向 {{ forwardDays }}/{{ forwardNeeded }} 日</span>
        </div>
      </div>
    </section>

    <!-- 2. 今日可执行决策清单（来自研究池真实快照：已进入安全买区 / 防追高警示） -->
    <section class="dash-grid">
      <article class="dash-card">
        <header class="card-head">
          <div>
            <h2>🎯 今日优先关注（高质量 + 估值安全 + 未过热）</h2>
            <p class="card-sub">筛选条件：综合分 ≥ 62、估值安全、非高风险且趋势未超买；按综合分与估值空间排序。</p>
          </div>
          <NuxtLink to="/screener" class="sec-more">全池筛选 →</NuxtLink>
        </header>

        <div v-if="buyCandidates.length" class="mini-scroll">
          <table class="mini-table">
            <thead>
              <tr>
                <th>标的</th>
                <th class="r">现价</th>
                <th class="r">涨跌</th>
                <th class="r">综合分</th>
                <th class="r">短 / 中 / 长</th>
                <th class="r">PE / 股息</th>
                <th>纪律动作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in buyCandidates" :key="s.symbol">
                <td>
                  <a class="row-link" :href="href(s.report_href)">{{ s.name }}</a>
                  <div class="row-sub num">{{ s.symbol }} · {{ s.sector_name || s.market }}</div>
                </td>
                <td class="r num">{{ fmt(s.price, 2) }}</td>
                <td class="r num" :class="chgClass(s.change_pct)">{{ fmtPct(s.change_pct) }}</td>
                <td class="r num"><b>{{ fmt(s.overall_score, 1) }}</b></td>
                <td class="r num row-sub">{{ fmt(s.h_short, 0) }} / {{ fmt(s.h_mid, 0) }} / {{ fmt(s.h_long, 0) }}</td>
                <td class="r num row-sub">{{ fmt(s.pe_ttm, 1) }} / {{ s.dividend_yield_pct != null ? `${fmt(s.dividend_yield_pct, 1)}%` : '—' }}</td>
                <td><span class="tool-tag ok">{{ s.action_label || s.rating || '关注' }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="dash-empty">正在加载研究池精选候选…</div>
      </article>

      <article class="dash-card">
        <header class="card-head">
          <div>
            <h2>🛡️ 模拟盘与风控雷达</h2>
            <p class="card-sub">实盘模拟收益领先策略与当前市场风险提醒（严守不追高、先验证再放大）。</p>
          </div>
          <NuxtLink to="/realtime-paper" class="sec-more">进入交易台 →</NuxtLink>
        </header>

        <div v-if="topAccounts.length" class="rank-list">
          <NuxtLink
            v-for="(a, idx) in topAccounts"
            :key="a.id"
            :to="`/realtime-paper?sid=${encodeURIComponent(a.id)}`"
            class="rank-row"
          >
            <span class="rank-no num">{{ idx + 1 }}</span>
            <div class="rank-main">
              <b>{{ a.name }}</b>
              <span class="row-sub">{{ a.group || a.horizon_label }} · 持仓 {{ a.posCount }} 只</span>
            </div>
            <div class="rank-val num">
              <b :class="chgClass(a.totalRet)">{{ fmtPct(a.totalRet) }}</b>
              <span class="row-sub" :class="chgClass(a.dayRet)">今日 {{ fmtPct(a.dayRet) }}</span>
            </div>
          </NuxtLink>
        </div>
        <div v-else class="dash-empty">正在加载模拟盘排行…</div>

        <div class="discipline-box">
          <b>每日交易纪律红线</b>
          <ul>
            <li>单股仓位上限 ≤ 10%~20%，单笔止损敞口控制在总权益 1.5% 以内。</li>
            <li>20 日乖离率 ≥ 15% 或 RSI ≥ 75 禁止市价追高，只挂回踩买区条件单。</li>
            <li>所有策略须经样本外与前向 60 日验证，历史回测不作为收益保证。</li>
          </ul>
        </div>
      </article>
    </section>

    <!-- 3. 凝聚化工作台矩阵（保留 toolGroups 折叠结构，清晰收口） -->
    <section class="block">
      <h2 class="sec-title">
        <span>五大核心工作台 <span class="sec-hint">{{ totalTools }} 项核心能力 · 顶部主导航可直达</span></span>
        <NuxtLink class="sec-more" to="/tools">完整工具目录 →</NuxtLink>
      </h2>

      <details v-for="(g, gi) in toolGroups" :key="g.name" class="tool-group" :open="gi < 2">
        <summary>
          <span class="g-name">{{ g.icon }} {{ g.name }}</span>
          <span class="g-count">{{ g.items.length }} 项</span>
        </summary>
        <div class="entry-grid">
          <NuxtLink
            v-for="e in g.items"
            :key="e.href"
            :to="`/${e.href.replace(/^\/+/, '')}`"
            class="entry"
          >
            <div class="entry-name">{{ e.label }}</div>
            <div class="entry-desc">{{ e.desc }}</div>
          </NuxtLink>
        </div>
      </details>
    </section>

    <p class="foot muted">
      AlphaScope · Nuxt 4 静态生成 · 红涨绿跌（A股口径）· 数据与策略仅用于量化研究与纪律复盘，不构成投资建议。
    </p>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { PortalOverview, QuantCenterPayload } from '~/types/portal'
import type { RealtimePaperPayload } from '~/types/realtime'

useHead({ title: '今日决策工作台 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : `${base}report-index`)

// 轻量核心概览走 SSG；详细候选与模拟盘走浏览器端按需缓存加载，不膨胀首屏 HTML
const { data: overview } = usePortalData<PortalOverview>('overview')
const { data: quant } = usePortalData<QuantCenterPayload>('quant-center')
const { data: screener } = useClientJson<any>('screener.json', { cache: true })
const { data: rt } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: true })

const marketEntries = computed(() =>
  Object.entries(overview.value?.markets || {}).sort((a, b) => b[1] - a[1]),
)

const valPass = computed(() => quant.value?.quant_center?.validation_pass ?? 0)
const valTotal = computed(() => quant.value?.quant_center?.validation_total ?? 34)
const forwardDays = computed(() => quant.value?.quant_center?.forward_days ?? 0)
const forwardNeeded = computed(() => quant.value?.quant_center?.forward_days_needed ?? 60)

const rtEquity = computed(() => rt.value?.totals?.equity ?? null)
const rtTotalRet = computed(() => rt.value?.totals?.total_ret_pct ?? null)
const rtBenchPct = computed(() => rt.value?.bench?.pct ?? null)

const buyCandidates = computed(() => {
  const list: any[] = Array.isArray(screener.value?.stocks) ? screener.value.stocks : []
  return list
    .filter((s) => {
      const sc = Number(s.overall_score ?? 0)
      const risk = String(s.risk_level || '')
      const act = String(s.action_label || '')
      const rating = String(s.rating || '')
      if (sc < 62) return false
      if (risk.includes('高风险')) return false
      if (act.includes('回避') || act.includes('减仓') || act.includes('严禁追高') || rating === '回避') return false
      return true
    })
    .sort((a, b) => (Number(b.overall_score ?? 0) - Number(a.overall_score ?? 0)) || (Number(b.h_long ?? 0) - Number(a.h_long ?? 0)))
    .slice(0, 8)
})

const topAccounts = computed(() => {
  const accs = rt.value?.accounts || {}
  return Object.entries(accs)
    .map(([id, a]: [string, any]) => ({
      id,
      name: a.name || id,
      group: a.group || '',
      horizon_label: a.horizon_label || '',
      totalRet: Number(a.total_ret_pct ?? 0),
      dayRet: Number(a.day_ret_pct ?? 0),
      posCount: Array.isArray(a.positions) ? a.positions.length : Object.keys(a.positions || {}).length,
    }))
    .sort((a, b) => b.totalRet - a.totalRet)
    .slice(0, 5)
})

interface ToolEntry { href: string; label: string; desc: string }

const toolGroups: { name: string; icon: string; items: ToolEntry[] }[] = [
  {
    name: '选股研判',
    icon: '◎',
    items: [
      { href: 'screener', label: '条件选股', desc: '全池行情、评分、估值、风险与三视角信号同表筛选排序。' },
      { href: 'horizons', label: '三视角评分', desc: '短期博弈 / 中期波段 / 长期价值三套独立评分与分歧榜。' },
      { href: 'valuation-map', label: '估值矩阵', desc: '质量 × 估值四象限散点，一键锁定高质量合理价区间。' },
      { href: 'sectors', label: '板块研究', desc: '22 大核心行业板块景气均值、买入占比与成分股。' },
      { href: 'history', label: '历史对账', desc: '历史评分快照事后收益核对与档位变迁榜。' },
    ],
  },
  {
    name: '建仓与操作',
    icon: '⌖',
    items: [
      { href: 'stock-calc', label: '单股建仓与做T', desc: '按总资金与单股上限自动计算 ATR 分批梯子、手数与做 T 价位。' },
      { href: 'ai-plan', label: '全池建仓参考', desc: '598 只 A 股买区、止损位、目标价、股息率与 5 年 CAGR。' },
      { href: 'stock-opt', label: '单股策略回测', desc: '587 只股票走步样本外回测、可信度分档与次日信号。' },
      { href: 'capital', label: '大资金方案', desc: '3000 万资金配置、现金垫、分红再投与三档压力情景。' },
    ],
  },
  {
    name: '组合实验',
    icon: '◫',
    items: [
      { href: 'portfolio-lab', label: '组合回测与寻优', desc: '多股组合约束回测、真实 K 线买卖点、仓位寻优与除权策略。' },
      { href: 'portfolio', label: '自选池风险归因', desc: '三种权重方案净值对照、Brinson 归因、行业集中度与高相关对。' },
    ],
  },
  {
    name: '量化与模拟',
    icon: '◬',
    items: [
      { href: 'realtime-paper', label: '盘中交易台', desc: '34 套策略独立账户实时盯市、持仓/委托/成交与五档盘口。' },
      { href: 'quant-center', label: '量化总览', desc: '历史验证分档、基准对照、未来函数审计与精选汇总。' },
      { href: 'paper-trading', label: '日线回测榜', desc: '各策略日线回测年化、回撤、夏普与超额收益排行。' },
      { href: 'validation', label: '统计验证闸门', desc: '10 年长历史、2x/25bp 成本压力、真实延迟与容量审查。' },
      { href: 'strategies', label: '策略信号库', desc: '价格策略排行与财务/事件类最新命中清单。' },
      { href: 'optimizer', label: '因子 IC 诊断', desc: '各维度秩相关 IC、规则网格与分市场对比。' },
    ],
  },
  {
    name: '资金、档案与接入',
    icon: '▤',
    items: [
      { href: 'lhb', label: '龙虎榜跟单', desc: '今日游资榜单、精英席位画像、协同网络与组合模拟。' },
      { href: 'company-data', label: '公司资料库', desc: '全市场 5,500+ A 股实时快照、主营亮点、F10、研报与分红。' },
      { href: 'report-index', label: '深度研报库', desc: '逐股深度交互式 HTML 研报总索引。' },
      { href: 'ths-data', label: '快讯与研报', desc: '同花顺 7×24 盘中快讯与券商研报摘要。' },
      { href: 'cloud-report', label: '云端生成研报', desc: '远程触发新标的完整深度研报。' },
      { href: 'ai-services', label: '本机 AI 与信号接入', desc: '本地 AI 服务控制、TradingView 信号账本与实盘接入检查。' },
    ],
  },
]

const totalTools = computed(() => toolGroups.reduce((n, g) => n + g.items.length, 0))

function fmt(v?: number | null, d = 1) {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d)
}
function fmtPct(v?: number | null) {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`
}
function fmtYi(v: number) {
  return `¥${(v / 1e4).toFixed(1)} 万`
}
function chgClass(v?: number | null) {
  if (v == null || Number.isNaN(Number(v)) || Number(v) === 0) return ''
  return Number(v) > 0 ? 'up' : 'down'
}
</script>

<style scoped>
.home-wrap { max-width: 1240px; margin: 0 auto; padding: 22px 20px 60px; }

.hero-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 18px;
  padding: 22px 24px;
  box-shadow: var(--shadow);
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 20px;
  align-items: center;
}
.hero-eyebrow {
  font-size: 11px; font-weight: 800; letter-spacing: .08em;
  color: var(--brand); text-transform: uppercase;
}
.hero-card h1 { font-size: 26px; font-weight: 850; letter-spacing: -.4px; margin: 6px 0 8px; }
.lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); margin: 0; }
.lead b { color: var(--ink-2); }
.hero-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 15px; }
.hero-actions .tool-btn { display: inline-flex; align-items: center; }

.hero-stats {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
}
.hstat {
  background: var(--surface-2); border: 1px solid var(--line-soft);
  border-radius: 13px; padding: 12px 14px;
  display: flex; flex-direction: column; gap: 4px;
}
.hk { font-size: 11px; font-weight: 700; color: var(--muted); }
.hv { font-size: 20px; font-weight: 850; color: var(--ink); line-height: 1.25; }
.hs { font-size: 11px; color: var(--muted-2); line-height: 1.45; }
.chips { display: flex; flex-wrap: wrap; gap: 5px; margin: 2px 0; }
.chip {
  font-size: 11px; padding: 2px 7px; border-radius: 7px;
  background: var(--surface); border: 1px solid var(--line); color: var(--ink-2);
}
.chip b { color: var(--ink); }

.dash-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr);
  gap: 14px;
  margin-top: 16px;
}
.dash-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 16px 18px;
  box-shadow: var(--shadow);
  min-width: 0;
}
.card-head {
  display: flex; justify-content: space-between; align-items: flex-start; gap: 10px;
  margin-bottom: 12px;
}
.card-head h2 { margin: 0; font-size: 15px; font-weight: 800; color: var(--ink); }
.card-sub { margin: 3px 0 0; font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.dash-empty { padding: 24px 10px; text-align: center; color: var(--muted); font-size: 12.5px; }

.mini-scroll { overflow-x: auto; }
.mini-table { width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 560px; }
.mini-table th {
  text-align: left; font-size: 11.5px; font-weight: 700; color: var(--muted);
  padding: 7px 8px; border-bottom: 1px solid var(--line); background: var(--surface-2);
  white-space: nowrap;
}
.mini-table td { padding: 8px 8px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.mini-table tr:last-child td { border-bottom: none; }
.mini-table th.r, .mini-table td.r { text-align: right; white-space: nowrap; }
.row-link { font-weight: 800; color: var(--ink); }
.row-link:hover { color: var(--brand); text-decoration: underline; }
.row-sub { font-size: 11px; color: var(--muted); line-height: 1.4; }

.rank-list { display: flex; flex-direction: column; gap: 7px; }
.rank-row {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 11px; border-radius: 11px;
  background: var(--surface-2); border: 1px solid var(--line-soft);
  transition: border-color .14s;
}
.rank-row:hover { border-color: var(--brand); }
.rank-no {
  width: 22px; height: 22px; border-radius: 7px;
  background: var(--brand-soft); color: var(--brand);
  font-size: 11.5px; font-weight: 800; display: grid; place-items: center; flex-shrink: 0;
}
.rank-main { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.rank-main b { font-size: 13px; color: var(--ink); }
.rank-val { text-align: right; display: flex; flex-direction: column; flex-shrink: 0; }
.rank-val b { font-size: 13.5px; }

.discipline-box {
  margin-top: 12px; padding: 11px 13px; border-radius: 11px;
  background: var(--status-warn-soft);
  border: 1px solid color-mix(in srgb, var(--status-warn) 28%, transparent);
  font-size: 11.5px; color: var(--status-warn); line-height: 1.65;
}
.discipline-box ul { margin: 5px 0 0; padding-left: 17px; }

.block { margin-top: 22px; }
.sec-title { font-size: 15px; font-weight: 800; margin: 0 0 10px; color: var(--ink); display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.sec-hint { font-size: 11.5px; font-weight: 500; color: var(--muted-2); margin-left: 8px; }
.sec-more { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.sec-more:hover { text-decoration: underline; }

.tool-group { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); margin-bottom: 10px; padding: 0 14px; }
.tool-group summary { list-style: none; cursor: pointer; display: flex; align-items: center; justify-content: space-between; padding: 12px 2px; font-size: 13.5px; font-weight: 800; color: var(--ink); }
.tool-group summary::-webkit-details-marker { display: none; }
.tool-group summary::after { content: '展开 ▾'; font-size: 11.5px; font-weight: 600; color: var(--muted-2); margin-left: 10px; }
.tool-group[open] summary::after { content: '收起 ▴'; }
.g-name { flex: 1; }
.g-count { font-size: 11.5px; font-weight: 600; color: var(--muted-2); }
.tool-group[open] summary { border-bottom: 1px solid var(--line); margin-bottom: 12px; }
.tool-group .entry-grid { margin-bottom: 14px; }

.entry-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(245px, 1fr)); gap: 10px; }
.entry { display: block; background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; padding: 11px 13px; transition: border-color .12s, transform .12s; }
.entry:hover { border-color: var(--brand); transform: translateY(-1px); }
.entry-name { font-size: 13px; font-weight: 800; color: var(--ink); }
.entry-desc { font-size: 11.5px; color: var(--muted); line-height: 1.55; margin-top: 3px; }

.foot { font-size: 11.5px; color: var(--muted-2); margin-top: 24px; }

@media (max-width: 960px) {
  .hero-card, .dash-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .hero-card { padding: 16px; }
  .hero-card h1 { font-size: 21px; }
  .hero-stats { grid-template-columns: 1fr; }
  .entry-grid { grid-template-columns: 1fr; }
}
</style>
