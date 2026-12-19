// 弹窗通用行为：打开自动聚焦第一个输入、Esc 关闭、Tab 焦点锁在弹窗内、
// 有未提交内容时关闭要先确认（页内二次确认，不用 window.confirm 阻塞）。
import type { Ref } from 'vue'

export interface DialogOptions {
  open: Ref<boolean>
  /** 弹窗面板元素，用来聚焦和锁焦点 */
  panel: Ref<HTMLElement | null>
  /** 真正关闭弹窗 */
  onClose: () => void
  /** 是否已经填了内容；返回 true 时关闭要先确认 */
  isDirty?: () => boolean
  /** 提交中：此时 Esc / 点遮罩都不关弹窗 */
  busy?: Ref<boolean>
}

const FOCUSABLE =
  'input:not([type="hidden"]):not([disabled]), textarea:not([disabled]), select:not([disabled]), button:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function useDialog(options: DialogOptions) {
  const confirming = ref(false)

  function requestClose() {
    if (options.busy?.value) return
    if (options.isDirty?.()) {
      confirming.value = true
      return
    }
    options.onClose()
  }

  function forceClose() {
    confirming.value = false
    options.onClose()
  }

  function cancelConfirm() {
    confirming.value = false
  }

  function onKeydown(e: KeyboardEvent) {
    if (!options.open.value) return
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      requestClose()
      return
    }
    if (e.key !== 'Tab') return
    const el = options.panel.value
    if (!el) return
    const nodes = Array.from(el.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
      (n) => n.offsetParent !== null
    )
    if (!nodes.length) return
    const first = nodes[0]
    const last = nodes[nodes.length - 1]
    const active = document.activeElement as HTMLElement | null
    if (e.shiftKey && (active === first || !el.contains(active))) {
      e.preventDefault()
      last.focus()
    } else if (!e.shiftKey && active === last) {
      e.preventDefault()
      first.focus()
    }
  }

  watch(options.open, async (open) => {
    if (!open) {
      confirming.value = false
      return
    }
    await nextTick()
    const el = options.panel.value
    if (!el) return
    const target =
      el.querySelector<HTMLElement>('[data-autofocus]') || el.querySelector<HTMLElement>(FOCUSABLE)
    target?.focus?.()
  })

  onMounted(() => window.addEventListener('keydown', onKeydown, true))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown, true))

  return { confirming, requestClose, forceClose, cancelConfirm }
}
