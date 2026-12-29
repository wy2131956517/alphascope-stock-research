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
  '/': '今日决策工作台',
  '/screener': '选股研判 · 条件选股',
  '/horizons': '选股研判 · 三视角评分',
  '/valuation-map': '选股研判 · 估值矩阵',
  '/sectors': '选股研判 · 板块研究',
  '/history': '选股研判 · 历史对账',
  '/stock-calc': '建仓与操作 · 单股建仓做T',
  '/ai-plan': '建仓与操作 · 全池建仓参考',
  '/stock-opt': '建仓与操作 · 单股策略回测',
  '/capital': '建仓与操作 · 大资金方案',
  '/portfolio-lab': '组合实验 · 约束回测寻优',
  '/portfolio': '组合实验 · 自选池风控归因',
  '/realtime-paper': '量化与模拟 · 盘中交易台',
  '/quant-center': '量化与模拟 · 量化总览',
  '/paper-trading': '量化与模拟 · 日线回测榜',
  '/validation': '量化与模拟 · 统计验证闸门',
  '/strategies': '量化与模拟 · 策略信号库',
  '/optimizer': '量化与模拟 · 因子 IC 诊断',
  '/lhb': '资金与档案 · 龙虎榜跟单',
  '/company-data': '资金与档案 · 公司资料库',
  '/report-index': '资金与档案 · 深度研报库',
  '/ths-data': '资金与档案 · 快讯与研报',
  '/cloud-report': '资金与档案 · 云端生成研报',
  '/ai-services': '本机与接入 · 本地 AI 服务',
  '/tradingview': '本机与接入 · TradingView 信号',
  '/broker': '本机与接入 · 实盘接入清单',
  '/tools': '全部工具目录',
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