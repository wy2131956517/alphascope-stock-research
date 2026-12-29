<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>单股建仓与做T测算器</h1>
      <p class="tool-lead">
        输入你的实际资金与单股仓位上限（参数会自动记忆），按研报区间拆解 4 批建仓触发价、整手股数与日内 ATR 做 T 价位。
        <span class="muted">覆盖 {{ data?.count || 0 }} 只标的 · 数据更新于 {{ data?.generated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载建仓计划索引（明细按需加载）…</p>
    <div v-else-if="error && !data" class="tool-error">
      建仓计划数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="reload">重试</button>
    </div>

    <template v-else-if="data">
      <section class="tool-card">
        <div class="tool-ctl" style="margin-bottom:8px">
          <label class="sc-field">总资金（万元）<input v-model.number="capitalWan" class="tool-input" type="number" min="1" step="10" style="max-width:110px" /></label>
          <div class="sc-presets">
            <button v-for="amt in [10, 50, 100, 300, 3000]" :key="amt" type="button" class="tool-btn sm" :class="{ active: capitalWan === amt }" @click="capitalWan = amt">
              {{ amt === 3000 ? '3000万(示范)' : `${amt}万` }}
            </button>
          </div>
          <label class="sc-field">单股上限（%）<input v-model.number="maxWeight" class="tool-input" type="number" min="1" max="100" step="1" style="max-width:80px" /></label>
          <label class="sc-field">做T仓位（%）<input v-model.number="tFrac" class="tool-input" type="number" min="1" max="100" step="1" style="max-width:80px" /></label>
          <button type="button" class="tool-btn sm" @click="resetParams">恢复 50 万默认</button>
          <span class="tool-cnt">单股额度约 <b>{{ fmtMoney(allocLocal, cur) }}</b></span>
        </div>
        <p class="tool-sub" style="margin:4px 0 0">参数自动保存在当前浏览器；估算费率 {{ ((plan?.cost_rate ?? 0.0014) * 100).toFixed(2) }}%，实际下单以券商整手规则为准。</p>
      </section>

      <div class="sc-layout">
        <aside class="tool-card sc-side">
          <h3>选择标的</h3>
          <input v-model="q" class="tool-input" style="max-width:none;width:100%;margin-bottom:8px" type="search" placeholder="代码 / 名称 / 板块" />
          <div class="tool-ctl" style="gap:5px;margin-bottom:7px">
            <select v-model="marketFilter" class="tool-select" style="flex:1"><option value="">全部市场</option><option value="A">A 股</option><option value="HK">港股</option><option value="US">美股</option></select>
            <select v-model="ratingFilter" class="tool-select" style="flex:1"><option value="">全部评级</option><option v-for="r in ratings" :key="r" :value="r">{{ r }}</option></select>
          </div>
          <div class="tool-sub" style="margin-bottom:6px">命中 {{ filtered.length }} 只 · 列表显示前 80 只</div>
          <div class="sc-list">
            <button v-for="p in filtered.slice(0, 80)" :key="p.symbol" type="button" class="sc-item" :class="{ on: p.symbol === selectedSymbol }" @click="selectedSymbol = p.symbol">
              <span class="sc-item-main"><b>{{ p.name }}</b><span class="tool-sub num">{{ p.symbol }} · {{ p.market }} · {{ p.sector_name || '—' }}</span></span>
              <span class="sc-item-score"><b class="num">{{ fmt(p.overall_score) }}</b><span class="tool-tag" :class="ratingClass(p.rating)">{{ p.rating || '—' }}</span></span>
            </button>
            <div v-if="!filtered.length" class="tool-empty">没有匹配的标的</div>
          </div>
        </aside>

        <section v-if="plan" class="sc-detail">
          <div class="tool-card">
            <div class="sc-head">
              <div>
                <h2 style="margin:0;font-size:20px">{{ plan.name }} <span class="tool-sub num">{{ plan.symbol }} · {{ plan.market }} · {{ plan.sector_name }}</span></h2>
                <div style="margin-top:5px;display:flex;gap:7px;flex-wrap:wrap;align-items:center">
                  <span class="tool-tag brand">{{ plan.rating }}</span>
                  <span class="tool-tag">综合 {{ fmt(plan.overall_score) }}</span>
                  <span class="tool-tag">{{ plan.trend_status }}</span>
                  <span v-if="plan.regime?.cycle" class="tool-tag" :class="regimeTagClass(plan.regime)">{{ plan.regime.cycle }}</span>
                  <span v-if="plan.regime?.is_barbwire" class="tool-tag warn">铁丝网震荡 · 建议观望</span>
                  <a class="tool-link" :href="href(plan.report_href)" target="_blank" rel="noopener">完整研报 →</a>
                  <NuxtLink class="tool-link" :to="`/portfolio-lab?symbols=${encodeURIComponent(plan.symbol)}`">加入组合回测</NuxtLink>
                  <NuxtLink class="tool-link" :to="`/stock-opt?symbol=${encodeURIComponent(plan.symbol)}`">单股历史回测</NuxtLink>
                  <NuxtLink v-if="plan.market === 'A'" class="tool-link" :to="`/company-data?code=${encodeURIComponent(plan.symbol)}`">F10 档案</NuxtLink>
                </div>
              </div>
              <div class="sc-price">
                <div class="num" style="font-size:22px;font-weight:800">{{ fmt(plan.price, plan.price_nd || 2) }} <small class="tool-sub">{{ plan.currency }}</small></div>
                <div class="num" :class="chgClass(plan.change_pct)" style="font-weight:800">{{ pct(plan.change_pct) }}</div>
              </div>
            </div>
            <div class="sc-levels">
              <div><span>建仓区间</span><b class="num">{{ fmt(plan.zone_low, plan.price_nd) }} ~ {{ fmt(plan.zone_high, plan.price_nd) }}</b></div>
              <div><span>止损位</span><b class="num down">{{ fmt(plan.stop_loss, plan.price_nd) }}（{{ fmt(plan.stop_loss_pct) }}%）</b></div>
              <div><span>目标价</span><b class="num" :class="chgClass(plan.target_upside_pct)">{{ fmt(plan.target_price, plan.price_nd) }}（{{ pct(plan.target_upside_pct) }}）</b></div>
              <div><span>MA20 / MA60</span><b class="num">{{ fmt(plan.ma20, plan.price_nd) }} / {{ fmt(plan.ma60, plan.price_nd) }}</b></div>
              <div><span>ATR14</span><b class="num">{{ fmt(plan.atr14, plan.price_nd) }}（{{ fmt(plan.atr_pct) }}%）</b></div>
              <div><span>PE / PB / 股息</span><b class="num">{{ fmt(plan.pe_ttm) }} / {{ fmt(plan.pb, 2) }} / {{ fmt(plan.dividend_yield_pct) }}%</b></div>
            </div>
          </div>

          <div v-if="detailError" class="tool-error">
            详细建仓计划加载失败：{{ detailError }}
            <button class="tool-btn sm" type="button" style="margin-left:8px" @click="retryDetail">重试</button>
          </div>
          <div v-else-if="!detailReady" class="tool-empty">正在加载 {{ plan.name }} 的分批建仓与做T明细…</div>

          <template v-else>
          <div class="tool-card">
            <h3>分批建仓计划 <span class="tool-sub">每批金额上限按单股额度权重拆分</span></h3>
            <div class="tool-scroll">
              <table class="tool-table">
                <thead><tr><th>批次</th><th class="r">权重%</th><th class="r">触发价</th><th class="r">距现价</th><th class="r">估算{{ plan.lot_unit || '手' }}数</th><th class="r">估算金额</th><th class="r">累计权重</th><th>状态</th></tr></thead>
                <tbody>
                  <tr v-for="(b, i) in batchCalcs" :key="i">
                    <td><b>{{ b.name }}</b></td>
                    <td class="r num">{{ fmt(b.weight_pct) }}%</td>
                    <td class="r num">{{ fmt(b.price, plan.price_nd) }}</td>
                    <td class="r num" :class="chgClass(b.distance_pct)">{{ pct(b.distance_pct) }}</td>
                    <td class="r num">{{ b.lots }}</td>
                    <td class="r num">{{ fmtMoney(b.amount, plan.currency) }}</td>
                    <td class="r num">{{ fmt(b.cumWeight) }}%</td>
                    <td><span class="tool-tag" :class="batchClass(b)">{{ batchLabel(b) }}</span></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="tool-note" style="margin-top:9px">首仓在区间上沿下方启动，第 2 批回踩主仓，第 3 批深回踩，第 4 批右侧确认；若触发价高于现价则属于右侧追加，失败则按止损位退出。估算严格按「单股额度 × 批次权重 ÷ 触发价 ÷ 每手股数」向下取整。</div>
          </div>

          <div v-if="plan.exit_plan?.ok" class="tool-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
              <h3 style="margin:0">分批出场计划（TP1 半仓锁利 + TP2 扛波段）</h3>
              <span class="tool-tag" :class="plan.exit_plan.gate_ok ? 'ok' : 'warn'">
                {{ plan.exit_plan.gate_ok ? '空间/盈亏比护栏通过' : '空间/盈亏比偏窄 · 谨慎追单' }}
              </span>
            </div>
            <div v-if="!plan.exit_plan.gate_ok" class="tool-note" style="margin-bottom:8px;background:var(--status-warn-soft);color:var(--status-warn)">
              ⚠ {{ plan.exit_plan.gate_reason }}
            </div>
            <div class="tool-scroll">
              <table class="tool-table">
                <thead>
                  <tr><th>阶段</th><th class="r">卖出比例</th><th class="r">触发价</th><th class="r">较参考入场</th><th class="r">盈亏比 / ATR倍数</th><th class="r">估算{{ plan.lot_unit || '手' }}数</th><th>纪律规则</th></tr>
                </thead>
                <tbody>
                  <tr>
                    <td><b>TP1 · 半仓锁利</b></td>
                    <td class="r num">50%</td>
                    <td class="r num up">{{ fmt(plan.exit_plan.tp1_price, plan.price_nd) }}</td>
                    <td class="r num up">{{ pct(plan.exit_plan.tp1_pct) }}</td>
                    <td class="r num">{{ fmt(plan.exit_plan.rr_tp1, 2) }}R · {{ fmt(plan.exit_plan.tp1_atr_mult, 1) }}×ATR</td>
                    <td class="r num">{{ exitCalc.tp1Lots }}</td>
                    <td class="tool-sub">到达即落袋一半利润，降低波动心理压力</td>
                  </tr>
                  <tr>
                    <td><b>TP2 · 波段目标</b></td>
                    <td class="r num">50%</td>
                    <td class="r num up">{{ fmt(plan.exit_plan.tp2_price, plan.price_nd) }}</td>
                    <td class="r num up">{{ pct(plan.exit_plan.tp2_pct) }}</td>
                    <td class="r num">{{ fmt(plan.exit_plan.rr_tp2, 2) }}R</td>
                    <td class="r num">{{ exitCalc.tp2Lots }}</td>
                    <td class="tool-sub">剩半仓<b>保持原止损 {{ fmt(plan.exit_plan.stop_loss, plan.price_nd) }} 不动</b>扛向 TP2</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p class="tool-sub" style="margin:8px 0 0">{{ plan.exit_plan.rule_summary }}</p>
          </div>

          <details v-if="matchedCards.wins.length || matchedCards.losses.length" class="tool-card sc-fold">
            <summary class="sc-fold-sum">
              展开查看「{{ plan.regime?.cycle || '同周期' }}」历史经验卡参考（{{ matchedCards.wins.length }} 盈利 / {{ matchedCards.losses.length }} 教训）
            </summary>
            <div style="margin-top:10px;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px">
              <div v-for="c in [...matchedCards.wins, ...matchedCards.losses]" :key="`${c.strategy_id}-${c.code}-${c.exit_date}`" style="background:var(--surface-2);border:1px solid var(--line);border-radius:9px;padding:9px 11px;font-size:12px">
                <div style="display:flex;justify-content:space-between;gap:6px;align-items:center">
                  <b>{{ c.name }} <span class="tool-sub num">{{ c.code }}</span></b>
                  <span class="tool-tag" :class="c.side === 'win' ? 'ok' : 'bad'">{{ c.diagnosis_tag }} · {{ c.realized_R > 0 ? '+' : '' }}{{ Number(c.realized_R || 0).toFixed(2) }}R</span>
                </div>
                <div class="tool-sub num" style="margin-top:3px">MFE {{ Number(c.mfe_R || 0).toFixed(2) }}R / MAE {{ Number(c.mae_R || 0).toFixed(2) }}R · TP1仿真 {{ Number(c.tp1_half_exit_R || 0).toFixed(2) }}R</div>
                <div style="margin-top:4px;line-height:1.5;color:var(--ink-2)">{{ c.lesson }}</div>
              </div>
            </div>
            <div style="margin-top:8px"><NuxtLink to="/evolution" class="tool-link">前往进化经验卡中心查看全部复盘 →</NuxtLink></div>
          </details>

          <div class="tool-card">
            <h3>做T价位表 <span class="tool-sub">步长 = ATR14 × {{ data.assumptions?.t_atr_k ?? 0.4 }}，仓位 = 单股额度的 {{ tFrac }}%</span></h3>
            <div class="tool-scroll">
              <table class="tool-table">
                <thead><tr><th>项目</th><th class="r">价格</th><th class="r">距现价</th><th>说明</th></tr></thead>
                <tbody>
                  <tr><td><b>基准价</b></td><td class="r num">{{ fmt(tCalc.anchor, plan.price_nd) }}</td><td class="r num">—</td><td class="tool-sub">用于计算 T 价的中枢</td></tr>
                  <tr><td><b>低吸价</b></td><td class="r num down">{{ fmt(tCalc.buy, plan.price_nd) }}</td><td class="r num down">{{ pct(tCalc.buyPct) }}</td><td class="tool-sub">日内回踩到该价附近买入 {{ tCalc.lots }} {{ plan.lot_unit }}</td></tr>
                  <tr><td><b>高抛价</b></td><td class="r num up">{{ fmt(tCalc.sell, plan.price_nd) }}</td><td class="r num up">{{ pct(tCalc.sellPct) }}</td><td class="tool-sub">反弹到该价附近卖出相同数量</td></tr>
                  <tr><td><b>单次步长</b></td><td class="r num">{{ fmt(tCalc.step, plan.price_nd) }}</td><td class="r num">{{ fmt(tCalc.stepPct) }}%</td><td class="tool-sub">ATR × 系数</td></tr>
                  <tr><td><b>占用资金</b></td><td class="r num" colspan="2">{{ fmtMoney(tCalc.amount, plan.currency) }}</td><td class="tool-sub">{{ tCalc.lots }} {{ plan.lot_unit }} × {{ fmt(tCalc.buy, plan.price_nd) }}</td></tr>
                  <tr><td><b>单次估算净收益</b></td><td class="r num" :class="chgClass(tCalc.net)" colspan="2"><b>{{ fmtMoney(tCalc.net, plan.currency) }}</b></td><td class="tool-sub">已按原计划费率比例估算；未考虑滑点</td></tr>
                </tbody>
              </table>
            </div>
            <p class="tool-sub" style="margin-top:8px">做T纪律：只对底仓做T，不在下跌趋势里补成重仓；T 单当天未成交不追价。该表为规则化测算，不保证收益。</p>
          </div>
          </template>
        </section>
      </div>

      <details class="tool-card sc-fold" style="margin-top:14px">
        <summary class="sc-fold-sum">展开查看全部 {{ filtered.length }} 只标的建仓速查表</summary>
        <div style="margin-top:12px">
          <div class="tool-ctl">
            <input v-model="q" class="tool-input" type="search" placeholder="搜索代码 / 名称 / 板块" />
            <span class="tool-cnt">共 <b>{{ filtered.length }}</b> 只</span>
          </div>
          <div class="tool-scroll" style="max-height:430px">
            <table class="tool-table">
              <thead><tr><th>标的</th><th>板块</th><th class="r">现价</th><th class="r">涨跌%</th><th class="r">综合分</th><th>评级</th><th class="r">建仓区间</th><th class="r">止损</th><th class="r">目标空间</th><th class="r">股息%</th><th></th></tr></thead>
              <tbody>
                <tr v-for="p in paged" :key="p.symbol">
                  <td><b>{{ p.name }}</b><div class="tool-sub num">{{ p.symbol }} · {{ p.market }}</div></td>
                  <td class="tool-sub">{{ p.sector_name }}</td>
                  <td class="r num">{{ fmt(p.price, p.price_nd || 2) }}</td>
                  <td class="r num" :class="chgClass(p.change_pct)">{{ pct(p.change_pct) }}</td>
                  <td class="r num">{{ fmt(p.overall_score) }}</td>
                  <td><span class="tool-tag brand">{{ p.rating }}</span></td>
                  <td class="r num">{{ fmt(p.zone_low, p.price_nd) }} ~ {{ fmt(p.zone_high, p.price_nd) }}</td>
                  <td class="r num down">{{ fmt(p.stop_loss, p.price_nd) }}</td>
                  <td class="r num" :class="chgClass(p.target_upside_pct)">{{ pct(p.target_upside_pct) }}</td>
                  <td class="r num">{{ fmt(p.dividend_yield_pct) }}%</td>
                  <td><button class="tool-btn sm" type="button" @click="selectAndScroll(p.symbol)">查看</button></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
            <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="page >= totalPages" @click="page += 1">下一页</button>
            <span>每页 {{ PAGE_SIZE }} 条</span>
          </div>
        </div>
      </details>

      <p class="tool-foot">以上分批触发价与做 T 步长为规则化测算，不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

useHead({ title: '建仓做T · AlphaScope' })

interface Batch { name?: string; weight_pct?: number; price?: number; lots?: number; distance_pct?: number; skipped?: boolean }
interface Plan {
  symbol: string; name: string; market?: string; currency?: string; lot_size?: number; lot_unit?: string; fx_to_cny?: number; price_nd?: number; cost_rate?: number
  sector_name?: string; report_href?: string; rating?: string; overall_score?: number; price?: number; change_pct?: number
  pe_ttm?: number; pb?: number; dividend_yield_pct?: number; trend_status?: string
  zone_low?: number; zone_high?: number; stop_loss?: number; stop_loss_pct?: number; target_price?: number; target_upside_pct?: number
  ma20?: number; ma60?: number; atr14?: number; atr_pct?: number
  regime?: { cycle?: string; is_barbwire?: boolean; skip_recommended?: boolean; action_hint?: string; features?: Record<string, any> }
  exit_plan?: { ok?: boolean; gate_ok?: boolean; gate_reason?: string; entry?: number; stop_loss?: number; tp1_price?: number; tp1_pct?: number; tp2_price?: number; tp2_pct?: number; rr_tp1?: number; rr_tp2?: number; tp1_atr_mult?: number; rule_summary?: string }
  shard?: number
  batches?: Batch[]; t?: { anchor?: number; step?: number; step_pct?: number; buy_price?: number; sell_price?: number; amount?: number; net?: number; lots?: number }
}
interface Payload { assumptions?: Record<string, any>; count: number; generated_at?: string; detail_shard_size?: number; plans: Plan[] }

const { data, error, loading, reload } = useClientJson<Payload>('stock-calc.json')
const { data: evolutionData } = useClientJson<any>('evolution.json', { cache: true })
const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

const plans = computed(() => data.value?.plans || [])
const ratings = computed(() => Array.from(new Set(plans.value.map((p) => p.rating).filter(Boolean))).sort() as string[])
const q = ref('')
const marketFilter = ref('')
const ratingFilter = ref('')
const selectedSymbol = ref('')
const page = ref(1)
const PAGE_SIZE = 30

const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return plans.value.filter((p) => {
    if (kw && !`${p.symbol} ${p.name} ${p.sector_name || ''}`.toLowerCase().includes(kw)) return false
    if (marketFilter.value && p.market !== marketFilter.value) return false
    if (ratingFilter.value && p.rating !== ratingFilter.value) return false
    return true
  })
})
watch(filtered, (list) => {
  if (!list.some((p) => p.symbol === selectedSymbol.value)) selectedSymbol.value = list[0]?.symbol || ''
  page.value = 1
})
const PREFS_KEY = 'as_stock_calc_prefs_v1'
const route = useRoute()

watch(plans, (list) => {
  if (!list.length) return
  const qSym = String(route.query.symbol || '').trim()
  if (qSym && list.some((p) => p.symbol === qSym)) {
    selectedSymbol.value = qSym
    return
  }
  if (!selectedSymbol.value) {
    const top = [...list].sort((a, b) => (b.overall_score ?? 0) - (a.overall_score ?? 0))[0]
    selectedSymbol.value = top?.symbol || ''
  }
}, { immediate: true })
watch(() => route.query.symbol, (sym) => {
  const s = String(sym || '').trim()
  if (s && plans.value.some((p) => p.symbol === s)) selectedSymbol.value = s
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
watch(totalPages, (n) => { if (page.value > n) page.value = n })
const paged = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

const capitalWan = ref(50)
const maxWeight = ref(20)
const tFrac = ref(10)

onMounted(() => {
  try {
    const raw = localStorage.getItem(PREFS_KEY)
    if (!raw) return
    const saved = JSON.parse(raw)
    if (Number(saved?.capitalWan) > 0) capitalWan.value = Number(saved.capitalWan)
    if (Number(saved?.maxWeight) > 0 && Number(saved.maxWeight) <= 100) maxWeight.value = Number(saved.maxWeight)
    if (Number(saved?.tFrac) > 0 && Number(saved.tFrac) <= 100) tFrac.value = Number(saved.tFrac)
  } catch {
    // 忽略本地存储异常
  }
})
watch([capitalWan, maxWeight, tFrac], ([c, w, t]) => {
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify({ capitalWan: c, maxWeight: w, tFrac: t }))
  } catch {
    // 忽略本地存储异常
  }
})

function resetParams() {
  capitalWan.value = 50
  maxWeight.value = 20
  tFrac.value = 10
}

const details = ref<Record<string, Plan>>({})
const detailError = ref('')
const shardCache = new Map<number, Promise<Plan[]>>()

function shardFile(shard: number) {
  return `stock-calc-details/shard_${String(shard).padStart(3, '0')}.json`
}
async function ensureDetail(symbol: string) {
  if (!symbol) return
  const basePlan = plans.value.find((p) => p.symbol === symbol)
  if (!basePlan) return
  if (details.value[symbol]) {
    detailError.value = ''
    return
  }
  const shard = basePlan.shard ?? 0
  detailError.value = ''
  let p = shardCache.get(shard)
  if (!p) {
    p = fetchClientJson<Plan[]>(shardFile(shard), { cache: true })
    shardCache.set(shard, p)
    p.catch(() => { shardCache.delete(shard) })
  }
  try {
    const rows = await p
    const merged = { ...details.value }
    for (const row of rows || []) {
      if (row?.symbol) merged[row.symbol] = row
    }
    details.value = merged
  } catch (e) {
    if (selectedSymbol.value === symbol) {
      detailError.value = e instanceof Error ? e.message : String(e)
    }
  }
}
function retryDetail() {
  const basePlan = plans.value.find((p) => p.symbol === selectedSymbol.value)
  if (!basePlan) return
  shardCache.delete(basePlan.shard ?? 0)
  ensureDetail(selectedSymbol.value)
}
watch(selectedSymbol, (sym) => {
  if (sym) ensureDetail(sym)
})
const basePlan = computed<Plan | null>(() => plans.value.find((p) => p.symbol === selectedSymbol.value) || null)
const plan = computed<Plan | null>(() => {
  const b = basePlan.value
  if (!b) return null
  const full = details.value[b.symbol]
  return full ? { ...b, ...full } : b
})
const detailReady = computed(() => Boolean(selectedSymbol.value && details.value[selectedSymbol.value]))
const cur = computed(() => plan.value?.currency || 'CNY')
const fx = computed(() => plan.value?.fx_to_cny || 1)
const allocLocal = computed(() => ((capitalWan.value || 0) * 10000 * (maxWeight.value || 0) / 100) / fx.value)

const batchCalcs = computed(() => {
  const p = plan.value
  if (!p) return []
  const lotSize = p.lot_size || 1
  let cum = 0
  return (p.batches || []).map((b) => {
    cum += b.weight_pct || 0
    const budget = allocLocal.value * ((b.weight_pct || 0) / 100)
    const price = b.price || p.price || 0
    const lots = b.skipped || price <= 0 ? 0 : Math.floor(budget / (price * lotSize))
    const amount = lots * lotSize * price
    return { ...b, lots, amount, cumWeight: cum }
  })
})

const tCalc = computed(() => {
  const p = plan.value
  const t = p?.t || {}
  const anchor = t.anchor ?? p?.price ?? 0
  const step = t.step ?? ((p?.atr14 || 0) * ((data.value?.assumptions?.t_atr_k as number) ?? 0.4))
  const buy = anchor - step
  const sell = anchor + step
  const lotSize = p?.lot_size || 1
  const budget = allocLocal.value * ((tFrac.value || 0) / 100)
  const lots = buy > 0 ? Math.floor(budget / (buy * lotSize)) : 0
  const amount = lots * lotSize * buy
  const origLots = Number(t.lots || 0)
  const origNet = Number(t.net || 0)
  const costRate = Number(p?.cost_rate ?? 0.0011)
  const net = origLots > 0 && lots > 0
    ? origNet * (lots / origLots)
    : lots > 0
      ? Math.max(0, lots * lotSize * Math.max(sell - buy, step) - amount * costRate)
      : 0
  return {
    anchor, step, buy, sell,
    lots,
    amount,
    net,
    stepPct: anchor ? (step / anchor) * 100 : 0,
    buyPct: anchor ? ((buy - anchor) / anchor) * 100 : 0,
    sellPct: anchor ? ((sell - anchor) / anchor) * 100 : 0,
  }
})

const exitCalc = computed(() => {
  const totalLots = batchCalcs.value.reduce((s, b) => s + (b.lots || 0), 0)
  const tp1Lots = totalLots >= 2 ? Math.floor(totalLots / 2) : totalLots
  const tp2Lots = Math.max(0, totalLots - tp1Lots)
  return { totalLots, tp1Lots, tp2Lots }
})

const matchedCards = computed(() => {
  const cycle = plan.value?.regime?.cycle
  const cards: any[] = Array.isArray(evolutionData.value?.cards) ? evolutionData.value.cards : []
  if (!cycle || !cards.length) return { wins: [] as any[], losses: [] as any[] }
  const same = cards.filter((c) => c.regime === cycle)
  return {
    wins: same.filter((c) => c.side === 'win').slice(0, 2),
    losses: same.filter((c) => c.side === 'loss').slice(0, 2),
  }
})

function regimeTagClass(r?: { cycle?: string; is_barbwire?: boolean }) {
  if (r?.is_barbwire) return 'warn'
  if (r?.cycle === '极速上涨' || r?.cycle === '上涨通道') return 'ok'
  if (r?.cycle === '极速下跌' || r?.cycle === '下跌通道') return 'bad'
  return ''
}

function selectAndScroll(symbol: string) {
  selectedSymbol.value = symbol
  if (typeof window !== 'undefined') window.scrollTo({ top: 160, behavior: 'smooth' })
}

const CURRENCY: Record<string, { symbol: string; unit: string }> = {
  CNY: { symbol: '¥', unit: '元' }, HKD: { symbol: 'HK$', unit: '港元' }, USD: { symbol: '$', unit: '美元' },
}
function fmtMoney(v?: number | null, currency = 'CNY') {
  if (v == null) return '—'
  const c = CURRENCY[currency] ?? { symbol: '¥', unit: '元' }
  const abs = Math.abs(Number(v))
  if (abs >= 1e8) return `${Number(v) < 0 ? '-' : ''}${c.symbol}${(abs / 1e8).toFixed(2)} 亿${c.unit}`
  if (abs >= 1e4) return `${Number(v) < 0 ? '-' : ''}${c.symbol}${(abs / 1e4).toFixed(2)} 万${c.unit}`
  return `${Number(v) < 0 ? '-' : ''}${c.symbol}${abs.toFixed(0)}`
}
function isBreakoutBatch(b: Batch) {
  const name = String(b.name || '')
  if (name.includes('右侧') || name.includes('突破') || name.includes('追')) return true
  const zh = Number(plan.value?.zone_high ?? 0)
  return zh > 0 && Number(b.price ?? 0) > zh * 1.001
}
function batchClass(b: Batch) {
  if (b.skipped) return 'warn'
  const curPx = Number(plan.value?.price ?? 0)
  const trigPx = Number(b.price ?? 0)
  if (curPx <= 0 || trigPx <= 0) return 'brand'
  // 右侧突破批：现价 >= 触发价才已触发；回踩低吸批：现价 <= 触发价才已到买点
  const hit = isBreakoutBatch(b) ? curPx >= trigPx : curPx <= trigPx
  return hit ? 'ok' : 'brand'
}
function batchLabel(b: Batch) {
  if (b.skipped) return '跳过'
  const curPx = Number(plan.value?.price ?? 0)
  const trigPx = Number(b.price ?? 0)
  if (curPx <= 0 || trigPx <= 0) return '待确认'
  if (isBreakoutBatch(b)) {
    return curPx >= trigPx ? '已触发右侧' : '等待突破'
  }
  return curPx <= trigPx ? '已到买点' : '等待回踩'
}
function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function ratingClass(r?: string) {
  if (r === '强烈推荐' || r === '建议买入') return 'ok'
  if (r === '回避' || r === '谨慎减持') return 'bad'
  return 'brand'
}
</script>

<style scoped>
.sc-field { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--muted); font-weight: 700; }
.sc-presets { display: inline-flex; flex-wrap: wrap; gap: 4px; align-items: center; }
.sc-presets .tool-btn.active { background: var(--brand-soft); border-color: var(--brand); color: var(--brand); }
.sc-fold-sum { cursor: pointer; font-size: 13.5px; font-weight: 800; color: var(--ink); list-style: none; }
.sc-fold-sum::-webkit-details-marker { display: none; }
.sc-fold-sum::before { content: '▸ '; color: var(--muted); }
.sc-fold[open] .sc-fold-sum::before { content: '▾ '; }
.sc-layout { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 14px; align-items: start; }
.sc-side { position: sticky; top: var(--header-offset, 98px); margin-bottom: 0; max-height: calc(100vh - var(--header-offset, 98px) - 16px); display: flex; flex-direction: column; }
.sc-list { overflow: auto; display: flex; flex-direction: column; gap: 4px; margin: 0 -4px; padding: 0 4px; }
.sc-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; border: 1px solid transparent; background: transparent; padding: 7px 8px; border-radius: 9px; cursor: pointer; font-family: inherit; color: var(--ink); text-align: left; width: 100%; }
.sc-item:hover { background: var(--surface-2); }
.sc-item.on { background: var(--brand-soft); border-color: color-mix(in srgb, var(--brand) 30%, transparent); }
.sc-item-main { min-width: 0; display: flex; flex-direction: column; gap: 1px; font-size: 12.5px; }
.sc-item-score { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; font-size: 12.5px; flex: none; }
.sc-detail { min-width: 0; }
.sc-head { display: flex; justify-content: space-between; gap: 14px; flex-wrap: wrap; align-items: flex-start; }
.sc-price { text-align: right; display: flex; flex-direction: column; gap: 2px; }
.sc-levels { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 8px; margin-top: 13px; }
.sc-levels div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px; padding: 7px 9px; display: flex; flex-direction: column; gap: 2px; }
.sc-levels span { font-size: 10.5px; color: var(--muted); }
.sc-levels b { font-size: 12.5px; }
@media (max-width: 900px) {
  .sc-layout { grid-template-columns: 1fr; }
  .sc-side { position: static; max-height: 340px; }
}
</style>