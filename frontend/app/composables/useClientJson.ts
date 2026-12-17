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
  const req = fetch(url, { headers: { accept: 'application/json' }, cache: useCache ? 'default' : 'no-store' })
    .then((res) => {
      if (!res.ok) throw new Error(`数据请求失败（HTTP ${res.status}）`)
      return res.json() as Promise<T>
    })
    .catch((err) => {
      if (useCache) cache.delete(url)
      throw err
    })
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
  const data = ref<T | null>(null) as Ref<T | null>
  const error = ref<Error | null>(null)
  const loading = ref(true)

  async function reload(): Promise<void> {
    loading.value = data.value === null
    error.value = null
    try {
      data.value = await fetchClientJson<T>(file, opts)
    } catch (e) {
      error.value = e instanceof Error ? e : new Error(String(e))
    } finally {
      loading.value = false
    }
  }

  if (opts.immediate !== false) onMounted(reload)
  return { data, error, loading, reload }
}