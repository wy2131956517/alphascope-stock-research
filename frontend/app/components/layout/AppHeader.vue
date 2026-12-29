<template>
  <header class="topbar">
    <div class="topbar-in">
      <div class="brand">
        <NuxtLink to="/">
          <span class="brand-mark">A</span>
          <span class="brand-name">AlphaScope</span>
        </NuxtLink>
        <span v-if="subtitle" class="subtitle">{{ subtitle }}</span>
      </div>

      <nav class="primary-nav" aria-label="主工作台">
        <NuxtLink
          v-for="hub in HUBS"
          :key="hub.id"
          :to="hub.to"
          class="pnav-item"
          :class="{ on: activeHub?.id === hub.id }"
        >
          <span class="pnav-icon" aria-hidden="true">{{ hub.icon }}</span>
          <span>{{ hub.label }}</span>
        </NuxtLink>
      </nav>

      <div class="topbar-tools">
        <button
          type="button"
          class="icon-btn search-trigger"
          title="快捷搜索股票或切换工作台 (Ctrl+K)"
          @click="openSearch"
        >
          <span aria-hidden="true">⌕</span>
          <span class="st-text">搜索标的 / 工具</span>
          <kbd class="st-kbd">Ctrl K</kbd>
        </button>

        <button
          type="button"
          class="icon-btn theme-btn"
          :title="theme === 'dark' ? '切换浅色模式' : '切换深色模式'"
          :aria-label="theme === 'dark' ? '切换浅色模式' : '切换深色模式'"
          @click="toggleTheme"
        >
          {{ theme === 'dark' ? '☀' : '☾' }}
        </button>
      </div>
    </div>

    <div v-if="activeHub && activeHub.tabs.length > 1" class="subnav" aria-label="当前工作台子视图">
      <div class="subnav-in">
        <span class="subnav-group">{{ activeHub.label }}</span>
        <NuxtLink
          v-for="tab in activeHub.tabs"
          :key="tab.to"
          :to="tab.to"
          class="sub-tab"
          :class="{ on: isTabActive(tab.to) }"
        >
          {{ tab.label }}
        </NuxtLink>
      </div>
    </div>

    <!-- 全局快速检索弹窗（Ctrl+K）：直搜 644 只池内标的与 6 大工作台入口 -->
    <div v-if="searchOpen" class="cmd-backdrop" @click.self="closeSearch">
      <div class="cmd-modal" role="dialog" aria-label="快捷搜索">
        <div class="cmd-head">
          <span class="cmd-ico" aria-hidden="true">⌕</span>
          <input
            ref="searchInput"
            v-model="searchQ"
            type="search"
            class="cmd-input"
            placeholder="输入股票代码 / 名称 / 行业，或功能名称（如 茅台、600938、做T、龙虎榜）…"
            @keydown.esc="closeSearch"
          />
          <button type="button" class="cmd-close" @click="closeSearch">ESC</button>
        </div>

        <div class="cmd-body">
          <div v-if="matchedRoutes.length" class="cmd-sec">
            <div class="cmd-sec-title">工作台与功能</div>
            <NuxtLink
              v-for="r in matchedRoutes"
              :key="r.to"
              :to="r.to"
              class="cmd-row"
              @click="closeSearch"
            >
              <div>
                <b>{{ r.label }}</b>
                <span class="cmd-sub">{{ r.group }} · {{ r.desc }}</span>
              </div>
              <span class="cmd-go">进入 →</span>
            </NuxtLink>
          </div>

          <div v-if="searchQ.trim()" class="cmd-sec">
            <div class="cmd-sec-title">
              研究池标的 <span v-if="poolLoading" class="cmd-sub">加载中…</span>
            </div>
            <a
              v-for="s in matchedStocks"
              :key="s.symbol"
              :href="reportHref(s.report_href)"
              class="cmd-row"
              @click="closeSearch"
            >
              <div>
                <b>{{ s.name }}</b>
                <span class="cmd-code num">{{ s.symbol }}</span>
                <span class="cmd-sub">{{ s.sector_name || s.industry || s.market }} · {{ s.rating || '—' }}</span>
              </div>
              <span class="cmd-score num">{{ s.overall_score != null ? `${Number(s.overall_score).toFixed(1)}分` : '研报 →' }}</span>
            </a>
            <div v-if="!poolLoading && !matchedStocks.length" class="cmd-empty">
              研究池暂无匹配；可前往 <NuxtLink to="/company-data" class="tool-link" @click="closeSearch">公司资料库</NuxtLink> 检索全市场 5,500+ A 股。
            </div>
          </div>
        </div>
      </div>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

interface SubTab { to: string; label: string; desc: string }
interface HubDef { id: string; label: string; icon: string; to: string; tabs: SubTab[]; routes: string[] }

const props = withDefaults(defineProps<{ subtitle?: string; activeKey?: string; showBack?: boolean }>(), {
  subtitle: '',
  activeKey: '',
  showBack: false,
})

const route = useRoute()
const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const base = computed(() => (runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`))
const reportHref = (p?: string) => (p ? `${base.value}${p.replace(/^\/+/, '')}` : `${base.value}report-index`)

// 5 大高内聚投资者核心工作台：去除冗余、冲突和本机运维噪音，直击选股→建仓→组合→模拟→档案
const HUBS: HubDef[] = [
  {
    id: 'home',
    label: '今日决策',
    icon: '◈',
    to: '/',
    routes: ['/', '/index.html'],
    tabs: [],
  },
  {
    id: 'research',
    label: '选股研判',
    icon: '◎',
    to: '/screener',
    routes: ['/screener', '/horizons', '/valuation-map', '/sectors', '/report-index', '/ai-plan', '/history'],
    tabs: [
      { to: '/screener', label: '统一选股器', desc: '数值筛选（PE/股息/ROE/买区）、建仓点位与研报快查' },
      { to: '/horizons', label: '三视角评分', desc: '短期博弈 / 中期波段 / 长期价值与分歧榜' },
      { to: '/valuation-map', label: '估值矩阵', desc: '基本面质量 × 估值性价比四象限散点' },
      { to: '/sectors', label: '板块景气', desc: '22 大行业板块景气度与成分股对比' },
    ],
  },
  {
    id: 'planning',
    label: '建仓与组合',
    icon: '⌖',
    to: '/stock-calc',
    routes: ['/stock-calc', '/portfolio-lab', '/capital', '/portfolio', '/stock-opt', '/build-plan'],
    tabs: [
      { to: '/stock-calc', label: '单股建仓与做T', desc: '按个人资金自动计算 ATR 分批梯子、手数与做 T 价位' },
      { to: '/portfolio-lab', label: '组合回测与寻优', desc: '多股组合约束回测、真实 K 线买卖点与除权策略' },
    ],
  },
  {
    id: 'trading',
    label: '模拟与信号',
    icon: '◬',
    to: '/realtime-paper',
    routes: ['/realtime-paper', '/strategies', '/lhb', '/quant-center', '/paper-trading', '/validation', '/optimizer'],
    tabs: [
      { to: '/realtime-paper', label: '模拟交易台', desc: '实时行情盯市、独立策略持仓/委托/成交与盘口' },
      { to: '/strategies', label: '策略信号池', desc: '可点击查看每条策略当前命中的具体股票清单' },
      { to: '/lhb', label: '龙虎榜席位', desc: '今日游资明细、精英席位画像与跟单回测' },
    ],
  },
  {
    id: 'intel',
    label: '公司档案',
    icon: '▤',
    to: '/company-data',
    routes: ['/company-data', '/ths-data', '/tools'],
    tabs: [
      { to: '/company-data', label: '全市场 F10 资料库', desc: '5,500+ A 股主营亮点、财务、研报与分红' },
      { to: '/tools', label: '高级研究工具', desc: '因子 IC、历史复盘、单股回测与大资金示范方案' },
    ],
  },
]

const LOCAL_HUB: HubDef = {
  id: 'local',
  label: '高级工具',
  icon: '⚙',
  to: '/tools',
  routes: ['/ai-services', '/tradingview', '/broker', '/cloud-report'],
  tabs: [],
}

const currentPath = computed(() => {
  const p = route.path || '/'
  return p.length > 1 && p.endsWith('/') ? p.slice(0, -1) : p
})

const activeHub = computed<HubDef | null>(() => {
  const p = currentPath.value
  for (const h of HUBS) {
    if (h.routes.includes(p)) return h
  }
  if (LOCAL_HUB.routes.includes(p)) return LOCAL_HUB
  return HUBS[0] || null
})

function isTabActive(to: string): boolean {
  return currentPath.value === to
}

// 明暗主题切换（记忆在 localStorage）
const theme = ref<'light' | 'dark'>('light')
function applyTheme(t: 'light' | 'dark') {
  theme.value = t
  if (typeof document !== 'undefined') {
    document.documentElement.setAttribute('data-theme', t)
  }
  try {
    localStorage.setItem('as_theme', t)
  } catch { /* ignore */ }
}
function toggleTheme() {
  applyTheme(theme.value === 'dark' ? 'light' : 'dark')
}

// 全局 Ctrl+K 搜索
const searchOpen = ref(false)
const searchQ = ref('')
const searchInput = ref<HTMLInputElement | null>(null)
const poolStocks = ref<any[]>([])
const poolLoading = ref(false)
let poolLoaded = false

async function ensurePool() {
  if (poolLoaded || poolLoading.value) return
  poolLoading.value = true
  try {
    const res = await fetchClientJson<any>('screener.json', { cache: true })
    poolStocks.value = Array.isArray(res?.stocks) ? res.stocks : []
    poolLoaded = true
  } catch {
    poolStocks.value = []
  } finally {
    poolLoading.value = false
  }
}

function openSearch() {
  searchOpen.value = true
  void ensurePool()
  void nextTick(() => searchInput.value?.focus())
}
function closeSearch() {
  searchOpen.value = false
  searchQ.value = ''
}

const allRoutes = computed(() => {
  const list: { to: string; label: string; group: string; desc: string }[] = [
    { to: '/', label: '今日决策工作台', group: '首页', desc: '市场状态、精选候选、风险雷达与策略总览' },
  ]
  for (const h of [...HUBS, LOCAL_HUB]) {
    for (const t of h.tabs) {
      list.push({ to: t.to, label: t.label, group: h.label, desc: t.desc })
    }
  }
  return list
})

const matchedRoutes = computed(() => {
  const kw = searchQ.value.trim().toLowerCase()
  if (!kw) return allRoutes.value.slice(0, 8)
  return allRoutes.value
    .filter((r) => `${r.label} ${r.group} ${r.desc} ${r.to}`.toLowerCase().includes(kw))
    .slice(0, 6)
})

const matchedStocks = computed(() => {
  const kw = searchQ.value.trim().toLowerCase()
  if (!kw) return []
  return poolStocks.value
    .filter((s) => `${s.symbol || ''} ${s.name || ''} ${s.sector_name || ''} ${s.industry || ''}`.toLowerCase().includes(kw))
    .slice(0, 8)
})

function onGlobalKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (searchOpen.value) closeSearch()
    else openSearch()
  } else if (e.key === 'Escape' && searchOpen.value) {
    closeSearch()
  }
}

onMounted(() => {
  try {
    const saved = localStorage.getItem('as_theme')
    if (saved === 'dark' || saved === 'light') {
      applyTheme(saved)
    } else if (window.matchMedia?.('(prefers-color-scheme: dark)').matches) {
      theme.value = 'dark'
    }
  } catch { /* ignore */ }
  window.addEventListener('keydown', onGlobalKeydown)
})

onBeforeUnmount(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onGlobalKeydown)
  }
})
</script>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 60;
  backdrop-filter: blur(14px);
  background: color-mix(in srgb, var(--surface) 92%, transparent);
  border-bottom: 1px solid var(--line);
}
.topbar-in {
  max-width: 1280px;
  margin: 0 auto;
  padding: 9px 20px;
  display: flex;
  align-items: center;
  gap: 14px;
}
.brand { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.brand a { display: inline-flex; align-items: center; gap: 8px; font-weight: 850; letter-spacing: -.02em; color: var(--ink); }
.brand-mark {
  width: 28px; height: 28px; border-radius: 9px; display: grid; place-items: center;
  color: #fff; font-size: 13.5px; font-weight: 900;
  background: linear-gradient(135deg, #2563eb, #4f46e5);
  box-shadow: 0 2px 8px rgba(37, 99, 235, .28);
}
.brand-name { font-size: 15px; }
.subtitle {
  font-size: 11.5px; font-weight: 700; color: var(--muted);
  padding-left: 10px; border-left: 1px solid var(--line);
  display: none;
}
@media (min-width: 1180px) {
  .subtitle { display: inline-block; }
}

.primary-nav {
  display: flex;
  align-items: center;
  gap: 3px;
  margin-left: 4px;
  overflow-x: auto;
  scrollbar-width: none;
  flex: 1;
}
.primary-nav::-webkit-scrollbar { display: none; }
.pnav-item {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 6px 11px; border-radius: 9px;
  font-size: 13px; font-weight: 700; color: var(--muted);
  white-space: nowrap; transition: background .14s, color .14s;
}
.pnav-item:hover { background: var(--surface-2); color: var(--ink); }
.pnav-item.on {
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 800;
}
.pnav-icon { font-size: 12px; opacity: .82; }

.topbar-tools {
  display: flex; align-items: center; gap: 6px; margin-left: auto; flex-shrink: 0;
}
.icon-btn {
  height: 32px; padding: 0 9px; border-radius: 9px;
  border: 1px solid var(--line); background: var(--surface-2);
  color: var(--ink-2); font-size: 12.5px; font-weight: 700;
  display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
  transition: border-color .14s, color .14s, background .14s;
}
.icon-btn:hover, .icon-btn.on { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }
.search-trigger { color: var(--muted); padding: 0 10px; }
.st-text { font-size: 12px; font-weight: 600; }
.st-kbd {
  font-size: 10px; font-family: inherit; padding: 1px 5px; border-radius: 5px;
  background: var(--surface); border: 1px solid var(--line); color: var(--muted-2);
}
.theme-btn, .ops-btn { width: 32px; padding: 0; justify-content: center; font-size: 14px; }

.subnav {
  border-top: 1px solid var(--line-soft);
  background: var(--surface-2);
}
.subnav-in {
  max-width: 1280px; margin: 0 auto; padding: 6px 20px;
  display: flex; align-items: center; gap: 5px; overflow-x: auto;
  scrollbar-width: none;
}
.subnav-in::-webkit-scrollbar { display: none; }
.subnav-group {
  font-size: 11px; font-weight: 800; color: var(--muted-2);
  padding-right: 8px; margin-right: 4px; border-right: 1px solid var(--line);
  white-space: nowrap;
}
.sub-tab {
  display: inline-block; flex: 0 0 auto;
  font-size: 12px; font-weight: 700; color: var(--muted);
  padding: 4px 10px; border-radius: 7px; white-space: nowrap;
  transition: all .12s;
}
.sub-tab:hover { background: var(--surface); color: var(--ink); }
.sub-tab.on {
  background: var(--surface); color: var(--brand);
  box-shadow: 0 1px 3px rgba(15, 23, 42, .08);
  font-weight: 800;
}

/* Ctrl+K 命令面板 */
.cmd-backdrop {
  position: fixed; inset: 0; z-index: 120;
  background: rgba(15, 23, 42, .46); backdrop-filter: blur(4px);
  display: flex; justify-content: center; align-items: flex-start;
  padding: 10vh 14px 20px;
}
.cmd-modal {
  width: min(620px, 100%); max-height: 74vh; overflow: hidden;
  display: flex; flex-direction: column;
  background: var(--surface); border: 1px solid var(--line);
  border-radius: 16px; box-shadow: 0 24px 60px rgba(15, 23, 42, .28);
}
.cmd-head {
  display: flex; align-items: center; gap: 9px;
  padding: 11px 14px; border-bottom: 1px solid var(--line);
}
.cmd-ico { font-size: 17px; color: var(--muted); }
.cmd-input {
  flex: 1; border: none; background: transparent; color: var(--ink);
  font-size: 14px; outline: none; font-family: inherit;
}
.cmd-close {
  border: 1px solid var(--line); background: var(--surface-2); color: var(--muted);
  border-radius: 6px; padding: 3px 7px; font-size: 10.5px; font-weight: 700; cursor: pointer;
}
.cmd-body { overflow-y: auto; padding: 8px 10px 14px; }
.cmd-sec { margin-top: 6px; }
.cmd-sec-title { font-size: 11px; font-weight: 800; color: var(--muted-2); padding: 4px 8px; letter-spacing: .3px; }
.cmd-row {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 8px 10px; border-radius: 10px; color: var(--ink);
  transition: background .12s;
}
.cmd-row:hover { background: var(--brand-soft); }
.cmd-row b { font-size: 13px; margin-right: 6px; }
.cmd-code { font-size: 11.5px; color: var(--brand); margin-right: 6px; font-weight: 700; }
.cmd-sub { font-size: 11.5px; color: var(--muted); }
.cmd-go { font-size: 11.5px; font-weight: 700; color: var(--brand); white-space: nowrap; }
.cmd-score { font-size: 12px; font-weight: 800; color: var(--brand); white-space: nowrap; }
.cmd-empty { padding: 12px 10px; font-size: 12.5px; color: var(--muted); }

@media (max-width: 900px) {
  .st-text, .st-kbd { display: none; }
  .search-trigger { width: 32px; padding: 0; justify-content: center; }
}
@media (max-width: 720px) {
  .topbar-in { padding: 8px 12px; gap: 8px; flex-wrap: wrap; }
  .primary-nav { order: 3; width: 100%; margin-left: 0; padding-top: 4px; border-top: 1px solid var(--line-soft); }
  .subnav-in { padding: 6px 12px; }
}
</style>
