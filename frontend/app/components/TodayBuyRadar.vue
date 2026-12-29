<template>
  <section class="bn-root">
    <div v-if="loading && !payload" class="bn-state">正在加载今日精选买点雷达…</div>
    <div v-else-if="error && !payload" class="bn-state bn-error">
      <span>今日买点数据暂时不可用。</span>
      <button type="button" class="tool-btn sm" @click="reload">重新加载</button>
    </div>
    <template v-else-if="payload">
      <!-- 1. 市场总仓位态度 + 数据口径 + 实时盘口状态条 -->
      <div class="bn-stance" :class="`lv-${payload.market_stance.level}`">
        <div class="bn-stance-main">
          <span class="bn-stance-dot" />
          <div class="bn-stance-txt">
            <div class="bn-stance-title">
              <b>{{ payload.market_stance.label }}</b>
              <span class="bn-pos-pill">建议总仓 {{ payload.market_stance.suggested_total_pos }}</span>
            </div>
            <div class="bn-stance-meta">
              <span>基本面/研报快照：{{ payload.data_asof || '—' }}</span>
              <span>·</span>
              <span>
                行情基准：{{ liveConnected && liveQuoteClock ? `${liveQuoteClock}（浏览器实时）` : (payload.quote_asof || '—') }}
              </span>
              <span>·</span>
              <span>
                漏斗：全池 <b class="num">{{ payload.summary.scanned }}</b> →
                过关立买 <b class="num up">{{ payload.summary.buy_now_count }}</b> /
                等待观察 <b class="num">{{ payload.summary.limit_wait_count }}</b> /
                排雷淘汰 <b class="num">{{ payload.summary.rejected_count }}</b>
              </span>
            </div>
          </div>
        </div>
        <div class="bn-stance-ops">
          <button
            type="button"
            class="tool-btn sm"
            :disabled="liveLoading"
            @click="refreshLiveQuotes"
          >
            {{ liveLoading ? '刷新中…' : (liveConnected ? '● 刷新A股盘口' : '拉取A股实时价') }}
          </button>
        </div>
      </div>

      <!-- 2. 风格榜切换 + 个人资金手数测算条 -->
      <div class="bn-toolbar">
        <div class="bn-buckets" role="tablist" aria-label="今日买点风格">
          <button
            v-for="tab in BUCKET_TABS"
            :key="tab.key"
            type="button"
            role="tab"
            :aria-selected="activeBucket === tab.key"
            class="bn-bucket-btn"
            :class="{ on: activeBucket === tab.key }"
            @click="activeBucket = tab.key"
          >
            <span class="bn-b-name">{{ tab.label }}</span>
            <span class="bn-b-cnt num">{{ (payload.picks[tab.key] || []).length }}</span>
          </button>
        </div>

        <div class="bn-cap-box">
          <label class="bn-cap-lbl">
            我的资金
            <input
              v-model.number="capitalWan"
              type="number"
              min="1"
              max="100000"
              step="5"
              class="bn-cap-input num"
            />
            <span>万</span>
          </label>
          <div class="bn-cap-presets">
            <button
              v-for="v in [10, 30, 50, 100]"
              :key="v"
              type="button"
              class="bn-cap-chip"
              :class="{ on: capitalWan === v }"
              @click="capitalWan = v"
            >{{ v }}万</button>
          </div>
          <NuxtLink
            v-if="topASymbols.length >= 2"
            class="tool-btn primary sm bn-lab-cta"
            :to="`/portfolio-lab?symbols=${encodeURIComponent(topASymbols.join(','))}`"
          >
            Top {{ topASymbols.length }} 一键组合回测 →
          </NuxtLink>
        </div>
      </div>

      <p class="bn-bucket-desc">{{ currentBucketMeta?.desc || '' }}</p>

      <!-- 3. 精选标的高信息密度决策卡片（桌面双列 / 移动单列） -->
      <div v-if="enrichedPicks.length" class="bn-grid">
        <article
          v-for="(item, idx) in enrichedPicks"
          :key="`${activeBucket}-${item.pick.symbol}`"
          class="bn-card"
          :class="{
            'is-top': idx < 3 && activeBucket !== 'limit_wait',
            'is-broken': item.liveStatus === 'broken',
            'is-chasing': item.liveStatus === 'chasing',
          }"
        >
          <!-- 卡片头部：名次 + 标的 + 行动徽章 + 今日行动分 -->
          <header class="bn-card-head">
            <div class="bn-id">
              <span class="bn-rank num" :class="rankClass(idx)">#{{ idx + 1 }}</span>
              <div class="bn-name-wrap">
                <div class="bn-name-row">
                  <a class="bn-name" :href="reportHref(item.pick.report_href)">{{ item.pick.name }}</a>
                  <span class="bn-sym num">{{ item.pick.symbol }}</span>
                  <span v-if="item.pick.market !== 'A'" class="bn-mkt">{{ item.pick.market }}</span>
                </div>
                <div class="bn-tags">
                  <span class="bn-tag">{{ item.pick.sector_name }}</span>
                  <span v-if="item.pick.regime" class="bn-tag" :class="item.pick.regime === '上涨通道' ? 'is-accent' : ''">{{ item.pick.regime }}</span>
                  <span v-if="item.pick.trend_status" class="bn-tag">{{ item.pick.trend_status }}</span>
                  <span v-if="item.pick.rating" class="bn-tag">{{ item.pick.rating }}</span>
                </div>
              </div>
            </div>

            <div class="bn-score-col">
              <span class="bn-status-pill" :class="`st-${item.liveStatus}`">{{ item.liveBadge }}</span>
              <div class="bn-score-box">
                <span class="bn-score-lbl">行动分</span>
                <b class="bn-score-val num">{{ item.pick.buy_score.toFixed(1) }}</b>
              </div>
            </div>
          </header>

          <!-- 实时价 + 一句话核心结论 -->
          <div class="bn-price-strip">
            <div class="bn-px-main num">
              <span class="bn-cur">{{ currencySign(item.pick.execution.currency) }}</span>
              <b class="bn-px">{{ fmtNum(item.livePrice, item.pick.execution.price_nd) }}</b>
              <span class="bn-chg" :class="chgClass(item.liveChg)">{{ fmtPctSigned(item.liveChg) }}</span>
              <span class="bn-src-tag">{{ item.isBrowserLive ? '实时' : (item.pick.price_source === 'live' ? '收盘' : '快照') }}</span>
            </div>
            <div class="bn-headline">{{ item.pick.headline }}</div>
          </div>

          <!-- 可视化价位执行标尺（止损 | 买区 | 现价 | TP1 | 目标） -->
          <div class="bn-ruler-box">
            <div class="bn-ruler-track">
              <!-- 买区色带 -->
              <div
                class="bn-ruler-zone"
                :style="{ left: `${item.ruler.zoneStart}%`, width: `${Math.max(item.ruler.zoneEnd - item.ruler.zoneStart, 3)}%` }"
                :title="`理想买区 ${fmtNum(item.pick.execution.zone_low, item.pick.execution.price_nd)} ~ ${fmtNum(item.pick.execution.zone_high, item.pick.execution.price_nd)}`"
              />
              <!-- TP1 标记 -->
              <div
                v-if="item.ruler.tp1Pos != null"
                class="bn-ruler-tp1"
                :style="{ left: `${item.ruler.tp1Pos}%` }"
                :title="`TP1 半仓锁利 ${fmtNum(item.pick.execution.tp1_price, item.pick.execution.price_nd)}`"
              />
              <!-- 当前价位针 -->
              <div
                class="bn-ruler-now"
                :class="`st-${item.liveStatus}`"
                :style="{ left: `${item.ruler.nowPos}%` }"
                :title="`最新价 ${fmtNum(item.livePrice, item.pick.execution.price_nd)}`"
              />
            </div>
            <div class="bn-ruler-legend num">
              <span class="down">止损 {{ fmtNum(item.pick.execution.stop_loss, item.pick.execution.price_nd) }}</span>
              <span class="brand">买区 {{ fmtNum(item.pick.execution.zone_low, item.pick.execution.price_nd) }}~{{ fmtNum(item.pick.execution.zone_high, item.pick.execution.price_nd) }}</span>
              <span v-if="item.pick.execution.tp1_price">TP1 {{ fmtNum(item.pick.execution.tp1_price, item.pick.execution.price_nd) }}</span>
              <span class="up">目标 {{ fmtNum(item.pick.execution.target_price, item.pick.execution.price_nd) }}</span>
            </div>

            <!-- 4 格执行参数 -->
            <div class="bn-exec-grid num">
              <div class="bn-ex-cell">
                <span class="k">首笔建议价</span>
                <b class="v">{{ fmtNum(item.firstBuyPrice, item.pick.execution.price_nd) }}</b>
                <span class="s" :class="item.liveGap <= 0 ? 'up' : item.liveGap <= 2.5 ? '' : 'warn-txt'">
                  {{ item.liveGap <= 0 ? '已入买区' : `距买区 +${item.liveGap.toFixed(1)}%` }}
                </span>
              </div>
              <div class="bn-ex-cell">
                <span class="k">硬止损 / 风险</span>
                <b class="v down">{{ fmtNum(item.pick.execution.stop_loss, item.pick.execution.price_nd) }}</b>
                <span class="s down">-{{ item.liveStopDist.toFixed(1) }}%</span>
              </div>
              <div class="bn-ex-cell">
                <span class="k">TP1 半仓 / 目标</span>
                <b class="v up">{{ fmtNum(item.pick.execution.tp1_price, item.pick.execution.price_nd) }}</b>
                <span class="s up">目标 +{{ item.liveUpside.toFixed(1) }}%</span>
              </div>
              <div class="bn-ex-cell">
                <span class="k">盈亏比 / 首仓(40%)</span>
                <b class="v">1:{{ item.liveRr >= 5 ? '5.0+' : item.liveRr.toFixed(1) }}</b>
                <span class="s">上限 {{ item.pick.execution.suggested_weight_pct }}% · {{ item.sizingText }}</span>
              </div>
            </div>
          </div>

          <!-- 4 维实证打分条 -->
          <div class="bn-dims">
            <div class="bn-dim">
              <div class="bn-dim-top"><span>估值安全垫</span><b class="num">{{ item.pick.sub_scores.valuation.toFixed(0) }}</b></div>
              <div class="bn-bar"><i :style="{ width: `${item.pick.sub_scores.valuation}%` }" /></div>
            </div>
            <div class="bn-dim">
              <div class="bn-dim-top"><span>买点时机</span><b class="num">{{ item.pick.sub_scores.timing.toFixed(0) }}</b></div>
              <div class="bn-bar"><i :style="{ width: `${item.pick.sub_scores.timing}%` }" /></div>
            </div>
            <div class="bn-dim">
              <div class="bn-dim-top"><span>盈亏比质量</span><b class="num">{{ item.pick.sub_scores.quality_rr.toFixed(0) }}</b></div>
              <div class="bn-bar"><i :style="{ width: `${item.pick.sub_scores.quality_rr}%` }" /></div>
            </div>
            <div class="bn-dim">
              <div class="bn-dim-top"><span>策略共振</span><b class="num">{{ item.pick.sub_scores.resonance.toFixed(0) }}</b></div>
              <div class="bn-bar"><i :style="{ width: `${item.pick.sub_scores.resonance}%` }" /></div>
            </div>
          </div>

          <!-- 为什么今天最该买（数据归因） -->
          <div class="bn-why">
            <div class="bn-why-head">
              <b>为什么关注这只股</b>
              <div class="bn-fund-mini num">
                <span>PE {{ fmtNum(item.pick.pe_ttm, 1) }}</span>
                <span>PB {{ fmtNum(item.pick.pb, 2) }}</span>
                <span>息 {{ fmtPct(item.pick.dividend_yield_pct) }}</span>
                <span>ROE {{ fmtPct(item.pick.roe_pct) }}</span>
              </div>
            </div>
            <ul class="bn-reasons">
              <li v-for="(r, rIdx) in item.pick.reasons" :key="rIdx">
                <span class="bn-r-dim">{{ r.dim }}</span>
                <span class="bn-r-txt">{{ r.text }}</span>
              </li>
            </ul>
            <div v-if="item.pick.strategy_hits.length" class="bn-hits">
              <span class="bn-hits-lbl">策略命中</span>
              <span v-for="h in item.pick.strategy_hits" :key="h" class="bn-hit-chip">{{ h }}</span>
            </div>
          </div>

          <!-- 客观风险提示（永不隐藏） -->
          <div v-if="item.pick.risks.length" class="bn-risk">
            <span class="bn-risk-k">风险提示</span>
            <span>{{ item.pick.risks.join('；') }}</span>
          </div>

          <!-- 底部快捷执行动作 -->
          <footer class="bn-card-foot">
            <NuxtLink
              class="tool-btn primary sm"
              :to="`/stock-calc?symbol=${encodeURIComponent(item.pick.symbol)}`"
            >
              分批建仓 / 做T →
            </NuxtLink>
            <button
              v-if="item.pick.market === 'A' && showBasketAction"
              type="button"
              class="tool-btn sm"
              :class="{ 'is-picked': basket.includes(item.pick.symbol) }"
              @click="$emit('toggle-basket', item.pick.symbol)"
            >
              {{ basket.includes(item.pick.symbol) ? '已加入组合 ✓' : '+ 加入组合回测' }}
            </button>
            <a class="bn-foot-link" :href="reportHref(item.pick.report_href)">完整研报</a>
            <NuxtLink
              v-if="item.pick.market === 'A'"
              class="bn-foot-link"
              :to="`/company-data?code=${encodeURIComponent(item.pick.symbol)}`"
            >F10档案</NuxtLink>
          </footer>
        </article>
      </div>
      <div v-else class="bn-state">当前风格榜单暂无符合严格排雷门槛的标的，可切换至「等回踩/企稳」或全池筛选。</div>

      <!-- 4. 可折叠的 5 重排雷漏斗与模型透明说明 -->
      <details class="bn-method">
        <summary>
          <span>查看 5 重硬排雷漏斗明细与实证打分口径（全池 {{ payload.summary.scanned }} → 淘汰 {{ payload.summary.rejected_count }} → 立即建仓 {{ payload.summary.buy_now_count }}）</span>
          <span class="bn-m-hint">点击展开</span>
        </summary>
        <div class="bn-method-body">
          <div class="bn-method-col">
            <h4>4 维实证权重（基于历史 IC 校准）</h4>
            <ul class="bn-m-list">
              <li v-for="w in payload.methodology.weights" :key="w.name">
                <b>{{ w.name }}（{{ w.pct }}%）</b>：{{ w.desc }}
              </li>
            </ul>
            <h4 style="margin-top:12px">5 重硬排雷闸门</h4>
            <ol class="bn-m-list">
              <li v-for="(g, i) in payload.methodology.gates" :key="i">{{ g }}</li>
            </ol>
          </div>
          <div class="bn-method-col">
            <h4>本期排雷淘汰统计（共淘汰 {{ payload.summary.rejected_count }} 只）</h4>
            <div class="bn-funnel-rows">
              <div
                v-for="[reason, cnt] in rejectEntries"
                :key="reason"
                class="bn-f-row"
              >
                <div class="bn-f-head">
                  <span>{{ reason }}</span>
                  <b class="num">{{ cnt }} 只</b>
                </div>
                <div class="bn-bar">
                  <i class="is-muted" :style="{ width: `${Math.min(100, (cnt / Math.max(payload.summary.scanned, 1)) * 100)}%` }" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </details>

      <p class="bn-disclaimer">
        数据声明：基本面/估值与买区基于 {{ payload.data_asof || '最新' }} 研报快照，价格叠加 {{ liveConnected && liveQuoteClock ? `浏览器实时行情(${liveQuoteClock})` : (payload.quote_asof || '最新收盘价') }}；所有评分、点位与建议仓位均为量化规则输出，仅供研究参考，不构成个性化投资建议。
      </p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { BuyNowBucketKey, BuyNowPayload, BuyNowPick } from '~/types/buy-now'
import { tcOf, useLiveQuotes } from '~/composables/useLiveQuotes'

const props = withDefaults(
  defineProps<{
    basket?: string[]
    showBasketAction?: boolean
  }>(),
  {
    basket: () => [],
    showBasketAction: true,
  },
)

defineEmits<{
  (e: 'toggle-basket', symbol: string): void
}>()

const PREFS_KEY = 'as_stock_calc_prefs_v1'

const BUCKET_TABS: Array<{ key: BuyNowBucketKey; label: string; desc: string }> = [
  {
    key: 'balanced',
    label: '🔥 综合首选 (A股)',
    desc: '通过全部 5 重排雷（剔除高风险/大额解禁/破位/过热/空头排列），按实证正 IC 综合打分排序，同板块最多选 2 只避免行业集中。',
  },
  {
    key: 'value_div',
    label: '🛡️ 低估高息',
    desc: '优先估值安全垫与高股息现金流（PE ≤ 18 或股息率 ≥ 2.5%），适合稳健打底与震荡市防御配置。',
  },
  {
    key: 'swing_trend',
    label: '📈 波段进攻',
    desc: '聚焦「上涨通道 / 多头排列」且现价仍在理想买区附近（未追高过热）的顺势标的，严守 TP1 半仓锁利。',
  },
  {
    key: 'limit_wait',
    label: '⏳ 挂单等回踩 / 企稳',
    desc: '基本面与赔率同样优秀，但当前现价略高于买区上沿或仍处空头/下跌通道，建议挂买区限价单或等待右侧企稳，切忌追高。',
  },
  {
    key: 'all_markets',
    label: '🌐 全市场 A+H+US',
    desc: '跨市场对比 A 股、港股与美股核心标的（统一叠加最新实时/收盘价与汇率换算）。',
  },
]

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const reportHref = (href?: string | null) => (href ? `${base}${String(href).replace(/^\/+/, '')}` : '#')

const { data: payload, error, loading, reload } = useClientJson<BuyNowPayload>('buy-now.json', { cache: true })
const { quotes: liveQuotes, loading: liveLoading, connected: liveConnected, lastFetchAt: liveQuoteClock, fetchQuotes, dispose } = useLiveQuotes()

const activeBucket = ref<BuyNowBucketKey>('balanced')
const capitalWan = ref<number>(50)

onMounted(() => {
  try {
    const raw = localStorage.getItem(PREFS_KEY)
    if (raw) {
      const saved = JSON.parse(raw)
      if (Number(saved?.capitalWan) > 0) capitalWan.value = Number(saved.capitalWan)
    }
  } catch {
    /* 忽略本地存储异常 */
  }
})

watch(capitalWan, (c) => {
  if (!(Number(c) > 0)) return
  try {
    const raw = localStorage.getItem(PREFS_KEY)
    const prev = raw ? JSON.parse(raw) : {}
    localStorage.setItem(PREFS_KEY, JSON.stringify({ ...prev, capitalWan: Number(c) }))
  } catch {
    /* 忽略 */
  }
})

function collectASymbols(): string[] {
  const picks = payload.value?.picks
  if (!picks) return []
  const syms = new Set<string>()
  for (const list of Object.values(picks)) {
    for (const p of list || []) {
      if (p.market === 'A' && p.symbol) syms.add(p.symbol)
    }
  }
  return Array.from(syms)
}

function refreshLiveQuotes() {
  const syms = collectASymbols()
  if (syms.length) fetchQuotes(syms)
}

watch(
  () => payload.value?.generated_at,
  (ts) => {
    if (ts && typeof window !== 'undefined') refreshLiveQuotes()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  dispose()
})

const currentBucketMeta = computed(() => BUCKET_TABS.find((t) => t.key === activeBucket.value) || BUCKET_TABS[0])
const currentPicks = computed<BuyNowPick[]>(() => payload.value?.picks?.[activeBucket.value] || [])

const topASymbols = computed(() =>
  currentPicks.value
    .filter((p) => p.market === 'A')
    .slice(0, 5)
    .map((p) => p.symbol),
)

const rejectEntries = computed(() => {
  const rb = payload.value?.summary?.reject_breakdown || {}
  return Object.entries(rb).sort((a, b) => b[1] - a[1])
})

interface EnrichedPick {
  pick: BuyNowPick
  isBrowserLive: boolean
  livePrice: number
  liveChg: number | null
  liveGap: number
  liveStopDist: number
  liveUpside: number
  liveRr: number
  firstBuyPrice: number
  liveStatus: 'buy' | 'wait' | 'chasing' | 'broken'
  liveBadge: string
  sizingText: string
  ruler: {
    zoneStart: number
    zoneEnd: number
    nowPos: number
    tp1Pos: number | null
  }
}

const enrichedPicks = computed<EnrichedPick[]>(() => {
  const capCny = Math.max(Number(capitalWan.value) || 0, 1) * 10000
  return currentPicks.value.map((pick) => {
    const ex = pick.execution
    const lq = pick.market === 'A' ? liveQuotes.value[tcOf(pick.symbol)] : undefined
    const isBrowserLive = Boolean(lq && lq.price > 0)
    const livePrice = isBrowserLive ? lq!.price : pick.price
    const liveChg = isBrowserLive ? lq!.pct : (pick.change_pct ?? null)

    const liveGap = ex.zone_high > 0 ? ((livePrice / ex.zone_high) - 1) * 100 : ex.zone_gap_pct
    const liveStopDist = livePrice > 0 ? Math.max(((livePrice - ex.stop_loss) / livePrice) * 100, 0) : ex.stop_dist_pct
    const liveUpside = livePrice > 0 ? ((ex.target_price / livePrice) - 1) * 100 : ex.upside_pct
    const liveRr = livePrice > ex.stop_loss ? (ex.target_price - livePrice) / (livePrice - ex.stop_loss) : 0

    // 结合盘中最新价动态校核状态，防止盘中大涨追高或破止损仍显示“立买”
    let liveStatus: EnrichedPick['liveStatus'] = pick.action_tier === 'buy_now' ? 'buy' : 'wait'
    let liveBadge = pick.action_badge
    if (livePrice <= ex.stop_loss * 1.01) {
      liveStatus = 'broken'
      liveBadge = '跌破止损·暂放弃'
    } else if (pick.action_tier === 'buy_now' && liveGap > 4.0) {
      liveStatus = 'chasing'
      liveBadge = '偏离买区·勿追高'
    }

    const firstBuyPrice = liveStatus === 'buy' ? Math.min(livePrice, ex.zone_high) : ex.zone_high

    // 计算单股上限下的「首仓 40%」手数与人民币金额
    const maxBudgetCny = capCny * (ex.suggested_weight_pct / 100)
    const firstBudgetCny = maxBudgetCny * 0.4
    const lotCostCny = Math.max(firstBuyPrice * ex.lot_size * (ex.fx_to_cny || 1), 1)
    const lots = Math.floor(firstBudgetCny / lotCostCny)
    const actualWan = (lots * lotCostCny) / 10000
    const sizingText = lots >= 1
      ? `${lots}${ex.lot_unit}(¥${actualWan.toFixed(1)}万)`
      : `1${ex.lot_unit}起(¥${(lotCostCny / 10000).toFixed(2)}万)`

    // 可视化标尺坐标映射（止损 -> 保守目标，留少许左右余量）
    const lo = Math.min(ex.stop_loss, ex.zone_low, livePrice) * 0.992
    const hi = Math.max(ex.target_price, ex.tp1_price || ex.target_price, livePrice) * 1.01
    const span = Math.max(hi - lo, 1e-6)
    const pctPos = (v: number) => Math.max(1, Math.min(99, ((v - lo) / span) * 100))

    return {
      pick,
      isBrowserLive,
      livePrice,
      liveChg,
      liveGap,
      liveStopDist,
      liveUpside,
      liveRr,
      firstBuyPrice,
      liveStatus,
      liveBadge,
      sizingText,
      ruler: {
        zoneStart: pctPos(ex.zone_low),
        zoneEnd: pctPos(ex.zone_high),
        nowPos: pctPos(livePrice),
        tp1Pos: ex.tp1_price ? pctPos(ex.tp1_price) : null,
      },
    }
  })
})

function rankClass(idx: number) {
  if (idx === 0) return 'is-gold'
  if (idx === 1) return 'is-silver'
  if (idx === 2) return 'is-bronze'
  return ''
}
function currencySign(cur?: string) {
  if (cur === 'HKD') return 'HK$'
  if (cur === 'USD') return '$'
  return '¥'
}
function fmtNum(v?: number | null, d = 2) {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d)
}
function fmtPct(v?: number | null) {
  return v == null || Number.isNaN(Number(v)) ? '—' : `${Number(v).toFixed(2)}%`
}
function fmtPctSigned(v?: number | null) {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`
}
function chgClass(v?: number | null) {
  if (v == null || Number.isNaN(Number(v)) || Number(v) === 0) return 'muted'
  return Number(v) > 0 ? 'up' : 'down'
}
</script>

<style scoped>
.bn-root { display: flex; flex-direction: column; gap: 12px; }
.bn-state { padding: 30px 14px; text-align: center; color: var(--muted); font-size: 13px; background: var(--surface); border: 1px solid var(--line); border-radius: 14px; }
.bn-error { display: flex; align-items: center; justify-content: center; gap: 10px; color: var(--status-danger); }

.bn-stance {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 14px;
  padding: 12px 15px; border-radius: 14px;
  background: var(--surface); border: 1px solid var(--line); box-shadow: var(--shadow);
  border-left: 4px solid var(--status-ok);
}
.bn-stance.lv-warn { border-left-color: var(--status-warn); }
.bn-stance.lv-danger { border-left-color: var(--status-danger); }
.bn-stance-main { display: flex; align-items: flex-start; gap: 10px; min-width: 0; flex: 1; }
.bn-stance-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--status-ok); margin-top: 6px; flex-shrink: 0; }
.bn-stance.lv-warn .bn-stance-dot { background: var(--status-warn); }
.bn-stance.lv-danger .bn-stance-dot { background: var(--status-danger); }
.bn-stance-title { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 13.5px; color: var(--ink); }
.bn-pos-pill {
  font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 999px;
  background: var(--brand-soft); color: var(--brand);
}
.bn-stance-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; font-size: 11.5px; color: var(--muted); }
.bn-stance-ops { flex-shrink: 0; }

.bn-toolbar {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 14px;
  padding: 10px 12px; box-shadow: var(--shadow);
}
.bn-buckets { display: flex; flex-wrap: wrap; gap: 6px; }
.bn-bucket-btn {
  display: inline-flex; align-items: center; gap: 6px;
  border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2);
  border-radius: 10px; padding: 6px 11px; font-size: 12.5px; font-weight: 700;
  cursor: pointer; font-family: inherit; transition: .14s;
}
.bn-bucket-btn:hover { border-color: var(--brand); color: var(--brand); }
.bn-bucket-btn.on { background: var(--brand); border-color: var(--brand); color: #fff; }
.bn-b-cnt { font-size: 11px; opacity: .82; background: rgba(255,255,255,.16); padding: 0 5px; border-radius: 999px; }
.bn-bucket-btn:not(.on) .bn-b-cnt { background: var(--surface-3); color: var(--muted); }

.bn-cap-box { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
.bn-cap-lbl { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 700; color: var(--muted); }
.bn-cap-input {
  width: 66px; height: 28px; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink);
  border-radius: 8px; padding: 0 7px; font-size: 12.5px; font-weight: 700; font-family: inherit;
}
.bn-cap-presets { display: inline-flex; gap: 4px; }
.bn-cap-chip {
  height: 26px; padding: 0 7px; border-radius: 7px; border: 1px solid var(--line);
  background: var(--surface-2); color: var(--muted); font-size: 11px; font-weight: 700; cursor: pointer; font-family: inherit;
}
.bn-cap-chip.on, .bn-cap-chip:hover { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }
.bn-lab-cta { text-decoration: none; display: inline-flex; align-items: center; }

.bn-bucket-desc { margin: -4px 2px 0; font-size: 12px; color: var(--muted); line-height: 1.55; }

.bn-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }

.bn-card {
  display: flex; flex-direction: column; gap: 11px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
  padding: 15px 16px; box-shadow: var(--shadow); min-width: 0;
  transition: border-color .15s, transform .15s;
}
.bn-card:hover { border-color: color-mix(in srgb, var(--brand) 55%, var(--line)); }
.bn-card.is-top { border-top: 3px solid var(--brand); }
.bn-card.is-broken { border-color: var(--status-danger); opacity: .86; }
.bn-card.is-chasing { border-color: var(--status-warn); }

.bn-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.bn-id { display: flex; align-items: flex-start; gap: 10px; min-width: 0; }
.bn-rank {
  min-width: 30px; height: 30px; border-radius: 9px;
  display: grid; place-items: center; font-size: 12px; font-weight: 850;
  background: var(--surface-3); color: var(--ink-2); flex-shrink: 0;
}
.bn-rank.is-gold { background: var(--rank-gold-bg); color: var(--rank-gold-fg); }
.bn-rank.is-silver { background: var(--rank-silver-bg); color: var(--rank-silver-fg); }
.bn-rank.is-bronze { background: var(--rank-bronze-bg); color: var(--rank-bronze-fg); }

.bn-name-wrap { min-width: 0; }
.bn-name-row { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
.bn-name { font-size: 16px; font-weight: 850; color: var(--ink); letter-spacing: -.2px; }
.bn-name:hover { color: var(--brand); text-decoration: underline; }
.bn-sym { font-size: 12px; color: var(--muted); font-weight: 700; }
.bn-mkt { font-size: 10px; font-weight: 800; padding: 0 5px; border-radius: 5px; background: var(--brand-soft); color: var(--brand); }
.bn-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
.bn-tag {
  font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 6px;
  background: var(--surface-2); border: 1px solid var(--line-soft); color: var(--muted);
}
.bn-tag.is-accent { background: var(--up-soft); color: var(--up); border-color: transparent; }

.bn-score-col { display: flex; flex-direction: column; align-items: flex-end; gap: 5px; flex-shrink: 0; }
.bn-status-pill {
  font-size: 11px; font-weight: 800; padding: 2px 9px; border-radius: 999px; white-space: nowrap;
}
.bn-status-pill.st-buy { background: var(--up-soft); color: var(--up); }
.bn-status-pill.st-wait { background: var(--status-ok-soft); color: var(--status-ok); }
.bn-status-pill.st-chasing { background: var(--status-warn-soft); color: var(--status-warn); }
.bn-status-pill.st-broken { background: var(--status-danger-soft); color: var(--status-danger); }

.bn-score-box { display: inline-flex; align-items: baseline; gap: 4px; }
.bn-score-lbl { font-size: 11px; color: var(--muted); font-weight: 700; }
.bn-score-val { font-size: 19px; font-weight: 850; color: var(--brand); line-height: 1; }

.bn-price-strip {
  display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 12px;
  padding: 8px 11px; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--line-soft);
}
.bn-px-main { display: inline-flex; align-items: baseline; gap: 4px; }
.bn-cur { font-size: 12px; color: var(--muted); font-weight: 700; }
.bn-px { font-size: 20px; font-weight: 850; color: var(--ink); }
.bn-chg { font-size: 12.5px; font-weight: 800; margin-left: 3px; }
.bn-src-tag { font-size: 10px; font-weight: 700; color: var(--muted-2); background: var(--surface); border: 1px solid var(--line); border-radius: 5px; padding: 0 4px; margin-left: 3px; }
.bn-headline { font-size: 12px; font-weight: 700; color: var(--ink-2); }

.bn-ruler-box { display: flex; flex-direction: column; gap: 7px; }
.bn-ruler-track {
  position: relative; height: 10px; border-radius: 999px;
  background: linear-gradient(90deg, color-mix(in srgb, var(--down) 22%, var(--surface-3)) 0%, var(--surface-3) 35%, color-mix(in srgb, var(--up) 18%, var(--surface-3)) 100%);
  border: 1px solid var(--line-soft);
}
.bn-ruler-zone {
  position: absolute; top: -1px; bottom: -1px; border-radius: 999px;
  background: color-mix(in srgb, var(--brand) 38%, transparent);
  border: 1px solid var(--brand);
}
.bn-ruler-tp1 {
  position: absolute; top: -2px; bottom: -2px; width: 2px;
  background: var(--status-warn); border-radius: 2px;
}
.bn-ruler-now {
  position: absolute; top: 50%; width: 12px; height: 12px;
  transform: translate(-50%, -50%); border-radius: 50%;
  background: var(--ink); border: 2px solid var(--surface);
  box-shadow: 0 0 0 2px var(--brand);
}
.bn-ruler-now.st-buy { background: var(--up); box-shadow: 0 0 0 2px var(--up); }
.bn-ruler-now.st-broken { background: var(--status-danger); box-shadow: 0 0 0 2px var(--status-danger); }
.bn-ruler-legend {
  display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 10px;
  font-size: 11px; font-weight: 700; color: var(--muted);
}
.bn-ruler-legend .brand { color: var(--brand); }

.bn-exec-grid {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px;
}
.bn-ex-cell {
  background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px;
  padding: 6px 8px; display: flex; flex-direction: column; gap: 2px; min-width: 0;
}
.bn-ex-cell .k { font-size: 10.5px; color: var(--muted); font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bn-ex-cell .v { font-size: 13.5px; font-weight: 850; color: var(--ink); }
.bn-ex-cell .s { font-size: 10.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.warn-txt { color: var(--status-warn); }

.bn-dims { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.bn-dim { display: flex; flex-direction: column; gap: 3px; }
.bn-dim-top { display: flex; justify-content: space-between; font-size: 11px; color: var(--muted); }
.bn-dim-top b { color: var(--ink-2); }
.bn-bar { height: 5px; border-radius: 999px; background: var(--surface-3); overflow: hidden; }
.bn-bar i { display: block; height: 100%; border-radius: 999px; background: var(--brand); }
.bn-bar i.is-muted { background: var(--muted-2); }

.bn-why { display: flex; flex-direction: column; gap: 6px; }
.bn-why-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; font-size: 12px; }
.bn-why-head b { color: var(--ink); }
.bn-fund-mini { display: flex; flex-wrap: wrap; gap: 8px; font-size: 11px; color: var(--muted); }
.bn-reasons { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 5px; }
.bn-reasons li { display: flex; align-items: flex-start; gap: 7px; font-size: 12px; line-height: 1.55; color: var(--ink-2); }
.bn-r-dim {
  flex-shrink: 0; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px;
  background: var(--brand-soft); color: var(--brand); margin-top: 2px;
}
.bn-r-txt { min-width: 0; }
.bn-hits { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 2px; }
.bn-hits-lbl { font-size: 11px; font-weight: 700; color: var(--muted); }
.bn-hit-chip {
  font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px;
  background: var(--status-ok-soft); color: var(--status-ok);
}

.bn-risk {
  display: flex; align-items: flex-start; gap: 7px;
  padding: 7px 10px; border-radius: 9px;
  background: var(--status-warn-soft);
  border: 1px solid color-mix(in srgb, var(--status-warn) 24%, transparent);
  font-size: 11.5px; line-height: 1.5; color: var(--status-warn);
}
.bn-risk-k { font-weight: 850; flex-shrink: 0; }

.bn-card-foot {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
  margin-top: auto; padding-top: 8px; border-top: 1px solid var(--line-soft);
}
.bn-card-foot a.tool-btn { text-decoration: none; display: inline-flex; align-items: center; }
.bn-card-foot .is-picked { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }
.bn-foot-link { font-size: 12px; font-weight: 700; color: var(--muted); margin-left: auto; }
.bn-foot-link + .bn-foot-link { margin-left: 10px; }
.bn-foot-link:hover { color: var(--brand); text-decoration: underline; }

.bn-method {
  background: var(--surface); border: 1px solid var(--line); border-radius: 14px;
  padding: 11px 15px; box-shadow: var(--shadow);
}
.bn-method summary {
  cursor: pointer; list-style: none; display: flex; justify-content: space-between; align-items: center; gap: 10px;
  font-size: 12.5px; font-weight: 800; color: var(--ink-2);
}
.bn-method summary::-webkit-details-marker { display: none; }
.bn-m-hint { font-size: 11.5px; font-weight: 700; color: var(--brand); flex-shrink: 0; }
.bn-method-body {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px;
  margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line-soft);
}
.bn-method-col h4 { margin: 0 0 7px; font-size: 12.5px; font-weight: 800; color: var(--ink); }
.bn-m-list { margin: 0; padding-left: 18px; font-size: 12px; color: var(--muted); line-height: 1.7; }
.bn-funnel-rows { display: flex; flex-direction: column; gap: 8px; }
.bn-f-head { display: flex; justify-content: space-between; font-size: 12px; color: var(--ink-2); margin-bottom: 3px; }

.bn-disclaimer { margin: 2px 2px 0; font-size: 11.5px; color: var(--muted-2); line-height: 1.6; }

.up { color: var(--up); }
.down { color: var(--down); }

@media (max-width: 980px) {
  .bn-grid, .bn-method-body { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .bn-exec-grid, .bn-dims { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .bn-foot-link { margin-left: 0; }
}
</style>
