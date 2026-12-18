<template>
  <header class="topbar">
    <div class="topbar-in">
      <div class="brand">
        <a :href="href('index.html')">
          <span class="brand-mark">A</span>
          <span>AlphaScope</span>
        </a>
      </div>
      <span class="muted subtitle">{{ subtitle }}</span>
      <a v-if="showBack" class="back-btn" :href="href('index.html')">← 返回首页</a>
    </div>
    <nav class="subnav" aria-label="功能导航">
      <div class="subnav-in">
        <a
          v-for="item in nav"
          :key="item.href"
          :href="href(item.href)"
          :class="{ on: item.key === activeKey }"
        >{{ item.label }}</a>
      </div>
    </nav>
  </header>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ subtitle?: string; activeKey?: string; showBack?: boolean }>(), {
  subtitle: '',
  activeKey: '',
  showBack: true,
})

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = computed(() => (runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`))
const href = (p: string) => `${base.value}${p}`

const nav = [
  { href: 'index.html', label: '工作台', key: 'index' },
  { href: 'horizons', label: '三视角', key: 'horizons' },
  { href: 'screener', label: '条件选股', key: 'screener' },
  { href: 'quant-center', label: '量化中心', key: 'quant' },
  { href: 'portfolio-lab', label: '组合回测', key: 'portfolio-lab' },
  { href: 'realtime-paper', label: '交易台', key: 'realtime' },
  { href: 'paper-trading', label: '纸面交易', key: 'paper-trade' },
  { href: 'strategies', label: '策略榜单', key: 'strategies' },
  { href: 'validation', label: '历史验证', key: 'validation' },
  { href: 'capital', label: '3000万方案', key: 'capital' },
  { href: 'ai-plan', label: 'AI建仓测算', key: 'ai-plan' },
  { href: 'report-index', label: '研报库', key: 'report-index' },
  { href: 'stock-calc', label: '建仓做T', key: 'stock-calc' },
  { href: 'sectors', label: '板块', key: 'sectors' },
  { href: 'tools', label: '全部工具', key: 'tools' },
]

const activeKey = computed(() => {
  if (props.activeKey) return props.activeKey
  const route = useRoute()
  if (route.path === '/horizons') return 'horizons'
  if (route.path === '/quant-center') return 'quant'
  if (route.path === '/portfolio-lab') return 'portfolio-lab'
  if (route.path === '/realtime-paper') return 'realtime'
  if (route.path === '/paper-trading') return 'paper-trade'
  if (route.path === '/screener') return 'screener'
  if (route.path === '/strategies') return 'strategies'
  if (route.path === '/validation') return 'validation'
  if (route.path === '/capital') return 'capital'
  if (route.path === '/ai-plan') return 'ai-plan'
  if (route.path === '/report-index') return 'report-index'
  if (route.path === '/stock-calc') return 'stock-calc'
  if (route.path === '/sectors') return 'sectors'
  if (route.path === '/tools') return 'tools'
  if (route.path === '/ai-services') return 'tools'
  if (route.path === '/stock-opt' || route.path === '/optimizer' || route.path === '/portfolio' || route.path === '/history') return 'tools'
  if (route.path === '/lhb' || route.path === '/cloud-report' || route.path === '/broker') return 'tools'
  if (route.path === '/ths-data' || route.path === '/company-data' || route.path === '/valuation-map') return 'tools'
  return ''
})
</script>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 50;
  backdrop-filter: blur(12px);
  background: var(--bg);
  border-bottom: 1px solid var(--line);
}
.topbar-in {
  max-width: 1260px;
  margin: 0 auto;
  padding: 10px 22px 8px;
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.brand { display: flex; align-items: center; gap: 9px; font-weight: 800; letter-spacing: -.01em; }
.brand a { display: flex; align-items: center; gap: 9px; }
.brand-mark {
  width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center;
  color: #fff; font-size: 13px; font-weight: 800;
  background: linear-gradient(135deg, #2563eb, #7c3aed);
}
.subtitle { font-size: 12.5px; font-weight: 700; }
.back-btn {
  margin-left: auto; display: inline-flex; align-items: center; gap: 6px;
  padding: 6px 12px; border-radius: 9px; border: 1px solid var(--line);
  background: var(--surface); color: var(--ink-2); font-size: 12.5px; font-weight: 700;
}
.back-btn:hover { border-color: var(--brand); color: var(--brand); }
.subnav {
  border-top: 1px solid var(--line-soft);
  background: var(--surface);
}
.subnav-in {
  max-width: 1260px; margin: 0 auto; padding: 7px 22px;
  display: flex; align-items: center; gap: 4px; flex-wrap: nowrap;
  overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch;
}
.subnav-in::-webkit-scrollbar { display: none; }
.subnav a {
  display: inline-block; flex: 0 0 auto; font-size: 12px; font-weight: 700; color: var(--muted);
  padding: 5px 10px; border-radius: 7px; line-height: 1.4; white-space: nowrap; transition: all .12s;
}
.subnav a:hover { background: var(--surface-2); color: var(--ink); }
.subnav a.on { background: var(--brand-soft); color: var(--brand); font-weight: 800; }

@media (max-width: 720px) {
  .topbar-in { padding: 8px 14px 6px; gap: 10px; }
  .subnav-in { padding: 7px 14px; }
  .back-btn { padding: 5px 10px; font-size: 12px; }
}
@media (max-width: 480px) {
  .subtitle { display: none; }
}
</style>