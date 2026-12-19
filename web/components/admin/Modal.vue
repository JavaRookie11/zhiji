<template>
  <Teleport to="body">
    <div v-if="open" class="mask" @click.self="requestClose">
      <div
        ref="panelRef"
        class="panel"
        :style="panelStyle"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
      >
        <div class="head">
          <h3 class="title">{{ title }}</h3>
          <button class="btn btn-sm btn-ghost" type="button" :disabled="busy" @click="requestClose">关闭</button>
        </div>
        <div class="body">
          <slot />
        </div>
        <div v-if="confirming" class="confirm-bar">
          <span>有未保存的修改，确定关闭？</span>
          <button class="btn btn-sm btn-ghost" type="button" @click="cancelConfirm">继续编辑</button>
          <button class="btn btn-sm btn-danger" type="button" @click="forceClose">关闭</button>
        </div>
        <div class="foot">
          <slot name="footer" />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
// 后台通用弹窗：Esc 关闭、打开聚焦第一个输入、Tab 锁在弹窗内、
// 表单改过再关闭要先确认（页内二次确认，不阻塞浏览器）。
const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    /** 面板宽度，默认 560px */
    width?: string
    /** 提交中：此时 Esc / 点遮罩 / 关闭按钮都不关弹窗 */
    busy?: boolean
  }>(),
  { width: '560px', busy: false }
)

const emit = defineEmits<{ (e: 'close'): void }>()

const panelStyle = computed(() => ({ width: props.width }))
const panelRef = ref<HTMLElement | null>(null)
const openRef = toRef(props, 'open')

let snapshot = ''

/** 打开时记一份表单初值，关闭时对比就知道用户改没改。 */
function snapshotValues() {
  const el = panelRef.value
  if (!el) return ''
  return Array.from(el.querySelectorAll<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>('input, textarea, select'))
    .map((n) => (n.type === 'checkbox' || n.type === 'radio' ? String(n.checked) : n.value))
    .join('|')
}

const { confirming, requestClose, forceClose, cancelConfirm } = useDialog({
  open: openRef,
  panel: panelRef,
  busy: computed(() => props.busy),
  onClose: () => emit('close'),
  isDirty: () => snapshot !== '' && snapshotValues() !== snapshot
})

watch(openRef, async (open) => {
  if (!open) {
    snapshot = ''
    return
  }
  await nextTick()
  snapshot = snapshotValues()
})
</script>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  background: rgba(6, 8, 14, .72);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 48px 16px;
  overflow-y: auto;
  z-index: 1000;
}

.panel {
  max-width: 100%;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 24px 60px rgba(0, 0, 0, .45);
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
}

.title { margin: 0; font-size: 15px; font-weight: 600; }
.body { padding: 18px 20px; }
.foot {
  padding: 14px 20px;
  border-top: 1px solid var(--border);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.confirm-bar {
  margin: 0 20px 12px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid rgba(251, 191, 36, .35);
  background: rgba(251, 191, 36, .08);
  color: #fcd34d;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.confirm-bar span { flex: 1; min-width: 160px; }
.btn-danger {
  background: rgba(248, 113, 113, .16);
  border-color: rgba(248, 113, 113, .45);
  color: #fca5a5;
}
</style>
