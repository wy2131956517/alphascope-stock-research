<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至统一选股器（建仓点位视图）…</h1>
      <p class="tool-lead">原 AI 建仓测算列表已合并至「统一选股器」的建仓点位视图，单股资金手数与做 T 测算请使用「单股建仓与做T」。</p>
    </section>
    <div class="tool-card" style="display:flex;gap:8px;flex-wrap:wrap">
      <NuxtLink class="tool-btn primary" to="/screener?view=plan">打开建仓点位视图 →</NuxtLink>
      <NuxtLink class="tool-btn" to="/stock-calc">单股建仓与做T计算器</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '建仓测算已整合 · AlphaScope' })
onMounted(() => {
  navigateTo('/screener?view=plan', { replace: true })
})
</script>
