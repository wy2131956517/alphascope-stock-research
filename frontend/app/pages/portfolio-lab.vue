<template>
  <main class="tool-wrap pl-wrap">
    <section class="tool-hero">
      <h1>组合约束回测 · 自动选策略</h1>
      <p class="tool-lead">
        输入任意股票池、总资金、仓位配比（等权 / 手动指定 / 自动调优）与回测区间，自动对比买入持有、分批、动态做T、均线偏离与指定价格区间，输出最优参数、真实 K 线买卖点、风控体检与交易明细。
        <span class="muted">覆盖 {{ payload?.universeCount || 0 }} 只 · 日线 {{ payload?.dataStart || '2015' }} 至 {{ payload?.dataEnd || '—' }} · 前复权含分红再投</span>
      </p>
    </section>

    <div v-if="metaLoading && !payload" class="tool-empty">正在加载组合回测索引…</div>
    <div v-else-if="metaError && !payload" class="tool-error">
      组合回测数据暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="refreshMeta">重试</button>
    </div>

    <template v-else-if="payload">
      <section class="tool-card pl-config">
        <div class="pl-card-head">
          <h3>参数设置</h3>
          <button class="tool-btn sm" type="button" :disabled="running" @click="resetAndRun">恢复示例：3000 万四标的</button>
        </div>
        <div class="pl-form-grid">
          <label class="pl-field">总资金（万元）
            <input v-model.number="form.capitalWan" class="tool-input" type="number" min="1" step="100" />
          </label>
          <label class="pl-field">单只上限（%）
            <input v-model.number="form.capPct" class="tool-input" type="number" min="1" max="100" step="1" />
          </label>
          <label class="pl-field">仓位分配
            <select v-model="form.weightMode" class="tool-select">
              <option value="equal">等权分配（受单只上限约束）</option>
              <option value="auto">自动调优最佳各股仓位</option>
              <option value="custom">手动指定各股仓位（%）</option>
            </select>
          </label>
          <label class="pl-field">优化目标
            <select v-model="form.objective" class="tool-select">
              <option value="cagr">年化收益最高</option>
              <option value="sharpe">夏普比率最高</option>
              <option value="calmar">卡玛比率最高</option>
              <option value="mdd">最大回撤最小</option>
            </select>
          </label>
          <label class="pl-field">策略模式
            <select v-model="form.mode" class="tool-select">
              <option value="auto">自动寻优（64 组趋势/做T/偏离/除权）</option>
              <option value="price_zone_auto">指定价格区间 · 自动寻优上下限</option>
              <option value="price_zone">指定价格区间 · 手动设定买/卖价</option>
              <option value="buyhold">买入持有（等权上限仓位）</option>
              <option value="dca">4 个月分批买入持有</option>
              <option value="grid_t">核心 + 卫星做T（动态ATR）</option>
              <option value="ma_bias">均线偏离波段（MA偏离高抛低吸）</option>
              <option value="dividend_hold">除权除息日尾盘买入 · 买入后不卖（长期持有）</option>
              <option value="dividend">除权除息日尾盘买入 · 持有 N 日卖出（填权波段）</option>
            </select>
          </label>
          <label class="pl-field">回测开始日期
            <input v-model="form.startDate" class="tool-input" type="date" :min="payload.dataStart" :max="form.endDate || payload.dataEnd" />
          </label>
          <label class="pl-field">回测结束日期
            <input v-model="form.endDate" class="tool-input" type="date" :min="form.startDate || payload.dataStart" :max="payload.dataEnd" />
          </label>
          <label class="pl-field">闲置现金年化（%）
            <input v-model.number="form.cashYieldPct" class="tool-input" type="number" min="0" max="10" step="0.1" />
          </label>
        </div>

        <div class="pl-date-presets">
          <span class="tool-sub">回测区间快捷选择：</span>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('all')">全部历史（2015起）</button>
          <button v-if="latestListingStart" class="tool-btn sm" type="button" @click="applyDatePreset('common')">共同上市期</button>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('10y')">近 10 年</button>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('5y')">近 5 年</button>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('3y')">近 3 年</button>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('2y')">近 2 年</button>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('1y')">近 1 年</button>
          <button class="tool-btn sm" type="button" @click="applyDatePreset('ytd')">今年以来</button>
        </div>

        <p class="pl-hint">
          单只额度上限 <b>{{ fmtMoney(capAmount) }}</b> · 当前股票池 {{ symbols.length }} 只 ·
          <template v-if="form.weightMode === 'custom'">
            自定义股票总仓 <b>{{ fmtNum(customWeightSum, 1) }}%</b>（留存现金 <b>{{ fmtNum(Math.max(0, 100 - customWeightSum), 1) }}%</b>）
          </template>
          <template v-else-if="form.weightMode === 'auto'">
            将在「单只 ≤ <b>{{ fmtNum(form.capPct, 0) }}%</b>、总仓 ≤ 100%」内自动寻优各股配比
          </template>
          <template v-else>
            每只等权目标 <b>{{ fmtNum(eachWeightPct, 2) }}%</b>、合计投入上限 <b>{{ fmtNum(plannedWeightPct, 2) }}%</b>
          </template>
          · 闲置现金按 <b>{{ fmtNum(form.cashYieldPct, 1) }}%</b> 年化计息。
          <span v-if="latestListingHint">{{ latestListingHint }}</span>
        </p>

        <div v-if="form.weightMode === 'custom'" class="pl-zone-box">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px">
            <span class="tool-sub">
              <b>手动指定各股仓位：</b>合计 <b :style="{ color: customWeightSum > 100 ? '#dc2626' : 'inherit' }">{{ fmtNum(customWeightSum, 1) }}%</b>
              （约 {{ fmtMoney(totalCapitalYuan * customWeightSum / 100) }}），剩余现金 <b>{{ fmtNum(Math.max(0, 100 - customWeightSum), 1) }}%</b>
              <span v-if="customWeightSum > 100" style="color:#dc2626;font-weight:700"> · 已超过 100%，请调低！</span>
            </span>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button class="tool-btn sm" type="button" @click="fillEqualCustomWeights(false)">按单只上限等权</button>
              <button class="tool-btn sm" type="button" @click="fillEqualCustomWeights(true)">100% 满仓均分</button>
              <button class="tool-btn sm" type="button" :disabled="running" @click="switchToAutoWeightAndRun">⚡ 自动调优最佳仓位</button>
            </div>
          </div>
          <div class="pl-zone-grid">
            <div v-for="sym in symbols" :key="sym" class="pl-zone-row" style="grid-template-columns: 1fr 95px 86px">
              <span class="pl-zone-name"><b>{{ universeMap.get(sym)?.name || sym }}</b> <small class="num">{{ sym }}</small></span>
              <label>仓位占比 (%) <input v-model.number="customWeights[sym]" class="tool-input" type="number" min="0" max="100" step="1" /></label>
              <div style="text-align:right"><span class="tool-sub">分配资金</span><div class="num" style="font-weight:700">{{ fmtMoney(totalCapitalYuan * (Number(customWeights[sym]) || 0) / 100) }}</div></div>
            </div>
          </div>
        </div>

        <div v-if="form.weightMode === 'auto'" class="pl-zone-box">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px">
            <span class="tool-sub">
              <b>自动仓位寻优说明：</b>在「单只 ≤ {{ fmtNum(form.capPct, 0) }}%、总仓 ≤ 100%」内自动对比等权、逆波动风险平价、低回撤防守、夏普/卡玛倾斜及 5% 步长坐标精调（样本外严格用前 65% 历史定仓位）。
            </span>
            <button v-if="symbols.length > 1 && form.capPct <= Math.ceil(100 / symbols.length)" class="tool-btn sm" type="button" @click="form.capPct = 50">
              放宽单只上限至 50%（允许向优势股倾斜）
            </button>
          </div>
          <div v-if="activeAppliedWeightsList.length" style="margin-top:8px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:8px;flex-wrap:wrap">
              <b style="font-size:12px">当前胜出仓位配比（股票合计 {{ fmtNum(activeAppliedStockSum, 1) }}% · 现金垫 {{ fmtNum(Math.max(0, 100 - activeAppliedStockSum), 1) }}%）：</b>
              <button class="tool-btn sm" type="button" @click="copyOptimalWeightsToManual">填入手动仓位继续微调</button>
            </div>
            <div class="pl-zone-grid">
              <div v-for="row in activeAppliedWeightsList" :key="row.symbol" class="pl-zone-row" style="grid-template-columns: 1fr 72px 88px">
                <span class="pl-zone-name"><b>{{ row.name }}</b> <small class="num">{{ row.symbol }}</small></span>
                <div><span class="tool-sub">最优仓位</span><div class="num" style="font-weight:700;color:var(--brand)">{{ fmtNum(row.weightPct, 1) }}%</div></div>
                <div style="text-align:right"><span class="tool-sub">对应额度</span><div class="num" style="font-weight:700">{{ fmtMoney(row.amount) }}</div></div>
              </div>
            </div>
          </div>
        </div>

        <div v-if="form.mode === 'grid_t'" class="pl-form-grid pl-custom-grid">
          <label class="pl-field">趋势过滤
            <select v-model.number="form.trendMa" class="tool-select">
              <option :value="0">不做均线过滤</option>
              <option :value="60">收盘站上 MA60 才建仓/做T</option>
              <option :value="120">收盘站上 MA120 才建仓/做T</option>
              <option :value="200">收盘站上 MA200 才建仓/做T</option>
            </select>
          </label>
          <label class="pl-field">核心仓位（%）
            <select v-model.number="form.corePct" class="tool-select">
              <option :value="50">50%（半仓做T）</option>
              <option :value="70">70%</option>
              <option :value="85">85%</option>
            </select>
          </label>
          <label class="pl-field">ATR 步长系数
            <select v-model.number="form.gridK" class="tool-select">
              <option :value="0.5">0.5</option>
              <option :value="0.7">0.7</option>
              <option :value="0.8">0.8</option>
              <option :value="0.9">0.9</option>
              <option :value="1.2">1.2</option>
            </select>
          </label>
          <label class="pl-field">最小价差（%）
            <input v-model.number="form.minGapPct" class="tool-input" type="number" min="0" max="5" step="0.1" />
          </label>
        </div>

        <div v-if="form.mode === 'ma_bias'" class="pl-form-grid pl-custom-grid">
          <label class="pl-field">基准均线
            <select v-model.number="form.trendMa" class="tool-select">
              <option :value="0">默认 MA60</option>
              <option :value="20">MA20（20日生命线）</option>
              <option :value="60">MA60（60日决策线）</option>
              <option :value="120">MA120（半年线）</option>
            </select>
          </label>
          <label class="pl-field">偏离触发幅度（±%）
            <input v-model.number="form.biasPct" class="tool-input" type="number" min="1" max="20" step="0.5" />
          </label>
          <label class="pl-field">核心底仓（%）
            <select v-model.number="form.corePct" class="tool-select">
              <option :value="0">0%（全仓做波段）</option>
              <option :value="50">50%（半仓做波段）</option>
              <option :value="70">70%</option>
              <option :value="85">85%</option>
            </select>
          </label>
        </div>

        <div v-if="form.mode === 'dividend_hold'" class="pl-zone-box">
          <div class="tool-sub" style="line-height:1.7">
            <b>除权除息日尾盘买入 · 买入后不卖（长期持有）：</b>每只标的在回测区间内第一次进入「除权除息日」时，在当日尾盘竞价附近按该股目标仓位买入一次，此后一直持有到回测结束，<b>不设卖出日、不因后续除权日加仓</b>。
            回测用当日收盘价 ±0.05% 滑点近似 14:57–15:00 尾盘竞价成交价，无法还原真实竞价盘口。注意：<b>除权日买入不享有本次分红</b>（股权登记日收盘持有才享有）；历史价为前复权，持有期间后续现金分红按自动再投资处理。
          </div>
        </div>

        <div v-if="form.mode === 'dividend'" class="pl-zone-box">
          <div class="tool-sub" style="line-height:1.7">
            <b>除权除息日尾盘买入 · 持有 N 日卖出（填权波段）：</b>每当持股进入「除权除息日」，在当日尾盘竞价附近按该股目标仓位买入；持有设定交易日数后，在到期日收盘卖出。
            回测用当日收盘价 ±0.05% 滑点近似 14:57–15:00 尾盘竞价成交价，无法还原真实竞价盘口。注意：<b>除权日买入不享有本次分红</b>（股权登记日收盘持有才享有），该策略赚的是除权后到卖出前的填权/价格波动；前复权价格已把后续现金分红视为再投资。
          </div>
          <div class="pl-form-grid pl-custom-grid">
            <label class="pl-field">持有交易日数（买入当日不算）
              <select v-model.number="form.holdDays" class="tool-select">
                <option :value="5">5 个交易日</option>
                <option :value="10">10 个交易日</option>
                <option :value="20">20 个交易日</option>
                <option :value="40">40 个交易日</option>
                <option :value="60">60 个交易日</option>
              </select>
            </label>
          </div>
        </div>

        <div v-if="form.mode === 'price_zone_auto'" class="pl-zone-box">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px">
            <span class="tool-sub">
              <b>自动寻优上下限说明：</b>对所选回测区间内的历史价格分位（买点 P15~P45 × 卖点 P60~P92 × 核心底仓 0%/50%/70% 及各股独立最优箱体）自动遍历约 50 组上下限，找出「{{ objectiveLabel }}」最优的买/卖价格，并在 K 线绘出目标线。
            </span>
          </div>
          <div v-if="activeOptimalZonesList.length" style="margin-top:8px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:8px;flex-wrap:wrap">
              <b style="font-size:12px">当前寻优胜出上下限（{{ view?.best.label }}）：</b>
              <button class="tool-btn sm" type="button" @click="copyOptimalZonesToManual">填入手动模式继续微调</button>
            </div>
            <div class="pl-zone-grid">
              <div v-for="row in activeOptimalZonesList" :key="row.symbol" class="pl-zone-row">
                <span class="pl-zone-name"><b>{{ row.name }}</b> <small class="num">{{ row.symbol }}</small></span>
                <div><span class="tool-sub">最优买价 ≤</span><div class="num" style="font-weight:700;color:#dc2626">{{ fmtPrice(row.buyPrice) }}</div></div>
                <div><span class="tool-sub">最优卖价 ≥</span><div class="num" style="font-weight:700;color:#16a34a">{{ fmtPrice(row.sellPrice) }}</div></div>
              </div>
            </div>
          </div>
        </div>

        <div v-if="form.mode === 'price_zone'" class="pl-zone-box">
          <div class="pl-form-grid pl-custom-grid" style="margin-bottom:8px">
            <label class="pl-field">核心底仓（%）
              <select v-model.number="form.corePct" class="tool-select">
                <option :value="0">0%（全仓按目标价买卖）</option>
                <option :value="50">50%（半仓做区间T）</option>
                <option :value="70">70%</option>
                <option :value="85">85%</option>
              </select>
            </label>
            <div class="tool-sub" style="grid-column: span 2; align-self: end; padding-bottom: 6px;">
              为每只标的设定「目标买入价」与「目标卖出价」：跌破/触及买价建仓或买回，涨破/触及卖价卖出卫星仓。
            </div>
            <div style="align-self:end;padding-bottom:4px;text-align:right">
              <button class="tool-btn sm" type="button" :disabled="running" @click="switchToAutoZoneAndRun">⚡ 自动寻优最佳上下限</button>
            </div>
          </div>
          <div class="pl-zone-grid">
            <div v-for="sym in symbols" :key="sym" class="pl-zone-row">
              <span class="pl-zone-name"><b>{{ universeMap.get(sym)?.name || sym }}</b> <small class="num">{{ sym }}</small></span>
              <label>目标买价 <input v-model.number="getPriceZone(sym).buyPrice" class="tool-input" type="number" min="0" step="0.01" /></label>
              <label>目标卖价 <input v-model.number="getPriceZone(sym).sellPrice" class="tool-input" type="number" min="0" step="0.01" /></label>
            </div>
          </div>
        </div>

        <div class="pl-pool">
          <div class="pl-pool-head">
            <b>当前股票池（{{ symbols.length }}/12）</b>
            <button class="tool-btn sm" type="button" @click="togglePicker">{{ showPicker ? '收起标的搜索' : '+ 添加标的' }}</button>
          </div>
          <div class="pl-chips">
            <span v-for="sym in symbols" :key="sym" class="pl-chip">
              <b>{{ universeMap.get(sym)?.name || sym }}</b>
              <span class="num">{{ sym }}</span>
              <button type="button" :aria-label="`移除 ${sym}`" @click="removeSymbol(sym)">×</button>
            </span>
            <span v-if="!symbols.length" class="tool-sub">股票池为空，请点击「添加标的」</span>
          </div>

          <div v-if="showPicker" class="pl-picker">
            <div class="tool-ctl" style="margin-bottom:4px">
              <input v-model="symbolQuery" class="tool-input" style="max-width:none;flex:1;min-width:180px" type="search" placeholder="搜索代码 / 名称 / 行业 / 板块" />
              <select v-model="sectorFilter" class="tool-select" style="max-width:150px">
                <option value="">全部板块</option>
                <option v-for="s in sectorOptions" :key="s" :value="s">{{ s }}</option>
              </select>
              <span class="tool-cnt">命中 {{ pickerFiltered.length }} 只</span>
            </div>
            <div class="pl-picker-list">
              <button
                v-for="item in pickerPaged"
                :key="item.symbol"
                type="button"
                class="pl-pick-item"
                :class="{ on: symbols.includes(item.symbol) }"
                :disabled="symbols.includes(item.symbol) || symbols.length >= 12"
                @click="addSymbol(item.symbol)"
              >
                <span class="pl-pick-main"><b>{{ item.name }}</b><small class="num">{{ item.symbol }} · {{ item.sector || '—' }}</small></span>
                <span class="pl-pick-side num">{{ fmtPrice(item.price) }}<small>{{ symbols.includes(item.symbol) ? '已加入' : '加入' }}</small></span>
              </button>
              <div v-if="!pickerFiltered.length" class="tool-empty">没有匹配的标的</div>
            </div>
            <div v-if="pickerFiltered.length > PICKER_PAGE_SIZE" class="tool-pager">
              <button class="tool-btn sm" type="button" :disabled="pickerPage <= 1" @click="pickerPage -= 1">上一页</button>
              <span class="num">第 {{ pickerPage }} / {{ pickerTotalPages }} 页</span>
              <button class="tool-btn sm" type="button" :disabled="pickerPage >= pickerTotalPages" @click="pickerPage += 1">下一页</button>
            </div>
            <p v-if="symbols.length >= 12" class="tool-sub" style="margin:6px 0 0">最多同时回测 12 只标的；请先移除部分标的再添加。</p>
          </div>
        </div>

        <div class="pl-actions">
          <button class="tool-btn primary pl-run-btn" type="button" :disabled="running || !symbols.length" @click="runBacktest()">
            {{ running ? progressText : '运行回测 / 自动寻优' }}
          </button>
          <span v-if="runError" class="pl-error">{{ runError }}</span>
          <span v-else class="tool-sub">仅按需下载所选标的的 gzip 历史分片（约 11KB/只），寻优在浏览器内完成。</span>
        </div>
      </section>

      <div v-if="dirty && view" class="pl-stale">参数已修改，下方仍是上一次回测结果；点击「运行回测 / 自动寻优」刷新。</div>
      <div v-if="!view && running" class="tool-card pl-loading">正在加载默认四标的历史行情并计算 64 组策略，首次计算约 1 秒…</div>

      <template v-if="view">
        <section class="pl-kpis">
          <div class="pl-kpi">
            <div class="k">当前策略 <span class="tool-tag brand">{{ isAutoMode ? '自动寻优' : '单策略测试' }}</span></div>
            <div class="v v-sm">{{ view.best.label }}</div>
            <div class="n">{{ view.dates.start }} → {{ view.dates.end }} · 初始资金 {{ fmtMoney(view.config.totalCapital) }}</div>
          </div>
          <div class="pl-kpi">
            <div class="k">年化收益</div>
            <div class="v num" :class="pctClass(view.best.full.cagrPct)">{{ fmtPctSigned(view.best.full.cagrPct) }}</div>
            <div class="n">总收益 <b class="num" :class="pctClass(view.best.full.totalReturnPct)">{{ fmtPctSigned(view.best.full.totalReturnPct) }}</b> · 期末权益 <b class="num">{{ fmtMoney(view.best.full.finalEquity) }}</b></div>
          </div>
          <div class="pl-kpi">
            <div class="k">最大回撤</div>
            <div class="v num" :class="pctClass(view.best.full.maxDrawdownPct)">{{ fmtPct(view.best.full.maxDrawdownPct) }}</div>
            <div class="n">年化波动 <b class="num">{{ fmtNum(view.best.full.annVolPct, 2) }}%</b> · 卡玛 <b class="num">{{ fmtNum(view.best.full.calmar, 2) }}</b></div>
          </div>
          <div class="pl-kpi">
            <div class="k">风险调整与交易</div>
            <div class="v num">夏普 {{ fmtNum(view.best.full.sharpe, 2) }}</div>
            <div class="n">完成回合 <b class="num">{{ view.best.full.roundTrips }}</b> 轮 · 交易 <b class="num">{{ view.best.full.trades }}</b> 笔 · 已实现盈亏 <b class="num" :class="pctClass(view.best.full.tPnl)">{{ fmtMoneySigned(view.best.full.tPnl) }}</b></div>
          </div>
        </section>

        <section v-if="strategyGuide" class="tool-card pl-guide">
          <div class="pl-card-head">
            <h3>这套策略每次怎么买卖</h3>
            <span class="tool-tag">{{ strategyGuide.title }}</span>
          </div>
          <ol class="pl-guide-list">
            <li v-for="(step, i) in strategyGuide.steps" :key="i">{{ step }}</li>
          </ol>
          <p class="pl-warn" style="margin-top:10px">
            <b>日线近似提示：</b>只能用当天最高价/最低价判断是否触价，无法还原盘中先后顺序、挂单成交、涨跌停、停牌和冲击成本；以下买卖点仅用于复盘规则，不能直接作为实盘下单信号。
          </p>
        </section>

        <p class="pl-warn">
          <template v-if="view.best.outSample">
            分段表现：全样本年化 <b>{{ fmtPct(view.best.full.cagrPct) }}</b> · 样本内 {{ fmtPct(view.best.inSample?.cagrPct ?? 0) }} / 样本外 <b>{{ fmtPct(view.best.outSample.cagrPct) }}</b>（分界 {{ view.dates.split }}）。
          </template>
          历史回测最大回撤 {{ fmtPct(view.best.full.maxDrawdownPct) }}，<b>无法保证持有期间不亏损</b>，也不构成未来收益承诺。
        </p>

        <section v-if="view.risk || view.walkForward" class="pl-review-grid">
          <article v-if="view.risk" class="tool-card pl-review-card">
            <div class="pl-card-head">
              <h3>组合风控体检 <span class="tool-sub">期末持仓与近 120 日相关性</span></h3>
              <span class="tool-tag">{{ view.risk.asOf || '最新' }}</span>
            </div>
            <div class="pl-risk-kpis">
              <div><span>股票仓位</span><b class="num">{{ fmtNum(view.risk.investedPct, 1) }}%</b></div>
              <div><span>现金</span><b class="num">{{ fmtNum(view.risk.cashPct, 1) }}%</b></div>
              <div><span>平均相关性</span><b class="num">{{ view.risk.avgCorrelation === null ? '—' : `${fmtNum(view.risk.avgCorrelation * 100, 1)}%` }}</b></div>
              <div><span>期末回撤</span><b class="num" :class="pctClass(view.risk.currentDrawdownPct)">{{ fmtPct(view.risk.currentDrawdownPct) }}</b></div>
            </div>
            <div v-if="view.risk.topIndustry" class="pl-risk-line">
              最大行业暴露：<b>{{ view.risk.topIndustry.name }}</b>
              <span class="num">{{ fmtNum(view.risk.topIndustry.weightPct, 1) }}%</span>
            </div>
            <div v-if="view.risk.maxCorrelationPair" class="pl-risk-line">
              最高相关配对：<b>{{ riskPairName(view.risk.maxCorrelationPair.a) }} / {{ riskPairName(view.risk.maxCorrelationPair.b) }}</b>
              <span class="num">{{ fmtNum(view.risk.maxCorrelationPair.value * 100, 1) }}%</span>
            </div>
            <div v-if="view.risk.industries.length" class="pl-industry-list">
              <div v-for="item in view.risk.industries" :key="item.name" class="pl-industry-row">
                <span>{{ item.name }}</span>
                <div class="pl-bar"><i :style="{ width: `${Math.min(100, item.weightPct)}%` }" /></div>
                <b class="num">{{ fmtNum(item.weightPct, 1) }}%</b>
              </div>
            </div>
            <ul class="pl-warn-list">
              <li v-for="(warning, i) in view.risk.warnings" :key="i">{{ warning }}</li>
            </ul>
          </article>

          <article v-if="view.walkForward" class="tool-card pl-review-card">
            <div class="pl-card-head">
              <h3>滚动样本外检验 <span class="tool-sub">训练 {{ view.walkForward.trainBars }} 日 / 测试 {{ view.walkForward.testBars }} 日</span></h3>
              <span class="tool-tag" :class="view.walkForward.parameterStable ? 'ok' : 'warn'">
                {{ view.walkForward.parameterStable ? '参数较稳定' : '参数切换较多' }}
              </span>
            </div>
            <div class="pl-risk-kpis">
              <div><span>平均策略收益</span><b class="num" :class="pctClass(view.walkForward.avgStrategyReturnPct)">{{ fmtPctSigned(view.walkForward.avgStrategyReturnPct) }}</b></div>
              <div><span>平均基准收益</span><b class="num" :class="pctClass(view.walkForward.avgBaselineReturnPct)">{{ fmtPctSigned(view.walkForward.avgBaselineReturnPct) }}</b></div>
              <div><span>平均超额</span><b class="num" :class="pctClass(view.walkForward.avgExcessReturnPct)">{{ fmtPctSigned(view.walkForward.avgExcessReturnPct) }}</b></div>
              <div><span>跑赢基准段数</span><b class="num">{{ fmtNum(view.walkForward.winRatePct, 0) }}%</b></div>
            </div>
            <div class="pl-table-scroll">
              <table class="pl-table">
                <thead>
                  <tr><th>测试区间</th><th>训练后选择</th><th class="r">策略</th><th class="r">买入持有</th><th class="r">超额</th></tr>
                </thead>
                <tbody>
                  <tr v-for="fold in view.walkForward.folds" :key="fold.index">
                    <td class="num">{{ fold.testStart }}<br><span class="tool-sub">至 {{ fold.testEnd }}</span></td>
                    <td>{{ fold.selectedLabel }}</td>
                    <td class="r num" :class="pctClass(fold.strategyReturnPct)">{{ fmtPctSigned(fold.strategyReturnPct) }}</td>
                    <td class="r num" :class="pctClass(fold.baselineReturnPct)">{{ fmtPctSigned(fold.baselineReturnPct) }}</td>
                    <td class="r num" :class="pctClass(fold.excessReturnPct)">{{ fmtPctSigned(fold.excessReturnPct) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p class="tool-sub">{{ view.walkForward.note }}</p>
          </article>
        </section>

        <section class="tool-card">
          <div class="pl-card-head">
            <h3>真实 K 线买卖点复盘 <span class="tool-sub">{{ view.best.label }} · 前复权日K</span></h3>
            <div class="pl-legend">
              <span><i class="pl-dot k-build" />建仓/分批买</span>
              <span><i class="pl-dot k-tbuy" />做T买回</span>
              <span><i class="pl-dot k-tsell" />做T卖出</span>
            </div>
          </div>
          <div class="pl-kline-tabs">
            <button
              v-for="sym in view.config.symbols"
              :key="sym"
              type="button"
              class="pl-kline-tab"
              :class="{ on: activeKlineSymbol === sym }"
              @click="activeKlineSymbol = sym"
            >
              <b>{{ universeMap.get(sym)?.name || sym }}</b>
              <span class="num">{{ sym }}</span>
              <small class="num">{{ klineTradeCount(sym) }} 笔</small>
            </button>
          </div>
          <ClientOnly>
            <EChart v-if="klineOption" :option="klineOption" height="390px" />
          </ClientOnly>
          <p class="tool-sub" style="margin-top:6px">
            可鼠标滚轮或拖动底部滑块缩放区间；悬停 K 线或买卖箭头可查看当日开高低收与具体建仓/做T成交价、手数、费用及本轮做T盈亏。
          </p>
        </section>

        <section class="tool-card">
          <div class="pl-card-head">
            <h3>净值曲线 <span class="tool-sub">{{ view.best.label }}</span></h3>
            <div class="pl-legend">
              <span><i class="pl-dot best" />当前策略</span>
              <span v-if="showBaselineLegend"><i class="pl-dot base" />买入持有基准</span>
            </div>
          </div>
          <div v-if="chart" class="pl-chart-box">
            <svg class="pl-chart" :viewBox="`0 0 ${chart.W} ${chart.H}`" role="img" aria-label="策略净值曲线">
              <defs>
                <linearGradient id="plArea" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="var(--brand)" stop-opacity="0.18" />
                  <stop offset="100%" stop-color="var(--brand)" stop-opacity="0.01" />
                </linearGradient>
              </defs>
              <g v-for="g in chart.grid" :key="g.label">
                <line :x1="chart.padL" :x2="chart.W - chart.padR" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" stroke-width="1" />
                <text :x="chart.padL - 6" :y="g.y + 3" text-anchor="end" class="pl-axis">{{ g.label }}</text>
              </g>
              <path v-if="chart.areaPath" :d="chart.areaPath" fill="url(#plArea)" />
              <path v-if="chart.basePath" :d="chart.basePath" class="pl-base-line" />
              <path :d="chart.bestPath" class="pl-best-line" />
              <text v-for="t in chart.xTicks" :key="t.label" :x="t.x" :y="chart.H - 8" :text-anchor="t.anchor" class="pl-axis">{{ t.label }}</text>
            </svg>
          </div>
          <p class="tool-sub" style="margin-top:6px">纵轴为组合权益（万元）；折线为按日盯市净值抽样展示，初始资金 {{ fmtMoney(view.config.totalCapital) }}。</p>

          <details v-if="view.candidates.length > 1" class="pl-fold" :open="true">
            <summary>候选策略排行 <span class="tool-sub">{{ view.candidates.length }} 组参数 · 按「{{ objectiveLabel }}」排序 · 点击查看净值与明细</span></summary>
            <div v-if="dirty" class="tool-sub" style="margin:4px 0">参数已修改，请重新运行后再切换候选策略。</div>
            <div class="pl-table-scroll" style="max-height:420px">
              <table class="pl-table">
                <thead>
                  <tr>
                    <th>#</th><th>策略</th><th class="r">年化</th><th class="r">最大回撤</th><th class="r">夏普</th><th class="r">卡玛</th>
                    <th class="r">样本内</th><th class="r">样本外</th><th class="r">做T回合</th><th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(c, i) in rankRows" :key="c.id" :class="{ on: c.id === view.best.id }">
                    <td class="num">{{ i + 1 }}</td>
                    <td>
                      <b>{{ c.label }}</b>
                      <div class="tool-sub">一次买入持有 / 分批 / 做T · {{ c.id }}</div>
                    </td>
                    <td class="r num" :class="pctClass(c.full.cagrPct)">{{ fmtPctSigned(c.full.cagrPct) }}</td>
                    <td class="r num" :class="pctClass(c.full.maxDrawdownPct)">{{ fmtPct(c.full.maxDrawdownPct) }}</td>
                    <td class="r num">{{ fmtNum(c.full.sharpe, 2) }}</td>
                    <td class="r num">{{ fmtNum(c.full.calmar, 2) }}</td>
                    <td class="r num">{{ fmtPctSigned(c.inSample?.cagrPct ?? 0) }}</td>
                    <td class="r num">{{ fmtPctSigned(c.outSample?.cagrPct ?? 0) }}</td>
                    <td class="r num">{{ c.full.roundTrips }}</td>
                    <td>
                      <button class="tool-btn sm" type="button" :disabled="running || loadingCandidateId !== '' || dirty || c.id === view.best.id" @click="selectCandidate(c)">
                        {{ loadingCandidateId === c.id ? '计算中…' : (c.id === view.best.id ? '当前' : '查看') }}
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-if="sortedCandidates.length > 6" class="tool-pager">
              <button class="tool-btn sm" type="button" @click="showAllRank = !showAllRank">{{ showAllRank ? '收起，只看前 6 名' : `展开全部 ${sortedCandidates.length} 组` }}</button>
              <span class="tool-sub">自动寻优 = 2 种基准 + 4 均线 × 3 核心仓位 × 4 ATR 系数</span>
            </div>
          </details>
        </section>

        <section class="tool-card">
          <div class="pl-card-head">
            <h3>当前建仓参考 <span class="tool-sub">按 {{ payload.dataEnd || '最新' }} 收盘价与整手估算 · 非交易指令</span></h3>
            <span class="tool-tag">前复权含分红再投</span>
          </div>
          <div class="pl-table-scroll">
            <table class="pl-table pl-alloc-table">
              <thead>
                <tr>
                  <th>标的</th><th class="r">最新价</th><th class="r">目标权重 / 金额</th><th class="r">满仓手数</th><th class="r">首批手数</th>
                  <th class="r">MA20 / 60 / 200</th><th class="r">ATR%</th><th class="r">做T参考（卖 / 买）</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in view.allocation" :key="row.symbol">
                  <td><b>{{ row.name }}</b><div class="tool-sub num">{{ row.symbol }}</div></td>
                  <td class="r num">{{ fmtPrice(row.price) }}</td>
                  <td class="r num">{{ fmtNum(row.targetWeightPct, 2) }}%<div class="tool-sub">{{ fmtMoney(row.targetAmount) }}</div></td>
                  <td class="r num">{{ row.targetLots.toLocaleString('zh-CN') }}</td>
                  <td class="r num">{{ row.firstBatchLots.toLocaleString('zh-CN') }}<div class="tool-sub">约 50%</div></td>
                  <td class="r num pl-ma">{{ fmtPrice(row.ma20) }} / {{ fmtPrice(row.ma60) }} / {{ fmtPrice(row.ma200) }}</td>
                  <td class="r num">{{ fmtNum(row.atrPct, 2) }}%</td>
                  <td class="r num"><span class="pl-up">{{ fmtPrice(row.tSellRef) }}</span> / <span class="pl-down">{{ fmtPrice(row.tBuyRef) }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="tool-sub" style="margin-top:7px">
            单只额度 = min(总资金 × 单票上限, 总资金 ÷ 标的数)，按整手向下取整并预留手续费。做T参考价 = 最新价 × (1 ± ATR% × 系数)，其中买入持有 / 分批策略按系数 0.8 显示参考价，实际是否做T以策略回测结果为准。
          </p>
        </section>

        <details class="tool-card pl-fold pl-trades" open>
          <summary>
            交易明细
            <span class="tool-sub">共 {{ view.trades.length }} 笔 · 买入 {{ tradeCounts.buy }} / 卖出 {{ tradeCounts.sell }}</span>
          </summary>

          <div class="pl-trade-tools">
            <select v-model="tradeSymbol" class="tool-select" aria-label="按股票筛选">
              <option value="all">全部股票</option>
              <option v-for="item in tradeSymbolOptions" :key="item.symbol" :value="item.symbol">
                {{ item.name }}（{{ item.symbol }}）
              </option>
            </select>
            <select v-model="tradeSide" class="tool-select" aria-label="按方向筛选">
              <option value="all">全部方向</option>
              <option value="buy">只看买入</option>
              <option value="sell">只看卖出</option>
            </select>
            <button type="button" class="tool-btn pl-export-btn" @click="exportTradesCsv">导出筛选结果 CSV</button>
            <span class="tool-sub pl-trade-count">当前显示 {{ filteredTrades.length }} 笔，每页 {{ TRADE_PAGE_SIZE }} 笔</span>
          </div>

          <div v-if="view.tradeSummary" class="pl-trade-summary">
            <span>买入成交额 <b class="num">{{ fmtMoney(view.tradeSummary.buyAmount) }}</b></span>
            <span>卖出成交额 <b class="num">{{ fmtMoney(view.tradeSummary.sellAmount) }}</b></span>
            <span>总费用 <b class="num">{{ fmtMoney(view.tradeSummary.totalFees) }}</b></span>
            <span>完成回合 <b class="num">{{ view.tradeSummary.completedRoundTrips }}</b> 轮</span>
            <span>胜率 <b class="num">{{ view.tradeSummary.winRatePct === null ? '—' : `${fmtNum(view.tradeSummary.winRatePct, 1)}%` }}</b></span>
            <span>已实现盈亏 <b class="num" :class="pctClass(view.tradeSummary.realizedTPnl)">{{ fmtSignedYuan(view.tradeSummary.realizedTPnl) }}</b></span>
          </div>

          <div v-if="pagedTrades.length" class="pl-table-scroll" style="max-height:420px">
            <table class="pl-table">
              <thead>
                <tr><th>日期</th><th>标的</th><th>方向</th><th class="r">成交价</th><th class="r">数量</th><th class="r">成交金额</th><th class="r">费用</th><th>触发原因 / 本轮盈亏</th></tr>
              </thead>
              <tbody>
                <tr v-for="(t, i) in pagedTrades" :key="`${t.d}-${t.symbol}-${t.side}-${i}`">
                  <td class="num">{{ t.d }}</td>
                  <td><b>{{ t.name }}</b><div class="tool-sub num">{{ t.symbol }}</div></td>
                  <td><span class="pl-side" :class="t.side === 'buy' ? 'buy' : 'sell'">{{ t.side === 'buy' ? '买入' : '卖出' }}</span></td>
                  <td class="r num">{{ fmtPrice(t.price) }}</td>
                  <td class="r num">{{ fmtLots(t.qty) }}</td>
                  <td class="r num">
                    {{ fmtMoney(t.amount) }}
                    <div class="tool-sub">{{ t.side === 'buy' ? '含费支出' : '扣费到账' }} {{ fmtMoney(cashFlow(t)) }}</div>
                  </td>
                  <td class="r num">{{ fmtFee(t.fee) }}</td>
                  <td>
                    <div>{{ t.reason }}</div>
                    <div class="tool-sub">{{ tradeHint(t) }}</div>
                    <span v-if="t.pnl !== undefined" class="num" :class="pctClass(t.pnl)">本轮做T盈亏 {{ fmtSignedYuan(t.pnl) }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else class="tool-sub">当前筛选条件下没有交易记录。</div>

          <div v-if="tradePageCount > 1" class="pl-pager">
            <button type="button" class="tool-btn" :disabled="tradePage <= 1" @click="tradePage -= 1">上一页</button>
            <span class="tool-sub">第 {{ tradePage }} / {{ tradePageCount }} 页</span>
            <button type="button" class="tool-btn" :disabled="tradePage >= tradePageCount" @click="tradePage += 1">下一页</button>
          </div>
          <p class="tool-sub" style="margin-top:7px">
            最新交易排在最前；买入按开盘价加 0.05% 滑点、卖出按开盘价减 0.05% 滑点估算。做T卖出后不会在同一天自动买回，需等后续交易日触及买回条件。
          </p>
        </details>

        <details class="tool-card pl-fold">
          <summary>口径、费用与限制说明</summary>
          <ul class="pl-notes">
            <li v-for="(n, i) in (view.notes || payload.notes || [])" :key="i">{{ n }}</li>
            <li>股票池、资金和参数只在本机浏览器计算，不上传服务器；历史行情分片按需下载并缓存最近 16 只。</li>
            <li>回测无法识别停牌、涨跌停无法成交、盘中流动性不足等极端情况；实盘前请用模拟盘验证，不构成投资建议。</li>
          </ul>
        </details>
      </template>

      <p class="tool-foot">{{ payload.disclaimer || '历史回测只用于比较算法与参数，不构成投资建议。' }}</p>
    </template>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  candidateSpecs,
  executeBacktest,
  executeCandidate,
  normalizeBase,
  sortCandidates,
  type AllocationRow,
  type BacktestParams,
  type BacktestResult,
  type CandidateResult,
  type Objective,
  type PortfolioLabPayload,
  type PriceZoneConfig,
  type TradeRow,
  type UniverseItem,
  type WeightMode,
} from '~/utils/portfolioLab'

useHead({ title: '组合约束回测 · AlphaScope' })

const PICKER_PAGE_SIZE = 30
const MAX_SYMBOLS = 12

const { data: payload, error: metaError, loading: metaLoading, refresh: refreshMeta } = usePortalData<PortfolioLabPayload>('portfolio-lab')
const runtimeBase = (useRuntimeConfig().app.baseURL as string) || '/'
const base = normalizeBase(runtimeBase)

const universeMap = computed(() => {
  const map = new Map<string, UniverseItem>()
  for (const item of payload.value?.universe || []) map.set(item.symbol, item)
  return map
})
const sectorOptions = computed(() => {
  const set = new Set<string>()
  for (const item of payload.value?.universe || []) if (item.sector) set.add(item.sector)
  return Array.from(set).sort((a, b) => a.localeCompare(b, 'zh-CN'))
})

const form = reactive({
  capitalWan: 3000,
  capPct: 20,
  weightMode: 'equal' as WeightMode,
  objective: 'cagr' as Objective,
  mode: 'auto' as BacktestParams['mode'],
  trendMa: 0,
  corePct: 70,
  gridK: 0.8,
  minGapPct: 0.5,
  startDate: '',
  endDate: '',
  cashYieldPct: 1.5,
  biasPct: 5,
  holdDays: 20,
})
const priceZones = reactive<Record<string, PriceZoneConfig>>({})
const customWeights = reactive<Record<string, number>>({})
const symbols = ref<string[]>([])

function ensureCustomWeight(sym: string, fallbackPct?: number) {
  if (customWeights[sym] === undefined || !Number.isFinite(customWeights[sym])) {
    const n = Math.max(1, symbols.value.length)
    const def = fallbackPct ?? Math.min(Math.max(1, Number(form.capPct) || 20), Math.floor(100 / n))
    customWeights[sym] = def
  }
}

function ensurePriceZone(sym: string): PriceZoneConfig {
  if (!priceZones[sym]) {
    const px = Number(universeMap.value.get(sym)?.price || 0)
    priceZones[sym] = {
      buyPrice: px > 0 ? Number((px * 0.95).toFixed(2)) : 0,
      sellPrice: px > 0 ? Number((px * 1.08).toFixed(2)) : 0,
    }
  }
  return priceZones[sym]!
}

function getPriceZone(sym: string): PriceZoneConfig {
  return ensurePriceZone(sym)
}
const showPicker = ref(false)
const symbolQuery = ref('')
const sectorFilter = ref('')
const pickerPage = ref(1)

const pickerFiltered = computed(() => {
  const kw = symbolQuery.value.trim().toLowerCase()
  return (payload.value?.universe || []).filter((item) => {
    if (sectorFilter.value && item.sector !== sectorFilter.value) return false
    if (kw && !`${item.symbol} ${item.name} ${item.sector} ${item.industry}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const pickerTotalPages = computed(() => Math.max(1, Math.ceil(pickerFiltered.value.length / PICKER_PAGE_SIZE)))
const pickerPaged = computed(() => {
  const p = Math.min(pickerPage.value, pickerTotalPages.value)
  return pickerFiltered.value.slice((p - 1) * PICKER_PAGE_SIZE, p * PICKER_PAGE_SIZE)
})
watch([symbolQuery, sectorFilter], () => { pickerPage.value = 1 })
watch(pickerTotalPages, (n) => { if (pickerPage.value > n) pickerPage.value = n })

const totalCapitalYuan = computed(() => Math.max(0, Number(form.capitalWan) || 0) * 10000)
const capAmount = computed(() => totalCapitalYuan.value * Math.max(0, Math.min(100, Number(form.capPct) || 0)) / 100)
const eachWeightPct = computed(() => {
  const n = symbols.value.length
  if (!n) return 0
  return Math.min(Math.max(0, Math.min(100, Number(form.capPct) || 0)), 100 / n)
})
const plannedWeightPct = computed(() => eachWeightPct.value * symbols.value.length)
const customWeightSum = computed(() =>
  symbols.value.reduce((acc, s) => acc + Math.max(0, Number(customWeights[s] ?? 0) || 0), 0),
)
const activeAppliedWeightsList = computed(() => {
  const w = view.value?.best.weightsPct || view.value?.appliedWeightsPct
  if (!w || !view.value) return []
  const cap = view.value.config.totalCapital
  return view.value.config.symbols.map((sym) => {
    const pct = Number(w[sym] ?? 0) || 0
    return {
      symbol: sym,
      name: universeMap.value.get(sym)?.name || sym,
      weightPct: pct,
      amount: (cap * pct) / 100,
    }
  })
})
const activeAppliedStockSum = computed(() =>
  activeAppliedWeightsList.value.reduce((acc, x) => acc + x.weightPct, 0),
)

const latestListingStart = computed(() => {
  const starts = symbols.value
    .map((s) => universeMap.value.get(s))
    .filter((u): u is UniverseItem => Boolean(u?.start))
    .sort((a, b) => b.start.localeCompare(a.start))
  if (starts.length <= 1) return null
  const latest = starts[0]!
  const earliest = starts[starts.length - 1]!
  return latest.start > earliest.start ? latest : null
})

const latestListingHint = computed(() => {
  const item = latestListingStart.value
  if (!item) return '历史日线已覆盖 2015 年至今（前复权含分红再投）。'
  return `历史可回溯至 2015 年；池中晚上市标的（如 ${item.name} ${item.symbol}，${item.start} 上市）在满 200 日均线预热后自动建仓接入，未上市期间额度留存现金计息。`
})

const activeOptimalZonesList = computed(() => {
  const zones = view.value?.best.priceZones || view.value?.optimalPriceZones
  if (!zones) return []
  return (view.value?.config.symbols || [])
    .filter((sym) => Boolean(zones[sym]))
    .map((sym) => ({
      symbol: sym,
      name: universeMap.value.get(sym)?.name || sym,
      buyPrice: zones[sym]!.buyPrice,
      sellPrice: zones[sym]!.sellPrice,
    }))
})

function buildParams(): BacktestParams {
  return {
    symbols: [...symbols.value],
    totalCapital: Math.max(0, Number(form.capitalWan) || 0) * 10000,
    capPct: Math.max(0, Math.min(100, Number(form.capPct) || 0)),
    targetCagrPct: 0,
    objective: form.objective,
    mode: form.mode,
    trendMa: Number(form.trendMa) || 0,
    coreRatio: (Number(form.corePct) || 70) / 100,
    gridK: Number(form.gridK) || 0.8,
    minGapPct: Number(form.minGapPct) || 0,
    tranches: 4,
    startDate: form.startDate || undefined,
    endDate: form.endDate || undefined,
    cashYieldPct: Math.max(0, Math.min(10, Number(form.cashYieldPct) || 0)),
    biasPct: Math.max(1, Math.min(20, Number(form.biasPct) || 5)),
    holdDays: form.mode === 'dividend_hold' ? 0 : Math.max(1, Math.min(120, Math.round(Number(form.holdDays) || 20))),
    priceZones: form.mode === 'price_zone'
      ? Object.fromEntries(symbols.value.map((s) => [s, { ...ensurePriceZone(s) }]))
      : undefined,
    weightMode: form.weightMode,
    customWeightsPct: form.weightMode === 'custom'
      ? Object.fromEntries(symbols.value.map((s) => [s, Math.max(0, Number(customWeights[s] ?? 0) || 0)]))
      : undefined,
  }
}

const running = ref(false)
const progressText = ref('加载历史行情…')
const runError = ref('')
const view = ref<BacktestResult | null>(null)
const optimization = ref<BacktestResult | null>(null)
const lastRunKey = ref('')
const lastObjective = ref<Objective>('cagr')
const loadingCandidateId = ref('')
const showAllRank = ref(false)
let clientReady = false

const dirty = computed(() => Boolean(lastRunKey.value) && JSON.stringify(buildParams()) !== lastRunKey.value)
const isAutoMode = computed(() => (optimization.value?.candidates.length || 0) > 1)
const sortedCandidates = computed(() => {
  const list = optimization.value?.candidates || view.value?.candidates || []
  return sortCandidates(list, lastObjective.value)
})
const rankRows = computed(() => (showAllRank.value ? sortedCandidates.value : sortedCandidates.value.slice(0, 6)))
const objectiveLabel = computed(() => ({
  cagr: '年化收益最高',
  sharpe: '夏普比率最高',
  calmar: '卡玛比率最高',
  mdd: '最大回撤最小',
} as Record<Objective, string>)[lastObjective.value])
const showBaselineLegend = computed(() => Boolean(view.value?.baselineEquity?.length) && view.value?.best.kind !== 'buyhold')

const strategyGuide = computed(() => {
  const candidate = view.value?.best
  if (!candidate) return null

  if (candidate.kind === 'buyhold') {
    return {
      title: '买入持有',
      steps: [
        '满足回测起始条件后，在下一交易日开盘附近按目标权重一次性买入。',
        '买入后不再做波段、不加仓、不做T，持有到回测结束。',
        '分红按前复权价格处理，等价于分红再投入；收益主要来自股价上涨和分红再投。',
      ],
    }
  }

  if (candidate.kind === 'dca') {
    return {
      title: `${candidate.tranches} 批定投`,
      steps: [
        `把单只标的的目标资金分成 ${candidate.tranches} 份，每隔约 20 个交易日买入一批。`,
        '每批都按当时开盘价加滑点成交，避免一次性买在单日高点。',
        '定投期间不做T；最后一批买入后持有到回测结束。',
      ],
    }
  }

  if (candidate.kind === 'ma_bias') {
    const maN = candidate.trendMa || 60
    const corePct = Math.round(candidate.coreRatio * 100)
    const satPct = 100 - corePct
    const bPct = Number((candidate as any).biasPct ?? form.biasPct ?? 5).toFixed(1)
    return {
      title: `均线偏离波段（MA${maN} ±${bPct}%）`,
      steps: [
        `起始建仓拆分：约 ${corePct}% 核心底仓长期持有，约 ${satPct}% 卫星仓用于按均线偏离做高抛低吸。`,
        `当当日最高价触及 MA${maN} × (1 + 偏离%) 时，按触发价卖出卫星仓锁定波段利润。`,
        `当卫星仓空仓且当日最低价回落至 MA${maN} × (1 − 偏离%) 时买回，扣除双边手续费后计入本轮做T盈亏。`,
      ],
    }
  }

  if (candidate.kind === 'dividend') {
    const neverSell = Number(candidate.holdDays ?? 20) <= 0
    if (neverSell) {
      return {
        title: '除权除息日尾盘买入 · 买入后不卖（长期持有）',
        steps: [
          '触发条件：每只标的在回测区间内第一次进入「除权除息日」（东方财富分红送配记录的除权除息日）当天，在该股目标仓位额度内买入一次；若该股已有持仓则不再加仓，后续除权日也不加仓。',
          '成交价近似：用除权除息日收盘价 ×（1 + 0.05% 滑点）近似尾盘 14:57–15:00 竞价成交价；日线数据无法还原真实竞价盘口、涨跌停和部分成交。',
          '卖出规则：买入后一直持有到回测结束，不设到期卖出、不做T；回测结束按期末收盘价计入持仓市值。',
          '重要口径：除权除息日买入不享有本次分红（股权登记日收盘持有才享有）；历史价为前复权，持有期间后续现金分红按自动再投资处理，且未扣红利税差异。',
        ],
      }
    }
    const hd = Math.max(1, Math.round(candidate.holdDays || 20))
    return {
      title: `除权除息日尾盘买入 · 持有 ${hd} 个交易日`,
      steps: [
        '触发条件：所选个股进入「除权除息日」（东方财富分红送配记录的除权除息日）当天，在该股目标仓位额度内买入；若该股已有持仓则跳过，不重复加仓。',
        '成交价近似：用除权除息日收盘价 ×（1 + 0.05% 滑点）近似尾盘 14:57–15:00 竞价成交价；日线数据无法还原真实竞价盘口、涨跌停和部分成交。',
        `卖出规则：买入当日不算，持有满 ${hd} 个交易日后的收盘价 ×（1 − 0.05% 滑点）卖出全部仓位；期间再次遇到除权日也不加仓。回测结束仍未到期则按期末收盘价计入持仓市值。`,
        '重要口径：除权除息日买入不享有本次分红（股权登记日收盘持有才享有），该策略赚的是除权后到卖出前的填权/价格波动；历史价为前复权，持有期间若再遇分红按自动再投资处理，且未扣红利税差异。',
      ],
    }
  }

  if (candidate.kind === 'price_zone') {
    const corePct = Math.round(candidate.coreRatio * 100)
    const satPct = 100 - corePct
    return {
      title: `指定价格区间高抛低吸（核心 ${corePct}% / 波段 ${satPct}%）`,
      steps: [
        '建仓阶段：当股价触及你设定的「目标买入价」时建仓（若买价设为 0 则首日开盘建仓）。',
        `高抛阶段：当股价触及你设定的「目标卖出价」时，卖出 ${satPct}% 波段仓位。`,
        '低吸阶段：卖出后若股价再次回落到「目标买入价」且现金充足，自动买回相同股数并在 K 线图上标出价格参考线。',
      ],
    }
  }

  const corePct = Math.round(candidate.coreRatio * 100)
  const satellitePct = 100 - corePct
  const trendRule = candidate.trendMa > 0
    ? `趋势过滤使用前一交易日收盘价和 MA${candidate.trendMa}：只有收盘价站在均线上方，才允许首次建仓和做T；不满足时不新买、不做T，但已有仓位继续持有，不会因为跌破均线而自动清仓。`
    : '当前没有均线过滤，建仓后只要存在卫星仓，就按波动格子监控买卖机会。'
  return {
    title: `核心 ${corePct}% + 卫星 ${satellitePct}% 做T`,
    steps: [
      `首次买入的股票按整手拆成两部分：约 ${corePct}% 作为核心仓长期持有，约 ${satellitePct}% 作为卫星仓用于高抛低吸；因为 A 股按 100 股整手成交，实际比例会有少量取整误差。`,
      trendRule,
      `波动步长 = ATR14% × ${candidate.gridK.toFixed(1)}，并限制在 0.6%～6% 之间；这里的 ATR 使用最近 14 个交易日的真实波幅，会把隔夜跳空计入。`,
      `卫星仓先卖：以前收盘价 ×（1 + 步长）作为触发价，当天最高价触及后，按 max(开盘价, 触发价) 估算卖出；只卖卫星仓，核心仓不动。`,
      `卖出后等待买回：买回价取“前收盘价 ×（1 − 步长）”和“上次卖价 ×（1 − 至少 ${candidate.minGapPct.toFixed(1)}% 回落间隔）”中的较低值；当天最低价触及后，按 min(开盘价, 买回价) 估算买回相同数量。`,
      '若卖出后没有跌到买回价，就继续持有现金等待，不强制当天回补；买回完成后，系统扣除双边费用并把这一轮差价记为“本轮做T盈亏”。',
    ],
  }
})

const TRADE_PAGE_SIZE = 20
const tradeSymbol = ref('all')
const tradeSide = ref<'all' | 'buy' | 'sell'>('all')
const tradePage = ref(1)
const activeKlineSymbol = ref('')

watch(
  () => view.value?.config.symbols,
  (syms) => {
    if (!syms?.length) {
      activeKlineSymbol.value = ''
      return
    }
    if (!syms.includes(activeKlineSymbol.value)) {
      activeKlineSymbol.value = syms[0] || ''
    }
  },
  { immediate: true },
)

function klineTradeCount(sym: string): number {
  return (view.value?.trades || []).filter((t) => t.symbol === sym).length
}

const klineOption = computed(() => {
  const v = view.value
  const sym = activeKlineSymbol.value || v?.config.symbols[0] || ''
  const kline = sym ? v?.klineBySymbol?.[sym] : undefined
  if (!v || !sym || !kline?.dates?.length) return null

  const symTrades = (v.trades || []).filter((t) => t.symbol === sym)
  const tradesByDate = new Map<string, TradeRow[]>()
  for (const t of symTrades) {
    const arr = tradesByDate.get(t.d) || []
    arr.push(t)
    tradesByDate.set(t.d, arr)
  }

  const markData: any[] = []
  for (const t of symTrades) {
    const isBuy = t.side === 'buy'
    const isTBuy = isBuy && (t.reason || '').includes('做T买回')
    const color = isTBuy ? '#2563eb' : (isBuy ? '#dc2626' : '#16a34a')
    const shortTag = isTBuy ? 'T买' : (isBuy ? '建' : 'T卖')
    markData.push({
      name: t.reason,
      coord: [t.d, t.price],
      value: shortTag,
      symbol: 'triangle',
      symbolSize: isTBuy || !isBuy ? 12 : 14,
      symbolRotate: isBuy ? 0 : 180,
      symbolOffset: isBuy ? [0, 10] : [0, -10],
      itemStyle: { color },
      label: {
        show: true,
        position: isBuy ? 'bottom' : 'top',
        color,
        fontSize: 10,
        fontWeight: 700,
        formatter: shortTag,
      },
    })
  }

  const markLines: any[] = []
  if (v.best.kind === 'price_zone') {
    const z = v.best.priceZones?.[sym] || v.optimalPriceZones?.[sym] || priceZones[sym]
    if (z && z.buyPrice > 0) {
      markLines.push({
        yAxis: z.buyPrice,
        name: '目标买价',
        lineStyle: { color: '#dc2626', type: 'dashed', width: 1.5 },
        label: { formatter: `目标买价 ${z.buyPrice.toFixed(2)}`, color: '#dc2626', position: 'insideStartTop' },
      })
    }
    if (z && z.sellPrice > 0) {
      markLines.push({
        yAxis: z.sellPrice,
        name: '目标卖价',
        lineStyle: { color: '#16a34a', type: 'dashed', width: 1.5 },
        label: { formatter: `目标卖价 ${z.sellPrice.toFixed(2)}`, color: '#16a34a', position: 'insideStartBottom' },
      })
    }
  }

  const titleName = universeMap.value.get(sym)?.name || sym
  const ct = chartTheme.value
  return {
    animation: false,
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      backgroundColor: ct.tooltipBg,
      borderColor: ct.tooltipBorder,
      textStyle: { color: ct.tooltipText, fontSize: 12 },
      formatter: (params: any) => {
        const list = Array.isArray(params) ? params : [params]
        const bar = list[0]
        if (!bar) return ''
        const dt = String(bar.axisValue || '')
        const vals = Array.isArray(bar.data) ? bar.data : []
        const o = vals[1]
        const c = vals[2]
        const l = vals[3]
        const h = vals[4]
        const lines = [
          `<b>${titleName} (${sym}) · ${dt}</b>`,
          `开 ${fmtPrice(o)} · 收 ${fmtPrice(c)} · 高 ${fmtPrice(h)} · 低 ${fmtPrice(l)}`,
        ]
        const dayTrades = tradesByDate.get(dt) || []
        for (const t of dayTrades) {
          const tag = t.side === 'buy' ? '买入' : '卖出'
          const pnlTxt = t.pnl !== undefined ? ` · 做T盈亏 ${fmtSignedYuan(t.pnl)}` : ''
          lines.push(
            `<span style="color:${t.side === 'buy' ? ct.up : ct.down};font-weight:700">${tag}</span> ${fmtPrice(t.price)} × ${t.qty}股 (${t.reason}${pnlTxt})`,
          )
        }
        return lines.join('<br/>')
      },
    },
    grid: { left: 56, right: 20, top: 28, bottom: 64 },
    xAxis: {
      type: 'category',
      data: kline.dates,
      boundaryGap: true,
      axisLine: { lineStyle: { color: ct.axisLine } },
      axisLabel: { color: ct.muted, fontSize: 11 },
    },
    yAxis: {
      scale: true,
      splitArea: { show: false },
      splitLine: { lineStyle: { color: ct.splitLine } },
      axisLabel: { color: ct.muted, fontSize: 11 },
    },
    dataZoom: [
      { type: 'inside', start: 0, end: 100 },
      { type: 'slider', height: 22, bottom: 14, start: 0, end: 100 },
    ],
    series: [
      {
        name: titleName,
        type: 'candlestick',
        data: kline.values,
        itemStyle: {
          color: ct.up,
          color0: ct.down,
          borderColor: ct.up,
          borderColor0: ct.down,
        },
        markPoint: {
          data: markData,
        },
        ...(markLines.length ? { markLine: { symbol: ['none', 'none'], data: markLines } } : {}),
      },
    ],
  }
})

const tradeSymbolOptions = computed(() => {
  const map = new Map<string, string>()
  for (const trade of view.value?.trades || []) {
    if (!map.has(trade.symbol)) map.set(trade.symbol, trade.name)
  }
  return Array.from(map.entries()).map(([symbol, name]) => ({ symbol, name }))
})

const filteredTrades = computed(() => {
  const symbol = tradeSymbol.value
  const side = tradeSide.value
  return (view.value?.trades || [])
    .filter((trade) => symbol === 'all' || trade.symbol === symbol)
    .filter((trade) => side === 'all' || trade.side === side)
    .reverse()
})

const tradeCounts = computed(() => {
  const trades = view.value?.trades || []
  return {
    buy: trades.filter((t) => t.side === 'buy').length,
    sell: trades.filter((t) => t.side === 'sell').length,
  }
})

const tradePageCount = computed(() => Math.max(1, Math.ceil(filteredTrades.value.length / TRADE_PAGE_SIZE)))
const pagedTrades = computed(() => {
  const start = (tradePage.value - 1) * TRADE_PAGE_SIZE
  return filteredTrades.value.slice(start, start + TRADE_PAGE_SIZE)
})

watch(view, () => {
  tradeSymbol.value = 'all'
  tradeSide.value = 'all'
  tradePage.value = 1
})
watch([tradeSymbol, tradeSide], () => { tradePage.value = 1 })
watch(tradePageCount, (count) => {
  if (tradePage.value > count) tradePage.value = count
})

function exportTradesCsv() {
  const rows = filteredTrades.value
  if (!rows.length) return
  const escapeCell = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`
  const header = ['日期', '代码', '名称', '方向', '价格', '数量(股)', '金额', '费用', '实际现金流', '触发原因', '本轮盈亏']
  const lines = [header.map(escapeCell).join(',')]
  for (const t of rows) {
    lines.push([
      t.d,
      t.symbol,
      t.name,
      t.side === 'buy' ? '买入' : '卖出',
      t.price,
      t.qty,
      t.amount,
      t.fee,
      cashFlow(t),
      t.reason,
      t.pnl ?? '',
    ].map(escapeCell).join(','))
  }
  const blob = new Blob([`\uFEFF${lines.join('\r\n')}`], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `交易明细_${view.value?.dates.end || 'export'}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

function riskPairName(symbol: string): string {
  return universeMap.value.get(symbol)?.name || symbol
}

function cashFlow(trade: TradeRow): number {
  return trade.side === 'buy' ? -(trade.amount + trade.fee) : trade.amount - trade.fee
}

function tradeHint(trade: TradeRow): string {
  const reason = trade.reason || ''
  if (reason.includes('底仓建仓')) return '触发条件：趋势过滤通过且仍有目标仓位额度；按次日开盘口径买入，不代表预测短线必涨。'
  if (reason.includes('分批买入')) return '触发条件：到达预设分批间隔；用于降低一次性买在单日高点的风险。'
  if (reason.includes('做T卖出')) return '触发条件：日内最高价触及卫星仓卖出阈值；只卖出卫星仓，核心仓不动。'
  if (reason.includes('做T买回')) return '触发条件：价格回落到买回阈值，且现金足够；已扣除双边佣金、过户费、印花税和滑点。'
  if (reason.includes('首次建仓')) return '触发条件：回测开始后按目标权重和整手限制买入。'
  if (reason.includes('除权除息日尾盘竞价买入')) return reason.includes('买入后不卖')
    ? '触发条件：进入除权除息日尾盘竞价；用收盘价加滑点近似成交，买入后一直持有不卖。'
    : '触发条件：进入除权除息日尾盘竞价；用收盘价加滑点近似成交，持有到到期日收盘卖出。'
  if (reason.includes('到期 · 收盘卖出')) return '触发条件：持有满设定交易日数，在到期日收盘价扣滑点卖出。'
  return '按当前策略规则和可成交假设生成。'
}

function setDefaults() {
  const p = payload.value
  if (!p) return
  const d = p.defaults
  const pool = p.universe.map((x) => x.symbol)
  const defaultSyms = (d.symbols || []).filter((s) => universeMap.value.has(s))
  symbols.value = defaultSyms.length ? defaultSyms : pool.slice(0, 4)
  form.capitalWan = Number(d.totalCapital || 30_000_000) / 10000
  form.capPct = Number(d.capPct ?? 20)
  form.weightMode = 'equal'
  form.objective = (d.objective || 'cagr') as Objective
  form.mode = 'auto'
  form.trendMa = 0
  form.corePct = 70
  form.gridK = 0.8
  form.minGapPct = 0.5
  form.startDate = ''
  form.endDate = p.dataEnd || ''
  form.cashYieldPct = 1.5
  fillEqualCustomWeights(false)
  for (const s of symbols.value) ensurePriceZone(s)
  showAllRank.value = false
  showPicker.value = false
  symbolQuery.value = ''
  sectorFilter.value = ''
  pickerPage.value = 1
  runError.value = ''
  lastRunKey.value = ''
  view.value = null
  optimization.value = null
}

function applyDatePreset(preset: 'all' | 'common' | '10y' | '5y' | '3y' | '2y' | '1y' | 'ytd') {
  const endStr = payload.value?.dataEnd || ''
  form.endDate = endStr
  if (preset === 'all' || !endStr) {
    form.startDate = ''
    return
  }
  if (preset === 'common') {
    if (view.value?.dates.commonStart) {
      form.startDate = view.value.dates.commonStart
      return
    }
    const latest = latestListingStart.value
    if (latest) {
      const dt = new Date(`${latest.start}T00:00:00Z`)
      dt.setUTCMonth(dt.getUTCMonth() + 10)
      form.startDate = dt.toISOString().slice(0, 10)
    } else {
      form.startDate = ''
    }
    return
  }
  const endDt = new Date(`${endStr}T00:00:00Z`)
  if (Number.isNaN(endDt.getTime())) return
  if (preset === 'ytd') {
    form.startDate = `${endDt.getUTCFullYear()}-01-01`
    return
  }
  const years = preset === '10y' ? 10 : preset === '5y' ? 5 : preset === '3y' ? 3 : preset === '2y' ? 2 : 1
  const startDt = new Date(endDt)
  startDt.setUTCFullYear(startDt.getUTCFullYear() - years)
  form.startDate = startDt.toISOString().slice(0, 10)
}

async function switchToAutoZoneAndRun() {
  form.mode = 'price_zone_auto'
  await runBacktest()
}

function copyOptimalZonesToManual() {
  const zones = view.value?.best.priceZones || view.value?.optimalPriceZones
  if (zones) {
    for (const [sym, z] of Object.entries(zones)) {
      priceZones[sym] = { buyPrice: z.buyPrice, sellPrice: z.sellPrice }
    }
  }
  if (view.value?.best) {
    form.corePct = Math.round(view.value.best.coreRatio * 100)
  }
  form.mode = 'price_zone'
}

function fillEqualCustomWeights(fullInvest: boolean) {
  const n = symbols.value.length
  if (!n) return
  if (fullInvest) {
    const basePct = Math.floor((100 / n) * 10) / 10
    let rem = 100
    symbols.value.forEach((s, idx) => {
      const w = idx === n - 1 ? Number(rem.toFixed(1)) : basePct
      customWeights[s] = w
      rem -= w
    })
  } else {
    const w = Number(Math.min(Math.max(1, Number(form.capPct) || 20), 100 / n).toFixed(1))
    for (const s of symbols.value) customWeights[s] = w
  }
}

async function switchToAutoWeightAndRun() {
  form.weightMode = 'auto'
  await runBacktest()
}

function copyOptimalWeightsToManual() {
  const w = view.value?.best.weightsPct || view.value?.appliedWeightsPct
  if (w) {
    for (const s of symbols.value) {
      customWeights[s] = Number((w[s] ?? 0).toFixed(1))
    }
  }
  form.weightMode = 'custom'
}

function togglePicker() {
  showPicker.value = !showPicker.value
  if (showPicker.value) symbolQuery.value = ''
}
function addSymbol(sym: string) {
  if (symbols.value.includes(sym) || symbols.value.length >= MAX_SYMBOLS) return
  symbols.value = [...symbols.value, sym]
  ensurePriceZone(sym)
  ensureCustomWeight(sym)
  runError.value = ''
}
function removeSymbol(sym: string) {
  symbols.value = symbols.value.filter((s) => s !== sym)
  runError.value = ''
}

async function runBacktest() {
  if (!payload.value || running.value) return
  const params = buildParams()
  if (!params.symbols.length) { runError.value = '请至少选择 1 只标的'; return }
  if (!(params.totalCapital > 0)) { runError.value = '总资金需大于 0'; return }
  if (!(params.capPct > 0)) { runError.value = '单只上限需大于 0'; return }
  running.value = true
  runError.value = ''
  progressText.value = `加载历史行情 0/${params.symbols.length}…`
  try {
    const result = await executeBacktest(params, payload.value, base, (done, total) => {
      progressText.value = done < total ? `加载历史行情 ${done}/${total}…` : '计算 64 组策略…'
    })
    optimization.value = result
    view.value = result
    lastObjective.value = params.objective
    lastRunKey.value = JSON.stringify(params)
    for (const s of symbols.value) ensurePriceZone(s)
  showAllRank.value = false
  } catch (err) {
    runError.value = err instanceof Error ? err.message : String(err)
  } finally {
    running.value = false
  }
}

async function resetAndRun() {
  if (!payload.value || running.value) return
  setDefaults()
  await runBacktest()
}

async function selectCandidate(c: CandidateResult) {
  if (!payload.value || running.value || loadingCandidateId.value || dirty.value) return
  if (view.value?.best.id === c.id) return
  loadingCandidateId.value = c.id
  runError.value = ''
  try {
    const res = await executeCandidate(buildParams(), c, payload.value, base)
    if (optimization.value) {
      res.candidates = optimization.value.candidates
      res.baseline = optimization.value.baseline
      res.baselineEquity = optimization.value.baselineEquity
    }
    view.value = res
  } catch (err) {
    runError.value = err instanceof Error ? err.message : String(err)
  } finally {
    loadingCandidateId.value = ''
  }
}

const route = useRoute()
const { palette: chartTheme } = useChartTheme()

onMounted(() => {
  watch(payload, (p) => {
    if (!p || clientReady) return
    clientReady = true
    setDefaults()
    // 支持从选股器/建仓测算/快捷搜索传入 ?symbols=600519,600938 直达组合回测
    const rawSyms = String(route.query.symbols || route.query.symbol || '').trim()
    if (rawSyms && p.universe.length) {
      const validSet = new Set(p.universe.map((u) => u.symbol))
      const incoming = rawSyms
        .split(/[,\s;]+/)
        .map((s) => s.trim())
        .filter((s, idx, arr) => s && validSet.has(s) && arr.indexOf(s) === idx)
        .slice(0, MAX_SYMBOLS)
      if (incoming.length) {
        symbols.value = incoming
        if (incoming.length === 1) form.capPct = 100
        else if (incoming.length <= 4) form.capPct = Math.min(100, Math.max(25, Math.ceil(100 / incoming.length)))
        for (const s of incoming) {
          ensurePriceZone(s)
          ensureCustomWeight(s)
        }
      }
    }
    if (p.universe.length) void runBacktest()
  }, { immediate: true })
})

// ---------------- 展示辅助 ----------------
function fmtNum(v: number | null | undefined, d = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return v.toLocaleString('zh-CN', { minimumFractionDigits: d, maximumFractionDigits: d })
}
function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return `${fmtNum(v, 2)}%`
}
function fmtPctSigned(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return `${v > 0 ? '+' : ''}${fmtNum(v, 2)}%`
}
function fmtPrice(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  return v.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
function fmtMoney(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  const wan = v / 10000
  return `${wan.toLocaleString('zh-CN', { minimumFractionDigits: Math.abs(wan) >= 100 ? 0 : 1, maximumFractionDigits: 1 })} 万`
}
function fmtMoneySigned(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  if (v === 0) return '0 万'
  return `${v > 0 ? '+' : '-'}${fmtMoney(Math.abs(v))}`
}
function fmtSignedYuan(v: number): string {
  const sign = v > 0 ? '+' : v < 0 ? '-' : ''
  return `${sign}${Math.abs(v).toLocaleString('zh-CN', { maximumFractionDigits: 0 })} 元`
}
function fmtFee(v: number): string {
  return `${v.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} 元`
}
function fmtLots(qty: number): string {
  if (!Number.isFinite(qty)) return '—'
  return `${(qty / 100).toLocaleString('zh-CN', { maximumFractionDigits: 2 })} 手`
}
function pctClass(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return 'flat'
  return v > 0 ? 'pl-up' : 'pl-down'
}

const chart = computed(() => {
  const v = view.value
  if (!v || v.equity.length < 2) return null
  const W = 800
  const H = 240
  const padL = 56
  const padR = 14
  const padT = 16
  const padB = 28
  const baseMap = new Map<number, number>()
  for (const [d, val] of v.baselineEquity || []) baseMap.set(Date.parse(`${d}T00:00:00Z`), val)
  const points = v.equity.map(([d, val]) => ({
    d,
    best: val,
    base: baseMap.get(Date.parse(`${d}T00:00:00Z`)) ?? null,
  }))
  let min = Infinity
  let max = -Infinity
  for (const p of points) {
    min = Math.min(min, p.best, p.base ?? Infinity)
    max = Math.max(max, p.best, p.base ?? -Infinity)
  }
  if (!Number.isFinite(min) || !Number.isFinite(max)) return null
  if (min === max) { min -= 1; max += 1 }
  const padVal = (max - min) * 0.08
  min -= padVal
  max += padVal
  const x = (i: number) => padL + (i / (points.length - 1)) * (W - padL - padR)
  const y = (val: number) => padT + (1 - (val - min) / (max - min)) * (H - padT - padB)
  const pathOf = (key: 'best' | 'base') => {
    let started = false
    let d = ''
    points.forEach((p, i) => {
      const val = p[key]
      if (val === null) return
      d += `${started ? 'L' : 'M'}${x(i).toFixed(1)},${y(val).toFixed(1)}`
      started = true
    })
    return d
  }
  const bestPath = pathOf('best')
  const basePath = showBaselineLegend.value ? pathOf('base') : ''
  const areaPath = bestPath ? `${bestPath}L${x(points.length - 1).toFixed(1)},${(H - padB).toFixed(1)}L${x(0).toFixed(1)},${(H - padB).toFixed(1)}Z` : ''
  const grid = [0, 1, 2, 3].map((i) => {
    const val = max - (i / 3) * (max - min)
    return { y: y(val), label: `${(val / 10000).toLocaleString('zh-CN', { maximumFractionDigits: 0 })}万` }
  })
  const mid = Math.floor((points.length - 1) / 2)
  const first = points[0]!
  const middle = points[mid]!
  const last = points[points.length - 1]!
  const xTicks = [
    { x: x(0), label: first.d.slice(0, 7), anchor: 'start' },
    { x: x(mid), label: middle.d.slice(0, 7), anchor: 'middle' },
    { x: x(points.length - 1), label: last.d.slice(0, 7), anchor: 'end' },
  ]
  return { W, H, padL, padR, padB, padT, grid, xTicks, bestPath, basePath, areaPath }
})
</script>

<style scoped>
.pl-wrap { max-width: 1180px; }
.pl-up { color: var(--up) !important; }
.pl-down { color: var(--down) !important; }
.flat { color: var(--muted); }
.pl-card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px 12px; flex-wrap: wrap; margin-bottom: 8px; }
.pl-card-head h3 { margin: 0; }
.pl-config h3 { margin: 0; }
.pl-form-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px 10px; }
.pl-custom-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line); }
.pl-field { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; font-weight: 700; color: var(--muted); min-width: 0; }
.pl-field .tool-input, .pl-field .tool-select { width: 100%; max-width: none; min-width: 0; flex: none; box-sizing: border-box; }
.pl-hint { margin: 9px 0 6px; font-size: 11.5px; line-height: 1.65; color: var(--muted); }
.pl-hint b { color: var(--ink-2); }
.pl-pool { margin-top: 8px; padding-top: 9px; border-top: 1px dashed var(--line); }
.pl-pool-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.pl-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px; }
.pl-chip { display: inline-flex; align-items: center; gap: 5px; padding: 3px 7px; border-radius: 8px; border: 1px solid var(--line); background: var(--surface-2); font-size: 11.5px; color: var(--ink-2); }
.pl-chip span { color: var(--muted-2); font-size: 10.5px; }
.pl-chip button { border: none; background: transparent; color: var(--muted); cursor: pointer; font-size: 14px; line-height: 1; padding: 0 1px; }
.pl-chip button:hover { color: var(--status-danger); }
.pl-picker { margin-top: 8px; border: 1px solid var(--line); border-radius: 10px; padding: 8px; background: var(--surface-2); }
.pl-picker .tool-input { min-width: 0; flex: 1 1 180px; max-width: none; }
.pl-picker-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px; max-height: 260px; overflow-y: auto; padding-right: 2px; }
.pl-pick-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; text-align: left; padding: 7px 8px; border-radius: 8px; border: 1px solid var(--line-soft); background: var(--surface); color: var(--ink-2); cursor: pointer; font-family: inherit; min-width: 0; }
.pl-pick-item:hover:not(:disabled) { border-color: var(--brand); }
.pl-pick-item:disabled { opacity: .55; cursor: default; }
.pl-pick-item.on { opacity: 1; border-color: var(--brand); background: var(--brand-soft); }
.pl-pick-main { display: flex; flex-direction: column; min-width: 0; line-height: 1.35; }
.pl-pick-main b { font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pl-pick-main small { font-size: 10px; color: var(--muted-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pl-pick-side { display: flex; flex-direction: column; align-items: flex-end; font-size: 11px; font-weight: 800; white-space: nowrap; }
.pl-pick-side small { font-size: 9.5px; color: var(--brand); font-weight: 700; }
.pl-actions { display: flex; align-items: center; gap: 9px 12px; flex-wrap: wrap; margin-top: 10px; }
.pl-run-btn { min-width: 150px; }
.pl-error { color: var(--status-danger); font-size: 12px; font-weight: 700; }
.pl-stale { margin-top: 10px; padding: 8px 12px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--line); border-left: 3px solid #d97706; color: var(--ink-2); font-size: 12px; font-weight: 700; }
.pl-loading { margin-top: 11px; color: var(--muted); font-size: 12.5px; }
.pl-kpis { display: grid; grid-template-columns: 1.25fr 1fr 1fr 1fr; gap: 10px; margin-top: 11px; }
.pl-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 11px 13px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); min-width: 0; }
.pl-kpi .k { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; font-size: 11px; font-weight: 700; color: var(--muted); }
.pl-kpi .v { margin-top: 4px; font-size: 20px; font-weight: 800; line-height: 1.35; color: var(--ink); overflow-wrap: anywhere; }
.pl-kpi .v-sm { font-size: 14px; line-height: 1.5; }
.pl-kpi .n { margin-top: 3px; font-size: 11px; line-height: 1.55; color: var(--muted-2); }
.pl-kpi .n b { color: var(--ink-2); }
.pl-warn { margin: 9px 0 0; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--line); border-left: 3px solid #d97706; background: var(--surface); color: var(--ink-2); font-size: 11.5px; line-height: 1.65; }
.pl-warn.ok { border-left-color: var(--down); }
.pl-warn b { color: var(--ink); }
.pl-legend { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11px; color: var(--muted); }
.pl-legend span { display: inline-flex; align-items: center; gap: 4px; }
.pl-dot { display: inline-block; width: 16px; height: 2px; border-radius: 2px; }
.pl-dot.best { background: var(--brand); }
.pl-dot.base { background: #94a3b8; border-top: 1px dashed #94a3b8; }
.pl-chart-box { width: 100%; overflow: hidden; }
.pl-chart { display: block; width: 100%; height: auto; max-height: 300px; }
.pl-axis { font-size: 10px; fill: var(--muted-2); font-variant-numeric: tabular-nums; }
.pl-best-line { fill: none; stroke: var(--brand); stroke-width: 2.2; stroke-linejoin: round; stroke-linecap: round; }
.pl-base-line { fill: none; stroke: #94a3b8; stroke-width: 1.5; stroke-dasharray: 4 4; }
.pl-fold { margin-top: 9px; border: 1px solid var(--line); border-radius: 10px; padding: 9px 10px; background: var(--surface-2); }
.pl-fold > summary { cursor: pointer; font-size: 12px; font-weight: 800; color: var(--ink-2); line-height: 1.5; }
.pl-fold > summary .tool-sub { font-weight: 500; margin-left: 4px; }
.pl-fold[open] > summary { margin-bottom: 8px; }
.pl-table-scroll { overflow-x: auto; overflow-y: auto; max-width: 100%; }
.pl-table { width: 100%; border-collapse: collapse; font-size: 11.5px; min-width: 760px; }
.pl-table th { background: var(--surface); color: var(--muted); font-weight: 700; text-align: left; padding: 6px 7px; border-bottom: 1px solid var(--line); white-space: nowrap; }
.pl-table td { padding: 6px 7px; border-bottom: 1px solid var(--line-soft); vertical-align: middle; color: var(--ink-2); }
.pl-table tr:last-child td { border-bottom: none; }
.pl-table tr.on td { background: var(--brand-soft); }
.pl-table .r { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.pl-table td b { color: var(--ink); }
.pl-alloc-table { min-width: 900px; }
.pl-ma { font-size: 11px; }
.pl-guide { margin-top: 11px; border-left: 3px solid var(--brand); }
.pl-guide-list { margin: 7px 0 0; padding-left: 20px; display: grid; gap: 6px; font-size: 12px; line-height: 1.7; color: var(--ink-2); }
.pl-guide-list li::marker { color: var(--brand); font-weight: 800; }
.pl-trade-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 2px 0 9px; }
.pl-trade-tools .tool-select { width: auto; min-width: 132px; max-width: 220px; }
.pl-export-btn { white-space: nowrap; }
.pl-trade-count { margin-left: auto; }
.pl-pager { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: 9px; }
.pl-pager .tool-btn { min-width: 76px; padding: 5px 10px; }
.pl-notes { margin: 6px 0 0; padding-left: 18px; font-size: 11.5px; line-height: 1.75; color: var(--muted); }
.pl-side { display: inline-block; padding: 1px 6px; border-radius: 5px; font-size: 10.5px; font-weight: 800; white-space: nowrap; }
.pl-side.buy { background: rgba(220, 38, 38, .15); color: var(--up); }
.pl-side.sell { background: rgba(22, 163, 74, .15); color: var(--down); }
.pl-review-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); gap: 10px; margin-top: 10px; }
.pl-review-card { margin: 0; min-width: 0; }
.pl-risk-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; margin: 9px 0; }
.pl-risk-kpis div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px; padding: 7px 8px; min-width: 0; }
.pl-risk-kpis span { display: block; color: var(--muted); font-size: 10.5px; font-weight: 700; margin-bottom: 3px; }
.pl-risk-kpis b { font-size: 13px; }
.pl-risk-line { display: flex; gap: 8px; align-items: center; justify-content: space-between; font-size: 11.5px; color: var(--ink-2); margin: 5px 0; }
.pl-risk-line b { color: var(--ink); min-width: 0; }
.pl-industry-list { display: grid; gap: 5px; margin: 9px 0; }
.pl-industry-row { display: grid; grid-template-columns: 92px minmax(0, 1fr) 52px; gap: 7px; align-items: center; font-size: 11px; color: var(--muted-2); }
.pl-bar { height: 7px; border-radius: 999px; background: var(--surface-2); overflow: hidden; }
.pl-bar i { display: block; height: 100%; border-radius: inherit; background: var(--brand); opacity: .72; }
.pl-warn-list { margin: 8px 0 0; padding-left: 18px; display: grid; gap: 4px; color: var(--ink-2); font-size: 11.5px; line-height: 1.6; }
.pl-trade-summary { display: flex; flex-wrap: wrap; gap: 7px 14px; padding: 8px 10px; margin: 0 0 9px; border: 1px solid var(--line-soft); border-radius: 9px; background: var(--surface-2); font-size: 11.5px; color: var(--muted); }
.pl-trade-summary b { color: var(--ink); margin-left: 3px; }
.pl-date-presets { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; }
.pl-kline-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 8px; }
.pl-kline-tab { display: inline-flex; align-items: center; gap: 6px; padding: 6px 11px; border-radius: 9px; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2); font-size: 12px; cursor: pointer; }
.pl-kline-tab.on { border-color: var(--brand); background: var(--brand-soft, rgba(37, 99, 235, .1)); color: var(--ink); }
.pl-kline-tab small { font-size: 11px; color: var(--muted); }
.pl-dot.k-build { background: #dc2626; }
.pl-dot.k-tbuy { background: #2563eb; }
.pl-dot.k-tsell { background: #16a34a; }
.pl-zone-box { margin-top: 10px; padding: 10px 12px; border: 1px dashed var(--line); border-radius: 10px; background: var(--surface-2); }
.pl-zone-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 8px; }
.pl-zone-row { display: grid; grid-template-columns: 1fr 90px 90px; gap: 6px; align-items: center; background: var(--surface); border: 1px solid var(--line-soft); border-radius: 8px; padding: 6px 8px; font-size: 11.5px; }
.pl-zone-row label { display: grid; gap: 2px; font-size: 10.5px; color: var(--muted); }
.pl-zone-row .tool-input { padding: 4px 6px; font-size: 12px; width: 100%; }
.pl-zone-name small { color: var(--muted); display: block; font-size: 10.5px; }
@media (max-width: 980px) {
  .pl-form-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .pl-custom-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .pl-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .pl-review-grid { grid-template-columns: 1fr; }
  .pl-risk-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .pl-picker-list { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 620px) {
  .pl-form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .pl-custom-grid { grid-template-columns: 1fr 1fr; }
  .pl-kpis { grid-template-columns: 1fr 1fr; gap: 8px; }
  .pl-kpi .v { font-size: 17px; }
  .pl-kpi .v-sm { font-size: 13px; }
  .pl-picker-list { grid-template-columns: 1fr; max-height: 300px; }
  .pl-chart { min-height: 180px; }
}
@media (max-width: 430px) {
  .pl-kpis, .pl-risk-kpis { grid-template-columns: 1fr; }
  .pl-industry-row { grid-template-columns: 76px minmax(0, 1fr) 48px; }
}
</style>