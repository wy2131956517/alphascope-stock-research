/**
 * AlphaScope 导航与路由元信息单一数据源。
 * 供 AppHeader、default.vue（顶栏副标题）、Ctrl+K 快捷搜索与 /tools 目录共同消费，
 * 杜绝多处维护导致副标题缺失、命名错位或工具搜不到。
 */

export interface SubTab {
  to: string
  label: string
  desc: string
  tag?: string
}

export interface HubDef {
  id: string
  label: string
  icon: string
  to: string
  tabs: SubTab[]
  routes: string[]
}

export const HUBS: HubDef[] = [
  {
    id: 'home',
    label: '今日决策',
    icon: '◈',
    to: '/',
    routes: ['/', '/index.html'],
    tabs: [],
  },
  {
    id: 'research',
    label: '选股研判',
    icon: '◎',
    to: '/screener',
    routes: ['/screener', '/horizons', '/valuation-map', '/sectors', '/report-index', '/ai-plan', '/history'],
    tabs: [
      { to: '/screener', label: '统一选股器', desc: 'PE/股息/ROE/买区数值筛选、建仓点位与研报快查', tag: '核心' },
      { to: '/horizons', label: '三视角评分', desc: '短期博弈 / 中期波段 / 长期价值与分歧榜', tag: '短/中/长' },
      { to: '/valuation-map', label: '估值矩阵', desc: '基本面质量 × 估值性价比四象限散点', tag: '四象限' },
      { to: '/sectors', label: '板块景气', desc: '22 大行业板块景气度与成分股对比', tag: '22 板块' },
    ],
  },
  {
    id: 'planning',
    label: '建仓与组合',
    icon: '⌖',
    to: '/stock-calc',
    routes: ['/stock-calc', '/portfolio-lab', '/capital', '/portfolio', '/stock-opt', '/build-plan'],
    tabs: [
      { to: '/stock-calc', label: '单股建仓与做T', desc: '按个人资金自动算 ATR 分批梯子、手数、TP1/TP2 出场与做 T 价位', tag: '计算器' },
      { to: '/portfolio-lab', label: '组合回测与寻优', desc: '多股组合约束回测、真实 K 线买卖点、除权策略与仓位寻优', tag: '组合' },
    ],
  },
  {
    id: 'trading',
    label: '模拟与信号',
    icon: '◬',
    to: '/realtime-paper',
    routes: ['/realtime-paper', '/strategies', '/evolution', '/lhb', '/quant-center', '/paper-trading', '/validation', '/optimizer'],
    tabs: [
      { to: '/realtime-paper', label: '模拟交易台', desc: '实时行情盯市、独立策略持仓/委托/成交与五档盘口', tag: '模拟盘' },
      { to: '/strategies', label: '策略信号池', desc: '点击卡片查看每条策略当前精确命中的标的清单', tag: '信号' },
      { to: '/evolution', label: '进化经验卡', desc: '5类市场周期、三重障碍体检、TP1半仓对比与硬风控闸门', tag: '复盘进化' },
      { to: '/lhb', label: '龙虎榜席位', desc: '今日游资明细、精英席位画像与跟单回测', tag: '资金' },
    ],
  },
  {
    id: 'intel',
    label: '公司档案',
    icon: '▤',
    to: '/company-data',
    routes: ['/company-data', '/ths-data', '/tools'],
    tabs: [
      { to: '/company-data', label: '全市场 F10 资料库', desc: '5,500+ A 股实时快照、主营亮点、财务、研报与分红', tag: '5500+股' },
      { to: '/tools', label: '高级研究工具', desc: '因子 IC、量化验证中心、单股回测、历史对账与大资金方案', tag: '全部工具' },
    ],
  },
]

export const ADVANCED_TOOLS: (SubTab & { group: string })[] = [
  { group: '进阶研究与量化体检', to: '/quant-center', label: '量化验证中心', tag: '审计', desc: '策略历史回测分档、未来函数审计与实盘闸门总览' },
  { group: '进阶研究与量化体检', to: '/optimizer', label: '因子 IC 诊断', tag: '体检', desc: 'Newey-West 自相关校准后的各维度秩相关 IC 与稳健性校验' },
  { group: '进阶研究与量化体检', to: '/stock-opt', label: '单股策略回测', tag: '单股', desc: '单只标的 10 套规则样本外走步回测与可信度分级' },
  { group: '进阶研究与量化体检', to: '/history', label: '历史快照对账', tag: '复盘', desc: '历史评分快照事后真实涨跌复核' },
  { group: '进阶研究与量化体检', to: '/capital', label: '大资金示范方案', tag: '3000万示例', desc: '高股息稳健组合现金垫、分红再投与压力情景示例' },
  { group: '进阶研究与量化体检', to: '/paper-trading', label: '日线模拟盘全榜', tag: '10年回测', desc: '34 套策略日线长期回测与样本外滚动优选详表' },
  { group: '进阶研究与量化体检', to: '/ths-data', label: '同花顺快讯与问财', tag: '资讯', desc: '7×24 财经快讯、自选研报摘要与问财条件选股快照' },
]

export const LOCAL_HUB: HubDef = {
  id: 'local',
  label: '高级工具',
  icon: '⚙',
  to: '/tools',
  routes: ['/ai-services', '/tradingview', '/broker', '/cloud-report'],
  tabs: [],
}

export const ROUTE_SUBTITLES: Record<string, string> = {
  '/': '今日决策驾驶舱',
  '/screener': '选股研判 · 统一选股器',
  '/horizons': '选股研判 · 三视角评分',
  '/valuation-map': '选股研判 · 估值矩阵',
  '/sectors': '选股研判 · 板块景气',
  '/history': '进阶研究 · 历史快照对账',
  '/stock-calc': '建仓与组合 · 单股建仓与做T',
  '/portfolio-lab': '建仓与组合 · 组合回测与寻优',
  '/stock-opt': '进阶研究 · 单股策略回测',
  '/capital': '进阶研究 · 大资金示范方案',
  '/realtime-paper': '模拟与信号 · 模拟交易台',
  '/strategies': '模拟与信号 · 策略信号池',
  '/evolution': '模拟与信号 · 进化经验卡',
  '/lhb': '模拟与信号 · 龙虎榜席位',
  '/quant-center': '进阶研究 · 量化验证中心',
  '/paper-trading': '进阶研究 · 日线模拟盘全榜',
  '/optimizer': '进阶研究 · 因子 IC 诊断',
  '/company-data': '公司档案 · 全市场 F10 资料库',
  '/ths-data': '公司档案 · 快讯与问财',
  '/tools': '全部工具目录',
  '/ai-services': '本机服务控制台',
  '/tradingview': 'TradingView 信号账本',
}

export const ALL_SEARCH_ROUTES: { to: string; label: string; group: string; desc: string }[] = [
  { to: '/', label: '今日决策驾驶舱', group: '首页', desc: '大盘温度、买区附近精选标的与风控纪律总览' },
  ...HUBS.flatMap((h) => h.tabs.map((t) => ({ to: t.to, label: t.label, group: h.label, desc: t.desc }))),
  ...ADVANCED_TOOLS.map((t) => ({ to: t.to, label: t.label, group: t.group, desc: t.desc })),
]
