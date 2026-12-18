<script setup lang="ts">
import type { NuxtError } from '#app'

const props = defineProps<{ error: NuxtError }>()
const runtimeConfig = useRuntimeConfig()
const homeHref = computed(() => {
  const base = (runtimeConfig.app.baseURL as string) || '/'
  return base.endsWith('/') ? base : `${base}/`
})
useHead({ title: '页面未找到 · AlphaScope' })
</script>

<template>
  <main class="tool-wrap" style="padding-top:56px">
    <section class="tool-card" style="max-width:520px;margin:0 auto;text-align:center">
      <div class="tool-sub num" style="font-size:13px;letter-spacing:.12em">{{ error.statusCode || 404 }}</div>
      <h1 style="margin:8px 0 6px;font-size:24px">{{ error.statusCode === 404 ? '页面不存在' : '页面暂时无法访问' }}</h1>
      <p class="tool-sub" style="margin:0 auto 16px;max-width:420px;line-height:1.7">
        {{ error.statusCode === 404 ? '该地址可能已经迁移或下线，可以从首页重新进入各研究模块。' : (error.statusMessage || '请稍后重试，或返回首页。') }}
      </p>
      <a class="tool-btn primary" :href="homeHref">返回 AlphaScope 首页</a>
    </section>
  </main>
</template>