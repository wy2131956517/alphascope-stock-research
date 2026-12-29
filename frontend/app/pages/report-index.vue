<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至统一选股器（研报快查视图）…</h1>
      <p class="tool-lead">研报库索引已整合进「统一选股器」的研报快查视图，支持综合筛选并一键直达完整研报。</p>
    </section>
    <div class="tool-card">
      <NuxtLink class="tool-btn primary" to="/screener?view=report">打开研报快查视图 →</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '研报库已整合 · AlphaScope' })
onMounted(() => {
  navigateTo('/screener?view=report', { replace: true })
})
</script>
