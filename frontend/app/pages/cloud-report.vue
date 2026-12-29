<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>正在跳转至工具目录…</h1>
      <p class="tool-lead">远程研报触发为维护者专用流程，日常选股、建仓与全市场 F10 资料请从顶部主工作台或工具目录进入。</p>
    </section>
    <div class="tool-card" style="display:flex;gap:8px;flex-wrap:wrap">
      <NuxtLink class="tool-btn primary" to="/tools">打开工具目录 →</NuxtLink>
      <NuxtLink class="tool-btn" to="/company-data">全市场 F10 资料库</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '工具目录 · AlphaScope' })
onMounted(() => {
  navigateTo('/tools', { replace: true })
})
</script>
