<template>
  <Teleport to="body">
    <div v-if="open" class="mask" @click.self="emit('close')">
      <div class="panel" :style="panelStyle">
        <div class="head">
          <h3 class="title">{{ title }}</h3>
          <button class="btn btn-sm btn-ghost" type="button" @click="emit('close')">关闭</button>
        </div>
        <div class="body">
          <slot />
        </div>
        <div class="foot">
          <slot name="footer" />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    /** 面板宽度，默认 560px */
    width?: string
  }>(),
  { width: '560px' }
)

const emit = defineEmits<{ (e: 'close'): void }>()

const panelStyle = computed(() => ({ width: props.width }))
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
</style>
