<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>同花顺免费数据 · 研报 / 快讯 / 问财</h1>
      <p class="tool-lead">
        通过公开只读接口留存的研究参考：券商研报摘要、盘中快讯与问财条件选股快照。数据来自开源社区适配，不是同花顺官方付费接口，也可能限频或失效，仅用于研究参考。
        <span class="muted">快照更新于 {{ data?.updated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载同花顺数据…</p>
    <div v-else-if="error && !data" class="tool-error">
      同花顺数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="reload">重试</button>
    </div>

    <template v-else-if="data">
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">研报摘要</div><div class="v num">{{ data.reports?.length || 0 }}</div><div class="n">覆盖 {{ data.stocks?.length || 0 }} 只标的</div></div>
        <div class="tool-kpi"><div class="k">盘中快讯</div><div class="v num">{{ data.news?.length || 0 }}</div><div class="n">最新 {{ news[0]?.time || '—' }}</div></div>
        <div class="tool-kpi"><div class="k">问财条件</div><div class="v num">{{ data.wencai?.length || 0 }}</div><div class="n">{{ data.wencai?.[0]?.query || '—' }}</div></div>
        <div class="tool-kpi"><div class="k">数据来源</div><div class="v" style="font-size:12.5px;font-weight:700">{{ data.source || '公开只读接口' }}</div><div class="n">{{ data.source_note }}</div></div>
      </div>

      <div class="tool-ctl th-tabs">
        <button type="button" class="tool-btn" :class="{ primary: tab === 'reports' }" @click="tab = 'reports'">研报摘要 ({{ data.reports?.length || 0 }})</button>
        <button type="button" class="tool-btn" :class="{ primary: tab === 'news' }" @click="tab = 'news'">盘中快讯 ({{ data.news?.length || 0 }})</button>
        <button type="button" class="tool-btn" :class="{ primary: tab === 'wencai' }" @click="tab = 'wencai'">问财选股 ({{ data.wencai?.length || 0 }})</button>
      </div>

      <template v-if="tab === 'reports'">
        <section class="tool-card">
          <div class="tool-ctl">
            <input v-model="reportQ" class="tool-input" type="search" placeholder="搜索股票 / 标题 / 机构 / 研究员 / 摘要" />
            <select v-model="reportCode" class="tool-select" style="max-width:220px">
              <option value="">全部标的</option>
              <option v-for="s in data.stocks || []" :key="s.code" :value="s.code">{{ s.code }} {{ s.name }}（{{ s.report_count }}）</option>
            </select>
            <select v-model="reportRating" class="tool-select">
              <option value="">全部评级</option>
              <option v-for="r in reportRatings" :key="r" :value="r">{{ r }}</option>
            </select>
            <span class="tool-cnt">匹配 <b>{{ filteredReports.length }}</b> 篇</span>
          </div>
          <div class="th-list">
            <article v-for="r in pagedReports" :key="r.item_id || r.url" class="th-report">
              <div class="th-report-head">
                <a :href="r.url" target="_blank" rel="noopener" class="tool-link" style="font-size:13.5px">{{ r.title || '（无标题）' }}</a>
                <span class="tool-tag brand">{{ r.rating || '未评级' }}</span>
              </div>
              <div class="tool-sub" style="margin-top:3px">
                <b>{{ r.name }}</b> <span class="num">{{ r.code }}</span> · {{ r.org }} · {{ r.researcher || '—' }} · {{ r.date }}
                <span v-if="r.rating_change"> · {{ r.rating_change }}</span>
              </div>
              <p class="th-abstract">{{ r.abstract || '（暂无摘要）' }}</p>
              <div v-if="r.eps || r.price" class="tool-sub">盈利预测：{{ r.eps || '—' }} <span v-if="r.price"> · 价格 {{ r.price }}</span></div>
            </article>
            <div v-if="!pagedReports.length" class="tool-empty">没有匹配的研报</div>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="reportPage <= 1" @click="reportPage -= 1">上一页</button>
            <span class="num">第 {{ reportPage }} / {{ reportPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="reportPage >= reportPages" @click="reportPage += 1">下一页</button>
            <span>每页 20 篇</span>
          </div>
        </section>
      </template>

      <template v-else-if="tab === 'news'">
        <section class="tool-card">
          <div class="tool-ctl">
            <input v-model="newsQ" class="tool-input" type="search" placeholder="搜索快讯标题 / 内容" />
            <span class="tool-cnt">匹配 <b>{{ filteredNews.length }}</b> 条</span>
          </div>
          <div class="th-news">
            <div v-for="n in filteredNews" :key="n.id || n.url" class="th-news-item">
              <span class="th-time num">{{ n.time }}</span>
              <div>
                <a :href="n.url" target="_blank" rel="noopener" class="tool-link">{{ n.title }}</a>
                <div class="tool-sub" style="margin-top:2px">{{ n.digest }}</div>
              </div>
            </div>
            <div v-if="!filteredNews.length" class="tool-empty">没有匹配的快讯</div>
          </div>
        </section>
      </template>

      <template v-else>
        <section v-for="(w, wi) in data.wencai || []" :key="wi" class="tool-card">
          <h3>问财条件：{{ w.query }} <span class="tool-sub">{{ w.rows?.length || 0 }} 条结果</span></h3>
          <div class="tool-ctl">
            <input v-model="wencaiQ" class="tool-input" type="search" placeholder="筛选代码 / 名称" />
          </div>
          <div class="tool-scroll" style="max-height:520px">
            <table class="tool-table">
              <thead>
                <tr><th>#</th><th>标的</th><th>市场</th><th class="r">现价</th><th class="r">涨跌幅%</th><th v-for="(f, i) in w.fields || []" :key="i" class="r">{{ f }}</th></tr>
              </thead>
              <tbody>
                <tr v-for="(row, ri) in filterWencai(w.rows || [])" :key="row.code">
                  <td class="num tool-sub">{{ ri + 1 }}</td>
                  <td><b>{{ row.name }}</b> <span class="tool-sub num">{{ row.code }}</span></td>
                  <td class="tool-sub">{{ row.market || '—' }}</td>
                  <td class="r num">{{ fmt(row.price, 2) }}</td>
                  <td class="r num" :class="chgClass(row.pct)">{{ pct(row.pct) }}</td>
                  <td v-for="(v, vi) in row.values || []" :key="vi" class="r num">{{ fmt(v, 3) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <div v-if="!(data.wencai || []).length" class="tool-empty">暂无问财快照</div>
      </template>

      <div class="tool-note" style="margin-top:12px">
        来源说明：{{ data.source }}。{{ data.source_note }} 研报评级只是原文摘录，不代表本系统推荐；问财条件为预置示例，不是实时选股建议。
      </div>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

useHead({ title: '同花顺数据 · AlphaScope' })

interface Report { code?: string; name?: string; item_id?: string; date?: string; title?: string; url?: string; abstract?: string; org?: string; researcher?: string; rating?: string; rating_change?: string; eps?: string; price?: string }
interface News { id?: string; time?: string; title?: string; digest?: string; url?: string }
interface Wencai { query?: string; fields?: string[]; rows?: Array<{ code?: string; name?: string; market?: string; price?: number; pct?: number; values?: number[] }> }
interface Payload { updated_at?: string; source?: string; source_note?: string; stocks?: Array<{ code: string; name: string; report_count: number }>; reports?: Report[]; news?: News[]; wencai?: Wencai[] }

const { data, error, loading, reload } = useClientJson<Payload>('ths-data.json')
const tab = ref<'reports' | 'news' | 'wencai'>('reports')

const reportQ = ref('')
const reportCode = ref('')
const reportRating = ref('')
const reportPage = ref(1)
const news = computed(() => data.value?.news || [])
const reports = computed(() => data.value?.reports || [])
const reportRatings = computed(() => Array.from(new Set(reports.value.map((r) => r.rating).filter(Boolean))).sort() as string[])
watch([reportQ, reportCode, reportRating], () => { reportPage.value = 1 })
const filteredReports = computed(() => {
  const kw = reportQ.value.trim().toLowerCase()
  return reports.value.filter((r) => {
    if (reportCode.value && r.code !== reportCode.value) return false
    if (reportRating.value && r.rating !== reportRating.value) return false
    if (!kw) return true
    return `${r.code || ''} ${r.name || ''} ${r.org || ''} ${r.title || ''} ${r.abstract || ''} ${r.researcher || ''} ${r.rating || ''}`.toLowerCase().includes(kw)
  })
})
const reportPages = computed(() => Math.max(1, Math.ceil(filteredReports.value.length / 20)))
watch(reportPages, (n) => { if (reportPage.value > n) reportPage.value = n })
const pagedReports = computed(() => filteredReports.value.slice((reportPage.value - 1) * 20, reportPage.value * 20))

const newsQ = ref('')
const filteredNews = computed(() => {
  const kw = newsQ.value.trim().toLowerCase()
  return news.value.filter((n) => !kw || `${n.title || ''} ${n.digest || ''} ${n.time || ''}`.toLowerCase().includes(kw))
})
const wencaiQ = ref('')
function filterWencai(rows: Array<{ code?: string; name?: string; market?: string; price?: number; pct?: number; values?: number[] }>) {
  const kw = wencaiQ.value.trim().toLowerCase()
  return rows.filter((r) => !kw || `${r.code || ''} ${r.name || ''}`.toLowerCase().includes(kw))
}
function fmt(v?: number | null, d = 2) { return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
</script>

<style scoped>
.th-tabs { margin: 4px 0 12px; }
.th-list { display: flex; flex-direction: column; gap: 10px; }
.th-report { border: 1px solid var(--line-soft); border-radius: 11px; padding: 11px 12px; background: var(--surface-2); }
.th-report-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; flex-wrap: wrap; }
.th-abstract { margin: 7px 0 5px; font-size: 12.5px; line-height: 1.75; color: var(--ink-2); }
.th-news { display: flex; flex-direction: column; }
.th-news-item { display: grid; grid-template-columns: 58px minmax(0, 1fr); gap: 10px; padding: 10px 2px; border-bottom: 1px dashed var(--line-soft); font-size: 12.5px; }
.th-news-item:last-child { border-bottom: none; }
.th-time { color: var(--brand); font-weight: 800; font-size: 12px; }
</style>