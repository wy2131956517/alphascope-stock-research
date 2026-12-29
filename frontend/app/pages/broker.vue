<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至模拟交易台…</h1>
      <p class="tool-lead">AlphaScope 聚焦规则化投研、风控与模拟实盘验证，所有策略账户与委托跟踪均在「模拟交易台」统一管理。</p>
    </section>
    <div class="tool-card">
      <NuxtLink class="tool-btn primary" to="/realtime-paper">立即前往模拟交易台 →</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '交易台 · AlphaScope' })
onMounted(() => {
  navigateTo('/realtime-paper', { replace: true })
})
</script>
