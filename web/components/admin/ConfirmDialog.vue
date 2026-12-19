<template>
  <Teleport to="body">
    <div v-if="open" class="mask" @click.self="onCancel">
      <div ref="panelRef" class="panel" role="alertdialog" aria-modal="true" :aria-label="title">
        <h3 class="title">{{ title }}</h3>
        <p class="msg">{{ message }}</p>
        <div class="foot">
          <button class="btn" type="button" data-autofocus :disabled="busy" @click="onCancel">
            {{ cancelText || '取消' }}
          </button>
          <button
            class="btn"
            :class="danger ? 'btn-danger' : 'btn-primary'"
            type="button"
            :disabled="busy"
            @click="emit('confirm')"
          >
            {{ busy ? '处理中…' : (confirmText || '确认') }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
// 危险操作确认框：Esc 等同取消、打开时焦点落在「取消」上、Tab 锁在框内。
const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    message: string
    confirmText?: string
    cancelText?: string
    danger?: boolean
    busy?: boolean
  }>(),
  { confirmText: '确认', cancelText: '取消', danger: false, busy: false }
)

const emit = defineEmits<{ (e: 'confirm'): void; (e: 'cancel'): void }>()

const panelRef = ref<HTMLElement | null>(null)
const openRef = toRef(props, 'open')

function onCancel() {
  if (props.busy) return
  emit('cancel')
}

useDialog({
  open: openRef,
  panel: panelRef,
  busy: computed(() => props.busy),
  onClose: onCancel
})
</script>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  background: rgba(6, 8, 14, .72);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 1100;
}

.panel {
  width: 440px;
  max-width: 100%;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, .45);
}

.title { margin: 0 0 10px; font-size: 15px; font-weight: 600; }
.msg { margin: 0 0 18px; color: var(--text-dim); font-size: 13px; line-height: 1.7; white-space: pre-line; }
.foot { display: flex; justify-content: flex-end; gap: 10px; }

.btn-danger {
  background: rgba(248, 113, 113, .16);
  border-color: rgba(248, 113, 113, .45);
  color: #fca5a5;
}
.btn-danger:hover:not(:disabled) { border-color: var(--danger); }
</style>
