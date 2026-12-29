<template>
  <div ref="el" class="echart" :style="{ height }"></div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = withDefaults(defineProps<{ option: Record<string, any> | null; height?: string }>(), {
  height: '360px',
})

const el = ref<HTMLDivElement | null>(null)
let chart: any = null
let ro: ResizeObserver | null = null
let disposed = false

async function init() {
  if (!el.value || disposed) return
  // 按需注册的 echarts 入口，且只在浏览器端动态加载，避免 SSR/构建期访问 DOM
  const { echarts } = await import('~/utils/echarts')
  if (disposed || !el.value) return
  chart = echarts.init(el.value)
  if (props.option) chart.setOption(props.option, true)
  ro = new ResizeObserver(() => chart && !disposed && chart.resize())
  ro.observe(el.value)
}

onMounted(init)

watch(
  () => props.option,
  (opt) => {
    if (!chart || disposed) return
    if (opt) chart.setOption(opt, true)
    else chart.clear()
  },
)

onBeforeUnmount(() => {
  disposed = true
  ro?.disconnect()
  ro = null
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.echart { width: 100%; }
</style>