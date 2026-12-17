/**
 * 研报库索引（reports）门户契约类型（与后端 Pydantic 模型同源）。
 * 未知字段通过宽松索引签名保留，避免把整行退化成无类型字典。
 */

/** 研报库列表中的单只标的入口。 */
export interface ReportIndexItem {
  // 基础标识
  symbol: string
  name: string
  market?: string | null
  board?: string | null
  industry?: string | null
  sector_id?: string | null
  sector_name?: string | null

  // 评分与评级
  rating?: string | null
  overall_score?: number | null
  trade_date?: string | null

  // 研报入口（相对站点根目录的 reports/<file>）
  report_file?: string | null
  report_href?: string | null
  /** docs/reports/<report_file> 产物是否真实存在；缺 report_file 时为 false。 */
  exists: boolean

  [key: string]: unknown
}

/** 按市场（A / HK / US）聚合的研报条目计数。 */
export interface ReportIndexMarketCount {
  market: string
  count: number
  [key: string]: unknown
}

/** 按板块（sector_id / sector_name）聚合的研报条目计数。 */
export interface ReportIndexSectorCount {
  sector_id?: string | null
  sector_name?: string | null
  count: number
  [key: string]: unknown
}

/** 研报库索引块：总览统计 + 逐条研报入口列表。 */
export interface ReportIndexBlock {
  total: number
  by_market: ReportIndexMarketCount[]
  by_sector: ReportIndexSectorCount[]
  items: ReportIndexItem[]
  [key: string]: unknown
}

/** 研报库索引整体载荷（report-index.json / GET /api/v1/reports）。 */
export interface ReportIndexPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  report_index: ReportIndexBlock
  [key: string]: unknown
}
