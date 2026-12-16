# AlphaScope 通用股票调研助手

一套**开箱即用、免费免密钥、跨市场（A股 / 港股 / 美股）、结果高度可读化**的通用股票调研系统，内置 **GitHub Pages 静态投研门户**、**FastAPI 本地动态工作台** 与 **Streamlit 云端动态网页版**。

🌐 **在线研报门户（GitHub Pages 免费访问，可直接发给朋友）**：  
`https://wy2131956517.github.io/alphascope-stock-research/`

---

## 零、环境准备（项目内 `.venv`，一次性）

本仓库自带 `requirements.txt`，建议在项目内建独立环境，避免污染系统 Python：

```powershell
# 1. 建环境（推荐 Python 3.12；本机 uv 已自带 3.12.13）
python -m venv .venv

# 2. 装依赖（国内建议用镜像）
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 之后所有命令都用这个解释器
.\.venv\Scripts\python.exe build_site.py
.\.venv\Scripts\python.exe run_batch_audit.py --ths-json "E:\同花顺\*\SelfStockInfo.json" --limit 30
```

四个 `.bat` 一键脚本已自动优先使用 `.venv\Scripts\python.exe`，找不到时才回退系统 `python`，双击即可直接跑。

### 提交前隐私扫描

`privacy_scan.py` 会拦截个人路径（同花顺账户目录、`C:\Users\<名字>`、`/home/<名字>`）与凭据（GitHub / `sk-` / AWS 令牌、私钥、应用密钥），命中即阻止提交，输出里敏感值一律打码。

```powershell
.\.venv\Scripts\python.exe privacy_scan.py             # 扫描全部已跟踪文件
.\.venv\Scripts\python.exe privacy_scan.py --staged    # 只扫暂存区
.\.venv\Scripts\python.exe privacy_scan.py --install-hook   # 装成 pre-commit 钩子，从此每次 commit 自动拦
```

通配探测写法（如 `E:\同花顺\*\SelfStockInfo.json`）视为合法，不会被误拦。

### 评分有效性回测（点时间重建）

把评分体系放回真实历史检验：站在过去每个锚点当日，只用当时已经公开的数据重算五维分数，再看之后 10 / 20 个交易日的真实涨跌，输出秩相关 IC 与五分层收益差。

```powershell
# 先用单票验证机制
.\.venv\Scripts\python.exe backtest_scores.py --stocks 600938 --start 2026-09-25 --step 5

# 全量自选股（默认读门户 manifest）
.\.venv\Scripts\python.exe backtest_scores.py --start 2026-09-25 --step 5 --workers 4
```

- **前视闸门**：财报按公告日 `NOTICE_DATE` 过滤，缺公告日按报告期 +90 天保守滞后；K 线、资金流、研报、公告、基准全部截断到锚点当日。
- **剔除不可回溯字段**：两融、质押、解禁、人气、机构目标价、股息率等当日快照一律置空并记入 audit，权重重新归一。
- **币种口径**：港/美股无历史估值序列时 PE 留空，不用异币种净利润反算；报告分列「A股口径（主）」与「全市场口径」。
- **产出**：`backtest/report.html`（IC 与分层表）、`backtest/summary.json`（可提交）、`backtest/scores_raw_*.json`（逐票明细，已 gitignore）。

逐维度拆解（五维里哪一维真的有预测力）：

```powershell
.\.venv\Scripts\python.exe backtest_pillars.py            # 默认 A 股口径，读最新明细
.\.venv\Scripts\python.exe backtest_pillars.py --horizons 10,20,60
```

判读标准：以「IC 均值 / 标准误」为 t 值，|t| < 2 说明该维度与噪声无法区分。

---

## 一、三种网页使用方式（0 元免买域名）

1. **直接分享静态投研门户（已部署 GitHub Pages）**：打开上方链接即可在手机或电脑查看全部已调研股票的交互式 K 线、估值足球场、五维雷达图与 A+H 溢价对比；在仓库 **Actions → Run Stock Research & Update Portal** 输入任意新股票名即可远程更新网页。
2. **本地动态工作台（实时输入任意股票分析）**：
   ```powershell
   python web_app.py
   # 浏览器访问 http://localhost:8000
   ```
3. **云端免费动态版（让朋友也能在线输入任意股票实时调研）**：登录 [Streamlit Community Cloud](https://share.streamlit.io) 绑定本仓库，入口文件填 `streamlit_app.py` 即可 0 元部署。

---

## 二、借鉴的 GitHub 成熟投研方法论（8 大开源精华融合）

本系统并非简单指标堆砌，而是将 GitHub 上 8 个代表性开源投研框架的核心精华融合为统一、确定性、可审计的分析管线：

| 借鉴开源项目 | 引入的核心思想与落地模块 |
| :--- | :--- |
| **`AI4Finance-Foundation/FinRobot`** | **“代码做确定性计算，模型做逻辑推演”**：所有财务比率、杜邦分解、Piotroski F-Score、DCF 折现与技术指标均由纯 Python 精确计算，杜绝数字幻觉。 |
| **`virattt/ai-hedge-fund`** | **投资大师委员会多流派投票**：内置巴菲特、格雷厄姆、彼得·林奇、威廉·欧奈尔、皮奥特罗基五大流派并行打分与投票。 |
| **`TauricResearch/TradingAgents`** | **多角色协同 + 多空对抗辩论 + 风控官**：强制输出**看多论据 vs 看空证伪红线**，并量化波动率、回撤、VaR 与仓位上限。 |
| **`ZhuLinsen/daily_stock_analysis`** | **一键决策仪表盘与交易纪律检查清单**：红绿灯 Checklist（`✓ / ⚠️ / ❌`）、均线多头、`BIAS20` 乖离率防追高红线与明确买点/止损/目标价。 |
| **`ArvinLovegood/go-stock` + `myhhub/stock` (InStock)** | **筹码分布 CYQ（获利盘/平均成本/筹码峰 POC）+ 神奇九转 (TD9) + 经典 K 线形态与放量突破/缩量回踩识别 + 本地自选股多格式导入**。 |
| **`ranaroussi/quantstats`** | **机构级业绩风险体检**：自动拉取对应市场大盘基准（沪深300 / 恒生指数 / 标普500）计算 **1Y 超额 Alpha、相关系数、Sortino、Calmar、日胜率、累计净值对比曲线与月度收益率热力图**。 |
| **`JerBouma/FinanceToolkit`** | **双重财务鉴证排雷**：引入 **Altman Z''-Score 信用安全区** 与 **Sloan / Beneish TATA 应计盈余质量**，配合 Piotroski F-Score 立体排雷。 |
| **`virattt/dexter`** | **数据自校验循环（Self-Validation Audit）**：每份报告自动审查行情长度、财报期数、估值交叉验算与基准对齐状态，给出透明数据完整度评分。 |
| **`microsoft/qlib`** | **横截面因子视角**：单个数值没有意义，池内分位才有意义。筛选器每个数值列都给出分位条（PE 分位已反向，越高越便宜），并要求「先对齐时间轴再统计」。 |
| **`OpenBB`** | **Screener 交互范式**：先给一组预设（深度价值/高股息/强势突破/低位企稳/放量异动/风险警示），再允许逐项微调，不让用户从空白表单开始。落地为 `docs/screener.html`。 |
| **`QUANTAXIS` + `zvt`** | **组合视角与分步装配**：把自选池当成一个组合来评估，输出等权/评分加权/逆波动加权三种方案的净值、波动、夏普、最大回撤，以及板块 HHI 与高相关标的对。取数、权重、评估分步执行，单步失败不炸整条链路。落地为 `docs/portfolio.html`。 |
| **`qlib` + `Ashare` + `go-stock` + `zvt` + `ai-hedge-fund` 的选股规则** | **策略实验室**：15 条成体系的选股策略落成代码——6 条只用价量的策略做无前视回测（动量/反转/低波动/通道突破/均线偏离/三因子等权合成），9 条财务与事件类策略只出当前命中清单（质量价值、格雷厄姆、高股息、F 分数、超跌、量价、小市值、龙虎榜、板块轮动）。能回测的与不能回测的分开摆，并写明为什么不能。每条策略同时对照「同池等权」与「沪深300」两个基准。落地为 `docs/strategies.html`。 |
| **`quantstats` 的基准对照思路** | **指数基准 + Brinson 归因**：补上一直空着的 `benchmark_records`，一次对齐沪深300/中证500/创业板指，算超额、beta、年化 alpha、跟踪误差、信息比率；再把「相对池内等权」的主动收益拆成板块配置、板块内选股、交互项。实测逆波动加权 +6.41% 里 6.29 来自板块配置、选股 -0.16——它的真实身份是一次粗糙的板块择时，不是选股能力。 |
| **多周期视角拆分（短线 / 波段 / 长线各说各的话）** | **三视角多周期评分**：同一只票对短线客和长线客结论可以相反，所以把单一五维综合分拆成三套**互相独立**的评分——**短期博弈**（3–15 日：动量趋势 25% / 过热安全垫 25% / 量能资金 20% / 位置赔率 30%）、**中期波段**（1–6 月：趋势结构 30% / 业绩成长 25% / 估值性价比 25% / 风险排雷 20%）、**长期价值**（1–3 年：生意质量 35% / 估值与安全边际 30% / 财务健康 20% / 成长与回报 15%）。每套有独立的分档标签、按该股真实字段拼出的「看法」与带具体价位的纪律位（止损 / 回踩买区 / 减仓位），另出「三视角分歧榜」（长期高−短期低 = 好公司别追；短期高−长期低 = 纯短线博弈）。落地 `stock_research/analysis/horizons.py` + `docs/horizons.html`，首页股票列表评分列下方同步显示 `短 / 中 / 长` 三个数；每只个股研报页顶部注入三视角卡片；筛选器新增 `短线 / 中线 / 长线` 三列与「长线高−短线低」「三视角共振」预设；`horizons.html` 末尾是全池三视角总表（搜索 / 市场筛选 / 档位筛选 / 排序）。 |
| **历史留痕与事后对账（别无他法判断「有没有用」）** | **每日快照 + 复盘页**：每次重建站点把每只标的的综合分与三视角分写进 `docs/history/YYYY-MM-DD.json`（同日覆盖为最新一次），已从历史研报回填 12-14 / 12-15 两天。`docs/history.html` 给出：快照时间线、按当天档位（A/B/C/D）分组到最新价的事后收益对账与「A−D 组收益差」、以及最新 vs 上一日的评分变迁榜。样本会随天数累积变多，起步阶段只宜观察不宜下结论。 |
| **数据时效统一（不再拿构建时间冒充数据时间）** | **全池一键刷新 `refresh_all.py`**：读 `docs/manifest.json` 全池 → 并发重跑 120 只研报（行情 / K 线 / 技术面 / 估值 / 三视角）→ 重建 docs/（含当日历史快照）→ 可选推送，6 进程全量约 1.5 分钟。首页「📅 基准日线」改用研报快照里最晚一份 `generated_at`，不再是构建时刻。同时修了港股 K 线降级链（腾讯多镜像 + 重试，东财阈值 30→5 日）：12-15 快照 23/24 只港股日线为 0 根导致短期分整批 NA 的问题已解，本次 24/24 全部取到技术面。A 股股息率用东财分红送配表（2025 年报 + 2026 中报）重建写回，覆盖 19 → 87/120。 |

| **数据缺口补齐（估值分位 / 商誉 / 减持 / 主力资金）** | ① **港美股三年 PE/PB 分位**：新建 `providers/valuation_bridge.py`，用 akshare 的百度股市通 `stock_hk_valuation_baidu` / `stock_us_valuation_baidu`（近三年日度 PE-TTM、PB 序列）算分位，A 股 Baostock 失败时也用 `stock_zh_valuation_baidu` 兜底；根因修复是新建 `stock_research/ssl_fix.py`——certifi 证书路径含中文导致 Windows 下 curl/yfinance 报 `SSLError(77)`，启动时把证书复制到纯 ASCII 路径并设 `CURL_CA_BUNDLE`/`SSL_CERT_FILE`/`REQUESTS_CA_BUNDLE`，yfinance 与百度估值全部恢复。② **长期价值「生意质量」加强**：ROE 年度稳定性（取 `financial_periods` 年报口径 ≥3 年样本的离散度：≤2.5 加 6 分 / >10 减 6 分）、商誉占归母净资产（新建 `providers/goodwill_bridge.py`，东财合并资产负债表 GOODWILL ÷ 归母净资产，≥30% 减 8、15–30% 减 3，A 股 81/81 覆盖，缓存 7 天）、近半年高管增减持（`insider_180d_net_pct`：净减持 ≤−1% 减 5、净增持 ≥1% 加 3），对应打上 `ROE稳 / ROE波动大 / 商誉偏高 / 近半年净减持` 等标签并写进「看法」。③ 主力资金接口（push2his）改了 https→http 双镜像重试，港美股本机仍无接口，维持缺省不臆造。 |

> 本轮调研的完整记录（含星标、可借鉴点、逐项是否落地、以及**看过但决定不采纳的原因**）见仓库根目录 `调研-GitHub开源股票项目.md`。

---

## 二、已配置的数据接口（默认全免费、零密钥、自动容错降级）

| 数据源 | 覆盖市场与数据能力 | 角色 | 是否需要 Key |
| :--- | :--- | :--- | :---: |
| **东方财富 (Eastmoney)** | A/HK/US 实时行情、前复权 K 线、A股 F10 多期财报、主力资金流向、官方公告、近半年券商研报与盈利预测 | A股核心主源 / 港美股实时补充 | 免密钥 |
| **腾讯财经 (Tencent)** | 跨市场中文名/拼音/代码智能检索（Smartbox）+ 高速备用行情与前复权 K 线 | 代码解析 + 高可用备用源 | 免密钥 |
| **Yahoo Finance (`yfinance`)** | 美股/港股深度年报、自由现金流 (FCF)、估值乘数、国际机构一致目标价与新闻 | 港股/美股主源 + A股国际视角补充 | 免密钥 |
| **Baostock 证券宝** | A股近 3 年日度 PE-TTM / PB-MRQ 序列，用于精准计算历史估值分位点 | A股历史估值分位主源 | 免密钥 |
| **百度股市通（via akshare `valuation_bridge.py`）** | 港股 / 美股近三年日度 PE-TTM、PB 序列（A 股作 Baostock 失败时的兜底），算三年分位写入 `valuation_history`；实测 00700 三年 1096 个交易日、NVDA 751 个交易日 | 港美股历史估值分位专源（补上原先只有 A 股有分位的缺口） | 免密钥 |
| **东方财富合并资产负债表（via akshare `goodwill_bridge.py`）** | A 股最新一期商誉 GOODWILL ÷ 归母净资产 → `goodwill_ratio_pct`，长期价值「生意质量」用来识别高商誉风险，6 并发 + 7 天缓存 | A 股商誉占比专源 | 免密钥 |
| **akshare（开源库，已装入 `.venv`）** | 沪深两融合计余额与平均维持担保比例、当日涨停池（连板高度/炸板率/行业分布）、龙虎榜区间明细（15 天全市场）、南向资金、分红送配（用于重建股息率）、商誉占比（东财资产负债表）、沪深300 等指数日线（基准）。封装在 `stock_research/providers/akshare_bridge.py`、`dividend_bridge.py`、`index_bridge.py`、`goodwill_bridge.py`，6 小时缓存，单接口失败只丢该块 | 市场情绪层 + 策略层数据 + 指数基准 | 免密钥 |
| **扩展接口 (`.env` 可选)** | Finnhub 美股新闻情绪、Tushare Pro、以及任意 OpenAI 兼容 LLM（DeepSeek/OpenAI/Gemini/Qwen/Ollama）追加投委会点评 | 按需插拔扩展 | 可选 |

---

## 三、快速上手

### 1. 检查接口连通性
```powershell
python research.py --check
```

### 2. 单股深度调研（自动识别并联合分析同公司 A+H / 港+美 多地上市！）
```powershell
python research.py 中国海油          # 自动发现 600938(A股) + 00883(港股) 并输出 A/H 溢价与股息对比
python research.py 阿里巴巴          # 自动发现 BABA(美股) + 09988(港股) 联合分析
python research.py 贵州茅台          # 纯单市场标的直接输出单股深度研报
python research.py 600938 --single-only  # 若仅想看单一市场可加 --single-only
```

### 3. 多股横向对比调研（自动生成排名表 + 质量×估值四象限图）
```powershell
python research.py 600519 00700 AAPL
python research.py --watchlist core
python research.py --watchlist china_leaders --open
```

### 4. 其他常用参数
- `--no-cache`：跳过 30 分钟本地缓存，强制拉取最新实时数据
- `--offline-html`：将 Plotly.js 内联进 HTML，离线无网也能交互看图
- `--ai`：调用 `.env` 中配置的大模型追加买方投委会点评
- `--search 宁德`：检索跨市场标的代码

---

## 四、高可读性输出产物

每次调研会自动在 `reports/` 目录下生成 3 份互补报告，同时在终端打印 Rich 彩色看板：
1. **交互式 HTML 研报** (`reports/<代码>_<市场>_<日期>.html`)：机构级浅色阅读排版，含圆形评分仪、操作计划条、6 项交易纪律红绿灯卡片、多空对抗辩论、5 大师评审卡片，以及 **Plotly 交互 K 线图（含止损/目标参考线）+ 五维雷达图 + 估值足球场 + 财务业绩图 + 3年 PE/PB 分位走势图**。
2. **结构化 Markdown 研报** (`reports/<代码>_<市场>_<日期>.md`)：可直接复制至 Obsidian、Notion、飞书、GitHub 阅读存档。
3. **可审计 JSON 数据快照** (`reports/<代码>_<市场>_<日期>.json`)：保留完整计算指标与原始证据，便于二次分析或回测。

---

## 五、自定义配置

修改根目录 [`config.yaml`](config.yaml) 即可按个人风格调整：
- 五维评分权重（例如偏价值投资可调高 `fundamental` 与 `valuation`，偏右侧交易可调高 `technical`）
- 大师委员会投票权重
- DCF 折现率 WACC、永续增速、安全边际阈值
- 单股仓位上限、乖离率追高警示线、ATR 止损倍数
- 自定义 `watchlists` 自选股池
