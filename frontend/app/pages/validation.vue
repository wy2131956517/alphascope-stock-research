<template>
  <main class="vc-wrap">
    <template v-if="payload">
      <p class="vc-lead">
        历史验证汇总策略分档、前向交易日进度、基准对照与未来函数审计；所有计数按固定规则由研报快照计算，属于规则化刻度，不是收益预测。
        <span class="muted">数据截止 {{ payload.data_asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>

      <!-- 未通过提示 -->
      <div v-if="block && block.ok === false" class="vc-alert">
        <b>验证未通过。</b>
        <span>{{ reason || '当前快照未给出具体原因，以分档表与审计结果为准。' }}</span>
      </div>

      <!-- 顶部 KPI -->
      <div class="vc-kpis">
        <div class="vc-kpi">
          <div class="k">当前阶段</div>
          <div class="v v-sm">{{ block?.current_stage_name || '—' }}</div>
          <div class="n">阶段编号 {{ block?.current_stage ?? '—' }} · 截止 {{ block?.asof || '—' }}</div>
        </div>
        <div class="vc-kpi">
          <div class="k">当前资金</div>
          <div class="v num">{{ fmtMoney(block?.current_capital) }}</div>
          <div class="n">目标资金 {{ fmtMoney(block?.target_capital) }}</div>
        </div>
        <div class="vc-kpi">
          <div class="k">前向交易日</div>
          <div class="v num">{{ summary?.forward_days ?? '—' }}/{{ summary?.forward_days_needed ?? '—' }}</div>
          <div class="n">累计已观察 / 所需前向天数</div>
        </div>
        <div class="vc-kpi">
          <div class="k">验证通过</div>
          <div class="v num">{{ summary?.pass ?? '—' }}/{{ summary?.total ?? '—' }}</div>
          <div class="n">可检验 {{ summary?.testable ?? '—' }} · 淘汰 {{ summary?.drop ?? '—' }} · 不可检验 {{ summary?.untestable ?? '—' }}</div>
        </div>
      </div>

      <!-- 分档表 + 未来函数审计 -->
      <section class="vc-card">
        <h4>验证分档与审计</h4>
        <div class="vc-2col">
          <table class="vc-mini">
            <thead><tr><th>分档</th><th style="text-align:right">数量</th></tr></thead>
            <tbody>
              <tr v-for="row in summaryRows" :key="row.label">
                <td>{{ row.label }}</td>
                <td class="r num">{{ row.value ?? '—' }}</td>
              </tr>
            </tbody>
          </table>
          <table class="vc-mini">
            <thead><tr><th>未来函数审计</th><th style="text-align:right">结果</th></tr></thead>
            <tbody>
              <tr><td>检查项</td><td class="r num">{{ futureLeak?.total_checks ?? '—' }}</td></tr>
              <tr><td>未通过</td><td class="r num">{{ futureLeak?.failed_checks ?? '—' }}</td></tr>
              <tr>
                <td>结论</td>
                <td class="r">{{ futureLeak?.ok == null ? '—' : (futureLeak.ok ? '通过' : '未通过') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- 基准表现 -->
      <section v-if="benchmark" class="vc-card">
        <h4>基准表现（{{ benchmark.code || '—' }} · {{ benchmark.name || '—' }}）</h4>
        <div class="vc-bm">
          <div class="bm"><span class="bm-k">总收益</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.total_ret) }}</span></div>
          <div class="bm"><span class="bm-k">年化</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.ann_ret) }}</span></div>
          <div class="bm"><span class="bm-k">最大回撤</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.max_dd) }}</span></div>
          <div class="bm"><span class="bm-k">波动率</span><span class="bm-v num">{{ fmtPct(benchmark.stats?.vol) }}</span></div>
          <div class="bm"><span class="bm-k">夏普</span><span class="bm-v num">{{ fmtNum(benchmark.stats?.sharpe) }}</span></div>
          <div class="bm"><span class="bm-k">期末权益</span><span class="bm-v num">{{ fmtMoney(benchmark.stats?.final_equity) }}</span></div>
          <div class="bm"><span class="bm-k">天数</span><span class="bm-v num">{{ fmtInt(benchmark.stats?.days) }}</span></div>
        </div>
      </section>

      <!-- 低相关观察候选 -->
      <section class="vc-card">
        <h4>低相关观察候选（{{ shortlist.length }} 套）</h4>
        <div class="vc-scroll">
          <table class="vc-t">
            <thead>
              <tr><th>代码</th><th>名称</th><th style="text-align:right">评分</th><th>档位</th><th>周期</th></tr>
            </thead>
            <tbody>
              <tr v-for="(item, i) in shortlist" :key="item.id || i">
                <td class="vc-sub">{{ item.id || '—' }}</td>
                <td class="vc-nm">{{ item.name || '—' }}</td>
                <td class="r num">{{ fmtNum(item.score) }}</td>
                <td><span class="vc-tier">{{ item.group || '—' }}</span></td>
                <td>{{ item.horizon || '—' }}</td>
              </tr>
              <tr v-if="!shortlist.length">
                <td colspan="5" class="vc-empty">当前低相关观察候选池为空（0 套），不凑数。</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <p class="vc-foot">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源，静态产物回退 public/data 导出 JSON。</p>
    </template>
    <p v-else class="vc-empty-page">验证数据暂未导出，迁移完成后这里展示分档、基准、未来函数审计与观察候选。</p>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ValidationPayload, ValidationShortlistItem } from '~/types/validation'

useHead({ title: '历史验证 · AlphaScope' })

const { data: payload } = usePortalData<ValidationPayload>('validation')

const block = computed(() => payload.value?.validation || null)
const summary = computed(() => block.value?.summary || null)
const futureLeak = computed(() => block.value?.future_leak || null)
const benchmark = computed(() => block.value?.benchmark || null)
const shortlist = computed<ValidationShortlistItem[]>(() => block.value?.shortlist || [])

const reason = computed(() => {
  const raw = block.value?.reason
  return typeof raw === 'string' && raw.trim() ? raw.trim() : ''
})

const summaryRows = computed(() => {
  const s = summary.value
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
.vc-wrap { max-width: 1240px; margin: 0 auto; padding: 26px 22px 60px; }
.vc-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.vc-alert { background: var(--up-soft); border: 1px solid var(--up); color: var(--up); border-radius: var(--radius); padding: 10px 14px; font-size: 12.5px; margin: 14px 0 0; line-height: 1.6; }
.vc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.vc-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.vc-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.vc-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.vc-kpi .v-sm { font-size: 15px; line-height: 1.5; }
.vc-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.vc-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.vc-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); letter-spacing: .3px; }
.vc-2col { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }
.vc-mini { border-collapse: collapse; width: 100%; font-size: 12px; }
.vc-mini th { color: var(--muted-2); font-weight: 700; text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--line-soft); }
.vc-mini td { padding: 5px 6px; border-bottom: 1px solid var(--line-soft); color: var(--ink-2); vertical-align: top; }
.vc-mini td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }
.vc-mini tr:last-child td { border-bottom: none; }
.vc-bm { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; }
.bm { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 10px 12px; }
.bm-k { display: block; font-size: 11px; color: var(--muted-2); }
.bm-v { display: block; font-size: 15px; font-weight: 800; color: var(--ink); margin-top: 3px; }
.vc-scroll { overflow-x: auto; }
.vc-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 640px; }
.vc-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.vc-t th.r, .vc-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.vc-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.vc-t tr:last-child td { border-bottom: none; }
.vc-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.vc-sub { font-size: 11px; color: var(--muted-2); white-space: nowrap; }
.vc-tier { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); }
.vc-empty { color: var(--muted-2); }
.vc-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.vc-empty-page { color: var(--muted); padding: 30px 0; }
@media (max-width: 720px) {
  .vc-kpi .v { font-size: 17px; }
}
</style>
