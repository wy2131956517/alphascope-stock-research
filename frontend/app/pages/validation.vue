<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至量化验证中心…</h1>
      <p class="tool-lead">历史验证分档、未来函数审计与实盘闸门已统一收敛至「量化中心」。</p>
    </section>
    <div class="tool-card">
      <NuxtLink class="tool-btn primary" to="/quant-center">立即前往量化中心 →</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '历史验证已整合 · AlphaScope' })
onMounted(() => {
  navigateTo('/quant-center', { replace: true })
})
</script>
