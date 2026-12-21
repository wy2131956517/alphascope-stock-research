# AlphaScope 后端架构升级方案（Python · 2026-12）

> 先澄清：**后端本来就是 Python**（`stock_research/` + 根目录 `web_app.py` 的 FastAPI），不是 Node。之前的问题不是语言，而是**架构**：数据计算散落在 3.6 万行 `reporting/*.py` 的 HTML 拼接里，导出 JSON 只是临时脚本，动态端靠正则改静态 HTML。
>
> 本次起按「契约先行 + 分层架构」直接改后端：**同一份 Pydantic 契约同时供 `/api/v1/*` 动态接口和 `docs/data/*.json` 静态导出使用**，Nuxt 只做展示层。

## 一、目标架构（Pragmatic Clean Architecture）

```
┌─────────────────────────────────────────────────────────────┐
│ 接入层（adapter）                                             │
│  • stock_research/api/        FastAPI /api/v1/*（动态接口 + OpenAPI）│
│  • stock_research/web/export_json.py  静态 JSON 导出（GitHub Pages）│
│  • web_app.py                 旧工作台入口，挂载 /api/v1 兼容       │
├─────────────────────────────────────────────────────────────┤
│ 应用服务层（application）                                     │
│  • stock_research/services/   HorizonsService / PortalService │
│    纯业务编排，不依赖 FastAPI、不拼 HTML，进程内按数据版本缓存     │
├─────────────────────────────────────────────────────────────┤
│ 契约层（schemas）                                             │
│  • stock_research/schemas/    Pydantic v2 模型，字段类型唯一来源  │
├─────────────────────────────────────────────────────────────┤
│ 基础设施层（infrastructure）                                  │
│  • stock_research/repositories/portal.py  只读 JSON 仓库 + mtime 缓存 │
│  • stock_research/analysis/                原有评分/回测算法（不改口径）│
│  • stock_research/providers/               数据抓取（不改）          │
└─────────────────────────────────────────────────────────────┘
```

**技术选型与理由**

| 关注点 | 选型 | 理由 |
|---|---|---|
| Web 框架 | FastAPI（已在用） | 原生 Pydantic v2、自动 OpenAPI 文档、依赖注入，团队已有代码基础 |
| 契约 | Pydantic v2 模型 | 运行时校验 + 类型提示 + 自动生成 JSON Schema，避免前后端字段漂移 |
| 数据读取 | 只读仓库 + 文件 mtime 缓存 | 当前是单机 JSON 文件数据，无数据库；mtime 缓存可避免每次请求重读 4MB manifest |
| 静态发布 | 同一服务 → `docs/data/*.json` | GitHub Pages 无后端，静态导出与 API 必须同源同口径 |
| 测试 | `unittest`（stdlib） | 不新增依赖即可回归；后续再引入 pytest/httpx |
| 异步/任务队列 | 暂不引入 Celery/Redis | 当前是本地单机 + 5 个 GitHub Actions 定时任务，引入消息队列属于过度设计；重任务（实时调研）先用 FastAPI 后台任务 + SQLite 状态表起步 |

## 二、API v1 契约（本次已落地）

独立启动：

```powershell
.\.venv\Scripts\python.exe -m stock_research.api --port 8001
# Swagger 文档：http://127.0.0.1:8001/api/docs
# OpenAPI JSON：http://127.0.0.1:8001/api/v1/openapi.json
```

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/health` | 健康检查（服务名、版本、服务器时间） |
| GET | `/api/v1/overview` | 门户数据概览（总标的数、数据日期、市场分布） |
| GET | `/api/v1/horizons` | 三视角评分总览（与 `docs/data/horizons.json` 同源） |
| GET | `/api/v1/horizons/{symbol}` | 按代码查单只标的行（如 `600428`），不存在返回 404 |

旧版 `web_app.py` 的 `/api/manifest`、`/api/search`、`/api/research`、`/view/*` 全部保留，并同样挂载了 `/api/v1/*`，不破坏现有使用方式。

## 三、本次已完成的改动

1. 新增 `stock_research/schemas/horizons.py`：`HorizonsPayload`、`HorizonSummary`、`HorizonRow`、`HorizonValidationBlock`、`PortalOverview` 等 Pydantic v2 模型。
2. 新增 `stock_research/repositories/portal.py`：`PortalRepository`，统一读取 `docs/manifest.json` 与 `backtest/summary.json`，按 mtime 缓存、线程安全。
3. 新增 `stock_research/services/horizons.py` 与 `services/portal.py`：`HorizonsService`（含进程内缓存、按代码查询）、`PortalService`。
4. 新增 `stock_research/api/`：`create_app()` 工厂、依赖注入、`system` / `horizons` 两个 router、`python -m stock_research.api` 启动入口。
5. 重构 `stock_research/web/export_json.py`：不再自己拼 dict，改为调用 `HorizonsService` 并 `model_dump(mode="json")`；与旧版导出**逐字段对拍一致**（644 行、短/中/长三视角、验证数据全部相同，仅 `generated_at` 时间戳不同）。
6. `web_app.py` 挂载 `api_router` 到 `/api/v1`。
7. 新增 `tests/test_horizons_contract.py`（标准库 unittest）。

## 四、后续阶段（按性价比排序）

| 阶段 | 内容 | 验收 |
|---|---|---|
| **B1（下一步）** | 逐页补齐契约：首页 `manifest` 拆分（overview / stocks 分片 / 各模块摘要）、筛选器 `screener` 查询参数与分页、量化中心 `quant-center`、纸面交易 `paper-trading`、估值地图、资金计划…每页一个 `schemas/<page>.py` + `services/<page>.py` + 导出器 | 每页 `docs/data/<page>.json` 通过模型校验；`/api/v1/<page>` 返回同模型；JSON 体积与首屏字段最小化 |
| **B2** | 重构 `web_app.py` 的 `/api/research`：`ResearchService` 封装验证、落盘、异步任务；旧的正则改 HTML 路由 `/view/*` 保留只做静态托管，不再用字符串替换注入表单 | 动态调研接口有 Pydantic 请求/响应模型；OpenAPI 可见；返回任务 ID/状态 |
| **B3** | 研报渲染统一 Jinja2 模板（单文件自包含 + ECharts 内联），`reporting/html_report.py` 中的 f-string 页面迁移到模板；旧 644 份 `docs/reports/*.html` 保留不动 | 新研报用模板生成，可离线打开 |
| **B4** | 观测与质量：结构化日志、请求 ID、`pytest` + `httpx` 接口测试、CI 跑 `unittest/pytest` 与导出校验、隐私扫描 | CI 绿灯；接口契约测试覆盖所有 `/api/v1/*` |
| **B5** | 数据层演进（按需）：历史行情/回测结果从 pickle/JSON 迁到 Parquet + DuckDB 查询；PIT 财务面板；多进程抓取任务队列 | 只读查询延迟下降、长历史数据质量报告可产出 |

## 五、边界

- **不改量化口径**：本次只搬数据组装逻辑，`analysis/`、`strategies/` 的算法与回测参数一律不动。
- **不引入 Node 后端**：Nuxt 只做前端；Pages 上无服务端，动态功能仍由 Python FastAPI 或本地进程承担。
- **不重写 644 份历史研报**，不在本次批量迁移全部 30 个 `reporting` 模块；按页迁移、每页对拍。
- 重设施（Redis/Kafka/Postgres/微服务）暂不引入：当前数据规模（644 只、单机、GitHub Pages）用不上，先把契约与分层做扎实。