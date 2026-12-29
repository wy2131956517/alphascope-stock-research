<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至组合回测与寻优…</h1>
      <p class="tool-lead">组合权重、风控与回测分析已统一收敛至「组合回测与寻优」工作台。</p>
    </section>
    <div class="tool-card">
      <NuxtLink class="tool-btn primary" to="/portfolio-lab">立即前往组合回测 →</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '组合分析已整合 · AlphaScope' })
onMounted(() => {
  navigateTo('/portfolio-lab', { replace: true })
})
</script>
