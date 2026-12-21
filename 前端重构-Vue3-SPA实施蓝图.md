# AlphaScope 前端重构实施蓝图（Vue3 全量 SPA 路线）

> **已被《前端重构-Nuxt混合实施蓝图.md》取代（2026-12-17 用户确认采用 Nuxt 混合静态渲染）**。本文保留作为选型与决策过程记录。

> 决策记录（2026-12-17）：**路线 A 全量 Vue3 + Vite SPA**；范围为**全部门户页 + 研报展示 + 动态端**；本地采用**一键预览服务 + JSON 分片**；图表**统一 ECharts**。
> 配套现状盘点见《前端重构方案.md》。本文件只回答"按这个选择具体怎么落地、分几步、每步验收什么"。

---

## 〇、两个必须先讲清的结构性约束

全量 SPA 不能机械理解为"所有页面都变成 Vue 路由"。有两个现有能力与纯 SPA 天然冲突，必须双轨处理：

### 1. 个股研报必须保持"单文件 HTML"，不进 SPA 路由

- 现有 `docs/reports/<代码>_<市场>_<日期>.html`（644 个）和 `reports/` 下研报的核心用途是**单独发给朋友、离线打开、Streamlit 内嵌**。SPA 页面依赖 `assets/*.js` 和分片 JSON，单独拷一个 html 会丢样式和数据。
- 因此最终形态是**两套产物**：
  1. **门户 SPA**：首页、筛选、模拟盘、策略等列表/交互页，Vue3 构建，JSON 分片驱动；
  2. **研报单文件**：个股深度报告、多股对比报告继续由 Python 渲染成**数据内联、ECharts 内联/固定 CDN 的自包含 HTML**（模板可从 f-string 升级为 Jinja2，但产物形态不变）。SPA 中点击个股以新窗口打开 `/reports/xxx.html`，或用全屏路由壳包裹 iframe。
- 历史 644 个研报文件**不批量重生成**，原样可访问；新研报启用新模板。

### 2. GitHub Pages 没有后端，"在线实时调研"不能靠静态 SPA

- Pages 只能托管文件。`web_app.py` 的 `/api/research` 实时拉数、FastAPI 动态能力只在**本机或自有服务器**运行。
- 公网静态门户继续展示 Python 预生成的数据；"输入任意股票实时分析"有三种去向（**D5，待后续拍板，不阻塞前端开工**）：
  - 短期保留 `streamlit_app.py` 作为免费公网动态入口，内部渲染自包含研报；
  - FastAPI 部署到免费容器平台（Render/Railway 等，有休眠与时长限制）；
  - 或明确动态功能仅本地使用，公网只保留预生成门户，调整 README 宣传口径。

---

## 一、技术选型

| 类别 | 选型 | 理由 |
|---|---|---|
| 框架 | Vue 3 + TypeScript + `<script setup>` | 生态成熟、AI 生成代码稳定、适合中后台表格/表单密集页 |
| 构建 | Vite 5/6 | 启动快、产物可带内容 hash、可配置子路径与多输出目录 |
| 路由 | Vue Router，**hash 模式** | GitHub Pages 不支持 history 回退；hash 路由刷新不 404，无需额外 404 技巧 |
| 状态 | Pinia | 自选池、筛选条件、轮询状态、主题 |
| UI 组件库 | **Element Plus**（推荐） | 表格/筛选表单/标签页/对话框/分页/消息齐全，最适合 20+ 数据页，暗色模式可用；若更看重 TS 与轻量可换 Naive UI |
| 图表 | ECharts 5 + vue-echarts，**按需引入** | 统一 K 线、雷达、热力图、净值、资金流、席位关系等；封装统一图表卡与主题 |
| 请求 | 原生 fetch 封装 + 类型定义 | 只读 JSON 分片与 `/api/*`；不引重型请求库 |
| 模板（研报轨） | Jinja2 | 已在 requirements 中，用于自包含研报 HTML，不引入 Node 依赖到研报产物 |
| 运行环境 | 本机 Node v22.23.2 / npm 10.9.8 已验证可用；CI 用 `actions/setup-node@v4` 固定 22 | 用户系统终端若无常驻 Node，建议安装 Node 22 LTS；不影响 Pages 与 Actions |

> 不引入 SSR/Nuxt：站点是纯静态 + 客户端交互，SSR 对 Pages 无收益且增加构建复杂度。

---

## 二、目录与构建产物设计（关键：不能清空 docs/）

`docs/` 同时存放 Python 生成的 `reports/`、`data/`、`history/`、`sectors/`、`stock_opt_data/` 等大量数据，**Vite 绝不能 `emptyOutDir` 整目录清空**。

新增独立前端工程：

```text
frontend/
  package.json
  package-lock.json
  vite.config.ts
  tsconfig.json
  index.html
  src/
    main.ts
    App.vue
    router/index.ts            # hash 路由表，与旧 html 文件名一一对应
    stores/                    # watchlist / theme / paper / polling
    api/
      client.ts                # fetch 封装、错误与 loading 约定
      types.ts                 # 与 JSON 契约对应的 TS 类型
      endpoints.ts             # data/*.json 与 /api/* 地址（含 Pages base）
    components/
      layout/AppLayout.vue     # 统一导航、搜索、主题、返回栏
      common/                  # ScoreRing、HorizonCard、TrafficLight、MetricTable、
                               # PercentileBar、EmptyState、ChartCard、DataTable...
      charts/                  # KLineChart、RadarChart、HeatmapChart、NavCurveChart...
    views/
      HomeView.vue  ScreenerView.vue  HorizonsView.vue  PaperView.vue ...
    styles/tokens.css          # 从旧站收敛的配色/明暗变量
  public/
    favicon 等
```

构建策略（灰度绞杀，而不是一步覆盖根目录）：

1. **M0–M4 期间**：Vite 输出到 `docs/app/`，`base: '/alphascope-stock-research/app/'`，通过 `…/docs/app/index.html` 访问新 SPA；旧站根 `index.html` 与各旧页面照常由 Python 生成，未迁移页面不受影响。
2. **某页迁移完成**：Python 端把对应旧 `<page>.html` 改为一个极小跳转壳（跳到 `app/#/<route>`），保证旧链接、收藏、README 链接不 404；SPA 内对未迁移页面继续用普通 `<a href="xxx.html">` 整页跳转。
3. **全部页面与回归完成后（M5）**：再把 SPA 切为站点根入口，旧跳转壳保留一个版本周期；`docs/reports/`、`docs/sectors/`、`docs/data/` 等真实文件路径始终优先于 SPA 路由，不受影响。

`.gitignore` 增加：

```gitignore
node_modules/
frontend/dist/
```

`docs/app/assets/` 构建产物按现有惯例提交（Pages 直接使用），不提交 sourcemap 或按需关闭。

---

## 三、路由—页面—数据源对照表

| 旧文件（docs/） | SPA 路由（建议） | 数据来源（Python 导出） | 对应旧生成模块 |
|---|---|---|---|
| `index.html` | `#/` | `data/home/*.json`（由 4MB `manifest.json` 裁剪/分片） | `site_builder.py`（`_render_portal_index` 等） |
| `screener.html` | `#/screener` | `data/screener.json` + 股票分片 | `screener_site.py` |
| `horizons.html` | `#/horizons` | `data/horizons.json` | `horizon_site.py` |
| `strategies.html` | `#/strategies` | `data/strategies.json` | `strategy_site.py` |
| `validation.html` | `#/validation` | `validation_snapshot.json`、`future_leak_audit.json` | `validation_site.py` |
| `optimizer.html` | `#/optimizer` | `data/optimizer/*.json` | `optimizer_site.py` |
| `paper.html` | `#/paper` | `data/paper/*.json`、`forward_ledger.json` | `paper_site.py` |
| `realtime_paper.html` | `#/realtime-paper` | `data/realtime_paper/*.json` + 轮询 `/api` | `realtime_paper_site.py`、`realtime_paper.py` |
| `portfolio.html` | `#/portfolio` | `data/portfolio.json` | `portfolio_site.py` |
| `capital.html` | `#/capital` | `data/capital.json` | `capital_site.py` |
| `stock_calc.html` | `#/stock-calc` | `data/stock_calc.json` | `stock_calc_site.py` |
| `stock_opt.html` | `#/stock-opt` | `stock_opt_data/`（已有 587 个分片，直接对齐） | `stock_opt_site.py` |
| `lhb.html` | `#/lhb` | `data/lhb/*.json`（席位画像/协同） | `lhb_site.py` |
| `valuation_map.html` | `#/valuation-map` | `data/valuation_map.json` | `valuation_map_site.py` |
| `sectors/index.html`、`sectors/<id>.html` | `#/sectors`、`#/sectors/:id` | `sectors/data/*.json` | `sector_site.py` |
| `history.html` | `#/history` | `history/YYYY-MM-DD.json` | `history_site.py` |
| `company_data.html` | `#/company-data` | `data/companies/`（已有 338 个分片） | `company_data_site.py` |
| `ths_data.html` | `#/ths-data` | `data/ths/*.json` | `ths_free_site.py` |
| `broker.html` | `#/broker` | `data/broker.json` | `broker_site.py` |
| `quant_center.html` | `#/quant` | `data/quant_center.json` | `quant_center_site.py` |
| `ai_plan.html`、`build_plan.html` | `#/ai-plan`、`#/build-plan` | `data/plans/*.json` | `ai_plan_site.py`、`build_plan_site.py` |
| `cloud_report.html` | `#/cloud-report` | `data/cloud_report.json` | `cloud_report_site.py` |
| `reports/*.html` | **不进 SPA**，新窗口打开真实文件 | 研报自包含（数据内联） | `html_report.py`、对比报告渲染 |

> 迁移每页时若发现该页还有未列出的私有 JSON/接口，以实际代码为准补表，并在 `endpoints.ts` 登记，避免前端硬编码散落路径。

---

## 四、Python 侧改造：把"拼 HTML"拆成"导出数据 + 渲染"

最大工作量不在 Vue，而在从约 2.3 万行视图 Python 中抽出可序列化的页面上下文。逐页采用同一套"三件套"，不要求一次性重写：

1. **抽上下文**：在对应 `*_site.py` 中新增 `build_<page>_context(...) -> dict`，优先复用模块内已有的快照/manifest/计算结果；确实和 HTML 耦合的循环、格式化函数一并迁出或保留为纯函数。
2. **导出 JSON**：构建时写入 `docs/data/<page>.json`（大列表按 `data/<page>/shard_xxxx.json` 分片）；JSON 带 `schema_version`、`generated_at`、`trade_date`。可用 Pydantic 模型描述结构并导出 JSON Schema，前端类型与之对齐。
3. **Vue 渲染 + 对拍**：新增 `views/XxxView.vue` 消费该 JSON；用同一份数据对比旧页面的关键数字、行数、标签、链接；通过后把旧 `<page>.html` 改为跳转壳（灰度期也可暂时保留旧生成函数一个提交周期）。

新增编排模块建议：

```text
stock_research/web/
  __init__.py
  export_json.py        # 统一导出全部页面 JSON（build_site 调用）
  viewmodels/           # 每页 context 组装（从各 *_site.py 逐步迁入）
  spa_manifest.py       # 路由表、旧文件名→hash 路由、跳转壳生成
  report_template.py    # 研报 Jinja2 自包含渲染（阶段 M4）
```

`build_site.py` 增加明确阶段（默认全量）：

```text
拉取/计算 → 导出 data JSON → 渲染研报单文件 → 生成旧页/跳转壳 → （可选）拷贝 SPA 构建产物
```

SPA 的 npm 构建不强制在本机 Python 流程里：本地开发用 Vite dev server；发布前执行一次 `npm run build`，CI 自动执行；`docs/app/` 产物提交入库，保证 Pages 直接可用。

---

## 五、本地开发与 CI

### 本地一键预览（D3 已选）

新增两个脚本（实施时创建）：

- `启动前端开发.bat`：分别启动 FastAPI（`python web_app.py`，提供 `/api` 与 `docs` 数据）和 Vite（`npm run dev`），浏览器打开 Vite 地址；`vite.config.ts` 把 `/api`、`/data`、`/reports` 代理到 `http://localhost:8000`。
- `构建并预览静态站.bat`：`npm run build` 后用 `python -m http.server -d docs 8000` 模拟 Pages 子路径，验证 hash 路由、分片加载、相对资源。

### GitHub Actions（5 个 workflow 统一加 Node 构建）

在安装 Python 依赖、执行刷新/构建之后、提交 `docs/` 之前加入：

```yaml
- uses: actions/setup-node@v4
  with:
    node-version: "22"
    cache: npm
    cache-dependency-path: frontend/package-lock.json
- run: npm ci
  working-directory: frontend
- run: npm run build
  working-directory: frontend
```

涉及：`research-publish.yml`、`paper-daily.yml`、`realtime-open.yml`、`company-data.yml`、`cloud-research.yml`。提交信息与 `git add docs/` 习惯不变；`node_modules` 不入库。

---

## 六、ECharts 统一映射

| 图表 | ECharts 类型 | 主要出现页 |
|---|---|---|
| K 线 + 均线 + 成交量 + 止损/目标线 | `candlestick` + `line` + `bar` + `markLine` + `dataZoom` | 研报、单股回测、盘中模拟 |
| 五维/三视角评分 | `radar` | 首页、研报、三视角 |
| 估值足球场、四象限 | 自定义 `scatter` / `custom` | 估值地图、对比、筛选 |
| PE/PB 历史分位 | `line` + `markArea` | 研报、估值 |
| 财务业绩、资金流 | 柱线双轴 `bar`+`line` | 研报、公司数据 |
| 净值/回撤/超额曲线 | `line` | 策略、验证、组合、回测 |
| 月度收益、相关性 | `heatmap` | 策略、组合 |
| 板块配置、行业分布 | `bar` / `treemap` | 组合、板块 |
| 龙虎榜席位协同 | `graph` | 龙虎榜 |

统一封装 `components/charts/BaseChart.vue`：按需注册组件、跟随明暗主题、窗口 resize、loading 与空数据占位；禁止每页各自初始化实例。研报单文件轨则把 `echarts.min.js` 内联或固定 CDN 版本，用同一套 option 生成函数（Python 侧只输出数据与 option JSON，或由前端 JS 渲染）。

---

## 七、里程碑与验收

> 按页推进，每个里程碑都可独立提交、独立回滚；迁移期间旧站与 `docs/app/` 新站并存。

| 里程碑 | 内容 | 粗估（AI 协作） | 验收 |
|---|---|---|---|
| **M0 骨架** | Vite+TS+路由+Pinia+Element Plus+ECharts；`base` 与 `docs/app` 输出；AppLayout/导航/主题/请求封装；1 个样板页（建议 `horizons` 或 `history`）跑通 JSON 导出与渲染；CI 加 Node | 0.5–1 天 | `npm run dev/build` 通过；Pages 子路径资源不 404；样板页数字与旧页一致 |
| **M1 首页与全局** | 首页分片与表格、三视角列、精选/买入区、全局搜索、返回栏、旧链接跳转壳机制 | 1–2 天 | 首页不再内联全量股票数据；搜索/筛选/跳转可用；旧 `index.html` 切换方案明确 |
| **M2 高频页** | 筛选器、模拟盘、盘中模拟、建仓做 T、单股回测、三视角/策略/验证/前向账本 | 3–5 天 | 每页 JSON 字段对拍、交互与轮询正常；移动端可用 |
| **M3 其余门户页** | 组合、资金、龙虎榜、估值地图、优化器、板块、历史、公司数据、同花顺、券商、量化中心、AI/建仓、云报告 | 5–8 天 | 路由表全部覆盖；未迁页整页跳转兜底 |
| **M4 研报与动态端** | Jinja2 研报模板与 ECharts 统一（保持单文件/离线）；FastAPI 改为 API + 托管 SPA，删除正则改 HTML；Streamlit 对齐；本地一键脚本 | 3–5 天 | 单股/对比研报可单独发送且离线可开；`/api/research` 全链路通；Streamlit 可渲染 |
| **M5 切换与回归** | SPA 切根入口、旧跳转壳、5 个 Action 验证、链接/体积/移动端/隐私扫描、README 更新 | 1–2 天 | 旧 URL 不 404；首页与数据体积下降；CI 全绿；`privacy_scan` 通过 |

**每页统一验收**：① Python JSON 与旧页关键字段 diff；② 筛选/排序/分页/图表/表单/轮询手测；③ 旧文件名跳转或共存策略生效；④ 明暗主题与手机宽度；⑤ 无个人路径/密钥。

---

## 八、主要风险与对策

1. **上下文抽取耦合深**：部分页面在拼 HTML 循环里临时计算。对策：先抽纯函数与 context，保持计算结果不变；必要时让旧生成器与 JSON 导出共用同一 context，避免两套口径。
2. **大 JSON 拖慢首屏**：`manifest.json` 约 4MB、`hist_backtest_data.js` 约 8MB。对策：路由级懒加载、列表字段裁剪、按股票/日期分片、HTTP 缓存；首屏只取摘要。
3. **Pages 子路径与刷新**：固定 `base=/alphascope-stock-research/`、使用 hash 路由；本地用 http 服务而非 `file://` 验证。
4. **构建误删数据**：Vite `emptyOutDir=false` 且 `assetsDir=assets/spa`，与 Python 产物隔离；M5 前不覆盖根 `index.html`。
5. **CI 与本地 Node 差异**：统一 Node 22、提交 `package-lock.json`、`npm ci`；CI 中先跑 Python 数据再构建前端。
6. **公网动态能力缺口**：M4 前确定 Streamlit/容器部署/仅本地三选一（D5），避免上线后才发现"在线实时调研"在 Pages 不可用。
7. **工作量感知**：全量迁移以周计，建议严格按 M0→M5 顺序、每页一个提交；不建议在骨架未验证前批量生成 20 个页面。

---

## 九、M0 开工清单（确认后执行）

1. 在 `frontend/` 初始化 Vue3+TS+Vite 工程，配置 `base`、hash 路由、输出到 `docs/app/`（不清空 docs）。
2. 接入 Element Plus、ECharts 按需、Pinia；建立 AppLayout、导航、主题变量、fetch 封装。
3. 选 `horizons`（数据相对独立）作为样板：新增 `build_horizons_context()` 与 `docs/data/horizons.json` 导出，完成 `HorizonsView.vue`。
4. 加 `启动前端开发.bat`；改一个 workflow 验证 Node 构建。
5. 产出 M0 对比截图/数值对拍，再决定是否批量推进 M1/M2。
