<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至单股建仓与做T测算器…</h1>
      <p class="tool-lead">旧版建仓规划入口已整合进统一的「单股建仓与做T」工具，支持自定义资金与 ATR 分批手数测算。</p>
    </section>
    <div class="tool-card">
      <NuxtLink class="tool-btn primary" to="/stock-calc">立即前往建仓测算 →</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '跳转中 · AlphaScope' })
onMounted(() => {
  navigateTo('/stock-calc', { replace: true })
})
</script>
