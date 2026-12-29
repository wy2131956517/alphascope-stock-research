import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * 响应式 ECharts 明暗主题令牌（监听 html[data-theme] 与 prefers-color-scheme），
 * 解决深色模式下白底 tooltip 刺眼与浅色模式下硬编码深色图块割裂的问题。
 */
export function useChartTheme() {
  const isDark = ref(false)
  let observer: MutationObserver | null = null
  let media: MediaQueryList | null = null

  function detect() {
    if (typeof document === 'undefined') return
    const attr = document.documentElement.getAttribute('data-theme')
    if (attr === 'dark') {
      isDark.value = true
      return
    }
    if (attr === 'light') {
      isDark.value = false
      return
    }
    isDark.value = Boolean(window.matchMedia?.('(prefers-color-scheme: dark)').matches)
  }

  onMounted(() => {
    detect()
    if (typeof MutationObserver !== 'undefined') {
      observer = new MutationObserver(detect)
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    }
    if (typeof window !== 'undefined' && window.matchMedia) {
      media = window.matchMedia('(prefers-color-scheme: dark)')
      media.addEventListener?.('change', detect)
    }
  })

  onBeforeUnmount(() => {
    observer?.disconnect()
    observer = null
    media?.removeEventListener?.('change', detect)
    media = null
  })

  const palette = computed(() =>
    isDark.value
      ? {
          isDark: true,
          bg: '#0e1626',
          text: '#cbd5e1',
          muted: '#8b9bb4',
          axisLine: '#334155',
          splitLine: 'rgba(148, 163, 184, 0.16)',
          tooltipBg: '#111a2b',
          tooltipBorder: '#334155',
          tooltipText: '#e8eef8',
          up: '#f87171',
          down: '#34d399',
        }
      : {
          isDark: false,
          bg: '#ffffff',
          text: '#334155',
          muted: '#64748b',
          axisLine: '#cbd5e1',
          splitLine: 'rgba(148, 163, 184, 0.22)',
          tooltipBg: '#ffffff',
          tooltipBorder: '#e2e8f0',
          tooltipText: '#0f172a',
          up: '#dc2626',
          down: '#059669',
        },
  )

  return { isDark, palette }
}
