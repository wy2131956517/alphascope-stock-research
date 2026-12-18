<template>
  <main class="qc-wrap">
    <template v-if="payload">
      <section class="qc-hero-card">
        <div class="qc-hero-copy">
          <h1>量化中心</h1>
          <p class="qc-lead">
            实时权益、{{ accountCount || '多套' }} 套策略账户、历史验证与策略优选集中在这里；所有指标由模拟盘快照与研报规则计算，不构成收益预测。
            <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 汇总生成于 {{ payload.generated_at || '—' }}</span>
          </p>
        </div>
        <div class="qc-hero-actions">
          <a class="qc-cta primary" :href="href('realtime-paper?tab=accounts')">进入实时交易台 →</a>
          <a class="qc-cta" :href="href('paper-trading')">纸面交易与回测</a>
        </div>
      </section>

      <!-- 顶部 KPI -->
      <div class="qc-kpis">
        <div class="qc-kpi">
          <div class="k">模拟盘权益 <span class="qc-pill">快照</span></div>
          <div class="v num">{{ rtTotals.equity != null ? fmtMoney(rtTotals.equity) : '—' }}</div>
          <div class="n">
            更新 {{ rt?.updated_at || qc.realtime_updated_at || '—' }} ·
            {{ snapshotStale ? `快照日 ${sessionDate || '—'}（非今日）` : `交易日 ${sessionDate || '—'}` }}
          </div>
        </div>
        <div class="qc-kpi">
          <div class="k">今日盈亏</div>
          <div class="v num" :class="clsOf(rtTotals.dayPnl)">
            {{ fmtSignedMoney(rtTotals.dayPnl) }}
            <small>{{ fmtPct(rtTotals.dayPct) }}</small>
          </div>
          <div class="n">{{ accountCount }} 套账户 · 今日委托 {{ rtTotals.ordersToday }} · 成交 {{ rtTotals.tradesToday }}</div>
        </div>
        <div class="qc-kpi">
          <div class="k">验证通过</div>
          <div class="v num">{{ qc.validation_pass ?? '—' }}/{{ qc.validation_total ?? '—' }}</div>
          <div class="n">前向交易日 {{ qc.forward_days ?? '—' }}/{{ qc.forward_days_needed ?? '—' }} · 实盘闸门</div>
        </div>
        <div class="qc-kpi">
          <div class="k">当前阶段</div>
          <div class="v v-sm">{{ validation?.current_stage_name || '—' }}</div>
          <div class="n">目标资金 {{ validation?.target_capital != null ? fmtBig(validation.target_capital) : '—' }} · 当前资金 {{ validation?.current_capital != null ? fmtBig(validation.current_capital) : '—' }}</div>
        </div>
      </div>

      <!-- 实时交易台摘要 -->
      <section class="qc-card">
        <div class="qc-card-head">
          <h4>实时交易台摘要 <span class="tool-sub">快照每 30 秒刷新；进入交易台看 5 秒实时行情</span></h4>
          <a class="qc-link" :href="href('realtime-paper')">查看实时行情与盘口 →</a>
        </div>
        <div class="qc-live-grid">
          <div>
            <div class="qc-sub-title">策略分组（{{ groupRows.length }} 组 · {{ accountCount }} 套）</div>
            <div class="qc-scroll">
              <table class="qc-t qc-group-table">
                <thead><tr><th>分组</th><th style="text-align:right">账户数</th><th style="text-align:right">权益</th><th style="text-align:right">今日盈亏</th><th style="text-align:right">今日</th></tr></thead>
                <tbody>
                  <tr v-for="g in groupRows" :key="g.name">
                    <td class="qc-nm">{{ g.name }}</td>
                    <td class="r num">{{ g.count }}</td>
                    <td class="r num">{{ fmtBig(g.equity) }}</td>
                    <td class="r num" :class="clsOf(g.dayPnl)">{{ fmtSignedBig(g.dayPnl) }}</td>
                    <td class="r num" :class="clsOf(g.dayPct)">{{ fmtPct(g.dayPct) }}</td>
                  </tr>
                  <tr v-if="!groupRows.length"><td colspan="5" class="qc-empty">暂无策略账户</td></tr>
                </tbody>
              </table>
            </div>
          </div>
          <div>
            <div class="qc-sub-title">账户今日表现</div>
            <div class="qc-account-mini">
              <button v-for="a in topAccounts" :key="a.id" type="button" class="qc-account-row" @click="goAccount(a.id)">
                <span class="qc-dot" :style="{ background: a.color }" />
                <span class="qc-account-name">{{ a.name }}<small>{{ a.group || '—' }}</small></span>
                <span class="num" :class="clsOf(a.dayPct)">{{ fmtPct(a.dayPct) }}</span>
              </button>
              <div v-if="!topAccounts.length" class="qc-empty">暂无账户净值</div>
            </div>
            <div class="qc-quick-links">
              <a :href="href('realtime-paper?tab=holdings')">实时持仓与盘口</a>
              <a :href="href('realtime-paper?tab=orders')">今日委托</a>
              <a :href="href('realtime-paper?tab=trades')">成交明细</a>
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
import { useMarketClock } from '~/composables/useLiveQuotes'
import { clsOf, fmtBig, fmtInt, fmtMoney, fmtNum, fmtPct, fmtSignedBig, fmtSignedMoney } from '~/utils/quant'

useHead({ title: '量化中心 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const baseUrl = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p: string) => `${baseUrl}${p.replace(/^\/+/, '')}`

const { data: payload } = usePortalData<QuantCenterPayload>('quant-center')
const { data: rt, reload: reloadRt } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: false })
const { clock } = useMarketClock()
let timer: ReturnType<typeof setInterval> | null = null
onMounted(() => { timer = setInterval(() => { void reloadRt() }, 30000) })
onBeforeUnmount(() => { if (timer) clearInterval(timer) })

const qc = computed(() => payload.value?.quant_center || {})
const validation = computed(() => payload.value?.validation || null)
const futureLeak = computed(() => validation.value?.future_leak || null)
const benchmark = computed(() => validation.value?.benchmark || null)
const strat = computed(() => payload.value?.strategies || null)
const opt = computed(() => payload.value?.stock_opt || null)

const sessionDate = computed(() => rt.value?.session_date || '')
const snapshotStale = computed(() => Boolean(sessionDate.value && sessionDate.value !== clock.value.date))

interface AccountSnap { id: string; name: string; color: string; group: string; equity: number; baseline: number; dayPnl: number; dayPct: number }
const accountSnaps = computed<AccountSnap[]>(() => {
  const accounts = rt.value?.accounts || {}
  return Object.entries(accounts).map(([id, a]: [string, any]) => {
    const mv = Object.values(a.positions || {}).reduce((s: number, p: any) => s + Number(p.shares || 0) * Number(p.price || p.cost_price || 0), 0)
    const equity = Number(a.equity || Number(a.cash || 0) + mv)
    const baseline = Number(a.day_start_equity || a.equity || a.initial || 1000000)
    const dayPnl = equity - baseline
    return {
      id,
      name: a.name || id,
      color: a.color || '#2563eb',
      group: a.group || '其他策略',
      equity,
      baseline,
      dayPnl,
      dayPct: baseline > 0 ? (dayPnl / baseline) * 100 : 0,
    }
  })
})
const accountCount = computed(() => accountSnaps.value.length)
const rtTotals = computed(() => {
  const list = accountSnaps.value
  const equity = list.reduce((s, a) => s + a.equity, 0)
  const baseline = list.reduce((s, a) => s + a.baseline, 0)
  const dayPnl = equity - baseline
  const day = rt.value?.day || {}
  const orders = (rt.value?.orders || []).filter((o) => !sessionDate.value || o.date === sessionDate.value)
  const trades = (rt.value?.trades || []).filter((t) => !sessionDate.value || t.date === sessionDate.value)
  return {
    equity: equity || rt.value?.totals?.equity || null,
    dayPnl: list.length ? dayPnl : (rt.value?.totals?.day_pnl ?? null),
    dayPct: baseline > 0 ? (dayPnl / baseline) * 100 : null,
    ordersToday: orders.length || rt.value?.totals?.orders_today || 0,
    tradesToday: trades.length || rt.value?.totals?.trades_today || 0,
    day,
  }
})
const groupRows = computed(() => {
  const map = new Map<string, { name: string; count: number; equity: number; baseline: number; dayPnl: number }>()
  for (const a of accountSnaps.value) {
    let g = map.get(a.group)
    if (!g) {
      g = { name: a.group, count: 0, equity: 0, baseline: 0, dayPnl: 0 }
      map.set(a.group, g)
    }
    g.count++
    g.equity += a.equity
    g.baseline += a.baseline
    g.dayPnl += a.dayPnl
  }
  return Array.from(map.values())
    .map((g) => ({ ...g, dayPct: g.baseline > 0 ? (g.dayPnl / g.baseline) * 100 : 0 }))
    .sort((a, b) => b.equity - a.equity)
})
const topAccounts = computed(() => {
  const sorted = accountSnaps.value.slice().sort((a, b) => b.dayPct - a.dayPct)
  const top = sorted.slice(0, 3)
  const bottom = sorted.slice(-2).filter((a) => !top.some((t) => t.id === a.id))
  return [...top, ...bottom]
})

function goAccount(id: string) {
  window.location.href = href(`realtime-paper?tab=accounts&account=${encodeURIComponent(id)}`)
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