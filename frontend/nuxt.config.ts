// AlphaScope Nuxt 4 静态渲染配置
// 全部门户页面走 SSG（预渲染真实内容，首屏不再空壳等 JSON）；GitHub Pages 项目站点子路径为 baseURL。
const baseURL = process.env.NUXT_APP_BASE_URL || '/alphascope-stock-research/'

export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: false },
  ssr: true,
  app: {
    baseURL,
    head: {
      htmlAttrs: { lang: 'zh-CN' },
      meta: [
        { charset: 'utf-8' },
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'description', content: 'AlphaScope 股票调研工作台：规则化评分、选股、策略跟踪与研报索引。' },
      ],
      link: [{ rel: 'icon', type: 'image/svg+xml', href: `${baseURL}favicon.svg` }],
      script: [
        {
          innerHTML: "(function(){try{var t=localStorage.getItem('as_theme');if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}}catch(e){}})();",
        },
      ],
      title: 'AlphaScope · 股票调研',
    },
  },
  css: ['~/assets/css/tokens.css', '~/assets/css/responsive.css', '~/assets/css/tools.css'],
  // 组件按基名全局自动注册（AppHeader / EChart），与既有模板里的 <AppHeader>、<EChart> 保持一致
  components: [{ path: '~/components', pathPrefix: false }],
  // 说明：原 Element Plus / Pinia 仅用到 1 个输入框 + 3 个下拉，已替换为原生控件并移除依赖，
  // 避免首屏加载 1MB+ 的 UI 库与状态库（详见页面 horizons.vue）。
  // 后端 API 基址：默认留空 = 纯静态 JSON，绝不请求 127.0.0.1（静态托管/CSR 页面不会白等超时）。
  // 需要联调本地后端时显式设置 NUXT_PUBLIC_API_BASE=http://127.0.0.1:8000/api/v1。
  runtimeConfig: {
    public: {
      apiBase: process.env.NUXT_PUBLIC_API_BASE || '',
    },
  },
  nitro: {
    preset: 'static',
    // 本地开发代理：/api 前缀转发到本地后端（web_app.py 默认 8000），仅 dev 生效，不影响静态产物。
    devProxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
    prerender: {
      // 页面路由已在下方显式列全；关闭 crawlLinks，避免 useClientJson 写入的 data/*.json
      // preload 链接被爬虫误当成页面路由预渲染（曾导致 generate 报 5 个 404 并失败）。
      crawlLinks: false,
      routes: [
        '/', '/horizons', '/screener', '/quant-center', '/portfolio-lab', '/paper-trading', '/strategies', '/validation',
        '/capital', '/ai-plan', '/report-index',
        '/stock-calc', '/stock-opt', '/valuation-map', '/sectors', '/lhb', '/history', '/optimizer', '/portfolio',
        '/realtime-paper', '/ths-data', '/company-data', '/broker', '/cloud-report', '/tools', '/build-plan',
        '/ai-services', '/tradingview', '/evolution',
      ],
    },
  },
})