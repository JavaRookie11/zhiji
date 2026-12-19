<script setup lang="ts">
import { errText, isApiError } from '~/composables/useApi'
import { useStudioModels } from '~/composables/useStudioModels'
import { useMediaRecords, type MediaRecord } from '~/composables/useMediaRecords'
import { fileExt, readImageMetaFromUrl, remoteSize, type UploadedAsset } from '~/utils/media'

definePageMeta({ middleware: 'auth' })

const { request } = useApi()
const assetUrl = useAssetUrl()

const { models, modelKey, current: currentModel, load: loadModels, options } = useStudioModels('video')
const {
  items: recordItems,
  keyword,
  nextCursor,
  loading: recLoading,
  loadingMore,
  errorMsg: recError,
  load: loadRecords,
  loadMore,
  remove: removeRecord
} = useMediaRecords('video')

const genMode = ref<'text' | 'first_frame'>('text')
const duration = ref(5)
const resolution = ref('')
const aspectRatio = ref('')
const hasAudio = ref(false)
const prompt = ref('')
const refs = ref<UploadedAsset[]>([])
/** asset_id -> 合规校验结果 */
const compliance = ref<Record<number, { passed: boolean; reasons: string[] }>>({})

const estimate = ref<any>(null)
const estimating = ref(false)
const estimateError = ref('')

const submitting = ref(false)
const running = ref(false)
const runningTaskNo = ref('')
const errorMsg = ref('')
const { toast } = useToast()
const promptRef = ref<HTMLTextAreaElement | null>(null)

/** 空态里的主按钮：把用户送回提示词输入框，而不是摆一个点不动的按钮。 */
function focusPrompt() {
  promptRef.value?.focus()
}
const available = ref<number | null>(null)

let pollTimer: any = null
let estimateTimer: any = null
let searchTimer: any = null

const durationOptions = computed<number[]>(() => {
  const d = currentModel.value?.capabilities?.durations
  return Array.isArray(d) ? (d as number[]) : []
})
const resolutionOptions = computed(() => options('resolution', currentModel.value?.capabilities?.resolutions))
const ratioOptions = computed(() => options('aspect_ratio', currentModel.value?.capabilities?.aspect_ratios))
const supportsAudio = computed(() => !!currentModel.value?.capabilities?.supports_audio)
const supportsFirstFrame = computed(() => !!currentModel.value?.capabilities?.supports_first_frame)
const maxRefLimit = computed(() => Math.max(0, Number(currentModel.value?.capabilities?.max_reference_images ?? 4)))
const promptMax = computed(() => Number(currentModel.value?.capabilities?.prompt_max) || 2000)
const refCount = computed(() => refs.value.length)

/** 没有校验结果的素材（正在校验） */
const uncheckedAssets = computed(() => refs.value.filter((a) => !compliance.value[a.asset_id]))
/** 校验不通过的素材：标红且禁止用于提交 */
const badAssets = computed(() =>
  refs.value.filter((a) => compliance.value[a.asset_id] && !compliance.value[a.asset_id].passed)
)
const blocked = computed(() => uncheckedAssets.value.length > 0 || badAssets.value.length > 0)

watch(modelKey, () => {
  duration.value = durationOptions.value[0] || 5
  resolution.value = resolutionOptions.value[0] || ''
  aspectRatio.value = ratioOptions.value[0] || ''
  hasAudio.value = false
  if (!supportsFirstFrame.value) genMode.value = 'text'
  if (refs.value.length > maxRefLimit.value) {
    refs.value = refs.value.slice(0, maxRefLimit.value)
  }
})

watch([duration, resolution, aspectRatio, hasAudio, refCount], () => scheduleEstimate())

// 新上传的素材走 Seedance 合规校验
watch(
  refs,
  async (list) => {
    const pending = list.filter((a) => a.asset_id != null && !compliance.value[a.asset_id])
    if (!pending.length) return
    const body = pending.map((a) => ({
      asset_id: a.asset_id,
      url: a.url,
      format: a.format,
      width: a.width,
      height: a.height,
      size_bytes: a.size_bytes
    }))
    try {
      const res = await request<any>('/video-studio/reference-assets/seedance-compliance', {
        method: 'POST',
        body
      })
      const rawItems = (res && res.items) || []
      const items: any[] = Array.isArray(rawItems) ? rawItems : []
      const next = { ...compliance.value }
      // 结果按 asset_id 对齐；响应缺 asset_id 时按请求顺序兜底
      const byAssetId = new Map<number, any>()
      items.forEach((r: any) => {
        if (r && r.asset_id != null) byAssetId.set(Number(r.asset_id), r)
      })
      pending.forEach((a, i) => {
        let r: any = byAssetId.get(Number(a.asset_id))
        if (!r) {
          const fallback = items[i]
          if (fallback && fallback.asset_id == null) r = fallback
        }
        if (r) next[a.asset_id] = { passed: !!r.passed, reasons: r.reasons || [] }
      })
      compliance.value = next
    } catch (e) {
      errorMsg.value = errText(e)
    }
  },
  { deep: true }
)

function scheduleEstimate() {
  if (estimateTimer) clearTimeout(estimateTimer)
  estimateTimer = setTimeout(refreshEstimate, 250)
}

async function refreshEstimate() {
  if (!modelKey.value) {
    estimate.value = null
    return
  }
  const q = new URLSearchParams()
  q.set('model_key', modelKey.value)
  q.set('duration', String(duration.value))
  q.set('reference_image_count', String(refCount.value))
  if (resolution.value) q.set('resolution', resolution.value)
  if (aspectRatio.value) q.set('aspect_ratio', aspectRatio.value)
  if (supportsAudio.value) q.set('has_audio', hasAudio.value ? 'true' : 'false')
  estimating.value = true
  estimateError.value = ''
  try {
    estimate.value = await request<any>('/credits/video-points?' + q.toString())
  } catch (e) {
    estimate.value = null
    estimateError.value = errText(e)
  } finally {
    estimating.value = false
  }
}

function stopPolling() {
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

async function pollTask(taskNo: string) {
  try {
    const t = await request<any>('/tasks/' + taskNo)
    const terminal = ['succeeded', 'failed', 'canceled', 'timeout']
    if (terminal.indexOf(t.status) >= 0) {
      running.value = false
      if (t.status === 'succeeded') {
        toast('生成成功，本次消耗 ' + (t.actual_points != null ? t.actual_points : '?') + ' 积分')
      } else {
        errorMsg.value = '生成失败（' + t.status + '）：' + ((t.error && t.error.message) || '未知原因')
      }
      await loadRecords()
      await loadBalance()
      return
    }
  } catch (e) {
    errorMsg.value = errText(e)
  }
  pollTimer = setTimeout(() => pollTask(taskNo), 2000)
}

async function submit() {
  errorMsg.value = ''
  if (!modelKey.value) {
    errorMsg.value = '请选择模型'
    return
  }
  if (!prompt.value.trim()) {
    errorMsg.value = '请输入提示词'
    return
  }
  if (genMode.value === 'first_frame' && !refCount.value) {
    errorMsg.value = '首帧图生视频需要先上传一张首帧图'
    return
  }
  if (genMode.value === 'first_frame' && refs.value[0].asset_id == null) {
    errorMsg.value = '首帧素材缺少 asset_id，请重新上传首帧图'
    return
  }
  if (badAssets.value.length) {
    errorMsg.value = '有 ' + badAssets.value.length + ' 个素材未通过合规校验，请先移除'
    return
  }

  const body: Record<string, any> = {
    model_key: modelKey.value,
    prompt: prompt.value.trim(),
    duration: Number(duration.value),
    has_audio: supportsAudio.value ? hasAudio.value : false,
    // 首帧也计入参考图数量
    reference_image_count: refCount.value
  }
  if (resolution.value) body.resolution = resolution.value
  if (aspectRatio.value) body.aspect_ratio = aspectRatio.value
  if (genMode.value === 'first_frame') {
    // 首帧单独传：首帧不能同时出现在 reference_asset_ids 里
    body.first_frame_asset_id = refs.value[0].asset_id
    body.reference_asset_ids = refs.value.slice(1).map((r) => r.asset_id)
  } else {
    body.reference_asset_ids = refs.value.map((r) => r.asset_id)
  }

  submitting.value = true
  try {
    const key = 'my-videos-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10)
    const data = await request<any>('/video-studio/generate', {
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body
    })
    running.value = true
    runningTaskNo.value = data.task_no
    toast('任务已提交（预扣 ' + data.estimated_points + ' 积分），进度会实时出现在右侧记录里')
    stopPolling()
    pollTask(data.task_no)
  } catch (e) {
    errorMsg.value = errText(e)
    if (isApiError(e) && e.code === 42001) {
      const d = e.data || {}
      errorMsg.value = '积分不足，请先充值（需要 ' + d.required + '，可用 ' + d.available + '）'
    }
  } finally {
    submitting.value = false
  }
}

async function cancelTask() {
  if (!runningTaskNo.value) return
  try {
    await request('/tasks/' + runningTaskNo.value + '/cancel', { method: 'POST' })
    stopPolling()
    running.value = false
    toast('任务已取消，冻结积分已退回')
    await loadRecords()
    await loadBalance()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function onDelete(record: MediaRecord) {
  errorMsg.value = ''
  try {
    await removeRecord(record.task_no)
    toast('记录已删除')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function onRegenerate(record: MediaRecord) {
  errorMsg.value = ''
  const p = record.params || {}
  if (record.model_key && models.value.some((m) => m.model_key === record.model_key)) {
    modelKey.value = record.model_key
  }
  prompt.value = record.prompt || ''
  await nextTick()
  if (p.duration) duration.value = Number(p.duration)
  if (p.resolution && resolutionOptions.value.indexOf(String(p.resolution)) >= 0) {
    resolution.value = String(p.resolution)
  }
  if (p.aspect_ratio && ratioOptions.value.indexOf(String(p.aspect_ratio)) >= 0) {
    aspectRatio.value = String(p.aspect_ratio)
  }
  if (supportsAudio.value) hasAudio.value = !!p.has_audio

  const a = (record.assets || [])[0]
  if (a && a.thumbnail_url) {
    const url = assetUrl(a.thumbnail_url)
    const dim = await readImageMetaFromUrl(url)
    const bytes = await remoteSize(url)
    refs.value = [
      {
        asset_id: a.id,
        url: a.thumbnail_url,
        size_bytes: bytes || 0,
        file_name: '来自记录的首帧',
        format: fileExt(a.thumbnail_url),
        width: dim.width,
        height: dim.height,
        from_record: true
      }
    ]
    genMode.value = 'first_frame'
  }
  toast('已回填提示词与参数，并把这张首帧作为参考图，可直接再次生成')
}

function onSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => loadRecords(), 400)
}

async function loadBalance() {
  try {
    const m = await request<any>('/me')
    available.value = m.credit_summary ? m.credit_summary.available_points : null
  } catch {
    available.value = null
  }
}

onMounted(async () => {
  await loadBalance()
  try {
    await loadModels()
    duration.value = durationOptions.value[0] || 5
    resolution.value = resolutionOptions.value[0] || ''
    aspectRatio.value = ratioOptions.value[0] || ''
    hasAudio.value = false
    await refreshEstimate()
  } catch (e) {
    errorMsg.value = errText(e)
  }
  await loadRecords()
})

onBeforeUnmount(() => {
  stopPolling()
  if (estimateTimer) clearTimeout(estimateTimer)
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">我的视频</h1>
        <div class="muted small">左侧出片，右侧留存历史素材，可播放、下载、删除或再次生成</div>
      </div>
      <div class="head-right">
        <div class="balance-box">
          <span class="muted small">可用积分</span>
          <b class="balance-num">{{ available == null ? '—' : available }}</b>
        </div>
        <button class="btn btn-sm btn-ghost" :disabled="recLoading" @click="loadRecords()">刷新</button>
      </div>
    </header>

    <MediaStudioLayout>
      <template #tool>
        <section class="card">
          <div class="card-head">
            <h2 class="card-title"><span class="dot" />生成工具</h2>
            <span class="card-sub">预扣积分 → 生成 → 结算</span>
          </div>

          <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>

          <div class="field">
            <label class="label">模型</label>
            <select v-model="modelKey" class="select">
              <option v-for="m in models" :key="m.model_key" :value="m.model_key">
                {{ m.display_name }} · {{ m.model_key }}
              </option>
            </select>
            <div v-if="currentModel" class="mute-2 small" style="margin-top: 4px">
              {{ currentModel.description }} · 每秒 {{ currentModel.pricing?.unit_points }} 积分
            </div>
          </div>

          <div class="field">
            <label class="label">生成方式</label>
            <div class="mode-row">
              <button class="mode on" :class="{ off: genMode !== 'text' }" @click="genMode = 'text'">文本生成视频</button>
              <button
                class="mode"
                :class="{ on: genMode === 'first_frame', off: genMode !== 'first_frame' }"
                :disabled="!supportsFirstFrame"
                @click="genMode = 'first_frame'"
              >
                首帧图生视频
              </button>
            </div>
            <div class="mute-2 small" style="margin-top: 4px">
              {{
                genMode === 'first_frame'
                  ? '需要一张通过合规校验的首帧图，它会计入参考图数量'
                  : '纯文本描述画面，参考图仅作为附加素材'
              }}
            </div>
          </div>

          <div class="row">
            <div class="field">
              <label class="label">时长</label>
              <select v-model.number="duration" class="select">
                <option v-for="d in durationOptions" :key="d" :value="d">{{ d }} 秒</option>
              </select>
            </div>
            <div class="field">
              <label class="label">分辨率</label>
              <select v-model="resolution" class="select">
                <option v-for="r in resolutionOptions" :key="r" :value="r">{{ r }}</option>
              </select>
            </div>
            <div class="field">
              <label class="label">画面比例</label>
              <select v-model="aspectRatio" class="select">
                <option v-for="r in ratioOptions" :key="r" :value="r">{{ r }}</option>
              </select>
            </div>
          </div>

          <div v-if="supportsAudio" class="field">
            <label class="label">音画同步</label>
            <label class="switch">
              <input v-model="hasAudio" type="checkbox">
              <span>{{ hasAudio ? '开启（画面与声音同步生成）' : '关闭（仅生成画面）' }}</span>
            </label>
          </div>

          <div class="field">
            <label class="label">{{ genMode === 'first_frame' ? '首帧图 / 参考图' : '参考图' }}（最多 {{ maxRefLimit }} 张）</label>
            <MediaUploader
              v-model:assets="refs"
              endpoint="/video-studio/upload/image"
              :max="maxRefLimit"
              :compliance="compliance"
              :first-item-label="genMode === 'first_frame' ? '首帧' : ''"
              label="上传图片"
              hint="png / jpg / jpeg / webp / bmp，单张 ≤ 30MB；上传后自动做 Seedance 合规校验"
            />
            <div v-if="badAssets.length" class="alert alert-error" style="margin-top: 8px">
              有 {{ badAssets.length }} 个素材未通过合规校验，已标红并禁止用于提交，请先移除
            </div>
          </div>

          <div class="field">
            <label class="label">提示词</label>
            <textarea
              ref="promptRef"
              v-model="prompt"
              class="textarea"
              :maxlength="promptMax"
              placeholder="描述镜头内容，例如：少女在雨夜街头回头，霓虹灯倒影在积水里，缓慢推镜"
            />
            <div class="mute-2 small prompt-count" style="margin-top: 4px">{{ prompt.length }} / {{ promptMax }}</div>
          </div>

          <div class="estimate">
            <span class="muted small">预估消耗</span>
            <b class="estimate-num">{{ estimating ? '…' : estimate ? estimate.points : '—' }}</b>
            <span class="muted small">积分</span>
            <span v-if="estimateError" class="small" style="color: var(--danger)">（{{ estimateError }}）</span>
          </div>

          <button
            class="btn btn-primary btn-block"
            :disabled="submitting || running || !modelKey || blocked"
            @click="submit"
          >
            {{ submitting ? '提交中…' : running ? '生成中…' : '开始生成' }}
          </button>
          <button v-if="running" class="btn btn-block" style="margin-top: 8px" @click="cancelTask">取消任务</button>
        </section>
      </template>

      <template #records>
        <section class="card">
          <div class="card-head">
            <h2 class="card-title"><span class="dot" />生成记录</h2>
            <input
              v-model="keyword"
              class="input search"
              placeholder="按提示词搜索"
              @input="onSearchInput"
              @keyup.enter="loadRecords()"
            >
          </div>

          <ErrorState v-if="recError && !recLoading" :message="recError" @retry="loadRecords()" />
          <SkeletonList v-if="recLoading" variant="cards" :count="4" />
          <EmptyState
            v-else-if="!recError && !recordItems.length"
            icon="▧"
            title="还没有生成记录"
            desc="在左侧写一句提示词、选好模型，出片后记录会留在这里。"
          >
            <button class="btn btn-sm btn-primary" type="button" @click="focusPrompt">去写提示词</button>
          </EmptyState>
          <MediaRecordGrid
            v-else
            :records="recordItems"
            kind="video"
            @delete="onDelete"
            @regenerate="onRegenerate"
            @error="(m) => (errorMsg = m)"
          />

          <div v-if="recordItems.length" class="more">
            <button v-if="nextCursor != null" class="btn btn-sm" :disabled="loadingMore" @click="loadMore()">
              {{ loadingMore ? '加载中…' : '加载更多' }}
            </button>
            <span v-else class="mute-2 small">没有更多了</span>
          </div>
        </section>
      </template>
    </MediaStudioLayout>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.page-title { font-size: 18px; font-weight: 700; margin: 0; }
.head-right { display: flex; align-items: center; gap: 12px; }
.balance-box {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 6px 14px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}
.balance-num {
  font-size: 18px;
  background: var(--grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.mode-row { display: flex; gap: 8px; }
.mode {
  flex: 1;
  border: 1px solid var(--border);
  background: var(--panel-2);
  color: var(--text-dim);
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
}
.mode.on { background: rgba(91, 108, 255, .16); border-color: var(--brand-1); color: #dbe2ff; }
.mode.off { color: var(--text-mute); }
.mode:disabled { opacity: .4; cursor: not-allowed; }
.switch { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-dim); cursor: pointer; }
.search { max-width: 240px; }
.estimate {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 10px 14px;
  margin: 4px 0 14px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
}
.estimate-num {
  font-size: 22px;
  background: var(--grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.more { display: flex; justify-content: center; padding-top: 8px; }
</style>
