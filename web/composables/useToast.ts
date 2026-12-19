// 全站轻提示：成功 / 失败 / 普通提示，2.6 秒自动消失，不长期占位。
export interface ToastItem {
  id: number
  type: 'ok' | 'error' | 'info'
  text: string
}

let toastSeq = 0

export function useToast() {
  const items = useState<ToastItem[]>('ui_toasts', () => [])

  function dismiss(id: number) {
    items.value = items.value.filter((t) => t.id !== id)
  }

  function push(text: string, type: ToastItem['type'] = 'ok', ms = 2600) {
    if (!text) return
    const id = ++toastSeq
    items.value = [...items.value, { id, type, text }]
    if (import.meta.client) {
      setTimeout(() => dismiss(id), ms)
    }
  }

  return {
    items,
    dismiss,
    toast: (text: string, ms?: number) => push(text, 'ok', ms),
    toastError: (text: string, ms?: number) => push(text, 'error', ms ?? 3600),
    toastInfo: (text: string, ms?: number) => push(text, 'info', ms)
  }
}
