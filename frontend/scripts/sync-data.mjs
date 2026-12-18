// 把 docs/data 下门户页面使用的顶层 JSON 同步到 frontend/public/data，供 Nuxt dev/generate 读取。
// 注意：public/data 是构建期临时副本，写入 .gitignore；源头以 docs/data 为准。
// 默认只复制 docs/data 顶层 JSON，避免把 companies 等大体量分片打进 Nuxt 构建产物；
// 本地 dev（predev 带 --with-companies）额外复制到 public/data/companies，供 /company-data 按需请求。
import { cp, mkdir, readdir, rm } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const frontendRoot = resolve(__dirname, '..')
const repoRoot = resolve(frontendRoot, '..')
const srcDir = resolve(repoRoot, 'docs', 'data')
const dstDir = resolve(frontendRoot, 'public', 'data')
const withCompanies = process.argv.includes('--with-companies')

async function main() {
  if (!existsSync(srcDir)) {
    console.warn(`[sync-data] 未找到 ${srcDir}，跳过。请先运行 python -m stock_research.web.export_json all`)
    return
  }
  // 重建临时目录，清掉以前递归复制的 companies 等旧分片
  await rm(dstDir, { recursive: true, force: true })
  await mkdir(dstDir, { recursive: true })
  const entries = await readdir(srcDir, { withFileTypes: true })
  const copied = []
  for (const entry of entries) {
    if (!entry.isFile() || !entry.name.endsWith('.json')) continue
    await cp(resolve(srcDir, entry.name), resolve(dstDir, entry.name))
    copied.push(entry.name)
  }
  console.log(`[sync-data] 已同步 ${copied.length} 个顶层 JSON 到 public/data：${copied.join(', ')}`)
  // 单股回测 / 建仓测算的按需明细分片（体积小，构建预览也需要）
  for (const dirName of ['stock-calc-details', 'stock-opt-details', 'portfolio-lab-history']) {
    const dirSrc = resolve(srcDir, dirName)
    if (existsSync(dirSrc)) {
      await cp(dirSrc, resolve(dstDir, dirName), { recursive: true })
      console.log(`[sync-data] 已同步按需明细分片 ${dirName}`)
    }
  }
  if (withCompanies) {
    const companySrc = resolve(srcDir, 'companies')
    if (existsSync(companySrc)) {
      await cp(companySrc, resolve(dstDir, 'companies'), { recursive: true })
      console.log('[sync-data] 开发模式：已额外同步 companies 分片目录到 public/data/companies')
    } else {
      console.warn('[sync-data] 未找到 docs/data/companies，company-data 页面开发模式无数据')
    }
  }
}

main().catch((err) => {
  console.error('[sync-data] 失败：', err)
  process.exitCode = 1
})