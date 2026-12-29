<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>历史评分快照 · 事后对账</h1>
      <p class="tool-lead">
        每次重建站点，系统把当天的综合分与三视角分（短期博弈 / 中期波段 / 长期价值）按天存档。这里回答两个问题：一只股票的评分是不是在变；上次给了 A 档的那批股票，后来到底涨了没有。
      </p>
    </section>

    <p v-if="loading && !payload" class="tool-empty">正在加载历史快照…</p>
    <div v-else-if="error && !payload" class="tool-error">
      历史快照暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refresh">重试</button>
    </div>
    <div v-else-if="!payload || !summary" class="tool-empty">暂无历史快照数据。</div>

    <template v-else>
      <div class="tool-kpis">
        <div class="tool-kpi" style="border-top-color:#2563eb">
          <div class="k">已存快照</div>
          <div class="v num">{{ dates.length }} 天</div>
          <div class="n">{{ first?.date || '—' }} → {{ last?.date || '—' }}</div>
        </div>
        <div class="tool-kpi" style="border-top-color:#dc2626">
          <div class="k">最新快照标的数</div>
          <div class="v num">{{ last?.n ?? 0 }}</div>
          <div class="n">最新更新 {{ last?.updated_at || payload.updated_at || '—' }}</div>
        </div>
        <div class="tool-kpi" style="border-top-color:#059669">
          <div class="k">最新一日三视角均分</div>
          <div class="v num">{{ fmt(last?.avg_short) }} / {{ fmt(last?.avg_mid) }} / {{ fmt(last?.avg_long) }}</div>
          <div class="n">短期 / 中期 / 长期</div>
        </div>
      </div>

      <div v-if="dates.length < 5" class="tool-note" style="margin-bottom:14px">
        <b>样本还很少：</b>目前只有 {{ dates.length }} 天快照，对账收益仅为「{{ first?.date || '—' }} → {{ last?.date || '—' }}」这一段的涨跌，不足以做统计显著性检验；它的用途是纵向留痕。
      </div>

      <section class="tool-card">
        <h3>一、快照时间线</h3>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead>
              <tr>
                <th>日期</th><th class="r">标的数</th><th class="r">综合均分</th>
                <th class="r">短期均分</th><th class="r">中期均分</th><th class="r">长期均分</th><th>写入时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in datesDesc" :key="t.date">
                <td><b>{{ t.date }}</b></td>
                <td class="r num">{{ t.n }}</td>
                <td class="r num">{{ fmt(t.avg_overall) }}</td>
                <td class="r num">{{ fmt(t.avg_short) }}</td>
                <td class="r num">{{ fmt(t.avg_mid) }}</td>
                <td class="r num">{{ fmt(t.avg_long) }}</td>
                <td class="tool-sub">{{ t.updated_at || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="tool-card">
        <h3>二、按档位的事后对账 <span class="tool-tag">说了之后涨没涨</span></h3>
        <div v-if="!reconcile.length" class="tool-empty">只有一天快照，还没有可对账的「之后」。</div>
        <div v-for="r in reconcile" :key="r.date + r.to" class="tool-card" style="box-shadow:none;background:var(--surface-2)">
          <h4>{{ r.date }} 快照 → {{ r.to }} 现价，按当天档位分组</h4>
          <div class="tool-scroll">
            <table class="tool-table">
              <thead>
                <tr>
                  <th>档位</th>
                  <template v-for="hk in reconHorizons(r)" :key="hk">
                    <th class="r" colspan="2">{{ HZ[hk]?.name }}（收益 / 只数）</th>
                  </template>
                </tr>
              </thead>
              <tbody>
                <tr v-for="g in GRADES" :key="g">
                  <td><span class="tool-tag" :class="gradeClass(g)">{{ g }}</span></td>
                  <template v-for="hk in reconHorizons(r)" :key="hk">
                    <td class="r num" :class="chgClass(bucketOf(r, hk, g)?.avg_ret)">{{ pct(bucketOf(r, hk, g)?.avg_ret) }}</td>
                    <td class="r num">{{ bucketOf(r, hk, g)?.n ?? 0 }}</td>
                  </template>
                </tr>
                <tr>
                  <td class="tool-sub">A−D 组差</td>
                  <template v-for="hk in reconHorizons(r)" :key="hk">
                    <td class="r num" colspan="2" :class="chgClass(r.horizons?.[hk]?.spread_ad)"><b>{{ pct(r.horizons?.[hk]?.spread_ad) }}</b></td>
                  </template>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section class="tool-card">
        <h3>三、评分变迁 <span class="tool-tag">最新 vs 上一快照</span></h3>
        <div v-if="!movers?.deltas?.length && !movers?.up?.length && !movers?.down?.length" class="tool-empty">需要至少两天快照才能比较评分变化。</div>
        <div v-else class="tool-grid2">
          <div>
            <h4>短期分上升最多（{{ movers.prev }} → {{ movers.date }}）</h4>
            <div class="tool-scroll">
              <table class="tool-table">
                <thead><tr><th>标的</th><th class="r">短期分</th><th class="r">Δ短期</th><th class="r">Δ中期</th><th class="r">Δ长期</th></tr></thead>
                <tbody>
                  <tr v-for="row in movers.up || []" :key="row.symbol">
                    <td><a class="tool-link" :href="href(row.report_href)">{{ row.name || row.symbol }}</a><div class="tool-sub">{{ row.symbol }} · {{ row.market }}</div></td>
                    <td class="r num">{{ fmt(row.h_short) }}</td>
                    <td class="r num" :class="chgClass(row.d_short)">{{ signed(row.d_short) }}</td>
                    <td class="r num" :class="chgClass(row.d_mid)">{{ signed(row.d_mid) }}</td>
                    <td class="r num" :class="chgClass(row.d_long)">{{ signed(row.d_long) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          <div>
            <h4>短期分下降最多（{{ movers.prev }} → {{ movers.date }}）</h4>
            <div class="tool-scroll">
              <table class="tool-table">
                <thead><tr><th>标的</th><th class="r">短期分</th><th class="r">Δ短期</th><th class="r">Δ中期</th><th class="r">Δ长期</th></tr></thead>
                <tbody>
                  <tr v-for="row in movers.down || []" :key="row.symbol">
                    <td><a class="tool-link" :href="href(row.report_href)">{{ row.name || row.symbol }}</a><div class="tool-sub">{{ row.symbol }} · {{ row.market }}</div></td>
                    <td class="r num">{{ fmt(row.h_short) }}</td>
                    <td class="r num" :class="chgClass(row.d_short)">{{ signed(row.d_short) }}</td>
                    <td class="r num" :class="chgClass(row.d_mid)">{{ signed(row.d_mid) }}</td>
                    <td class="r num" :class="chgClass(row.d_long)">{{ signed(row.d_long) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 数据来自每日评分快照 · 更新于 {{ payload.updated_at || '—' }} · 不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'

useHead({ title: '历史复盘 · AlphaScope' })

interface HistoryDate { date: string; n: number; avg_overall?: number; avg_short?: number; avg_mid?: number; avg_long?: number; updated_at?: string }
interface Bucket { grade: string; avg_ret?: number; n?: number }
interface ReconHorizon { buckets?: Bucket[]; spread_ad?: number }
interface Reconcile { date: string; to: string; horizons?: Record<string, ReconHorizon> }
interface Mover { symbol?: string; name?: string; market?: string; report_href?: string; h_short?: number; d_short?: number; d_mid?: number; d_long?: number }
interface Summary { dates?: HistoryDate[]; reconcile?: Reconcile[]; movers?: { prev?: string; date?: string; up?: Mover[]; down?: Mover[]; deltas?: unknown[] } }
interface HistoryPayload { updated_at?: string; summary?: Summary }

const GRADES = ['A', 'B', 'C', 'D']
const HZ: Record<string, { name: string }> = { short: { name: '短期博弈' }, mid: { name: '中期波段' }, long: { name: '长期价值' } }

const { data: payload, error, loading, refresh } = usePortalData<HistoryPayload>('history')
const summary = computed(() => payload.value?.summary || null)
const dates = computed(() => summary.value?.dates || [])
const datesDesc = computed(() => [...dates.value].reverse())
const first = computed(() => dates.value[0] || null)
const last = computed(() => dates.value[dates.value.length - 1] || null)
const reconcile = computed(() => summary.value?.reconcile || [])
const movers = computed(() => summary.value?.movers || {})

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

function reconHorizons(r: Reconcile): string[] {
  return ['short', 'mid', 'long'].filter((k) => r.horizons && k in r.horizons)
}
function bucketOf(r: Reconcile, hk: string, grade: string): Bucket | undefined {
  return (r.horizons?.[hk]?.buckets || []).find((b) => b.grade === grade)
}
function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function signed(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(1)}` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function gradeClass(g: string) { return g === 'A' ? 'ok' : g === 'B' ? 'brand' : g === 'C' ? 'warn' : 'bad' }
</script>