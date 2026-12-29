<template>
  <main class="rt-wrap">
    <section class="rt-hero">
      <div class="rt-hero-main">
        <div>
          <h1>量化交易台 <span class="rt-accounts-pill">{{ totalStrategies }} 套策略 · 独立账户</span></h1>
          <p class="tool-lead">
            每套策略单独核算资产、今日收益和模拟累计收益，不合并总收益；先看近一年回测的夏普比率与最大回撤判断算法是否合理，再用模拟盘持续验证。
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
          <b class="num" :class="[clsOf(benchPct), flashClass('sh510300')]">{{ fmtPrice(benchLivePrice) }}</b>
          <b class="num" :class="clsOf(benchPct)">{{ fmtPct(benchPct) }}</b>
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
        账户快照交易日为 <b>{{ sessionDate || '—' }}</b>，实时行情为 {{ liveDate || '—' }}：各策略权益与今日盈亏按「快照权益 + 最新价」实时推算，
        今日委托与成交以快照为准，下一次自动刷新后同步。
      </div>
      <div v-else-if="data?.last_error || quoteError" class="rt-warn">
        {{ quoteError || data?.last_error }}（页面已保留快照价，自动恢复后实时刷新）
      </div>
    </section>

    <p v-if="loading && !data" class="tool-empty">正在加载量化交易台快照…</p>
    <div v-else-if="error && !data" class="tool-error">
      量化交易台快照暂时不可用。
      <button class="tool-btn sm" type="button" style="margin-left:8px" @click="manualRefresh">重试</button>
    </div>

    <template v-else-if="data">
      <div class="rt-tabs" role="tablist" aria-label="量化交易台模块">
        <button type="button" :class="{ on: tab === 'rank' }" @click="tab = 'rank'">
          策略排行 <span>{{ totalStrategies }}</span>
        </button>
        <button type="button" :class="{ on: tab === 'terminal' }" @click="tab = 'terminal'">
          策略交易台 <span v-if="selectedAccount">{{ selectedAccount.displayName }}</span>
        </button>
      </div>

      <!-- 策略排名：每套策略独立一行，对比算法是否合理 -->
      <template v-if="tab === 'rank'">
        <section class="rt-explain">
          <div class="rt-explain-main">
            <h3>怎么判断哪套算法更合理</h3>
            <div class="rt-guide-grid">
              <div>
                <span class="rt-step">1</span>
                <b>先看回测夏普比率</b>
                <p>每承担 1 单位波动换来的收益，越高越稳；默认按夏普从高到低排序，无回测的策略排在后面。</p>
              </div>
              <div>
                <span class="rt-step">2</span>
                <b>再看最大回撤与年化</b>
                <p>回撤越浅、年化越高，越能穿越震荡；同时参考胜率、盈亏比与平均持有天数。</p>
              </div>
              <div>
                <span class="rt-step">3</span>
                <b>模拟盘只作验证</b>
                <p>模拟账户自 {{ sessionDate || '—' }} 附近起步，仅 {{ liveDaysText }}；今日与累计收益分开列示，不能只看一天下结论。</p>
              </div>
            </div>
            <p class="rt-guide-note">
              近一年回测窗口：{{ btWindowText }}。回测为规则化历史结果，不代表未来；下方每一行都是独立策略账户，收益数字互不相加。
            </p>
          </div>
          <div v-if="benchmarkBT.metrics" class="rt-bench-box">
            <span class="rt-bench-title">同期基准 · {{ benchmarkBT.name || '沪深300ETF' }}</span>
            <div class="rt-bench-grid">
              <div><small>近一年收益</small><b class="num" :class="clsOf(benchmarkBT.metrics.total_ret)">{{ fmtPct(benchmarkBT.metrics.total_ret) }}</b></div>
              <div><small>年化</small><b class="num" :class="clsOf(benchmarkBT.metrics.ann_ret)">{{ fmtPct(benchmarkBT.metrics.ann_ret) }}</b></div>
              <div><small>最大回撤</small><b class="num" :class="clsOf(benchmarkBT.metrics.max_dd)">{{ fmtPct(benchmarkBT.metrics.max_dd) }}</b></div>
              <div><small>夏普</small><b class="num">{{ fmtNum(benchmarkBT.metrics.sharpe) }}</b></div>
            </div>
          </div>
        </section>

        <section class="tool-card rt-card">
          <div class="rt-card-head">
            <h3>策略算法排行 <span class="tool-sub">默认按回测夏普排序 · 点击任意行进入该策略独立交易台</span></h3>
            <div class="rt-count-chips">
              <span>共 <b>{{ totalStrategies }}</b> 套</span>
              <span>有回测 <b>{{ backtestCount }}</b></span>
              <span>回测正收益 <b class="up">{{ positiveBacktestCount }}</b></span>
              <span>跑赢基准 <b class="up">{{ beatBenchmarkCount }}</b></span>
            </div>
          </div>

          <div class="tool-ctl rt-ctl">
            <input v-model="rankQ" class="tool-input" type="search" placeholder="搜索策略名、别名、分组或规则关键词" />
            <select v-model="rankGroup" class="tool-select">
              <option value="">全部分组</option>
              <option v-for="g in rankGroups" :key="g" :value="g">{{ g }}</option>
            </select>
            <select v-model="rankSort" class="tool-select">
              <option value="sharpe">算法优先：回测夏普</option>
              <option value="ann">回测年化收益</option>
              <option value="mdd">回测回撤最小</option>
              <option value="win">回测胜率</option>
              <option value="today">今日收益率</option>
              <option value="total">模拟累计收益率</option>
              <option value="name">按名称</option>
            </select>
            <label class="rt-check"><input v-model="showHidden" type="checkbox" /> 显示已隐藏（{{ hiddenCount }}）</label>
            <span class="tool-cnt">命中 <b>{{ filteredRank.length }}</b> / {{ totalStrategies }} 套</span>
          </div>

          <div class="rt-scroll rt-rank-scroll">
            <table class="tool-table rt-table rt-rank-table">
              <thead>
                <tr>
                  <th>排名</th>
                  <th>策略账户</th>
                  <th class="r">今日收益率</th>
                  <th class="r">模拟累计收益率</th>
                  <th class="r">回测年化 / 区间</th>
                  <th class="r">最大回撤</th>
                  <th class="r">夏普比率</th>
                  <th class="r">胜率</th>
                  <th class="r">当前仓位</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in pagedRank" :key="a.id" class="rt-click-row" @click="selectStrategy(a.id)">
                  <td class="num">
                    <span class="rt-rank-no" :class="{ top1: rankOf(a.id) === 1, top2: rankOf(a.id) === 2, top3: rankOf(a.id) === 3 }">{{ rankOf(a.id) }}</span>
                  </td>
                  <td>
                    <div class="rt-rank-name">
                      <button type="button" class="rt-star" :class="{ on: prefOf(a.id).pinned }" title="置顶关注" @click.stop="togglePin(a.id)">{{ prefOf(a.id).pinned ? '★' : '☆' }}</button>
                      <span class="rt-acc-dot" :style="{ background: a.color }" />
                      <div>
                        <div class="rt-acc-name">
                          <b>{{ a.displayName }}</b>
                          <span v-if="a.alias" class="tool-sub">（{{ a.name }}）</span>
                          <span v-if="a.note" class="rt-note-dot" title="有本机备注">备注</span>
                          <span v-if="prefOf(a.id).hidden" class="tool-tag">已隐藏</span>
                        </div>
                        <div class="tool-sub">{{ a.group }} · {{ a.tag || a.horizon_label }}</div>
                      </div>
                    </div>
                  </td>
                  <td class="r num">
                    <span class="rt-ret" :class="clsOf(a.day_pct)">{{ fmtPct(a.day_pct) }}</span>
                    <div class="rt-mini-pnl" :class="clsOf(a.day_pnl)">{{ fmtSignedMoney(a.day_pnl, 0) }}</div>
                  </td>
                  <td class="r num">
                    <span class="rt-ret lg" :class="clsOf(a.total_pct)">{{ fmtPct(a.total_pct) }}</span>
                    <div class="rt-mini-pnl" :class="clsOf(a.total_pnl)">{{ fmtSignedMoney(a.total_pnl, 0) }}</div>
                  </td>
                  <td class="r num">
                    <template v-if="a.backtest.available">
                      <span class="rt-ret plain" :class="clsOf(a.backtest.ann_ret)">{{ fmtPct(a.backtest.ann_ret) }}</span>
                      <div class="tool-sub">区间 {{ fmtPct(a.backtest.total_ret) }}</div>
                    </template>
                    <template v-else>
                      <span class="muted">—</span>
                      <div class="tool-sub">无历史回测</div>
                    </template>
                  </td>
                  <td class="r num">
                    <span v-if="a.backtest.available" :class="clsOf(a.backtest.max_dd)">{{ fmtPct(a.backtest.max_dd) }}</span>
                    <span v-else class="muted">—</span>
                  </td>
                  <td class="r num">
                    <template v-if="a.backtest.available">
                      <b>{{ fmtNum(a.backtest.sharpe) }}</b>
                      <div class="tool-sub">第 {{ sharpeRankOf(a.id) }} 名</div>
                    </template>
                    <span v-else class="muted">—</span>
                  </td>
                  <td class="r num">
                    <span v-if="a.backtest.available">{{ fmtPct(a.backtest.win_rate, 1, false) }}</span>
                    <span v-else class="muted">—</span>
                  </td>
                  <td class="r num">
                    {{ fmtPct(a.position_ratio, 1, false) }}
                    <div class="tool-sub">{{ a.position_count }} 只持仓</div>
                  </td>
                  <td>
                    <button type="button" class="tool-btn sm primary" @click.stop="selectStrategy(a.id)">交易台 →</button>
                  </td>
                </tr>
                <tr v-if="!pagedRank.length">
                  <td colspan="10" class="tool-empty">没有符合条件的策略账户</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="rt-mobile-rank">
            <div
              v-for="a in pagedRank"
              :key="a.id"
              class="rt-mobile-card"
              role="button"
              tabindex="0"
              @click="selectStrategy(a.id)"
              @keydown.enter="selectStrategy(a.id)"
            >
              <div class="rt-mc-head">
                <span class="rt-rank-no" :class="{ top1: rankOf(a.id) === 1, top2: rankOf(a.id) === 2, top3: rankOf(a.id) === 3 }">{{ rankOf(a.id) }}</span>
                <span class="rt-acc-dot" :style="{ background: a.color }" />
                <div class="rt-mc-name">
                  <b>{{ a.displayName }}</b>
                  <small>{{ a.group }} · {{ a.tag || a.horizon_label }}</small>
                </div>
                <button type="button" class="rt-star" :class="{ on: prefOf(a.id).pinned }" :title="prefOf(a.id).pinned ? '取消置顶' : '置顶关注'" @click.stop="togglePin(a.id)">
                  {{ prefOf(a.id).pinned ? '★' : '☆' }}
                </button>
              </div>
              <div class="rt-mc-grid">
                <div>
                  <span>今日收益率</span>
                  <b class="rt-ret sm" :class="clsOf(a.day_pct)">{{ fmtPct(a.day_pct) }}</b>
                  <small :class="clsOf(a.day_pnl)">{{ fmtSignedMoney(a.day_pnl, 0) }}</small>
                </div>
                <div>
                  <span>模拟累计</span>
                  <b class="rt-ret sm" :class="clsOf(a.total_pct)">{{ fmtPct(a.total_pct) }}</b>
                  <small :class="clsOf(a.total_pnl)">{{ fmtSignedMoney(a.total_pnl, 0) }}</small>
                </div>
                <div>
                  <span>回测年化</span>
                  <b v-if="a.backtest.available" :class="clsOf(a.backtest.ann_ret)">{{ fmtPct(a.backtest.ann_ret) }}</b>
                  <b v-else class="muted">—</b>
                  <small v-if="a.backtest.available">区间 {{ fmtPct(a.backtest.total_ret) }}</small>
                  <small v-else>无历史回测</small>
                </div>
                <div>
                  <span>夏普 / 回撤</span>
                  <b>{{ a.backtest.available ? fmtNum(a.backtest.sharpe) : '—' }}</b>
                  <small v-if="a.backtest.available">回撤 {{ fmtPct(a.backtest.max_dd) }}</small>
                  <small v-else>仅前向模拟</small>
                </div>
              </div>
              <div class="rt-mc-foot">
                <span>仓位 {{ fmtPct(a.position_ratio, 1, false) }} · {{ a.position_count }} 只持仓</span>
                <span class="rt-mc-go">进入交易台 →</span>
              </div>
            </div>
            <div v-if="!pagedRank.length" class="tool-empty">没有符合条件的策略账户</div>
          </div>

          <div class="tool-pager">
            <button class="tool-btn sm" type="button" :disabled="rankPage <= 1" @click="rankPage -= 1">上一页</button>
            <span class="num">第 {{ rankPage }} / {{ rankPages }} 页</span>
            <button class="tool-btn sm" type="button" :disabled="rankPage >= rankPages" @click="rankPage += 1">下一页</button>
            <span>每页 {{ RANK_PAGE_SIZE }} 套</span>
          </div>
          <p class="rt-footnote">
            指标说明：回测年化/最大回撤/夏普/胜率来自近一年日线历史回测（含交易成本），仅部分策略有样本；模拟累计收益率 =（实时权益 − 初始 100 万）÷ 初始 100 万，自模拟盘创建日起算。
          </p>
        </section>
      </template>

      <!-- 单策略交易台：同花顺风格，一次只看一套策略 -->
      <template v-else-if="selectedAccount">
        <div class="rt-terminal">
          <aside class="tool-card rt-watch">
            <div class="rt-watch-head">
              <h3>策略列表 <span class="tool-sub">{{ watchStrategies.length }} 套</span></h3>
              <input v-model="watchQ" class="tool-input" type="search" placeholder="搜索策略" />
            </div>
            <div class="rt-watch-list">
              <button
                v-for="a in watchStrategies"
                :key="a.id"
                type="button"
                class="rt-watch-item"
                :class="{ on: a.id === selectedAccount.id }"
                @click="selectStrategy(a.id, false)"
              >
                <span class="rt-acc-dot" :style="{ background: a.color }" />
                <span class="rt-watch-main">
                  <span class="rt-watch-name">{{ a.displayName }} <i v-if="prefOf(a.id).pinned" class="rt-pin-dot">★</i></span>
                  <small>{{ a.group }}</small>
                </span>
                <span class="rt-watch-nums num">
                  <b :class="clsOf(a.day_pct)">{{ fmtPct(a.day_pct) }}</b>
                  <small :class="clsOf(a.total_pct)">累计 {{ fmtPct(a.total_pct) }}</small>
                </span>
              </button>
              <div v-if="!watchStrategies.length" class="tool-empty">没有匹配的策略</div>
            </div>
            <p class="rt-watch-foot">列表为独立账户，红涨绿跌；点击切换策略，收益互不相加。</p>
          </aside>

          <section class="rt-detail">
            <div class="tool-card rt-account-head">
              <div class="rt-ah-top">
                <div class="rt-ah-title">
                  <span class="rt-acc-dot big" :style="{ background: selectedAccount.color }" />
                  <div>
                    <div class="rt-ah-name">
                      <h2>{{ selectedAccount.displayName }}</h2>
                      <span v-if="selectedAccount.alias" class="tool-sub">原始名称：{{ selectedAccount.name }}</span>
                      <span v-if="prefOf(selectedAccount.id).hidden" class="tool-tag">已隐藏</span>
                    </div>
                    <div class="rt-ah-sub">
                      <span class="tool-tag brand">{{ selectedAccount.group }}</span>
                      <span>{{ selectedAccount.tag || selectedAccount.horizon_label }}</span>
                      <span>最近信号日 {{ selectedAccount.last_signal_date || '—' }}</span>
                    </div>
                  </div>
                </div>
                <div class="rt-ah-actions">
                  <button type="button" class="tool-btn sm" :class="{ primary: prefOf(selectedAccount.id).pinned }" @click="togglePin(selectedAccount.id)">
                    {{ prefOf(selectedAccount.id).pinned ? '★ 已置顶' : '☆ 置顶' }}
                  </button>
                  <button type="button" class="tool-btn sm" @click="toggleHidden(selectedAccount.id)">
                    {{ prefOf(selectedAccount.id).hidden ? '恢复显示' : '隐藏账户' }}
                  </button>
                  <button type="button" class="tool-btn sm" @click="detailTab = 'rules'">策略规则</button>
                  <button type="button" class="tool-btn sm" @click="tab = 'rank'">返回排行</button>
                </div>
              </div>
            </div>

            <div class="rt-asset-grid">
              <div class="rt-asset-tile">
                <div class="k">总资产</div>
                <div class="v num">{{ fmtMoney(selectedAccount.equity) }}</div>
                <div class="n">可用 {{ fmtBig(selectedAccount.cash) }} · 持仓市值 {{ fmtBig(selectedAccount.market_value) }}</div>
              </div>
              <div class="rt-asset-tile">
                <div class="k">今日盈亏 <span class="rt-live-tag">实时</span></div>
                <div class="v num" :class="clsOf(selectedAccount.day_pnl)">{{ fmtSignedMoney(selectedAccount.day_pnl) }}</div>
                <div class="n">
                  <span class="rt-ret sm" :class="clsOf(selectedAccount.day_pct)">{{ fmtPct(selectedAccount.day_pct) }}</span>
                  · 日初基准 {{ fmtBig(selectedAccount.day_start_equity) }}
                </div>
              </div>
              <div class="rt-asset-tile">
                <div class="k">模拟累计盈亏</div>
                <div class="v num" :class="clsOf(selectedAccount.total_pnl)">{{ fmtSignedMoney(selectedAccount.total_pnl) }}</div>
                <div class="n">
                  <span class="rt-ret sm" :class="clsOf(selectedAccount.total_pct)">{{ fmtPct(selectedAccount.total_pct) }}</span>
                  · 初始 {{ fmtBig(selectedAccount.initial) }}
                </div>
              </div>
              <div class="rt-asset-tile">
                <div class="k">当前仓位</div>
                <div class="v num">{{ fmtPct(selectedAccount.position_ratio, 1, false) }}</div>
                <div class="n">持仓 {{ selectedAccount.position_count }} 只 · 今日委托 {{ selectedAccount.orders_today }} / 成交 {{ selectedAccount.trades_today }}</div>
              </div>
            </div>

            <section v-if="selectedAccount.backtest.available" class="tool-card rt-bt-card">
              <div class="rt-card-head">
                <h3>算法体检 · 近一年回测 <span class="tool-sub">{{ btWindowText }}</span></h3>
                <span class="tool-sub">回测夏普排名第 {{ sharpeRankOf(selectedAccount.id) || '—' }} / {{ backtestCount }}</span>
              </div>
              <div class="rt-bt-grid">
                <div>
                  <span>年化收益</span>
                  <b class="num" :class="clsOf(selBt.ann_ret)">{{ fmtPct(selBt.ann_ret) }}</b>
                  <small>区间 {{ fmtPct(selBt.total_ret) }}</small>
                </div>
                <div>
                  <span>最大回撤</span>
                  <b class="num" :class="clsOf(selBt.max_dd)">{{ fmtPct(selBt.max_dd) }}</b>
                  <small>回撤越浅越稳</small>
                </div>
                <div>
                  <span>夏普比率</span>
                  <b class="num">{{ fmtNum(selBt.sharpe) }}</b>
                  <small>风险调整后收益</small>
                </div>
                <div>
                  <span>胜率</span>
                  <b class="num">{{ fmtPct(selBt.win_rate, 1, false) }}</b>
                  <small>盈利交易占比</small>
                </div>
                <div>
                  <span>盈亏比</span>
                  <b class="num">{{ fmtNum(selBt.profit_factor) }}</b>
                  <small>总盈利 ÷ 总亏损</small>
                </div>
                <div>
                  <span>交易次数</span>
                  <b class="num">{{ fmtInt(selBt.trades) }}</b>
                  <small>平均持有 {{ fmtNum(selBt.avg_hold, 1) }} 天</small>
                </div>
              </div>
              <div class="rt-bt-compare">
                <span>同期 {{ benchmarkBT.name || '沪深300ETF' }}：<b class="num" :class="clsOf(bmTotalRet)">{{ fmtPct(bmTotalRet) }}</b></span>
                <span>本策略超额：<b class="num" :class="clsOf(selExcess)">{{ fmtPct(selExcess) }}</b></span>
                <span>参考解读：{{ algoVerdict }}</span>
              </div>
            </section>
            <div v-else class="rt-notice">
              该策略暂无近一年历史回测（仅前向模拟跟踪），无法用回测夏普评估算法；请继续观察下面的模拟盘净值与持仓。
            </div>

            <section class="tool-card rt-chart-card">
              <div class="rt-card-head">
                <h3>净值曲线 <span class="tool-sub">{{ chartMode === 'backtest' ? '回测净值 · 近一年' : `模拟盘净值 · ${liveCurve.length} 个点` }}</span></h3>
                <div class="rt-chart-tools">
                  <div class="rt-seg">
                    <button type="button" :class="{ on: chartMode === 'backtest' }" :disabled="!selectedAccount.backtest.available" @click="chartMode = 'backtest'">回测净值</button>
                    <button type="button" :class="{ on: chartMode === 'live' }" @click="chartMode = 'live'">模拟盘</button>
                  </div>
                  <span v-if="chartMode === 'backtest'" class="rt-legend">
                    <i class="solid" :style="{ background: selectedAccount.color }" />本策略
                    <i class="dash" />沪深300ETF
                  </span>
                </div>
              </div>
              <div class="rt-chart">
                <svg v-if="chartMode === 'backtest' && btChart" :viewBox="`0 0 ${CHART_W} ${CHART_H}`" preserveAspectRatio="none" role="img" aria-label="策略回测净值曲线">
                  <defs>
                    <linearGradient id="rt-bt-grad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" :stop-color="selectedAccount.color" stop-opacity=".16" />
                      <stop offset="100%" :stop-color="selectedAccount.color" stop-opacity="0" />
                    </linearGradient>
                  </defs>
                  <g v-for="g in btChart.grid" :key="`btg${g.y}`">
                    <line :x1="CHART_PAD_L" :x2="CHART_W - CHART_PAD_R" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" />
                    <text :x="CHART_PAD_L - 6" :y="g.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ g.label }}</text>
                  </g>
                  <line v-if="btChart.baseY != null" :x1="CHART_PAD_L" :x2="CHART_W - CHART_PAD_R" :y1="btChart.baseY" :y2="btChart.baseY" stroke="var(--muted-2)" stroke-dasharray="4 4" />
                  <path v-if="btChart.area" :d="btChart.area" fill="url(#rt-bt-grad)" />
                  <path v-if="btChart.secondaryLine" :d="btChart.secondaryLine" fill="none" stroke="#94a3b8" stroke-width="1.4" stroke-dasharray="4 3" />
                  <path v-if="btChart.line" :d="btChart.line" fill="none" :stroke="selectedAccount.color" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
                  <circle v-if="btChart.last" :cx="btChart.last.x" :cy="btChart.last.y" r="3.5" :fill="selectedAccount.color" stroke="#fff" stroke-width="1.8" />
                  <text v-for="l in btChart.xLabels" :key="l.text + l.x" :x="l.x" :y="CHART_H - 6" :text-anchor="l.anchor" font-size="9" fill="var(--muted-2)">{{ l.text }}</text>
                </svg>
                <svg v-else-if="chartMode === 'live' && liveChart" :viewBox="`0 0 ${CHART_W} ${CHART_H}`" preserveAspectRatio="none" role="img" aria-label="策略模拟盘净值曲线">
                  <defs>
                    <linearGradient id="rt-live-grad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stop-color="#2563eb" stop-opacity=".16" />
                      <stop offset="100%" stop-color="#2563eb" stop-opacity="0" />
                    </linearGradient>
                  </defs>
                  <g v-for="g in liveChart.grid" :key="`lvg${g.y}`">
                    <line :x1="CHART_PAD_L" :x2="CHART_W - CHART_PAD_R" :y1="g.y" :y2="g.y" stroke="var(--line-soft)" />
                    <text :x="CHART_PAD_L - 6" :y="g.y + 3" text-anchor="end" font-size="9" fill="var(--muted-2)">{{ g.label }}</text>
                  </g>
                  <line v-if="liveChart.baseY != null" :x1="CHART_PAD_L" :x2="CHART_W - CHART_PAD_R" :y1="liveChart.baseY" :y2="liveChart.baseY" stroke="var(--muted-2)" stroke-dasharray="4 4" />
                  <path v-if="liveChart.area" :d="liveChart.area" fill="url(#rt-live-grad)" />
                  <path v-if="liveChart.line" :d="liveChart.line" fill="none" stroke="#2563eb" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
                  <circle v-if="liveChart.last" :cx="liveChart.last.x" :cy="liveChart.last.y" r="3.5" fill="#2563eb" stroke="#fff" stroke-width="1.8" />
                  <text v-for="l in liveChart.xLabels" :key="l.text + l.x" :x="l.x" :y="CHART_H - 6" :text-anchor="l.anchor" font-size="9" fill="var(--muted-2)">{{ l.text }}</text>
                </svg>
                <div v-else class="rt-chart-empty">暂无净值数据</div>
              </div>
              <div v-if="chartMode === 'backtest' && selectedAccount.backtest.available" class="rt-chart-stats">
                <span>当前净值 <b class="num">{{ btLastNav != null ? fmtNum(btLastNav, 3) : '—' }}</b></span>
                <span>区间收益 <b class="num" :class="clsOf(selBt.total_ret)">{{ fmtPct(selBt.total_ret) }}</b></span>
                <span>基准收益 <b class="num" :class="clsOf(bmTotalRet)">{{ fmtPct(bmTotalRet) }}</b></span>
                <span>超额 <b class="num" :class="clsOf(selExcess)">{{ fmtPct(selExcess) }}</b></span>
                <span v-if="btChart">区间最高 <b class="num">{{ fmtNum(btChart.high, 3) }}</b> / 最低 <b class="num">{{ fmtNum(btChart.low, 3) }}</b></span>
              </div>
              <div v-else class="rt-chart-stats">
                <span>模拟累计 <b class="num" :class="clsOf(selectedAccount.total_pct)">{{ fmtPct(selectedAccount.total_pct) }}</b></span>
                <span>今日 <b class="num" :class="clsOf(selectedAccount.day_pct)">{{ fmtPct(selectedAccount.day_pct) }}</b></span>
                <span>当前净值 <b class="num">{{ fmtNum(selectedAccount.equity / (selectedAccount.initial || 1), 4) }}</b></span>
                <span class="muted">模拟盘历史点较少，随交易日累积延伸</span>
              </div>
            </section>

            <section class="tool-card rt-detail-card">
              <div class="rt-detail-tabs">
                <button type="button" :class="{ on: detailTab === 'positions' }" @click="detailTab = 'positions'">持仓 <span>{{ selectedAccount.position_count }}</span></button>
                <button type="button" :class="{ on: detailTab === 'orders' }" @click="detailTab = 'orders'">委托记录 <span>{{ selectedAccount.ordersAll.length }}</span></button>
                <button type="button" :class="{ on: detailTab === 'trades' }" @click="detailTab = 'trades'">成交记录 <span>{{ selectedAccount.tradesAll.length }}</span></button>
                <button type="button" :class="{ on: detailTab === 'rules' }" @click="detailTab = 'rules'">规则与备注</button>
              </div>

              <div v-if="detailTab === 'positions'" class="rt-scroll">
                <table v-if="selectedAccount.positions.length" class="tool-table rt-table">
                  <thead>
                    <tr>
                      <th>股票</th><th class="r">现价（实时）</th><th class="r">今日涨跌</th>
                      <th class="r">持股</th><th class="r">成本价</th><th class="r">市值</th>
                      <th class="r">今日盈亏</th><th class="r">累计盈亏</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="p in selectedAccount.positions" :key="p.code" class="rt-click-row" @click="openStock(p.code, p.name, p.price, p.prev_close, p.chg_pct)">
                      <td><b>{{ p.name }}</b><div class="tool-sub num">{{ p.code }}</div></td>
                      <td class="r num">
                        <span class="rt-price" :class="[clsOf(p.chg_pct), flashClass(p.tc)]">{{ fmtPrice(p.price) }}</span>
                        <div class="tool-sub">{{ p.live ? '实时' : '快照' }}</div>
                      </td>
                      <td class="r num"><span :class="clsOf(p.chg_pct)">{{ fmtPct(p.chg_pct) }}</span></td>
                      <td class="r num">{{ fmtInt(p.shares) }}</td>
                      <td class="r num">{{ fmtPrice(p.cost_price) }}</td>
                      <td class="r num"><b>{{ fmtMoney(p.market_value, 0) }}</b></td>
                      <td class="r num"><span :class="clsOf(p.today_pnl)">{{ fmtSignedMoney(p.today_pnl, 0) }}</span></td>
                      <td class="r num">
                        <div :class="clsOf(p.pnl)">{{ fmtSignedMoney(p.pnl, 0) }}</div>
                        <div class="tool-sub" :class="clsOf(p.pnl_pct)">{{ fmtPct(p.pnl_pct) }}</div>
                      </td>
                    </tr>
                  </tbody>
                </table>
                <div v-else class="tool-empty">该策略当前空仓。</div>
              </div>

              <div v-else-if="detailTab === 'orders'" class="rt-scroll">
                <table v-if="selectedAccount.ordersAll.length" class="tool-table rt-table">
                  <thead>
                    <tr>
                      <th>时间</th><th>方向</th><th>股票</th><th class="r">委托 / 成交</th>
                      <th class="r">金额 / 费用</th><th>状态</th><th class="r">现价 / 较成交</th><th>原因</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(o, i) in selectedAccount.ordersAll" :key="o.order_id || i" class="rt-click-row" @click="openStock(o.code, o.name, orderLivePrice(o), orderLivePrice(o), orderLivePct(o) ?? undefined)">
                      <td><b class="num">{{ o.time || '—' }}</b><div class="tool-sub">{{ o.date }} · 信号 {{ o.signal_date || '—' }}</div></td>
                      <td><span class="tool-tag" :class="o.side === 'BUY' ? 'up' : 'down'">{{ o.side === 'BUY' ? '买入' : '卖出' }}</span></td>
                      <td><b>{{ o.name }}</b><div class="tool-sub num">{{ o.code }}</div></td>
                      <td class="r num">
                        <div>{{ orderFillText(o) }}</div>
                        <div class="tool-sub">{{ o.price_basis || '' }}</div>
                      </td>
                      <td class="r num">
                        <div>{{ o.status === 'FILLED' ? fmtMoney(o.amount, 0) : (o.order_amount != null ? fmtMoney(o.order_amount, 0) : '—') }}</div>
                        <div class="tool-sub">费 {{ o.fee != null ? fmtMoney(o.fee, 2) : '—' }}</div>
                      </td>
                      <td><span class="tool-tag" :class="orderStatusClass(o.status)">{{ statusLabel(o.status) }}</span></td>
                      <td class="r num">
                        <template v-if="liveQuoteOf(o.code)">
                          <div>{{ fmtPrice(liveQuoteOf(o.code)?.price) }}</div>
                          <div class="tool-sub" :class="clsOf(orderLivePct(o))">{{ fmtPct(orderLivePct(o)) }}</div>
                        </template>
                        <span v-else class="muted">—</span>
                      </td>
                      <td class="wrap">
                        {{ o.status === 'SKIPPED' ? (o.skip_reason || '—') : (o.reason || '—') }}
                        <div v-if="o.pnl != null" class="tool-sub">
                          已实现 <span :class="clsOf(o.pnl)">{{ fmtSignedMoney(o.pnl, 0) }}（{{ fmtPct(o.pnl_pct) }}）</span>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
                <div v-else class="tool-empty">该策略暂无委托记录。</div>
              </div>

              <div v-else-if="detailTab === 'trades'" class="rt-scroll">
                <table v-if="selectedAccount.tradesAll.length" class="tool-table rt-table">
                  <thead>
                    <tr>
                      <th>时间</th><th>方向</th><th>股票</th><th class="r">成交价 × 股数</th>
                      <th class="r">成交额 / 费用</th><th class="r">已实现盈亏</th><th class="r">现价较成交</th><th>原因</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(t, i) in selectedAccount.tradesAll" :key="t.trade_id || i" class="rt-click-row" @click="openStock(t.code, t.name, orderLivePrice(t), orderLivePrice(t), tradeVsFill(t) ?? undefined)">
                      <td><b class="num">{{ t.time || '—' }}</b><div class="tool-sub">{{ t.date }} · 信号 {{ t.signal_date || '—' }}</div></td>
                      <td><span class="tool-tag" :class="t.side === 'BUY' ? 'up' : 'down'">{{ t.side === 'BUY' ? '买入' : '卖出' }}</span></td>
                      <td><b>{{ t.name }}</b><div class="tool-sub num">{{ t.code }}</div></td>
                      <td class="r num">{{ fmtPrice(t.price) }} × {{ fmtInt(t.shares) }}</td>
                      <td class="r num">{{ fmtMoney(t.amount, 0) }}<div class="tool-sub">费 {{ t.fee != null ? fmtMoney(t.fee, 2) : '—' }}</div></td>
                      <td class="r num">
                        <template v-if="t.pnl != null">
                          <div :class="clsOf(t.pnl)">{{ fmtSignedMoney(t.pnl, 0) }}</div>
                          <div class="tool-sub" :class="clsOf(t.pnl_pct)">{{ fmtPct(t.pnl_pct) }}</div>
                        </template>
                        <span v-else class="muted">—</span>
                      </td>
                      <td class="r num">
                        <span v-if="tradeVsFill(t) != null" :class="clsOf(tradeVsFill(t))">{{ fmtPct(tradeVsFill(t)) }}</span>
                        <span v-else class="muted">—</span>
                      </td>
                      <td class="wrap">{{ t.reason || '—' }}</td>
                    </tr>
                  </tbody>
                </table>
                <div v-else class="tool-empty">该策略暂无成交记录。</div>
              </div>

              <div v-else class="rt-rules">
                <div class="rt-rule-grid">
                  <div><span>分组</span><b>{{ selectedAccount.group }}</b></div>
                  <div><span>期限标签</span><b>{{ selectedAccount.horizon_label || '—' }}</b></div>
                  <div><span>调仓周期</span><b>{{ selectedAccount.rebalance_days ? `${selectedAccount.rebalance_days} 个交易日` : '—' }}</b></div>
                  <div><span>止损线</span><b>{{ selectedAccount.stop_loss ? fmtPct(selectedAccount.stop_loss * 100, 1, false) : '按策略规则' }}</b></div>
                  <div><span>最近信号日</span><b class="num">{{ selectedAccount.last_signal_date || '—' }}</b></div>
                  <div><span>持仓标的</span><b>{{ selectedAccount.position_count }} 只</b></div>
                  <div><span>委托 / 成交记录</span><b>{{ selectedAccount.ordersAll.length }} / {{ selectedAccount.tradesAll.length }}</b></div>
                  <div><span>模拟盘初始资金</span><b class="num">{{ fmtMoney(selectedAccount.initial, 0) }}</b></div>
                </div>
                <p v-if="selectedAccount.rule" class="rt-rule-text"><b>选股 / 调仓规则：</b>{{ selectedAccount.rule }}</p>
                <p v-if="selectedAccount.regime_rule" class="rt-rule-text"><b>大盘过滤：</b>{{ selectedAccount.regime_rule }}</p>
                <p v-if="selectedAccount.stop_rule" class="rt-rule-text"><b>止损 / 卖出：</b>{{ selectedAccount.stop_rule }}</p>
                <p v-if="selectedAccount.bias_note" class="rt-bias">风险提示：{{ selectedAccount.bias_note }}</p>

                <div class="rt-pref">
                  <h4>本机账户备注</h4>
                  <div class="rt-pref-row">
                    <label>自定义别名</label>
                    <input v-model="aliasDraft" class="tool-input" type="text" maxlength="24" placeholder="例如：短线主力账户" />
                  </div>
                  <div class="rt-pref-row">
                    <label>备注</label>
                    <textarea v-model="noteDraft" class="rt-textarea" rows="2" maxlength="200" placeholder="记录你对这套策略的观察（仅保存在本机浏览器）" />
                  </div>
                  <div class="rt-pref-foot">
                    <span class="tool-sub">别名、备注、置顶和隐藏都只保存在本机浏览器，不会改动模拟盘原始数据。</span>
                    <button type="button" class="tool-btn sm primary" @click="savePrefs">保存</button>
                  </div>
                </div>
              </div>
            </section>
          </section>
        </div>
      </template>

      <p class="tool-foot">
        实时行情来自腾讯公开行情接口（浏览器端直连，交易时段 5 秒刷新，休市自动降频）；各策略账户成交与委托由交易日定时任务写入静态快照，
        页面实时叠加最新价重算各自权益。模拟盘不构成投资建议。
      </p>
    </template>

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
  AccountHistoryPoint, BacktestData, LiveQuote, RealtimePaperPayload, RealtimePosition, RealtimeOrder, RealtimeTrade, StockFallback,
} from '~/types/realtime'
import {
  isTradingPhase, pollIntervalFor, tcOf, useLiveQuotes, useMarketClock,
} from '~/composables/useLiveQuotes'
import {
  clsOf, fmtBig, fmtInt, fmtMoney, fmtNum, fmtPct, fmtPrice, fmtSignedMoney, statusLabel,
} from '~/utils/quant'

useHead({ title: '量化交易台 · AlphaScope' })

const RANK_PAGE_SIZE = 20
const PREFS_KEY = 'alphascope:realtime-account-prefs:v1'
const LAST_SID_KEY = 'alphascope:realtime-selected-strategy:v1'

interface AccountPref { pinned?: boolean; alias?: string; note?: string; hidden?: boolean }
type DetailTab = 'positions' | 'orders' | 'trades' | 'rules'
interface StrategyPosition {
  code: string
  tc: string
  name: string
  shares: number
  available_shares: number
  cost_price: number
  price: number
  prev_close: number
  market_value: number
  pnl: number
  pnl_pct: number
  today_pnl: number
  chg_pct: number
  live: boolean
  entry_date?: string
  signal_date?: string
}
interface StrategyView {
  id: string
  name: string
  alias: string
  displayName: string
  color: string
  group: string
  horizon_label: string
  horizon: string
  kind: string
  tag: string
  rule: string
  stop_rule: string
  regime_rule: string
  bias_note: string
  rebalance_days: number | null
  stop_loss: number | null
  cash: number
  initial: number
  day_start_equity: number
  market_value: number
  equity: number
  day_pnl: number
  day_pct: number
  total_pnl: number
  total_pct: number
  cash_ratio: number
  position_ratio: number
  positions: StrategyPosition[]
  position_count: number
  orders_today: number
  trades_today: number
  ordersAll: RealtimeOrder[]
  tradesAll: RealtimeTrade[]
  history: AccountHistoryPoint[]
  last_signal_date: string
  note: string
  backtest: BacktestData
}
interface ChartPoint { x: number; y: number }

const runtimeBase = useRuntimeConfig().app.baseURL || '/'
const baseUrl = runtimeBase.endsWith('/') ? runtimeBase : `${runtimeBase}/`
const paperTradingHref = `${baseUrl}paper-trading`
const route = useRoute()

const { data, error, loading, reload } = useClientJson<RealtimePaperPayload>('realtime-paper.json', { cache: false })
const { quotes, loading: quoteLoading, connected, error: quoteError, lastFetchAt, fetchQuotes, dispose } = useLiveQuotes()
const { clock, phase } = useMarketClock()

// ---------- 本机账户偏好：置顶 / 别名 / 备注 / 隐藏 ----------
const prefs = ref<Record<string, AccountPref>>({})
const storedSid = ref('')
const pendingAccount = ref('')
const pendingDetail = ref<DetailTab | ''>('')
function loadPrefs() {
  try {
    const raw = localStorage.getItem(PREFS_KEY)
    if (raw) prefs.value = JSON.parse(raw) || {}
    storedSid.value = localStorage.getItem(LAST_SID_KEY) || ''
  } catch {
    prefs.value = {}
    storedSid.value = ''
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
function liveQuoteOf(code: string): LiveQuote | null {
  return validQuote(tcOf(code))
}
const connectionLabel = computed(() => {
  if (quoteError.value) return '行情连接失败 · 显示快照价'
  if (quoteLoading.value && !lastFetchAt.value) return '正在连接实时行情…'
  if (!connected.value) return '等待首次实时行情'
  if (isHolidayLike.value) return '休市 · 已连接行情'
  if (isTradingPhase(phase.value)) return `实时行情已连接 · 每 ${pollIntervalFor(phase.value) / 1000} 秒刷新 · ${countdown.value}s 后更新`
  return `实时行情已连接 · 休市每 ${pollIntervalFor(phase.value) / 1000} 秒刷新 · ${countdown.value}s 后更新`
})
const lastQuoteLabel = computed(() => {
  let max = ''
  for (const q of Object.values(quotes.value)) if (q.quoteTime && q.quoteTime > max) max = q.quoteTime
  return max || data.value?.last_quote_time || '—'
})
const benchQuote = computed(() => validQuote('sh510300'))
const benchLivePrice = computed(() => benchQuote.value?.price ?? data.value?.bench?.price ?? 0)
const benchPct = computed(() => benchQuote.value?.pct ?? data.value?.bench?.pct ?? 0)

// ---------- 实时行情闪烁 ----------
const flash = ref<Record<string, string>>({})
const flashTimers = new Map<string, ReturnType<typeof setTimeout>>()
watch(quotes, (nq, oq) => {
  if (!oq || !nq) return
  for (const tc of Object.keys(nq)) {
    const oldP = oq[tc]?.price
    const newP = nq[tc]?.price
    if (oldP && newP && newP !== oldP) {
      flash.value = { ...flash.value, [tc]: newP > oldP ? 'up' : 'down' }
      const prevTimer = flashTimers.get(tc)
      if (prevTimer) clearTimeout(prevTimer)
      flashTimers.set(tc, setTimeout(() => {
        const next = { ...flash.value }
        delete next[tc]
        flash.value = next
        flashTimers.delete(tc)
      }, 1100))
    }
  }
})
function flashClass(tc: string): string {
  const dir = flash.value[tc]
  return dir ? `flash-${dir}` : ''
}

// ---------- 订单 / 成交索引 ----------
const ordersForSession = computed(() => {
  const day = sessionDate.value
  const list = data.value?.orders || []
  return day ? list.filter((o) => o.date === day) : list
})
const allTradesSource = computed<RealtimeTrade[]>(() => {
  const src = data.value?.trades || []
  if (src.length) return src
  const out: RealtimeTrade[] = []
  for (const o of data.value?.orders || []) {
    if (o.status !== 'FILLED' || !o.fill_price) continue
    out.push({
      trade_id: o.order_id, date: o.date, time: o.time, signal_date: o.signal_date, sid: o.sid, sname: o.sname,
      side: o.side, code: o.code, name: o.name, price: o.fill_price, shares: o.fill_shares, amount: o.amount,
      fee: o.fee, pnl: o.pnl, pnl_pct: o.pnl_pct, reason: o.reason,
    })
  }
  return out
})
function sortOrdersDesc(list: RealtimeOrder[]): RealtimeOrder[] {
  return list.slice().sort((a, b) => `${b.date} ${b.time || ''}`.localeCompare(`${a.date} ${a.time || ''}`))
}
function sortTradesDesc(list: RealtimeTrade[]): RealtimeTrade[] {
  return list.slice().sort((a, b) => `${b.date} ${b.time || ''}`.localeCompare(`${a.date} ${a.time || ''}`))
}
const ordersBySid = computed(() => {
  const map: Record<string, RealtimeOrder[]> = {}
  for (const o of data.value?.orders || []) {
    const sid = o.sid || ''
    if (!map[sid]) map[sid] = []
    map[sid].push(o)
  }
  for (const sid of Object.keys(map)) map[sid] = sortOrdersDesc(map[sid] || [])
  return map
})
const tradesBySid = computed(() => {
  const map: Record<string, RealtimeTrade[]> = {}
  for (const t of allTradesSource.value) {
    const sid = t.sid || ''
    if (!map[sid]) map[sid] = []
    map[sid].push(t)
  }
  for (const sid of Object.keys(map)) map[sid] = sortTradesDesc(map[sid] || [])
  return map
})
const ordersTodayBySid = computed(() => {
  const map: Record<string, number> = {}
  for (const o of ordersForSession.value) {
    const sid = o.sid || ''
    map[sid] = (map[sid] || 0) + 1
  }
  return map
})
const tradesTodayBySid = computed(() => {
  const map: Record<string, number> = {}
  for (const t of allTradesSource.value) {
    if (t.date !== sessionDate.value) continue
    const sid = t.sid || ''
    map[sid] = (map[sid] || 0) + 1
  }
  return map
})

// ---------- 每个策略各自计算资产与实时盈亏 ----------
function buildPosition(codeKey: string, p: RealtimePosition): StrategyPosition {
  const code = codeKey || ''
  const tc = p.tc || tcOf(code)
  const q = validQuote(tc)
  const shares = Number(p.shares || 0)
  const cost = Number(p.cost_price || 0)
  const snapPrice = Number(p.price || cost || 0)
  const price = q?.price ?? snapPrice
  const prev = q?.prev || Number(p.prev_close || snapPrice)
  const marketValue = price * shares
  return {
    code,
    tc,
    name: p.name || code,
    shares,
    available_shares: Number(p.available_shares || 0),
    cost_price: cost,
    price,
    prev_close: prev,
    market_value: marketValue,
    pnl: (price - cost) * shares,
    pnl_pct: cost > 0 ? (price / cost - 1) * 100 : 0,
    today_pnl: (price - prev) * shares,
    chg_pct: prev > 0 ? (price / prev - 1) * 100 : 0,
    live: Boolean(q),
    entry_date: p.entry_date,
    signal_date: p.signal_date,
  }
}

const accountViews = computed<StrategyView[]>(() => {
  const accounts = data.value?.accounts || {}
  return Object.entries(accounts).map(([id, acc]) => {
    const posMap = acc.positions || {}
    const positions = Object.entries(posMap)
      .map(([codeKey, p]) => buildPosition(codeKey, p))
      .sort((a, b) => b.market_value - a.market_value)
    if (useStaleBaseline.value && positions.length === 0) {
      /* 空仓策略直接用快照权益即可 */
    }
    const cash = Number(acc.cash || 0)
    const initial = Number(acc.initial || 1_000_000)
    const marketValue = positions.reduce((s, p) => s + p.market_value, 0)
    const equity = cash + marketValue
    const baseline = useStaleBaseline.value
      ? Number(acc.equity || acc.day_start_equity || equity)
      : Number(acc.day_start_equity || acc.equity || initial)
    const dayPnl = equity - baseline
    const totalPnl = equity - initial
    const pref = prefOf(id)
    const ordersAll = ordersBySid.value[id] || []
    const tradesAll = tradesBySid.value[id] || []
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
      rebalance_days: acc.rebalance_days ?? null,
      stop_loss: acc.stop_loss ?? null,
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
      positions,
      position_count: positions.length,
      orders_today: ordersTodayBySid.value[id] ?? acc.orders_today ?? 0,
      trades_today: tradesTodayBySid.value[id] ?? acc.trades_today ?? 0,
      ordersAll,
      tradesAll,
      history: acc.history || [],
      last_signal_date: acc.last_signal_date || '',
      note: pref.note || '',
      backtest: acc.backtest?.available ? acc.backtest : { available: false, curve: [] },
    }
  })
})
const accountsById = computed(() => {
  const map: Record<string, StrategyView> = {}
  for (const a of accountViews.value) map[a.id] = a
  return map
})
const totalStrategies = computed(() => accountViews.value.length)
const backtestCount = computed(() => accountViews.value.filter((a) => a.backtest.available).length)
const positiveBacktestCount = computed(() => accountViews.value.filter((a) => a.backtest.available && (a.backtest.total_ret ?? 0) > 0).length)
const benchmarkBT = computed(() => data.value?.benchmark_backtest || {})
const bmTotalRet = computed<number | null>(() => benchmarkBT.value.metrics?.total_ret ?? null)
const beatBenchmarkCount = computed(() => accountViews.value.filter((a) => {
  if (!a.backtest.available || a.backtest.total_ret == null || bmTotalRet.value == null) return false
  return a.backtest.total_ret > bmTotalRet.value
}).length)

// 回测夏普排名（仅统计有历史回测的策略）
const sharpeRanks = computed<Record<string, number>>(() => {
  const sorted = accountViews.value
    .filter((a) => a.backtest.available && a.backtest.sharpe != null)
    .slice()
    .sort((a, b) => (b.backtest.sharpe ?? -999) - (a.backtest.sharpe ?? -999) || (b.backtest.ann_ret ?? -999) - (a.backtest.ann_ret ?? -999))
  const out: Record<string, number> = {}
  sorted.forEach((a, i) => { out[a.id] = i + 1 })
  return out
})
function sharpeRankOf(id: string): number | null {
  return sharpeRanks.value[id] ?? null
}
const topBySharpe = computed<StrategyView | null>(() => {
  const sorted = accountViews.value
    .filter((a) => a.backtest.available && a.backtest.sharpe != null)
    .slice()
    .sort((a, b) => (b.backtest.sharpe ?? -999) - (a.backtest.sharpe ?? -999) || (b.backtest.ann_ret ?? -999) - (a.backtest.ann_ret ?? -999))
  return sorted[0] || null
})

// ---------- 排行筛选、排序与分页 ----------
const tab = ref<'rank' | 'terminal'>('rank')
const rankQ = ref('')
const rankGroup = ref('')
const rankSort = ref<'sharpe' | 'ann' | 'mdd' | 'win' | 'today' | 'total' | 'name'>('sharpe')
const showHidden = ref(false)
const rankPage = ref(1)
const rankGroups = computed(() => {
  const out: string[] = []
  for (const a of accountViews.value) if (a.group && !out.includes(a.group)) out.push(a.group)
  return out
})
function compareBySort(sort: typeof rankSort.value, a: StrategyView, b: StrategyView): number {
  const numOr = (v: number | null | undefined, fallback: number) => (typeof v === 'number' && Number.isFinite(v) ? v : fallback)
  if (sort === 'sharpe') return numOr(b.backtest.sharpe, -999) - numOr(a.backtest.sharpe, -999) || numOr(b.backtest.ann_ret, -999) - numOr(a.backtest.ann_ret, -999)
  if (sort === 'ann') return numOr(b.backtest.ann_ret, -999) - numOr(a.backtest.ann_ret, -999) || numOr(b.backtest.sharpe, -999) - numOr(a.backtest.sharpe, -999)
  if (sort === 'mdd') return numOr(b.backtest.max_dd, -999) - numOr(a.backtest.max_dd, -999)
  if (sort === 'win') return numOr(b.backtest.win_rate, -999) - numOr(a.backtest.win_rate, -999)
  if (sort === 'today') return b.day_pct - a.day_pct || b.total_pct - a.total_pct
  if (sort === 'total') return b.total_pct - a.total_pct || b.day_pct - a.day_pct
  return a.displayName.localeCompare(b.displayName, 'zh-CN')
}
const sortedVisible = computed(() => accountViews.value
  .filter((a) => showHidden.value || !prefOf(a.id).hidden)
  .slice()
  .sort((a, b) => compareBySort(rankSort.value, a, b)))
const rankOrderMap = computed<Record<string, number>>(() => {
  const out: Record<string, number> = {}
  sortedVisible.value.forEach((a, i) => { out[a.id] = i + 1 })
  return out
})
function rankOf(id: string): number {
  return rankOrderMap.value[id] ?? 0
}
const filteredRank = computed(() => {
  const kw = rankQ.value.trim().toLowerCase()
  return sortedVisible.value.filter((a) => {
    if (rankGroup.value && a.group !== rankGroup.value) return false
    if (kw && !`${a.displayName} ${a.name} ${a.alias} ${a.group} ${a.tag} ${a.rule}`.toLowerCase().includes(kw)) return false
    return true
  })
})
const rankPages = computed(() => Math.max(1, Math.ceil(filteredRank.value.length / RANK_PAGE_SIZE)))
const pagedRank = computed(() => filteredRank.value.slice((rankPage.value - 1) * RANK_PAGE_SIZE, rankPage.value * RANK_PAGE_SIZE))
watch([rankQ, rankGroup, rankSort, showHidden], () => { rankPage.value = 1 })
watch(rankPages, (n) => { if (rankPage.value > n) rankPage.value = n })

// ---------- 当前选中的策略 ----------
const selectedSid = ref<string | null>(null)
const selectedAccount = computed<StrategyView | null>(() => {
  if (selectedSid.value && accountsById.value[selectedSid.value]) return accountsById.value[selectedSid.value] || null
  return topBySharpe.value || accountViews.value[0] || null
})
function ensureSelected() {
  const list = accountViews.value
  if (!list.length) return
  const currentOk = selectedSid.value && accountsById.value[selectedSid.value]
  if (currentOk) return
  const prefer = pendingAccount.value && accountsById.value[pendingAccount.value] ? pendingAccount.value : ''
  const saved = storedSid.value && accountsById.value[storedSid.value] ? storedSid.value : ''
  const top = topBySharpe.value?.id || list[0]?.id || null
  if (prefer || saved || top) {
    selectedSid.value = prefer || saved || top
    pendingAccount.value = ''
  }
}
watch(accountViews, ensureSelected)

// ---------- 侧边策略列表 ----------
const watchQ = ref('')
const watchStrategies = computed(() => {
  const kw = watchQ.value.trim().toLowerCase()
  const list = accountViews.value.filter((a) => {
    if (prefOf(a.id).hidden) return false
    if (!kw) return true
    return `${a.displayName} ${a.name} ${a.alias} ${a.group} ${a.tag}`.toLowerCase().includes(kw)
  })
  return list.slice().sort((a, b) => {
    const pa = prefOf(a.id).pinned ? 1 : 0
    const pb = prefOf(b.id).pinned ? 1 : 0
    if (pa !== pb) return pb - pa
    const ra = sharpeRankOf(a.id) ?? 999
    const rb = sharpeRankOf(b.id) ?? 999
    if (ra !== rb) return ra - rb
    return a.displayName.localeCompare(b.displayName, 'zh-CN')
  })
})

// ---------- 策略切换与备注 ----------
const detailTab = ref<DetailTab>('positions')
const aliasDraft = ref('')
const noteDraft = ref('')
function syncDrafts() {
  const a = selectedAccount.value
  if (!a) { aliasDraft.value = ''; noteDraft.value = ''; return }
  const pref = prefOf(a.id)
  aliasDraft.value = pref.alias || ''
  noteDraft.value = pref.note || ''
}
function savePrefs() {
  const a = selectedAccount.value
  if (!a) return
  updatePref(a.id, { alias: aliasDraft.value.trim(), note: noteDraft.value.trim() })
}
function selectStrategy(id: string, switchTab = true) {
  if (!id) return
  if (selectedSid.value !== id) {
    selectedSid.value = id
    pendingDetail.value = ''
    detailTab.value = 'positions'
    syncDrafts()
    try { localStorage.setItem(LAST_SID_KEY, id) } catch { /* 忽略 */ }
  }
  if (switchTab) {
    tab.value = 'terminal'
    if (typeof window !== 'undefined') window.scrollTo({ top: 0, behavior: 'smooth' })
  }
}

// ---------- 图表数据 ----------
const chartMode = ref<'backtest' | 'live'>('backtest')
const CHART_W = 640
const CHART_H = 220
const CHART_PAD_L = 48
const CHART_PAD_R = 14
const CHART_PAD_T = 14
const CHART_PAD_B = 24

const selBt = computed<BacktestData>(() => selectedAccount.value?.backtest || { available: false, curve: [] })
const selExcess = computed<number | null>(() => {
  const bt = selBt.value
  if (!bt.available || bt.total_ret == null || bmTotalRet.value == null) return null
  return bt.total_ret - bmTotalRet.value
})
const algoVerdict = computed(() => {
  const bt = selBt.value
  if (!bt.available) return '暂无历史回测样本，暂无法按夏普评估。'
  const sharpe = bt.sharpe ?? 0
  const tone = sharpe >= 1.5 ? '较强' : sharpe >= 0.8 ? '较好' : sharpe > 0 ? '一般' : '偏弱'
  const dd = Math.abs(bt.max_dd ?? 0)
  const ddTone = dd <= 15 ? '回撤较浅' : dd <= 30 ? '回撤中等' : '回撤较深'
  const win = bt.win_rate ?? 0
  return `风险调整后收益${tone}（夏普 ${fmtNum(bt.sharpe)}），${ddTone}（${dd.toFixed(1)}%），胜率 ${win.toFixed(1)}%；还需结合模拟盘跟踪验证。`
})
const btWindowText = computed(() => {
  const w = data.value?.backtest_window || {}
  if (w.start && w.end) return `${w.start} 至 ${w.end}`
  return data.value?.backtest_asof ? `截至 ${data.value.backtest_asof}` : '近一年'
})
const liveDaysText = computed(() => {
  const n = data.value?.daily_history?.length || 1
  return `${n} 个交易日`
})

interface LivePoint { date: string; label: string; nav: number; live?: boolean }
const liveCurve = computed<LivePoint[]>(() => {
  const a = selectedAccount.value
  if (!a) return []
  const initial = a.initial || 1
  const pts: LivePoint[] = []
  for (const h of a.history) {
    if (h.date && h.equity > 0) pts.push({ date: h.date, label: h.date.slice(5), nav: h.equity / initial })
  }
  const d = today.value || sessionDate.value || '今日'
  const liveNav = a.equity / initial
  const last = pts[pts.length - 1]
  if (last && last.date === d) {
    last.nav = liveNav
    last.live = true
  } else {
    if (!pts.length) pts.push({ date: sessionDate.value || d, label: sessionDate.value ? sessionDate.value.slice(5) : '起点', nav: 1 })
    pts.push({ date: d, label: '今日', nav: liveNav, live: true })
  }
  return pts
})

interface BtPoint { date: string; label: string; s: number; b: number | null }
const btCurve = computed<BtPoint[]>(() => {
  const curve = selBt.value.curve || []
  const bmCurve = data.value?.benchmark_backtest?.curve || []
  const bmMap = new Map<string, number>()
  for (const [d, v] of bmCurve) bmMap.set(d, v)
  let lastB: number | null = null
  return curve.map(([date, nav]) => {
    const b = bmMap.get(date)
    if (b != null) lastB = b
    return { date, label: date.slice(5), s: nav, b: lastB }
  })
})
const btLastNav = computed<number | null>(() => {
  const c = btCurve.value
  return c.length ? c[c.length - 1]?.s ?? null : null
})

function chartGeometry(series: { value: number; secondary?: number | null }[]) {
  const all: number[] = []
  for (const p of series) {
    all.push(p.value)
    if (p.secondary != null) all.push(p.secondary)
  }
  let mn = all.length ? Math.min(...all) : 0
  let mx = all.length ? Math.max(...all) : 1
  if (mx - mn < 1e-9) { mx = mn + 0.01; mn -= 0.01 }
  const span = mx - mn
  mn -= span * 0.08
  mx += span * 0.08
  const n = series.length
  const xAt = (i: number) => (n <= 1 ? CHART_PAD_L + (CHART_W - CHART_PAD_L - CHART_PAD_R) / 2 : CHART_PAD_L + ((CHART_W - CHART_PAD_L - CHART_PAD_R) * i) / (n - 1))
  const yAt = (v: number) => CHART_PAD_T + (CHART_H - CHART_PAD_T - CHART_PAD_B) * (1 - (v - mn) / (mx - mn))
  const grid = [0, 0.5, 1].map((f) => {
    const v = mn + (mx - mn) * f
    return { y: yAt(v), label: fmtNum(v, Math.abs(v) >= 10 ? 1 : 3) }
  })
  return { xAt, yAt, mn, mx, n, grid }
}
function pathOf(coords: ChartPoint[]): string {
  if (!coords.length) return ''
  if (coords.length === 1) {
    const p = coords[0]!
    return `M ${p.x.toFixed(1)} ${p.y.toFixed(1)} L ${(p.x + 1).toFixed(1)} ${p.y.toFixed(1)}`
  }
  return `M ${coords.map((c) => `${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(' L ')}`
}
function areaOf(coords: ChartPoint[]): string {
  if (!coords.length) return ''
  const line = pathOf(coords)
  const first = coords[0]!
  const last = coords[coords.length - 1]!
  return `${line} L ${last.x.toFixed(1)} ${CHART_H - CHART_PAD_B} L ${first.x.toFixed(1)} ${CHART_H - CHART_PAD_B} Z`
}
function xLabelsOf(pts: { label: string }[], xAt: (i: number) => number) {
  const n = pts.length
  if (!n) return []
  const idxs = n === 1 ? [0] : [0, Math.floor((n - 1) / 2), n - 1]
  const uniq = [...new Set(idxs)]
  return uniq.map((i, pos) => ({
    x: xAt(i),
    text: pts[i]?.label || '',
    anchor: pos === 0 ? 'start' : pos === uniq.length - 1 ? 'end' : 'middle',
  }))
}

const liveChart = computed(() => {
  const pts = liveCurve.value
  if (!pts.length) return null
  const g = chartGeometry(pts.map((p) => ({ value: p.nav })))
  const coords = pts.map((p, i) => ({ x: g.xAt(i), y: g.yAt(p.nav) }))
  const last = coords[coords.length - 1] ?? null
  const baseY = 1 >= g.mn && 1 <= g.mx ? g.yAt(1) : null
  return {
    line: pathOf(coords),
    area: areaOf(coords),
    last,
    grid: g.grid,
    baseY,
    xLabels: xLabelsOf(pts, g.xAt),
    high: Math.max(...pts.map((p) => p.nav)),
    low: Math.min(...pts.map((p) => p.nav)),
  }
})
const btChart = computed(() => {
  const pts = btCurve.value
  if (!pts.length) return null
  const g = chartGeometry(pts.map((p) => ({ value: p.s, secondary: p.b })))
  const coords = pts.map((p, i) => ({ x: g.xAt(i), y: g.yAt(p.s) }))
  const bCoords: ChartPoint[] = []
  pts.forEach((p, i) => { if (p.b != null) bCoords.push({ x: g.xAt(i), y: g.yAt(p.b) }) })
  const last = coords[coords.length - 1] ?? null
  const baseY = 1 >= g.mn && 1 <= g.mx ? g.yAt(1) : null
  return {
    line: pathOf(coords),
    secondaryLine: pathOf(bCoords),
    area: areaOf(coords),
    last,
    grid: g.grid,
    baseY,
    xLabels: xLabelsOf(pts, g.xAt),
    high: Math.max(...pts.map((p) => p.s)),
    low: Math.min(...pts.map((p) => p.s)),
  }
})
watch(() => selectedAccount.value?.id, () => {
  const bt = selectedAccount.value?.backtest
  chartMode.value = bt?.available && (bt.curve?.length || 0) > 0 ? 'backtest' : 'live'
  if (pendingDetail.value) {
    detailTab.value = pendingDetail.value
    pendingDetail.value = ''
  } else {
    detailTab.value = 'positions'
  }
  syncDrafts()
})

// ---------- 股票详情抽屉 ----------
const selectedStock = ref<StockFallback | null>(null)
const selectedQuote = computed(() => (selectedStock.value ? validQuote(tcOf(selectedStock.value.code)) : null))
const holdingIndex = computed(() => {
  const map: Record<string, { name: string; price: number; prev_close: number; chg_pct: number }> = {}
  for (const a of accountViews.value) {
    for (const p of a.positions) {
      if (!map[p.code]) map[p.code] = { name: p.name, price: p.price, prev_close: p.prev_close, chg_pct: p.chg_pct }
    }
  }
  return map
})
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
  const idx = holdingIndex.value[code]
  const fallbackPrice = price ?? idx?.price ?? 0
  const fallbackPrev = prev ?? idx?.prev_close ?? fallbackPrice
  selectedStock.value = {
    code,
    name: name || idx?.name || code,
    price: fallbackPrice,
    prev_close: fallbackPrev,
    pct: pct ?? (fallbackPrev > 0 ? (fallbackPrice / fallbackPrev - 1) * 100 : idx?.chg_pct ?? 0),
  }
  if (!quotes.value[tcOf(code)]) void fetchQuotes([...allCodes.value, tcOf(code)])
}
function handleStockAccount(id: string) {
  selectedStock.value = null
  selectStrategy(id)
}

// ---------- 委托 / 成交表格辅助 ----------
function orderStatusClass(status: string): string {
  return status === 'FILLED' ? 'ok' : status === 'SKIPPED' ? 'warn' : 'brand'
}
function orderFillText(o: RealtimeOrder): string {
  if (o.status === 'FILLED' && o.fill_price) return `${fmtPrice(o.fill_price)} × ${fmtInt(o.fill_shares || 0)}`
  if (o.price_hint != null) return `提示 ${fmtPrice(o.price_hint)}`
  return '—'
}
function orderLivePrice(o: { code: string; fill_price?: number | null; price?: number | null }): number {
  const q = liveQuoteOf(o.code)
  if (q) return q.price
  const idx = holdingIndex.value[o.code]
  if (idx) return idx.price
  return Number(o.fill_price ?? o.price ?? 0)
}
function orderLivePct(o: RealtimeOrder): number | null {
  const q = liveQuoteOf(o.code)
  if (q) return q.pct
  if (o.fill_price && o.fill_price > 0) {
    const px = orderLivePrice(o)
    return px > 0 ? (px / o.fill_price - 1) * 100 : null
  }
  return null
}
function tradeVsFill(t: RealtimeTrade): number | null {
  const q = liveQuoteOf(t.code)
  if (q && t.price && t.price > 0) return (q.price / t.price - 1) * 100
  if (t.price && t.price > 0) {
    const px = orderLivePrice(t)
    return px > 0 ? (px / t.price - 1) * 100 : null
  }
  return null
}

// ---------- 行情代码列表与轮询 ----------
const allCodes = computed(() => {
  const set = new Set<string>(['sh510300'])
  for (const a of accountViews.value) for (const p of a.positions) set.add(p.tc)
  for (const o of ordersForSession.value) set.add(tcOf(o.code))
  return [...set]
})

let stopped = false
let pollTimer: ReturnType<typeof setTimeout> | null = null
let tickTimer: ReturnType<typeof setInterval> | null = null
let lastSnapshotAt = 0

function scheduleNext() {
  if (stopped) return
  if (pollTimer) clearTimeout(pollTimer)
  const ms = pollIntervalFor(phase.value)
  nextPollAt.value = Date.now() + ms
  pollTimer = setTimeout(() => { void pollTick() }, ms)
}
async function reloadSnapshot() {
  try {
    await reload()
    lastSnapshotAt = Date.now()
  } catch {
    /* 忽略快照刷新错误，旧数据继续展示 */
  }
}
async function pollTick(force = false) {
  if (stopped) return
  if (typeof document !== 'undefined' && document.hidden) {
    scheduleNext()
    return
  }
  try {
    await fetchQuotes(allCodes.value)
  } catch {
    /* 忽略行情错误 */
  }
  const isLocal = typeof window !== 'undefined' && /^(localhost|127\.0\.0\.1)$/i.test(window.location.hostname)
  const snapEvery = isTradingPhase(phase.value) ? (isLocal ? 30000 : 300000) : (isLocal ? 120000 : 600000)
  if (force || Date.now() - lastSnapshotAt > snapEvery) await reloadSnapshot()
  scheduleNext()
}
async function manualRefresh() {
  refreshing.value = true
  try {
    await pollTick(true)
  } finally {
    refreshing.value = false
  }
}
function onVisibilityChange() {
  if (typeof document === 'undefined') return
  if (!document.hidden) {
    void fetchQuotes(allCodes.value)
    scheduleNext()
  }
}

watch(data, (val, old) => {
  if (val && !old) {
    void fetchQuotes(allCodes.value)
    scheduleNext()
  }
})

onMounted(() => {
  loadPrefs()
  // 查询参数在水合后再应用，避免静态 HTML 与带参页面水合不一致
  const queryTab = String(route.query.tab || '')
  if (queryTab === 'terminal' || ['accounts', 'holdings', 'orders', 'trades'].includes(queryTab)) tab.value = 'terminal'
  else if (queryTab === 'rank') tab.value = 'rank'
  const queryDetail = String(route.query.detail || '')
  if (['positions', 'orders', 'trades', 'rules'].includes(queryDetail)) pendingDetail.value = queryDetail as DetailTab
  else if (queryTab === 'orders') pendingDetail.value = 'orders'
  else if (queryTab === 'trades') pendingDetail.value = 'trades'
  else if (queryTab === 'holdings' || queryTab === 'accounts') pendingDetail.value = 'positions'
  const queryAccount = String(route.query.account || route.query.sid || '')
  if (queryAccount) {
    pendingAccount.value = queryAccount
    if (!queryTab) tab.value = 'terminal'
  }
  ensureSelected()
  if (selectedSid.value) {
    syncDrafts()
    const bt = selectedAccount.value?.backtest
    chartMode.value = bt?.available && (bt.curve?.length || 0) > 0 ? 'backtest' : 'live'
    if (pendingDetail.value) {
      detailTab.value = pendingDetail.value
      pendingDetail.value = ''
    }
  }
  lastSnapshotAt = Date.now()
  tickTimer = setInterval(() => { nowMs.value = Date.now() }, 1000)
  document.addEventListener('visibilitychange', onVisibilityChange)
  void fetchQuotes(allCodes.value).then(() => scheduleNext())
  scheduleNext()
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
.rt-wrap { max-width: 1280px; margin: 0 auto; padding: 20px 22px 58px; }
.rt-hero { margin: 4px 0 14px; }
.rt-hero-main { display: flex; justify-content: space-between; gap: 14px; align-items: flex-start; flex-wrap: wrap; }
.rt-hero h1 { margin: 0 0 6px; font-size: 24px; font-weight: 800; letter-spacing: -.4px; display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
.rt-accounts-pill { font-size: 11px; font-weight: 800; color: var(--brand); background: var(--brand-soft); padding: 3px 9px; border-radius: 999px; letter-spacing: 0; }
.rt-hero-actions { display: flex; gap: 7px; align-items: center; padding-top: 3px; }
.rt-ticker-strip { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; margin-top: 12px; padding: 8px 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 11px; box-shadow: var(--shadow); font-size: 12px; }
.rt-live-pill { display: inline-flex; align-items: center; gap: 6px; color: var(--muted); font-weight: 800; }
.rt-live-pill i { width: 8px; height: 8px; border-radius: 50%; background: #94a3b8; display: inline-block; }
.rt-live-pill.on { color: var(--status-ok); }
.rt-live-pill.on i { background: var(--status-ok); box-shadow: 0 0 0 3px color-mix(in srgb, var(--status-ok) 20%, transparent); animation: rt-pulse 1.8s infinite; }
.rt-live-pill.warn { color: var(--status-warn); }
.rt-live-pill.warn i { background: var(--status-warn); }
.rt-ticker-item { display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; }
.rt-ticker-item b { font-weight: 800; color: var(--ink); }
.rt-ticker-item .muted { font-size: 11px; color: var(--muted); }
.rt-clock { margin-left: auto; }
.rt-warn { margin-top: 8px; background: var(--status-warn-soft); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, transparent); border-radius: 10px; padding: 8px 11px; font-size: 11.5px; line-height: 1.65; color: var(--status-warn); }
.rt-tabs { display: flex; gap: 7px; flex-wrap: wrap; margin: 13px 0 11px; }
.rt-tabs button { height: 36px; border: 1px solid var(--line); background: var(--surface); color: var(--muted); border-radius: 10px; padding: 0 14px; font-size: 13px; font-weight: 800; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.rt-tabs button span { font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 999px; background: var(--surface-2); color: var(--muted); }
.rt-tabs button.on { background: var(--brand); border-color: var(--brand); color: #fff; }
.rt-tabs button.on span { background: rgba(255, 255, 255, .2); color: #fff; }

/* 颜色：局部样式里所有涨跌数字都必须真正变色 */
.rt-wrap .up { color: var(--up) !important; }
.rt-wrap .down { color: var(--down) !important; }
.rt-wrap .flat { color: var(--muted) !important; }
.rt-wrap .muted { color: var(--muted-2); }
.rt-ret { display: inline-flex; align-items: center; justify-content: flex-end; min-width: 64px; padding: 2px 8px; border-radius: 7px; font-weight: 800; font-size: 12.5px; line-height: 1.5; font-variant-numeric: tabular-nums; white-space: nowrap; }
.rt-ret.lg { font-size: 15px; min-width: 76px; padding: 3px 9px; }
.rt-ret.sm { font-size: 11.5px; min-width: 0; padding: 1px 6px; }
.rt-ret.plain { background: transparent; padding: 0; min-width: 0; }
.rt-ret.up { background: var(--up-soft); }
.rt-ret.down { background: var(--down-soft); }
.rt-ret.flat { background: var(--surface-2); }
.rt-mini-pnl { font-size: 11px; font-weight: 700; margin-top: 2px; }

/* 引导与基准 */
.rt-explain { display: grid; grid-template-columns: minmax(0, 1fr) 310px; gap: 12px; background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 13px 15px; box-shadow: var(--shadow); margin-bottom: 12px; }
.rt-explain h3 { margin: 0 0 8px; font-size: 14px; font-weight: 800; color: var(--ink); }
.rt-guide-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.rt-guide-grid > div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 9px 10px; }
.rt-guide-grid b { font-size: 12px; font-weight: 800; color: var(--ink); display: block; margin-bottom: 3px; }
.rt-guide-grid p { margin: 0; font-size: 11px; line-height: 1.6; color: var(--muted); }
.rt-step { display: inline-grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; background: var(--brand-soft); color: var(--brand); font-size: 10.5px; font-weight: 800; margin-bottom: 4px; }
.rt-guide-note { margin: 8px 0 0; font-size: 11px; line-height: 1.65; color: var(--muted-2); }
.rt-bench-box { background: linear-gradient(160deg, #0f172a, #1e293b); color: #e2e8f0; border-radius: 12px; padding: 11px 12px; display: flex; flex-direction: column; justify-content: center; }
.rt-bench-title { font-size: 11px; font-weight: 800; color: #cbd5e1; margin-bottom: 8px; }
.rt-bench-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px 10px; }
.rt-bench-grid small { display: block; font-size: 10px; color: #94a3b8; }
.rt-bench-grid b { font-size: 14px; font-weight: 800; }

/* 排行卡片 */
.rt-card { padding: 14px 15px; }
.rt-card-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 9px; }
.rt-card-head h3 { margin: 0; font-size: 14.5px; font-weight: 800; color: var(--ink); display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.rt-count-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.rt-count-chips span { font-size: 11px; color: var(--muted); background: var(--surface-2); border: 1px solid var(--line); border-radius: 999px; padding: 3px 9px; }
.rt-count-chips b { color: var(--ink); font-size: 12px; margin-left: 2px; }
.rt-ctl { margin-bottom: 9px; }
.rt-check { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--muted); white-space: nowrap; cursor: pointer; }
.rt-scroll { overflow-x: auto; border: 1px solid var(--line); border-radius: 11px; max-height: 660px; overflow-y: auto; }
.rt-table { font-size: 12px; }
.rt-table th { font-size: 11px; white-space: nowrap; }
.rt-table td { padding: 9px 9px; }
.rt-click-row { cursor: pointer; }
.rt-rank-table { min-width: 1060px; }
.rt-rank-no { display: inline-grid; place-items: center; width: 26px; height: 26px; border-radius: 8px; background: var(--surface-2); color: var(--muted); font-weight: 800; font-size: 12px; }
.rt-rank-no.top1 { background: var(--rank-gold-bg); color: var(--rank-gold-fg); }
.rt-rank-no.top2 { background: var(--rank-silver-bg); color: var(--rank-silver-fg); }
.rt-rank-no.top3 { background: var(--rank-bronze-bg); color: var(--rank-bronze-fg); }
.rt-rank-name { display: flex; align-items: center; gap: 7px; }
.rt-acc-dot { width: 9px; height: 9px; border-radius: 50%; flex: 0 0 auto; }
.rt-acc-dot.big { width: 12px; height: 12px; }
.rt-star { border: none; background: transparent; color: var(--muted-2); font-size: 15px; line-height: 1; cursor: pointer; padding: 0 1px; font-family: "Segoe UI Symbol", "Apple Symbols", sans-serif; }
.rt-star.on { color: #f59e0b; }
.rt-acc-name { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.rt-acc-name b { font-size: 12.5px; color: var(--ink); }
.rt-note-dot { font-size: 9.5px; font-weight: 800; color: var(--brand); background: var(--brand-soft); border-radius: 4px; padding: 0 4px; }
.rt-footnote { margin: 10px 0 0; font-size: 11px; line-height: 1.7; color: var(--muted-2); }

/* 单策略交易台 */
.rt-terminal { display: grid; grid-template-columns: 288px minmax(0, 1fr); gap: 12px; align-items: start; }
.rt-watch { padding: 11px; position: sticky; top: var(--header-offset, 98px); max-height: calc(100vh - var(--header-offset, 98px) - 16px); display: flex; flex-direction: column; }
.rt-mobile-rank { display: none; }
.rt-watch-head h3 { margin: 0 0 7px; font-size: 13px; font-weight: 800; color: var(--ink); display: flex; align-items: baseline; gap: 6px; }
.rt-watch-head .tool-input { width: 100%; box-sizing: border-box; height: 32px; }
.rt-watch-list { overflow-y: auto; margin-top: 8px; display: flex; flex-direction: column; gap: 4px; }
.rt-watch-item { display: grid; grid-template-columns: 8px minmax(0, 1fr) auto; align-items: center; gap: 7px; width: 100%; text-align: left; border: 1px solid transparent; background: transparent; border-radius: 9px; padding: 7px 7px; cursor: pointer; font-family: inherit; }
.rt-watch-item:hover { background: var(--surface-2); }
.rt-watch-item.on { background: var(--brand-soft); border-color: color-mix(in srgb, var(--brand) 35%, transparent); }
.rt-watch-main { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.rt-watch-name { font-size: 12px; font-weight: 800; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rt-watch-main small { font-size: 10px; color: var(--muted-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rt-pin-dot { font-style: normal; color: #f59e0b; font-size: 10px; }
.rt-watch-nums { display: flex; flex-direction: column; align-items: flex-end; gap: 1px; line-height: 1.25; }
.rt-watch-nums b { font-size: 12px; font-weight: 800; }
.rt-watch-nums small { font-size: 9.5px; font-weight: 700; white-space: nowrap; }
.rt-watch-foot { margin: 8px 2px 0; font-size: 10.5px; line-height: 1.55; color: var(--muted-2); }

.rt-detail { min-width: 0; display: flex; flex-direction: column; gap: 11px; }
.rt-account-head { padding: 12px 14px; }
.rt-ah-top { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; flex-wrap: wrap; }
.rt-ah-title { display: flex; gap: 9px; align-items: flex-start; min-width: 0; }
.rt-ah-title .rt-acc-dot { margin-top: 7px; }
.rt-ah-name { display: flex; align-items: baseline; gap: 7px; flex-wrap: wrap; }
.rt-ah-name h2 { margin: 0; font-size: 20px; font-weight: 800; color: var(--ink); letter-spacing: -.3px; }
.rt-ah-sub { display: flex; gap: 6px 10px; align-items: center; flex-wrap: wrap; margin-top: 4px; font-size: 11.5px; color: var(--muted); }
.rt-ah-actions { display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }

.rt-asset-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 9px; }
.rt-asset-tile { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 11px 12px; box-shadow: var(--shadow); min-width: 0; border-top: 3px solid var(--brand); }
.rt-asset-tile:nth-child(2) { border-top-color: var(--up); }
.rt-asset-tile:nth-child(3) { border-top-color: #7c3aed; }
.rt-asset-tile:nth-child(4) { border-top-color: #0891b2; }
.rt-asset-tile .k { font-size: 11.5px; font-weight: 700; color: var(--muted); display: flex; align-items: center; gap: 5px; }
.rt-live-tag { font-size: 9.5px; color: var(--brand); background: var(--brand-soft); border-radius: 4px; padding: 0 5px; font-weight: 800; }
.rt-asset-tile .v { font-size: 21px; font-weight: 800; margin: 4px 0 3px; line-height: 1.25; overflow-wrap: anywhere; }
.rt-asset-tile .n { font-size: 11px; color: var(--muted); line-height: 1.55; }

.rt-bt-card { padding: 12px 14px; }
.rt-bt-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px; }
.rt-bt-grid > div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 9px; padding: 8px 9px; min-width: 0; }
.rt-bt-grid span { display: block; font-size: 10.5px; color: var(--muted); font-weight: 700; }
.rt-bt-grid b { display: block; font-size: 16px; font-weight: 800; margin: 2px 0; overflow-wrap: anywhere; }
.rt-bt-grid small { display: block; font-size: 10px; color: var(--muted-2); line-height: 1.4; }
.rt-bt-compare { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 9px; font-size: 11.5px; color: var(--muted); line-height: 1.6; }
.rt-bt-compare b { font-weight: 800; }
.rt-notice { background: var(--surface-2); border: 1px dashed var(--line); border-radius: 11px; padding: 10px 13px; font-size: 12px; color: var(--muted); line-height: 1.65; }

.rt-chart-card { padding: 12px 14px; }
.rt-chart-tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.rt-seg { display: inline-flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
.rt-seg button { height: 27px; border: none; background: var(--surface); color: var(--muted); font-size: 11px; font-weight: 700; padding: 0 10px; cursor: pointer; font-family: inherit; }
.rt-seg button + button { border-left: 1px solid var(--line); }
.rt-seg button.on { background: var(--brand); color: #fff; }
.rt-seg button:disabled { opacity: .45; cursor: not-allowed; }
.rt-legend { display: inline-flex; align-items: center; gap: 5px; font-size: 10.5px; color: var(--muted); }
.rt-legend i { display: inline-block; width: 14px; height: 0; border-top: 2px solid #94a3b8; }
.rt-legend i.solid { border-top: 2px solid var(--brand); }
.rt-legend i.dash { border-top: 2px dashed #94a3b8; }
.rt-chart { position: relative; height: 220px; background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 4px; }
.rt-chart svg { display: block; width: 100%; height: 100%; }
.rt-chart-empty { position: absolute; inset: 0; display: grid; place-items: center; font-size: 12px; color: var(--muted-2); }
.rt-chart-stats { display: flex; flex-wrap: wrap; gap: 6px 15px; margin-top: 9px; font-size: 11.5px; color: var(--muted); }
.rt-chart-stats b { font-weight: 800; margin-left: 3px; }

.rt-detail-card { padding: 11px 13px; }
.rt-detail-tabs { display: flex; gap: 5px; flex-wrap: wrap; margin-bottom: 9px; }
.rt-detail-tabs button { height: 30px; border: 1px solid var(--line); background: var(--surface); color: var(--muted); border-radius: 8px; padding: 0 11px; font-size: 12px; font-weight: 700; cursor: pointer; font-family: inherit; }
.rt-detail-tabs button span { font-size: 10px; margin-left: 3px; opacity: .75; }
.rt-detail-tabs button.on { background: var(--brand); border-color: var(--brand); color: #fff; }
.rt-detail-card .rt-scroll { max-height: 520px; }
.rt-detail-card .rt-table { min-width: 720px; }
.rt-price { padding: 1px 4px; border-radius: 5px; font-weight: 800; }
.flash-up { animation: rt-flash-up 1.05s ease-out; }
.flash-down { animation: rt-flash-down 1.05s ease-out; }
@keyframes rt-flash-up { 0% { background: var(--up-soft); box-shadow: 0 0 0 2px color-mix(in srgb, var(--up) 22%, transparent); } 100% { background: transparent; box-shadow: none; } }
@keyframes rt-flash-down { 0% { background: var(--down-soft); box-shadow: 0 0 0 2px color-mix(in srgb, var(--down) 22%, transparent); } 100% { background: transparent; box-shadow: none; } }
.rt-rules { padding: 2px 1px 4px; }
.rt-rule-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px 10px; margin-bottom: 9px; }
.rt-rule-grid > div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 8px; padding: 7px 9px; }
.rt-rule-grid span { display: block; font-size: 10px; color: var(--muted-2); }
.rt-rule-grid b { display: block; font-size: 12px; color: var(--ink); margin-top: 2px; overflow-wrap: anywhere; }
.rt-rule-text { margin: 0 0 6px; font-size: 12px; line-height: 1.7; color: var(--ink-2); }
.rt-bias { margin: 7px 0 0; background: var(--status-warn-soft); border: 1px solid color-mix(in srgb, var(--status-warn) 35%, transparent); border-radius: 9px; padding: 7px 10px; font-size: 11.5px; line-height: 1.65; color: var(--status-warn); }
.rt-pref { margin-top: 11px; border-top: 1px solid var(--line-soft); padding-top: 10px; }
.rt-pref h4 { margin: 0 0 7px; font-size: 12.5px; font-weight: 800; color: var(--ink-2); }
.rt-pref-row { display: grid; grid-template-columns: 92px minmax(0, 1fr); align-items: center; gap: 8px; margin-bottom: 7px; }
.rt-pref-row label { font-size: 11.5px; color: var(--muted); font-weight: 700; }
.rt-textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--line); background: var(--surface-2); color: var(--ink); border-radius: 9px; padding: 7px 9px; font-size: 12px; font-family: inherit; resize: vertical; outline: none; }
.rt-textarea:focus { border-color: var(--brand); background: var(--surface); }
.rt-pref-foot { display: flex; justify-content: space-between; gap: 10px; align-items: center; flex-wrap: wrap; }

.tool-foot { margin-top: 22px; font-size: 11.5px; line-height: 1.75; color: var(--muted-2); }
@keyframes rt-pulse { 0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--status-ok) 45%, transparent); } 70% { box-shadow: 0 0 0 6px transparent; } 100% { box-shadow: 0 0 0 0 transparent; } }

@media (max-width: 1080px) {
  .rt-explain { grid-template-columns: 1fr; }
  .rt-terminal { grid-template-columns: 245px minmax(0, 1fr); }
  .rt-bt-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .rt-asset-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 860px) {
  .rt-terminal { grid-template-columns: 1fr; }
  .rt-watch { position: static; max-height: 260px; }
  .rt-guide-grid { grid-template-columns: 1fr; }
  .rt-rule-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 560px) {
  .rt-wrap { padding: 14px 12px 46px; }
  .rt-hero h1 { font-size: 21px; }
  .rt-asset-grid { grid-template-columns: 1fr; }
  .rt-bt-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .rt-bt-compare { flex-direction: column; gap: 3px; }
  .rt-pref-row { grid-template-columns: 1fr; gap: 4px; }
  .rt-clock { margin-left: 0; }
  .rt-chart { height: 190px; }
}
@media (max-width: 760px) {
  .rt-rank-scroll { display: none; }
  .rt-mobile-rank { display: flex; flex-direction: column; gap: 8px; }
}
.rt-mobile-card { border: 1px solid var(--line); background: var(--surface); border-radius: 11px; padding: 10px 11px; cursor: pointer; }
.rt-mobile-card:active { background: var(--surface-2); }
.rt-mc-head { display: flex; align-items: center; gap: 7px; }
.rt-mc-name { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.rt-mc-name b { font-size: 13px; font-weight: 800; color: var(--ink); line-height: 1.35; }
.rt-mc-name small { font-size: 10.5px; color: var(--muted-2); line-height: 1.4; }
.rt-mc-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px 9px; margin-top: 9px; }
.rt-mc-grid > div { background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 8px; padding: 6px 8px; display: flex; flex-direction: column; align-items: flex-start; gap: 1px; min-width: 0; }
.rt-mc-grid span { font-size: 10px; color: var(--muted); font-weight: 700; }
.rt-mc-grid b { font-size: 14px; font-weight: 800; line-height: 1.35; }
.rt-mc-grid b.rt-ret.sm { font-size: 14px; padding: 1px 6px; }
.rt-mc-grid small { font-size: 10.5px; color: var(--muted-2); font-weight: 700; }
.rt-mc-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 8px; font-size: 11px; color: var(--muted); }
.rt-mc-go { color: var(--brand); font-weight: 800; white-space: nowrap; }
</style>