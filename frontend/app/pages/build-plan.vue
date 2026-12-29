<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>建仓规划已并入「AI 建仓测算」</h1>
      <p class="tool-lead">旧版建仓规划页只做跳转，现已直接合并到新门户的 AI 建仓测算页；若未自动跳转请点击下方按钮。</p>
    </section>
    <div class="tool-card">
      <a class="tool-btn primary" :href="href('ai-plan')" style="display:inline-flex;align-items:center;text-decoration:none">前往 AI 建仓测算 →</a>
      <NuxtLink class="tool-btn" to="/ai-plan" style="display:inline-flex;align-items:center;text-decoration:none;margin-left:8px">新路由 /ai-plan</NuxtLink>
    </div>
  </main>
</template>

<script setup lang="ts">
useHead({ title: '建仓规划已迁移 · AlphaScope' })
const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`
const href = (p: string) => `${base}${p.replace(/^\/+/, '')}`
let redirectTimer: ReturnType<typeof setTimeout> | null = null
onMounted(() => {
  redirectTimer = setTimeout(() => { window.location.replace(href('ai-plan')) }, 900)
})
onBeforeUnmount(() => {
  if (redirectTimer) clearTimeout(redirectTimer)
})
</script>