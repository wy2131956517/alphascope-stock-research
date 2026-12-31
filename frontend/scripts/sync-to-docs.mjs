// 把 Nuxt 生成产物（.output/public）中"已迁移页面"同步到 docs/。
//
// 执行顺序约束（重要）：本脚本必须在 Python 的 build_site.py / build_static_site
// 之后执行。Python site_builder 会直接重写 docs/ 下的旧页面；若先同步 Nuxt 页、
// 再跑 Python 构建，Nuxt 页面会被 site_builder 再次覆盖。正确链路为：
//   python -m stock_research.web.export_json all
//   cd frontend && npm ci && npm run generate
//   node scripts/sync-to-docs.mjs --apply
//
// 默认只演练（dry-run），加 --apply 才真正写入；不删除、不触碰
// docs/reports、docs/data、docs/sectors、docs/stock_opt_data 等目录。
// 演练时逐项打印 [OK] / [缺失] 状态，缺失页面跳过且退出码 0。
// 同步内容：
//   - 门户页：历史兼容文件名（quant_center.html / paper.html / report_index.html 等）、
//     干净路由文件（quant-center.html）和路由目录索引（<route>/index.html + _payload.json）；
//   - docs/_nuxt：整目录替换，清掉旧 hash 文件，避免旧构建残留越积越多。
import { cp, mkdir, readFile, rm, stat } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const frontendRoot = resolve(__dirname, '..')
const repoRoot = resolve(frontendRoot, '..')
const outRoot = resolve(frontendRoot, '.output', 'public')
const docsRoot = resolve(repoRoot, 'docs')

// Nuxt 路由 -> docs 历史兼容文件名（旧链接继续可用）。
const PAGE_MAP = [
  { route: 'index', target: 'index.html' },
  { route: 'horizons', target: 'horizons.html' },
  { route: 'quant-center', target: 'quant_center.html' },
  { route: 'portfolio-lab', target: 'portfolio_lab.html' },
  { route: 'paper-trading', target: 'paper.html' },
  { route: 'screener', target: 'screener.html' },
  { route: 'capital', target: 'capital.html' },
  { route: 'validation', target: 'validation.html' },
  { route: 'strategies', target: 'strategies.html' },
  // 新版 /ai-plan 写入 docs/ai-plan.html（连字符）；旧版完整交互计算器 docs/ai_plan.html
  // （下划线，Python site_builder 生成）保留不改，新页内提供跳转链接。
  { route: 'ai-plan', target: 'ai-plan.html' },
  { route: 'report-index', target: 'report_index.html' },
  // 原独立工具页：旧文件名直接由新 Nuxt 页面接管（旧内容已删除，链接不失效）
  { route: 'stock-calc', target: 'stock_calc.html' },
  { route: 'stock-opt', target: 'stock_opt.html' },
  { route: 'valuation-map', target: 'valuation_map.html' },
  { route: 'sectors', target: 'sectors/index.html' },
  { route: 'lhb', target: 'lhb.html' },
  { route: 'history', target: 'history.html' },
  { route: 'optimizer', target: 'optimizer.html' },
  { route: 'portfolio', target: 'portfolio.html' },
  { route: 'realtime-paper', target: 'realtime_paper.html' },
  { route: 'ths-data', target: 'ths_data.html' },
  { route: 'company-data', target: 'company_data.html' },
  { route: 'broker', target: 'broker.html' },
  { route: 'cloud-report', target: 'cloud_report.html' },
  { route: 'build-plan', target: 'build_plan.html' },
  { route: 'tools', target: 'tools.html' },
  { route: 'ai-services', target: 'ai-services.html' },
  { route: 'tradingview', target: 'tradingview.html' },
  { route: 'evolution', target: 'evolution.html' },
]

// Nuxt 静态资源目录整体同步到 docs/_nuxt
const ASSET_DIR = '_nuxt'

// 解析某个路由对应的源 HTML 文件；找不到返回 null。
function resolveSource(route) {
  if (route === 'index') {
    const rootHtml = resolve(outRoot, 'index.html')
    return existsSync(rootHtml) ? rootHtml : null
  }
  const candidates = [
    resolve(outRoot, route, 'index.html'),
    resolve(outRoot, `${route}.html`),
  ]
  return candidates.find((p) => existsSync(p)) ?? null
}

async function isReactSpaDocsRoot() {
  const indexPath = resolve(docsRoot, 'index.html')
  if (!existsSync(indexPath)) return false
  try {
    const html = await readFile(indexPath, 'utf8')
    return html.includes('id="root"') && html.includes('./assets/index-')
  } catch {
    return false
  }
}

async function main() {
  const apply = process.argv.includes('--apply')
  if (!existsSync(outRoot)) {
    console.error(`[sync-docs] 未找到构建产物 ${outRoot}，请先运行 npm run generate`)
    process.exitCode = 1
    return
  }

  // 保护 AlphaScope React SPA 入口：每日 CI 刷新只更新数据与兼容子页，绝不回写覆盖 docs/index.html。
  const preserveSpaRoot = await isReactSpaDocsRoot() && !process.argv.includes('--overwrite-spa')
  if (preserveSpaRoot) {
    console.log('[sync-docs] 检测到 docs/index.html 为 AlphaScope React SPA，自动跳过覆盖 index.html / 404.html / _payload.json。')
  }

  const tasks = []
  let missing = 0
  for (const { route, target } of PAGE_MAP) {
    if (preserveSpaRoot && route === 'index') {
      continue
    }
    const src = resolveSource(route)
    if (!src) {
      missing += 1
      console.warn(`[sync-docs] [缺失] ${route} -> ${target}（.output/public 中未找到页面 HTML，已跳过）`)
      continue
    }
    // 1) 历史兼容文件名（例如 quant_center.html / paper.html / report_index.html）
    if (route === 'sectors') {
      // /sectors 的旧入口就是 sectors/index.html；再写一份 sectors.html 干净路由
      tasks.push({ src, dst: resolve(docsRoot, 'sectors/index.html'), route, target: 'sectors/index.html' })
      tasks.push({ src, dst: resolve(docsRoot, 'sectors.html'), route, target: 'sectors.html' })
      const payloadSrc = resolve(outRoot, route, '_payload.json')
      if (existsSync(payloadSrc)) tasks.push({ src: payloadSrc, dst: resolve(docsRoot, 'sectors/_payload.json'), route, target: 'sectors/_payload.json' })
      console.log(`[sync-docs] [OK] ${route} -> ${target}`)
      continue
    }
    tasks.push({ src, dst: resolve(docsRoot, target), route, target })
    // 2) 干净路由文件：/alphascope-stock-research/quant-center 可直接命中 quant-center.html
    if (route !== 'index' && `${route}.html` !== target) {
      tasks.push({ src, dst: resolve(docsRoot, `${route}.html`), route, target: `${route}.html` })
    }
    // 3) 路由目录索引 + payload：兼容目录式静态托管和页面预加载的 _payload.json
    if (route !== 'index' && target !== `${route}/index.html`) {
      tasks.push({ src, dst: resolve(docsRoot, route, 'index.html'), route, target: `${route}/index.html` })
      const payloadSrc = resolve(outRoot, route, '_payload.json')
      if (existsSync(payloadSrc)) {
        tasks.push({
          src: payloadSrc,
          dst: resolve(docsRoot, route, '_payload.json'),
          route,
          target: `${route}/_payload.json`,
        })
      }
    }
    console.log(`[sync-docs] [OK] ${route} -> ${target}`)
  }
  // 根 _payload.json（首页预加载引用）
  const rootPayload = resolve(outRoot, '_payload.json')
  if (!preserveSpaRoot && existsSync(rootPayload)) {
    tasks.push({ src: rootPayload, dst: resolve(docsRoot, '_payload.json'), route: 'index', target: '_payload.json' })
  }
  // 站点根文件：图标、robots、站点地图与 404 页
  for (const name of ['favicon.svg', 'robots.txt', 'sitemap.xml', '404.html']) {
    if (preserveSpaRoot && name === '404.html') continue
    const src = resolve(outRoot, name)
    if (existsSync(src)) {
      tasks.push({ src, dst: resolve(docsRoot, name), route: 'index', target: name })
    }
  }

  const assetSrc = resolve(outRoot, ASSET_DIR)
  if (existsSync(assetSrc)) {
    tasks.push({ src: assetSrc, dst: resolve(docsRoot, ASSET_DIR), dir: true })
    console.log(`[sync-docs] [OK] _nuxt 静态资源目录`)
  } else {
    missing += 1
    console.warn(`[sync-docs] [缺失] _nuxt 静态资源目录（未找到，已跳过）`)
  }

  for (const t of tasks) {
    const st = await stat(t.src)
    console.log(`[sync-docs] ${apply ? '复制' : '将复制'} ${t.src.replace(repoRoot, '')} -> ${t.dst.replace(repoRoot, '')}${t.dir ? ' (目录)' : ` (${(st.size / 1024).toFixed(1)} KB)`}`)
  }
  if (!apply) {
    console.log(`[sync-docs] 演练模式：未写入任何文件${missing ? `（${missing} 项缺失）` : ''}。确认后加 --apply。`)
    return
  }
  for (const t of tasks) {
    await mkdir(dirname(t.dst), { recursive: true })
    if (t.dir) {
      // 整目录替换：清掉上次构建留下的旧 hash 资源，避免 docs/_nuxt 无限膨胀
      await rm(t.dst, { recursive: true, force: true })
      await cp(t.src, t.dst, { recursive: true, force: true })
    } else {
      await cp(t.src, t.dst, { force: true })
    }
  }
  console.log(`[sync-docs] 已同步 ${tasks.length} 项到 docs/`)
}

main().catch((err) => {
  console.error('[sync-docs] 失败：', err)
  process.exitCode = 1
})