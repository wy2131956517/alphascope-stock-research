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

async function init() {
  if (!el.value) return
  // 按需注册的 echarts 入口，且只在浏览器端动态加载，避免 SSR/构建期访问 DOM
  const { echarts } = await import('~/utils/echarts')
  chart = echarts.init(el.value)
  if (props.option) chart.setOption(props.option)
  ro = new ResizeObserver(() => chart && chart.resize())
  ro.observe(el.value)
}

onMounted(init)

// 不做 deep 遍历：scatterOption 是 computed，依赖变化会返回新对象触发更新
watch(
  () => props.option,
  (opt) => {
    if (chart && opt) chart.setOption(opt, true)
  },
)

onBeforeUnmount(() => {
  ro?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.echart { width: 100%; }
</style>