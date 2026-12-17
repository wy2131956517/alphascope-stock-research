import type { Ref } from 'vue'
import { ref } from 'vue'

/**
 * 纯静态 JSON 运行时加载器（面向 CSR / ssr:false 页面）。
 *
 * 与 usePortalData 的区别：
 *  - usePortalData：API 优先、静态 JSON 兜底，供 SSR/SSG 页面在构建期就能取到数据；
 *  - useStaticJson：**直接读取静态 JSON**（public/data/<name>.json 经 sync-data 同步），
 *    不请求后端 API，避免纯静态托管时先打一次不可达 API 再回退造成的延迟与报错噪音。
 *
 * 路径拼接基于 runtimeConfig.app.baseURL（GitHub Pages 子路径），例如：
 *   baseURL = '/alphascope-stock-research/'  ->  '/alphascope-stock-research/data/horizons.json'
 *
 * 服务端 / prerender 兜底：若该 composable 被 SSR 页面调用，服务端直接读构建期副本
 * public/data/<name>.json，不依赖浏览器路径；浏览器端一律走 fetch。
 */

export interface UseStaticJsonResult<T> {
  /** 数据载荷；加载中或失败时为 null */
  data: Ref<T | null>
  /** 错误对象；成功时为 null（页面按空态/加载态处理，不直接对外暴露报错细节） */
  error: Ref<Error | null>
  /** 是否正在加载 */
  loading: Ref<boolean>
  /** 手动重新加载 */
  refresh: () => Promise<void>
}

const FETCH_TIMEOUT_MS = 4000

export function useStaticJson<T = unknown>(name: string): UseStaticJsonResult<T> {
  const runtimeConfig = useRuntimeConfig()
  const appBase = (runtimeConfig.app.baseURL as string) || '/'
  const base = appBase.endsWith('/') ? appBase : `${appBase}/`
  const staticUrl = `${base}data/${name}.json`

  const data = ref<T | null>(null) as Ref<T | null>
  const error = ref<Error | null>(null)
  const loading = ref(true)

  async function readStatic(): Promise<T> {
    if (import.meta.server) {
      // 服务端 / prerender 兜底：直接读构建期副本，避免依赖浏览器路径。
      const { readFile } = await import('node:fs/promises')
      const { resolve } = await import('node:path')
      const filePath = resolve(process.cwd(), 'public', 'data', `${name}.json`)
      const raw = await readFile(filePath, 'utf8')
      return JSON.parse(raw) as T
    }

    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS)
    try {
      const res = await fetch(staticUrl, {
        signal: controller.signal,
        headers: { accept: 'application/json' },
      })
      if (!res.ok) throw new Error(`静态 JSON 请求失败（HTTP ${res.status}）`)
      return (await res.json()) as T
    } finally {
      clearTimeout(timer)
    }
  }

  async function load(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      data.value = await readStatic()
    } catch (e) {
      error.value = e instanceof Error ? e : new Error(String(e))
      data.value = null
    } finally {
      loading.value = false
    }
  }

  // 浏览器挂载后取数；服务端渲染壳阶段不触发请求。
  onMounted(load)

  return { data, error, loading, refresh: load }
}
