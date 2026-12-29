<template>
  <main class="pt-wrap">
    <template v-if="payload">
      <p class="pt-lead">
        纸面交易跟踪各策略的历史回测与前向模拟概况；每套策略独立核算，不合并总收益。历史指标为样本外规则化结果，不构成收益承诺。
        <span class="muted">截至 {{ payload.asof || '—' }} · 生成于 {{ payload.generated_at || '—' }}</span>
      </p>
      <div class="pt-live-banner">
        <div>
          <b>想看实时变化？</b>
          <span>量化交易台按策略分开展示回测指标与实时收益，交易时段每 5 秒刷新各策略账户持仓与盘口。</span>
        </div>
        <a class="tool-btn primary sm" :href="realtimeHref">进入量化交易台 →</a>
      </div>

      <div v-if="payload.degraded" class="pt-warn">
        <b>部分数据降级：</b>本次汇总存在缺失或不可用模块，下列指标请结合标注谨慎解读。
      </div>

      <!-- 顶部 KPI：策略维度，不展示跨策略合计权益/收益 -->
      <div class="pt-kpis">
        <div class="pt-kpi">
          <div class="k">策略数</div>
          <div class="v num">{{ liveSummary?.strategy_count ?? strategies.length }}</div>
          <div class="n">有历史回测 {{ liveSummary?.history_backtest_count ?? '—' }} · 仅前向 {{ liveSummary?.forward_only_count ?? '—' }}</div>
        </div>
        <div class="pt-kpi">
          <div class="k">历史回测窗口</div>
          <div class="v v-sm num">{{ window?.start || '—' }} ~ {{ window?.end || '—' }}</div>
          <div class="n">{{ window?.trading_days ?? '—' }} 个交易日 · 每套策略独立对比</div>
        </div>
        <div class="pt-kpi">
          <div class="k">回测基准 · {{ benchmark?.name || '沪深300ETF' }}</div>
          <div class="v num" :class="clsOf(benchmark?.metrics?.total_ret)">{{ fmtPct(benchmark?.metrics?.total_ret) }}</div>
          <div class="n">
            年化 {{ fmtPct(benchmark?.metrics?.ann_ret) }} · 最大回撤 {{ fmtPct(benchmark?.metrics?.max_dd) }} · 夏普 {{ fmtNum(benchmark?.metrics?.sharpe) }}
          </div>
        </div>
        <div class="pt-kpi">
          <div class="k">日线纸面待挂单</div>
          <div class="v num">{{ liveSummary?.pending_orders ?? '—' }}</div>
          <div class="n">快照日 {{ liveSummary?.last_update_date || payload.asof || '—' }} · 日线口径，实时盘请进交易台</div>
        </div>
      </div>

      <!-- 基准表现 -->
      <section v-if="benchmark" class="pt-card">
        <h4>基准表现（{{ benchmark.code || '—' }} · {{ benchmark.name || '—' }}）</h4>
        <div class="pt-bm">
          <div class="bm"><span class="bm-k">总收益</span><span class="bm-v num" :class="clsOf(benchmark.metrics?.total_ret)">{{ fmtPct(benchmark.metrics?.total_ret) }}</span></div>
          <div class="bm"><span class="bm-k">年化</span><span class="bm-v num" :class="clsOf(benchmark.metrics?.ann_ret)">{{ fmtPct(benchmark.metrics?.ann_ret) }}</span></div>
          <div class="bm"><span class="bm-k">最大回撤</span><span class="bm-v num" :class="clsOf(benchmark.metrics?.max_dd)">{{ fmtPct(benchmark.metrics?.max_dd) }}</span></div>
          <div class="bm"><span class="bm-k">波动率</span><span class="bm-v num">{{ fmtPct(benchmark.metrics?.vol) }}</span></div>
          <div class="bm"><span class="bm-k">夏普</span><span class="bm-v num">{{ fmtNum(benchmark.metrics?.sharpe) }}</span></div>
          <div class="bm"><span class="bm-k">期末权益</span><span class="bm-v num">{{ fmtMoney(benchmark.metrics?.final_equity) }}</span></div>
          <div class="bm"><span class="bm-k">天数</span><span class="bm-v num">{{ fmtInt(benchmark.metrics?.days) }}</span></div>
        </div>
      </section>

      <!-- 策略表 -->
      <section class="pt-card">
        <h4>策略明细（{{ strategies.length }} 条）</h4>
        <div class="tool-ctl">
          <input v-model="q" class="tool-input" type="search" placeholder="搜索策略名、标签或分组" />
          <select v-model="group" class="tool-select">
            <option value="">全部分组</option>
            <option v-for="g in groups" :key="g" :value="g">{{ g }}</option>
          </select>
          <select v-model="kind" class="tool-select">
            <option value="">全部类型</option>
            <option value="history">有历史回测</option>
            <option value="forward">仅前向</option>
          </select>
          <span class="tool-cnt">命中 <b>{{ filtered.length }}</b> / {{ strategies.length }} 条</span>
        </div>
        <div class="pt-scroll">
          <table class="pt-t">
            <thead>
              <tr>
                <th>策略</th><th>分组</th><th>期限</th>
                <th style="text-align:right">历史收益</th><th style="text-align:right">年化</th><th style="text-align:right">最大回撤</th>
                <th style="text-align:right">夏普</th><th style="text-align:right">胜率</th><th style="text-align:right">交易笔数</th>
                <th style="text-align:right">日线跟踪累计</th><th style="text-align:right">日线跟踪权益</th><th style="text-align:right">持仓</th><th style="text-align:right">挂单</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(s, i) in paged" :key="s.id || s.name || i">
                <td>
                  <div class="pt-nm">{{ s.name }}</div>
                  <div class="pt-sub">{{ s.tag || '—' }}</div>
                </td>
                <td class="pt-grp">{{ s.group || '—' }}</td>
                <td>{{ s.horizon || '—' }}</td>
                <td class="r num"><span :class="clsOf(s.history?.total_ret)">{{ fmtPct(s.history?.total_ret) }}</span></td>
                <td class="r num"><span :class="clsOf(s.history?.ann_ret)">{{ fmtPct(s.history?.ann_ret) }}</span></td>
                <td class="r num"><span :class="clsOf(s.history?.max_dd)">{{ fmtPct(s.history?.max_dd) }}</span></td>
                <td class="r num">{{ fmtNum(s.history?.sharpe) }}</td>
                <td class="r num">{{ fmtPct(s.history?.win_rate, 1, false) }}</td>
                <td class="r num">{{ fmtInt(s.history?.trades) }}</td>
                <td class="r num"><span :class="clsOf(s.live?.total_ret)">{{ fmtPct(s.live?.total_ret) }}</span></td>
                <td class="r num">{{ fmtMoney(s.live?.equity) }}</td>
                <td class="r num">{{ fmtInt(s.live?.positions) }}</td>
                <td class="r num">{{ fmtInt(s.live?.pending_orders) }}</td>
                <td>
                  <a v-if="s.id" class="pt-cta" :href="accountHref(s.id)">交易台 →</a>
                  <span v-else class="muted">—</span>
                </td>
              </tr>
              <tr v-if="!paged.length"><td colspan="14" class="pt-empty">没有符合条件的策略</td></tr>
            </tbody>
          </table>
        </div>
        <div class="tool-pager">
          <button class="tool-btn sm" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ pages }} 页</span>
          <button class="tool-btn sm" type="button" :disabled="page >= pages" @click="page += 1">下一页</button>
          <span>每页 {{ PAGE_SIZE }} 条</span>
        </div>
        <p class="pt-note muted">
          「历史收益 / 年化 / 最大回撤 / 夏普 / 胜率」为近一年日线回测；「日线跟踪」为纸面交易模块按日线收盘更新的独立账户，与量化交易台的实时模拟盘分开核算，二者不要混用。
          「仅前向」策略缺少历史回测窗口，历史指标列以「—」占位。
        </p>
      </section>

      <p class="pt-foot">页面由 Nuxt 4 静态生成 · 数据契约与后端 /api/v1 同源，静态产物回退 public/data 导出 JSON。</p>
    </template>
    <p v-else class="pt-empty-page">纸面交易数据暂未导出，迁移完成后这里展示策略明细与基准对照。</p>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PaperTradingPayload } from '~/types/portal'
import { clsOf, fmtInt, fmtMoney, fmtNum, fmtPct } from '~/utils/quant'

useHead({ title: '纸面交易 · AlphaScope' })

const { data: payload } = usePortalData<PaperTradingPayload>('paper-trading')

const liveSummary = computed(() => payload.value?.live_summary || null)
const window = computed(() => payload.value?.window || null)
const benchmark = computed(() => payload.value?.benchmark || null)
const strategies = computed(() => payload.value?.strategies || [])

const PAGE_SIZE = 15
const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const rtBase = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const realtimeHref = `${rtBase}realtime-paper`
function accountHref(id: string): string {
  return `${realtimeHref}?tab=terminal&account=${encodeURIComponent(id)}`
}

const q = ref('')
const group = ref('')
const kind = ref('')
const page = ref(1)
const groups = computed(() => {
  const out: string[] = []
  for (const s of strategies.value) {
    const g = (s as any).group || '未分组'
    if (!out.includes(g)) out.push(g)
  }
  return out
})
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return strategies.value.filter((s: any) => {
    const g = s.group || '未分组'
    if (group.value && g !== group.value) return false
    if (kind.value === 'history' && !s.history_available) return false
    if (kind.value === 'forward' && !s.forward_only) return false
    if (kw && !`${s.name || ''} ${s.id || ''} ${s.tag || ''} ${g} ${s.horizon || ''}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
watch([q, group, kind], () => { page.value = 1 })
watch(pages, (n) => { if (page.value > n) page.value = n })
const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))
</script>

<style scoped>
.pt-wrap { max-width: 1240px; margin: 0 auto; padding: 26px 22px 60px; }
.pt-wrap .up { color: var(--up) !important; }
.pt-wrap .down { color: var(--down) !important; }
.pt-wrap .flat { color: var(--muted) !important; }
.pt-kpi .v-sm { font-size: 14px; line-height: 1.45; }
.pt-cta { display: inline-block; font-size: 11.5px; font-weight: 800; color: var(--brand); white-space: nowrap; }
.pt-cta:hover { text-decoration: underline; }
.pt-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 1000px; }
.pt-live-banner { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin: 12px 0 2px; padding: 11px 14px; border-radius: 12px; background: var(--brand-soft); border: 1px solid var(--brand); font-size: 12.5px; line-height: 1.6; color: var(--ink-2); }
.pt-live-banner div { display: flex; flex-direction: column; gap: 2px; }
.pt-live-banner b { color: var(--ink); }
.pt-live-banner span { color: var(--muted); font-size: 12px; }
.pt-warn { background: var(--status-warn-soft); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, transparent); border-radius: 12px; padding: 12px 16px; font-size: 12.5px; line-height: 1.75; color: var(--status-warn); margin: 14px 0 4px; }
.pt-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin: 18px 0 6px; }
.pt-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); }
.pt-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.pt-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.pt-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.pt-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px 16px; box-shadow: var(--shadow); margin-top: 14px; }
.pt-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); letter-spacing: .3px; }
.pt-bm { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; }
.bm { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 10px 12px; }
.bm-k { display: block; font-size: 11px; color: var(--muted-2); }
.bm-v { display: block; font-size: 15px; font-weight: 800; color: var(--ink); margin-top: 3px; }
.pt-scroll { overflow-x: auto; }
.pt-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 1120px; }
.pt-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.pt-t th.r, .pt-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.pt-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.pt-t tr:last-child td { border-bottom: none; }
.pt-nm { font-weight: 800; color: var(--ink); white-space: nowrap; }
.pt-sub { font-size: 11px; color: var(--muted-2); margin-top: 3px; white-space: nowrap; }
.pt-grp { font-size: 11.5px; color: var(--ink-2); white-space: nowrap; }
.pt-empty { color: var(--muted-2); }
.pt-note { font-size: 11.5px; margin: 10px 0 0; }
.pt-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.pt-empty-page { color: var(--muted); padding: 30px 0; }
@media (max-width: 720px) {
  .pt-kpi .v { font-size: 17px; }
}
</style>
