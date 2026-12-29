<template>
  <div class="app-shell">
    <AppHeader :subtitle="subtitle" />
    <slot />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { ROUTE_SUBTITLES } from '~/config/nav'

const route = useRoute()
const subtitle = computed(() => {
  const p = route.path || '/'
  const norm = p.length > 1 && p.endsWith('/') ? p.slice(0, -1) : p
  return ROUTE_SUBTITLES[norm] || ''
})
</script>

<script lang="ts">
export default { name: 'DefaultLayout' }
</script>

<style>
.app-shell { min-height: 100vh; }
</style>
