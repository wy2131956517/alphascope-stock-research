# AlphaScope 前端重构实施蓝图（Nuxt 4 混合静态渲染·定稿）

> 决策（2026-12-17）：**Nuxt 4 混合渲染**——默认静态生成（SSG）产出每页 HTML，少数重交互页按路由切换为客户端渲染（SPA 模式）；数据仍由 Python 导出 JSON 分片；图表统一 ECharts；本地用一键开发/预览服务；研报继续走自包含单文件。
> 本文取代《前端重构-Vue3-SPA实施蓝图.md》；选型依据见《前端选型核实与蓝图修订-20261217.md》。

---

## 一、总体形态

```text
Python 数据/评分/回测层（不改口径）
        │  build_site.py / export_json.py
        ▼
docs/data/<page>.json（+ 分片）      docs/reports/*.html（Jinja2 自包含，双轨）
        │                                  ▲
        ▼                                  │ 普通链接新窗口打开
frontend/（Nuxt 4.7 + Vue 3 + TS + Element Plus + ECharts）
   ├─ 静态生成页：/horizons /history /valuation-map /sectors /lhb …   → docs/<page>.html
   ├─ 客户端渲染页（routeRules ssr:false）：/screener /paper /realtime-paper /stock-opt …
   └─ 统一布局：导航、全局搜索、主题、返回栏、页脚
        │ nuxt generate → .output/public
        ▼
frontend/scripts/sync-to-docs.mjs → docs/（只覆盖已迁移页，不删除其他文件）
```

- **默认 SSG**：构建时预渲染成静态 HTML，首屏直接有内容；水合后仍可交互。
- **按路由混合**：选股器、模拟盘/盘中模拟、单股回测/优化器、建仓做 T 等重状态页用 `routeRules: { '/screener': { ssr: false } }` 客户端渲染，避免 SSR 水合开销与状态不一致。
- **纯静态托管**：不启用 Nitro Server Routes / SSR 服务端；`web_app.py` 的实时调研仍由本地 FastAPI 承担。
- **个股研报轨不变**：`reports/*.html` 644 个历史文件不批量重写；新研报由 Python/Jinja2 输出为自包含单文件（ECharts 内联/固定版本），不经过 Nuxt。

---

## 二、目录约定

```text
frontend/
  nuxt.config.ts              # baseURL、routeRules、prerender、Element Plus、ECharts
  package.json / package-lock.json
  app/
    app.vue
    layouts/default.vue       # 顶部导航 + 搜索 + 返回栏 + 页脚
    pages/
      horizons.vue            # M0 样板页（三视角）
      screener.vue  paper.vue  realtime-paper.vue  stock-opt.vue …（后续）
    components/
      layout/AppHeader.vue
      charts/EChart.vue       # ECharts 按需注册、主题、resize、dispose
      common/ScoreBadge.vue / HorizonCard.vue / DataTable.vue / EmptyState.vue …
    assets/css/tokens.css     # 颜色/间距/圆角/明暗变量（对齐旧站）
    composables/usePageData.ts  # 基于 baseURL 的 JSON 拉取与错误处理
    types/                    # 与 Python 导出的 JSON 契约对应
  public/data/*.json          # 开发期由 scripts/sync-data.mjs 从 docs/data 复制（不进仓库）
  scripts/
    sync-data.mjs             # docs/data → public/data（dev/build 前）
    sync-to-docs.mjs          # .output/public → docs（页面文件展平为 <page>.html）
stock_research/web/
  __init__.py
  export_json.py              # 每页 context → docs/data/<page>.json（M0 已含 horizons）
```

Nuxt 4 默认源码目录为 `app/`，无需额外 `srcDir` 配置。

---

## 三、路由与渲染模式对照

| 旧文件 | Nuxt 路由 | 产物 | 渲染模式 | 数据源 |
|---|---|---|---|---|
| `index.html` | `/` | `docs/index.html` | SSG | `data/home.json` + 分片 |
| `horizons.html` | `/horizons` | `docs/horizons.html` | **SSG（M0 样板）** | `data/horizons.json` |
| `screener.html` | `/screener` | `docs/screener.html` | 客户端 `ssr:false` | `data/screener.json` |
| `paper.html` | `/paper` | `docs/paper.html` | 客户端 | `data/paper.json` |
| `realtime-paper.html` | `/realtime-paper` | `docs/realtime_paper.html` | 客户端 + `/api` 轮询 | `data/realtime_paper.json` |
| `stock_opt.html` | `/stock-opt` | `docs/stock_opt.html` | 客户端 | `stock_opt_data/*`（已有分片） |
| `stock_calc.html` | `/stock-calc` | `docs/stock_calc.html` | 客户端 | `data/stock_calc.json` |
| 其余门户页 | 同名 kebab 路由 | 同名 `docs/*.html` | SSG | `data/<page>.json` |
| `sectors/<id>.html` | `/sectors/:id` | `docs/sectors/<id>.html` | SSG（prerender 列表） | `sectors/*.json` |
| `reports/*.html` | 不进 Nuxt | 原文件 | — | 研报自包含 |

> 文件名映射在 `sync-to-docs.mjs` 的页面注册表维护：Nuxt 路由 → 目标 `docs/` 文件名。带下划线的旧文件（`realtime_paper.html`、`stock_opt.html`、`ai_plan.html` 等）在路由上保持旧名或做跳转，规则以"旧 URL 不 404"为准。

---

## 四、Nuxt 关键配置

```ts
// nuxt.config.ts 要点
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: false },
  app: {
    baseURL: process.env.NUXT_APP_BASE_URL || '/alphascope-stock-research/',
    head: { title: 'AlphaScope · 股票调研', htmlAttrs: { lang: 'zh-CN' } },
  },
  css: ['~/assets/css/tokens.css'],
  modules: ['@element-plus/nuxt', '@pinia/nuxt'],
  routeRules: {
    '/screener': { ssr: false },
    '/paper': { ssr: false },
    '/realtime-paper': { ssr: false },
    '/stock-opt': { ssr: false },
    '/stock-calc': { ssr: false },
  },
  nitro: {
    preset: 'static',
    prerender: { routes: ['/', '/horizons'], crawlLinks: true },
  },
})
```

- **baseURL**：GitHub Pages 项目站点固定 `/<仓库名>/`；本地 `npm run dev` 默认也使用该前缀（访问 `http://localhost:3000/alphascope-stock-research/`），数据请求统一走 `useRuntimeConfig().app.baseURL + 'data/xxx.json'`，避免路径不一致。
- **客户端页在 `nuxt generate` 下的产出**：对 `ssr:false` 路由会生成带 SPA 外壳的 html，数据在浏览器端拉取。
- **JSON 拉取**：`usePageData<T>('horizons')` 封装 `fetch(base + 'data/horizons.json')`，带 loading/error 状态；构建期 SSG 页面用 `useAsyncData` 预取数据，静态 HTML 中直接包含渲染结果（首屏无需二次请求）。

> 注意：SSG 构建时若 `usePageData` 用 `fetch` 读 `docs/data`，需要在构建前把 JSON 放到 `frontend/public/data/`（`scripts/sync-data.mjs` 负责）。这样 SSG 输出的 HTML 已包含数据，运行时无需再拉取；`ssr:false` 页面则运行时从站点 `data/` 拉取。

---

## 五、本地与 CI

### 本地
1. `python -m stock_research.web.export_json horizons`（把 `docs/manifest.json` 转成 `docs/data/horizons.json`，并复制到 `frontend/public/data/`）
2. `cd frontend && npm install`（首次）
3. `npm run dev` → `http://localhost:3000/alphascope-stock-research/`
4. `npm run generate` 构建静态产物；`node scripts/sync-to-docs.mjs --dry-run` 先看将覆盖哪些 docs 文件，再加 `--apply` 写入。

新增 `.bat`：`启动前端开发.bat`、`构建Nuxt并同步docs.bat`。

### GitHub Actions
5 个 workflow 在 Python 产出 `docs/` 之后增加：
```yaml
- uses: actions/setup-node@v4
  with: { node-version: "22", cache: npm, cache-dependency-path: frontend/package-lock.json }
- run: npm ci && npm run generate && node scripts/sync-to-docs.mjs --apply
  working-directory: frontend
```
`node_modules`、`.nuxt`、`.output` 写入 `.gitignore`；`docs/` 构建产物照常提交。

---

## 六、M0 已完成范围（本次落地）

- `stock_research/web/export_json.py`：从 `docs/manifest.json` + `backtest/summary.json` 生成 `docs/data/horizons.json`（KPI、三视角榜单/全量/分歧榜、验证数据），并复制到 `frontend/public/data/`。
- `frontend/` Nuxt 4 工程：`tokens.css`、`AppHeader`、`EChart` 封装、`horizons.vue` 完整复刻原有内容（KPI、三视角榜单、分歧榜、全池筛选表 + ECharts 散点、验证表、局限说明）；采用与旧站一致的视觉风格。
- `npm run generate` 产出静态 `horizons` 页，与旧 `docs/horizons.html` 做数据对拍（KPI 数值、榜单行数、全池行数）。
- M0 期间**不改写 `docs/horizons.html`**，先在 `.output/public` 验证；确认后再进入 M1 逐页迁移。

---

## 七、里程碑（Nuxt 版）

| 里程碑 | 内容 | 验收 |
|---|---|---|
| **M0（本次）** | Nuxt 工程 + 三视角样板页 + JSON 导出 + 构建 | 静态页数值与旧页一致，ECharts 渲染正常，移动端不溢出 |
| **M1** | 首页、全局搜索、导航/返回栏；`manifest.json` 拆 `data/home/*.json` 分片 | 首页 HTML 壳显著变小；旧链接可用 |
| **M2** | 高频交互页：screener、paper、realtime-paper、stock-calc、stock-opt、strategies、validation | `ssr:false` 路由可用，轮询/筛选/排序正常 |
| **M3** | 其余门户页：valuation-map、lhb、portfolio、capital、optimizer、sectors、history、company-data、ths-data、broker、quant、ai-plan/build-plan、cloud-report | 路由表全部覆盖；旧 URL 不 404 |
| **M4** | 研报 Jinja2 模板化（单文件自包含）+ ECharts 统一；FastAPI 改 API+托管 SPA，去掉正则改 HTML；Streamlit 对齐 | 研报可单独发送离线打开；`/api/research` 全链路通 |
| **M5** | `sync-to-docs` 正式覆盖 docs、清理旧拼接代码、5 个 Action 全绿、隐私扫描、README 更新 | 本机与线上 Pages 均正常，体积/加载有改善记录 |

---

## 八、风险与边界

1. **SSG 构建期数据**：`nuxt generate` 时需要 `frontend/public/data/*.json` 现成——用 `prebuild` 钩子自动同步，避免忘记。
2. **`docs/` 不能被清空**：Nuxt 输出在 `.output/public`，由 `sync-to-docs.mjs` 白名单覆盖；`reports/`、`history/`、`sectors/`、`data/`、`stock_opt_data/` 默认不触碰。
3. **研报与 SPA**：`reports/*.html` 是静态文件链接，不经过 Vue Router；Nuxt 静态生成不会生成与 `reports/` 冲突的路由。
4. **公网实时调研**：Pages 无后端，继续保留 Streamlit；是否上容器部署在 M4 前决定。
5. **Element Plus + Nuxt SSR**：使用 `@element-plus/nuxt` 自动按需引入；客户端组件（图表、窗口）放 `onMounted` 或 `<ClientOnly>`，避免 `window` 报错。
6. **ECharts 6 SSR**：仅在 `onMounted` 动态 `import('echarts/core')` 注册所需组件，避免构建期访问 DOM。

---

## 九、下一步（M1 开工前需确认）

- 首页 `manifest.json`（约 4MB）的拆分字段与分片粒度；
- 全局导航是否沿用现有 7 个主导航 + 量化中心子导航；
- 是否保留旧页面中 `readability.js` 的折叠长文与 `search_overlay` 的搜索浮层（建议在 Nuxt 布局中重做搜索，不再注入脚本）。