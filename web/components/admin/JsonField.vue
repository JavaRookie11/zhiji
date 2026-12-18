<template>
  <div class="field">
    <label v-if="label" class="label">{{ label }}</label>
    <textarea
      class="textarea mono"
      :rows="rows"
      :value="modelValue"
      :placeholder="placeholder"
      spellcheck="false"
      @input="onInput"
    />
    <div v-if="error" class="err small">{{ error }}</div>
    <div v-else-if="hint" class="mute-2 small">{{ hint }}</div>
  </div>
</template>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    modelValue: string
    label?: string
    placeholder?: string
    rows?: number
    hint?: string
  }>(),
  { label: '', placeholder: '{}', rows: 6, hint: '' }
)

const emit = defineEmits<{ (e: 'update:modelValue', v: string): void }>()

const error = ref('')

function onInput(e: Event) {
  const target = e.target as HTMLTextAreaElement
  error.value = ''
  emit('update:modelValue', target.value)
}

/**
 * 解析 JSON 文本；必须是 JSON 对象（不能是数组 / 标量）。
 * 成功返回 { ok: true, value }，失败返回 { ok: false } 并在组件内提示错误。
 */
function parse(): { ok: boolean; value?: Record<string, any> } {
  const raw = (props.modelValue || '').trim()
  if (!raw) {
    error.value = ''
    return { ok: true, value: {} }
  }
  try {
    const parsed = JSON.parse(raw)
    if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
      error.value = '必须是 JSON 对象，例如 {"key": "value"}'
      return { ok: false }
    }
    error.value = ''
    return { ok: true, value: parsed as Record<string, any> }
  } catch (e: any) {
    error.value = 'JSON 格式错误：' + (e && e.message ? e.message : '解析失败')
    return { ok: false }
  }
}

defineExpose({ parse })
</script>

<style scoped>
.err { color: var(--danger); margin-top: 6px; }
.textarea { min-height: 120px; }
</style>
