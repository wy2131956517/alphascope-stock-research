<template>
  <div v-if="code" class="sd-backdrop" @click.self="$emit('close')">
    <aside class="sd-panel" aria-label="股票实时详情">
      <header class="sd-head">
        <div>
          <div class="sd-title">
            <span class="sd-name">{{ q?.name || name || code }}</span>
            <span class="sd-code num">{{ code }}</span>
          </div>
          <div class="sd-sub">
            {{ q ? `行情时间 ${q.quoteTime || '—'} · 腾讯实时行情` : '等待实时行情…' }}
          </div>
        </div>
        <button class="sd-close" type="button" aria-label="关闭" @click="$emit('close')">✕</button>
      </header>

      <div class="sd-price-row">
        <div class="sd-price num" :class="clsOf(q?.change ?? fallbackChange)">{{ fmtPrice(q?.price ?? fallbackPrice) }}</div>
        <div class="sd-change num" :class="clsOf(q?.change ?? fallbackChange)">
          {{ q ? `${q.change > 0 ? '+' : ''}${fmtPrice(q.change)}` : '—' }}
          <span>{{ fmtPct(q?.pct ?? fallbackPct) }}</span>
        </div>
        <div v-if="q" class="sd-time-main">{{ q.quoteTime || '—' }}</div>
      </div>

      <div class="sd-grid">
        <div><span>今开</span><b class="num" :class="clsOf((q?.open || 0) - (q?.prev || 0))">{{ fmtPrice(q?.open) }}</b></div>
        <div><span>昨收</span><b class="num">{{ fmtPrice(q?.prev ?? prevClose) }}</b></div>
        <div><span>最高</span><b class="num up">{{ fmtPrice(q?.high) }}</b></div>
        <div><span>最低</span><b class="num down">{{ fmtPrice(q?.low) }}</b></div>
        <div><span>涨停</span><b class="num up">{{ fmtPrice(q?.limitUp) }}</b></div>
        <div><span>跌停</span><b class="num down">{{ fmtPrice(q?.limitDown) }}</b></div>
        <div><span>成交量</span><b class="num">{{ fmtVolumeHands(q?.volume) }}</b></div>
        <div><span>成交额</span><b class="num">{{ fmtAmountYi(q?.amount) }}</b></div>
        <div><span>换手率</span><b class="num">{{ q ? fmtPct(q.turnover, 2, false) : '—' }}</b></div>
        <div><span>振幅</span><b class="num">{{ q ? fmtPct(q.amplitude, 2, false) : '—' }}</b></div>
        <div><span>量比</span><b class="num">{{ q ? fmtNum(q.volRatio) : '—' }}</b></div>
        <div><span>均价</span><b class="num">{{ fmtPrice(q?.avg) }}</b></div>
        <div><span>外盘</span><b class="num up">{{ fmtVolumeHands(q?.outer) }}</b></div>
        <div><span>内盘</span><b class="num down">{{ fmtVolumeHands(q?.inner) }}</b></div>
      </div>

      <section class="sd-card">
        <h4>五档盘口</h4>
        <div v-if="q && (q.asks?.length || q.bids?.length)" class="sd-book">
          <div class="sd-book-col">
            <div class="sd-book-title">卖盘</div>
            <div v-for="(row, i) in askRows" :key="`a${i}`" class="sd-book-row">
              <span>卖{{ askRows.length - i }}</span>
              <b class="num" :class="clsOf(row.price - (q.prev || 0))">{{ fmtPrice(row.price) }}</b>
              <span class="num">{{ fmtInt(row.volume) }} 手</span>
            </div>
            <div v-if="!askRows.length" class="sd-empty">暂无卖盘</div>
          </div>
          <div class="sd-book-col">
            <div class="sd-book-title">买盘</div>
            <div v-for="(row, i) in bidRows" :key="`b${i}`" class="sd-book-row">
              <span>买{{ i + 1 }}</span>
              <b class="num" :class="clsOf(row.price - (q.prev || 0))">{{ fmtPrice(row.price) }}</b>
              <span class="num">{{ fmtInt(row.volume) }} 手</span>
            </div>
            <div v-if="!bidRows.length" class="sd-empty">暂无买盘</div>
          </div>
        </div>
        <div v-else class="sd-empty">等待实时五档盘口…</div>
      </section>

      <section class="sd-card">
        <h4>持有该股的策略账户 <span class="tool-sub">{{ holders.length }} 套</span></h4>
        <div v-if="holders.length" class="sd-holders">
          <button
            v-for="h in holders"
            :key="h.id"
            type="button"
            class="sd-holder"
            @click="$emit('open-account', h.id)"
          >
            <span class="sd-dot" :style="{ background: h.color }" />
            <span class="sd-holder-name">{{ h.name }}</span>
            <span class="sd-holder-num num">{{ fmtInt(h.shares) }} 股 · 市值 {{ fmtBig(h.marketValue) }}</span>
          </button>
        </div>
        <div v-else class="sd-empty">当前没有策略账户持有该标的。</div>
      </section>

      <section class="sd-actions">
        <NuxtLink class="tool-btn primary sm" :to="`/stock-calc?symbol=${encodeURIComponent(code)}`" @click="$emit('close')">算建仓 / 做T</NuxtLink>
        <NuxtLink class="tool-btn sm" :to="`/portfolio-lab?symbols=${encodeURIComponent(code)}`" @click="$emit('close')">加入组合回测</NuxtLink>
        <NuxtLink class="tool-btn sm" :to="`/company-data?code=${encodeURIComponent(code)}`" @click="$emit('close')">F10 档案</NuxtLink>
      </section>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { LiveQuote } from '~/types/realtime'
import { clsOf, fmtAmountYi, fmtBig, fmtInt, fmtPct, fmtPrice, fmtVolumeHands, fmtNum } from '~/utils/quant'

const props = defineProps<{
  code: string | null
  name?: string
  quote?: LiveQuote | null
  fallbackPrice?: number
  prevClose?: number
  fallbackPct?: number
  holders?: { id: string; name: string; color: string; shares: number; marketValue: number }[]
}>()

defineEmits<{ close: []; 'open-account': [id: string] }>()

const q = computed(() => props.quote || null)
const fallbackPrice = computed(() => props.fallbackPrice || 0)
const prevClose = computed(() => props.prevClose || props.fallbackPrice || 0)
const fallbackChange = computed(() => (props.fallbackPrice || 0) - (props.prevClose || props.fallbackPrice || 0))
const fallbackPct = computed(() => {
  const prev = props.prevClose || 0
  return props.fallbackPct ?? (prev > 0 && props.fallbackPrice ? (props.fallbackPrice / prev - 1) * 100 : 0)
})
const holders = computed(() => props.holders || [])
const askRows = computed(() => (q.value?.asks || []).slice().reverse())
const bidRows = computed(() => (q.value?.bids || []).slice())
</script>

<style scoped>
.sd-backdrop { position: fixed; inset: 0; z-index: 90; background: rgba(15, 23, 42, .38); display: flex; justify-content: flex-end; }
.sd-panel { width: min(430px, 100vw); height: 100%; overflow-y: auto; background: var(--surface); border-left: 1px solid var(--line); box-shadow: -12px 0 36px rgba(15, 23, 42, .18); padding: 16px 16px 28px; }
.sd-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.sd-title { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.sd-name { font-size: 18px; font-weight: 800; color: var(--ink); }
.sd-code { font-size: 12px; color: var(--muted); }
.sd-sub { font-size: 11px; color: var(--muted-2); margin-top: 3px; }
.sd-close { width: 30px; height: 30px; border-radius: 8px; border: 1px solid var(--line); background: var(--surface-2); color: var(--muted); cursor: pointer; font-size: 13px; }
.sd-close:hover { color: var(--ink); border-color: var(--brand); }
.sd-price-row { display: flex; align-items: baseline; gap: 10px; margin: 14px 0 10px; flex-wrap: wrap; }
.sd-price { font-size: 30px; font-weight: 800; line-height: 1.1; }
.sd-change { font-size: 14px; font-weight: 700; display: flex; gap: 6px; align-items: baseline; }
.sd-time-main { margin-left: auto; font-size: 11px; color: var(--muted-2); }
.sd-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 14px; border: 1px solid var(--line-soft); border-radius: 11px; padding: 6px 11px; background: var(--surface-2); }
.sd-grid > div { display: flex; justify-content: space-between; align-items: center; padding: 5px 0; border-bottom: 1px solid var(--line-soft); font-size: 12px; }
.sd-grid > div:nth-last-child(-n+2) { border-bottom: none; }
.sd-grid span { color: var(--muted); }
.sd-grid b { font-weight: 700; color: var(--ink); }
.sd-card { border: 1px solid var(--line-soft); border-radius: 11px; padding: 11px 12px; margin-top: 12px; }
.sd-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
.sd-book { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.sd-book-title { font-size: 11px; font-weight: 800; color: var(--muted); margin-bottom: 4px; }
.sd-book-row { display: grid; grid-template-columns: 34px 1fr auto; gap: 5px; font-size: 11.5px; padding: 2px 0; color: var(--muted); }
.sd-book-row b { font-weight: 700; text-align: right; }
.sd-book-row span:last-child { text-align: right; min-width: 58px; }
.sd-empty { font-size: 12px; color: var(--muted-2); padding: 6px 0; }
.sd-holders { display: flex; flex-direction: column; gap: 5px; }
.sd-holder { display: flex; align-items: center; gap: 7px; border: 1px solid var(--line-soft); background: var(--surface-2); border-radius: 8px; padding: 6px 8px; cursor: pointer; text-align: left; font: inherit; color: var(--ink-2); }
.sd-holder:hover { border-color: var(--brand); }
.sd-dot { width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto; }
.sd-holder-name { font-size: 12px; font-weight: 700; }
.sd-holder-num { margin-left: auto; font-size: 11px; color: var(--muted); white-space: nowrap; }
.sd-actions { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--line-soft); }
.sd-actions a { text-decoration: none; display: inline-flex; align-items: center; }
.sd-panel .up { color: var(--up) !important; }
.sd-panel .down { color: var(--down) !important; }
.sd-grid .up { color: var(--up) !important; }
.sd-grid .down { color: var(--down) !important; }
.flat { color: var(--muted); }
@media (max-width: 520px) {
  .sd-grid { grid-template-columns: 1fr; }
  .sd-grid > div:nth-last-child(-n+2) { border-bottom: 1px solid var(--line-soft); }
  .sd-grid > div:last-child { border-bottom: none; }
}
</style>