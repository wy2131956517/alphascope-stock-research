# 全市场公司资料库（可扩展增量数据管线）

目标：覆盖全部活跃 A 股公司，把公司资料拆成可插拔模块；以后新增字段/数据源，只需新增一个模块文件并启用，脚本会自动为所有公司抓取、缓存、校验、导出和上线，无需改动管线或前端。

## 快速使用

```bash
# 增量刷新（TTL 到期/版本升级/上次失败的模块才会重抓）
.venv\Scripts\python.exe refresh_company_data.py

# 限时刷新，到点保存缓存和已抓取的数据，下次自动续跑
.venv\Scripts\python.exe refresh_company_data.py --max-minutes 25

# 只刷新某些模块 / 指定公司 / 强制重抓
.venv\Scripts\python.exe refresh_company_data.py --modules profile,research_reports
.venv\Scripts\python.exe refresh_company_data.py --codes 600519,000858 --force

# 只把 SQLite 缓存导出为网页静态数据 / 导出并打印质量摘要
.venv\Scripts\python.exe refresh_company_data.py --export-only
.venv\Scripts\python.exe refresh_company_data.py --verify
```

本机缓存：`.cache/company_data/company_data.sqlite3`（不进仓库）。在 CI 或新机器上首次运行会先从已提交的 `docs/data/companies/shards/` 回填缓存，因此只刷新过期模块，不会每次全量重抓。

## 当前模块

| 模块 | 范围 | 默认 TTL | 数据源 | 说明 |
|---|---|---|---|---|
| `market_snapshot` | 全市场批量 | 15 分钟 | 同花顺 `all_a_share_quotes` 一次全量 | 公司池/名称/行业/价格/涨跌幅/成交/市值/PE 等；单次 `limit=10000` 避免盘中排序变化导致分页漏股（5587 家） |
| `profile` | 单公司 | 7 天 | 同花顺 `short_term_highlights` | 短线亮点、主营、最赚钱业务、概念标签、实控人、地区、人气排名；同花顺未收录的个股标记 `warn` 并由 `company_basic` 自动补齐（收录 5148 家） |
| `company_basic` | 全市场批量 | 7 天 | 东方财富 F10 `RPT_F10_BASIC_ORGINFO` 全量分页（6 并发） | 公司全称/英文名/曾用名、证券与交易市场、东财与证监会行业、主营、经营范围、公司简介、省份、注册/办公地址、注册资本、员工数、成立/上市日期、实控人、法代/董事长/总经理/董秘、官网/邮箱/电话、统一社会信用代码（5587 家全覆盖，约 8 秒） |
| `research_reports` | 全市场批量 | 24 小时 | 东方财富研报列表接口 | 按股票分组保留最新 3 篇（180 天窗口），标题/机构/评级/分析师/日期/原文链接（1958 家有研报，共 4105 篇） |
| `corporate_actions` | 全市场批量 | 7 天 | 东方财富分红送配接口 | 最近 730 天分红、送转、配股记录，按股票保留最近 8 条（4189 家有记录） |
| `concept_tags` | 单公司（默认关闭） | 7 天 | 同花顺 `concept_tags` | 概念词云与强度，开启后自动纳管 |

> 免费接口偶发限频/失败时：保留旧数据，并把该模块标记为 `error`；下一次运行优先重试。`status=ok` 且数据为空表示接口成功但公司确实没有该数据（例如无券商研报覆盖）。

## 新增一个模块（自动生效）

在 `stock_research/company_data/modules/` 下新增文件，例如 `fundamentals.py`：

```python
from ..registry import BatchModule, register_module


@register_module
class FundamentalsModule(BatchModule):
    name = "fundamentals"
    version = 1
    ttl_hours = 24
    description = "财务指标（示例）"
    fill_missing = True          # 批量模块：未返回的公司自动写入空值
    empty_value = {}

    def fetch_all(self):
        # 返回 {6位代码: 数据}，可以是 dict/list
        return {...}

    def validate(self, data):
        return []                # 返回问题列表；非空会记为 warn
```

也可以继承 `CompanyDataModule` 实现单公司 `fetch(code, ths_code)`。然后在 `config.json` 的 `modules` 中加：

```json
"fundamentals": {"enabled": true, "ttl_hours": 24, "version": 1, "params": {}}
```

`registry.discover_modules()` 会自动导入所有模块文件；`refresh_company_data.py` 按 TTL/版本自动抓取；导出器会在公司详情 `modules.fundamentals` 中写出；前端会自动在“其他数据”区块展示新模块（如需专门 UI，再加一个渲染函数即可）。

## 数据流与导出格式

```
数据源 → 模块 fetch/fetch_all → 校验 validate → SQLite 缓存（TTL/状态/错误）
                                              ↓
docs/data/companies/index.json          全市场精简索引（搜索/筛选/排序，含 module_shards 路径）
docs/data/companies/quality.json        覆盖率、更新时间、近期错误、模块元信息
docs/data/companies/shards/shard_XXXX.json        主分片：每 100 家公司的 basic 与各模块状态/更新时间
docs/data/companies/modules/<模块>/shard_XXXX.json  按模块拆分的数据分片（行情、画像、F10、研报、分红各自独立）
docs/company_data.html                  全市场公司资料库前端
```

> 为什么按模块拆分分片：每天行情刷新只会改写 `modules/market_snapshot/` 分片，其他模块文件内容不变，Git 不会重复提交几十 MB 的大文件；新增模块会自动生成自己的 `modules/<name>/` 分片，前端点击公司时并行加载对应分片，无需改加载逻辑。回填缓存时 `CompanyStore.hydrate_from_export()` 会自动合并主分片与模块分片。

- 索引字段：`[code, name, market, board, industry, pinyin, price, pct, mcap, pe, reports, shard, status]`
- 质量摘要 `quality.json` 的 `counts`：`companies/profile_ok/profile_content/basic_ok/basic_content/reports_ok/reports_content/report_items/actions_ok/actions_content/market_ok`；`profile_ok` 包含正常与 `warn`（同花顺未收录），`profile_content` 表示确实有亮点内容。
- 状态码：`0=完整`（画像+研报模块已抓取）、`1=部分`、`2=待补`
- 每个公司详情包含 `basic` 与 `modules.<name>.{version, fetched_at, status, error, data}`，前端详情里显示每个模块的更新时间和状态。

## 自动运行

- 本地：直接运行 `refresh_company_data.py`，可配合系统任务计划定时执行。
- 云端：`.github/workflows/company-data.yml` 已配置每天北京时间约 06:00、15:05 自动增量刷新并提交 `docs/data/companies`。
  - 如希望使用自己的同花顺账号（减少临时账号限频），在仓库 Secrets 配置 `THS_USERNAME` / `THS_PASSWORD`；不配置则自动使用 `thsdk` 临时账号。
  - 工作流只安装 `thsdk requests`，首次运行约 1 分钟可完成批量模块，画像按 7 天 TTL 分摊到多天。

## 准确性与边界

- 公司池来自同花顺全部活跃 A 股行情表；停牌公司可能没有最新价，但名称/行业仍保留。
- 公司基本资料来自东方财富 F10 全市场批量接口，5587 家全覆盖；同花顺短线亮点覆盖 5148 家（439 家未收录，界面用 F10 概况自动补齐并在来源处标注）。
- 研报来自东方财富研报列表（近 180 天，每只最新 3 篇），不含全文摘要；研报标题、评级、日期以原文为准。
- 分红送配来自东方财富公告整理，实施进度与除权除息日以原公告为准。
- 公司概况/概念来自同花顺免费只读接口，可能存在延迟；免费临时账号限频时保留旧数据并标记状态，不伪造数据。
- 仅用于研究参考，不构成投资建议；交易所 Level-2 全量逐笔委托/排队队列不在本免费通道范围内。