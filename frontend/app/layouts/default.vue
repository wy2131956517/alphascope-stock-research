<template>
  <div class="app-shell">
    <AppHeader :subtitle="subtitle" />
    <slot />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const titles: Record<string, string> = {
  '/horizons': '三视角评分',
  '/': '工作台',
  '/quant-center': '量化中心',
  '/paper-trading': '纸面交易',
  '/screener': '条件选股',
  '/strategies': '策略榜单',
  '/validation': '历史验证',
  '/capital': '3000万资金方案',
  '/ai-plan': 'AI建仓测算',
  '/report-index': '研报库',
  '/paper': '量化模拟盘',
  '/realtime-paper': '量化交易台',
  '/stock-opt': '单股策略回测',
  '/stock-calc': '单股建仓与做T',
  '/sectors': '板块研究',
  '/valuation-map': '估值地图',
  '/history': '历史复盘',
  '/optimizer': '因子验证',
  '/portfolio': '组合风险',
  '/lhb': '龙虎榜跟单',
  '/ths-data': '同花顺数据',
  '/company-data': '公司资料库',
  '/broker': '券商接入准备',
  '/cloud-report': '云端完整研报',
  '/tools': '全部工具',
  '/ai-services': '本地 AI 服务',
  '/build-plan': '建仓规划',
}
const subtitle = computed(() => titles[route.path] || '')
</script>

<script lang="ts">
export default { name: 'DefaultLayout' }
</script>

<style>
.app-shell { min-height: 100vh; }
</style>