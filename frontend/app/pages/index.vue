<template>
  <main class="home-wrap">
    <!-- 1. 大盘天气与情绪条 -->
    <section v-if="breadth" class="market-bar">
      <div class="mb-item mb-regime">
        <span class="mb-k">大盘温度</span>
        <b class="tool-tag" :class="regimeTagClass">{{ breadth.regime_label || '震荡' }}</b>
      </div>
      <div class="mb-item">
        <span class="mb-k">涨跌家数</span>
        <b class="num">
          <span class="up">{{ breadth.up_cnt ?? '—' }} 涨</span>
          <span class="mb-sep">/</span>
          <span class="down">{{ breadth.down_cnt ?? '—' }} 跌</span>
          <span v-if="breadth.up_ratio_pct != null" class="row-sub">（{{ fmt(breadth.up_ratio_pct, 1) }}%）</span>
        </b>
      </div>
      <div class="mb-item">
        <span class="mb-k">两市成交</span>
        <b class="num">{{ breadth.total_turnover_yi != null ? `${Math.round(breadth.total_turnover_yi).toLocaleString()} 亿` : '—' }}</b>
      </div>
      <div class="mb-item">
        <span class="mb-k">上证 / 沪深300</span>
        <b class="num">
          <span :class="chgClass(breadth.sh_chg_pct)">{{ fmtPct(breadth.sh_chg_pct) }}</span>
          <span class="mb-sep">/</span>
          <span :class="chgClass(breadth.csi300_chg_pct)">{{ fmtPct(breadth.csi300_chg_pct) }}</span>
        </b>
      </div>
      <div v-if="limitUp" class="mb-item">
        <span class="mb-k">涨停 / 炸板率</span>
        <b class="num">{{ limitUp.count ?? '—' }} 家 <span class="row-sub">/ {{ limitUp.broken_rate_pct != null ? `${fmt(limitUp.broken_rate_pct, 1)}%` : '—' }}</span></b>
      </div>
      <div class="mb-asof row-sub">快照 {{ overview?.data_asof || '—' }}</div>
    </section>

    <!-- 2. 顶部决策总览 -->
    <section class="hero-card">
      <div class="hero-main">
        <div class="hero-eyebrow">ALPHASCOPE · 个人投研决策台</div>
        <h1>今日决策驾驶舱</h1>
        <p class="lead">
          先看大盘温度与估值安全垫，再挑进入买区的优质标的，最后按个人资金分批建仓、严守止损。
        </p>
        <div class="hero-actions">
          <NuxtLink to="/screener" class="tool-btn primary">打开统一选股器 →</NuxtLink>
          <NuxtLink to="/stock-calc" class="tool-btn">单股建仓与做T</NuxtLink>
          <NuxtLink to="/strategies" class="tool-btn">策略信号池</NuxtLink>
          <NuxtLink to="/portfolio-lab" class="tool-btn">组合回测与寻优</NuxtLink>
        </div>
      </div>

      <div class="hero-stats">
        <div class="hstat">
          <span class="hk">大盘广度与情绪</span>
          <b class="hv num">{{ breadth?.up_ratio_pct != null ? `${fmt(breadth.up_ratio_pct, 1)}%` : '—' }}</b>
          <span class="hs">{{ breadth?.regime_label || '研究池共 ' + (overview?.total ?? '—') + ' 只' }} · 成交 {{ breadth?.total_turnover_yi != null ? `${Math.round(breadth.total_turnover_yi).toLocaleString()}亿` : '—' }}</span>
        </div>

        <NuxtLink to="/screener?preset=buyzone" class="hstat hstat-link">
          <span class="hk">接近理想买区标的 →</span>
          <b class="hv num up">{{ buyZoneCount }}</b>
          <span class="hs">现价 ≤ 买区上沿 +3% 且综合分 ≥ 60</span>
        </NuxtLink>

        <NuxtLink to="/screener?preset=value" class="hstat hstat-link">
          <span class="hk">低估高息防御标的 →</span>
          <b class="hv num">{{ valueDefCount }}</b>
          <span class="hs">0 &lt; PE ≤ 15 且股息率 ≥ 3%</span>
        </NuxtLink>

        <NuxtLink
          :to="leaderAccount ? `/realtime-paper?sid=${encodeURIComponent(leaderAccount.id)}` : '/realtime-paper'"
          class="hstat hstat-link"
        >
          <span class="hk">模拟盘领跑策略（单账户） →</span>
          <b class="hv num" :class="chgClass(leaderAccount?.totalRet)">
            {{ leaderAccount ? fmtPct(leaderAccount.totalRet) : '—' }}
          </b>
          <span class="hs">
            {{ leaderAccount ? `${leaderAccount.name}（各策略独立核算不合并）` : '加载中… · 各策略独立核算' }}
          </span>
        </NuxtLink>
      </div>
    </section>

    <!-- 3. 今日优先关注 & 模拟盘单策略雷达 -->
    <section class="dash-grid">
      <article class="dash-card">
        <header class="card-head">
          <div>
            <h2>🎯 今日优先关注（高分 + 非高风险 + 未过热）</h2>
            <p class="card-sub">综合分 ≥ 62、未触发高风险与追高警示；直接核对理想买区与止损位，一键跳入建仓算手数。</p>
          </div>
          <NuxtLink to="/screener" class="sec-more">全池筛选 →</NuxtLink>
        </header>

        <div v-if="buyCandidates.length" class="mini-scroll">
          <table class="mini-table">
            <thead>
              <tr>
                <th>标的</th>
                <th class="r">现价 / 涨跌</th>
                <th class="r">综合分</th>
                <th class="r">短 / 中 / 长</th>
                <th class="r">理想买区 / 止损</th>
                <th>动作</th>
                <th class="r">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in buyCandidates" :key="s.symbol">
                <td>
                  <a class="row-link" :href="href(s.report_href)">{{ s.name }}</a>
                  <div class="row-sub num">{{ s.symbol }} · {{ s.sector_name || s.market }}</div>
                </td>
                <td class="r num">
                  <div><b>{{ fmt(s.price, 2) }}</b></div>
                  <div class="row-sub" :class="chgClass(s.change_pct)">{{ fmtPct(s.change_pct) }}</div>
                </td>
                <td class="r num">
                  <b>{{ fmt(s.overall_score, 1) }}</b>
                  <div class="row-sub">PE {{ fmt(s.pe_ttm, 1) }} · 息 {{ s.dividend_yield_pct != null ? `${fmt(s.dividend_yield_pct, 1)}%` : '—' }}</div>
                </td>
                <td class="r num row-sub">
                  {{ fmtHz(s.h_short) }} / {{ fmtHz(s.h_mid) }} / {{ fmtHz(s.h_long) }}
                </td>
                <td class="r num">
                  <div v-if="s.calc?.zone_low != null && s.calc?.zone_high != null">
                    {{ fmt(s.calc.zone_low, s.calc.price_nd || 2) }}~{{ fmt(s.calc.zone_high, s.calc.price_nd || 2) }}
                  </div>
                  <div v-else class="row-sub">—</div>
                  <div v-if="s.calc?.stop_loss != null" class="row-sub down">止损 {{ fmt(s.calc.stop_loss, s.calc.price_nd || 2) }}</div>
                </td>
                <td><span class="tool-tag ok">{{ s.action_label || s.rating || '关注' }}</span></td>
                <td class="r">
                  <NuxtLink :to="`/stock-calc?symbol=${encodeURIComponent(s.symbol)}`" class="calc-link">算仓位 →</NuxtLink>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="dash-empty">正在加载研究池精选候选…</div>
      </article>

      <article class="dash-card">
        <header class="card-head">
          <div>
            <h2>🛡️ 独立策略模拟排行</h2>
            <p class="card-sub">按单策略账户累计收益率排序；各策略资金独立核算、不合并总收益。</p>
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
          <b>交易纪律红线</b>
          <ul>
            <li>单股仓位上限 ≤ 10%~20%，单笔止损敞口控制在总权益 1.5% 以内。</li>
            <li>20 日乖离率 ≥ 15% 或 RSI ≥ 75 不追高，只在回踩理想买区时分批挂单。</li>
            <li>历史评分与回测仅供筛选与排雷参考，实盘前须结合财报与市场环境复核。</li>
          </ul>
        </div>
      </article>
    </section>

    <!-- 4. 3 步简洁决策流 -->
    <section class="block">
      <h2 class="sec-title">
        <span>3 步完成一次理性决策</span>
        <NuxtLink class="sec-more" to="/tools">高级工具目录 →</NuxtLink>
      </h2>

      <div class="flow-grid">
        <NuxtLink to="/screener" class="flow-card">
          <div class="flow-step">STEP 01</div>
          <div class="flow-name">条件选股挑标的 →</div>
          <div class="flow-desc">按 PE、股息率、ROE、综合分与买区偏离一键筛选，在「核心选股 / 建仓点位 / 研报快查」三视图间自由切换。</div>
        </NuxtLink>
        <NuxtLink to="/stock-calc" class="flow-card">
          <div class="flow-step">STEP 02</div>
          <div class="flow-name">单股建仓算手数 / 做T →</div>
          <div class="flow-desc">输入你的实际资金与仓位上限（自动记忆），直接给出 4 批建仓触发价、整手股数与日内 ATR 做 T 价位。</div>
        </NuxtLink>
        <NuxtLink to="/portfolio-lab" class="flow-card">
          <div class="flow-step">STEP 03</div>
          <div class="flow-name">组合回测与模拟盯盘 →</div>
          <div class="flow-desc">用多股组合实验验证回撤与仓位上限，在模拟交易台与策略信号池持续跟踪真实表现。</div>
        </NuxtLink>
      </div>
    </section>

    <p class="foot muted">
      AlphaScope · 红涨绿跌（A股口径）· 数据截止 {{ overview?.data_asof || '—' }} · 仅供量化研究与纪律复盘，不构成投资建议。
    </p>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { PortalOverview } from '~/types/portal'
import type { RealtimePaperPayload } from '~/types/realtime'

useHead({ title: '今日决策驾驶舱 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : `${base}screener`)

const { data: overview } = usePortalData<PortalOverview>('overview')
const { data: screener } = useClientJson<any>('screener.json', { cache: true })
const { data: calcData } = useClientJson<any>('stock-calc.json', { cache: true })
const { data: rt } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: true })

// 客户端容错拉取 manifest.json 以展示大盘广度与情绪温度，不阻塞首屏渲染
const manifestMeta = ref<any>(null)
onMounted(async () => {
  try {
    const res = await fetch(`${base}manifest.json`, { cache: 'no-cache' })
    if (res.ok) manifestMeta.value = await res.json()
  } catch {
    // 忽略网络异常，首页核心区仍正常显示
  }
})

const breadth = computed(() => manifestMeta.value?.market_snapshot?.breadth || null)
const limitUp = computed(() => manifestMeta.value?.sentiment?.limit_up || null)

const regimeTagClass = computed(() => {
  const lbl = String(breadth.value?.regime_label || '')
  if (lbl.includes('热') || lbl.includes('强') || lbl.includes('牛')) return 'ok'
  if (lbl.includes('冷') || lbl.includes('弱') || lbl.includes('冰')) return 'bad'
  return 'warn'
})

const calcMap = computed(() => {
  const m = new Map<string, any>()
  for (const p of calcData.value?.plans || []) {
    if (p?.symbol) m.set(String(p.symbol), p)
  }
  return m
})

const allStocks = computed<any[]>(() => (Array.isArray(screener.value?.stocks) ? screener.value.stocks : []))

const buyZoneCount = computed(() =>
  allStocks.value.filter((s) => {
    const c = calcMap.value.get(String(s.symbol))
    const px = Number(s.price ?? 0)
    const zh = Number(c?.zone_high ?? 0)
    return px > 0 && zh > 0 && px <= zh * 1.03 && Number(s.overall_score ?? 0) >= 60
  }).length,
)

const valueDefCount = computed(() =>
  allStocks.value.filter((s) => {
    const pe = Number(s.pe_ttm ?? 0)
    const dy = Number(s.dividend_yield_pct ?? 0)
    return pe > 0 && pe <= 15 && dy >= 3
  }).length,
)

function hzScore(v: any): number | null {
  if (v == null) return null
  if (typeof v === 'object') {
    const n = Number(v.score)
    return Number.isFinite(n) ? n : null
  }
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

const buyCandidates = computed(() =>
  allStocks.value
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
    .sort((a, b) => (Number(b.overall_score ?? 0) - Number(a.overall_score ?? 0)) || ((hzScore(b.h_long) ?? 0) - (hzScore(a.h_long) ?? 0)))
    .slice(0, 8)
    .map((s) => ({ ...s, calc: calcMap.value.get(String(s.symbol)) || null })),
)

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

const leaderAccount = computed(() => topAccounts.value[0] || null)

function fmt(v?: number | null, d = 1) {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d)
}
function fmtHz(v: any) {
  const n = hzScore(v)
  return n == null ? '—' : String(Math.round(n))
}
function fmtPct(v?: number | null) {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`
}
function chgClass(v?: number | null) {
  if (v == null || Number.isNaN(Number(v)) || Number(v) === 0) return ''
  return Number(v) > 0 ? 'up' : 'down'
}
</script>

<style scoped>
.home-wrap { max-width: 1240px; margin: 0 auto; padding: 18px 20px 56px; }

.market-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 20px;
  padding: 10px 16px;
  margin-bottom: 14px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: var(--shadow);
  font-size: 12.5px;
}
.mb-item { display: inline-flex; align-items: center; gap: 7px; }
.mb-k { font-size: 11px; color: var(--muted); font-weight: 700; }
.mb-sep { color: var(--muted-2); margin: 0 3px; font-weight: 400; }
.mb-asof { margin-left: auto; }

.hero-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 18px;
  padding: 20px 24px;
  box-shadow: var(--shadow);
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 20px;
  align-items: center;
}
.hero-eyebrow {
  font-size: 11px; font-weight: 800; letter-spacing: .08em;
  color: var(--brand); text-transform: uppercase;
}
.hero-card h1 { font-size: 26px; font-weight: 850; letter-spacing: -.4px; margin: 6px 0 8px; }
.lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); margin: 0; }
.hero-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 15px; }
.hero-actions .tool-btn { display: inline-flex; align-items: center; }

.hero-stats {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
}
.hstat {
  background: var(--surface-2); border: 1px solid var(--line-soft);
  border-radius: 13px; padding: 12px 14px;
  display: flex; flex-direction: column; gap: 4px;
  text-decoration: none;
}
.hstat-link { transition: border-color .14s, transform .14s; }
.hstat-link:hover { border-color: var(--brand); transform: translateY(-1px); }
.hk { font-size: 11px; font-weight: 700; color: var(--muted); }
.hv { font-size: 21px; font-weight: 850; color: var(--ink); line-height: 1.25; }
.hs { font-size: 11px; color: var(--muted-2); line-height: 1.45; }

.dash-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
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
.mini-table { width: 100%; border-collapse: collapse; font-size: 12.5px; min-width: 620px; }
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
.row-sub { font-size: 11px; color: var(--muted); line-height: 1.4; font-weight: 500; }
.calc-link { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.calc-link:hover { text-decoration: underline; }

.rank-list { display: flex; flex-direction: column; gap: 7px; }
.rank-row {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 11px; border-radius: 11px;
  background: var(--surface-2); border: 1px solid var(--line-soft);
  transition: border-color .14s;
  text-decoration: none;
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

.block { margin-top: 20px; }
.sec-title { font-size: 15px; font-weight: 800; margin: 0 0 10px; color: var(--ink); display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.sec-more { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.sec-more:hover { text-decoration: underline; }

.flow-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.flow-card {
  display: block;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 15px 16px;
  box-shadow: var(--shadow);
  text-decoration: none;
  transition: border-color .14s, transform .14s;
}
.flow-card:hover { border-color: var(--brand); transform: translateY(-1px); }
.flow-step { font-size: 10.5px; font-weight: 800; letter-spacing: .08em; color: var(--brand); }
.flow-name { font-size: 14px; font-weight: 800; color: var(--ink); margin-top: 5px; }
.flow-desc { font-size: 12px; color: var(--muted); line-height: 1.6; margin-top: 5px; }

.foot { font-size: 11.5px; color: var(--muted-2); margin-top: 22px; }

@media (max-width: 960px) {
  .hero-card, .dash-grid, .flow-grid { grid-template-columns: 1fr; }
  .mb-asof { margin-left: 0; }
}
@media (max-width: 720px) {
  .hero-card { padding: 16px; }
  .hero-card h1 { font-size: 21px; }
  .hero-stats { grid-template-columns: 1fr; }
}
</style>
