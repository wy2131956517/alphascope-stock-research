<template>
  <main class="tool-wrap ai-svc">
    <section class="tool-hero">
      <h1>本地 AI 服务</h1>
      <p class="tool-lead">
        启动 Docker、数据库、TradingAgents 网页/API 和本机命令行工具。仅操作固定白名单程序，不连接券商、不下真实委托。
      </p>
    </section>

    <section class="svc-toolbar">
      <div class="svc-summary">
        <span class="svc-dot" :class="allRunning ? 'ok' : 'warn'"></span>
        <b>{{ runningCount }}/{{ daemonCount }} 个常驻服务运行中</b>
        <span v-if="terminalCount" class="svc-extra">{{ terminalCount }} 个终端工具</span>
        <span v-if="progress" class="svc-progress">{{ progress }}</span>
      </div>
      <div class="svc-actions">
        <button class="svc-btn primary" :disabled="busy || !apiAvailable" @click="startAll">
          {{ busy ? '正在处理…' : '一键启动 AI 环境' }}
        </button>
        <button class="svc-btn ghost" :disabled="loading" @click="refresh()">刷新状态</button>
      </div>
    </section>

    <div v-if="error" class="svc-notice">
      <b>无法连接本机控制接口。</b>
      <span>{{ error }}</span>
      <span>请在运行门户的电脑上双击 <code>打开本地门户.bat</code>，并通过 <code>http://127.0.0.1:8000/portal/</code> 打开本页。</span>
    </div>

    <div v-else-if="loading && !services.length" class="svc-loading">正在读取本机服务状态…</div>

    <template v-for="group in groups" :key="group.name">
      <h2 class="svc-group-title">{{ group.name }}</h2>
      <section class="svc-grid">
        <article v-for="s in group.items" :key="s.id" class="svc-card" :class="s.status">
          <header>
            <div class="svc-title">
              <span class="svc-dot" :class="dotClass(s.status)"></span>
              <h3>{{ s.name }}</h3>
            </div>
            <span class="svc-state" :class="dotClass(s.status)">{{ s.status_text }}</span>
          </header>

          <p class="svc-desc">{{ s.description }}</p>
          <p class="svc-detail">{{ s.detail || '暂无额外状态' }}</p>

          <div class="svc-card-actions">
            <a v-if="s.url && s.running" class="svc-link" :href="s.url" target="_blank" rel="noreferrer">
              {{ s.link_label || '打开页面' }} ↗
            </a>
            <button
              v-if="s.can_start"
              class="svc-btn small primary"
              :disabled="actionId === s.id"
              @click="act(s, 'start')"
            >{{ s.kind === 'terminal' ? '打开终端' : '启动' }}</button>
            <button
              v-if="s.can_restart"
              class="svc-btn small"
              :disabled="actionId === s.id"
              @click="act(s, 'restart')"
            >重启</button>
            <button
              v-if="s.can_stop"
              class="svc-btn small danger"
              :disabled="actionId === s.id"
              @click="act(s, 'stop')"
            >停止</button>
            <button
              v-if="s.log_available"
              class="svc-btn small ghost"
              @click="toggleLogs(s)"
            >{{ logsId === s.id ? '收起日志' : '日志' }}</button>
          </div>

          <div v-if="logsId === s.id" class="svc-logbox">
            <div class="svc-log-head">
              <span>最近日志</span>
              <button class="svc-btn tiny ghost" @click="loadLogs(s)">重新加载</button>
            </div>
            <pre>{{ logsText || '加载中…' }}</pre>
          </div>
        </article>
      </section>
    </template>

    <p class="svc-foot">
      TradingAgents-CN 首次启动需加载 Python 依赖；用户手册向量索引首次重建可能需要数分钟。命令行工具会打开独立终端，关闭终端即结束对应程序。
    </p>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

useHead({ title: '本地 AI 服务 · AlphaScope' })

type ServiceStatus = 'running' | 'starting' | 'stopped' | 'error' | 'unavailable' | 'missing' | 'unsupported' | 'ready'

interface LocalService {
  id: string
  name: string
  group: string
  description: string
  kind?: 'service' | 'terminal' | string
  status: ServiceStatus
  status_text: string
  running: boolean
  starting: boolean
  can_start: boolean
  can_stop: boolean
  can_restart: boolean
  url?: string | null
  link_label?: string | null
  port?: number | null
  detail: string
  log_available: boolean
}

const runtimeConfig = useRuntimeConfig()
const configuredBase = String(runtimeConfig.public.apiBase || '').replace(/\/+$/, '')
const apiBase = configuredBase || '/api/v1'

const services = ref<LocalService[]>([])
const loading = ref(false)
const error = ref('')
const actionId = ref('')
const busy = ref(false)
const progress = ref('')
const logsId = ref('')
const logsText = ref('')
let timer: ReturnType<typeof setInterval> | undefined

const groups = computed(() => {
  const map = new Map<string, LocalService[]>()
  for (const s of services.value) {
    if (!map.has(s.group)) map.set(s.group, [])
    map.get(s.group)!.push(s)
  }
  return Array.from(map.entries()).map(([name, items]) => ({ name, items }))
})

const daemonServices = computed(() => services.value.filter((s) => s.kind !== 'terminal'))
const terminalCount = computed(() => services.value.filter((s) => s.kind === 'terminal').length)
const runningCount = computed(() => daemonServices.value.filter((s) => s.running).length)
const daemonCount = computed(() => daemonServices.value.length)
const allRunning = computed(() => daemonCount.value > 0 && runningCount.value === daemonCount.value)
const apiAvailable = computed(() => !error.value)

function dotClass(status: ServiceStatus) {
  if (status === 'running') return 'ok'
  if (status === 'starting') return 'wait'
  if (status === 'error') return 'bad'
  if (status === 'ready') return 'ok'
  if (status === 'unavailable' || status === 'missing') return 'wait'
  return 'off'
}

async function request<T>(path: string, options: RequestInit = {}, timeoutMs = 30000): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const res = await fetch(`${apiBase}${path}`, {
      ...options,
      signal: controller.signal,
      headers: { accept: 'application/json', ...(options.headers || {}) },
    })
    const payload = await res.json().catch(() => ({}))
    if (!res.ok) {
      throw new Error(payload?.detail || `请求失败（HTTP ${res.status}）`)
    }
    return payload as T
  } finally {
    clearTimeout(timer)
  }
}

async function refresh(silent = false) {
  if (!silent) loading.value = true
  try {
    const data = await request<{ services: LocalService[] }>('/local-services', {}, 10000)
    services.value = data.services
    error.value = ''
  } catch (e: any) {
    error.value = e?.message || '本地接口未响应'
  } finally {
    loading.value = false
  }
}

function findService(id: string) {
  return services.value.find((s) => s.id === id)
}

async function act(
  service: LocalService,
  action: 'start' | 'stop' | 'restart',
  options: { silent?: boolean } = {},
): Promise<boolean> {
  actionId.value = service.id
  try {
    const data = await request<{ service: LocalService }>(
      `/local-services/${service.id}/${action}`,
      { method: 'POST' },
      action === 'restart' ? 45000 : 35000,
    )
    if (data.service) {
      const idx = services.value.findIndex((s) => s.id === service.id)
      if (idx >= 0) services.value[idx] = data.service
    }
    await refresh(true)
    return true
  } catch (e: any) {
    if (!options.silent) error.value = e?.message || '操作失败'
    await refresh(true)
    return false
  } finally {
    actionId.value = ''
  }
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

async function waitFor(id: string, ok: (s?: LocalService) => boolean, timeoutMs: number, label: string) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    await sleep(1800)
    await refresh(true)
    const s = findService(id)
    if (ok(s)) return true
    if (s?.status === 'error') throw new Error(`${s.name}启动失败，请展开日志查看`)
  }
  progress.value = `${label}仍在启动中，页面会继续自动刷新`
  return false
}

async function startAll() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    progress.value = '检查 Docker 引擎…'
    await refresh(true)
    const dockerSvc = findService('docker')
    if (dockerSvc && !dockerSvc.running) {
      if (!await act(dockerSvc, 'start')) throw new Error('Docker 启动指令失败')
      await waitFor('docker', (s) => !!s?.running, 120000, 'Docker')
    }

    progress.value = '启动 MongoDB 和 Redis…'
    await refresh(true)
    const dbTasks = [
      findService('mongo')?.can_start ? act(findService('mongo')!, 'start') : Promise.resolve(true),
      findService('redis')?.can_start ? act(findService('redis')!, 'start') : Promise.resolve(true),
    ]
    const dbResults = await Promise.all(dbTasks)
    if (dbResults.some((ok) => !ok)) throw new Error('数据库启动失败，请查看对应服务日志')
    await waitFor('mongo', (s) => !!s?.running, 45000, 'MongoDB')
    await waitFor('redis', (s) => !!s?.running, 45000, 'Redis')

    progress.value = '启动 TradingAgents-CN API…'
    await refresh(true)
    if (findService('tradingagents-api')?.can_start) {
      if (!await act(findService('tradingagents-api')!, 'start')) {
        throw new Error('TradingAgents-CN API 启动失败，请展开日志查看原因')
      }
    }
    await waitFor('tradingagents-api', (s) => s?.running || s?.starting === true, 240000, 'TradingAgents API')

    const web = findService('tacn-web')
    if (web?.can_start) {
      progress.value = '启动 TradingAgents 网页…'
      await act(web, 'start', { silent: true })
    }

    progress.value = '启动指令已完成，状态将自动刷新'
  } catch (e: any) {
    error.value = e?.message || '一键启动中断'
  } finally {
    busy.value = false
    setTimeout(() => { if (!busy.value) progress.value = '' }, 5000)
  }
}

async function loadLogs(s: LocalService) {
  logsId.value = s.id
  logsText.value = '加载中…'
  try {
    const data = await request<{ logs: string }>(`/local-services/${s.id}/logs?lines=250`, {}, 15000)
    logsText.value = data.logs || '暂无日志'
  } catch (e: any) {
    logsText.value = e?.message || '日志读取失败'
  }
}

async function toggleLogs(s: LocalService) {
  if (logsId.value === s.id) {
    logsId.value = ''
    logsText.value = ''
    return
  }
  await loadLogs(s)
}

function isStaticSiteOnly(): boolean {
  if (configuredBase) return false
  if (typeof window === 'undefined') return true
  const h = window.location.hostname
  return h !== 'localhost' && h !== '127.0.0.1' && h !== '[::1]'
}

onMounted(async () => {
  if (isStaticSiteOnly()) {
    error.value = '当前为纯静态站点托管模式，本机服务启停仅在本地运行 web_app.py（http://127.0.0.1:8000）时可用。'
    return
  }
  await refresh()
  // 仅在检测到本地后端可用时开启 5 秒自动轮询；纯静态 GitHub Pages 下直接停用轮询避免持续 404
  if (services.value.length > 0 && !error.value) {
    timer = setInterval(() => {
      if (!actionId.value && !error.value) refresh(true)
    }, 5000)
  }
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped>
.ai-svc { max-width: 1180px; }
.svc-toolbar {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
  background: var(--surface); border: 1px solid var(--line-soft); border-radius: 14px;
  padding: 12px 14px; margin: 14px 0 18px;
}
.svc-summary { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--ink-2); flex-wrap: wrap; }
.svc-extra { color: var(--muted); }
.svc-progress { color: var(--brand); font-weight: 700; }
.svc-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.svc-group-title { margin: 18px 0 9px; font-size: 14px; font-weight: 850; color: var(--ink); }
.svc-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.svc-card {
  background: var(--surface); border: 1px solid var(--line-soft); border-radius: 14px;
  padding: 14px; display: flex; flex-direction: column; gap: 7px;
}
.svc-card.running { border-color: color-mix(in srgb, var(--status-ok) 35%, var(--line-soft)); }
.svc-card.error { border-color: color-mix(in srgb, var(--status-danger) 35%, var(--line-soft)); }
.svc-card header { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.svc-title { display: flex; align-items: center; gap: 8px; min-width: 0; }
.svc-title h3 { margin: 0; font-size: 14px; font-weight: 850; color: var(--ink); }
.svc-state { font-size: 11.5px; font-weight: 800; color: var(--muted); white-space: nowrap; }
.svc-state.ok { color: var(--status-ok); }
.svc-state.wait { color: var(--status-warn); }
.svc-state.bad { color: var(--status-danger); }
.svc-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--muted-2); flex: none; }
.svc-dot.ok { background: var(--status-ok); box-shadow: 0 0 0 3px color-mix(in srgb, var(--status-ok) 18%, transparent); }
.svc-dot.wait { background: var(--status-warn); box-shadow: 0 0 0 3px color-mix(in srgb, var(--status-warn) 18%, transparent); }
.svc-dot.bad { background: var(--status-danger); box-shadow: 0 0 0 3px color-mix(in srgb, var(--status-danger) 18%, transparent); }
.svc-dot.off { background: var(--muted-2); }
.svc-desc { margin: 0; font-size: 12px; line-height: 1.6; color: var(--ink-2); }
.svc-detail { margin: 0; font-size: 11.5px; line-height: 1.55; color: var(--muted); }
.svc-card-actions { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-top: auto; padding-top: 5px; }
.svc-btn {
  appearance: none; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink);
  border-radius: 9px; padding: 7px 12px; font-size: 12px; font-weight: 800; cursor: pointer; transition: .12s;
}
.svc-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); transform: translateY(-1px); }
.svc-btn:disabled { opacity: .55; cursor: not-allowed; transform: none; }
.svc-btn.primary { background: var(--brand); border-color: var(--brand); color: #fff; }
.svc-btn.primary:hover:not(:disabled) { color: #fff; filter: brightness(1.05); }
.svc-btn.danger:hover:not(:disabled) { border-color: #dc2626; color: #dc2626; }
.svc-btn.small { padding: 5px 10px; font-size: 11.5px; }
.svc-btn.tiny { padding: 3px 8px; font-size: 11px; }
.svc-link { font-size: 11.5px; font-weight: 800; color: var(--brand); margin-right: auto; }
.svc-notice {
  border: 1px solid color-mix(in srgb, var(--status-warn) 38%, transparent); background: var(--status-warn-soft); color: var(--status-warn); border-radius: 13px;
  padding: 13px 14px; font-size: 12.5px; line-height: 1.8; display: flex; flex-direction: column; gap: 3px;
}
.svc-notice code, .svc-foot code { background: rgba(0,0,0,.06); padding: 1px 5px; border-radius: 5px; }
.svc-loading { padding: 26px; text-align: center; color: var(--muted); font-size: 13px; }
.svc-logbox { margin-top: 4px; border: 1px solid var(--line-soft); border-radius: 10px; overflow: hidden; }
.svc-log-head { display: flex; justify-content: space-between; align-items: center; padding: 7px 9px; background: var(--surface-2); font-size: 11.5px; font-weight: 800; }
.svc-logbox pre {
  margin: 0; max-height: 230px; overflow: auto; padding: 9px 10px; background: #0f172a; color: #dbeafe;
  font-size: 10.5px; line-height: 1.55; white-space: pre-wrap; word-break: break-all;
}
.svc-foot { margin: 16px 2px 30px; font-size: 11.5px; line-height: 1.7; color: var(--muted); }
@media (max-width: 760px) {
  .svc-grid { grid-template-columns: 1fr; }
  .svc-toolbar { align-items: stretch; }
  .svc-actions { width: 100%; }
  .svc-actions .svc-btn { flex: 1; }
}
</style>
