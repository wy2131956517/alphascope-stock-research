<template>
  <main class="qc-wrap">
    <template v-if="payload">
      <p class="qc-lead">
        量化中心汇总因子信号、历史验证与单股策略优选；所有指标由研报快照按固定规则计算，属于规则化刻度，不是收益预测。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <!-- 顶部 KPI -->
      <div class="qc-kpis">
        <div class="qc-kpi">
          <div class="k">实时权益</div>
          <div class="v num">{{ qc.realtime_equity != null ? fmtMoney(qc.realtime_equity) : '—' }}</div>
          <div class="n">更新于 {{ qc.realtime_updated_at || '—' }} · {{ qc.live_connected ? '行情已连接' : '行情未连接' }}</div>
        </div>
        <div class="qc-kpi">
          <div class="k">验证通过</div>
          <div class="v num">{{ qc.validation_pass ?? '—' }}/{{ qc.validation_total ?? '—' }}</div>
          <div class="n">前向交易日 {{ qc.forward_days ?? '—' }}/{{ qc.forward_days_needed ?? '—' }}</div>
        </div>
        <div class="qc-kpi">
          <div class="k">当前阶段</div>
          <div class="v v-sm">{{ validation?.current_stage_name || '—' }}</div>
          <div class="n">目标资金 {{ validation?.target_capital != null ? fmtMoney(validation.target_capital) : '—' }} · 当前资金 {{ validation?.current_capital != null ? fmtMoney(validation.current_capital) : '—' }}</div>
        </div>
      </div>

      <!-- 验证分档 + 未来函数审计 -->
      <section class="qc-card">
        <h4>历史验证分档</h4>
        <div class="qc-2col">
          <table class="qc-mini">
            <thead><tr><th>分档</th><th style="text-align:right">数量</th></tr></thead>
            <tbody>
              <tr v-for="row in summaryRows" :key="row.label">
                <td>{{ row.label }}</td><td class="r num">{{ row.value ?? '—' }}</td>
              </tr>
            </tbody>
          </table>
          <table class="qc-mini">
            <thead><tr><th>未来函数审计</th><th style="text-align:right">结果</th></tr></thead>
            <tbody>
              <tr><td>检查项</td><td class="r num">{{ futureLeak?.total_checks ?? '—' }}</td></tr>
              <tr><td>未通过</td><td class="r num">{{ futureLeak?.failed_checks ?? '—' }}</td></tr>
              <tr><td>结论</td><td class="r">{{ futureLeak?.ok ? '通过' : '未通过' }}</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 基准表现 -->
      <section v-if="benchmark" class="qc-card">
        <h4>基准表现（{{ benchmark.code || '—' }} · {{ benchmark.name || '—' }}）</h4>
        <div class="qc-bm">
          <div class="bm"><span class="bm-k">总收益</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.total_ret) }}</span></div>
          <div class="bm"><span class="bm-k">年化</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.ann_ret) }}</span></div>
          <div class="bm"><span class="bm-k">最大回撤</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.max_dd) }}</span></div>
          <div class="bm"><span class="bm-k">波动率</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.vol) }}</span></div>
          <div class="bm"><span class="bm-k">夏普</span><span class="bm-v num">{{ fmtNum(benchmark.stats?.sharpe) }}</span></div>
          <div class="bm"><span class="bm-k">期末权益</span><span class="bm-v num">{{ fmtMoney(benchmark.stats?.final_equity) }}</span></div>
          <div class="bm"><span class="bm-k">天数</span><span class="bm-v num">{{ fmtInt(benchmark.stats?.days) }}</span></div>
        </div>
      </section>

      <!-- 策略榜单 -->
      <section v-if="strat" class="qc-card">
        <h4>策略榜单（价格信号 {{ strat.price_count ?? '—' }} · 信号 {{ strat.signal_count ?? '—' }}）</h4>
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
      </section>

      <!-- 单股策略优选 -->
      <section v-if="opt" class="qc-card">
        <h4>单股策略优选（{{ opt.count ?? '—' }} 只 · A {{ opt.a ?? '—' }} / B {{ opt.b ?? '—' }} / C {{ opt.c ?? '—' }} · 跳过 {{ opt.skipped?.length ?? '—' }} 只）</h4>
        <div class="qc-assump">
          <span v-if="opt.assumptions?.cost_round_trip_pct != null">往返成本 {{ opt.assumptions.cost_round_trip_pct }}%</span>
          <span v-if="opt.assumptions?.train_days != null">训练 {{ opt.assumptions.train_days }} 日</span>
          <span v-if="opt.assumptions?.test_days != null">样本外 {{ opt.assumptions.test_days }} 日</span>
          <span v-if="opt.assumptions?.warmup_days != null">预热 {{ opt.assumptions.warmup_days }} 日</span>
          <span v-if="opt.assumptions?.target_vol_pct != null">目标波动 {{ opt.assumptions.target_vol_pct }}%</span>
          <span v-if="opt.assumptions?.risk_budget_pct != null">风险预算 {{ opt.assumptions.risk_budget_pct }}%</span>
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
      </section>

      <p class="qc-foot">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源，静态产物回退 public/data 导出 JSON。</p>
    </template>
    <p v-else class="qc-empty-page">量化中心数据暂未导出，迁移完成后这里展示验证、基准与策略优选。</p>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { QuantCenterPayload } from '~/types/portal'

useHead({ title: '量化中心 · AlphaScope' })

const { data: payload } = usePortalData<QuantCenterPayload>('quant-center')

const qc = computed(() => payload.value?.quant_center || {})
const validation = computed(() => payload.value?.validation || null)
const futureLeak = computed(() => validation.value?.future_leak || null)
const benchmark = computed(() => validation.value?.benchmark || null)
const strat = computed(() => payload.value?.strategies || null)
const opt = computed(() => payload.value?.stock_opt || null)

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

const fmtPct = (v: number | null | undefined) => (v == null ? '—' : `${v.toFixed(2)}%`)
const fmtNum = (v: number | null | undefined) => (v == null ? '—' : v.toFixed(2))
const fmtInt = (v: number | null | undefined) => (v == null ? '—' : String(v))
const fmtMoney = (v: number | null | undefined) =>
  v == null ? '—' : Number(v).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
</script>

<style scoped>
.qc-wrap { max-width: 1240px; margin: 0 auto; padding: 26px 22px 60px; }
.qc-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.qc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.qc-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.qc-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.qc-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.qc-kpi .v-sm { font-size: 15px; line-height: 1.5; }
.qc-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.qc-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.qc-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); letter-spacing: .3px; }
.qc-2col { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }
.qc-mini { border-collapse: collapse; width: 100%; font-size: 12px; }
.qc-mini th { color: var(--muted-2); font-weight: 700; text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--line-soft); }
.qc-mini td { padding: 5px 6px; border-bottom: 1px solid var(--line-soft); color: var(--ink-2); vertical-align: top; }
.qc-mini td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }
.qc-mini tr:last-child td { border-bottom: none; }
.qc-bm { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; }
.bm { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 10px 12px; }
.bm-k { display: block; font-size: 11px; color: var(--muted-2); }
.bm-v { display: block; font-size: 15px; font-weight: 800; color: var(--ink); margin-top: 3px; }
.qc-scroll { overflow-x: auto; }
.qc-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 760px; }
.qc-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.qc-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.qc-t tr:last-child td { border-bottom: none; }
.qc-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.qc-sub { font-size: 11px; color: var(--muted-2); white-space: nowrap; }
.qc-tier { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); }
.qc-empty { color: var(--muted-2); }
.qc-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.qc-chip { font-size: 11.5px; padding: 3px 8px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--line); color: var(--ink-2); white-space: nowrap; }
.qc-chip b { color: var(--ink); }
.qc-assump { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 11.5px; color: var(--ink-2); margin-bottom: 10px; }
.qc-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.qc-empty-page { color: var(--muted); padding: 30px 0; }
@media (max-width: 720px) {
  .qc-kpi .v { font-size: 17px; }
}
</style>
