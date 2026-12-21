/**
 * ECharts 按需注册入口（只注册当前门户实际使用的图表与组件）。
 *
 * 关键性能点：不要 `import('echarts/charts')` 后访问命名空间对象——那样会把
 * 全部图表类型都打进产物（约 1.5MB JS）。这里使用具名导入，Rollup 可静态
 * 摇树，只保留散点图 + 坐标轴/提示/标线 + Canvas 渲染器。
 */
import * as echarts from 'echarts/core'
import { ScatterChart, CandlestickChart, LineChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  MarkLineComponent,
  MarkPointComponent,
  DataZoomComponent,
  LegendComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  ScatterChart,
  CandlestickChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  MarkLineComponent,
  MarkPointComponent,
  DataZoomComponent,
  LegendComponent,
  CanvasRenderer,
])

export { echarts }