<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { fmtTime, STATUS_LABEL } from '~/utils/media'
import type { MediaAsset, MediaRecord } from '~/composables/useMediaRecords'

const props = defineProps<{ record: MediaRecord; kind: 'image' | 'video' }>()

const emit = defineEmits<{
  (e: 'delete', record: MediaRecord): void
  (e: 'regenerate', record: MediaRecord): void
  (e: 'error', msg: string): void
}>()

const { request } = useApi()
const assetUrl = useAssetUrl()
const active = ref(0)
const downloading = ref(false)

const assets = computed<MediaAsset[]>(() => props.record.assets || [])
const current = computed<MediaAsset | null>(() => assets.value[active.value] || assets.value[0] || null)
const isVideo = computed(() => {
  const t = current.value && current.value.asset_type
  return t ? t === 'video' : props.kind === 'video'
})

const statusText = computed(() => STATUS_LABEL[props.record.status] || props.record.status)
const points = computed(() =>
  props.record.actual_points != null ? props.record.actual_points : props.record.estimated_points
)

const metaText = computed(() => {
  const p = props.record.params || {}
  const out: string[] = []
  if (p.size) out.push(String(p.size))
  if (p.quality) out.push(String(p.quality))
  if (p.max_images) out.push(String(p.max_images) + ' 张')
  if (p.duration) out.push(String(p.duration) + 's')
  if (p.resolution) out.push(String(p.resolution))
  if (p.aspect_ratio) out.push(String(p.aspect_ratio))
  if (p.has_audio) out.push('音画同步')
  if (p.reference_image_count) out.push('参考图 ' + String(p.reference_image_count))
  return out
})

function view() {
  const c = current.value
  if (!c) return
  window.open(assetUrl(c.url), '_blank', 'noopener')
}

async function download() {
  const c = current.value
  if (!c || downloading.value) return
  downloading.value = true
  try {
    const prefix = props.kind === 'image' ? 'images' : 'videos'
    const d = await request<any>('/' + prefix + '/' + c.id + '/download')
    const url = assetUrl(d.url)
    // 后端返回的 filename 不带扩展名，按素材地址补一个
    let fileName = String(d.filename || '')
    const ext = (String(d.url || '').match(/\.([a-z0-9]+)(?:\?|$)/i) || [])[1]
    if (ext && !/\.[a-z0-9]+$/i.test(fileName)) fileName = fileName + '.' + ext
    if (!fileName) fileName = 'asset'
    try {
      const res = await fetch(url)
      if (res.ok) {
        const blob = await res.blob()
        const href = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = href
        a.download = fileName
        document.body.appendChild(a)
        a.click()
        a.remove()
        // 延迟回收 blob：过早 revoke 会让 Chrome 中断正在进行的下载
        setTimeout(() => URL.revokeObjectURL(href), 60000)
        return
      }
    } catch {
      // blob 兜底失败时退回直链
    }
    window.open(url, '_blank', 'noopener')
  } catch (e) {
    emit('error', errText(e))
  } finally {
    downloading.value = false
  }
}
</script>

<template>
  <article class="rec-card">
    <div class="rec-media">
      <video
        v-if="isVideo && current"
        class="rec-visual"
        :src="assetUrl(current.url)"
        :poster="current.thumbnail_url ? assetUrl(current.thumbnail_url) : ''"
        controls
        preload="metadata"
        playsinline
      />
      <img
        v-else-if="current"
        class="rec-visual"
        :src="assetUrl(current.thumbnail_url || current.url)"
        :alt="record.prompt || '生成结果'"
        loading="lazy"
      >
      <div v-else class="rec-visual rec-empty">无素材</div>
      <span class="rec-status" :class="'st-' + record.status">{{ statusText }}</span>
    </div>

    <div v-if="assets.length > 1" class="rec-thumbs">
      <button
        v-for="(a, i) in assets"
        :key="a.id"
        class="rec-thumb"
        :class="{ on: i === active }"
        @click="active = i"
      >
        <img :src="assetUrl(a.thumbnail_url || a.url)" :alt="'素材 ' + (i + 1)">
      </button>
    </div>

    <div class="rec-body">
      <div class="rec-prompt" :title="record.prompt || ''">{{ record.prompt || '（无提示词）' }}</div>

      <div class="rec-meta">
        <span class="pill">{{ record.model_name || record.model_key || '未知模型' }}</span>
        <span v-for="m in metaText" :key="m" class="mute-2 small">{{ m }}</span>
      </div>

      <div v-if="record.error" class="rec-err small">{{ record.error.message || record.error.code }}</div>

      <div class="rec-foot">
        <span class="rec-points">{{ points }} 积分</span>
        <span class="mute-2 small mono">{{ fmtTime(record.created_at) }}</span>
      </div>

      <div class="rec-actions">
        <button class="btn btn-sm btn-ghost" :disabled="!current" @click="view">
          {{ kind === 'image' ? '查看原图' : '查看视频' }}
        </button>
        <button class="btn btn-sm btn-ghost" :disabled="!current || downloading" @click="download">
          {{ downloading ? '下载中…' : '下载' }}
        </button>
        <button class="btn btn-sm btn-ghost" @click="emit('delete', record)">删除</button>
        <button class="btn btn-sm btn-ghost" @click="emit('regenerate', record)">
          {{ kind === 'image' ? '以此图再生成' : '以此再生成' }}
        </button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.rec-card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  break-inside: avoid;
  margin-bottom: 14px;
}
.rec-media { position: relative; background: var(--bg-soft); }
.rec-visual { display: block; width: 100%; max-height: 260px; object-fit: cover; background: var(--bg-soft); }
.rec-empty { padding: 28px 0; text-align: center; color: var(--text-mute); font-size: 13px; }
.rec-status {
  position: absolute;
  top: 8px;
  left: 8px;
  font-size: 11px;
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(11, 13, 20, .78);
  border: 1px solid var(--border);
  color: var(--text-dim);
}
.rec-status.st-succeeded { color: #6ee7b7; border-color: rgba(52, 211, 153, .45); }
.rec-status.st-failed, .rec-status.st-timeout { color: #fca5a5; border-color: rgba(248, 113, 113, .45); }
.rec-status.st-running, .rec-status.st-pending { color: #c7d2fe; border-color: rgba(91, 108, 255, .45); }
.rec-thumbs { display: flex; gap: 6px; padding: 8px 10px 0; flex-wrap: wrap; }
.rec-thumb {
  width: 40px;
  height: 40px;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  background: var(--bg-soft);
  cursor: pointer;
}
.rec-thumb.on { border-color: var(--brand-1); }
.rec-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.rec-body { padding: 10px 12px 12px; }
.rec-prompt {
  font-size: 13px;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
}
.rec-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
.rec-err { color: var(--danger); margin-top: 6px; word-break: break-word; }
.rec-foot {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--border-soft);
}
.rec-points {
  font-size: 13px;
  white-space: nowrap;
  background: var(--grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.rec-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
</style>
