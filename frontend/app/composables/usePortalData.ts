import type { Ref } from 'vue'

/**
 * 门户数据访问层：默认直接读取静态 JSON（data/<name>.json）。
 *
 * 重要修复：以前默认硬编码 `http://127.0.0.1:8001/api/v1`，在纯静态托管 / 无后端
 * 的本机浏览器里会先等待本地端口超时（最长 5 秒）再回退静态 JSON，CSR 页面因此
 * 明显“卡”。现在 apiBase 默认空字符串——不配置就绝不请求本地 API：
 *  - 构建期（SSG prerender）：服务端直接读 public/data/<name>.json，无网络超时；
 *  - 浏览器端：优先复用水合 payload；refresh 时读取静态 data/<name>.json；
 *  - 如需联调后端：设置环境变量 NUXT_PUBLIC_API_BASE=http://127.0.0.1:8000/api/v1，
 *    仅此时才把 API 作为首选（失败仍回退静态 JSON，超时 1.5 秒）。
 *
 * 同时给静态请求加了模块级 Promise 缓存，重复进入页面不会重复下载/解析大 JSON。
 */

export interface UsePortalDataResult<T> {
  /** 类型安全的数据载荷；加载失败或暂无数据时为 null */
  data: Ref<T | null>
  /** 错误信息；成功时为 null */
  error: Ref<Error | null>
  /** 是否正在加载 */
  loading: Ref<boolean>
  /** 手动刷新（重新走一遍 API -> 静态 JSON 流程） */
  refresh: () => Promise<void>
}

const API_TIMEOUT_MS = 1500
const STATIC_TIMEOUT_MS = 15000

function stripTrailingSlash(p: string): string {
  return (p || '').replace(/\/+$/, '')
}

// 以 URL 为 key 的静态 JSON 缓存；失败时清除，允许重试。
const staticCache = new Map<string, Promise<unknown>>()

function fetchJson<T>(url: string, timeoutMs = API_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  return fetch(url, {
    signal: controller.signal,
    headers: { accept: 'application/json' },
  })
    .then((res) => {
      if (!res.ok) throw new Error(`请求失败（HTTP ${res.status}）`)
      return res.json() as Promise<T>
    })
    .finally(() => clearTimeout(timer))
}

export function usePortalData<T = unknown>(
  name: string,
  options: { default?: T } = {},
): UsePortalDataResult<T> {
  const runtimeConfig = useRuntimeConfig()
  const appBase = (runtimeConfig.app.baseURL as string) || '/'
  const base = appBase.endsWith('/') ? appBase : `${appBase}/`
  const apiBase = stripTrailingSlash((runtimeConfig.public.apiBase as string) || '')
  const staticUrl = `${base}data/${name}.json`

  async function readStaticJson(): Promise<T> {
    if (import.meta.server) {
      // 服务端 / prerender 阶段直接读构建期副本 public/data，避免依赖浏览器路径。
      const { readFile } = await import('node:fs/promises')
      const { resolve } = await import('node:path')
      const filePath = resolve(process.cwd(), 'public', 'data', `${name}.json`)
      const raw = await readFile(filePath, 'utf8')
      return JSON.parse(raw) as T
    }
    const cached = staticCache.get(staticUrl)
    if (cached) return cached as Promise<T>
    const req = fetchJson<T>(staticUrl, STATIC_TIMEOUT_MS).catch((err) => {
      staticCache.delete(staticUrl)
      throw err
    })
    staticCache.set(staticUrl, req)
    return req
  }

  async function loadData(): Promise<T> {
    if (apiBase) {
      try {
        return await fetchJson<T>(`${apiBase}/${name}`)
      } catch {
        // API 不可用：回退静态 JSON；静态文件也缺失时向上抛错，由页面按空态处理。
      }
    }
    return await readStaticJson()
  }

  const asyncData = useAsyncData<T>(`portal:${name}`, loadData, options.default !== undefined
    ? { default: () => options.default as T }
    : {})

  return {
    data: asyncData.data as Ref<T | null>,
    error: asyncData.error as Ref<Error | null>,
    loading: asyncData.pending,
    refresh: async () => {
      staticCache.delete(staticUrl)
      await asyncData.refresh()
    },
  }
}