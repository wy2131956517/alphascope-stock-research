<template>
  <main class="home-wrap">
    <!-- 1. 大盘天气与情绪条 -->
    <section v-if="breadth" class="market-bar">
      <div class="mb-item mb-regime">
        <span class="mb-k">大盘温度</span>
        <b class="tool-tag" :class="regimeTagClass">{{ breadth.regime_label || '震荡' }}</b>
      </div>
      <div class="mb-item">
        <span class="mb-k">涨跌家数</span>
        <b class="num">
          <span class="up">{{ breadth.up_cnt ?? '—' }} 涨</span>
          <span class="mb-sep">/</span>
          <span class="down">{{ breadth.down_cnt ?? '—' }} 跌</span>
          <span v-if="breadth.up_ratio_pct != null" class="row-sub">（{{ fmt(breadth.up_ratio_pct, 1) }}%）</span>
        </b>
      </div>
      <div class="mb-item">
        <span class="mb-k">两市成交</span>
        <b class="num">{{ breadth.total_turnover_yi != null ? `${Math.round(breadth.total_turnover_yi).toLocaleString()} 亿` : '—' }}</b>
      </div>
      <div class="mb-item">
        <span class="mb-k">上证 / 沪深300</span>
        <b class="num">
          <span :class="chgClass(breadth.sh_chg_pct)">{{ fmtPct(breadth.sh_chg_pct) }}</span>
          <span class="mb-sep">/</span>
          <span :class="chgClass(breadth.csi300_chg_pct)">{{ fmtPct(breadth.csi300_chg_pct) }}</span>
        </b>
      </div>
      <div v-if="limitUp" class="mb-item">
        <span class="mb-k">涨停 / 炸板率</span>
        <b class="num">{{ limitUp.count ?? '—' }} 家 <span class="row-sub">/ {{ limitUp.broken_rate_pct != null ? `${fmt(limitUp.broken_rate_pct, 1)}%` : '—' }}</span></b>
      </div>
      <div class="mb-asof row-sub">快照 {{ overview?.data_asof || '—' }}</div>
    </section>

    <!-- 2. 顶部决策总览 -->
    <section class="hero-card">
      <div class="hero-main">
        <div class="hero-eyebrow">ALPHASCOPE · 个人投研决策台</div>
        <h1>今日决策驾驶舱</h1>
        <p class="lead">
          先看大盘温度与估值安全垫，再挑进入买区的优质标的，最后按个人资金分批建仓、严守止损。
        </p>
        <div class="hero-actions">
          <NuxtLink to="/screener?view=buynow" class="tool-btn primary">🔥 今日最该买 TOP 榜 →</NuxtLink>
          <NuxtLink to="/screener?view=core" class="tool-btn">全池条件选股</NuxtLink>
          <NuxtLink to="/stock-calc" class="tool-btn">单股建仓与做T</NuxtLink>
          <NuxtLink to="/portfolio-lab" class="tool-btn">组合回测与寻优</NuxtLink>
        </div>
      </div>

      <div class="hero-stats">
        <div class="hstat">
          <span class="hk">大盘广度与情绪</span>
          <b class="hv num">{{ breadth?.up_ratio_pct != null ? `${fmt(breadth.up_ratio_pct, 1)}%` : '—' }}</b>
          <span class="hs">{{ breadth?.regime_label || '研究池共 ' + (overview?.total ?? '—') + ' 只' }} · 成交 {{ breadth?.total_turnover_yi != null ? `${Math.round(breadth.total_turnover_yi).toLocaleString()}亿` : '—' }}</span>
        </div>

        <NuxtLink to="/screener?view=buynow" class="hstat hstat-link hstat-hot">
          <span class="hk">🔥 今日立即建仓精选 →</span>
          <b class="hv num up">{{ buyNow?.summary?.buy_now_count ?? buyZoneCount }}</b>
          <span class="hs">
            <template v-if="buyNow?.summary">
              通过 5 重排雷 · 等回踩 {{ buyNow.summary.limit_wait_count }} · 建议总仓 {{ buyNow.market_stance.suggested_total_pos }}
            </template>
            <template v-else>现价 ≤ 买区上沿 +3% 且综合分 ≥ 60</template>
          </span>
        </NuxtLink>

        <NuxtLink to="/screener?preset=value" class="hstat hstat-link">
          <span class="hk">低估高息防御标的 →</span>
          <b class="hv num">{{ valueDefCount }}</b>
          <span class="hs">0 &lt; PE ≤ 15 且股息率 ≥ 3%</span>
        </NuxtLink>

        <NuxtLink
          :to="leaderAccount ? `/realtime-paper?tab=terminal&account=${encodeURIComponent(leaderAccount.id)}` : '/realtime-paper'"
          class="hstat hstat-link"
        >
          <span class="hk">模拟盘领跑策略（单账户） →</span>
          <b class="hv num" :class="chgClass(leaderAccount?.totalRet)">
            {{ leaderAccount ? fmtPct(leaderAccount.totalRet) : '—' }}
          </b>
          <span class="hs">
            {{ leaderAccount ? `${leaderAccount.name}（各策略独立核算不合并）` : '加载中… · 各策略独立核算' }}
          </span>
        </NuxtLink>
      </div>
    </section>

    <!-- 3. 今日最值得立即买入 TOP 6 & 模拟盘单策略雷达 -->
    <section class="dash-grid">
      <article class="dash-card">
        <header class="card-head">
          <div>
            <h2>🔥 今日最值得立即买入 TOP 6（为什么买 + 点位）</h2>
            <p class="card-sub">
              5 重硬排雷（剔高风险/大额解禁/破位/过热/空头）+ 实证正 IC 评分 + 行业分散（同板块≤2）。
              <span v-if="buyNow?.quote_asof">行情参考 {{ liveConnected && liveQuoteClock ? `实时 ${liveQuoteClock}` : buyNow.quote_asof }}</span>
            </p>
          </div>
          <NuxtLink to="/screener?view=buynow" class="sec-more">完整 TOP 10 与理由 →</NuxtLink>
        </header>

        <div v-if="topBuyPicks.length" class="bn-home-list">
          <div v-for="(item, idx) in topBuyPicks" :key="item.pick.symbol" class="bn-home-item">
            <div class="bhi-top">
              <div class="bhi-left">
                <span class="bhi-rank num" :class="idx === 0 ? 'g1' : idx === 1 ? 'g2' : idx === 2 ? 'g3' : ''">#{{ idx + 1 }}</span>
                <div class="bhi-id">
                  <div class="bhi-name-row">
                    <a class="row-link" :href="href(item.pick.report_href)">{{ item.pick.name }}</a>
                    <span class="row-sub num">{{ item.pick.symbol }}</span>
                    <span class="bhi-chip">{{ item.pick.sector_name }}</span>
                    <span v-if="item.pick.regime === '上涨通道'" class="bhi-chip is-up">上涨通道</span>
                  </div>
                  <div class="bhi-headline">{{ item.pick.headline }}</div>
                </div>
              </div>
              <div class="bhi-right num">
                <div class="bhi-px-row">
                  <b class="bhi-px">{{ fmt(item.livePrice, item.pick.execution.price_nd) }}</b>
                  <span class="bhi-chg" :class="chgClass(item.liveChg)">{{ fmtPct(item.liveChg) }}</span>
                  <span class="bhi-score">{{ item.pick.buy_score.toFixed(1) }}分</span>
                </div>
                <div class="row-sub">
                  买区 {{ fmt(item.pick.execution.zone_low, item.pick.execution.price_nd) }}~{{ fmt(item.pick.execution.zone_high, item.pick.execution.price_nd) }}
                  · <span class="down">止损 {{ fmt(item.pick.execution.stop_loss, item.pick.execution.price_nd) }}</span>
                  <template v-if="item.pick.execution.tp1_price">
                    · <span class="up">TP1 {{ fmt(item.pick.execution.tp1_price, item.pick.execution.price_nd) }}</span>
                  </template>
                </div>
              </div>
            </div>

            <div class="bhi-why">
              <span v-if="item.pick.reasons[0]" class="bhi-why-txt">
                <b>核心依据：</b>{{ item.pick.reasons[0].text }}
              </span>
              <div class="bhi-ops">
                <span v-if="item.pick.strategy_hits.length" class="bhi-hit">{{ item.pick.strategy_hits.slice(0, 2).join(' · ') }}</span>
                <NuxtLink :to="`/stock-calc?symbol=${encodeURIComponent(item.pick.symbol)}`" class="calc-link">算仓位 →</NuxtLink>
              </div>
            </div>
          </div>

          <div class="bhi-foot">
            <NuxtLink to="/screener?view=buynow" class="tool-btn primary sm">
              展开 TOP 10 · 切换低估高息 / 波段 / 全市场 &amp; 算首仓手数 →
            </NuxtLink>
          </div>
        </div>
        <div v-else class="dash-empty">正在加载今日精选买点…</div>
      </article>

      <article class="dash-card">
        <header class="card-head">
          <div>
            <h2>🛡️ 独立策略模拟排行</h2>
            <p class="card-sub">按单策略账户累计收益率排序；各策略资金独立核算、不合并总收益。</p>
          </div>
          <NuxtLink to="/realtime-paper" class="sec-more">进入交易台 →</NuxtLink>
        </header>

        <div v-if="topAccounts.length" class="rank-list">
          <NuxtLink
            v-for="(a, idx) in topAccounts"
            :key="a.id"
            :to="`/realtime-paper?tab=terminal&account=${encodeURIComponent(a.id)}`"
            class="rank-row"
          >
            <span class="rank-no num">{{ idx + 1 }}</span>
            <div class="rank-main">
              <b>{{ a.name }}</b>
              <span class="row-sub">{{ a.group || a.horizon_label }} · 持仓 {{ a.posCount }} 只</span>
            </div>
            <div class="rank-val num">
              <b :class="chgClass(a.totalRet)">{{ fmtPct(a.totalRet) }}</b>
              <span class="row-sub" :class="chgClass(a.dayRet)">今日 {{ fmtPct(a.dayRet) }}</span>
            </div>
          </NuxtLink>
        </div>
        <div v-else class="dash-empty">正在加载模拟盘排行…</div>

        <div class="discipline-box">
          <b>交易纪律红线</b>
          <ul>
            <li>单股仓位上限 ≤ 10%~20%，单笔止损敞口控制在总权益 1.5% 以内。</li>
            <li>20 日乖离率 ≥ 15% 或 RSI ≥ 75 不追高，只在回踩理想买区时分批挂单。</li>
            <li>历史评分与回测仅供筛选与排雷参考，实盘前须结合财报与市场环境复核。</li>
          </ul>
        </div>
      </article>
    </section>

    <!-- 4. 3 步简洁决策流 -->
    <section class="block">
      <h2 class="sec-title">
        <span>3 步完成一次理性决策</span>
        <NuxtLink class="sec-more" to="/tools">高级工具目录 →</NuxtLink>
      </h2>

      <div class="flow-grid">
        <NuxtLink to="/screener?view=buynow" class="flow-card">
          <div class="flow-step">STEP 01</div>
          <div class="flow-name">今日最该买 / 条件选股 →</div>
          <div class="flow-desc">先看 5 重排雷后的「今日最该买」与逐股买入理由，再按 PE、股息率、ROE 与买区偏离深度筛选全池标的。</div>
        </NuxtLink>
        <NuxtLink to="/stock-calc" class="flow-card">
          <div class="flow-step">STEP 02</div>
          <div class="flow-name">单股建仓算手数 / 做T →</div>
          <div class="flow-desc">输入你的实际资金与仓位上限（自动记忆），直接给出 4 批建仓触发价、整手股数与日内 ATR 做 T 价位。</div>
        </NuxtLink>
        <NuxtLink to="/portfolio-lab" class="flow-card">
          <div class="flow-step">STEP 03</div>
          <div class="flow-name">组合回测与模拟盯盘 →</div>
          <div class="flow-desc">用多股组合实验验证回撤与仓位上限，在模拟交易台与策略信号池持续跟踪真实表现。</div>
        </NuxtLink>
      </div>
    </section>

    <p class="foot muted">
      AlphaScope · 红涨绿跌（A股口径）· 数据截止 {{ overview?.data_asof || '—' }} · 仅供量化研究与纪律复盘，不构成投资建议。
    </p>
  </main>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, watch } from 'vue'
import type { PortalOverview } from '~/types/portal'
import type { RealtimePaperPayload } from '~/types/realtime'
import type { BuyNowPayload } from '~/types/buy-now'
import { tcOf, useLiveQuotes } from '~/composables/useLiveQuotes'

useHead({ title: '今日决策驾驶舱 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : `${base}screener`)

const { data: overview } = usePortalData<PortalOverview>('overview')
const { data: screener } = useClientJson<any>('screener.json', { cache: true })
const { data: calcData } = useClientJson<any>('stock-calc.json', { cache: true })
const { data: buyNow } = useClientJson<BuyNowPayload>('buy-now.json', { cache: true })
const { data: rt } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: true })
const { quotes: liveQuotes, connected: liveConnected, lastFetchAt: liveQuoteClock, fetchQuotes, dispose } = useLiveQuotes()

watch(
  () => buyNow.value?.generated_at,
  (ts) => {
    if (!ts || typeof window === 'undefined') return
    const syms = (buyNow.value?.picks?.balanced || [])
      .filter((p) => p.market === 'A')
      .slice(0, 6)
      .map((p) => p.symbol)
    if (syms.length) fetchQuotes(syms)
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  dispose()
})

// 直接复用轻量 overview.json 内嵌的大盘广度与涨停情绪（彻底移除首屏 4.1MB manifest.json 拉取）
const breadth = computed(() => overview.value?.market_breadth || null)
const limitUp = computed(() => overview.value?.limit_up || null)

const regimeTagClass = computed(() => {
  const lbl = String(breadth.value?.regime_label || '')
  // 严格遵循 A 股红涨绿跌语义：偏热/偏强用红(up)，偏冷/偏弱用绿(down)，震荡用琥珀(warn)
  if (lbl.includes('热') || lbl.includes('强') || lbl.includes('牛') || lbl.includes('暖')) return 'up'
  if (lbl.includes('冷') || lbl.includes('弱') || lbl.includes('冰') || lbl.includes('熊')) return 'down'
  return 'warn'
})

const calcMap = computed(() => {
  const m = new Map<string, any>()
  for (const p of calcData.value?.plans || []) {
    if (p?.symbol) m.set(String(p.symbol), p)
  }
  return m
})

const allStocks = computed<any[]>(() => (Array.isArray(screener.value?.stocks) ? screener.value.stocks : []))

const buyZoneCount = computed(() =>
  allStocks.value.filter((s) => {
    const c = calcMap.value.get(String(s.symbol))
    const px = Number(s.price ?? 0)
    const zh = Number(c?.zone_high ?? 0)
    return px > 0 && zh > 0 && px <= zh * 1.03 && Number(s.overall_score ?? 0) >= 60
  }).length,
)

const valueDefCount = computed(() =>
  allStocks.value.filter((s) => {
    const pe = Number(s.pe_ttm ?? 0)
    const dy = Number(s.dividend_yield_pct ?? 0)
    return pe > 0 && pe <= 15 && dy >= 3
  }).length,
)

const topBuyPicks = computed(() => {
  const list = buyNow.value?.picks?.balanced || []
  return list.slice(0, 6).map((pick) => {
    const lq = pick.market === 'A' ? liveQuotes.value[tcOf(pick.symbol)] : undefined
    const livePrice = lq && lq.price > 0 ? lq.price : pick.price
    const liveChg = lq && lq.price > 0 ? lq.pct : (pick.change_pct ?? null)
    return { pick, livePrice, liveChg }
  })
})

const topAccounts = computed(() => {
  const accs = rt.value?.accounts || {}
  return Object.entries(accs)
    .map(([id, a]: [string, any]) => ({
      id,
      name: a.name || id,
      group: a.group || '',
      horizon_label: a.horizon_label || '',
      totalRet: Number(a.total_ret_pct ?? 0),
      dayRet: Number(a.day_ret_pct ?? 0),
      posCount: Array.isArray(a.positions) ? a.positions.length : Object.keys(a.positions || {}).length,
    }))
    .sort((a, b) => b.totalRet - a.totalRet)
    .slice(0, 5)
})

const leaderAccount = computed(() => topAccounts.value[0] || null)

function fmt(v?: number | null, d = 1) {
  return v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d)
}
function fmtPct(v?: number | null) {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}%`
}
function chgClass(v?: number | null) {
  if (v == null || Number.isNaN(Number(v)) || Number(v) === 0) return ''
  return Number(v) > 0 ? 'up' : 'down'
}
</script>

<style scoped>
.home-wrap { max-width: 1280px; margin: 0 auto; padding: 18px 20px 56px; }

.market-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 20px;
  padding: 10px 16px;
  margin-bottom: 14px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: var(--shadow);
  font-size: 12.5px;
}
.mb-item { display: inline-flex; align-items: center; gap: 7px; }
.mb-k { font-size: 11px; color: var(--muted); font-weight: 700; }
.mb-sep { color: var(--muted-2); margin: 0 3px; font-weight: 400; }
.mb-asof { margin-left: auto; }

.hero-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 18px;
  padding: 20px 24px;
  box-shadow: var(--shadow);
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 20px;
  align-items: center;
}
.hero-eyebrow {
  font-size: 11px; font-weight: 800; letter-spacing: .08em;
  color: var(--brand); text-transform: uppercase;
}
.hero-card h1 { font-size: 26px; font-weight: 850; letter-spacing: -.4px; margin: 6px 0 8px; }
.lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); margin: 0; }
.hero-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 15px; }
.hero-actions .tool-btn { display: inline-flex; align-items: center; }

.hero-stats {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;
}
.hstat {
  background: var(--surface-2); border: 1px solid var(--line-soft);
  border-radius: 13px; padding: 12px 14px;
  display: flex; flex-direction: column; gap: 4px;
  text-decoration: none;
}
.hstat-link { transition: border-color .14s, transform .14s; }
.hstat-link:hover { border-color: var(--brand); transform: translateY(-1px); }
.hstat-hot { border-color: color-mix(in srgb, var(--up) 28%, var(--line-soft)); }
.hstat-hot:hover { border-color: var(--up); }
.hk { font-size: 11px; font-weight: 700; color: var(--muted); }
.hv { font-size: 21px; font-weight: 850; color: var(--ink); line-height: 1.25; }
.hs { font-size: 11px; color: var(--muted-2); line-height: 1.45; }

.dash-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
  gap: 14px;
  margin-top: 16px;
}
.dash-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 16px 18px;
  box-shadow: var(--shadow);
  min-width: 0;
}
.card-head {
  display: flex; justify-content: space-between; align-items: flex-start; gap: 10px;
  margin-bottom: 12px;
}
.card-head h2 { margin: 0; font-size: 15px; font-weight: 800; color: var(--ink); }
.card-sub { margin: 3px 0 0; font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.dash-empty { padding: 24px 10px; text-align: center; color: var(--muted); font-size: 12.5px; }

.bn-home-list { display: flex; flex-direction: column; gap: 9px; }
.bn-home-item {
  padding: 10px 12px; border-radius: 12px;
  background: var(--surface-2); border: 1px solid var(--line-soft);
  display: flex; flex-direction: column; gap: 6px;
  transition: border-color .14s;
}
.bn-home-item:hover { border-color: color-mix(in srgb, var(--brand) 50%, var(--line)); }
.bhi-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.bhi-left { display: flex; align-items: flex-start; gap: 9px; min-width: 0; flex: 1; }
.bhi-rank {
  min-width: 26px; height: 26px; border-radius: 8px;
  display: grid; place-items: center; font-size: 11px; font-weight: 850;
  background: var(--surface-3); color: var(--ink-2); flex-shrink: 0; margin-top: 1px;
}
.bhi-rank.g1 { background: var(--rank-gold-bg); color: var(--rank-gold-fg); }
.bhi-rank.g2 { background: var(--rank-silver-bg); color: var(--rank-silver-fg); }
.bhi-rank.g3 { background: var(--rank-bronze-bg); color: var(--rank-bronze-fg); }
.bhi-id { min-width: 0; }
.bhi-name-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.bhi-chip {
  font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 6px;
  background: var(--surface); border: 1px solid var(--line); color: var(--muted);
}
.bhi-chip.is-up { background: var(--up-soft); border-color: transparent; color: var(--up); }
.bhi-headline { font-size: 12px; font-weight: 700; color: var(--ink-2); margin-top: 3px; line-height: 1.45; }
.bhi-right { text-align: right; flex-shrink: 0; }
.bhi-px-row { display: inline-flex; align-items: baseline; gap: 6px; }
.bhi-px { font-size: 15px; font-weight: 850; color: var(--ink); }
.bhi-chg { font-size: 12px; font-weight: 800; }
.bhi-score {
  font-size: 11px; font-weight: 800; padding: 1px 7px; border-radius: 999px;
  background: var(--brand-soft); color: var(--brand);
}
.bhi-why {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 12px;
  padding-top: 6px; border-top: 1px dashed var(--line); font-size: 11.5px; color: var(--muted);
}
.bhi-why-txt { min-width: 0; flex: 1; line-height: 1.5; }
.bhi-why-txt b { color: var(--ink-2); }
.bhi-ops { display: inline-flex; align-items: center; gap: 8px; flex-shrink: 0; }
.bhi-hit { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px; background: var(--status-ok-soft); color: var(--status-ok); }
.bhi-foot { margin-top: 4px; }
.bhi-foot a { text-decoration: none; display: inline-flex; align-items: center; }

.row-link { font-weight: 800; color: var(--ink); }
.row-link:hover { color: var(--brand); text-decoration: underline; }
.row-sub { font-size: 11px; color: var(--muted); line-height: 1.4; font-weight: 500; }
.calc-link { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.calc-link:hover { text-decoration: underline; }

.rank-list { display: flex; flex-direction: column; gap: 7px; }
.rank-row {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 11px; border-radius: 11px;
  background: var(--surface-2); border: 1px solid var(--line-soft);
  transition: border-color .14s;
  text-decoration: none;
}
.rank-row:hover { border-color: var(--brand); }
.rank-no {
  width: 22px; height: 22px; border-radius: 7px;
  background: var(--brand-soft); color: var(--brand);
  font-size: 11.5px; font-weight: 800; display: grid; place-items: center; flex-shrink: 0;
}
.rank-main { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.rank-main b { font-size: 13px; color: var(--ink); }
.rank-val { text-align: right; display: flex; flex-direction: column; flex-shrink: 0; }
.rank-val b { font-size: 13.5px; }

.discipline-box {
  margin-top: 12px; padding: 11px 13px; border-radius: 11px;
  background: var(--status-warn-soft);
  border: 1px solid color-mix(in srgb, var(--status-warn) 28%, transparent);
  font-size: 11.5px; color: var(--status-warn); line-height: 1.65;
}
.discipline-box ul { margin: 5px 0 0; padding-left: 17px; }

.block { margin-top: 20px; }
.sec-title { font-size: 15px; font-weight: 800; margin: 0 0 10px; color: var(--ink); display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.sec-more { font-size: 12px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.sec-more:hover { text-decoration: underline; }

.flow-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.flow-card {
  display: block;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 15px 16px;
  box-shadow: var(--shadow);
  text-decoration: none;
  transition: border-color .14s, transform .14s;
}
.flow-card:hover { border-color: var(--brand); transform: translateY(-1px); }
.flow-step { font-size: 10.5px; font-weight: 800; letter-spacing: .08em; color: var(--brand); }
.flow-name { font-size: 14px; font-weight: 800; color: var(--ink); margin-top: 5px; }
.flow-desc { font-size: 12px; color: var(--muted); line-height: 1.6; margin-top: 5px; }

.foot { font-size: 11.5px; color: var(--muted-2); margin-top: 22px; }

@media (max-width: 960px) {
  .hero-card, .dash-grid, .flow-grid { grid-template-columns: 1fr; }
  .mb-asof { margin-left: 0; }
}
@media (max-width: 720px) {
  .hero-card { padding: 16px; }
  .hero-card h1 { font-size: 21px; }
  .hero-stats { grid-template-columns: 1fr; }
  .bhi-top { flex-direction: column; }
  .bhi-right { text-align: left; }
}
</style>
