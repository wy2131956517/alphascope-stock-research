import type { Ref } from 'vue'
import { onMounted, ref } from 'vue'

/**
 * 浏览器端按需加载静态 JSON（data/<file>），适合大文件与需要轮询刷新的页面：
 *  - 不把大 JSON 内联进 SSG payload / HTML，首屏壳更轻；
 *  - 默认模块级缓存，重复进入页面不重复下载；
 *  - 可传 cache:false 或调用 reload() 强制刷新（盘中模拟实盘用）。
 */
const cache = new Map<string, Promise<unknown>>()
let clientBase = ''
const CLIENT_JSON_TIMEOUT_MS = 30000

function buildUrl(file: string): string {
  let base = clientBase
  if (!base) {
    try {
      const runtimeConfig = useRuntimeConfig()
      base = (runtimeConfig.app.baseURL as string) || '/'
    } catch {
      base = '/'
    }
  }
  const appBase = base.endsWith('/') ? base : `${base}/`
  return `${appBase}data/${file.replace(/^\/+/, '')}`
}

export async function fetchClientJson<T>(file: string, opts: { cache?: boolean } = {}): Promise<T> {
  const url = buildUrl(file)
  const useCache = opts.cache !== false
  if (useCache) {
    const hit = cache.get(url)
    if (hit) return hit as Promise<T>
  }
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), CLIENT_JSON_TIMEOUT_MS)
  const req = fetch(url, {
    headers: { accept: 'application/json' },
    cache: useCache ? 'default' : 'no-store',
    signal: controller.signal,
  })
    .then((res) => {
      if (!res.ok) throw new Error(`数据请求失败（HTTP ${res.status}）`)
      return res.json() as Promise<T>
    })
    .catch((err) => {
      if (useCache) cache.delete(url)
      if (err?.name === 'AbortError') throw new Error('数据请求超时，请检查网络后重试')
      throw err
    })
    .finally(() => clearTimeout(timer))
  if (useCache) cache.set(url, req)
  return req
}

export function useClientJson<T = unknown>(file: string, opts: { cache?: boolean; immediate?: boolean } = {}) {
  // 在组件 setup 阶段固定 baseURL，后续 onMounted / 轮询 / 点击回调不再依赖 Nuxt 上下文
  try {
    const runtimeConfig = useRuntimeConfig()
    clientBase = (runtimeConfig.app.baseURL as string) || '/'
  } catch {
    /* 忽略：由 buildUrl 兜底 */
  }
  // 预渲染阶段把大 JSON 的 preload 链接写进 HTML head，让浏览器在 JS 水合前就开始下载
  try {
    const url = buildUrl(file)
    useHead({
      link: [{ rel: 'preload', as: 'fetch', href: url, crossorigin: 'anonymous' }],
    })
  } catch {
    /* 忽略：非组件上下文或 useHead 不可用时退回 onMounted 再请求 */
  }
  const data = ref<T | null>(null) as Ref<T | null>
  const error = ref<Error | null>(null)
  const loading = ref(true)

  async function reload(force = false): Promise<void> {
    loading.value = data.value === null
    error.value = null
    try {
      const reqOpts = force ? { ...opts, cache: false } : opts
      if (force) cache.delete(buildUrl(file))
      data.value = await fetchClientJson<T>(file, reqOpts)
    } catch (e) {
      error.value = e instanceof Error ? e : new Error(String(e))
    } finally {
      loading.value = false
    }
  }

  if (opts.immediate !== false) onMounted(() => { void reload(false) })
  return { data, error, loading, reload: () => reload(true) }
}