<template>
  <main class="cp-wrap">
    <template v-if="payload">
      <p class="cp-lead">
        资金计划汇总组合投入、现金垫、股息预算与底仓做T纪律；指标由研报快照按固定规则计算，属于规则化刻度，不构成收益承诺。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <div v-if="plan && plan.ok === false" class="cp-warn">
        <b>方案未生成：</b>{{ plan.reason || '暂无可用的资金计划数据' }}。请确认对应研报快照后重建。
      </div>

      <!-- 顶部 KPI -->
      <div class="cp-kpis">
        <div class="cp-kpi">
          <div class="k">总资金</div>
          <div class="v num">{{ summary?.total_capital != null ? fmtWan(summary.total_capital) : '—' }}</div>
          <div class="n">目标年收益 {{ summary?.target_income != null ? fmtWan(summary.target_income) : '—' }}</div>
        </div>
        <div class="cp-kpi">
          <div class="k">已投入</div>
          <div class="v num">{{ summary?.invested != null ? fmtWan(summary.invested) : '—' }}</div>
          <div class="n">占 {{ fmtPct(summary?.invested_pct) }}</div>
        </div>
        <div class="cp-kpi">
          <div class="k">现金垫</div>
          <div class="v num">{{ summary?.cash != null ? fmtWan(summary.cash) : '—' }}</div>
          <div class="n">占 {{ fmtPct(summary?.cash_pct) }}</div>
        </div>
        <div class="cp-kpi">
          <div class="k">年化股息</div>
          <div class="v num">{{ summary?.annual_dividend != null ? fmtWan(summary.annual_dividend) : '—' }}</div>
          <div class="n">
            占总资金 {{ fmtPct(summary?.annual_dividend_pct_total) }} · 投入部分股息率 {{ fmtPct(summary?.weighted_div_yield) }}
          </div>
        </div>
        <div class="cp-kpi">
          <div class="k">现金收益</div>
          <div class="v num">{{ summary?.cash_income != null ? fmtMoney(summary.cash_income) : '—' }}</div>
          <div class="n">按现金垫年化计息</div>
        </div>
        <div class="cp-kpi">
          <div class="k">平均做T净收益</div>
          <div class="v num">{{ summary?.avg_t_net != null ? fmtMoney(summary.avg_t_net) : '—' }}</div>
          <div class="n">单次动用 {{ summary?.avg_t_amount != null ? fmtWan(summary.avg_t_amount) : '—' }}</div>
        </div>
        <div class="cp-kpi">
          <div class="k">最大止损</div>
          <div class="v num">{{ summary?.max_stop_loss != null ? fmtWan(summary.max_stop_loss) : '—' }}</div>
          <div class="n">占总资金 {{ fmtPct(summary?.stop_loss_pct_of_total) }}</div>
        </div>
        <div class="cp-kpi">
          <div class="k">平均目标空间</div>
          <div class="v num">{{ fmtPct(summary?.target_upside_avg_pct) }}</div>
          <div class="n">研报保守目标价相对现价</div>
        </div>
      </div>

      <!-- 假设参数 -->
      <section v-if="assumptions" class="cp-card">
        <h4>假设参数</h4>
        <div class="cp-assump">
          <span v-if="assumptions.total_capital != null">总资金 {{ fmtWan(assumptions.total_capital) }}</span>
          <span v-if="assumptions.max_weight_pct != null">单票上限 {{ fmtPct(assumptions.max_weight_pct, 0) }}</span>
          <span v-if="assumptions.target_annual_pct != null">目标年化 {{ fmtPct(assumptions.target_annual_pct, 0) }}</span>
          <span v-if="assumptions.t_atr_k != null">做T ATR 系数 {{ assumptions.t_atr_k }}</span>
          <span v-if="assumptions.t_position_frac != null">做T仓位比例 {{ (assumptions.t_position_frac * 100).toFixed(0) }}%</span>
          <span v-if="assumptions.cost_rate_pct != null">往返成本 {{ fmtPct(assumptions.cost_rate_pct, 2) }}</span>
          <span v-if="assumptions.cash_yield_pct != null">现金年化 {{ fmtPct(assumptions.cash_yield_pct, 1) }}</span>
        </div>
        <p v-if="assumptions.div_tax_note" class="cp-note">{{ assumptions.div_tax_note }}</p>
      </section>

      <!-- 个股总表 -->
      <section class="cp-card">
        <h4>个股计划（{{ stocks.length }} 只）</h4>
        <div class="cp-scroll">
          <table class="cp-t">
            <thead>
              <tr>
                <th>代码</th>
                <th>名称</th>
                <th style="text-align:right">现价</th>
                <th style="text-align:right">手数</th>
                <th style="text-align:right">股息率</th>
                <th style="text-align:right">止损价</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(stock, i) in stocks" :key="stock.symbol || stock.name || i">
                <td class="cp-sub">{{ stock.symbol || '—' }}</td>
                <td class="cp-nm">{{ stock.name || '—' }}</td>
                <td class="r num">{{ stock.price != null ? stock.price.toFixed(2) : '—' }}</td>
                <td class="r num">{{ fmtInt(stock.total_lots) }}</td>
                <td class="r num">{{ fmtPct(stock.dividend_yield_pct) }}</td>
                <td class="r num">{{ stock.stop_loss != null ? stock.stop_loss.toFixed(2) : '—' }}</td>
              </tr>
              <tr v-if="!stocks.length">
                <td colspan="6" class="cp-empty">暂无个股计划</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 个股执行卡：分批 + 做T -->
      <section v-for="stock in stocks" :key="`detail-${stock.symbol || stock.name}`" class="cp-card cp-stock">
        <div class="cp-stock-head">
          <div>
            <div class="cp-stock-title">{{ stock.name || '—' }} <span class="cp-sub">{{ stock.symbol || '—' }}</span></div>
            <div class="cp-stock-meta">
              股息率 {{ fmtPct(stock.dividend_yield_pct) }} · 目标 {{ fmtInt(stock.total_lots) }} 手 · 止损价 {{ stock.stop_loss != null ? stock.stop_loss.toFixed(2) : '—' }}
            </div>
          </div>
          <div class="cp-stock-price">现价 {{ stock.price != null ? stock.price.toFixed(2) : '—' }}</div>
        </div>

        <div class="cp-split">
          <!-- 分批建仓 -->
          <div class="cp-box">
            <h4>分批建仓（{{ fmtInt(stock.total_lots) }} 手）</h4>
            <table class="cp-mini">
              <thead>
                <tr><th>批次</th><th style="text-align:right">触发价</th><th style="text-align:right">手数</th></tr>
              </thead>
              <tbody>
                <tr v-for="(batch, i) in stock.batches || []" :key="batch.name || i">
                  <td>{{ batch.name || '—' }}</td>
                  <td class="r num">{{ batch.price != null ? batch.price.toFixed(2) : '—' }}</td>
                  <td class="r num">{{ fmtInt(batch.lots) }}</td>
                </tr>
                <tr v-if="!(stock.batches || []).length">
                  <td colspan="3" class="cp-empty">暂无分批计划</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- 做T计划 -->
          <div class="cp-box">
            <h4>做T计划</h4>
            <table class="cp-mini">
              <tbody>
                <tr>
                  <td>锚定价</td>
                  <td class="r num">{{ stock.t?.anchor != null ? stock.t.anchor.toFixed(2) : '—' }}</td>
                </tr>
                <tr>
                  <td>单边步长（0.4×ATR）</td>
                  <td class="r num">
                    {{ stock.t?.step != null ? stock.t.step.toFixed(2) : '—' }}<span v-if="stock.t?.step_pct != null">（{{ stock.t.step_pct.toFixed(2) }}%）</span>
                  </td>
                </tr>
                <tr>
                  <td>买入价 / 卖出价</td>
                  <td class="r num">
                    {{ stock.t?.buy_price != null ? stock.t.buy_price.toFixed(2) : '—' }} / {{ stock.t?.sell_price != null ? stock.t.sell_price.toFixed(2) : '—' }}
                  </td>
                </tr>
                <tr>
                  <td>单次规模</td>
                  <td class="r num">
                    {{ fmtInt(stock.t?.lots) }} 手 · {{ fmtInt(stock.t?.shares) }} 股
                  </td>
                </tr>
                <tr>
                  <td>单次金额</td>
                  <td class="r num">{{ stock.t?.amount != null ? fmtMoney(stock.t.amount) : '—' }}</td>
                </tr>
                <tr>
                  <td>毛收益 − 成本</td>
                  <td class="r num">
                    {{ stock.t?.gross != null ? fmtMoney(stock.t.gross) : '—' }} − {{ stock.t?.cost != null ? fmtMoney(stock.t.cost) : '—' }}
                  </td>
                </tr>
                <tr>
                  <td>单次净收益</td>
                  <td class="r num">
                    <b>{{ stock.t?.net != null ? fmtMoney(stock.t.net) : '—' }}</b>
                    <span v-if="stock.t?.net_pct_on_t != null">（{{ stock.t.net_pct_on_t.toFixed(2) }}%）</span>
                  </td>
                </tr>
              </tbody>
            </table>
            <p v-if="!stock.t" class="cp-note">暂无做T计划。</p>
          </div>
        </div>
      </section>

      <!-- 情景测算 -->
      <section class="cp-card">
        <h4>做T情景测算（{{ scenarios.length }} 档）</h4>
        <div class="cp-scroll">
          <table class="cp-t">
            <thead>
              <tr>
                <th>情景</th>
                <th style="text-align:right">频率</th>
                <th style="text-align:right">做T年收益</th>
                <th style="text-align:right">防守收益合计</th>
                <th style="text-align:right">防守占比</th>
                <th style="text-align:right">还需股价涨</th>
                <th style="text-align:right">占总资金</th>
                <th style="text-align:right">占投入</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(scenario, i) in scenarios" :key="scenario.label || i">
                <td class="cp-nm">{{ scenario.label || '—' }}</td>
                <td class="r num">{{ scenario.per_month != null ? `${scenario.per_month} 次/月` : '—' }}</td>
                <td class="r num">{{ scenario.t_annual != null ? fmtWan(scenario.t_annual) : '—' }}</td>
                <td class="r num">{{ scenario.defensive != null ? fmtWan(scenario.defensive) : '—' }}</td>
                <td class="r num">{{ fmtPct(scenario.defensive_pct) }}</td>
                <td class="r num">{{ scenario.need_price != null ? fmtWan(scenario.need_price) : '—' }}</td>
                <td class="r num">{{ fmtPct(scenario.need_price_pct_total) }}</td>
                <td class="r num">{{ fmtPct(scenario.need_price_pct_invested) }}</td>
              </tr>
              <tr v-if="!scenarios.length">
                <td colspan="8" class="cp-empty">暂无情景测算</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <p class="cp-foot">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源，静态产物回退 public/data 导出 JSON。</p>
    </template>
    <p v-else class="cp-empty-page">资金计划数据暂未导出，迁移完成后这里展示组合投入、分批建仓与做T情景测算。</p>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { CapitalPlanPayload } from '~/types/capital'

useHead({ title: '资金计划 · AlphaScope' })

const { data: payload } = usePortalData<CapitalPlanPayload>('capital')

const plan = computed(() => payload.value?.capital_plan ?? null)
const summary = computed(() => plan.value?.summary ?? null)
const assumptions = computed(() => plan.value?.assumptions ?? null)
const stocks = computed(() => plan.value?.stocks ?? [])
const scenarios = computed(() => plan.value?.t_scenarios ?? [])

const fmtPct = (v: number | null | undefined, nd = 2) => (v == null ? '—' : `${v.toFixed(nd)}%`)
const fmtInt = (v: number | null | undefined) => (v == null ? '—' : String(v))
const fmtMoney = (v: number | null | undefined) =>
  v == null ? '—' : Number(v).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const fmtWan = (v: number | null | undefined) =>
  v == null
    ? '—'
    : `${(v / 10000).toLocaleString('zh-CN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} 万`
</script>

<style scoped>
.cp-wrap { max-width: 1240px; margin: 0 auto; padding: 26px 22px 60px; }
.cp-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.cp-warn {
  background: var(--status-warn-soft); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, transparent); border-radius: 12px;
  padding: 12px 16px; font-size: 12.5px; line-height: 1.75; color: var(--status-warn); margin: 14px 0 4px;
}
.cp-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.cp-kpi {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand);
}
.cp-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.cp-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.cp-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.cp-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px;
}
.cp-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); letter-spacing: .3px; }
.cp-assump { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 11.5px; color: var(--ink-2); margin-bottom: 10px; }
.cp-note { font-size: 12.5px; color: var(--muted); line-height: 1.75; margin: 8px 0 0; }
.cp-scroll { overflow-x: auto; }
.cp-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 760px; }
.cp-t th {
  background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left;
  padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line);
}
.cp-t th.r, .cp-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.cp-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.cp-t tr:last-child td { border-bottom: none; }
.cp-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.cp-sub { font-size: 11px; color: var(--muted-2); white-space: nowrap; }
.cp-empty { color: var(--muted-2); }
.cp-stock { border-left: 5px solid var(--brand); }
.cp-stock-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.cp-stock-title { font-size: 15px; font-weight: 800; color: var(--ink); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cp-stock-meta { font-size: 12px; color: var(--muted); margin-top: 5px; line-height: 1.65; }
.cp-stock-price { font-size: 15px; font-weight: 800; font-variant-numeric: tabular-nums; }
.cp-split { display: grid; grid-template-columns: 1fr; gap: 12px; margin-top: 12px; }
.cp-box { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 12px; padding: 10px 12px; }
.cp-box h4 { margin: 0 0 6px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
.cp-mini { border-collapse: collapse; width: 100%; font-size: 12px; }
.cp-mini th { color: var(--muted-2); font-weight: 700; text-align: left; padding: 4px 5px; border-bottom: 1px solid var(--line-soft); white-space: nowrap; }
.cp-mini td { padding: 5px 5px; border-bottom: 1px solid var(--line-soft); color: var(--ink-2); vertical-align: top; line-height: 1.5; }
.cp-mini td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }
.cp-mini tr:last-child td { border-bottom: none; }
.cp-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.cp-empty-page { color: var(--muted); padding: 30px 0; }
@media (min-width: 720px) {
  .cp-split { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 720px) {
  .cp-kpi .v { font-size: 17px; }
}
</style>
