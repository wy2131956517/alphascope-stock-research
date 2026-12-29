<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>工具与高级研究目录</h1>
      <p class="tool-lead">
        日常交易决策只需顶部 5 个主工作台；下方收录供深度复盘与量化校验使用的高级工具，已移除仅限本机或无权限的运维页。
      </p>
    </section>

    <div class="tool-ctl">
      <input v-model="q" class="tool-input" type="search" placeholder="搜索工具名称或用途" />
      <span class="tool-cnt">共 <b>{{ filtered.length }}</b> 个工具</span>
    </div>

    <div v-for="group in grouped" :key="group.name" class="tool-card">
      <h3>{{ group.name }}</h3>
      <div class="tool-grid3">
        <NuxtLink v-for="t in group.items" :key="t.to" :to="t.to" class="tl-item">
          <div class="tl-name">{{ t.label }} <span class="tool-tag">{{ t.tag }}</span></div>
          <div class="tl-desc">{{ t.desc }}</div>
        </NuxtLink>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

useHead({ title: '高级工具目录 · AlphaScope' })

const tools = [
  { group: '日常核心工作台', label: '今日决策驾驶舱', to: '/', tag: '首页', desc: '大盘温度、买区附近精选标的与风控纪律总览' },
  { group: '日常核心工作台', label: '统一选股器', to: '/screener', tag: '核心', desc: 'PE/股息/ROE/买区数值筛选、建仓点位与研报快查' },
  { group: '日常核心工作台', label: '单股建仓与做T', to: '/stock-calc', tag: '计算器', desc: '输入个人资金自动算 ATR 分批手数与做 T 买卖价' },
  { group: '日常核心工作台', label: '组合回测与寻优', to: '/portfolio-lab', tag: '组合', desc: '多股组合约束回测、真实 K 线买卖点与仓位寻优' },
  { group: '日常核心工作台', label: '模拟交易台', to: '/realtime-paper', tag: '模拟盘', desc: '实时行情盯市与各独立策略持仓/委托跟踪' },
  { group: '日常核心工作台', label: '策略信号池', to: '/strategies', tag: '信号', desc: '点击策略卡片直接查看最新命中的股票清单' },
  { group: '日常核心工作台', label: '龙虎榜席位', to: '/lhb', tag: '资金', desc: '今日游资明细、精英席位画像与跟单表现' },
  { group: '日常核心工作台', label: '全市场 F10 资料库', to: '/company-data', tag: '5500+股', desc: '全市场 A 股实时快照、主营亮点、F10、研报与分红' },

  { group: '进阶研究与量化体检', label: '三视角评分', to: '/horizons', tag: '短/中/长', desc: '短期博弈 / 中期波段 / 长期价值分歧对比' },
  { group: '进阶研究与量化体检', label: '估值矩阵', to: '/valuation-map', tag: '四象限', desc: '基本面质量 × 估值性价比散点定位' },
  { group: '进阶研究与量化体检', label: '板块景气', to: '/sectors', tag: '22 板块', desc: '行业板块景气度、买入占比与成分股对比' },
  { group: '进阶研究与量化体检', label: '因子 IC 诊断', to: '/optimizer', tag: '体检', desc: '各维度秩相关 IC、规则网格与前后半段稳健性校验' },
  { group: '进阶研究与量化体检', label: '量化验证中心', to: '/quant-center', tag: '审计', desc: '策略历史回测分档、未来函数审计与 10 年压测摘要' },
  { group: '进阶研究与量化体检', label: '单股策略回测', to: '/stock-opt', tag: '单股', desc: '单只标的 10 套规则样本外回测与可信度参考' },
  { group: '进阶研究与量化体检', label: '大资金示范方案', to: '/capital', tag: '3000万示例', desc: '高股息稳健组合现金垫、分红再投与压力情景示例' },
  { group: '进阶研究与量化体检', label: '历史快照对账', to: '/history', tag: '复盘', desc: '历史评分快照事后真实涨跌复核' },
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
.tl-item { display: block; background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 11px; padding: 11px 12px; transition: border-color .12s, transform .12s; text-decoration: none; }
.tl-item:hover { border-color: var(--brand); transform: translateY(-1px); }
.tl-name { font-size: 13px; font-weight: 800; color: var(--ink); display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.tl-desc { margin-top: 4px; font-size: 11.5px; line-height: 1.6; color: var(--muted); }
</style>
