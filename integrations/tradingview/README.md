# TradingView 信号接入与策略学习说明

更新日期：2026-12-21

## 1. 当前接入边界

AlphaScope 只把 TradingView 警报接收到本机信号账本，用于：

1. 记录每次警报的标的、方向、价格、周期、策略名和触发时间；
2. 对同一根 K 线的重复警报幂等去重；
3. 导出 CSV，后续与 A 股下一交易日开盘价、T+5/T+20 收益和交易成本对照；
4. 为后续参数优化、样本外验证和模拟盘复盘积累真实触发记录。

当前**不连接券商、不发送真实委托、不自动实盘下单**。信号也不会直接改写现有模拟盘持仓，避免 TradingView 重复警报或错误字段污染交易台账。

## 2. 启动本机接口

在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn stock_research.api.app:app --host 127.0.0.1 --port 8000
```

本机浏览器打开：

```text
http://127.0.0.1:8000/api/v1/integrations/tradingview/setup
```

返回中的 `example_local_url` 就是 TradingView Webhook 地址，令牌保存在：

```text
.cache\tradingview\webhook_token.txt
```

也可以通过环境变量固定令牌：

```powershell
$env:TRADINGVIEW_WEBHOOK_TOKEN="自己的长随机令牌"
```

## 3. 公网接收 TradingView 警报

TradingView 云端不能直接访问 `127.0.0.1`。需要公网入口时，不要直接暴露包含本机服务控制、模拟盘和研究数据接口的主 API，而应启动最小 Webhook 进程：

```powershell
.\.venv\Scripts\python.exe -m stock_research.integrations.webhook_server --host 127.0.0.1 --port 8010
```

该进程只挂载 TradingView 路由；公网模式下即使隧道回源地址是 `127.0.0.1`，查询、导出和评估接口也必须携带令牌，配置查询接口会关闭。

### 临时 HTTPS 隧道（适合测试）

安装 Cloudflare Tunnel 后执行：

```powershell
cloudflared tunnel --url http://127.0.0.1:8010
```

它会输出类似：

```text
https://random-words.trycloudflare.com
```

TradingView Webhook 地址填：

```text
https://random-words.trycloudflare.com/api/v1/integrations/tradingview/webhook?token=本机令牌
```

临时隧道域名每次重启可能变化，适合验证；长期使用应配置固定域名的命名隧道，或部署到带 HTTPS 反向代理的小服务器。

### 云服务器部署

也可以把 `webhook_server` 部署到公网服务器，用 Caddy/Nginx 提供 HTTPS，信号写入服务器后再同步回本机。当前版本默认写本机 JSONL，因此云服务器方案还需要增加对象存储、数据库或定时同步，不能只复制进程而忽略信号回收。

## 4. TradingView 警报配置

1. 勾选 **Webhook URL**；
2. 填入上面的完整 HTTPS 地址；
3. 消息体使用 `strategy-alert.json`、`indicator-buy-alert.json` 或 `indicator-sell-alert.json`；
4. 策略单建议选择 K 线收盘触发，避免盘中未完成信号反复触发；
5. 先用一只股票、一次可识别的测试警报验证，再批量启用。

TradingView 不规定 Webhook 的业务字段。AlphaScope 兼容以下常见字段：

- 标的：`symbol`、`ticker`、`tickerid`、`code`；
- 方向：`action`、`side`、`order_action`、`signal`；
- 价格：`price`、`last_price`、`close`、`fill_price`；
- 数量：`quantity`、`qty`、`contracts`、`shares`；
- 策略：`strategy`、`strategy_name`、`timeframe`、`interval`。

## 5. 查询与导出

本机查询最近信号：

```text
http://127.0.0.1:8000/api/v1/integrations/tradingview/signals?limit=100
```

只看买入：

```text
http://127.0.0.1:8000/api/v1/integrations/tradingview/signals?action=buy
```

导出 CSV：

```text
http://127.0.0.1:8000/api/v1/integrations/tradingview/export.csv?limit=1000
```

刷新并查看信号前向评估：

```text
http://127.0.0.1:8000/api/v1/integrations/tradingview/evaluation?refresh=true&limit=1000
```

评估采用保守口径：信号后第一根日 K 开盘成交，买入信号计算 T+5/T+20 收盘收益并扣除成本；卖出/清仓只评估规避回撤效果，不按做空收益解释。每组少于 30 条完成样本时标记为“样本不足”。

信号原始 JSONL 保存在：

```text
.cache\tradingview\signals.jsonl
```

该目录属于运行时缓存，不提交 Git。

## 6. 后续“学习与优化”的正确口径

TradingView 策略测试器里的高收益参数不能直接视为有效策略，尤其要避免：

- 用同一批数据反复调参后只展示最优结果；
- 忽略手续费、印花税、过户费、滑点、涨跌停、停牌和无法成交；
- 用收盘价信号假设能按同一收盘价成交；
- 样本太少就按策略名、周期、个股或市场状态过度分组。

建议按以下顺序迭代：

1. **先积累信号**：每个策略版本至少保留触发时间、K 线时间、方向、价格和参数版本。
2. **统一成交假设**：收盘后产生的信号按 A 股下一交易日开盘价评估；一字涨停、停牌和流动性不足标记为不可成交。
3. **计算信号结果**：买入信号评估 T+1 开盘至 T+5/T+20 收盘；卖出/清仓信号评估后续回撤规避效果。
4. **分组归因**：按策略、周期、市场趋势、ATR 波动、是否触及 MA120 过滤等维度统计，但每组样本不足时只展示“观察中”。
5. **样本外验证**：参数选择只使用训练区间，冻结参数后在后续区间或滚动 walk-forward 区间验证。
6. **再接入模拟盘**：只有样本外结果、成交率和成本后仍稳定，才接入现有模拟盘；仍然不接真实券商。

现有可复用模块包括：

- `stock_research/strategies/portfolio_lab.py`：组合回测；
- `stock_research/strategies/optimizer.py`：因子与策略统计；
- `stock_research/strategies/validation.py`：验证；
- `stock_research/strategies/forward_ledger.py`：前向信号账本；
- `stock_research/strategies/realtime_paper.py`：盘中模拟成交与盯市。

## 7. 验证命令

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_tradingview_integration
```

本机模拟一条警报：

```powershell
$token = (Get-Content .cache\tradingview\webhook_token.txt -Raw).Trim()
$body = '{"ticker":"SSE:600519","action":"buy","price":1500,"bar_time":"test"}'
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/integrations/tradingview/webhook?token=$token" -ContentType 'application/json' -Body $body
```
