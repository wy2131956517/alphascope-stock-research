<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>进化复盘与经验卡中心</h1>
      <p class="tool-lead">
        融合 <b>五类市场周期 + 铁丝网过滤</b>、<b>三重障碍交易体检（MFE / MAE）</b>、<b>TP1 半仓锁利反事实对比</b>、<b>结构化经验卡记忆</b> 与 <b>硬风控闸门</b>，用历史真实成交持续修正买卖纪律。
        <span class="muted">数据截止 {{ data?.data_asof || '—' }} · 生成于 {{ data?.generated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载经验卡与三重障碍体检报告…</p>
    <div v-else-if="error && !data" class="tool-error">
      进化数据暂不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="reload">重试</button>
    </div>

    <template v-else-if="data">
      <!-- 1. 硬风控闸门与熔断状态条 -->
      <section class="tool-card ev-guard" :class="guardClass">
        <div class="ev-guard-head">
          <div>
            <h3>硬风控闸门状态</h3>
            <p class="tool-sub" style="margin:2px 0 0">
              Kill Switch 与单日亏损熔断（≤ -2.5%）仅拦截新开仓 <code>BUY</code>，不影响止损/平仓 <code>SELL</code>。
            </p>
          </div>
          <span class="tool-tag" :class="guardTagClass">{{ guardLabel }}</span>
        </div>
        <div class="ev-guard-grid">
          <div><span>Kill Switch</span><b>{{ gr?.kill_switch ? '已开启（暂停新开仓）' : '未开启（正常）' }}</b></div>
          <div><span>日亏熔断触发（≤-2.5%）</span><b :class="(gr?.daily_breaker_triggered?.length || 0) > 0 ? 'down' : ''">{{ gr?.daily_breaker_triggered?.length || 0 }} 个账户</b></div>
          <div><span>连亏 ≥3 笔降仓预警</span><b :class="(gr?.loss_streak_warnings?.length || 0) > 0 ? 'warn-txt' : ''">{{ gr?.loss_streak_warnings?.length || 0 }} 套策略</b></div>
          <div><span>深回撤预警（≤-15%）</span><b :class="(gr?.drawdown_alerts?.length || 0) > 0 ? 'down' : ''">{{ gr?.drawdown_alerts?.length || 0 }} 个账户</b></div>
        </div>
        <div v-if="(gr?.daily_breaker_triggered?.length || 0) > 0 || (gr?.loss_streak_warnings?.length || 0) > 0 || (gr?.drawdown_alerts?.length || 0) > 0" class="ev-alert-list">
          <span v-for="x in gr?.daily_breaker_triggered || []" :key="`d-${x.id}`" class="tool-tag bad">日亏熔断：{{ x.name }} {{ fmtPct(x.day_ret_pct) }}</span>
          <span v-for="x in gr?.loss_streak_warnings || []" :key="`s-${x.id}`" class="tool-tag warn">连亏 {{ x.loss_streak }} 笔：{{ x.name }}（建议降仓 50%）</span>
          <span v-for="x in gr?.drawdown_alerts || []" :key="`dd-${x.id}`" class="tool-tag bad">深回撤：{{ x.name }} {{ fmtPct(x.total_ret_pct) }}</span>
        </div>
      </section>

      <!-- 2. 三重障碍体检 + TP1 半仓出场实测对比 -->
      <div class="tool-kpis" style="margin-top:14px">
        <div class="tool-kpi">
          <div class="k">诊断交易笔数</div>
          <div class="v num">{{ sum?.total_diagnosed ?? 0 }}</div>
          <div class="n">当前保留 {{ sum?.kept_cards ?? 0 }} 张 · 压缩归档 {{ sum?.archived_cards ?? 0 }} 张</div>
        </div>
        <div class="tool-kpi">
          <div class="k">平均实现 R / MFE / MAE</div>
          <div class="v num" :class="chgClass(sum?.avg_realized_R)">{{ fmtR(sum?.avg_realized_R) }}</div>
          <div class="n">盘中最高 {{ fmtR(sum?.avg_mfe_R) }} · 最低 {{ fmtR(sum?.avg_mae_R) }}</div>
        </div>
        <div class="tool-kpi" style="border-top-color:var(--brand)">
          <div class="k">TP1 半仓扛 TP2 反事实 R</div>
          <div class="v num" :class="chgClass(sum?.avg_tp1_half_exit_R)">{{ fmtR(sum?.avg_tp1_half_exit_R) }}</div>
          <div class="n">较原出场 <b :class="chgClass(sum?.tp1_delta_R)">{{ fmtR(sum?.tp1_delta_R) }}</b>（延展20日持有 {{ fmtR(sum?.avg_hold_to_time_R) }}）</div>
        </div>
        <div class="tool-kpi">
          <div class="k">经验卡分布</div>
          <div class="v num"><span class="up">{{ sum?.win_cards ?? 0 }} 盈</span> / <span class="down">{{ sum?.loss_cards ?? 0 }} 亏</span></div>
          <div class="n">单侧满 {{ pol?.trigger_per_side ?? 45 }} 张自动压缩留 {{ pol?.keep_per_side ?? 30 }} 张</div>
        </div>
      </div>

      <section class="tool-card">
        <h3>反事实诊断分布 <span class="tool-sub">区分买点问题、铁丝网追高与出场卖飞</span></h3>
        <div class="ev-diag-bars">
          <div v-for="[tag, cnt] in diagEntries" :key="tag" class="ev-bar-row">
            <span class="ev-bar-lbl">{{ tag }}</span>
            <div class="ev-bar-track">
              <div class="ev-bar-fill" :class="diagBarClass(tag)" :style="{ width: `${Math.max(4, (cnt / maxDiag) * 100)}%` }" />
            </div>
            <span class="ev-bar-num num">{{ cnt }} 笔 ({{ sum?.total_diagnosed ? ((cnt / sum.total_diagnosed) * 100).toFixed(1) : '0.0' }}%)</span>
          </div>
          <div v-if="!diagEntries.length" class="tool-empty">暂无诊断记录</div>
        </div>
      </section>

      <!-- 3. 结构化经验卡库 -->
      <section class="tool-card">
        <div class="ev-lib-head">
          <h3>结构化经验卡库 <span class="tool-sub">共 {{ filteredCards.length }} 张 · 按市场周期与盈亏检索，排除 ±{{ pol?.exclude_overlap_days ?? 3 }} 日重叠</span></h3>
          <div class="tool-ctl" style="margin-bottom:0">
            <select v-model="regimeFilter" class="tool-select">
              <option value="">全部周期</option>
              <option v-for="r in regimeOptions" :key="r" :value="r">{{ r }} ({{ sum?.regime_counts?.[r] || 0 }})</option>
            </select>
            <select v-model="sideFilter" class="tool-select">
              <option value="">盈利 + 教训</option>
              <option value="win">仅盈利卡</option>
              <option value="loss">仅教训卡</option>
            </select>
            <select v-model="diagFilter" class="tool-select">
              <option value="">全部诊断</option>
              <option v-for="[tag] in diagEntries" :key="tag" :value="tag">{{ tag }}</option>
            </select>
          </div>
        </div>

        <div v-if="filteredCards.length" class="ev-cards">
          <article v-for="(c, i) in filteredCards.slice(0, 60)" :key="`${c.strategy_id}-${c.code}-${c.exit_date}-${i}`" class="ev-card" :class="c.side === 'win' ? 'is-win' : 'is-loss'">
            <header class="ev-card-top">
              <div>
                <a v-if="c.report_href" class="ev-name" :href="href(c.report_href)">{{ c.name }}</a>
                <b v-else class="ev-name">{{ c.name }}</b>
                <span class="tool-sub num" style="margin-left:6px">{{ c.code }}</span>
              </div>
              <div class="ev-tags">
                <span class="tool-tag">{{ c.regime }}</span>
                <span v-if="c.is_barbwire" class="tool-tag warn">铁丝网</span>
                <span class="tool-tag" :class="c.side === 'win' ? 'up' : 'down'">{{ c.diagnosis_tag }}</span>
              </div>
            </header>

            <div class="ev-meta num">
              {{ c.strategy_name }} · {{ c.entry_date }} → {{ c.exit_date }}（{{ c.hold_days }}日）
            </div>

            <div class="ev-metrics">
              <div><span>实现 R</span><b class="num" :class="chgClass(c.realized_R)">{{ fmtR(c.realized_R) }}</b></div>
              <div><span>MFE / MAE</span><b class="num">{{ fmtR(c.mfe_R) }} / {{ fmtR(c.mae_R) }}</b></div>
              <div><span>20日延展</span><b class="num" :class="chgClass(c.hold_to_time_R)">{{ fmtR(c.hold_to_time_R) }}</b></div>
              <div><span>TP1半仓仿真</span><b class="num" :class="chgClass(c.tp1_half_exit_R)">{{ fmtR(c.tp1_half_exit_R) }}</b></div>
            </div>

            <p class="ev-lesson">{{ c.lesson }}</p>

            <footer class="ev-card-foot">
              <span class="tool-sub num">MFE第{{ c.mfe_bar }}日 · 标签 {{ c.tb_label }} · 风险单位 {{ c.risk_pct }}%</span>
              <div>
                <a v-if="c.report_href" class="tool-link" :href="href(c.report_href)" style="margin-right:10px">研报</a>
                <NuxtLink class="tool-link" :to="`/stock-calc?symbol=${encodeURIComponent(c.code)}`">算仓位 →</NuxtLink>
              </div>
            </footer>
          </article>
        </div>
        <p v-else class="tool-empty">当前筛选条件下暂无经验卡。</p>
      </section>

      <!-- 4. 机制说明与归档预览 -->
      <section class="tool-card">
        <h3>进化机制与压缩归档说明</h3>
        <ul class="ev-notes">
          <li><b>零前视泄漏保证</b>：入场市场周期与波动特征严格仅使用入场日（含）之前的日线 OHLC 计算；检索相似经验卡时默认排除目标日前后 ±{{ pol?.exclude_overlap_days ?? 3 }} 个自然日重叠交易。</li>
          <li><b>压缩归档策略</b>：按「市场周期 × 盈亏」分组，任一分组达到 {{ pol?.trigger_per_side ?? 45 }} 张时，按信息量 <code>|realized_R| + 0.5 × |MFE_R - realized_R|</code> 自动保留前 {{ pol?.keep_per_side ?? 30 }} 张，其余 {{ sum?.archived_cards ?? 0 }} 张归档留痕不删除。</li>
          <li><b>客观口径提醒</b>：经验卡来自模拟盘历史平仓交易的三重障碍复盘，用于识别卖飞、被洗与铁丝网追高，不构成未来收益保证。</li>
        </ul>
      </section>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

useHead({ title: '进化经验卡 · AlphaScope' })

const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p?: string) => (p ? `${base}${p.replace(/^\/+/, '')}` : '#')

const { data, error, loading, reload } = useClientJson<any>('evolution.json', { cache: true })

const gr = computed(() => data.value?.guardrails || null)
const sum = computed(() => data.value?.summary || null)
const pol = computed(() => data.value?.compression_policy || null)
const cards = computed<any[]>(() => (Array.isArray(data.value?.cards) ? data.value.cards : []))

const guardClass = computed(() => {
  const s = gr.value?.status
  if (s === 'PAUSED') return 'is-paused'
  if (s === 'WARN') return 'is-warn'
  return ''
})
const guardTagClass = computed(() => {
  const s = gr.value?.status
  if (s === 'PAUSED') return 'bad'
  if (s === 'WARN') return 'warn'
  return 'ok'
})
const guardLabel = computed(() => {
  const s = gr.value?.status
  if (s === 'PAUSED') return '暂停新开仓'
  if (s === 'WARN') return '存在风险提示'
  return '全部正常'
})

const diagEntries = computed(() =>
  Object.entries((sum.value?.diagnosis_counts || {}) as Record<string, number>).sort((a, b) => b[1] - a[1]),
)
const maxDiag = computed(() => Math.max(1, ...diagEntries.value.map(([, n]) => n)))

const regimeOptions = computed(() => Object.keys(sum.value?.regime_counts || {}))
const regimeFilter = ref('')
const sideFilter = ref('')
const diagFilter = ref('')

const filteredCards = computed(() =>
  cards.value.filter((c) => {
    if (regimeFilter.value && c.regime !== regimeFilter.value) return false
    if (sideFilter.value && c.side !== sideFilter.value) return false
    if (diagFilter.value && c.diagnosis_tag !== diagFilter.value) return false
    return true
  }),
)

function diagBarClass(tag: string) {
  if (tag === '纪律达标') return 'is-ok'
  if (tag === '铁丝网追高' || tag === '浮盈大幅回吐') return 'is-bad'
  return 'is-warn'
}
function fmtR(v?: number | null) {
  if (v == null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(2)}R`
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
.ev-guard.is-paused { border-color: color-mix(in srgb, var(--status-danger) 45%, transparent); }
.ev-guard.is-warn { border-color: color-mix(in srgb, var(--status-warn) 45%, transparent); }
.ev-guard-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.ev-guard-head h3 { margin: 0; }
.ev-guard-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px; margin-top: 10px; }
.ev-guard-grid div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px; padding: 8px 10px; display: flex; flex-direction: column; gap: 2px; }
.ev-guard-grid span { font-size: 11px; color: var(--muted); }
.ev-guard-grid b { font-size: 13px; color: var(--ink); }
.warn-txt { color: var(--status-warn) !important; }
.ev-alert-list { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }

.ev-diag-bars { display: flex; flex-direction: column; gap: 8px; }
.ev-bar-row { display: grid; grid-template-columns: 108px minmax(0, 1fr) 118px; gap: 10px; align-items: center; font-size: 12.5px; }
.ev-bar-lbl { font-weight: 700; color: var(--ink-2); }
.ev-bar-track { height: 10px; border-radius: 999px; background: var(--surface-2); border: 1px solid var(--line-soft); overflow: hidden; }
.ev-bar-fill { height: 100%; border-radius: 999px; background: var(--brand); }
.ev-bar-fill.is-ok { background: var(--status-ok); }
.ev-bar-fill.is-warn { background: var(--status-warn); }
.ev-bar-fill.is-bad { background: var(--status-danger); }
.ev-bar-num { text-align: right; color: var(--muted); }

.ev-lib-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.ev-lib-head h3 { margin: 0; }
.ev-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 10px; }
.ev-card {
  background: var(--surface-2); border: 1px solid var(--line); border-radius: 12px; padding: 12px 13px;
  display: flex; flex-direction: column; gap: 7px;
  border-left: 3px solid var(--line);
}
.ev-card.is-win { border-left-color: var(--up); }
.ev-card.is-loss { border-left-color: var(--down); }
.ev-card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.ev-name { font-size: 13.5px; font-weight: 800; color: var(--ink); }
.ev-tags { display: flex; flex-wrap: wrap; gap: 4px; justify-content: flex-end; }
.ev-meta { font-size: 11px; color: var(--muted-2); }
.ev-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.ev-metrics div { background: var(--surface); border: 1px solid var(--line-soft); border-radius: 7px; padding: 5px 6px; text-align: center; }
.ev-metrics span { display: block; font-size: 10px; color: var(--muted); }
.ev-metrics b { display: block; font-size: 11.5px; margin-top: 1px; }
.ev-lesson { margin: 0; font-size: 12px; line-height: 1.55; color: var(--ink-2); }
.ev-card-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding-top: 4px; border-top: 1px dashed var(--line); font-size: 11.5px; }
.ev-notes { margin: 6px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.75; color: var(--ink-2); }
@media (max-width: 640px) {
  .ev-bar-row { grid-template-columns: 84px minmax(0, 1fr) 86px; }
  .ev-metrics { grid-template-columns: repeat(2, 1fr); }
}
</style>
