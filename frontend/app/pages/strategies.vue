<template>
  <main class="sg-wrap">
    <template v-if="payload">
      <p class="sg-lead">
        策略榜单汇总价格类策略的历史回测表现与信号类策略的当前命中数；所有指标由研报快照按固定规则计算，属于规则化刻度，不是收益预测。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <!-- 顶部 KPI -->
      <div class="sg-kpis">
        <div class="sg-kpi">
          <div class="k">价格覆盖数</div>
          <div class="v num">{{ block?.price_count ?? '—' }}</div>
          <div class="n">纳入回测的价格类策略覆盖标的数</div>
        </div>
        <div class="sg-kpi">
          <div class="k">信号数</div>
          <div class="v num">{{ block?.signal_count ?? '—' }}</div>
          <div class="n">当前截面出信号的策略条数</div>
        </div>
        <div class="sg-kpi">
          <div class="k">榜单策略</div>
          <div class="v num">{{ topList.length }}</div>
          <div class="n">进入 Top 榜单的策略数</div>
        </div>
        <div class="sg-kpi">
          <div class="k">信号条目</div>
          <div class="v num">{{ signalList.length }}</div>
          <div class="n">信号类策略命中清单条数</div>
        </div>
        <div class="sg-kpi">
          <div class="k">数据截止</div>
          <div class="v v-sm">{{ payload.data_asof || '—' }}</div>
          <div class="n">生成于 {{ payload.generated_at || '—' }}</div>
        </div>
      </div>

      <!-- 数据不可用：ok=False -->
      <section v-if="block && block.ok === false" class="sg-card sg-reason">
        <h4>策略榜单暂不可用</h4>
        <p class="sg-reason-text">{{ block.reason || '暂无可用的策略榜单数据。' }}</p>
      </section>

      <template v-else>
        <!-- 策略榜单 Top 表 -->
        <section class="sg-card">
          <h4>策略榜单（Top {{ topList.length }}）</h4>
          <div class="sg-scroll">
            <table class="sg-t">
              <thead>
                <tr>
                  <th>策略</th>
                  <th style="text-align:right">区间收益</th>
                  <th style="text-align:right">超额</th>
                  <th style="text-align:right">指数收益</th>
                  <th style="text-align:right">跑赢指数</th>
                  <th style="text-align:right">期数</th>
                  <th style="text-align:right">胜率</th>
                  <th style="text-align:right">最大回撤</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(t, i) in topList" :key="t.name || i">
                  <td class="sg-nm">{{ t.name || '—' }}</td>
                  <td class="r num">{{ fmtPct(t.total_return_pct) }}</td>
                  <td class="r num">{{ fmtPct(t.excess_pct) }}</td>
                  <td class="r num">{{ fmtPct(t.index_total_pct) }}</td>
                  <td class="r num">{{ fmtPct(t.vs_index_pct) }}</td>
                  <td class="r num">{{ fmtInt(t.periods) }}</td>
                  <td class="r num">{{ fmtPct(t.win_rate_pct) }}</td>
                  <td class="r num">{{ fmtPct(t.max_drawdown_pct) }}</td>
                </tr>
                <tr v-if="!topList.length">
                  <td colspan="8" class="sg-empty">暂无策略榜单</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <!-- 信号列表 -->
        <section class="sg-card">
          <h4>信号命中清单（{{ signalList.length }} 条）</h4>
          <div v-if="signalList.length" class="sg-grid">
            <div v-for="(s, i) in signalList" :key="s.id || s.name || i" class="sg-sig">
              <h3>{{ s.name || '—' }}</h3>
              <div class="sg-sig-meta">
                <span class="sg-sig-id">{{ s.id || '—' }}</span>
                <span class="sg-sig-total">命中 <b class="num">{{ s.total ?? '—' }}</b></span>
              </div>
            </div>
          </div>
          <p v-else class="sg-empty">当前截面没有标的满足全部条件。</p>
        </section>
      </template>

      <p class="sg-foot">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源，静态产物回退 public/data 导出 JSON。</p>
    </template>
    <p v-else class="sg-empty-page">策略榜单数据暂未导出，迁移完成后这里展示回测榜单与信号命中清单。</p>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { StrategiesPayload } from '~/types/strategies'

useHead({ title: '策略榜单 · AlphaScope' })

const { data: payload } = usePortalData<StrategiesPayload>('strategies')

const block = computed(() => payload.value?.strategies || null)
const topList = computed(() => block.value?.top || [])
const signalList = computed(() => block.value?.signals || [])

const fmtPct = (v: number | null | undefined) => (v == null ? '—' : `${v.toFixed(2)}%`)
const fmtInt = (v: number | null | undefined) => (v == null ? '—' : String(v))
</script>

<style scoped>
.sg-wrap { max-width: 1240px; margin: 0 auto; padding: 26px 22px 60px; }
.sg-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.sg-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.sg-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.sg-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.sg-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.sg-kpi .v-sm { font-size: 15px; line-height: 1.5; }
.sg-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.sg-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.sg-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); letter-spacing: .3px; }
.sg-reason { border-color: var(--line); }
.sg-reason-text { margin: 0; font-size: 13px; color: var(--muted-2); line-height: 1.7; }
.sg-scroll { overflow-x: auto; }
.sg-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 760px; }
.sg-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.sg-t th.r, .sg-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.sg-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.sg-t tr:last-child td { border-bottom: none; }
.sg-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.sg-empty { color: var(--muted-2); }
.sg-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }
.sg-sig { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 12px 14px; }
.sg-sig h3 { margin: 0; font-size: 13.5px; font-weight: 800; color: var(--ink); }
.sg-sig-meta { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 6px; }
.sg-sig-id { font-size: 11px; color: var(--muted-2); font-variant-numeric: tabular-nums; }
.sg-sig-total { font-size: 11.5px; color: var(--ink-2); }
.sg-sig-total b { color: var(--ink); }
.sg-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.sg-empty-page { color: var(--muted); padding: 30px 0; }
@media (max-width: 720px) {
  .sg-kpi .v { font-size: 17px; }
}
</style>
