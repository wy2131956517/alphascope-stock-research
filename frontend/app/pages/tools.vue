<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>工具与高级研究目录</h1>
      <p class="tool-lead">
        日常交易决策只需顶部 5 个主工作台；下方收录供深度复盘、因子校验与量化审计使用的全部核心与进阶工具。
      </p>
    </section>

    <div class="tool-ctl">
      <input v-model="q" class="tool-input" type="search" placeholder="搜索工具名称或用途" />
      <span class="tool-cnt">共 <b>{{ filtered.length }}</b> 个工具</span>
    </div>

    <div v-for="group in grouped" :key="group.name" class="tool-card">
      <h3>{{ group.name }}</h3>
      <div class="tool-grid3">
        <NuxtLink v-for="t in group.items" :key="t.to" :to="t.to" class="tl-item">
          <div class="tl-name">{{ t.label }} <span class="tool-tag">{{ t.tag }}</span></div>
          <div class="tl-desc">{{ t.desc }}</div>
        </NuxtLink>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ADVANCED_TOOLS, HUBS } from '~/config/nav'

useHead({ title: '高级工具目录 · AlphaScope' })

const tools = [
  { group: '日常核心工作台', label: '今日决策驾驶舱', to: '/', tag: '首页', desc: '大盘温度、买区附近精选标的与风控纪律总览' },
  ...HUBS.flatMap((h) =>
    h.tabs
      .filter((t) => t.to !== '/tools')
      .map((t) => ({ group: '日常核心工作台', label: t.label, to: t.to, tag: t.tag || h.label, desc: t.desc })),
  ),
  ...ADVANCED_TOOLS.map((t) => ({ group: t.group, label: t.label, to: t.to, tag: t.tag || '进阶', desc: t.desc })),
]

const q = ref('')
const filtered = computed(() => {
  const kw = q.value.trim().toLowerCase()
  return tools.filter((t) => !kw || `${t.label} ${t.desc} ${t.tag} ${t.group}`.toLowerCase().includes(kw))
})
const grouped = computed(() => {
  const map = new Map<string, typeof tools>()
  for (const t of filtered.value) {
    if (!map.has(t.group)) map.set(t.group, [])
    map.get(t.group)!.push(t)
  }
  return Array.from(map.entries()).map(([name, items]) => ({ name, items }))
})
</script>

<style scoped>
.tl-item { display: block; background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 11px; padding: 11px 12px; transition: border-color .12s, transform .12s; text-decoration: none; }
.tl-item:hover { border-color: var(--brand); transform: translateY(-1px); }
.tl-name { font-size: 13px; font-weight: 800; color: var(--ink); display: flex; justify-content: space-between; align-items: center; gap: 6px; }
.tl-desc { margin-top: 4px; font-size: 11.5px; line-height: 1.6; color: var(--muted); }
</style>
