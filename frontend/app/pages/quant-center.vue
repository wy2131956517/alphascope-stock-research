<template>
  <main class="qc-wrap">
    <template v-if="payload">
      <section class="qc-hero-card">
        <div class="qc-hero-copy">
          <h1>量化中心</h1>
          <p class="qc-lead">
            {{ accountCount || '多套' }} 套策略账户各自独立核算、不合并总收益；先按近一年回测夏普比率与最大回撤判断算法是否合理，再用模拟盘逐套验证。
            <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 汇总生成于 {{ payload.generated_at || '—' }}</span>
          </p>
        </div>
        <div class="qc-hero-actions">
          <NuxtLink class="qc-cta primary" to="/realtime-paper">进入策略排行 →</NuxtLink>
          <NuxtLink class="qc-cta" to="/portfolio-lab">组合约束回测 · 寻优</NuxtLink>
          <NuxtLink class="qc-cta" to="/realtime-paper?tab=terminal">单策略交易台</NuxtLink>
          <NuxtLink class="qc-cta" to="/evolution">进化经验卡</NuxtLink>
        </div>
      </section>

      <!-- 顶部 KPI：策略维度，不展示跨策略合计收益 -->
      <div class="qc-kpis">
        <div class="qc-kpi">
          <div class="k">策略账户</div>
          <div class="v num">{{ accountCount || '—' }} 套</div>
          <div class="n">有历史回测 {{ backtestCount }} 套 · 仅前向 {{ Math.max(0, accountCount - backtestCount) }} 套 · 交易日 {{ sessionDate || '—' }}</div>
        </div>
        <div class="qc-kpi">
          <div class="k">算法参考 · 回测夏普第一</div>
          <template v-if="topAlgo">
            <div class="v v-sm">{{ topAlgo.name }}</div>
            <div class="n">
              夏普 <b class="num">{{ fmtNum(topAlgo.sharpe) }}</b> ·
              年化 <b class="num" :class="clsOf(topAlgo.annRet)">{{ fmtPct(topAlgo.annRet) }}</b> ·
              最大回撤 <b class="num" :class="clsOf(topAlgo.maxDd)">{{ fmtPct(topAlgo.maxDd) }}</b>
            </div>
          </template>
          <template v-else>
            <div class="v v-sm">—</div>
            <div class="n">暂无历史回测数据</div>
          </template>
        </div>
        <div class="qc-kpi">
          <div class="k">快照今日领跑 <span class="qc-pill">仅当日参考</span></div>
          <template v-if="topDay">
            <div class="v v-sm">
              <span class="qc-kpi-dot" :style="{ background: topDay.color }" />{{ topDay.name }}
              <small class="num" :class="clsOf(topDay.dayPct)">{{ fmtPct(topDay.dayPct) }}</small>
            </div>
            <div class="n">今日盈亏 <b class="num" :class="clsOf(topDay.dayPnl)">{{ fmtSignedMoney(topDay.dayPnl) }}</b> · 仅反映当日，不代表算法优劣</div>
          </template>
          <template v-else>
            <div class="v v-sm">—</div>
            <div class="n">暂无策略账户</div>
          </template>
        </div>
        <div class="qc-kpi">
          <div class="k">验证与实盘闸门</div>
          <div class="v num">{{ qc.validation_pass ?? '—' }}/{{ qc.validation_total ?? '—' }}</div>
          <div class="n">{{ validation?.current_stage_name || '—' }} · 前向交易日 {{ qc.forward_days ?? '—' }}/{{ qc.forward_days_needed ?? '—' }}</div>
        </div>
      </div>

      <!-- 实时交易台摘要：按策略独立展示，不做分组或跨策略合计 -->
      <section class="qc-card">
        <div class="qc-card-head">
          <h4>策略排行摘要 <span class="tool-sub">每套策略独立核算、不合并收益；按回测夏普排序 · 实时盘口与分时净值请进交易台查看</span></h4>
          <NuxtLink class="qc-link" to="/realtime-paper">查看完整排行与实时行情 →</NuxtLink>
        </div>
        <div class="qc-live-grid">
          <div>
            <div class="qc-sub-title">算法参考榜（近一年回测 · 夏普前 {{ strategyRankRows.length }} 套）</div>
            <div class="qc-scroll">
              <table class="qc-t qc-rank-table">
                <thead>
                  <tr>
                    <th>#</th><th>策略</th>
                    <th style="text-align:right">夏普</th><th style="text-align:right">年化</th>
                    <th style="text-align:right">最大回撤</th><th style="text-align:right">胜率</th>
                    <th style="text-align:right">今日（快照）</th><th style="text-align:right">模拟累计（快照）</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(r, idx) in strategyRankRows" :key="r.id" class="qc-click" @click="goAccount(r.id)">
                    <td class="num">{{ idx + 1 }}</td>
                    <td>
                      <div class="qc-nm"><span class="qc-dot" :style="{ background: r.color }" />{{ r.name }}</div>
                      <div class="qc-sub">{{ r.group }}</div>
                    </td>
                    <td class="r num"><b>{{ fmtNum(r.sharpe) }}</b></td>
                    <td class="r num" :class="clsOf(r.annRet)">{{ fmtPct(r.annRet) }}</td>
                    <td class="r num" :class="clsOf(r.maxDd)">{{ fmtPct(r.maxDd) }}</td>
                    <td class="r num">{{ fmtPct(r.winRate, 1, false) }}</td>
                    <td class="r num" :class="clsOf(r.dayPct)">{{ fmtPct(r.dayPct) }}</td>
                    <td class="r num" :class="clsOf(r.totalPct)">{{ fmtPct(r.totalPct) }}</td>
                  </tr>
                  <tr v-if="!strategyRankRows.length"><td colspan="8" class="qc-empty">暂无带历史回测的策略</td></tr>
                </tbody>
              </table>
            </div>
            <p class="qc-note">无历史回测的 {{ Math.max(0, accountCount - backtestCount) }} 套策略仅展示前向模拟与当日表现，不参与回测夏普排行。</p>
          </div>
          <div>
            <div class="qc-sub-title">今日表现（仅当日验证，不代表算法优劣）</div>
            <div class="qc-account-mini">
              <button v-for="a in topDayAccounts" :key="a.id" type="button" class="qc-account-row" @click="goAccount(a.id)">
                <span class="qc-dot" :style="{ background: a.color }" />
                <span class="qc-account-name">{{ a.name }}<small>{{ a.group || '—' }}</small></span>
                <span class="qc-account-nums">
                  <b class="num" :class="clsOf(a.dayPct)">{{ fmtPct(a.dayPct) }}</b>
                  <small class="num" :class="clsOf(a.dayPnl)">{{ fmtSignedMoney(a.dayPnl, 0) }}</small>
                </span>
              </button>
              <div v-if="!topDayAccounts.length" class="qc-empty">暂无账户净值</div>
            </div>
            <template v-if="bottomDayAccounts.length">
              <div class="qc-sub-title" style="margin-top:8px">今日落后</div>
              <div class="qc-account-mini">
                <button v-for="a in bottomDayAccounts" :key="a.id" type="button" class="qc-account-row" @click="goAccount(a.id)">
                  <span class="qc-dot" :style="{ background: a.color }" />
                  <span class="qc-account-name">{{ a.name }}<small>{{ a.group || '—' }}</small></span>
                  <span class="qc-account-nums">
                    <b class="num" :class="clsOf(a.dayPct)">{{ fmtPct(a.dayPct) }}</b>
                    <small class="num" :class="clsOf(a.dayPnl)">{{ fmtSignedMoney(a.dayPnl, 0) }}</small>
                  </span>
                </button>
              </div>
            </template>
            <div class="qc-quick-links">
              <NuxtLink to="/realtime-paper?tab=holdings">持仓与盘口</NuxtLink>
              <NuxtLink to="/realtime-paper?tab=orders">今日委托</NuxtLink>
              <NuxtLink to="/realtime-paper?tab=trades">成交明细</NuxtLink>
            </div>
          </div>
        </div>
      </section>

      <!-- 验证分档 + 未来函数审计 + 基准 -->
      <div class="qc-two-col">
        <section class="qc-card">
          <h4>历史验证分档</h4>
          <table class="qc-mini">
            <thead><tr><th>分档</th><th style="text-align:right">数量</th></tr></thead>
            <tbody>
              <tr v-for="row in summaryRows" :key="row.label">
                <td>{{ row.label }}</td><td class="r num">{{ row.value ?? '—' }}</td>
              </tr>
            </tbody>
          </table>
        </section>
        <section class="qc-card">
          <h4>未来函数审计</h4>
          <table class="qc-mini">
            <thead><tr><th>检查项</th><th style="text-align:right">结果</th></tr></thead>
            <tbody>
              <tr><td>检查项</td><td class="r num">{{ futureLeak?.total_checks ?? '—' }}</td></tr>
              <tr><td>未通过</td><td class="r num">{{ futureLeak?.failed_checks ?? '—' }}</td></tr>
              <tr><td>结论</td><td class="r">{{ futureLeak?.ok ? '通过' : '未通过' }}</td></tr>
            </tbody>
          </table>
          <div v-if="benchmark" class="qc-bm-inline">
            <span class="muted">基准 {{ benchmark.code || '—' }} · {{ benchmark.name || '—' }}</span>
            <span>总收益 <b class="num">{{ fmtPct(benchmark.stats?.total_ret) }}</b></span>
            <span>最大回撤 <b class="num">{{ fmtPct(benchmark.stats?.max_dd) }}</b></span>
            <span>夏普 <b class="num">{{ fmtNum(benchmark.stats?.sharpe) }}</b></span>
          </div>
        </section>
      </div>

      <!-- 策略榜单（折叠） -->
      <details v-if="strat" class="qc-fold">
        <summary>
          <span>策略榜单</span>
          <span class="tool-sub">价格信号 {{ strat.price_count ?? '—' }} · 信号 {{ strat.signal_count ?? '—' }} · 展示 {{ (strat.top || []).length }} 条</span>
        </summary>
        <div class="qc-scroll">
          <table class="qc-t">
            <thead>
              <tr><th>策略</th><th style="text-align:right">区间收益</th><th style="text-align:right">超额</th><th style="text-align:right">相对指数</th><th style="text-align:right">区间数</th><th style="text-align:right">胜率</th><th style="text-align:right">最大回撤</th></tr>
            </thead>
            <tbody>
              <tr v-for="(t, i) in strat.top || []" :key="t.name || i">
                <td class="qc-nm">{{ t.name }}</td>
                <td class="r num">{{ fmtPct(t.total_return_pct) }}</td>
                <td class="r num">{{ fmtPct(t.excess_pct) }}</td>
                <td class="r num">{{ fmtPct(t.vs_index_pct) }}</td>
                <td class="r num">{{ fmtInt(t.periods) }}</td>
                <td class="r num">{{ fmtPct(t.win_rate_pct) }}</td>
                <td class="r num">{{ fmtPct(t.max_drawdown_pct) }}</td>
              </tr>
              <tr v-if="!(strat.top || []).length"><td colspan="7" class="qc-empty">暂无策略榜单</td></tr>
            </tbody>
          </table>
        </div>
        <div v-if="(strat.signals || []).length" class="qc-chips">
          <span v-for="(s, i) in strat.signals" :key="s.id || i" class="qc-chip">{{ s.name }} <b class="num">{{ s.total ?? '—' }}</b></span>
        </div>
      </details>

      <!-- 单股策略优选（折叠） -->
      <details v-if="opt" class="qc-fold">
        <summary>
          <span>单股策略优选</span>
          <span class="tool-sub">{{ opt.count ?? '—' }} 只 · A {{ opt.a ?? '—' }} / B {{ opt.b ?? '—' }} / C {{ opt.c ?? '—' }} · 点击展开明细</span>
        </summary>
        <div class="qc-assump">
          <span v-if="opt.assumptions?.cost_round_trip_pct != null">往返成本 {{ opt.assumptions.cost_round_trip_pct }}%</span>
          <span v-if="opt.assumptions?.train_days != null">训练 {{ opt.assumptions.train_days }} 日</span>
          <span v-if="opt.assumptions?.test_days != null">样本外 {{ opt.assumptions.test_days }} 日</span>
          <span v-if="opt.assumptions?.stop_atr_mult != null">止损 {{ opt.assumptions.stop_atr_mult }}×ATR</span>
          <span v-if="opt.assumptions?.score_formula" class="muted">评分：{{ opt.assumptions.score_formula }}</span>
        </div>
        <div class="qc-scroll">
          <table class="qc-t">
            <thead>
              <tr><th>代码</th><th>名称</th><th>档位</th><th>最佳策略</th><th style="text-align:right">最佳年化</th><th style="text-align:right">最大回撤</th><th style="text-align:right">仓位暴露</th><th>当前动作</th><th style="text-align:right">当前仓位</th></tr>
            </thead>
            <tbody>
              <tr v-for="(r, i) in opt.top_a || []" :key="r.symbol || i">
                <td class="qc-sub">{{ r.symbol }}</td>
                <td class="qc-nm">{{ r.name }}</td>
                <td><span class="qc-tier">{{ r.tier }}</span></td>
                <td>{{ r.best_strategy }}</td>
                <td class="r num">{{ fmtPct(r.best_ann_pct) }}</td>
                <td class="r num">{{ fmtPct(r.best_mdd_pct) }}</td>
                <td class="r num">{{ fmtPct(r.best_exposure_pct) }}</td>
                <td>{{ r.current_action }}</td>
                <td class="r num">{{ fmtPct(r.current_weight_pct) }}</td>
              </tr>
              <tr v-if="!(opt.top_a || []).length"><td colspan="9" class="qc-empty">暂无 A 档优选</td></tr>
            </tbody>
          </table>
        </div>
      </details>

      <p class="qc-foot">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源；实时价格与盘口请进入交易台查看。</p>
    </template>
    <p v-else class="qc-empty-page">量化中心数据暂未导出，迁移完成后这里展示验证、基准与策略优选。</p>
  </main>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import type { QuantCenterPayload } from '~/types/portal'
import type { RealtimePaperPayload } from '~/types/realtime'
import { clsOf, fmtInt, fmtNum, fmtPct, fmtSignedMoney } from '~/utils/quant'

useHead({ title: '量化中心 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const baseUrl = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p: string) => `${baseUrl}${p.replace(/^\/+/, '')}`

const { data: payload } = usePortalData<QuantCenterPayload>('quant-center')
const { data: rt, reload: reloadRt } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: true })
let timer: ReturnType<typeof setInterval> | null = null
onMounted(() => {
  // 仅在本地开发环境定时重拉快照；纯静态 GitHub Pages 不重复下载 475KB 静态文件
  const isLocal = typeof window !== 'undefined' && /^(localhost|127\.0\.0\.1)$/i.test(window.location.hostname)
  if (isLocal) {
    timer = setInterval(() => { void reloadRt() }, 60000)
  }
})
onBeforeUnmount(() => { if (timer) clearInterval(timer) })

const qc = computed(() => payload.value?.quant_center || {})
const validation = computed(() => payload.value?.validation || null)
const futureLeak = computed(() => validation.value?.future_leak || null)
const benchmark = computed(() => validation.value?.benchmark || null)
const strat = computed(() => payload.value?.strategies || null)
const opt = computed(() => payload.value?.stock_opt || null)

const sessionDate = computed(() => rt.value?.session_date || '')

interface StrategySnap {
  id: string
  name: string
  color: string
  group: string
  dayPnl: number
  dayPct: number
  totalPct: number
  btAvailable: boolean
  sharpe: number | null
  annRet: number | null
  maxDd: number | null
  winRate: number | null
}
function numOrNull(v: unknown): number | null {
  const n = Number(v)
  return v != null && Number.isFinite(n) ? n : null
}
const strategySnaps = computed<StrategySnap[]>(() => {
  const accounts = rt.value?.accounts || {}
  return Object.entries(accounts).map(([id, a]: [string, any]) => {
    const mv = Object.values(a.positions || {}).reduce((s: number, p: any) => s + Number(p.shares || 0) * Number(p.price || p.cost_price || 0), 0)
    const cash = Number(a.cash || 0)
    const initial = Number(a.initial || 1000000)
    const equity = Number(a.equity || cash + mv)
    const baseline = Number(a.day_start_equity || a.equity || initial)
    const dayPnl = equity - baseline
    const bt = a.backtest || {}
    return {
      id,
      name: a.name || id,
      color: a.color || '#2563eb',
      group: a.group || '其他策略',
      dayPnl,
      dayPct: baseline > 0 ? (dayPnl / baseline) * 100 : 0,
      totalPct: initial > 0 ? ((equity - initial) / initial) * 100 : 0,
      btAvailable: Boolean(bt.available),
      sharpe: bt.available ? numOrNull(bt.sharpe) : null,
      annRet: bt.available ? numOrNull(bt.ann_ret) : null,
      maxDd: bt.available ? numOrNull(bt.max_dd) : null,
      winRate: bt.available ? numOrNull(bt.win_rate) : null,
    }
  })
})
const accountCount = computed(() => strategySnaps.value.length)
const backtestCount = computed(() => strategySnaps.value.filter((s) => s.btAvailable).length)
const topAlgo = computed<StrategySnap | null>(() => {
  const list = strategySnaps.value
    .filter((s) => s.btAvailable && s.sharpe != null)
    .slice()
    .sort((a, b) => (b.sharpe ?? -999) - (a.sharpe ?? -999) || (b.annRet ?? -999) - (a.annRet ?? -999))
  return list[0] || null
})
const strategyRankRows = computed<StrategySnap[]>(() => strategySnaps.value
  .filter((s) => s.btAvailable && s.sharpe != null)
  .slice()
  .sort((a, b) => (b.sharpe ?? -999) - (a.sharpe ?? -999) || (b.annRet ?? -999) - (a.annRet ?? -999))
  .slice(0, 8))
const daySorted = computed(() => strategySnaps.value.slice().sort((a, b) => b.dayPct - a.dayPct || b.dayPnl - a.dayPnl))
const topDayAccounts = computed(() => daySorted.value.slice(0, 3))
const bottomDayAccounts = computed(() => daySorted.value.slice(-2).filter((a) => !topDayAccounts.value.some((t) => t.id === a.id)))
const topDay = computed<StrategySnap | null>(() => daySorted.value[0] || null)

function goAccount(id: string) {
  navigateTo(`/realtime-paper?tab=terminal&account=${encodeURIComponent(id)}`)
}

const summaryRows = computed(() => {
  const s = validation.value?.summary
  if (!s) return []
  return [
    { label: '纳入统计', value: s.total },
    { label: '可检验', value: s.testable },
    { label: '通过', value: s.pass },
    { label: '观察', value: s.watch },
    { label: '弱观察', value: s.weak_watch },
    { label: '淘汰', value: s.drop },
    { label: '不可检验', value: s.untestable },
  ]
})
</script>

<style scoped>
.qc-wrap { max-width: 1240px; margin: 0 auto; padding: 22px 22px 60px; }
.qc-wrap .up { color: var(--up) !important; }
.qc-wrap .down { color: var(--down) !important; }
.qc-wrap .flat { color: var(--muted) !important; }
.qc-kpi-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; vertical-align: 1px; }
.qc-click { cursor: pointer; }
.qc-click:hover { background: var(--surface-2); }
.qc-rank-table { min-width: 560px; font-size: 11.5px; }
.qc-rank-table th, .qc-rank-table td { padding: 6px 7px; }
.qc-rank-table .qc-sub { font-size: 10px; }
.qc-note { margin: 7px 0 0; font-size: 11px; line-height: 1.6; color: var(--muted-2); }
.qc-account-nums { display: flex; flex-direction: column; align-items: flex-end; line-height: 1.3; }
.qc-account-nums b { font-size: 12px; font-weight: 800; }
.qc-account-nums small { font-size: 10px; font-weight: 700; }
.qc-hero-card { display: flex; justify-content: space-between; gap: 14px; align-items: flex-end; flex-wrap: wrap; background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 16px 18px; box-shadow: var(--shadow); }
.qc-hero-copy { min-width: 260px; flex: 1; }
.qc-hero-card h1 { margin: 0 0 5px; font-size: 24px; font-weight: 800; letter-spacing: -.4px; }
.qc-lead { margin: 0; font-size: 13px; line-height: 1.7; color: var(--muted); max-width: 760px; }
.qc-hero-actions { display: flex; gap: 7px; flex-wrap: wrap; }
.qc-cta { display: inline-flex; align-items: center; height: 34px; padding: 0 12px; border-radius: 9px; border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); font-size: 12.5px; font-weight: 800; white-space: nowrap; }
.qc-cta:hover { border-color: var(--brand); color: var(--brand); }
.qc-cta.primary { background: var(--brand); border-color: var(--brand); color: #fff; }
.qc-cta.primary:hover { color: #fff; filter: brightness(1.04); }
.qc-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 12px 0 10px; }
.qc-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); min-width: 0; }
.qc-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; display: flex; align-items: center; gap: 6px; }
.qc-pill { font-size: 9.5px; color: var(--brand); background: var(--brand-soft); border-radius: 4px; padding: 0 5px; font-weight: 800; }
.qc-kpi .v { font-size: 19px; font-weight: 800; margin-top: 4px; color: var(--ink); line-height: 1.3; overflow-wrap: anywhere; }
.qc-kpi .v small { font-size: 12px; font-weight: 700; }
.qc-kpi .v-sm { font-size: 15px; line-height: 1.5; }
.qc-kpi .n { font-size: 11px; color: var(--muted-2); margin-top: 3px; line-height: 1.5; }
.qc-card { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 12px 15px; box-shadow: var(--shadow); margin-top: 11px; min-width: 0; }
.qc-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
.qc-card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.qc-card-head h4 { display: flex; align-items: baseline; gap: 7px; flex-wrap: wrap; }
.qc-link { font-size: 11.5px; font-weight: 800; color: var(--brand); white-space: nowrap; }
.qc-live-grid { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(240px, 1fr); gap: 14px; margin-top: 3px; }
.qc-sub-title { font-size: 11.5px; font-weight: 800; color: var(--muted); margin-bottom: 6px; }
.qc-two-col { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 11px; }
.qc-two-col .qc-card { margin-top: 0; }
.qc-mini { border-collapse: collapse; width: 100%; font-size: 12px; }
.qc-mini th { color: var(--muted-2); font-weight: 700; text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--line-soft); }
.qc-mini td { padding: 5px 6px; border-bottom: 1px solid var(--line-soft); color: var(--ink-2); vertical-align: top; }
.qc-mini td.r, .qc-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }
.qc-mini tr:last-child td { border-bottom: none; }
.qc-bm-inline { display: flex; flex-wrap: wrap; gap: 5px 12px; margin-top: 9px; padding-top: 8px; border-top: 1px dashed var(--line); font-size: 11.5px; color: var(--muted); }
.qc-bm-inline b { color: var(--ink-2); }
.qc-scroll { overflow-x: auto; }
.qc-t { border-collapse: collapse; width: 100%; font-size: 12px; min-width: 560px; }
.qc-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 8px 9px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.qc-t td { padding: 8px 9px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; }
.qc-t tr:last-child td { border-bottom: none; }
.qc-group-table { min-width: 430px; font-size: 11.5px; }
.qc-group-table th, .qc-group-table td { padding: 6px 7px; }
.qc-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.qc-sub { font-size: 11px; color: var(--muted-2); white-space: nowrap; }
.qc-tier { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); }
.qc-empty { color: var(--muted-2); padding: 6px 0; }
.qc-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.qc-chip { font-size: 11.5px; padding: 3px 8px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--line); color: var(--ink-2); white-space: nowrap; }
.qc-chip b { color: var(--ink); }
.qc-assump { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 11.5px; color: var(--ink-2); margin: 8px 0; }
.qc-account-mini { display: flex; flex-direction: column; gap: 3px; }
.qc-account-row { display: flex; align-items: center; gap: 7px; border: none; background: transparent; border-radius: 8px; padding: 6px 5px; cursor: pointer; text-align: left; font-family: inherit; color: var(--ink-2); font-size: 12px; }
.qc-account-row:hover { background: var(--surface-2); }
.qc-dot { width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto; }
.qc-account-name { flex: 1; min-width: 0; display: flex; flex-direction: column; font-weight: 700; }
.qc-account-name small { font-weight: 500; font-size: 10px; color: var(--muted-2); }
.qc-quick-links { display: flex; flex-wrap: wrap; gap: 5px 11px; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line); font-size: 11px; }
.qc-quick-links a { color: var(--brand); font-weight: 700; }
.qc-fold { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 10px 15px; box-shadow: var(--shadow); margin-top: 11px; }
.qc-fold > summary { cursor: pointer; list-style: none; display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
.qc-fold > summary::-webkit-details-marker { display: none; }
.qc-fold > summary::before { content: "▸"; color: var(--muted); margin-right: 5px; }
.qc-fold[open] > summary::before { content: "▾"; }
.qc-fold > summary > span:first-child { margin-right: auto; }
.qc-fold[open] > summary { margin-bottom: 8px; }
.qc-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 18px; }
.qc-empty-page { color: var(--muted); padding: 30px 0; }
.flat { color: var(--muted); }
@media (max-width: 980px) {
  .qc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .qc-live-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .qc-wrap { padding: 16px 14px 46px; }
  .qc-hero-card h1 { font-size: 21px; }
  .qc-kpi .v { font-size: 17px; }
}
@media (max-width: 520px) {
  .qc-kpis { grid-template-columns: 1fr; }
}
</style>