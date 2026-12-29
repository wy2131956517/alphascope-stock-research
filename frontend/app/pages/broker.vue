<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>券商实盘接入准备</h1>
      <p class="tool-lead">
        把「研究 / 模拟盘」接到真实券商之前，先过四道关：策略关、券商关、合规关、技术关。任何一道没过，都不应该碰真钱。本页只做接入前检查清单与接口路径说明，不代下单、不接账户。
      </p>
    </section>

    <div class="tool-kpis">
      <div class="tool-kpi">
        <div class="k">历史验证通过</div>
        <div class="v num">{{ qc?.validation_pass ?? '—' }} / {{ qc?.validation_total ?? '—' }}</div>
        <div class="n">来自量化中心验证摘要 · 策略关的一部分</div>
      </div>
      <div class="tool-kpi"><div class="k">模拟盘策略</div><div class="v num">{{ qc?.validation_total ?? qc?.strategies_count ?? 34 }} 套</div><div class="n">以历史验证与前向实盘存活为准</div></div>
      <div class="tool-kpi"><div class="k">券商接口现状</div><div class="v" style="font-size:15px">仅研究用途</div><div class="n">当前站点不保存账户、不发送委托</div></div>
      <div class="tool-kpi"><div class="k">建议顺序</div><div class="v" style="font-size:15px">先模拟 → 再小资金</div><div class="n">连续 3~6 个月模拟与实盘偏差可解释后再放大</div></div>
    </div>

    <div class="tool-grid2">
      <section class="tool-card">
        <h3>一、四道关</h3>
        <div class="br-gate">
          <b>① 策略关</b>
          <p>连续前向样本 ≥ 60 个交易日、剔除未来函数、换手与成本按双边实收；验证摘要见 <NuxtLink class="tool-link" to="/validation">历史验证</NuxtLink> 与 <NuxtLink class="tool-link" to="/paper-trading">纸面交易</NuxtLink>。</p>
        </div>
        <div class="br-gate">
          <b>② 券商关</b>
          <p>确认券商是否提供程序化交易接口或开放 QMT / PTrade 权限；是否支持你所在市场的交易品种、涨跌停/停牌规则、最低佣金与融资费率。</p>
        </div>
        <div class="br-gate">
          <b>③ 合规关</b>
          <p>程序化交易需遵守交易所报备与异常交易监控要求；不得影响市场秩序。个人使用券商官方客户端量化功能通常比自建直连柜台更稳妥。</p>
        </div>
        <div class="br-gate">
          <b>④ 技术关</b>
          <p>行情断线重连、委托幂等（防重复下单）、持仓对账、异常熔断、日志留痕必须齐全；上线前用仿真环境跑一遍「下单 → 成交 → 对账 → 撤单」闭环。</p>
        </div>
      </section>

      <section class="tool-card">
        <h3>二、接入路径对比</h3>
        <div class="tool-scroll">
          <table class="tool-table">
            <thead><tr><th>路径</th><th>适合</th><th>优点</th><th>注意</th></tr></thead>
            <tbody>
              <tr><td><b>券商官方量化客户端</b><br><span class="tool-sub">QMT / PTrade 等</span></td><td>个人 / 小团队</td><td>券商合规通道，支持 Python 策略与仿真</td><td>需向券商申请权限，有资金门槛与 Windows 环境限制</td></tr>
              <tr><td><b>券商开放 API / 柜台</b></td><td>机构或有定制需求</td><td>控制度高，可接入自建风控</td><td>准入门槛与调试成本最高，需专线/合规审查</td></tr>
              <tr><td><b>半自动：信号提醒 + 人工下单</b></td><td>刚开始实盘</td><td>零技术门槛，保留人工复核</td><td>滑点与执行偏差大，无法验证高频策略</td></tr>
              <tr><td><b>继续模拟盘</b></td><td>所有策略的前 3~6 个月</td><td>零资金风险，可积累前向记录</td><td>模拟成交价与真实撮合有差异，需要定期评估</td></tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <section class="tool-card">
      <h3>三、上线前检查清单</h3>
      <div class="tool-grid3">
        <div class="br-check"><span>1</span><div><b>策略口径冻结</b><p>规则、参数、调仓日与成本口径写死；实盘不改口径，改口径就重新回测。</p></div></div>
        <div class="br-check"><span>2</span><div><b>资金与仓位上限</b><p>单股上限、单日最大交易笔数、最大回撤熔断线事先写进配置文件。</p></div></div>
        <div class="br-check"><span>3</span><div><b>仿真对账</b><p>仿真环境与模拟盘同一信号跑一周，对比成交价差、漏单、重复单。</p></div></div>
        <div class="br-check"><span>4</span><div><b>异常演练</b><p>断网、停牌、涨跌停、部分成交、券商拒单各演练一次并留日志。</p></div></div>
        <div class="br-check"><span>5</span><div><b>小资金试运行</b><p>用可完全承受亏损的小资金跑 1~3 个月，确认实际费用与滑点。</p></div></div>
        <div class="br-check"><span>6</span><div><b>复盘机制</b><p>每周对比模拟与实盘差异，差异不可解释就暂停，不要加倍下注。</p></div></div>
      </div>
    </section>

    <div class="tool-note">
      <b>风险提示：</b>本页只是接入准备清单，不构成投资建议，也不提供券商开户、代客理财或自动下单服务。任何实盘决策与盈亏由你自己承担；历史回测和模拟盘收益不代表未来表现。
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed } from 'vue'

useHead({ title: '券商接入 · AlphaScope' })

const { data } = usePortalData<any>('quant-center')
const qc = computed(() => data.value?.quant_center || data.value || null)
</script>

<style scoped>
.tool-link { color: var(--brand); font-weight: 700; }
.br-gate { border-left: 3px solid var(--brand); background: var(--surface-2); border-radius: 0 9px 9px 0; padding: 8px 11px; margin-bottom: 9px; }
.br-gate b { font-size: 13px; }
.br-gate p { margin: 4px 0 0; font-size: 12px; line-height: 1.7; color: var(--ink-2); }
.br-check { display: flex; gap: 9px; background: var(--surface-2); border: 1px solid var(--line-soft); border-radius: 10px; padding: 10px 11px; }
.br-check > span { width: 22px; height: 22px; flex: none; border-radius: 50%; background: var(--brand); color: #fff; font-weight: 800; font-size: 12px; display: flex; align-items: center; justify-content: center; }
.br-check b { font-size: 12.5px; }
.br-check p { margin: 3px 0 0; font-size: 11.5px; line-height: 1.6; color: var(--muted); }
</style>