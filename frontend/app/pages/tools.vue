<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>全部工具</h1>
      <p class="tool-lead">
        原独立工具页已全部迁移进新门户，同一个顶部导航、同一套数据导出和静态构建流程。按你当前要做的事选入口即可。
      </p>
    </section>

    <div class="tool-ctl">
      <input v-model="q" class="tool-input" type="search" placeholder="搜索工具名称或用途" />
      <span class="tool-cnt">共 <b>{{ filtered.length }}</b> 个工具</span>
    </div>

    <div v-for="group in grouped" :key="group.name" class="tool-card">
      <h3>{{ group.name }}</h3>
      <div class="tool-grid3">
        <a v-for="t in group.items" :key="t.href" :href="href(t.href)" class="tl-item">
          <div class="tl-name">{{ t.label }} <span class="tool-tag">{{ t.tag }}</span></div>
          <div class="tl-desc">{{ t.desc }}</div>
        </a>
      </div>
    </div>

    <p class="tool-foot">所有工具页面均由 Nuxt 静态生成，数据来自同一份研报快照与策略回测结果 · 不构成投资建议。</p>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

useHead({ title: '全部工具 · AlphaScope' })

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const href = (p: string) => `${base}${p.replace(/^\/+/, '')}`

const tools = [
  { group: '投研总览', label: '工作台', href: 'index.html', tag: '首页', desc: '总览与所有入口' },
  { group: '投研总览', label: '三视角评分', href: 'horizons', tag: '评分', desc: '短期博弈 / 中期波段 / 长期价值评分与分歧榜' },
  { group: '投研总览', label: '条件选股', href: 'screener', tag: '筛选', desc: '全池搜索、筛选与排序' },
  { group: '投研总览', label: '研报库', href: 'report-index', tag: '644 份', desc: '逐股研报索引与筛选' },
  { group: '投研总览', label: '板块研究', href: 'sectors', tag: '板块', desc: '22 个板块的划分、均分与成分股' },
  { group: '投研总览', label: '估值地图', href: 'valuation-map', tag: '矩阵', desc: '质量 × 估值散点矩阵与标的明细' },
  { group: '资金与建仓', label: '3000万资金方案', href: 'capital', tag: '组合', desc: '资金计划总览、分批建仓与做 T 计划' },
  { group: '资金与建仓', label: 'AI 建仓测算', href: 'ai-plan', tag: '598 只', desc: 'AI 建仓方案列表与筛选' },
  { group: '资金与建仓', label: '建仓做 T 测算', href: 'stock-calc', tag: '计算器', desc: '输入资金与仓位上限，估算分批手数与做 T 收益' },
  { group: '量化与回测', label: '量化中心', href: 'quant-center', tag: '中心', desc: '实时权益、策略账户分组、历史验证与策略优选' },
  { group: '量化与回测', label: '组合约束回测', href: 'portfolio-lab', tag: '寻优', desc: '任意股票池、总资金、单票上限，自动比较买入持有 / 分批 / 做T共50组参数' },
  { group: '模拟与交易', label: '量化交易台', href: 'realtime-paper', tag: '实时', desc: '腾讯实时行情 5 秒刷新、34 套策略账户实时盯市与账户管理' },
  { group: '量化与回测', label: '单股策略回测', href: 'stock-opt', tag: '走步回测', desc: '587 只股票的最优策略、样本外收益与可信度' },
  { group: '量化与回测', label: '因子有效性', href: 'optimizer', tag: '验证', desc: '因子 IC、规则网格回测与稳健性检验' },
  { group: '量化与回测', label: '组合风险', href: 'portfolio', tag: '归因', desc: '权重方案净值、相对基准归因、板块权重与高相关对' },
  { group: '量化与回测', label: '策略榜单', href: 'strategies', tag: '榜单', desc: '区间收益、超额与胜率排名' },
  { group: '量化与回测', label: '历史验证', href: 'validation', tag: '门禁', desc: '验证进度、未来函数审计与基准对照' },
  { group: '模拟与交易', label: '纸面交易', href: 'paper-trading', tag: '回测', desc: '策略历史回测、基准与前向信号概况' },
  { group: '模拟与交易', label: '龙虎榜跟单', href: 'lhb', tag: '席位', desc: '今日榜单、elite 席位组合与跟单模拟' },
  { group: '模拟与交易', label: '历史复盘', href: 'history', tag: '对账', desc: '评分快照时间线、档位事后对账与评分变迁' },
  { group: '模拟与交易', label: '云端完整研报', href: 'cloud-report', tag: 'Actions', desc: '提交 Issue 由 GitHub Actions 生成完整研报' },
  { group: '资料与接入', label: '公司资料库', href: 'company-data', tag: '全市场', desc: 'A 股公司档案、快照、亮点、研报与分红' },
  { group: '资料与接入', label: '同花顺数据', href: 'ths-data', tag: '快照', desc: '研报摘要、盘中快讯与问财选股' },
  { group: '资料与接入', label: '券商接入准备', href: 'broker', tag: '清单', desc: '实盘前四道关、接口路径对比与上线检查清单' },
  { group: '资料与接入', label: 'TradingView 信号', href: 'tradingview', tag: 'Webhook', desc: '接收 TradingView 警报、幂等记账、CSV 导出与 T+5/T+20 评估' },
  { group: '本地 AI 实验室', label: '本地 AI 服务', href: 'ai-services', tag: '一键启动', desc: '管理 Docker、MongoDB、Redis 和 TradingAgents-CN，查看状态与日志' },
]

const q = ref('')
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return tools.filter((t) => !kw || `${t.label} ${t.desc} ${t.tag} ${t.group}`.toLowerCase().includes(kw))
})
const grouped = computed(() => {
  const map = new Map<string, typeof tools>()
  for (const t of filtered.value) {
    if (!map.has(t.group)) map.set(t.group, [])
    map.get(t.group)!.push(t)
  }
  return Array.from(map.entries()).map(([name, items]) => ({ name, items }))
})
</script>

<style scoped>
.tl-item { display: block; background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 11px; padding: 11px 12px; transition: border-color .12s, transform .12s; }
.tl-item:hover { border-color: var(--brand); transform: translateY(-1px); }
.tl-name { font-size: 13px; font-weight: 800; color: var(--ink); display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.tl-desc { margin-top: 4px; font-size: 11.5px; line-height: 1.6; color: var(--muted); }
</style>