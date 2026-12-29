<template>
  <main class="hz-wrap">
    <p v-if="loading" class="hz-loading">正在加载三视角数据…</p>
    <template v-else-if="payload">
      <h1 class="hz-h1">三视角多周期评分</h1>
      <p class="hz-lead">
        同一只股票，对短线交易者、波段操作者、长期投资者来说结论可以完全相反。这一页把原来的「一套五维综合分」拆成三套<b>互相独立</b>的评分：
        <b>短期博弈</b>（3–15 个交易日）、<b>中期波段</b>（1–6 个月）、<b>长期价值投资</b>（1–3 年）。
        每套有各自的维度、权重、分档和纪律位，都由研报快照里的真实字段按固定规则算出来，属于<b>规则化刻度，不是收益预测</b>。
      </p>

      <div class="hz-kpis">
        <div v-for="k in kpis" :key="k.id" class="hz-kpi" :style="{ '--c': k.color }">
          <div class="k">{{ k.name }} · {{ k.window }}</div>
          <div class="v">{{ k.avg != null ? k.avg : '—' }} 分</div>
          <div class="n">可评分 {{ k.count }}/{{ payload.total }} 只 · A 档 {{ k.aCount }} 只</div>
        </div>
      </div>

      <div class="hz-warn">
        <b>先看这条：</b>三套分之间<b>不能相加、不能跨视角比较</b>——某只票「长期 80 分、短期 35 分」的意思是「质地配得上长线，但眼下短线正在透支」，这正是拆三套评分的目的。
        本页所有分数都没有经过统计验证期（项目自测：原综合评分对 10/20/60 日收益的秩相关 t 值绝对值 &lt; 1.2，无显著性），权重是先验设定、没有按历史结果调参。
      </div>

      <section v-for="sec in sections" :key="sec.id">
        <h2 class="hz-h2" :style="{ '--c': sec.meta.color }">
          <span class="bar"></span>{{ sec.index }}、{{ sec.meta.name }}
          <span class="tag">{{ sec.meta.window }}</span>
          <span v-if="missCount(sec.data) > 0" class="hz-miss">有 {{ missCount(sec.data) }} 只因缺对应字段未评分（港股缺技术面序列时不给短期分）</span>
        </h2>
        <p class="hz-note">{{ sec.meta.lead }}</p>

        <details class="hz-details">
          <summary>评分维度与分档口径（点开查看）</summary>
          <div class="hz-2col">
            <div class="hz-card">
              <h4>评分维度与权重</h4>
              <table class="hz-mini">
                <thead><tr><th>维度</th><th style="text-align:right">权重</th><th>看什么</th></tr></thead>
                <tbody>
                  <tr v-for="d in sec.meta.dims" :key="d[0]">
                    <td><b>{{ d[0] }}</b></td>
                    <td class="r">{{ Math.round(d[2] * 100) }}%</td>
                    <td>{{ d[1] }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="hz-card">
              <h4>分档与当前分布</h4>
              <table class="hz-mini">
                <thead><tr><th>档位</th><th>含义 / 动作</th><th style="text-align:right">当前数量</th></tr></thead>
                <tbody>
                  <tr v-for="b in sec.data.bands" :key="b.grade">
                    <td><span class="hz-g" :class="'g' + b.grade">{{ b.grade }}</span><b>{{ sec.meta.names[b.grade] }}</b></td>
                    <td>{{ b.label }}</td>
                    <td class="r">{{ b.n }} 只</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </details>

        <div class="hz-card">
          <h4>本期榜单 Top {{ sec.data.top.length }}（按{{ sec.meta.name }}分排序）</h4>
          <div class="hz-scroll">
            <table class="hz-t">
              <thead>
                <tr><th>#</th><th>股票</th><th>评分 / 档位</th><th>观点（按该股实际数据生成）</th><th>纪律位 / 策略</th><th>标签</th></tr>
              </thead>
              <tbody>
                <tr v-for="(r, i) in sec.data.top" :key="r.symbol">
                  <td class="hz-rk">{{ i + 1 }}</td>
                  <td>
                    <a class="hz-nm" :href="reportHref(r.href)">{{ r.name }}</a>
                    <div class="hz-sub">{{ r.symbol }} · {{ r.market }}股 · {{ r.industry }}</div>
                  </td>
                  <td>
                    <div class="hz-sc">{{ fmt1(r.score) }}</div>
                    <div class="hz-lbl"><span class="hz-g" :class="'g' + r.grade">{{ r.grade }}</span>{{ r.label }}</div>
                  </td>
                  <td><div class="hz-view">{{ r.view }}</div></td>
                  <td><div class="hz-plan">{{ r.plan }}</div></td>
                  <td><div class="hz-tags"><span v-for="t in r.tags" :key="t" class="hz-tag">{{ t }}</span></div></td>
                </tr>
                <tr v-if="!sec.data.top.length"><td colspan="6" class="hz-empty">暂无数据</td></tr>
              </tbody>
            </table>
          </div>
          <details v-if="restChips(sec.data).length" class="hz-details">
            <summary>展开其余 {{ restChips(sec.data).length }} 只的评分（同榜排序）</summary>
            <div class="hz-chips">
              <span v-for="r in restChips(sec.data)" :key="r.symbol" class="hz-chip">{{ r.name }} <b>{{ fmt1(r.score) }}</b></span>
            </div>
          </details>
        </div>
      </section>

      <h2 class="hz-h2" style="--c:#7c3aed"><span class="bar"></span>四、三视角分歧榜 <span class="tag">多评分真正给不同结论的地方</span></h2>
      <p class="hz-note">
        同一套数据，三个视角给出相反结论的股票，才是需要单独盯着看的：长期分高、短期分低 = 好公司但眼下别追；短期分高、长期分低 = 纯短线资金博弈，别拿成「价值投资」。
      </p>
      <div class="hz-2col">
        <div class="hz-card">
          <h4>长期高 − 短期低（{{ pairs.long_over_short.length }} 只）</h4>
          <div class="hz-scroll">
            <table class="hz-mini">
              <thead><tr><th>股票</th><th style="text-align:right">短期</th><th style="text-align:right">中期</th><th style="text-align:right">长期</th><th>多评分结论</th></tr></thead>
              <tbody>
                <tr v-for="r in pairs.long_over_short" :key="r.symbol">
                  <td>
                    <a class="hz-nm" :href="reportHref(r.href)">{{ r.name }}</a>
                    <div class="hz-sub">{{ r.symbol }} · {{ r.industry }} · {{ priceText(r.price) }}</div>
                  </td>
                  <td class="r">{{ fmt1(r.short) }}</td>
                  <td class="r">{{ fmt1(r.mid) }}</td>
                  <td class="r">{{ fmt1(r.long) }}</td>
                  <td>{{ r.note }}</td>
                </tr>
                <tr v-if="!pairs.long_over_short.length"><td colspan="5" class="hz-empty">暂无数据</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="hz-card">
          <h4>短期高 − 长期低（{{ pairs.short_over_long.length }} 只）</h4>
          <div class="hz-scroll">
            <table class="hz-mini">
              <thead><tr><th>股票</th><th style="text-align:right">短期</th><th style="text-align:right">中期</th><th style="text-align:right">长期</th><th>多评分结论</th></tr></thead>
              <tbody>
                <tr v-for="r in pairs.short_over_long" :key="r.symbol">
                  <td>
                    <a class="hz-nm" :href="reportHref(r.href)">{{ r.name }}</a>
                    <div class="hz-sub">{{ r.symbol }} · {{ r.industry }} · {{ priceText(r.price) }}</div>
                  </td>
                  <td class="r">{{ fmt1(r.short) }}</td>
                  <td class="r">{{ fmt1(r.mid) }}</td>
                  <td class="r">{{ fmt1(r.long) }}</td>
                  <td>{{ r.note }}</td>
                </tr>
                <tr v-if="!pairs.short_over_long.length"><td colspan="5" class="hz-empty">暂无数据</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <h2 class="hz-h2" style="--c:#0891b2"><span class="bar"></span>五、全池三视角总表 <span class="tag">搜索 · 筛选 · 排序</span></h2>
      <p class="hz-note">
        把 {{ payload.rows.length }} 只标的的三套分放在一张表里：要按短期找强势股就按「短期」排序，要按长期找便宜的好公司就按「长期」排序；「档位」下拉可以只留下某一档。
      </p>
      <div class="hz-card">
        <div class="hz-chart-head">
          <b style="font-size:13.5px;">三视角分布图</b>
          <span style="font-size:11.5px;color:var(--muted);">横轴短期分 · 纵轴长期分 · 点颜色越蓝代表中期分越高；鼠标悬停看个股。下方筛选/搜索会同步更新。</span>
        </div>
        <div class="hz-scatter-wrap">
          <EChart :option="scatterOption" height="340px" />
        </div>

        <div class="hz-ctl">
          <input v-model="q" class="hz-input" type="search" placeholder="按名称或代码搜索" aria-label="按名称或代码搜索" />
          <select v-model="market" class="hz-select" aria-label="市场">
            <option value="">全部市场</option>
            <option v-for="opt in marketOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
          </select>
          <select v-model="grade" class="hz-select" aria-label="档位">
            <option value="">全部档位</option>
            <option value="A">A 档</option>
            <option value="B">B 档</option>
            <option value="C">C 档</option>
            <option value="D">D 档</option>
          </select>
          <select v-model="sortKey" class="hz-select" aria-label="排序">
            <option value="a">按短期分排序</option>
            <option value="b">按中期分排序</option>
            <option value="c">按长期分排序</option>
          </select>
          <span class="hz-cnt">命中 <b>{{ filteredRows.length }}</b> / {{ payload.rows.length }} 只</span>
        </div>

        <div class="hz-scroll">
          <table class="hz-t" style="min-width:760px;">
            <thead>
              <tr><th>股票</th><th style="text-align:right">短期</th><th style="text-align:right">中期</th><th style="text-align:right">长期</th><th>多评分结论</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in pagedRows" :key="r.sy + r.m">
                <td>
                  <a class="hz-nm" :href="reportHref(r.h)">{{ r.n }}</a>
                  <div class="hz-sub">{{ r.sy }} · {{ r.m }}股</div>
                </td>
                <td class="r">{{ fmt1(r.a) }}<div class="hz-lbl"><span class="hz-g" :class="'g' + (r.ga || 'NA')">{{ r.ga || '—' }}</span></div></td>
                <td class="r">{{ fmt1(r.b) }}<div class="hz-lbl"><span class="hz-g" :class="'g' + (r.gb || 'NA')">{{ r.gb || '—' }}</span></div></td>
                <td class="r">{{ fmt1(r.c) }}<div class="hz-lbl"><span class="hz-g" :class="'g' + (r.gc || 'NA')">{{ r.gc || '—' }}</span></div></td>
                <td style="font-size:12px;color:var(--ink-2);line-height:1.55;">{{ r.t }}</td>
              </tr>
              <tr v-if="!pagedRows.length"><td colspan="5" class="hz-empty">当前条件下没有匹配的标的</td></tr>
            </tbody>
          </table>
        </div>
        <div class="hz-pager">
          <button type="button" class="hz-page-btn" :disabled="page <= 1" @click="page -= 1">上一页</button>
          <span class="num">第 {{ page }} / {{ totalPages }} 页</span>
          <button type="button" class="hz-page-btn" :disabled="page >= totalPages" @click="page += 1">下一页</button>
          <span class="muted">每页 {{ PAGE_SIZE }} 条（共 {{ filteredRows.length }} 条）</span>
        </div>
      </div>

      <template v-if="validationBlocks.length">
        <h2 class="hz-h2" style="--c:#475569"><span class="bar"></span>附：三视角分的历史验证 <span class="tag">点时间回测 · 仅本地生成</span></h2>
        <p class="hz-note">
          用 2025-09 至 2026-12 的 62 个周频锚点，在每个锚点用当时可得的数据重建研报、重算三视角分，
          再算它与之后 N 日收益的横截面秩相关（IC）并对锚点取均值。|t| ≥ 2 视为统计上显著（加粗）。
        </p>
        <div v-for="blk in validationBlocks" :key="blk.label" class="hz-card" style="margin-top:8px;">
          <h4>{{ blk.label }}</h4>
          <div class="hz-scroll">
            <table class="hz-mini" style="min-width:620px;">
              <thead><tr><th>视角</th><th v-for="w in blk.windows" :key="w" style="text-align:right">{{ w }} 日</th></tr></thead>
              <tbody>
                <tr v-for="row in blk.rows" :key="row.name">
                  <td><b>{{ row.name }}</b></td>
                  <td v-for="w in blk.windows" :key="w" :style="row.cells[w]?.t != null && Math.abs(row.cells[w].t) >= 2 ? 'font-weight:800;color:var(--ink)' : ''">
                    <template v-if="row.cells[w]?.ic != null">
                      {{ signed3(row.cells[w]?.ic) }}<span style="color:var(--muted-2);font-size:10.5px;"> (t={{ signed2(row.cells[w]?.t) }})</span>
                    </template>
                    <template v-else>—</template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <div class="hz-lim">
        <h3>口径与局限（这些分能说明什么、不能说明什么）</h3>
        <ol>
          <li><b>验证结果（详见上方「附：历史验证」）。</b>用 2025-09 至 2026-12 的周频点时间回测：<b>中期波段分</b>对 20/60/120 日收益的信息系数为 0.042 / 0.077 / 0.041（t=2.05 / 4.06 / 2.05，全市场），60 日窗口显著；<b>短期博弈分</b>信息系数为负（t≈−1.6），没有正向预测力；<b>长期价值分</b>不显著。仅 A 股口径下中期 60 日 IC 0.041（t=1.92）属边缘显著。因此：中期分可作参考信号，短期分只当纪律刻度，长期分不做收益预测。</li>
          <li><b>三套分独立，不能相加。</b>短期分高 ≠ 长期可持有；长期分高 ≠ 现在能买。请按自己的持仓周期选对应那一栏看。</li>
          <li><b>权重是先验设定、没有调参。</b>短期把「过热」做成减分项，是因为把 RSI、乖离、九转、获利盘当看多信号会系统性重复计权；这条是先验规则，不是回测出来的最优解。</li>
          <li><b>缺数据的维度已剔除并重新归一。</b>缺技术面序列的标的（例如港股某次日线数据源失败）不给短期分（标「数据不足」），不能拿中期或长期分代替。</li>
          <li><b>数据来源：</b>每只股票最新一期研报快照（{{ payload.total }} 只）。研报快照本身更新时，三套分也随之下一次构建一起更新。</li>
        </ol>
      </div>
      <div class="hz-foot">页面由 Nuxt 4 静态生成 · 三视角评分模块 horizons.py · {{ payload.data_asof }}</div>
    </template>
    <p v-else class="hz-loading">数据暂未就绪，请稍后刷新页面。</p>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
// SSG 页面：构建期直接读取 public/data/horizons.json 生成真实内容（首屏不再空壳等 JSON）；
// 客户端水合复用 payload，不额外请求本地 API。

useHead({ title: '三视角评分 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p: string) => `${base}${p.replace(/^\/+/, '')}`
const reportHref = (h: string) => (h ? href(h) : '#')

interface TopRow {
  symbol: string; name: string; market: string; industry: string
  price: number | null; change_pct: number | null; score: number; grade: string
  label: string; view: string; plan: string; tags: string[]; href: string
}
interface BandRow { grade: string; label: string; n: number }
interface AllRow { symbol: string; name: string; score: number; grade: string; pct: number }
interface HorizonSection {
  name: string; window: string; count: number; avg: number | null
  bands: BandRow[]; top: TopRow[]; all: AllRow[]
}
interface PairRow {
  symbol: string; name: string; market: string; industry: string; price: number | null
  short: number | null; mid: number | null; long: number | null; gap: number; note: string; href: string
}
interface TableRow {
  n: string; sy: string; m: string; ab: string
  a: number | null; ga: string | null; b: number | null; gb: string | null; c: number | null; gc: string | null
  t: string; h: string
}
interface ValidationWindow { n_checkpoints?: number; ic?: number | null; ic_mean?: number; ic_std?: number; t?: number }
interface HorizonsPayload {
  schema_version: number; generated_at: string; data_asof: string; total: number
  horizons: {
    short: HorizonSection; mid: HorizonSection; long: HorizonSection
    pairs: { long_over_short: PairRow[]; short_over_long: PairRow[]; patched?: number }
  }
  rows: TableRow[]
  validation: { all?: Record<string, Record<string, ValidationWindow>>; a?: Record<string, Record<string, ValidationWindow>> } | null
}

const { data: payload, loading } = usePortalData<HorizonsPayload>('horizons')

const fmt1 = (v: number | null | undefined) => (v === null || v === undefined ? '—' : Number(v).toFixed(1))
const signed3 = (v: number | null | undefined) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(3)}`)
const signed2 = (v: number | null | undefined) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(2)}`)
const priceText = (v: number | null | undefined) => (typeof v === 'number' ? v.toFixed(2) : '—')

const metaList = [
  {
    id: 'short', index: '一', color: '#dc2626', name: '短期博弈', window: '3–15 个交易日',
    lead: '看的是「现在买，未来几天是别人抬轿还是我给上次的人接盘」：趋势动能要强、但必须没过热；量能资金要配合；离支撑近、离压力远才值得动手。',
    dims: [
      ['动量趋势', '均线排列 · MACD · ADX · OBV', 0.25],
      ['过热安全垫', 'RSI · 20日乖离 · 布林位置 · 九转 · 获利盘（越高越危险，反向计分）', 0.25],
      ['量能资金', '5日量比 · 主力资金 · 龙虎榜 · 人气排名', 0.20],
      ['位置赔率', '距支撑/压力 · 盈亏比 · 所属板块排名', 0.30],
    ] as [string, string, number][],
    names: { A: '可轻仓博弈', B: '等回踩 · 不追高', C: '观望 · 不参与', D: '回避 · 逢高减仓' } as Record<string, string>,
  },
  {
    id: 'mid', index: '二', color: '#2563eb', name: '中期波段', window: '1–6 个月（约 20–120 个交易日）',
    lead: '看的是「这波趋势还在不在、业绩和估值撑不撑得住」：趋势结构、业绩成长、估值性价比、风险排雷四项平均用力，任何一项拖后腿都会拉低总分。',
    dims: [
      ['趋势结构', '均线多空 · ADX · MACD · 60日涨幅', 0.30],
      ['业绩成长', '基本面分 · 净利同比', 0.25],
      ['估值性价比', '估值维度分 · 到合理估值的空间', 0.25],
      ['风险排雷', '风险等级 · 排雷红旗 · 质押 · Altman · F 分数 · 波动率', 0.20],
    ] as [string, string, number][],
    names: { A: '顺势持有 · 回踩加仓', B: '回踩低吸', C: '观望 · 等右侧信号', D: '规避 · 反弹减仓' } as Record<string, string>,
  },
  {
    id: 'long', index: '三', color: '#059669', name: '长期价值投资', window: '1–3 年',
    lead: '看的是「生意本身值不值这个价」：先看 ROE/ROIC/毛利率/F 分数这些质地指标，再看价格相对合理估值是贵还是便宜，最后看财务是否安全、成长与股东回报是否还在。短线涨跌在这个视角里权重为零。',
    dims: [
      ['生意质量', 'ROE · ROIC · 毛利率 · F 分数 · 质量评级', 0.35],
      ['估值与安全边际', '到合理估值空间 · PE 分位 · 股息率 · 估值判定 · 格雷厄姆数', 0.30],
      ['财务健康', '财务安全分 · 资产负债率', 0.20],
      ['成长与回报', '营收增速 · 净利增速 · 股息率', 0.15],
    ] as [string, string, number][],
    names: { A: '长期配置区', B: '合理持有 · 等更好价格', C: '高估 · 等估值回落', D: '不具长期价值' } as Record<string, string>,
  },
] as const

const emptySection: HorizonSection = { name: '', window: '', count: 0, avg: null, bands: [], top: [], all: [] }

const sections = computed(() => {
  if (!payload.value) return []
  return metaList.map((meta) => ({
    id: meta.id,
    index: meta.index,
    meta,
    data: payload.value!.horizons[meta.id as 'short' | 'mid' | 'long'] || emptySection,
  }))
})

const kpis = computed(() => {
  if (!payload.value) return []
  return metaList.map((meta) => {
    const s = payload.value!.horizons[meta.id as 'short' | 'mid' | 'long'] || emptySection
    return {
      id: meta.id, name: meta.name, window: meta.window, color: meta.color,
      avg: s.avg, count: s.count,
      aCount: (s.bands || []).find((b) => b.grade === 'A')?.n ?? 0,
    }
  })
})

const pairs = computed(() => payload.value?.horizons?.pairs || { long_over_short: [], short_over_long: [] })

const missCount = (s: HorizonSection) => (payload.value ? Math.max(0, payload.value.total - (s.count || 0)) : 0)
const restChips = (s: HorizonSection) => (s.all || []).slice((s.top || []).length)

// ---------- 全池筛选 / 排序 / ECharts 散点 ----------
const PAGE_SIZE = 50
const q = ref('')
const market = ref('')
const grade = ref('')
const sortKey = ref<'a' | 'b' | 'c'>('a')
const page = ref(1)
watch([q, market, grade, sortKey], () => {
  page.value = 1
})

function aBoardOf(sym: string) {
  const x = String(sym || '')
  if (x.startsWith('688') || x.startsWith('689')) return 'star'
  if (x.startsWith('300') || x.startsWith('301') || x.startsWith('302')) return 'chinext'
  if (x.startsWith('8') || x.startsWith('4') || x.startsWith('92')) return 'bse'
  if (x.startsWith('60')) return 'sh_main'
  if (x.startsWith('00')) return 'sz_main'
  return 'sz_main'
}
function matchABoard(board: string, sel: string) {
  const b = board || ''
  if (sel === 'sh') return b === 'sh_main' || b === 'star'
  if (sel === 'sz') return b === 'sz_main' || b === 'chinext'
  return b === sel
}

const marketOptions = computed(() => {
  const c: Record<string, number> = { A: 0, sh: 0, sz: 0, sh_main: 0, sz_main: 0, star: 0, chinext: 0, bse: 0, HK: 0, US: 0 }
  const inc = (k: string) => { c[k] = (c[k] ?? 0) + 1 }
  for (const r of payload.value?.rows || []) {
    if (r.m === 'A') {
      inc('A')
      const b = r.ab || aBoardOf(r.sy)
      c[b] = (c[b] ?? 0) + 1
      if (b === 'sh_main' || b === 'star') inc('sh')
      if (b === 'sz_main' || b === 'chinext') inc('sz')
    } else if (r.m === 'HK' || r.m === 'US') inc(r.m)
  }
  const opts: { value: string; label: string }[] = []
  if (c.A) {
    opts.push({ value: 'A', label: `A股 · 全部 (${c.A})` })
    opts.push({ value: 'A:sh', label: `A股 · 沪市 (${c.sh})` })
    opts.push({ value: 'A:sz', label: `A股 · 深市 (${c.sz})` })
    opts.push({ value: 'A:sh_main', label: `A股 · 沪市主板 (${c.sh_main})` })
    opts.push({ value: 'A:sz_main', label: `A股 · 深市主板 (${c.sz_main})` })
    opts.push({ value: 'A:star', label: `A股 · 科创板 (${c.star})` })
    opts.push({ value: 'A:chinext', label: `A股 · 创业板 (${c.chinext})` })
    if (c.bse) opts.push({ value: 'A:bse', label: `A股 · 北交所 (${c.bse})` })
  }
  if (c.HK) opts.push({ value: 'HK', label: `港股 (${c.HK})` })
  if (c.US) opts.push({ value: 'US', label: `美股 (${c.US})` })
  return opts
})

const filteredRows = computed(() => {
  const rows = payload.value?.rows || []
  const kw = q.value.trim().toLowerCase()
  const mk = market.value
  const gf = grade.value
  const out = rows.filter((r) => {
    if (kw && !`${r.n || ''}${r.sy || ''}`.toLowerCase().includes(kw)) return false
    if (mk) {
      if (mk.startsWith('A:')) {
        if (r.m !== 'A') return false
        if (!matchABoard(r.ab || aBoardOf(r.sy), mk.slice(2))) return false
      } else if (r.m !== mk) return false
    }
    if (gf && !(r.ga === gf || r.gb === gf || r.gc === gf)) return false
    return true
  })
  const key = sortKey.value
  out.sort((x, y) => {
    const a = x[key] as number | null
    const b = y[key] as number | null
    if (a === null || a === undefined) return 1
    if (b === null || b === undefined) return -1
    return b - a
  })
  return out
})

const totalPages = computed(() => Math.max(1, Math.ceil(filteredRows.value.length / PAGE_SIZE)))
watch(totalPages, (tp) => {
  if (page.value > tp) page.value = tp
})
const pagedRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE
  return filteredRows.value.slice(start, start + PAGE_SIZE)
})

const { palette: chartTheme } = useChartTheme()

const scatterOption = computed(() => {
  const ct = chartTheme.value
  const pts = filteredRows.value
    .filter((r) => r.a != null && r.c != null)
    .map((r) => {
      const mid = r.b ?? 0
      const color = mid >= 65 ? '#2563eb' : mid >= 50 ? '#0d9488' : mid >= 35 ? '#d97706' : '#94a3b8'
      return {
        value: [r.a, r.c, mid],
        name: r.n,
        symbol: r.sy,
        market: r.m,
        ga: r.ga, gb: r.gb, gc: r.gc, t: r.t,
        itemStyle: { color, opacity: 0.78 },
      }
    })
  return {
    animation: false,
    grid: { left: 52, right: 24, top: 30, bottom: 42 },
    tooltip: {
      trigger: 'item',
      backgroundColor: ct.tooltipBg,
      borderColor: ct.tooltipBorder,
      textStyle: { color: ct.tooltipText, fontSize: 11.5 },
      formatter: (p: any) => {
        const d = p.data
        return `<b>${d.name}</b> ${d.symbol} · ${d.market}股<br/>短期 ${fmt1(d.value[0])}（${d.ga || '—'}） · 中期 ${fmt1(d.value[2])}（${d.gb || '—'}） · 长期 ${fmt1(d.value[1])}（${d.gc || '—'}）${d.t ? '<br/>' + d.t : ''}`
      },
    },
    xAxis: {
      type: 'value', min: 0, max: 100, name: '短期分 →', nameLocation: 'end',
      nameTextStyle: { color: ct.muted, fontSize: 11, padding: [0, 0, 0, 8] },
      axisLine: { lineStyle: { color: ct.axisLine } },
      axisLabel: { color: ct.muted, fontSize: 10.5 },
      splitLine: { lineStyle: { color: ct.splitLine } },
    },
    yAxis: {
      type: 'value', min: 0, max: 100, name: '长期分',
      nameTextStyle: { color: ct.muted, fontSize: 11 },
      axisLine: { lineStyle: { color: ct.axisLine } },
      axisLabel: { color: ct.muted, fontSize: 10.5 },
      splitLine: { lineStyle: { color: ct.splitLine } },
    },
    series: [
      {
        type: 'scatter',
        symbolSize: 7,
        data: pts,
        emphasis: { itemStyle: { opacity: 1, borderColor: ct.text, borderWidth: 1.5 }, scale: 1.6 },
        markLine: {
          silent: true, symbol: 'none',
          lineStyle: { color: ct.muted, type: 'dashed' },
          label: { show: false },
          data: [{ xAxis: 60 }, { yAxis: 60 }],
        },
      },
    ],
  }
})

// ---------- 历史验证表 ----------
const validationBlocks = computed(() => {
  const v = payload.value?.validation
  if (!v) return []
  const windowsSet = new Set<string>()
  for (const hk of ['h_short', 'h_mid', 'h_long']) {
    for (const w of Object.keys((v.all || {})[hk] || {})) windowsSet.add(w)
  }
  const windows = Array.from(windowsSet).sort((a, b) => Number(a) - Number(b))
  if (!windows.length) return []
  const blocks: { label: string; windows: string[]; rows: { name: string; cells: Record<string, ValidationWindow> }[] }[] = []
  const specs: [string, string][] = [['all', '全市场（A+H+US）'], ['a', '仅 A 股']]
  for (const [key, label] of specs) {
    const tab = v[key as 'all' | 'a']
    if (!tab) continue
    const rows = ([['h_short', '短期博弈'], ['h_mid', '中期波段'], ['h_long', '长期价值']] as [string, string][]).map(([hk, nm]) => {
      const cells: Record<string, ValidationWindow> = {}
      for (const w of windows) cells[w] = (tab[hk] || {})[w] || {}
      return { name: nm, cells }
    })
    blocks.push({ label, windows, rows })
  }
  return blocks
})
</script>

<style scoped>
.hz-wrap { max-width: 1240px; margin: 0 auto; padding: 26px 22px 60px; }
.hz-h1 { font-size: 26px; font-weight: 800; letter-spacing: -.4px; margin: 6px 0 8px; }
.hz-lead { font-size: 13.5px; line-height: 1.75; color: var(--muted); max-width: 940px; }
.hz-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin: 20px 0 6px; }
.hz-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px; box-shadow: var(--shadow); border-top: 3px solid var(--c, #2563eb); }
.hz-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; letter-spacing: .3px; }
.hz-kpi .v { font-size: 20px; font-weight: 800; margin-top: 6px; color: var(--ink); }
.hz-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 4px; line-height: 1.5; }
.hz-warn { background: var(--status-warn-soft); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, transparent); border-radius: 12px; padding: 12px 16px; font-size: 12.5px; line-height: 1.75; color: var(--status-warn); margin: 16px 0 4px; }
.hz-h2 { font-size: 18px; font-weight: 800; margin: 38px 0 6px; display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
.hz-h2 .bar { width: 4px; height: 18px; border-radius: 2px; background: var(--c, #2563eb); }
.hz-h2 .tag { font-size: 11.5px; font-weight: 600; color: var(--muted); background: var(--line-soft); padding: 2px 8px; border-radius: 999px; }
.hz-note { font-size: 12.5px; color: var(--muted); line-height: 1.75; margin: 0 0 12px; max-width: 1000px; }
.hz-2col { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 12px; margin-bottom: 12px; }
.hz-card { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 12px 16px; box-shadow: var(--shadow); }
.hz-card h4 { margin: 0 0 8px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); letter-spacing: .3px; }
.hz-mini { border-collapse: collapse; width: 100%; font-size: 12px; }
.hz-mini th { color: var(--muted-2); font-weight: 700; text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--line-soft); }
.hz-mini td { padding: 5px 6px; border-bottom: 1px solid var(--line-soft); color: var(--ink-2); vertical-align: top; line-height: 1.55; }
.hz-mini td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }
.hz-mini tr:last-child td { border-bottom: none; }
.hz-scroll { overflow-x: auto; }
.hz-t { border-collapse: collapse; width: 100%; font-size: 12.5px; min-width: 1020px; }
.hz-t th { background: var(--surface-2); color: var(--muted); font-weight: 700; text-align: left; padding: 10px 11px; white-space: nowrap; border-bottom: 1px solid var(--line); }
.hz-t th.r, .hz-t td.r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.hz-t td { padding: 10px 11px; border-bottom: 1px solid var(--line-soft); vertical-align: top; }
.hz-t tr:last-child td { border-bottom: none; }
.hz-rk { color: var(--muted-2); font-weight: 700; font-variant-numeric: tabular-nums; }
.hz-nm { font-weight: 800; color: var(--ink); text-decoration: none; white-space: nowrap; }
.hz-nm:hover { text-decoration: underline; }
.hz-sub { font-size: 11px; color: var(--muted-2); margin-top: 3px; white-space: nowrap; }
.hz-sc { font-size: 17px; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1.1; }
.hz-lbl { font-size: 11px; color: var(--muted); margin-top: 3px; line-height: 1.45; }
.hz-g { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; margin-right: 4px; vertical-align: 2px; }
.gA { background: var(--up-soft); color: var(--up); }
.gB { background: var(--brand-soft); color: var(--brand); }
.gC { background: var(--status-warn-soft); color: var(--status-warn); }
.gD { background: var(--surface-3); color: var(--muted); }
.gNA { background: var(--surface-2); color: var(--muted-2); }
.hz-view { color: var(--ink-2); line-height: 1.6; font-size: 12.3px; max-width: 330px; }
.hz-plan { color: var(--ink); line-height: 1.6; font-size: 12.3px; max-width: 250px; }
.hz-tags { display: flex; flex-wrap: wrap; gap: 4px; max-width: 150px; }
.hz-tag { display: inline-block; font-size: 10.5px; padding: 1px 6px; border-radius: 6px; background: var(--surface-2); color: var(--ink-2); border: 1px solid var(--line); white-space: nowrap; }
.hz-miss { font-size: 10.5px; color: var(--status-warn); background: var(--status-warn-soft); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, transparent); border-radius: 6px; padding: 1px 6px; display: inline-block; margin-top: 4px; }
.hz-details { margin-top: 10px; }
.hz-details summary { cursor: pointer; font-size: 12px; color: var(--muted); font-weight: 700; padding: 4px 0; }
.hz-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.hz-chip { font-size: 11.5px; padding: 3px 8px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--line); color: var(--ink-2); white-space: nowrap; }
.hz-chip b { font-variant-numeric: tabular-nums; color: var(--ink); }
.hz-lim { margin-top: 20px; background: var(--surface); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, var(--line)); border-radius: 16px; padding: 16px 20px; }
.hz-lim h3 { margin: 0 0 8px; font-size: 14px; font-weight: 800; color: var(--status-warn); }
.hz-lim ol { margin: 0; padding-left: 20px; font-size: 12.5px; line-height: 1.85; color: var(--muted); }
.hz-foot { font-size: 11.5px; color: var(--muted-2); margin-top: 20px; }
.hz-ctl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
.hz-input, .hz-select {
  border: 1px solid var(--line); background: var(--surface); color: var(--ink);
  border-radius: 9px; padding: 7px 10px; font-size: 12.5px; font-family: inherit; height: 34px;
}
.hz-input { width: 190px; }
.hz-input:focus, .hz-select:focus { outline: none; border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-soft); }
.hz-cnt { font-size: 12px; color: var(--muted); margin-left: auto; }
.hz-pager { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; font-size: 12.5px; color: var(--ink-2); }
.hz-page-btn { border: 1px solid var(--line); background: var(--surface); color: var(--ink-2); border-radius: 9px; padding: 6px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer; }
.hz-page-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.hz-page-btn:disabled { opacity: .45; cursor: not-allowed; }
.hz-chart-head { padding: 12px 14px 0; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.hz-scatter-wrap { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 12px; margin: 10px 0 12px; padding: 8px 8px 2px; }
.hz-empty { color: var(--muted-2); }
.hz-loading { color: var(--muted); padding: 30px 0; }
@media (max-width: 720px) {
  .hz-h1 { font-size: 21px; }
  .hz-kpi .v { font-size: 17px; }
}
</style>