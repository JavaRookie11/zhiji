<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { fileExt, readImageMeta, type UploadedAsset } from '~/utils/media'

const props = withDefaults(
  defineProps<{
    endpoint: string
    assets: UploadedAsset[]
    accept?: string
    max?: number
    disabled?: boolean
    label?: string
    hint?: string
    /** asset_id -> 合规校验结果（视频页回填用） */
    compliance?: Record<number, { passed: boolean; reasons: string[] }> | null
    /** 第一个素材的角标，例如「首帧」 */
    firstItemLabel?: string
  }>(),
  {
    accept: 'image/png,image/jpeg,image/webp,image/bmp',
    max: 4,
    disabled: false,
    label: '上传参考图',
    hint: '',
    compliance: null,
    firstItemLabel: ''
  }
)

const emit = defineEmits<{
  (e: 'update:assets', v: UploadedAsset[]): void
  (e: 'error', msg: string): void
}>()

const { request } = useApi()
const assetUrl = useAssetUrl()
const input = ref<HTMLInputElement | null>(null)
const busy = ref(false)
const localError = ref('')

function openPicker() {
  if (props.disabled || busy.value) return
  if (props.assets.length >= props.max) {
    localError.value = '最多上传 ' + props.max + ' 个素材'
    return
  }
  localError.value = ''
  input.value?.click()
}

async function onPick(e: Event) {
  const el = e.target as HTMLInputElement
  const files = Array.from(el.files || [])
  el.value = ''
  if (!files.length) return
  const room = props.max - props.assets.length
  if (files.length > room) {
    localError.value = '最多 ' + props.max + ' 个，已忽略多余的 ' + (files.length - room) + ' 个'
  } else {
    localError.value = ''
  }
  busy.value = true
  const next = props.assets.slice()
  for (const f of files.slice(0, room)) {
    try {
      const fd = new FormData()
      fd.append('file', f, f.name)
      const data = await request<any>(props.endpoint, { method: 'POST', body: fd })
      // 后端已回传宽高与格式；只有后端给 null / 空时才退回浏览器侧解析
      let width: number | null = data && data.width != null ? Number(data.width) : null
      let height: number | null = data && data.height != null ? Number(data.height) : null
      let format: string = data && data.format ? String(data.format) : ''
      if (width === null || height === null) {
        const dim = await readImageMeta(f)
        if (width === null) width = dim.width
        if (height === null) height = dim.height
      }
      if (!format) format = fileExt(f.name)
      next.push({
        asset_id: data.asset_id,
        url: data.url,
        size_bytes: data.size_bytes,
        file_name: f.name,
        format,
        width,
        height
      })
      emit('update:assets', next.slice())
    } catch (err) {
      const msg = errText(err)
      localError.value = msg
      emit('error', msg)
    }
  }
  busy.value = false
}

function removeAt(i: number) {
  const next = props.assets.slice()
  next.splice(i, 1)
  emit('update:assets', next)
}

function badge(i: number) {
  if (i === 0 && props.firstItemLabel) return props.firstItemLabel
  return ''
}
</script>

<template>
  <div class="uploader">
    <div class="up-head">
      <button class="btn btn-sm" :disabled="disabled || busy" @click="openPicker">
        {{ busy ? '上传中…' : label }}
      </button>
      <span class="mute-2 small">{{ assets.length }} / {{ max }}</span>
    </div>

    <input ref="input" type="file" :accept="accept" multiple style="display: none" @change="onPick">

    <div v-if="localError" class="alert alert-error up-error">{{ localError }}</div>
    <div v-if="hint" class="mute-2 small" style="margin-top: 6px">{{ hint }}</div>

    <div v-if="assets.length" class="up-list">
      <div
        v-for="(a, i) in assets"
        :key="a.asset_id + ':' + i"
        class="up-item"
        :class="{ bad: compliance && compliance[a.asset_id] && !compliance[a.asset_id].passed }"
      >
        <img class="up-thumb" :src="assetUrl(a.url)" :alt="a.file_name">
        <div class="up-meta">
          <div class="small up-name" :title="a.file_name">
            <span v-if="badge(i)" class="pill pill-brand up-badge">{{ badge(i) }}</span>
            {{ a.file_name }}
          </div>
          <div class="mute-2 small mono">
            {{ a.width ? a.width + '×' + a.height : '尺寸未知' }} ·
            {{ a.size_bytes ? Math.round(a.size_bytes / 1024) + ' KB' : '大小未知' }}
          </div>
          <div
            v-if="compliance && compliance[a.asset_id]"
            class="small"
            :class="compliance[a.asset_id].passed ? 'up-ok' : 'up-bad'"
          >
            {{ compliance[a.asset_id].passed ? '合规校验通过' : '不合规：' + compliance[a.asset_id].reasons.join('；') }}
          </div>
        </div>
        <button class="btn btn-sm btn-ghost" :disabled="disabled" @click="removeAt(i)">移除</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.up-head { display: flex; align-items: center; gap: 10px; }
.up-error { margin-top: 8px; }
.up-list { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.up-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
}
.up-item.bad { border-color: rgba(248, 113, 113, .55); background: rgba(248, 113, 113, .08); }
.up-thumb {
  width: 44px;
  height: 44px;
  object-fit: cover;
  border-radius: 8px;
  border: 1px solid var(--border);
  flex: 0 0 auto;
}
.up-meta { flex: 1; min-width: 0; }
.up-name { word-break: break-all; }
.up-badge { margin-right: 4px; padding: 1px 8px; font-size: 11px; }
.up-ok { color: var(--ok); }
.up-bad { color: var(--danger); }
</style>
