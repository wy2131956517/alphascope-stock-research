<template>
  <main class="rt-wrap">
    <section class="rt-hero">
      <div class="rt-hero-main">
        <div>
          <h1>量化交易台 <span class="rt-accounts-pill">{{ accountViews.length }} 套策略账户</span></h1>
          <p class="tool-lead">
            实时行情直连浏览器，按最新价重算账户权益、持仓盈亏与委托盯市；所有账户均为虚拟资金模拟盘，不连接券商。
          </p>
        </div>
        <div class="rt-hero-actions">
          <button type="button" class="tool-btn sm" :disabled="refreshing" @click="manualRefresh">
            {{ refreshing ? '刷新中…' : '立即刷新' }}
          </button>
          <a class="tool-btn sm" :href="paperTradingHref">纸面交易与回测 →</a>
        </div>
      </div>
      <div class="rt-ticker-strip">
        <span class="rt-live-pill" :class="{ on: connected && !isHolidayLike, warn: Boolean(quoteError) }">
          <i />{{ connectionLabel }}
        </span>
        <span class="rt-ticker-item">
          <span class="muted">交易阶段</span>
          <b>{{ displayPhase }}</b>
        </span>
        <span class="rt-ticker-item">
          <span class="muted">沪深300ETF</span>
          <b class="num">{{ fmtPrice(bench.price) }}</b>
          <b class="num" :class="clsOf(bench.pct)">{{ fmtPct(bench.pct) }}</b>
        </span>
        <span class="rt-ticker-item">
          <span class="muted">行情时间</span>
          <b class="num">{{ lastQuoteLabel }}</b>
        </span>
        <span class="rt-ticker-item rt-clock">
          <span class="muted">北京时间</span>
          <b class="num">{{ clock.time }}</b>
        </span>
      </div>
      <div v-if="staleSession && !isHolidayLike" class="rt-warn">
        账户快照交易日为 <b>{{ sessionDate || '—' }}</b>，实时行情为 {{ liveDate || '—' }}：当前权益和今日盈亏按「快照权益 + 最新价」实时推算，
        今日成交与委托以快照为准，下一次自动刷新后同步。
      </div>
      <div v-else-if="data?.last_error || quoteError" class="rt-warn">
        {{ quoteError || data?.last_error }}（页面已保留快照价，自动恢复后实时刷新）
      </div>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载实时交易台快照…</p>
    <div v-else-if="error && !data" class="tool-error">
      实时交易台快照暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="manualRefresh">重试</button>
    </div>

    <template v-else-if="data">
      <!-- 顶部核心指标，全部按实时行情重算 -->
      <div class="rt-kpis">
        <div class="rt-kpi">
          <div class="k">总权益 <span class="rt-kpi-tag">实时</span></div>
          <div class="v num">{{ fmtMoney(totals.equity) }}</div>
          <div class="n">可用现金 {{ fmtBig(totals.cash) }} · 持仓市值 {{ fmtBig(totals.marketValue) }}</div>
        </div>
        <div class="rt-kpi">
          <div class="k">今日盈亏</div>
          <div class="v num" :class="clsOf(totals.dayPnl)">
            {{ fmtSignedMoney(totals.dayPnl) }}
            <small>{{ fmtPct(totals.dayPct) }}</small>
          </div>
          <div class="n">基准 {{ useStaleBaseline ? '快照权益' : '日初权益' }} {{ fmtBig(totals.baseline) }}</div>
        </div>
        <div class="rt-kpi">
          <div class="k">累计盈亏</div>
          <div class="v num" :class="clsOf(totals.totalPnl)">
            {{ fmtSignedMoney(totals.totalPnl) }}
            <small>{{ fmtPct(totals.totalPct) }}</small>
          </div>
          <div class="n">初始资金 {{ fmtBig(totals.initial) }} · {{ accountViews.length }} 套账户各 100 万</div>
        </div>
        <div class="rt-kpi">
          <div class="k">持仓 / 委托 / 成交</div>
          <div class="v num">{{ totals.positionsCount }} <small>只</small> / {{ totals.ordersToday }} <small>单</small> / {{ totals.tradesToday }} <small>笔</small></div>
          <div class="n">去重持仓标的 {{ totals.positionsCount }} 只 · 当前快照日 {{ sessionDate || '—' }}</div>
        </div>
      </div>

      <!-- 一级页签 -->
      <div class="rt-tabs" role="tablist" aria-label="交易台模块">
        <button type="button" :class="{ on: tab === 'overview' }" @click="tab = 'overview'">总览</button>
        <button type="button" :class="{ on: tab === 'accounts' }" @click="tab = 'accounts'">
          策略账户 <span>{{ visibleAccountCount }}</span>
        </button>
        <button type="button" :class="{ on: tab === 'holdings' }" @click="tab = 'holdings'">
          持仓 <span>{{ mergedHoldings.length }}</span>
        </button>
        <button type="button" :class="{ on: tab === 'orders' }" @click="tab = 'orders'">
          委托 <span>{{ totalOrders }}</span>
        </button>
        <button type="button" :class="{ on: tab === 'trades' }" @click="tab = 'trades'">
          成交 <span>{{ tradeSource.length }}</span>
        </button>
      </div>

      <!-- 总览 -->
      <template v-if="tab === 'overview'">
        <div class="rt-overview-grid">
          <div class="rt-col-main">
            <section class="tool-card rt-card">
              <div class="rt-card-head">
                <h3>日内总权益曲线 <span class="tool-sub">{{ intradayPoints.length }} 个点 · 实时追踪</span></h3>
                <div class="rt-chart-stats">
                  <span>最高 <b class="num">{{ fmtBig(chartStats.high) }}</b></span>
                  <span>最低 <b class="num">{{ fmtBig(chartStats.low) }}</b></span>
                  <span>相对日初 <b class="num" :class="clsOf(totals.dayPct)">{{ fmtPct(totals.dayPct) }}</b></span>
                </div>
              </div>
              <div class="rt-chart">
                <svg :viewBox="`0 0 ${RT_W} ${RT_H}`" preserveAspectRatio="none" role="img" aria-label="日内权益曲线">
                  <defs>
                    <linearGradient id="rt-eq-grad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stop-color="#2563eb" stop-opacity=".18" />
                      <stop offset="100%" stop-color="#2563eb" stop-opacity="0" />
                    </linearGradient>
                  </defs>
                  <line v-for="g in rtChart.grid" :key="g.y" :x1="RT_PAD_L" :x2="RT_W - RT_PAD_R" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" />
                  <text v-for="g in rtChart.grid" :key="`t${g.y}`" :x="RT_PAD_L - 6" :y="g.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ g.label }}</text>
                  <line v-if="rtChart.baseY != null" :x1="RT_PAD_L" :x2="RT_W - RT_PAD_R" :y1="rtChart.baseY" :y2="rtChart.baseY" stroke="var(--muted-2)" stroke-dasharray="4 4" />
                  <path v-if="rtChart.area" :d="rtChart.area" fill="url(#rt-eq-grad)" />
                  <path v-if="rtChart.line" :d="rtChart.line" fill="none" stroke="#2563eb" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
                  <circle v-if="rtChart.last" :cx="rtChart.last.x" :cy="rtChart.last.y" r="3.5" fill="#2563eb" stroke="#fff" stroke-width="1.8" />
                </svg>
                <div v-if="intradayPoints.length < 2" class="rt-chart-empty">
                  {{ intradayPoints.length ? '已接入实时权益点，等待下一个行情点…' : '开盘后自动累积分时权益点，并叠加浏览器实时盯市点' }}
                </div>
              </div>
              <div class="rt-chart-foot">
                <span>{{ intradayPoints[0]?.t || '—' }}</span>
                <span class="muted">{{ dayClosed ? '今日已收盘' : '实时更新' }}</span>
                <span>{{ intradayPoints[intradayPoints.length - 1]?.t || '—' }}</span>
              </div>
            </section>

            <section class="tool-card rt-card">
              <div class="rt-card-head">
                <h3>重仓标的 <span class="tool-sub">点击查看五档盘口</span></h3>
                <button type="button" class="rt-text-btn" @click="tab = 'holdings'">全部持仓 ({{ mergedHoldings.length }}) →</button>
              </div>
              <div class="rt-scroll">
                <table class="tool-table rt-table">
                  <thead>
                    <tr><th>标的</th><th class="r">现价</th><th class="r">涨跌幅</th><th class="r">合并市值</th><th class="r">今日盈亏</th><th class="r">持有策略</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="p in topHoldings" :key="p.code" class="rt-click-row" @click="openStock(p.code, p.name, p.price, p.prev_close, p.chg_pct)">
                      <td><b>{{ p.name }}</b><div class="tool-sub num">{{ p.code }}</div></td>
                      <td class="r num"><span :class="[clsOf(p.chg_pct), flashClass(p.tc)]">{{ fmtPrice(p.price) }}</span></td>
                      <td class="r num" :class="clsOf(p.chg_pct)">{{ fmtPct(p.chg_pct) }}</td>
                      <td class="r num"><b>{{ fmtBig(p.market_value) }}</b></td>
                      <td class="r num" :class="clsOf(p.today_pnl)">{{ fmtSignedBig(p.today_pnl) }}</td>
                      <td class="r num">{{ p.strategy_count }} 套</td>
                    </tr>
                    <tr v-if="!topHoldings.length"><td colspan="6" class="tool-empty">当前没有持仓，等待开盘信号成交</td></tr>
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          <aside class="rt-col-side">
            <section class="tool-card rt-card">
              <div class="rt-card-head">
                <h3>今日账户排行</h3>
                <button type="button" class="rt-text-btn" @click="tab = 'accounts'">管理账户 →</button>
              </div>
              <div class="rt-rank-list">
                <button
                  v-for="(a, i) in topAccounts"
                  :key="a.id"
                  type="button"
                  class="rt-rank-row"
                  @click="openAccount(a.id)"
                >
                  <span class="rt-rank-no num">{{ i + 1 }}</span>
                  <span class="rt-rank-dot" :style="{ background: a.color }" />
                  <span class="rt-rank-name">
                    <b>{{ a.displayName }}</b>
                    <small>{{ a.position_count }} 只持仓 · {{ prefOf(a.id).pinned ? '已置顶' : a.group }}</small>
                  </span>
                  <span class="rt-rank-val num">
                    <b :class="clsOf(a.day_pct)">{{ fmtPct(a.day_pct) }}</b>
                    <small :class="clsOf(a.day_pnl)">{{ fmtSignedBig(a.day_pnl) }}</small>
                  </span>
                </button>
                <div v-if="!topAccounts.length" class="tool-empty">暂无账户</div>
              </div>
            </section>

            <section class="tool-card rt-card">
              <div class="rt-card-head">
                <h3>策略分组</h3>
                <span class="tool-sub">{{ groupSummary.length }} 组</span>
              </div>
              <button
                v-for="g in groupSummary"
                :key="g.name"
                type="button"
                class="rt-group-row"
                @click="jumpToGroup(g.name)"
              >
                <span class="rt-group-name">{{ g.name }} <small>{{ g.count }} 套</small></span>
                <span class="rt-group-nums num">
                  <b>{{ fmtBig(g.equity) }}</b>
                  <small :class="clsOf(g.dayPct)">{{ fmtPct(g.dayPct) }}</small>
                </span>
              </button>
            </section>

            <section class="tool-card rt-card">
              <div class="rt-card-head">
                <h3>最新委托</h3>
                <button type="button" class="rt-text-btn" @click="tab = 'orders'">全部 →</button>
              </div>
              <div class="rt-latest-orders">
                <button
                  v-for="(o, i) in recentOrders"
                  :key="o.order_id || i"
                  type="button"
                  class="rt-order-mini"
                  @click="openStock(o.code, o.name, Number(o.fill_price || o.price_hint || 0), Number(o.fill_price || o.price_hint || 0))"
                >
                  <span class="tool-tag" :class="o.side === 'BUY' ? 'bad' : 'ok'">{{ o.side === 'BUY' ? '买' : '卖' }}</span>
                  <span class="rt-order-mini-name"><b>{{ o.name }}</b><small>{{ o.sname }} · {{ o.time }}</small></span>
                  <span class="tool-tag" :class="o.status === 'FILLED' ? 'ok' : o.status === 'SKIPPED' ? 'warn' : 'brand'">{{ statusLabel(o.status) }}</span>
                </button>
                <div v-if="!recentOrders.length" class="tool-empty">暂无委托</div>
              </div>
            </section>
          </aside>
        </div>
      </template>

      <!-- 策略账户管理 -->
      <template v-else-if="tab === 'accounts'">
        <section class="tool-card rt-card">
          <div class="rt-card-head">
            <h3>策略分组概览</h3>
            <span class="tool-sub">点击分组快速筛选账户</span>
          </div>
          <div class="rt-group-cards">
            <button
              v-for="g in groupSummary"
              :key="g.name"
              type="button"
              class="rt-group-card"
              :class="{ on: accountGroup === g.name }"
              @click="accountGroup = accountGroup === g.name ? '' : g.name"
            >
              <span class="rt-group-card-name">{{ g.name }}</span>
              <b class="num">{{ fmtBig(g.equity) }}</b>
              <small class="num" :class="clsOf(g.dayPct)">{{ g.count }} 套 · 今日 {{ fmtPct(g.dayPct) }}</small>
            </button>
          </div>

          <div class="tool-ctl rt-account-ctl">
            <input v-model="accountQ" class="tool-input" type="search" placeholder="搜索账户名、别名、分组、策略规则或持仓代码" />
            <select v-model="accountGroup" class="tool-select">
              <option value="">全部分组</option>
              <option v-for="g in groupNames" :key="g" :value="g">{{ g }}</option>
            </select>
            <select v-model="accountFilter" class="tool-select">
              <option value="all">全部账户</option>
              <option value="pinned">★ 置顶关注</option>
              <option value="holding">有持仓</option>
              <option value="active">今日有委托</option>
              <option value="gain">今日上涨</option>
              <option value="loss">今日下跌</option>
              <option value="hidden">已隐藏 ({{ hiddenCount }})</option>
            </select>
            <select v-model="accountSort" class="tool-select">
              <option value="equity">按权益排序</option>
              <option value="day">按今日盈亏%排序</option>
              <option value="total">按累计收益%排序</option>
              <option value="positions">按持仓数排序</option>
              <option value="name">按名称排序</option>
            </select>
            <span class="tool-cnt">命中 <b>{{ filteredAccounts.length }}</b> / {{ accountViews.length }} 套</span>
          </div>
          <p class="rt-pref-hint">
            账户管理：点击任意账户查看持仓、今日委托与策略规则；可置顶关注、设置本地别名/备注、隐藏不关注的策略。个性化设置仅保存在本机浏览器，不修改模拟盘数据。
            <button v-if="hasAnyPref" type="button" class="rt-text-btn" @click="resetPrefs">清空本地设置</button>
          </p>

          <div class="rt-scroll">
            <table class="tool-table rt-table rt-account-table">
              <thead>
                <tr>
                  <th>置顶</th><th>策略账户</th><th class="r">实时权益</th><th class="r">今日盈亏</th>
                  <th class="r">累计收益</th><th class="r">仓位</th><th class="r">持仓</th><th class="r">今日委托</th><th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in pagedAccounts" :key="a.id" class="rt-click-row" :class="{ 'rt-row-hidden': prefOf(a.id).hidden }" @click="openAccount(a.id)">
                  <td @click.stop>
                    <button type="button" class="rt-star" :class="{ on: prefOf(a.id).pinned }" :title="prefOf(a.id).pinned ? '取消置顶' : '置顶关注'" @click="togglePin(a.id)">★</button>
                  </td>
                  <td>
                    <div class="rt-acc-cell">
                      <span class="rt-acc-dot" :style="{ background: a.color }" />
                      <div>
                        <div class="rt-acc-name">
                          <b>{{ a.displayName }}</b>
                          <span v-if="a.alias" class="tool-sub">（{{ a.name }}）</span>
                          <span v-if="a.note" class="rt-note-dot" title="有本地备注">备注</span>
                          <span v-if="prefOf(a.id).hidden" class="tool-tag">已隐藏</span>
                        </div>
                        <div class="tool-sub">{{ a.group }} · {{ a.tag || a.horizon_label }}</div>
                      </div>
                    </div>
                  </td>
                  <td class="r num"><b>{{ fmtBig(a.equity) }}</b><div class="tool-sub">现金 {{ fmtPct(a.cash_ratio, 1, false) }}</div></td>
                  <td class="r num" :class="clsOf(a.day_pnl)">
                    {{ fmtSignedBig(a.day_pnl) }}
                    <div class="tool-sub" :class="clsOf(a.day_pct)">{{ fmtPct(a.day_pct) }}</div>
                  </td>
                  <td class="r num" :class="clsOf(a.total_pnl)">
                    {{ fmtSignedBig(a.total_pnl) }}
                    <div class="tool-sub" :class="clsOf(a.total_pct)">{{ fmtPct(a.total_pct) }}</div>
                  </td>
                  <td class="r num">{{ fmtPct(a.position_ratio, 1, false) }}</td>
                  <td class="r num">{{ a.position_count }}</td>
                  <td class="r num">{{ a.orders_today }} <span class="tool-sub">/ {{ a.trades_today }} 成</span></td>
                  <td @click.stop>
                    <button type="button" class="tool-btn sm" @click="openAccount(a.id)">详情</button>
                    <button type="button" class="rt-link-btn" @click="toggleHidden(a.id)">{{ prefOf(a.id).hidden ? '恢复' : '隐藏' }}</button>
                  </td>
                </tr>
                <tr v-if="!pagedAccounts.length">
                  <td colspan="9" class="tool-empty">没有符合条件的策略账户</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="accountPage <= 1" @click="accountPage -= 1">上一页</button>
            <span class="num">第 {{ accountPage }} / {{ accountPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="accountPage >= accountPages" @click="accountPage += 1">下一页</button>
            <span>每页 {{ ACCOUNT_PAGE_SIZE }} 套</span>
          </div>
        </section>
      </template>

      <!-- 合并持仓 -->
      <template v-else-if="tab === 'holdings'">
        <section class="tool-card rt-card">
          <div class="tool-ctl">
            <input v-model="holdingQ" class="tool-input" type="search" placeholder="搜索代码、名称或持有策略" />
            <select v-model="holdingSid" class="tool-select">
              <option value="">全部策略账户</option>
              <option v-for="a in accountViews" :key="a.id" :value="a.id">{{ a.displayName }}（{{ a.position_count }}）</option>
            </select>
            <select v-model="holdingSort" class="tool-select">
              <option value="mv">按市值排序</option>
              <option value="today">按今日盈亏排序</option>
              <option value="chg">按涨跌幅排序</option>
              <option value="pnl">按累计盈亏排序</option>
              <option value="pct">按累计盈亏%排序</option>
            </select>
            <span class="tool-cnt">命中 <b>{{ filteredHoldings.length }}</b> 只 · 点击行看实时盘口</span>
          </div>
          <div class="rt-scroll" style="max-height:600px">
            <table class="tool-table rt-table">
              <thead>
                <tr>
                  <th>标的</th><th class="r">现价（实时）</th><th class="r">涨跌幅</th><th class="r">今开 / 最高 / 最低</th>
                  <th class="r">合并股数</th><th class="r">加权成本</th><th class="r">市值</th><th class="r">今日盈亏</th><th class="r">累计盈亏</th><th>持有策略</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="p in pagedHoldings" :key="p.code" class="rt-click-row" @click="openStock(p.code, p.name, p.price, p.prev_close, p.chg_pct)">
                  <td><b>{{ p.name }}</b><div class="tool-sub num">{{ p.code }}</div></td>
                  <td class="r num"><b :class="[clsOf(p.chg_pct), flashClass(p.tc)]">{{ fmtPrice(p.price) }}</b></td>
                  <td class="r num" :class="clsOf(p.chg_pct)">{{ fmtPct(p.chg_pct) }}</td>
                  <td class="r num tool-sub">{{ quoteOpen(p.tc) }} / {{ quoteHigh(p.tc) }} / {{ quoteLow(p.tc) }}</td>
                  <td class="r num">{{ fmtInt(p.shares) }}</td>
                  <td class="r num">{{ fmtPrice(p.cost_price) }}</td>
                  <td class="r num"><b>{{ fmtMoney(p.market_value, 0) }}</b></td>
                  <td class="r num" :class="clsOf(p.today_pnl)">{{ fmtSignedMoney(p.today_pnl, 0) }}</td>
                  <td class="r num" :class="clsOf(p.pnl)">
                    {{ fmtSignedMoney(p.pnl, 0) }}
                    <div class="tool-sub">{{ fmtPct(p.pnl_pct) }}</div>
                  </td>
                  <td>
                    <div class="rt-holder-chips">
                      <span v-for="h in p.strategies.slice(0, 2)" :key="h.id" class="rt-holder-chip" :style="{ borderColor: h.color }">{{ h.name }}</span>
                      <span v-if="p.strategies.length > 2" class="tool-sub">+{{ p.strategies.length - 2 }}</span>
                    </div>
                  </td>
                </tr>
                <tr v-if="!pagedHoldings.length"><td colspan="10" class="tool-empty">没有符合条件的持仓</td></tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="holdingPage <= 1" @click="holdingPage -= 1">上一页</button>
            <span class="num">第 {{ holdingPage }} / {{ holdingPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="holdingPage >= holdingPages" @click="holdingPage += 1">下一页</button>
            <span>每页 {{ PAGE_SIZE }} 条</span>
          </div>
        </section>
      </template>

      <!-- 委托 -->
      <template v-else-if="tab === 'orders'">
        <section class="tool-card rt-card">
          <div class="tool-ctl">
            <input v-model="orderQ" class="tool-input" type="search" placeholder="搜索代码、名称、策略或委托原因" />
            <select v-model="orderSid" class="tool-select">
              <option value="">全部策略账户</option>
              <option v-for="a in accountViews" :key="a.id" :value="a.id">{{ a.displayName }}</option>
            </select>
            <select v-model="orderSide" class="tool-select"><option value="">全部方向</option><option value="BUY">买入</option><option value="SELL">卖出</option></select>
            <select v-model="orderStatus" class="tool-select">
              <option value="">全部状态</option><option value="FILLED">已成交</option><option value="SKIPPED">已跳过</option><option value="PENDING">待成交</option>
            </select>
            <span class="tool-cnt">命中 <b>{{ filteredOrders.length }}</b> / {{ data.orders.length }} 笔</span>
          </div>
          <div class="rt-scroll" style="max-height:600px">
            <table class="tool-table rt-table">
              <thead>
                <tr>
                  <th>时间 / 信号日</th><th>策略账户</th><th>方向</th><th>标的</th><th class="r">委托</th>
                  <th class="r">成交价 × 股数</th><th class="r">金额 / 费用</th><th>状态</th><th class="r">现价 / 浮动</th><th>原因 / 跳过</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(o, i) in pagedOrders" :key="o.order_id || i">
                  <td class="num">
                    <div>{{ o.time }}</div>
                    <div class="tool-sub">{{ o.date }} · 信号 {{ o.signal_date || '—' }}</div>
                  </td>
                  <td>
                    <button type="button" class="rt-link-btn" @click="openAccount(o.sid)">{{ accountName(o.sid, o.sname) }}</button>
                  </td>
                  <td><span class="tool-tag" :class="o.side === 'BUY' ? 'bad' : 'ok'">{{ o.side === 'BUY' ? '买入' : '卖出' }}</span></td>
                  <td>
                    <button type="button" class="rt-stock-link" @click="openStock(o.code, o.name)"><b>{{ o.name }}</b></button>
                    <div class="tool-sub num">{{ o.code }}</div>
                  </td>
                  <td class="r num">
                    {{ o.order_amount != null ? fmtBig(o.order_amount) : (o.order_shares ? `${fmtInt(o.order_shares)} 股` : '—') }}
                    <div v-if="o.price_hint" class="tool-sub">提示 {{ fmtPrice(o.price_hint) }}</div>
                  </td>
                  <td class="r num">
                    {{ o.fill_price != null ? fmtPrice(o.fill_price) : '—' }}
                    <div class="tool-sub">{{ o.fill_shares ? `${fmtInt(o.fill_shares)} 股` : '—' }}</div>
                  </td>
                  <td class="r num">
                    {{ o.amount ? fmtMoney(o.amount, 0) : '—' }}
                    <div class="tool-sub">费 {{ o.fee != null ? fmtNum(o.fee) : '—' }}</div>
                  </td>
                  <td>
                    <span class="tool-tag" :class="o.status === 'FILLED' ? 'ok' : o.status === 'SKIPPED' ? 'warn' : 'brand'">{{ statusLabel(o.status) }}</span>
                    <div v-if="o.status === 'FILLED' && o.side === 'SELL' && o.pnl != null" class="tool-sub num" :class="clsOf(o.pnl)">
                      {{ fmtSignedMoney(o.pnl, 0) }}（{{ fmtPct(o.pnl_pct) }}）
                    </div>
                  </td>
                  <td class="r num">
                    <span :class="[clsOf(orderLivePct(o)), flashClass(tcOf(o.code))]">{{ fmtPrice(orderLivePrice(o)) }}</span>
                    <div v-if="orderLivePct(o) != null" class="tool-sub" :class="clsOf(orderLivePct(o))">{{ fmtPct(orderLivePct(o)) }}</div>
                  </td>
                  <td class="tool-sub" style="max-width:220px">{{ o.status === 'SKIPPED' ? (o.skip_reason || '—') : (o.reason || '—') }}</td>
                </tr>
                <tr v-if="!pagedOrders.length"><td colspan="10" class="tool-empty">没有符合条件的委托</td></tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="orderPage <= 1" @click="orderPage -= 1">上一页</button>
            <span class="num">第 {{ orderPage }} / {{ orderPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="orderPage >= orderPages" @click="orderPage += 1">下一页</button>
            <span>每页 {{ PAGE_SIZE }} 笔</span>
          </div>
        </section>
      </template>

      <!-- 成交 -->
      <template v-else>
        <section class="tool-card rt-card">
          <div class="tool-ctl">
            <input v-model="tradeQ" class="tool-input" type="search" placeholder="搜索代码、名称、策略或成交原因" />
            <select v-model="tradeSid" class="tool-select">
              <option value="">全部策略账户</option>
              <option v-for="a in accountViews" :key="a.id" :value="a.id">{{ a.displayName }}</option>
            </select>
            <select v-model="tradeSide" class="tool-select"><option value="">全部方向</option><option value="BUY">买入</option><option value="SELL">卖出</option></select>
            <span class="tool-cnt">命中 <b>{{ filteredTrades.length }}</b> / {{ tradeSource.length }} 笔</span>
          </div>
          <div class="rt-scroll" style="max-height:600px">
            <table class="tool-table rt-table">
              <thead>
                <tr>
                  <th>成交时间</th><th>策略账户</th><th>方向</th><th>标的</th><th class="r">成交价</th>
                  <th class="r">股数</th><th class="r">成交额</th><th class="r">费用</th><th class="r">已实现盈亏</th><th class="r">现价 / 相对成交</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(t, i) in pagedTrades" :key="t.trade_id || i">
                  <td class="num"><div>{{ t.time }}</div><div class="tool-sub">{{ t.date }} · 信号 {{ t.signal_date || '—' }}</div></td>
                  <td><button type="button" class="rt-link-btn" @click="openAccount(t.sid)">{{ accountName(t.sid, t.sname) }}</button></td>
                  <td><span class="tool-tag" :class="t.side === 'BUY' ? 'bad' : 'ok'">{{ t.side === 'BUY' ? '买入' : '卖出' }}</span></td>
                  <td><button type="button" class="rt-stock-link" @click="openStock(t.code, t.name)"><b>{{ t.name }}</b></button><div class="tool-sub num">{{ t.code }}</div></td>
                  <td class="r num">{{ fmtPrice(t.price) }}</td>
                  <td class="r num">{{ fmtInt(t.shares) }}</td>
                  <td class="r num">{{ fmtMoney(t.amount, 0) }}</td>
                  <td class="r num">{{ t.fee != null ? fmtNum(t.fee) : '—' }}</td>
                  <td class="r num" :class="clsOf(t.pnl)">
                    {{ t.pnl != null ? fmtSignedMoney(t.pnl, 0) : '—' }}
                    <div v-if="t.pnl_pct != null" class="tool-sub">{{ fmtPct(t.pnl_pct) }}</div>
                  </td>
                  <td class="r num">
                    <span :class="[clsOf(tradeVsFill(t)), flashClass(tcOf(t.code))]">{{ fmtPrice(orderLivePrice(t)) }}</span>
                    <div v-if="tradeVsFill(t) != null" class="tool-sub" :class="clsOf(tradeVsFill(t))">{{ fmtPct(tradeVsFill(t)) }}</div>
                  </td>
                </tr>
                <tr v-if="!pagedTrades.length"><td colspan="10" class="tool-empty">没有符合条件的成交记录</td></tr>
              </tbody>
            </table>
          </div>
          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="tradePage <= 1" @click="tradePage -= 1">上一页</button>
            <span class="num">第 {{ tradePage }} / {{ tradePages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="tradePage >= tradePages" @click="tradePage += 1">下一页</button>
            <span>每页 {{ PAGE_SIZE }} 笔</span>
          </div>
        </section>
      </template>

      <p class="tool-foot">
        实时行情来自腾讯公开行情接口（浏览器端 JSONP，交易时段 5 秒刷新，休市自动降频）；账户成交与委托由交易日定时任务写入静态快照，
        页面自动叠加最新价重算权益。模拟盘不构成投资建议。
      </p>
    </template>

    <RealtimeAccountDrawer
      v-if="selectedAccount"
      :account="selectedAccount"
      :pinned="Boolean(prefOf(selectedAccount.id).pinned)"
      :hidden="Boolean(prefOf(selectedAccount.id).hidden)"
      :note="selectedAccount.note"
      :today="today"
      :quotes="quotes"
      :flash="flash"
      @close="selectedAccountId = null"
      @toggle-pin="togglePin"
      @toggle-hidden="toggleHidden"
      @open-stock="handleDrawerStock"
      @update-pref="updatePref"
    />
    <RealtimeStockDrawer
      v-if="selectedStock"
      :code="selectedStock.code"
      :name="selectedStock.name"
      :quote="selectedQuote"
      :fallback-price="selectedStock.price"
      :prev-close="selectedStock.prev_close"
      :fallback-pct="selectedStock.pct"
      :holders="selectedHolders"
      @close="selectedStock = null"
      @open-account="handleStockAccount"
    />
  </main>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type {
  AccountView, LiveQuote, PositionView, RealtimeOrder, RealtimePaperPayload, RealtimeTrade, StockFallback,
} from '~/types/realtime'
import {
  cnClock, isTradingPhase, pollIntervalFor, tcOf, useLiveQuotes, useMarketClock,
} from '~/composables/useLiveQuotes'
import {
  clsOf, fmtBig, fmtInt, fmtMoney, fmtNum, fmtPct, fmtPrice, fmtSignedBig, fmtSignedMoney, statusLabel,
} from '~/utils/quant'

useHead({ title: '量化交易台 · AlphaScope' })

const PAGE_SIZE = 20
const ACCOUNT_PAGE_SIZE = 12
const PREFS_KEY = 'alphascope:realtime-account-prefs:v1'

interface AccountPref { pinned?: boolean; alias?: string; note?: string; hidden?: boolean }
interface HoldingStrategy { id: string; name: string; color: string; shares: number }
interface HoldingView extends PositionView {
  strategy_count: number
  strategies: HoldingStrategy[]
  open?: number
  high?: number
  low?: number
}
interface TradeView extends RealtimeTrade { source?: string }

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const baseUrl = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const paperTradingHref = `${baseUrl}paper-trading`

const { data, error, loading, reload } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: false })
const { quotes, loading: quoteLoading, connected, error: quoteError, lastFetchAt, fetchQuotes, dispose } = useLiveQuotes()
const { clock, phase } = useMarketClock()

// ---------- 本机账户偏好：置顶 / 别名 / 备注 / 隐藏 ----------
const prefs = ref<Record<string, AccountPref>>({})
function loadPrefs() {
  try {
    const raw = localStorage.getItem(PREFS_KEY)
    if (raw) prefs.value = JSON.parse(raw) || {}
  } catch {
    prefs.value = {}
  }
}
function persistPrefs() {
  try {
    localStorage.setItem(PREFS_KEY, JSON.stringify(prefs.value))
  } catch {
    /* 忽略无痕/禁用存储 */
  }
}
function prefOf(id: string): AccountPref {
  return prefs.value[id] || {}
}
function updatePref(id: string, patch: Partial<AccountPref>) {
  const cur = { ...prefOf(id), ...patch }
  if (!cur.alias) delete cur.alias
  if (!cur.note) delete cur.note
  if (!cur.pinned) delete cur.pinned
  if (!cur.hidden) delete cur.hidden
  const next = { ...prefs.value }
  if (Object.keys(cur).length) next[id] = cur
  else delete next[id]
  prefs.value = next
  persistPrefs()
}
function togglePin(id: string) {
  updatePref(id, { pinned: !prefOf(id).pinned })
}
function toggleHidden(id: string) {
  updatePref(id, { hidden: !prefOf(id).hidden })
}
function resetPrefs() {
  prefs.value = {}
  persistPrefs()
}
const hasAnyPref = computed(() => Object.keys(prefs.value).length > 0)
const hiddenCount = computed(() => Object.values(prefs.value).filter((p) => p?.hidden).length)

// ---------- 行情时钟与新鲜度 ----------
const nextPollAt = ref(0)
const nowMs = ref(Date.now())
const countdown = computed(() => Math.max(0, Math.ceil((nextPollAt.value - nowMs.value) / 1000)))
const refreshing = ref(false)
const sessionDate = computed(() => data.value?.session_date || '')
const today = computed(() => clock.value.date)
const staleSession = computed(() => Boolean(sessionDate.value) && sessionDate.value !== today.value)
const liveDate = computed(() => {
  let max = ''
  for (const q of Object.values(quotes.value)) if (q.date && q.date > max) max = q.date
  return max
})
const isHolidayLike = computed(() =>
  isTradingPhase(phase.value) && clock.value.minutes >= 9 * 60 + 35 && Boolean(liveDate.value) && liveDate.value !== today.value,
)
const displayPhase = computed(() => (isHolidayLike.value ? '休市' : phase.value))
const useStaleBaseline = computed(() => staleSession.value && liveDate.value === today.value && !isHolidayLike.value)

function validQuote(tc: string): LiveQuote | null {
  const q = quotes.value[tc]
  if (!q || !(q.price > 0)) return null
  if (q.date && q.date !== today.value && q.date !== sessionDate.value) return null
  return q
}

const connectionLabel = computed(() => {
  if (quoteError.value) return '行情连接失败 · 显示快照价'
  if (quoteLoading.value && !lastFetchAt.value) return '正在连接实时行情…'
  if (!connected.value) return '等待首次实时行情'
  if (isHolidayLike.value) return '休市 · 已连接行情'
  if (isTradingPhase(phase.value)) return `实时行情已连接 · 每 ${pollIntervalFor(phase.value) / 1000} 秒刷新 · ${countdown.value}s 后更新`
  return `实时行情已连接 · 休市每 ${pollIntervalFor(phase.value) / 1000} 秒刷新 · ${countdown.value}s 后更新`
})

// ---------- 实时账户、持仓与合计 ----------
const ordersForSession = computed(() => {
  const day = sessionDate.value
  const list = data.value?.orders || []
  return day ? list.filter((o) => o.date === day) : list
})
const tradesForSession = computed(() => {
  const day = sessionDate.value
  const src = data.value?.trades || []
  return day ? src.filter((t) => t.date === day) : src
})
const ordersTodayBySid = computed(() => {
  const map: Record<string, RealtimeOrder[]> = {}
  for (const o of ordersForSession.value) {
    if (!map[o.sid]) map[o.sid] = []
    map[o.sid]!.push(o)
  }
  return map
})
const tradesTodayBySid = computed(() => {
  const map: Record<string, RealtimeTrade[]> = {}
  for (const t of tradesForSession.value) {
    if (!map[t.sid]) map[t.sid] = []
    map[t.sid]!.push(t)
  }
  return map
})

const accountViews = computed<AccountView[]>(() => {
  const accounts = data.value?.accounts || {}
  return Object.entries(accounts).map(([id, acc]) => {
    const positions: PositionView[] = Object.entries(acc.positions || {}).map(([code, p]) => {
      const tc = tcOf(p.tc || code)
      const q = validQuote(tc)
      const shares = Number(p.shares || 0)
      const price = q ? q.price : Number(p.price || p.cost_price || 0)
      const prev = q && q.prev > 0 ? q.prev : Number(p.prev_close || p.price || price)
      const cost = Number(p.cost_price || 0)
      const marketValue = shares * price
      const pnl = (price - cost) * shares
      const todayPnl = (price - prev) * shares
      return {
        code,
        tc,
        name: q?.name || p.name || code,
        shares,
        available_shares: Number(p.available_shares || 0),
        cost_price: cost,
        price,
        prev_close: prev,
        market_value: marketValue,
        pnl,
        pnl_pct: cost > 0 ? (price / cost - 1) * 100 : 0,
        today_pnl: todayPnl,
        chg_pct: prev > 0 ? (price / prev - 1) * 100 : 0,
        live: Boolean(q),
      }
    }).filter((p) => p.shares > 0)
    const marketValue = positions.reduce((s, p) => s + p.market_value, 0)
    const cash = Number(acc.cash || 0)
    const equity = cash + marketValue
    const initial = Number(acc.initial || 1000000)
    const baseline = useStaleBaseline.value
      ? Number(acc.equity || acc.day_start_equity || equity)
      : Number(acc.day_start_equity || acc.equity || initial)
    const dayPnl = equity - baseline
    const totalPnl = equity - initial
    const pref = prefOf(id)
    const orders = (ordersTodayBySid.value[id] || []).slice().reverse()
    const trades = (tradesTodayBySid.value[id] || []).slice().reverse()
    return {
      id,
      name: acc.name || id,
      alias: pref.alias || '',
      displayName: pref.alias || acc.name || id,
      color: acc.color || '#2563eb',
      group: acc.group || '其他策略',
      horizon_label: acc.horizon_label || '',
      horizon: acc.horizon || '',
      kind: acc.kind || '',
      tag: acc.tag || '',
      rule: acc.rule || '',
      stop_rule: acc.stop_rule || '',
      regime_rule: acc.regime_rule || '',
      bias_note: acc.bias_note || '',
      rebalance_days: acc.rebalance_days,
      stop_loss: acc.stop_loss,
      cash,
      initial,
      day_start_equity: baseline,
      market_value: marketValue,
      equity,
      day_pnl: dayPnl,
      day_pct: baseline > 0 ? (dayPnl / baseline) * 100 : 0,
      total_pnl: totalPnl,
      total_pct: initial > 0 ? (totalPnl / initial) * 100 : 0,
      cash_ratio: equity > 0 ? (cash / equity) * 100 : 0,
      position_ratio: equity > 0 ? (marketValue / equity) * 100 : 0,
      positions: positions.sort((a, b) => b.market_value - a.market_value),
      position_count: positions.length,
      orders_today: orders.length,
      trades_today: trades.length,
      orders,
      trades,
      history: acc.history || [],
      last_signal_date: acc.last_signal_date || '',
      note: pref.note || '',
    }
  }).sort((a, b) => b.equity - a.equity)
})

const accountMap = computed(() => {
  const map: Record<string, AccountView> = {}
  for (const a of accountViews.value) map[a.id] = a
  return map
})

const totals = computed(() => {
  const list = accountViews.value
  const cash = list.reduce((s, a) => s + a.cash, 0)
  const marketValue = list.reduce((s, a) => s + a.market_value, 0)
  const equity = cash + marketValue
  const baseline = list.reduce((s, a) => s + a.day_start_equity, 0)
  const initial = list.reduce((s, a) => s + a.initial, 0)
  const dayPnl = equity - baseline
  const totalPnl = equity - initial
  const unique = new Set<string>()
  for (const a of list) for (const p of a.positions) unique.add(p.code)
  return {
    cash,
    marketValue,
    equity,
    baseline,
    initial,
    dayPnl,
    dayPct: baseline > 0 ? (dayPnl / baseline) * 100 : 0,
    totalPnl,
    totalPct: initial > 0 ? (totalPnl / initial) * 100 : 0,
    positionsCount: unique.size,
    ordersToday: ordersForSession.value.length,
    tradesToday: tradesForSession.value.length,
  }
})

const bench = computed(() => {
  const fallback = data.value?.bench || {}
  const q = validQuote(tcOf(fallback.code || '510300'))
  if (q) {
    return {
      name: q.name || fallback.name || '沪深300ETF',
      price: q.price,
      pct: q.pct,
      quoteTime: q.quoteTime,
      live: true,
    }
  }
  const price = Number(fallback.price || 0)
  const prev = Number(fallback.prev_close || price)
  return {
    name: fallback.name || '沪深300ETF',
    price,
    pct: fallback.pct ?? (prev > 0 ? (price / prev - 1) * 100 : 0),
    quoteTime: fallback.quote_time || '',
    live: false,
  }
})

const lastQuoteTime = computed(() => {
  let max = ''
  for (const q of Object.values(quotes.value)) {
    if (q.quoteTime && (!sessionDate.value || q.date === today.value || q.date === sessionDate.value)) {
      if (q.quoteTime > max) max = q.quoteTime
    }
  }
  return max || data.value?.last_quote_time || '—'
})
const lastQuoteLabel = computed(() => (bench.value.live || lastFetchAt.value ? `${lastQuoteTime.value}` : `${lastQuoteTime.value}（快照）`))

const dayClosed = computed(() => Boolean(data.value?.day?.closed) && !isTradingPhase(phase.value))

// ---------- 日内权益曲线（快照点 + 实时盯市点） ----------
const intradayPoints = computed(() => {
  const base = (data.value?.day?.intraday || []).map((p) => ({ ...p, live: false }))
  const sessionIsToday = sessionDate.value === today.value
  const liveDay = !dayClosed.value && totals.value.equity > 0 && (sessionIsToday || liveDate.value === today.value)
  if (liveDay) {
    const t = lastQuoteTime.value && lastQuoteTime.value !== '—' ? lastQuoteTime.value : clock.value.time
    base.push({ t, equity: totals.value.equity, day_ret: totals.value.dayPct, live: true })
  }
  return base
})
const RT_W = 680
const RT_H = 210
const RT_PAD_L = 58
const RT_PAD_R = 14
const RT_PAD_T = 14
const RT_PAD_B = 16
const rtChart = computed(() => {
  const pts = intradayPoints.value
  const baseline = Number(data.value?.day?.day_start_equity || totals.value.baseline || 0)
  const vals = pts.map((p) => Number(p.equity || 0))
  if (!vals.length) return { line: '', area: '', grid: [], baseY: null, last: null, high: null, low: null }
  const all = baseline > 0 ? [...vals, baseline] : vals
  let mn = Math.min(...all)
  let mx = Math.max(...all)
  const span = Math.max(mx - mn, Math.abs(baseline) * 0.0004, 1)
  mn -= span * 0.12
  mx += span * 0.12
  const n = vals.length
  const xAt = (i: number) => (n <= 1 ? RT_PAD_L + (RT_W - RT_PAD_L - RT_PAD_R) / 2 : RT_PAD_L + ((RT_W - RT_PAD_L - RT_PAD_R) * i) / (n - 1))
  const yAt = (v: number) => RT_PAD_T + (RT_H - RT_PAD_T - RT_PAD_B) * (1 - (v - mn) / (mx - mn))
  const coords = vals.map((v, i) => ({ x: xAt(i), y: yAt(v) }))
  const firstPt = coords[0]!
  const draw = coords.length === 1 ? [firstPt, { x: firstPt.x + 1, y: firstPt.y }] : coords
  const line = `M ${draw.map((c) => `${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(' L ')}`
  const last = draw[draw.length - 1]!
  const first = draw[0]!
  const area = `${line} L ${last.x.toFixed(1)} ${RT_H - RT_PAD_B} L ${first.x.toFixed(1)} ${RT_H - RT_PAD_B} Z`
  const grid = [0, 0.5, 1].map((f) => {
    const v = mn + (mx - mn) * f
    return { y: yAt(v), label: fmtBig(v, 1) }
  })
  return { line, area, grid, baseY: baseline > 0 ? yAt(baseline) : null, last, high: Math.max(...vals), low: Math.min(...vals) }
})
const chartStats = computed(() => ({
  high: rtChart.value.high ?? null,
  low: rtChart.value.low ?? null,
}))

// ---------- 持仓合并 ----------
const mergedHoldings = computed<HoldingView[]>(() => {
  const map = new Map<string, HoldingView & { costAmount: number }>()
  for (const a of accountViews.value) {
    for (const p of a.positions) {
      let row = map.get(p.code)
      if (!row) {
        row = {
          ...p,
          costAmount: 0,
          strategy_count: 0,
          strategies: [],
        } as HoldingView & { costAmount: number }
        map.set(p.code, row)
      }
      row.shares += p.shares
      row.costAmount += p.cost_price * p.shares
      row.market_value += p.market_value
      row.today_pnl += p.today_pnl
      row.strategy_count = row.strategies.length + 1
      row.strategies.push({ id: a.id, name: a.displayName, color: a.color, shares: p.shares })
      const q = validQuote(p.tc)
      if (q) {
        row.price = q.price
        row.prev_close = q.prev > 0 ? q.prev : row.prev_close
        row.open = q.open
        row.high = q.high
        row.low = q.low
        row.live = true
      }
    }
  }
  return Array.from(map.values()).map((r) => {
    const cost = r.shares > 0 ? r.costAmount / r.shares : 0
    const prev = r.prev_close || r.price
    return {
      ...r,
      cost_price: cost,
      pnl: (r.price - cost) * r.shares,
      pnl_pct: cost > 0 ? (r.price / cost - 1) * 100 : 0,
      chg_pct: prev > 0 ? (r.price / prev - 1) * 100 : 0,
      today_pnl: (r.price - prev) * r.shares,
      strategy_count: r.strategies.length,
    } as HoldingView
  }).sort((a, b) => b.market_value - a.market_value)
})

// ---------- 实时价格闪烁 ----------
const flash = ref<Record<string, 'up' | 'down'>>({})
const prevPrices = new Map<string, number>()
const flashTimers = new Map<string, ReturnType<typeof setTimeout>>()
watch(quotes, (next) => {
  for (const [tc, q] of Object.entries(next)) {
    const old = prevPrices.get(tc)
    if (old != null && q.price > 0 && q.price !== old) {
      flash.value = { ...flash.value, [tc]: q.price > old ? 'up' : 'down' }
      const timer = flashTimers.get(tc)
      if (timer) clearTimeout(timer)
      flashTimers.set(tc, setTimeout(() => {
        const copy = { ...flash.value }
        delete copy[tc]
        flash.value = copy
        flashTimers.delete(tc)
      }, 1000))
    }
    if (q.price > 0) prevPrices.set(tc, q.price)
  }
})
function flashClass(tc: string): string {
  const dir = flash.value[tc]
  return dir ? `flash-${dir}` : ''
}

// ---------- 轮询与刷新 ----------
let pollTimer: ReturnType<typeof setTimeout> | null = null
let tickTimer: ReturnType<typeof setInterval> | null = null
let lastSnapshotAt = 0
let stopped = false

const allCodes = computed<string[]>(() => {
  const set = new Set<string>(['sh510300'])
  for (const a of accountViews.value) for (const p of a.positions) set.add(p.tc)
  if (selectedStock.value) set.add(tcOf(selectedStock.value.code))
  return Array.from(set)
})

function scheduleNext(delay?: number) {
  if (stopped) return
  if (pollTimer) clearTimeout(pollTimer)
  const ms = delay ?? pollIntervalFor(displayPhase.value)
  nextPollAt.value = Date.now() + ms
  pollTimer = setTimeout(() => { void pollTick() }, ms)
}

async function refreshSnapshot() {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await reload()
    lastSnapshotAt = Date.now()
  } finally {
    refreshing.value = false
  }
}

async function pollTick(force = false) {
  if (stopped) return
  if (typeof document !== 'undefined' && document.hidden && !force) {
    scheduleNext()
    return
  }
  await fetchQuotes(allCodes.value)
  const snapshotInterval = isTradingPhase(phase.value) ? 30000 : 120000
  if (force || Date.now() - lastSnapshotAt >= snapshotInterval) {
    await refreshSnapshot()
    // 快照更新后持仓代码集合可能变化，但下一轮会自动扩散到新代码
  }
  scheduleNext()
}

async function manualRefresh() {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await Promise.all([fetchQuotes(allCodes.value), reload()])
    lastSnapshotAt = Date.now()
  } finally {
    refreshing.value = false
    scheduleNext()
  }
}

function onVisibilityChange() {
  if (typeof document === 'undefined') return
  if (!document.hidden) {
    void fetchQuotes(allCodes.value)
    scheduleNext()
  }
}

// ---------- 账户筛选、分组与分页 ----------
// 注意：预渲染 HTML 没有查询参数，tab/分组/账户必须先保持默认值完成水合，
// 再在 onMounted 里读取 route.query，否则带 ?tab=accounts&account=xxx 打开会触发水合不匹配。
const route = useRoute()
const tab = ref<'overview' | 'accounts' | 'holdings' | 'orders' | 'trades'>('overview')
const accountQ = ref('')
const accountGroup = ref('')
const accountFilter = ref<'all' | 'pinned' | 'holding' | 'active' | 'gain' | 'loss' | 'hidden'>('all')
const accountSort = ref<'equity' | 'day' | 'total' | 'positions' | 'name'>('equity')
const accountPage = ref(1)

const groupNames = computed(() => {
  const out: string[] = []
  for (const a of accountViews.value) if (a.group && !out.includes(a.group)) out.push(a.group)
  return out
})
const groupSummary = computed(() => {
  const map = new Map<string, { name: string; count: number; equity: number; baseline: number; dayPnl: number; positions: number; active: number }>()
  for (const a of accountViews.value) {
    const g = a.group || '其他策略'
    let row = map.get(g)
    if (!row) {
      row = { name: g, count: 0, equity: 0, baseline: 0, dayPnl: 0, positions: 0, active: 0 }
      map.set(g, row)
    }
    row.count++
    row.equity += a.equity
    row.baseline += a.day_start_equity
    row.dayPnl += a.day_pnl
    row.positions += a.position_count
    if (a.orders_today > 0) row.active++
  }
  return Array.from(map.values()).map((g) => ({ ...g, dayPct: g.baseline > 0 ? (g.dayPnl / g.baseline) * 100 : 0 }))
})
const visibleAccountCount = computed(() => accountViews.value.filter((a) => !prefOf(a.id).hidden).length)

const filteredAccounts = computed(() => {
  const kw = accountQ.value.trim().toLowerCase()
  const list = accountViews.value.filter((a) => {
    const pref = prefOf(a.id)
    const hidden = Boolean(pref.hidden)
    if (accountFilter.value === 'hidden' ? !hidden : hidden) return false
    if (accountGroup.value && a.group !== accountGroup.value) return false
    if (accountFilter.value === 'pinned' && !pref.pinned) return false
    if (accountFilter.value === 'holding' && a.position_count === 0) return false
    if (accountFilter.value === 'active' && a.orders_today === 0) return false
    if (accountFilter.value === 'gain' && !(a.day_pnl > 0)) return false
    if (accountFilter.value === 'loss' && !(a.day_pnl < 0)) return false
    if (kw) {
      const text = `${a.id} ${a.name} ${a.alias} ${a.group} ${a.tag} ${a.horizon_label} ${a.rule} ${a.positions.map((p) => `${p.code} ${p.name}`).join(' ')}`.toLowerCase()
      if (!text.includes(kw)) return false
    }
    return true
  })
  const sort = accountSort.value
  return list.slice().sort((a, b) => {
    const pa = prefOf(a.id).pinned ? 1 : 0
    const pb = prefOf(b.id).pinned ? 1 : 0
    if (pa !== pb) return pb - pa
    if (sort === 'day') return b.day_pct - a.day_pct
    if (sort === 'total') return b.total_pct - a.total_pct
    if (sort === 'positions') return b.position_count - a.position_count
    if (sort === 'name') return a.displayName.localeCompare(b.displayName, 'zh-CN')
    return b.equity - a.equity
  })
})
const accountPages = computed(() => Math.max(1, Math.ceil(filteredAccounts.value.length / ACCOUNT_PAGE_SIZE)))
watch(accountPages, (n) => { if (accountPage.value > n) accountPage.value = n })
watch([accountQ, accountGroup, accountFilter, accountSort], () => { accountPage.value = 1 })
const pagedAccounts = computed(() => filteredAccounts.value.slice((accountPage.value - 1) * ACCOUNT_PAGE_SIZE, accountPage.value * ACCOUNT_PAGE_SIZE))

function jumpToGroup(name: string) {
  accountGroup.value = accountGroup.value === name ? '' : name
  accountFilter.value = 'all'
  accountPage.value = 1
  tab.value = 'accounts'
}

// ---------- 持仓筛选 ----------
const holdingQ = ref('')
const holdingSid = ref('')
const holdingSort = ref<'mv' | 'today' | 'chg' | 'pnl' | 'pct'>('mv')
const holdingPage = ref(1)
const filteredHoldings = computed(() => {
  const kw = holdingQ.value.trim().toLowerCase()
  const list = mergedHoldings.value.filter((p) => {
    if (holdingSid.value && !p.strategies.some((s) => s.id === holdingSid.value)) return false
    if (kw && !`${p.code} ${p.name} ${p.strategies.map((s) => s.name).join(' ')}`.toLowerCase().includes(kw)) return false
    return true
  })
  const sort = holdingSort.value
  return list.sort((a, b) => {
    if (sort === 'today') return b.today_pnl - a.today_pnl
    if (sort === 'chg') return b.chg_pct - a.chg_pct
    if (sort === 'pnl') return b.pnl - a.pnl
    if (sort === 'pct') return b.pnl_pct - a.pnl_pct
    return b.market_value - a.market_value
  })
})
const holdingPages = computed(() => Math.max(1, Math.ceil(filteredHoldings.value.length / PAGE_SIZE)))
watch(holdingPages, (n) => { if (holdingPage.value > n) holdingPage.value = n })
watch([holdingQ, holdingSid, holdingSort], () => { holdingPage.value = 1 })
const pagedHoldings = computed(() => filteredHoldings.value.slice((holdingPage.value - 1) * PAGE_SIZE, holdingPage.value * PAGE_SIZE))

// ---------- 委托筛选 ----------
const orderQ = ref('')
const orderSid = ref('')
const orderSide = ref('')
const orderStatus = ref('')
const orderPage = ref(1)
const allOrdersSorted = computed(() => {
  return (data.value?.orders || []).slice().sort((a, b) => {
    const da = `${a.date || ''} ${a.time || ''} ${a.order_id || ''}`
    const db = `${b.date || ''} ${b.time || ''} ${b.order_id || ''}`
    return db.localeCompare(da)
  })
})
const totalOrders = computed(() => (data.value?.orders || []).length)
const filteredOrders = computed(() => {
  const kw = orderQ.value.trim().toLowerCase()
  return allOrdersSorted.value.filter((o) => {
    if (orderSid.value && o.sid !== orderSid.value) return false
    if (orderSide.value && o.side !== orderSide.value) return false
    if (orderStatus.value && o.status !== orderStatus.value) return false
    if (kw && !`${o.code} ${o.name} ${o.sname} ${o.reason || ''} ${o.skip_reason || ''}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const orderPages = computed(() => Math.max(1, Math.ceil(filteredOrders.value.length / PAGE_SIZE)))
watch(orderPages, (n) => { if (orderPage.value > n) orderPage.value = n })
watch([orderQ, orderSid, orderSide, orderStatus], () => { orderPage.value = 1 })
const pagedOrders = computed(() => filteredOrders.value.slice((orderPage.value - 1) * PAGE_SIZE, orderPage.value * PAGE_SIZE))

// ---------- 成交筛选 ----------
const tradeQ = ref('')
const tradeSid = ref('')
const tradeSide = ref('')
const tradePage = ref(1)
const tradeSource = computed<TradeView[]>(() => {
  const raw = data.value?.trades || []
  if (raw.length) return raw
  // 旧快照没有独立成交数组时，从已成交委托反推，避免页面空白
  return (data.value?.orders || []).filter((o) => o.status === 'FILLED').map((o) => ({
    trade_id: o.order_id,
    date: o.date,
    time: o.time,
    signal_date: o.signal_date,
    sid: o.sid,
    sname: o.sname,
    side: o.side,
    code: o.code,
    name: o.name,
    price: o.fill_price,
    shares: o.fill_shares,
    amount: o.amount,
    fee: o.fee,
    pnl: o.pnl,
    pnl_pct: o.pnl_pct,
    reason: o.reason,
  }))
})
const allTradesSorted = computed(() => tradeSource.value.slice().sort((a, b) => {
  const da = `${a.date || ''} ${a.time || ''} ${a.trade_id || ''}`
  const db = `${b.date || ''} ${b.time || ''} ${b.trade_id || ''}`
  return db.localeCompare(da)
}))
const filteredTrades = computed(() => {
  const kw = tradeQ.value.trim().toLowerCase()
  return allTradesSorted.value.filter((t) => {
    if (tradeSid.value && t.sid !== tradeSid.value) return false
    if (tradeSide.value && t.side !== tradeSide.value) return false
    if (kw && !`${t.code} ${t.name} ${t.sname} ${t.reason || ''}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const tradePages = computed(() => Math.max(1, Math.ceil(filteredTrades.value.length / PAGE_SIZE)))
watch(tradePages, (n) => { if (tradePage.value > n) tradePage.value = n })
watch([tradeQ, tradeSid, tradeSide], () => { tradePage.value = 1 })
const pagedTrades = computed(() => filteredTrades.value.slice((tradePage.value - 1) * PAGE_SIZE, tradePage.value * PAGE_SIZE))

// ---------- 总览榜单 ----------
const topAccounts = computed(() => accountViews.value
  .filter((a) => !prefOf(a.id).hidden)
  .slice()
  .sort((a, b) => b.day_pct - a.day_pct || b.equity - a.equity)
  .slice(0, 6))
const topHoldings = computed(() => mergedHoldings.value.slice(0, 7))
const recentOrders = computed(() => allOrdersSorted.value.slice(0, 6))

// ---------- 股票详情抽屉 ----------
const selectedStock = ref<StockFallback | null>(null)
const selectedAccountId = ref<string | null>(null)
const selectedAccount = computed(() => (selectedAccountId.value ? accountMap.value[selectedAccountId.value] || null : null))
const selectedQuote = computed(() => (selectedStock.value ? validQuote(tcOf(selectedStock.value.code)) : null))
const selectedHolders = computed(() => {
  if (!selectedStock.value) return []
  const code = selectedStock.value.code
  const out: { id: string; name: string; color: string; shares: number; marketValue: number }[] = []
  for (const a of accountViews.value) {
    const p = a.positions.find((x) => x.code === code)
    if (p) out.push({ id: a.id, name: a.displayName, color: a.color, shares: p.shares, marketValue: p.market_value })
  }
  return out.sort((x, y) => y.marketValue - x.marketValue)
})

function openStock(code: string, name?: string, price?: number, prev?: number, pct?: number) {
  const existing = mergedHoldings.value.find((p) => p.code === code)
  const fallbackPrice = price ?? existing?.price ?? 0
  const fallbackPrev = prev ?? existing?.prev_close ?? fallbackPrice
  selectedStock.value = {
    code,
    name: name || existing?.name || code,
    price: fallbackPrice,
    prev_close: fallbackPrev,
    pct: pct ?? (fallbackPrev > 0 ? (fallbackPrice / fallbackPrev - 1) * 100 : 0),
  }
  if (!quotes.value[tcOf(code)]) void fetchQuotes([...allCodes.value, tcOf(code)])
}
function openAccount(id: string) {
  if (id) selectedAccountId.value = id
}
function handleDrawerStock(code: string, name?: string, price?: number, prev?: number) {
  openStock(code, name, price, prev)
}
function handleStockAccount(id: string) {
  selectedStock.value = null
  openAccount(id)
}
function accountName(id: string, fallback?: string): string {
  return accountMap.value[id]?.displayName || fallback || id || '—'
}
function quoteOpen(tc: string): string {
  const q = quotes.value[tc]
  return q ? fmtPrice(q.open) : '—'
}
function quoteHigh(tc: string): string {
  const q = quotes.value[tc]
  return q ? fmtPrice(q.high) : '—'
}
function quoteLow(tc: string): string {
  const q = quotes.value[tc]
  return q ? fmtPrice(q.low) : '—'
}
function orderLivePrice(o: { code: string; fill_price?: number | null; price?: number | null }): number {
  const q = validQuote(tcOf(o.code))
  if (q) return q.price
  const pos = mergedHoldings.value.find((p) => p.code === o.code)
  if (pos) return pos.price
  return Number(o.fill_price ?? o.price ?? 0)
}
function orderLivePct(o: RealtimeOrder): number | null {
  const q = validQuote(tcOf(o.code))
  if (q) return q.pct
  if (o.fill_price && o.fill_price > 0) {
    const px = orderLivePrice(o)
    return px > 0 ? (px / o.fill_price - 1) * 100 : null
  }
  return null
}
function tradeVsFill(t: RealtimeTrade): number | null {
  const q = validQuote(tcOf(t.code))
  if (q && t.price && t.price > 0) return (q.price / t.price - 1) * 100
  if (t.price && t.price > 0) {
    const px = orderLivePrice(t)
    return px > 0 ? (px / t.price - 1) * 100 : null
  }
  return null
}

// ---------- 生命周期 ----------
onMounted(() => {
  loadPrefs()
  const queryTab = String(route.query.tab || '')
  if (['overview', 'accounts', 'holdings', 'orders', 'trades'].includes(queryTab)) {
    tab.value = queryTab as 'overview' | 'accounts' | 'holdings' | 'orders' | 'trades'
  }
  const queryGroup = String(route.query.group || '')
  if (queryGroup) accountGroup.value = queryGroup
  const queryAccount = String(route.query.account || '')
  if (queryAccount) selectedAccountId.value = queryAccount
  lastSnapshotAt = Date.now()
  tickTimer = setInterval(() => { nowMs.value = Date.now() }, 1000)
  document.addEventListener('visibilitychange', onVisibilityChange)
  if (data.value) {
    void fetchQuotes(allCodes.value).then(() => scheduleNext())
  } else {
    // 等待首次快照加载后再拉取持仓代码；先拉基准，避免空白等待
    void fetchQuotes(['sh510300'])
    scheduleNext()
  }
  watch(data, (val, old) => {
    if (val && !old) void pollTick(true)
    if (val && selectedAccountId.value && !accountMap.value[selectedAccountId.value]) selectedAccountId.value = null
  }, { immediate: false })
})

onBeforeUnmount(() => {
  stopped = true
  if (pollTimer) clearTimeout(pollTimer)
  if (tickTimer) clearInterval(tickTimer)
  for (const timer of flashTimers.values()) clearTimeout(timer)
  flashTimers.clear()
  if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVisibilityChange)
  dispose()
})
</script>

<style scoped>
.rt-wrap { max-width: 1260px; margin: 0 auto; padding: 20px 22px 58px; }
.rt-hero { margin: 4px 0 14px; }
.rt-hero-main { display: flex; justify-content: space-between; gap: 14px; align-items: flex-start; flex-wrap: wrap; }
.rt-hero h1 { margin: 0 0 6px; font-size: 24px; font-weight: 800; letter-spacing: -.4px; display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
.rt-accounts-pill { font-size: 11px; font-weight: 800; color: var(--brand); background: var(--brand-soft); padding: 3px 9px; border-radius: 999px; letter-spacing: 0; }
.rt-hero-actions { display: flex; gap: 7px; align-items: center; padding-top: 3px; }
.rt-ticker-strip { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; margin-top: 12px; padding: 8px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 11px; box-shadow: var(--shadow); font-size: 12px; }
.rt-live-pill { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-weight: 800; }
.rt-live-pill i { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; display: inline-block; }
.rt-live-pill.on { color: var(--down); }
.rt-live-pill.on i { background: #16a34a; box-shadow: 0 0 0 3px rgba(22, 163, 74, .16); animation: rt-pulse 1.8s infinite; }
.rt-live-pill.warn { color: #b45309; }
.rt-live-pill.warn i { background: #d97706; }
.rt-ticker-item { display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; }
.rt-ticker-item b { font-weight: 800; color: var(--ink); }
.rt-ticker-item .muted { font-size: 11px; color: var(--muted); }
.rt-clock { margin-left: auto; }
.rt-warn { margin-top: 8px; background: #fffbeb; border: 1px solid #fde68a; border-radius: 10px; padding: 8px 11px; font-size: 11.5px; line-height: 1.65; color: #78350f; }
.rt-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 11px; margin: 14px 0 12px; }
.rt-kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 13px; padding: 12px 14px; box-shadow: var(--shadow); border-top: 3px solid var(--brand); min-width: 0; }
.rt-kpi .k { font-size: 11.5px; color: var(--muted); font-weight: 700; display: flex; align-items: center; gap: 6px; }
.rt-kpi-tag { font-size: 9.5px; color: var(--brand); background: var(--brand-soft); border-radius: 4px; padding: 0 5px; font-weight: 800; }
.rt-kpi .v { font-size: 20px; font-weight: 800; margin-top: 4px; line-height: 1.25; color: var(--ink); overflow-wrap: anywhere; }
.rt-kpi .v small { font-size: 12px; font-weight: 700; }
.rt-kpi .n { font-size: 11.5px; color: var(--muted-2); margin-top: 3px; line-height: 1.45; }
.rt-tabs { display: flex; gap: 5px; flex-wrap: wrap; margin: 2px 0 12px; padding: 4px; background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 11px; width: fit-content; max-width: 100%; }
.rt-tabs button { border: 1px solid transparent; background: transparent; color: var(--muted); font-size: 12.5px; font-weight: 700; padding: 6px 10px; border-radius: 8px; cursor: pointer; white-space: nowrap; font-family: inherit; }
.rt-tabs button:hover { color: var(--ink); background: var(--surface); }
.rt-tabs button.on { background: var(--surface); color: var(--brand); border-color: var(--line); box-shadow: 0 1px 3px rgba(15, 23, 42, .06); }
.rt-tabs button span { font-size: 10.5px; color: var(--muted-2); margin-left: 2px; }
.rt-card { padding: 13px 14px; }
.rt-card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; margin-bottom: 9px; }
.rt-card-head h3 { margin: 0; }
.rt-text-btn, .rt-link-btn { border: none; background: none; color: var(--brand); font-size: 11.5px; font-weight: 800; cursor: pointer; padding: 0; font-family: inherit; }
.rt-text-btn:hover, .rt-link-btn:hover { text-decoration: underline; }
.rt-stock-link { border: none; background: none; padding: 0; color: var(--ink); cursor: pointer; font-family: inherit; text-align: left; }
.rt-stock-link:hover b { color: var(--brand); }
.rt-overview-grid { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(290px, 1fr); gap: 13px; align-items: start; }
.rt-col-main, .rt-col-side { min-width: 0; }
.rt-chart { position: relative; border: 1px solid var(--line-soft); border-radius: 11px; background: var(--surface-2); padding: 5px 5px 2px; }
.rt-chart svg { display: block; width: 100%; height: 210px; }
.rt-chart-empty { position: absolute; inset: 0; display: grid; place-items: center; padding: 0 14px; text-align: center; font-size: 12px; color: var(--muted-2); pointer-events: none; }
.rt-chart-foot { display: flex; justify-content: space-between; align-items: center; padding: 4px 4px 0; font-size: 10.5px; color: var(--muted-2); }
.rt-chart-stats { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11px; color: var(--muted); }
.rt-chart-stats b { color: var(--ink-2); }
.rt-scroll { overflow: auto; border: 1px solid var(--line-soft); border-radius: 10px; }
.rt-table { font-size: 12px; }
.rt-table th { font-size: 11px; }
.rt-click-row { cursor: pointer; }
.rt-rank-list { display: flex; flex-direction: column; gap: 2px; }
.rt-rank-row { display: flex; align-items: center; gap: 7px; border: none; background: transparent; padding: 6px 4px; border-radius: 8px; cursor: pointer; text-align: left; font-family: inherit; color: var(--ink-2); }
.rt-rank-row:hover { background: var(--surface-2); }
.rt-rank-no { width: 17px; text-align: center; font-size: 11px; font-weight: 800; color: var(--muted-2); }
.rt-rank-dot { width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto; }
.rt-rank-name { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.rt-rank-name b { font-size: 12px; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 110px; }
.rt-rank-name small, .rt-rank-val small { font-size: 10px; color: var(--muted-2); }
.rt-rank-val { margin-left: auto; text-align: right; display: flex; flex-direction: column; gap: 1px; }
.rt-rank-val b { font-size: 12px; }
.rt-group-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; width: 100%; border: none; border-bottom: 1px solid var(--line-soft); background: transparent; padding: 7px 2px; cursor: pointer; text-align: left; font-family: inherit; color: var(--ink-2); }
.rt-group-row:last-child { border-bottom: none; }
.rt-group-row:hover { background: var(--surface-2); }
.rt-group-name { font-size: 11.5px; font-weight: 700; }
.rt-group-name small { font-size: 10px; color: var(--muted-2); font-weight: 600; }
.rt-group-nums { display: flex; gap: 8px; align-items: baseline; font-size: 11px; }
.rt-group-nums b { color: var(--ink); font-weight: 800; }
.rt-latest-orders { display: flex; flex-direction: column; gap: 4px; }
.rt-order-mini { display: flex; align-items: center; gap: 6px; border: none; background: transparent; border-radius: 8px; padding: 5px 3px; cursor: pointer; text-align: left; font-family: inherit; color: var(--ink-2); width: 100%; }
.rt-order-mini:hover { background: var(--surface-2); }
.rt-order-mini-name { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 1px; }
.rt-order-mini-name b { font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rt-order-mini-name small { font-size: 10px; color: var(--muted-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rt-group-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 7px; margin-bottom: 11px; }
.rt-group-card { display: flex; flex-direction: column; gap: 3px; align-items: flex-start; border: 1px solid var(--line-soft); background: var(--surface-2); border-radius: 9px; padding: 8px 10px; cursor: pointer; text-align: left; font-family: inherit; color: var(--ink-2); }
.rt-group-card:hover, .rt-group-card.on { border-color: var(--brand); background: var(--brand-soft); }
.rt-group-card-name { font-size: 11px; color: var(--muted); font-weight: 700; }
.rt-group-card b { font-size: 13.5px; color: var(--ink); }
.rt-group-card small { font-size: 10.5px; }
.rt-account-ctl { margin-bottom: 6px; }
.rt-pref-hint { margin: 0 0 10px; font-size: 11px; line-height: 1.65; color: var(--muted-2); }
.rt-pref-hint .rt-text-btn { margin-left: 6px; }
.rt-account-table td { vertical-align: middle; }
.rt-row-hidden { opacity: .55; }
.rt-star { border: none; background: none; cursor: pointer; font-size: 16px; color: var(--line); padding: 0 2px; line-height: 1; }
.rt-star.on { color: #f59e0b; }
.rt-acc-cell { display: flex; align-items: flex-start; gap: 7px; min-width: 180px; }
.rt-acc-dot { width: 8px; height: 8px; border-radius: 50%; margin-top: 4px; flex: 0 0 auto; }
.rt-acc-name { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.rt-acc-name b { font-size: 12.5px; color: var(--ink); }
.rt-note-dot { font-size: 9.5px; color: #b45309; background: #fef3c7; border-radius: 4px; padding: 0 4px; font-weight: 700; }
.rt-holder-chips { display: flex; flex-wrap: wrap; gap: 3px; max-width: 190px; }
.rt-holder-chip { display: inline-block; font-size: 10px; padding: 1px 5px; border-radius: 5px; border: 1px solid var(--line); border-left-width: 3px; color: var(--ink-2); background: var(--surface-2); white-space: nowrap; }
.flash-up { animation: rt-flash-up .95s ease-out; }
.flash-down { animation: rt-flash-down .95s ease-out; }
.flat { color: var(--muted); }
@keyframes rt-flash-up { 0% { background: var(--up-soft); } 100% { background: transparent; } }
@keyframes rt-flash-down { 0% { background: var(--down-soft); } 100% { background: transparent; } }
@keyframes rt-pulse { 0%, 100% { opacity: 1; } 50% { opacity: .45; } }
@media (max-width: 980px) {
  .rt-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .rt-overview-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .rt-wrap { padding: 16px 14px 44px; }
  .rt-hero h1 { font-size: 21px; }
  .rt-kpi .v { font-size: 17px; }
  .rt-clock { margin-left: 0; }
  .rt-table { min-width: 720px; }
  .rt-chart svg { height: 180px; }
}
@media (max-width: 520px) {
  .rt-kpis { grid-template-columns: 1fr; }
}
</style>