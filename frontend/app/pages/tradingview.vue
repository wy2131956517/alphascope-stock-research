<template>
  <main class="tool-wrap tv-page">
    <section class="tool-hero">
      <h1>TradingView 信号账本</h1>
      <p class="tool-lead">
        接收 TradingView Webhook 警报并幂等留存，按次日开盘价保守评估 T+5 / T+20 表现。只记录与复盘，不连接券商、不改写模拟盘、不自动下单。
      </p>
    </section>

    <div v-if="apiError" class="tv-notice">
      <b>当前未连接本机后端接口：</b>{{ apiError }}
      <span>请在运行门户的电脑上双击 <code>打开本地门户.bat</code>，并通过 <code>http://127.0.0.1:8000/portal/tradingview</code> 打开本页即可查看实时信号与评估。</span>
    </div>

    <section class="tv-kpis">
      <div class="tv-kpi">
        <span>最近记录数</span>
        <b class="num">{{ stats.total_recent }}</b>
      </div>
      <div class="tv-kpi">
        <span>买入信号</span>
        <b class="num up">{{ stats.by_action.buy || 0 }}</b>
      </div>
      <div class="tv-kpi">
        <span>卖出 / 减仓</span>
        <b class="num down">{{ stats.by_action.sell || 0 }}</b>
      </div>
      <div class="tv-kpi">
        <span>清仓 / 平仓</span>
        <b class="num">{{ stats.by_action.close || 0 }}</b>
      </div>
      <div class="tv-kpi">
        <span>最近接收时间</span>
        <b class="num tv-sm">{{ stats.last_received_at || '暂无' }}</b>
      </div>
    </section>

    <section class="tool-card">
      <div class="tv-head">
        <h3>Webhook 接入配置</h3>
        <span class="tool-tag">{{ setup?.paper_execution_enabled ? '已启用模拟' : '仅记账 · 不下单' }}</span>
      </div>
      <div v-if="setup" class="tv-setup">
        <div class="tv-url-row">
          <code>{{ setup.example_local_url }}</code>
          <button class="tv-btn primary" @click="copyText(setup.example_local_url, '已复制本机 Webhook 地址')">复制地址</button>
        </div>
        <p class="tool-sub">{{ setup.public_url_note }}（公网入口可运行 <code>scripts/start_tradingview_webhook.ps1</code> 配合 Cloudflare Tunnel 使用）</p>
      </div>
      <p v-else class="tool-sub">
        连接本地服务后将自动显示带本机令牌的 Webhook 地址；也可参考仓库 <code>integrations/tradingview/README.md</code>。
      </p>
      <div class="tv-tpl-row">
        <span class="tool-sub">常用警报消息体模板：</span>
        <button class="tv-btn" @click="copyText(TPL_STRATEGY, '已复制策略警报模板')">策略单 JSON</button>
        <button class="tv-btn" @click="copyText(TPL_BUY, '已复制指标买入模板')">指标买入 JSON</button>
        <button class="tv-btn" @click="copyText(TPL_SELL, '已复制指标卖出模板')">指标卖出 JSON</button>
        <span v-if="copyMsg" class="tv-copy-msg">{{ copyMsg }}</span>
      </div>
    </section>

    <section class="tool-card">
      <div class="tv-head">
        <h3>信号明细</h3>
        <div class="tv-controls">
          <select v-model="actionFilter" class="tv-select" @change="loadSignals()">
            <option value="">全部方向</option>
            <option value="buy">买入 (buy)</option>
            <option value="sell">卖出 (sell)</option>
            <option value="close">清仓 (close)</option>
          </select>
          <input v-model.trim="codeFilter" class="tv-input" placeholder="代码筛选（如 600519）" @keyup.enter="loadSignals()" />
          <button class="tv-btn" :disabled="loadingSignals" @click="loadSignals()">{{ loadingSignals ? '刷新中…' : '刷新信号' }}</button>
          <a v-if="!apiError" class="tv-btn" :href="exportCsvUrl" target="_blank" rel="noreferrer">导出 CSV</a>
        </div>
      </div>

      <div v-if="signals.length" class="tv-table-wrap">
        <table class="tv-table">
          <thead>
            <tr>
              <th>接收时间</th>
              <th>标的</th>
              <th>方向</th>
              <th class="r">价格</th>
              <th>策略 / 周期</th>
              <th>K 线时间</th>
              <th>摘要</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in signals" :key="s.id">
              <td class="num">{{ s.received_at }}</td>
              <td class="num"><b>{{ s.code || s.symbol }}</b> <span class="tool-sub">{{ s.market }}</span></td>
              <td><span class="tv-pill" :class="s.action">{{ actionLabel(s.action) }}</span></td>
              <td class="r num">{{ s.price ?? '—' }}</td>
              <td>{{ s.strategy || '—' }} <span class="tool-sub">{{ s.timeframe }}</span></td>
              <td class="num">{{ s.bar_time || '—' }}</td>
              <td class="tv-msg">{{ s.message || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="tool-sub" style="margin-top:8px">暂无信号记录。配置 TradingView Webhook 后，收到的警报会自动出现在这里。</p>
    </section>

    <section class="tool-card">
      <div class="tv-head">
        <h3>保守前向评估 <span class="tool-sub">信号日后首根日 K 开盘成交 · 含交易成本</span></h3>
        <button class="tv-btn primary" :disabled="loadingEval || !!apiError" @click="loadEvaluation(true)">
          {{ loadingEval ? '计算中…' : '刷新前向评估' }}
        </button>
      </div>

      <div v-if="evaluation?.groups?.length" class="tv-table-wrap">
        <table class="tv-table">
          <thead>
            <tr>
              <th>方向</th>
              <th>策略</th>
              <th>周期</th>
              <th class="r">样本数</th>
              <th>可信状态</th>
              <th class="r">T+5 均收益</th>
              <th class="r">T+5 胜率</th>
              <th class="r">T+20 均收益</th>
              <th class="r">T+20 胜率</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="g in evaluation.groups" :key="`${g.action}-${g.strategy}-${g.timeframe}`">
              <td><span class="tv-pill" :class="g.action">{{ actionLabel(g.action) }}</span></td>
              <td>{{ g.strategy }}</td>
              <td>{{ g.timeframe }}</td>
              <td class="r num">{{ g.n }}</td>
              <td>{{ g.sample_status }}</td>
              <td class="r num" :class="retClass(g.h5_avg_pct)">{{ fmtPct(g.h5_avg_pct) }}</td>
              <td class="r num">{{ g.h5_win_rate_pct === null ? '—' : `${g.h5_win_rate_pct}%` }}</td>
              <td class="r num" :class="retClass(g.h20_avg_pct)">{{ fmtPct(g.h20_avg_pct) }}</td>
              <td class="r num">{{ g.h20_win_rate_pct === null ? '—' : `${g.h20_win_rate_pct}%` }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="tool-sub" style="margin-top:8px">{{ evaluation?.note || '积累 A 股信号与后续交易日行情后，可点击「刷新前向评估」生成统计。' }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

useHead({ title: 'TradingView 信号账本 · AlphaScope' })

interface SignalRow {
  id: string
  received_at: string
  symbol: string
  code: string
  market: string
  action: string
  price: number | null
  strategy: string
  timeframe: string
  bar_time: string
  message: string
}

interface EvalGroup {
  action: string
  strategy: string
  timeframe: string
  n: number
  sample_status: string
  h5_avg_pct: number | null
  h5_win_rate_pct: number | null
  h20_avg_pct: number | null
  h20_win_rate_pct: number | null
}

interface EvaluationPayload {
  evaluated_signals: number
  groups: EvalGroup[]
  note?: string
}

interface SetupPayload {
  example_local_url: string
  public_url_note: string
  paper_execution_enabled: boolean
}

const runtimeConfig = useRuntimeConfig()
const configuredBase = String(runtimeConfig.public.apiBase || '').replace(/\/+$/, '')
const apiBase = configuredBase || '/api/v1'

const apiError = ref('')
const setup = ref<SetupPayload | null>(null)
const signals = ref<SignalRow[]>([])
const stats = ref<{ total_recent: number; by_action: Record<string, number>; last_received_at: string }>({
  total_recent: 0,
  by_action: {},
  last_received_at: '',
})
const evaluation = ref<EvaluationPayload | null>(null)
const actionFilter = ref('')
const codeFilter = ref('')
const loadingSignals = ref(false)
const loadingEval = ref(false)
const copyMsg = ref('')

const TPL_STRATEGY = JSON.stringify({
  ticker: '{{ticker}}',
  action: '{{strategy.order.action}}',
  price: '{{strategy.order.price}}',
  qty: '{{strategy.order.contracts}}',
  strategy: 'tv_strategy',
  timeframe: '{{interval}}',
  bar_time: '{{time}}',
  message: '{{strategy.order.comment}}',
}, null, 2)

const TPL_BUY = JSON.stringify({
  ticker: '{{ticker}}',
  action: 'buy',
  price: '{{close}}',
  strategy: 'tv_indicator',
  timeframe: '{{interval}}',
  bar_time: '{{time}}',
  message: '买入信号 {{ticker}} @ {{close}}',
}, null, 2)

const TPL_SELL = JSON.stringify({
  ticker: '{{ticker}}',
  action: 'sell',
  price: '{{close}}',
  strategy: 'tv_indicator',
  timeframe: '{{interval}}',
  bar_time: '{{time}}',
  message: '卖出信号 {{ticker}} @ {{close}}',
}, null, 2)

const exportCsvUrl = computed(() => {
  const qs = new URLSearchParams({ limit: '1000' })
  if (actionFilter.value) qs.set('action', actionFilter.value)
  if (codeFilter.value) qs.set('code', codeFilter.value)
  return `${apiBase}/integrations/tradingview/export.csv?${qs.toString()}`
})

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(`${apiBase}${path}`, { headers: { accept: 'application/json' } })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`)
  return data as T
}

function actionLabel(action: string): string {
  if (action === 'buy') return '买入'
  if (action === 'sell') return '卖出'
  if (action === 'close') return '清仓'
  return action || '未知'
}

function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}%`
}

function retClass(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return ''
  return v > 0 ? 'up' : 'down'
}

async function copyText(text: string, label: string) {
  try {
    await navigator.clipboard.writeText(text)
    copyMsg.value = label
    setTimeout(() => { copyMsg.value = '' }, 2400)
  } catch {
    copyMsg.value = '浏览器限制剪贴板，请手动复制'
  }
}

async function loadSignals() {
  loadingSignals.value = true
  try {
    const qs = new URLSearchParams({ limit: '100' })
    if (actionFilter.value) qs.set('action', actionFilter.value)
    if (codeFilter.value) qs.set('code', codeFilter.value)
    const data = await fetchJson<{ signals: SignalRow[]; stats: typeof stats.value }>(
      `/integrations/tradingview/signals?${qs.toString()}`,
    )
    signals.value = data.signals || []
    if (data.stats) stats.value = data.stats
    apiError.value = ''
  } catch (e: any) {
    apiError.value = e?.message || '无法连接本机接口'
  } finally {
    loadingSignals.value = false
  }
}

async function loadEvaluation(refresh = false) {
  loadingEval.value = true
  try {
    evaluation.value = await fetchJson<EvaluationPayload>(
      `/integrations/tradingview/evaluation?refresh=${refresh ? 'true' : 'false'}&limit=1000`,
    )
  } catch {
    // 若信号接口已报错，不重复覆盖提示
  } finally {
    loadingEval.value = false
  }
}

function isStaticSiteOnly(): boolean {
  if (configuredBase) return false
  if (typeof window === 'undefined') return true
  const h = window.location.hostname
  return h !== 'localhost' && h !== '127.0.0.1' && h !== '[::1]'
}

onMounted(async () => {
  if (isStaticSiteOnly()) {
    apiError.value = '当前为纯静态站点托管模式，TradingView Webhook 与信号账本需在本地运行 web_app.py 后使用。'
    return
  }
  try {
    setup.value = await fetchJson<SetupPayload>('/integrations/tradingview/setup')
  } catch {
    // 静态托管模式忽略 setup 失败
  }
  await loadSignals()
  if (!apiError.value) await loadEvaluation(false)
})
</script>

<style scoped>
.tv-notice {
  background: rgba(217, 119, 6, .08);
  border: 1px solid rgba(217, 119, 6, .35);
  border-radius: 10px;
  padding: 10px 14px;
  margin: 0 0 14px;
  font-size: 12.5px;
  line-height: 1.7;
  display: grid;
  gap: 3px;
}
.tv-kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px; }
.tv-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; }
.tv-kpi span { display: block; font-size: 11px; color: var(--muted); font-weight: 700; }
.tv-kpi b { display: block; font-size: 20px; margin-top: 4px; }
.tv-kpi b.tv-sm { font-size: 13px; line-height: 1.6; }
.up { color: var(--up, #dc2626); }
.down { color: var(--down, #16a34a); }
.tv-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }
.tv-head h3 { margin: 0; }
.tv-controls, .tv-tpl-row, .tv-url-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; }
.tv-url-row code { background: var(--surface-2); border: 1px solid var(--line); border-radius: 7px; padding: 6px 10px; font-size: 12px; word-break: break-all; }
.tv-select, .tv-input {
  border: 1px solid var(--line);
  background: var(--surface-2);
  color: var(--ink);
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 12.5px;
}
.tv-btn {
  border: 1px solid var(--line);
  background: var(--surface-2);
  color: var(--ink);
  border-radius: 8px;
  padding: 6px 11px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  text-decoration: none;
}
.tv-btn.primary { background: var(--brand); color: #fff; border-color: var(--brand); }
.tv-copy-msg { font-size: 12px; color: var(--down, #16a34a); font-weight: 700; }
.tv-table-wrap { overflow-x: auto; margin-top: 10px; }
.tv-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tv-table th, .tv-table td { padding: 8px 9px; border-bottom: 1px solid var(--line-soft); text-align: left; }
.tv-table th.r, .tv-table td.r { text-align: right; }
.tv-msg { max-width: 280px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tv-pill { display: inline-block; padding: 2px 7px; border-radius: 5px; font-size: 11px; font-weight: 700; }
.tv-pill.buy { background: rgba(220, 38, 38, .14); color: var(--up, #dc2626); }
.tv-pill.sell { background: rgba(22, 163, 74, .14); color: var(--down, #16a34a); }
.tv-pill.close { background: rgba(100, 116, 139, .16); color: var(--ink-2); }
@media (max-width: 820px) { .tv-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
