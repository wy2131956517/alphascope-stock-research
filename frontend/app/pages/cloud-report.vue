<template>
  <main class="tool-wrap">
    <section class="tool-hero">
      <h1>云端完整研报</h1>
      <p class="tool-lead">
        输入股票代码或名称，通过 GitHub Actions 在云端抓取最新行情与财务数据、运行评分引擎并重建门户，生成一份完整研报（通常 1–4 分钟）。需要你有该仓库的 GitHub 账号权限（wy2131956517）。
      </p>
    </section>

    <section class="tool-card cr-box">
      <div class="tool-ctl">
        <input v-model="q" class="tool-input" style="max-width:360px" type="text" placeholder="输入股票代码或名称，如 600519 / 00700 / AAPL / 贵州茅台" @keydown.enter.prevent="submit(true)" />
        <button class="tool-btn primary" type="button" :disabled="!q.trim()" @click="submit(true)">生成完整研报</button>
      </div>
      <div class="tool-pill-row" style="margin-bottom:6px">
        <button v-for="c in chips" :key="c" type="button" class="tool-btn sm" @click="q = c">{{ c }}</button>
      </div>
      <p class="tool-sub" style="margin:6px 0 0">
        支持 6 位 A 股代码、5 位港股代码、美股代码或中文名称。每天云端额度有限，提交前请确认标的；不要把此入口当作实时行情或投资建议。
      </p>

      <div v-if="state.status !== 'idle'" class="cr-status" :class="state.status">
        <template v-if="state.status === 'waiting_issue'">
          <div class="cr-head"><span class="cr-spin" />等待你在 GitHub 提交云端任务 <span class="tool-tag brand">第 1 步</span></div>
          <div class="cr-body">
            已打开（或可手动打开）GitHub 预填任务页：<b>[云端研报] {{ state.target }}</b>。<br />
            请在 GitHub 页面底部点击绿色按钮 <b>Create issue / 创建 Issue</b>（如未登录请先登录账号 <b>wy2131956517</b>）。提交后本页会自动识别并进入生成进度。
            <div class="tool-ctl" style="margin:10px 0 0">
              <a class="tool-btn primary" :href="state.issueUrl || issueUrlFor(state.target)" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">↗ 打开 GitHub 任务页</a>
              <button class="tool-btn" type="button" @click="pollList(true)">我已提交，立即检查</button>
            </div>
            <div v-if="manualHint" class="cr-hint">{{ manualHint }}</div>
            <div v-if="rateLimited" class="cr-hint">GitHub 公开接口暂时限流，自动检测会放慢；你仍可以直接打开 Actions 页面或稍等自动重试。</div>
          </div>
        </template>

        <template v-else-if="state.status === 'submitted'">
          <div class="cr-head"><span class="cr-spin" />云端已接单，正在生成完整研报… <span class="tool-tag brand">第 2 步</span></div>
          <div class="cr-body">
            任务 <b>#{{ state.issueNumber }}</b> 已提交给 GitHub Actions，目标：<b>{{ state.target }}</b>。<br />
            正在安装环境、抓取实时行情与财务数据、运行评分引擎并重建门户页面。通常 1–4 分钟，首次可能 3–5 分钟；请保持本页打开，完成后会自动显示研报入口。
            <div class="tool-ctl" style="margin:10px 0 0">
              <a v-if="state.issueUrl" class="tool-btn" :href="state.issueUrl" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">查看任务 Issue #{{ state.issueNumber }}</a>
              <a class="tool-btn" :href="ACTIONS_PAGE" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">查看 Actions 运行日志</a>
            </div>
          </div>
        </template>

        <template v-else-if="state.status === 'success'">
          <div class="cr-head">完整研报已生成并上线 <span class="tool-tag ok">第 3 步完成</span></div>
          <div class="cr-body">
            标的：<b>{{ state.target }}</b>{{ state.issueNumber ? ` · 云端任务 #${state.issueNumber}` : '' }}<br />
            研报已更新到 AlphaScope 门户，可直接打开查看完整内容（估值、技术面、三视角评分、建仓与做 T 计划等）。
            <div class="tool-ctl" style="margin:10px 0 0">
              <a class="tool-btn primary" :href="state.reportUrl" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">打开完整研报 →</a>
              <button class="tool-btn" type="button" @click="goPortal">返回投研门户</button>
              <a v-if="state.issueUrl" class="tool-btn" :href="state.issueUrl" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">查看云端任务记录</a>
            </div>
            <div class="cr-hint">如果研报链接短暂显示 404，是 GitHub Pages 正在部署，通常 30–60 秒后刷新即可。</div>
          </div>
        </template>

        <template v-else-if="state.status === 'failed'">
          <div class="cr-head">云端生成失败 <span class="tool-tag bad">需要重试</span></div>
          <div class="cr-body">
            目标 <b>{{ state.target }}</b> 的云端任务没有成功完成。{{ state.failMsg }}
            <div class="tool-ctl" style="margin:10px 0 0">
              <button class="tool-btn primary" type="button" @click="submit(true)">重新提交云端任务</button>
              <a v-if="state.issueUrl" class="tool-btn" :href="state.issueUrl" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">查看任务 Issue</a>
              <a class="tool-btn" :href="ACTIONS_PAGE" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;text-decoration:none">查看 Actions 日志</a>
            </div>
            <div class="cr-hint">常见原因：目标代码无法识别、数据源暂时不可达、或 Actions 首次安装依赖超时。可稍后重试。</div>
          </div>
        </template>
      </div>
    </section>

    <div class="tool-note">
      如果你正在本地运行门户，也可以使用本地完整研报接口 <code>POST /api/research</code>（需要后端与联网），通常 1–3 分钟生成并保存到本机 <code>reports/</code> 和 <code>docs/reports/</code>。
    </div>
  </main>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'

useHead({ title: '云端完整研报 · AlphaScope' })

const REPO = 'wy2131956517/alphascope-stock-research'
const PAGES_SITE = 'https://wy2131956517.github.io/alphascope-stock-research'
const ISSUE_NEW = `https://github.com/${REPO}/issues/new`
const ACTIONS_PAGE = `https://github.com/${REPO}/actions/workflows/cloud-research.yml`
const API = `https://api.github.com/repos/${REPO}`
const MARKER = 'alphascope-cloud-research'
const STORE_KEY = 'alphascope_cloud_job_v1'
const chips = ['600519', '000001', '600036', '00700', 'AAPL', '贵州茅台']

const q = ref('')
const manualHint = ref('')
const rateLimited = ref(false)
let pollTimer: ReturnType<typeof setTimeout> | null = null
let pollBusy = false

type Status = 'idle' | 'waiting_issue' | 'submitted' | 'success' | 'failed'
const state = reactive<{ target: string; startTs: number; issueNumber: number | null; issueUrl: string; status: Status; reportUrl: string; failMsg: string; updatedAt: number }>({
  target: '', startTs: 0, issueNumber: null, issueUrl: '', status: 'idle', reportUrl: '', failMsg: '', updatedAt: 0,
})
const runtimeConfig = useRuntimeConfig()
const appBase = (runtimeConfig.app.baseURL as string) || '/'
const base = appBase.endsWith('/') ? appBase : `${appBase}/`

function nowSec() { return Math.floor(Date.now() / 1000) }
function saveState() {
  state.updatedAt = nowSec()
  try { localStorage.setItem(STORE_KEY, JSON.stringify(state)) } catch {}
}
function loadState() {
  try {
    const raw = localStorage.getItem(STORE_KEY)
    if (!raw) return false
    const s = JSON.parse(raw)
    if (!s || typeof s !== 'object' || typeof s.startTs !== 'number' || !s.startTs) return false
    if (nowSec() - s.startTs > 1800) return false
    if (!s.target || !validTarget(s.target)) return false
    Object.assign(state, s)
    return true
  } catch { return false }
}
function normalizeTarget(raw: string) {
  const t = String(raw || '').trim()
  if (!t) return ''
  let m = t.match(/^(?:sh|sz|bj)(\d{6})$/i)
  if (m) return m[1]
  m = t.match(/^(\d{6})\.(?:sh|sz|bj)$/i)
  if (m) return m[1]
  m = t.match(/^hk(\d{1,5})$/i)
  if (m) return ('00000' + m[1]).slice(-5)
  m = t.match(/^(\d{1,5})\.hk$/i)
  if (m) return ('00000' + m[1]).slice(-5)
  return t
}
function validTarget(t: string) { return /^[0-9A-Za-z.\u4e00-\u9fa5]{1,20}$/.test(t) }
function issueTitle(t: string) { return `[云端研报] ${t}` }
function issueBody(t: string) {
  return `<!-- ${MARKER} -->\n股票: ${t}\n\n来源：AlphaScope 网页「云端完整研报」\n提交时间：${new Date().toLocaleString('zh-CN')}\n请保持本 Issue 打开，GitHub Actions 会自动生成完整研报并在回复链接后关闭。`
}
function issueUrlFor(t: string) {
  return `${ISSUE_NEW}?title=${encodeURIComponent(issueTitle(t))}&body=${encodeURIComponent(issueBody(t))}`
}
function clearPoll() { if (pollTimer) { clearTimeout(pollTimer); pollTimer = null } }
function schedule(fn: () => void, ms: number) { clearPoll(); pollTimer = setTimeout(fn, ms) }
async function fetchJson(url: string) {
  const res = await fetch(`${url}${url.includes('?') ? '&' : '?'}ts=${Date.now()}`, {
    headers: { Accept: 'application/vnd.github+json' }, cache: 'no-store',
  })
  if (res.status === 403) { rateLimited.value = true; throw new Error('rate_limited') }
  if (!res.ok) throw new Error(`http_${res.status}`)
  return res.json()
}

async function pollList(manual = false) {
  if (state.status !== 'waiting_issue' || pollBusy) return
  pollBusy = true
  manualHint.value = ''
  try {
    const list = await fetchJson(`${API}/issues?state=all&sort=created&direction=desc&per_page=30`)
    pollBusy = false
    if (!Array.isArray(list)) { schedule(() => pollList(), 10000); return }
    const title = issueTitle(state.target)
    const found = list.find((it: any) => {
      if (!it || it.pull_request || it.title !== title) return false
      if (!String(it.body || '').includes(MARKER)) return false
      const created = Date.parse(it.created_at) / 1000
      return !(created && created < state.startTs - 300)
    })
    if (found) {
      state.issueNumber = found.number
      state.issueUrl = found.html_url || `https://github.com/${REPO}/issues/${found.number}`
      state.status = 'submitted'
      saveState()
      pollIssue()
      return
    }
    if (manual) manualHint.value = '还没有检测到你提交的任务。请确认已在 GitHub 新标签页点击绿色「Create issue / 创建 Issue」。'
    schedule(() => pollList(), 8000)
  } catch {
    pollBusy = false
    schedule(() => pollList(), 15000)
  }
}

function extractReportUrl(text: string) {
  const m = String(text || '').match(/https:\/\/wy2131956517\.github\.io\/alphascope-stock-research\/reports\/[^\s)<>"']+\.html/)
  return m ? m[0] : ''
}
async function pollIssue() {
  if (state.status !== 'submitted' || !state.issueNumber || pollBusy) return
  pollBusy = true
  const num = state.issueNumber
  try {
    const it = await fetchJson(`${API}/issues/${num}`)
    if (!it) throw new Error('empty')
    if (it.state === 'closed') {
      const comments = await fetchJson(`${API}/issues/${num}/comments?per_page=50`)
      pollBusy = false
      let reportUrl = '', failText = ''
      for (const c of comments || []) {
        const b = String(c.body || '')
        const u = extractReportUrl(b)
        if (u) reportUrl = u
        if (b.includes('云端完整研报生成失败') || b.includes('云端生成失败')) failText = '云端任务运行失败，请查看 Actions 日志排查。'
      }
      if (reportUrl) { state.status = 'success'; state.reportUrl = reportUrl; saveState(); clearPoll(); return }
      state.status = 'failed'
      state.failMsg = failText || '任务已关闭，但没有读取到研报链接。请查看任务 Issue 或 Actions 日志。'
      saveState(); clearPoll(); return
    }
    pollBusy = false
    schedule(() => pollIssue(), 10000)
  } catch {
    pollBusy = false
    schedule(() => pollIssue(), 20000)
  }
}

function submit(retry = false) {
  if (!retry) q.value = q.value.trim()
  const t = normalizeTarget(q.value)
  if (!t) return
  if (!validTarget(t)) { manualHint.value = '股票代码或名称格式不正确：请输入 6 位 A 股代码、5 位港股代码、美股代码或中文名称（最多 20 个字符）。'; return }
  clearPoll()
  manualHint.value = ''
  Object.assign(state, { target: t, startTs: nowSec(), issueNumber: null, issueUrl: issueUrlFor(t), status: 'waiting_issue', reportUrl: '', failMsg: '', updatedAt: nowSec() })
  saveState()
  let w: Window | null = null
  try { w = window.open(state.issueUrl, '_blank', 'noopener') } catch {}
  if (!w) { try { window.location.href = state.issueUrl } catch {} }
  schedule(() => pollList(), 2500)
}
function goPortal() { window.location.href = `${base}` }

onMounted(() => {
  rateLimited.value = false
  try {
    const sp = new URLSearchParams(window.location.search)
    const q0 = normalizeTarget(sp.get('q') || sp.get('target') || '')
    if (q0) q.value = q0
  } catch {}
  if (loadState()) {
    q.value = state.target || q.value
    if (state.status === 'waiting_issue') schedule(() => pollList(), 1000)
    else if (state.status === 'submitted') schedule(() => pollIssue(), 1000)
  }
})
onBeforeUnmount(clearPoll)
</script>

<style scoped>
.cr-box { border-color: color-mix(in srgb, var(--brand) 25%, var(--line)); }
.cr-status { margin-top: 14px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-2); padding: 12px 13px; }
.cr-status.success { border-color: color-mix(in srgb, #059669 45%, var(--line)); background: var(--down-soft); }
.cr-status.failed { border-color: color-mix(in srgb, var(--up) 45%, var(--line)); background: var(--up-soft); }
.cr-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-weight: 800; font-size: 13.5px; }
.cr-body { margin-top: 7px; font-size: 12.5px; line-height: 1.75; color: var(--ink-2); }
.cr-hint { margin-top: 8px; font-size: 11.5px; color: #b45309; font-weight: 600; line-height: 1.6; }
.cr-spin { width: 13px; height: 13px; border: 2px solid var(--line); border-top-color: var(--brand); border-radius: 50%; display: inline-block; animation: crspin .9s linear infinite; }
@keyframes crspin { to { transform: rotate(360deg); } }
code { background: var(--surface-3, #f1f5f9); border-radius: 4px; padding: 1px 4px; font-size: 11.5px; }
</style>