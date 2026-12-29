<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>因子有效性验证 · 组合权重优化</h1>
      <p class="tool-lead">
        用样本内检查点回看每个评分因子到底有没有预测力。所有结论都来自过去约 15 个月的样本内统计，且未扣交易成本；它的用途是排除明显无效的规则，不是下一期的保证。
        <span class="muted">更新于 {{ payload?.updated_at || '—' }}</span>
      </p>
    </section>

    <p v-if="loading && !payload" class="tool-empty">正在加载优化器数据…</p>
    <div v-else-if="error && !payload" class="tool-error">
      因子验证数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refresh">重试</button>
    </div>
    <div v-else-if="!payload || !r?.ok" class="tool-error">因子验证暂不可用：{{ r?.reason || '暂无数据' }}</div>

    <template v-else>
      <div class="tool-kpis">
        <div class="tool-kpi"><div class="k">有效检查点</div><div class="v num">{{ r.sample?.checkpoints ?? '—' }}</div><div class="n">每 5 个交易日一个</div></div>
        <div class="tool-kpi"><div class="k">有效记录</div><div class="v num">{{ r.sample?.records ?? '—' }}</div><div class="n">股票 × 检查点</div></div>
        <div class="tool-kpi"><div class="k">股票池</div><div class="v num">{{ r.sample?.stocks ?? r.sample?.n_stocks ?? '—' }} 只</div><div class="n">{{ r.sample?.start || '—' }} → {{ r.sample?.end || '—' }}</div></div>
        <div class="tool-kpi" style="border-top-color:#d97706"><div class="k">样本长度</div><div class="v">约 15 个月</div><div class="n">样本内统计 · 多重比较风险</div></div>
      </div>

      <section class="tool-card">
        <h3>一、三个目标的推荐规则</h3>
        <div class="tool-grid3">
          <div v-for="o in r.objectives || []" :key="o.id" class="op-scheme">
            <div class="op-scheme-head"><span class="tool-tag brand">{{ o.title }}</span><span class="tool-sub">{{ o.sub }}</span></div>
            <div style="font-weight:800;font-size:13.5px;margin:6px 0">{{ o.rule_name }}</div>
            <div class="op-stats">
              <div><span>期均</span><b :class="chgClass(o.stats?.mean_pct)">{{ pct(o.stats?.mean_pct) }}</b></div>
              <div><span>胜率</span><b>{{ fmt(o.stats?.win_rate_pct) }}%</b></div>
              <div><span>最差</span><b class="down">{{ pct(o.stats?.worst_pct) }}</b></div>
              <div><span>样本期</span><b>{{ o.stats?.k }}</b></div>
            </div>
            <ul class="op-list">
              <li v-for="(x, i) in o.ops || []" :key="i">{{ x }}</li>
            </ul>
            <div v-if="o.note" class="tool-note" style="margin-top:8px">{{ o.note }}</div>
          </div>
        </div>
      </section>

      <section class="tool-card">
        <h3>二、关键发现</h3>
        <div class="op-findings">
          <div v-for="(f, i) in r.findings || []" :key="i" class="op-finding">
            <div class="op-finding-title">{{ i + 1 }}. {{ f.title }}</div>
            <div class="tool-sub" style="font-size:12.5px;line-height:1.75;margin-top:4px">{{ f.text }}</div>
          </div>
        </div>
      </section>

      <section class="tool-card">
        <h3>三、因子 IC（秩相关，按持有期）</h3>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead><tr><th>因子</th><th v-for="h in ['20', '60', '120']" :key="h" class="r">持有 {{ h }} 日 IC</th><th v-for="h in ['20', '60', '120']" :key="`t${h}`" class="r">t 值（{{ h }} 日）</th></tr></thead>
            <tbody>
              <tr v-for="ic in r.ic || []" :key="ic.key">
                <td><b>{{ ic.name }}</b><div class="tool-sub">{{ ic.key }}</div></td>
                <td v-for="h in ['20', '60', '120']" :key="h" class="r num" :class="signedClass(ic.by_h?.[h]?.ic)">{{ fmt(ic.by_h?.[h]?.ic, 3) }}</td>
                <td v-for="h in ['20', '60', '120']" :key="`t${h}`" class="r num">{{ fmt(ic.by_h?.[h]?.t, 2) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="tool-sub" style="margin-top:8px">IC 为正表示评分越高、后续收益越好；t 值绝对值超过约 2 才接近统计显著。</p>
      </section>

      <section class="tool-card">
        <h3>四、规则网格回测 <span class="tool-sub">共 {{ gridAll.length }} 条组合，展示排序后前 {{ gridTop.length }} 条</span></h3>
        <div class="tool-ctl">
          <select v-model="scope" class="tool-select">
            <option value="main">主池（A 股）</option>
            <option value="size">持股数分层（TopN）</option>
            <option value="">全部</option>
          </select>
          <select v-model="horizon" class="tool-select">
            <option value="">全部持有期</option>
            <option value="20">20 日</option>
            <option value="60">60 日</option>
            <option value="120">120 日</option>
          </select>
          <label class="op-check"><input v-model="robustOnly" type="checkbox" /> 只看前后半段都为正</label>
          <select v-model="gridSort" class="tool-select" style="margin-left:auto">
            <option value="mean_pct">按均值排序</option>
            <option value="win_rate_pct">按胜率排序</option>
            <option value="nonoverlap_ann_pct">按年化排序</option>
          </select>
          <span class="tool-cnt">命中 <b>{{ gridFiltered.length }}</b> 条</span>
        </div>
        <div class="tool-scroll" style="max-height:440px">
          <table class="tool-table">
            <thead>
              <tr>
                <th>范围</th><th>信号</th><th class="r">TopN</th><th class="r">持有期</th><th class="r">期数</th>
                <th class="r">均值</th><th class="r">中位数</th><th class="r">胜率</th><th class="r">前半段</th><th class="r">后半段</th><th class="r">非重叠年化</th><th>稳健</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(g, i) in gridTop" :key="i">
                <td class="tool-sub">{{ g.scope === 'main' ? '主池' : '持股数' }}</td>
                <td><b>{{ g.signal_name }}</b><div class="tool-sub">{{ g.desc }}</div></td>
                <td class="r num">{{ g.top_n ?? '全池' }}</td>
                <td class="r num">{{ g.horizon }} 日</td>
                <td class="r num">{{ g.k }}</td>
                <td class="r num" :class="chgClass(g.mean_pct)">{{ pct(g.mean_pct) }}</td>
                <td class="r num">{{ pct(g.median_pct) }}</td>
                <td class="r num">{{ fmt(g.win_rate_pct) }}%</td>
                <td class="r num" :class="chgClass(g.half1_mean_pct)">{{ pct(g.half1_mean_pct) }}</td>
                <td class="r num" :class="chgClass(g.half2_mean_pct)">{{ pct(g.half2_mean_pct) }}</td>
                <td class="r num" :class="chgClass(g.nonoverlap_ann_pct)">{{ pct(g.nonoverlap_ann_pct) }}</td>
                <td><span class="tool-tag" :class="g.robust ? 'ok' : ''">{{ g.robust ? '通过' : '未通过' }}</span></td>
              </tr>
              <tr v-if="!gridTop.length"><td colspan="12" class="tool-empty">没有匹配的规则</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="tool-card">
        <h3>五、分市场对比 <span class="tool-sub">全池等权 vs 财务安全度 Top10</span></h3>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead><tr><th>市场</th><th>策略</th><th v-for="h in ['20', '60', '120']" :key="h" class="r">{{ h }} 日均值 / 胜率 / 期数</th></tr></thead>
            <tbody>
              <template v-for="mk in ['A', 'HK', 'US']" :key="mk">
                <tr v-if="r.market_compare?.[mk]">
                  <td rowspan="2"><b>{{ mk === 'A' ? 'A 股' : mk === 'HK' ? '港股' : '美股' }}</b></td>
                  <td>全池等权</td>
                  <td v-for="h in ['20', '60', '120']" :key="h" class="r num">
                    <span :class="chgClass(r.market_compare[mk].pool?.[h]?.mean_pct)">{{ pct(r.market_compare[mk].pool?.[h]?.mean_pct) }}</span>
                    <span class="tool-sub"> / {{ fmt(r.market_compare[mk].pool?.[h]?.win_rate_pct) }}% / {{ r.market_compare[mk].pool?.[h]?.k ?? '—' }}</span>
                  </td>
                </tr>
                <tr v-if="r.market_compare?.[mk]">
                  <td>安全度 Top10</td>
                  <td v-for="h in ['20', '60', '120']" :key="h" class="r num">
                    <span :class="chgClass(r.market_compare[mk].safety10?.[h]?.mean_pct)">{{ pct(r.market_compare[mk].safety10?.[h]?.mean_pct) }}</span>
                    <span class="tool-sub"> / {{ fmt(r.market_compare[mk].safety10?.[h]?.win_rate_pct) }}% / {{ r.market_compare[mk].safety10?.[h]?.k ?? '—' }}</span>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </section>

      <section class="tool-card">
        <h3>六、口径与局限</h3>
        <ul class="op-list">
          <li v-for="(c, i) in r.caveats || []" :key="i">{{ c }}</li>
        </ul>
      </section>

      <p class="tool-foot">页面由 Nuxt 静态生成 · 数据来自策略回测报告 · 不构成投资建议。</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

useHead({ title: '因子验证 · AlphaScope' })

interface GridRow { scope?: string; signal_name?: string; desc?: string; top_n?: number | null; horizon?: number; k?: number; mean_pct?: number; median_pct?: number; win_rate_pct?: number; half1_mean_pct?: number; half2_mean_pct?: number; nonoverlap_ann_pct?: number; robust?: boolean }
interface OptimizerReport {
  ok?: boolean; reason?: string
  sample?: Record<string, any>
  ic?: Array<{ key: string; name: string; by_h?: Record<string, { ic?: number; t?: number; k?: number }> }>
  grid?: { main?: GridRow[]; size?: GridRow[] }
  market_compare?: Record<string, { pool?: Record<string, any>; safety10?: Record<string, any> }>
  objectives?: Array<Record<string, any>>
  findings?: Array<{ title: string; text: string }>
  caveats?: string[]
}
interface Payload { updated_at?: string; report?: OptimizerReport }

const { data: payload, error, loading, refresh } = usePortalData<Payload>('optimizer')
const r = computed(() => payload.value?.report || null)

const scope = ref('main')
const horizon = ref('')
const robustOnly = ref(false)
const gridSort = ref<'mean_pct' | 'win_rate_pct' | 'nonoverlap_ann_pct'>('mean_pct')
const gridAll = computed<GridRow[]>(() => [...(r.value?.grid?.main || []), ...(r.value?.grid?.size || [])])
const gridFiltered = computed(() => {
  const list = gridAll.value.filter((g) => {
    if (scope.value && g.scope !== scope.value) return false
    if (horizon.value && String(g.horizon) !== horizon.value) return false
    if (robustOnly.value && !g.robust) return false
    return true
  })
  const key = gridSort.value
  list.sort((a, b) => ((b[key] as number) ?? -1e9) - ((a[key] as number) ?? -1e9))
  return list
})
const gridTop = computed(() => gridFiltered.value.slice(0, 40))

function fmt(v?: number | null, d = 1) { return v == null ? '—' : Number(v).toFixed(d) }
function pct(v?: number | null) { return v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(2)}%` }
function chgClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
function signedClass(v?: number | null) { return v == null ? '' : v > 0 ? 'up' : v < 0 ? 'down' : '' }
</script>

<style scoped>
.op-scheme { border: 1px solid var(--line); border-radius: 12px; padding: 12px 13px; background: var(--surface-2); display: flex; flex-direction: column; }
.op-scheme-head { display: flex; justify-content: space-between; gap: 6px; align-items: center; flex-wrap: wrap; }
.op-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin: 8px 0; }
.op-stats div { background: var(--surface); border: 1px solid var(--line-soft); border-radius: 8px; padding: 5px 6px; text-align: center; }
.op-stats span { display: block; font-size: 10px; color: var(--muted); }
.op-stats b { display: block; font-size: 12.5px; margin-top: 2px; }
.op-list { margin: 6px 0 0; padding-left: 18px; font-size: 12px; line-height: 1.7; color: var(--ink-2); }
.op-list li { margin-bottom: 4px; }
.op-findings { display: flex; flex-direction: column; gap: 10px; }
.op-finding { border-left: 3px solid var(--brand); padding: 6px 10px; background: var(--surface-2); border-radius: 0 9px 9px 0; }
.op-finding-title { font-weight: 800; font-size: 13px; }
.op-check { display: inline-flex; gap: 5px; align-items: center; font-size: 12px; color: var(--muted); }
</style>