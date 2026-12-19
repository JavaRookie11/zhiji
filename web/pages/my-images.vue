<script setup lang="ts">
import { errText, isApiError } from '~/composables/useApi'
import { useStudioModels } from '~/composables/useStudioModels'
import { useMediaRecords, type MediaRecord } from '~/composables/useMediaRecords'
import { readImageMetaFromUrl, remoteSize, type UploadedAsset } from '~/utils/media'

definePageMeta({ middleware: 'auth' })

const { request } = useApi()
const assetUrl = useAssetUrl()

const { models, modelKey, current: currentModel, load: loadModels, options } = useStudioModels('image')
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
} = useMediaRecords('image')

const size = ref('')
const quality = ref('')
const maxImages = ref(1)
const prompt = ref('')
const refs = ref<UploadedAsset[]>([])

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

const sizeOptions = computed(() => options('size', currentModel.value?.capabilities?.size_options))
const qualityOptions = computed(() => options('quality', currentModel.value?.capabilities?.quality_options))
const maxImagesLimit = computed(() => Math.max(1, Number(currentModel.value?.capabilities?.max_images) || 1))
const maxRefLimit = computed(() => Math.max(0, Number(currentModel.value?.capabilities?.max_reference_images ?? 4)))
const promptMax = computed(() => Number(currentModel.value?.capabilities?.prompt_max) || 32000)
const refCount = computed(() => refs.value.length)

watch(modelKey, () => {
  size.value = sizeOptions.value[0] || ''
  quality.value = qualityOptions.value[0] || ''
  maxImages.value = 1
  if (refs.value.length > maxRefLimit.value) {
    refs.value = refs.value.slice(0, maxRefLimit.value)
  }
})

watch([size, quality, maxImages, refCount], () => scheduleEstimate())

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
  q.set('max_images', String(maxImages.value))
  q.set('reference_image_count', String(refCount.value))
  if (size.value) q.set('size', size.value)
  if (quality.value) q.set('quality', quality.value)
  estimating.value = true
  estimateError.value = ''
  try {
    estimate.value = await request<any>('/credits/image-points?' + q.toString())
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
  const body: Record<string, any> = {
    model_key: modelKey.value,
    prompt: prompt.value.trim(),
    max_images: maxImages.value,
    reference_image_count: refCount.value,
    // 真实参考素材：后端按实际素材数校验归属与类型
    reference_asset_ids: refs.value.map((r) => r.asset_id)
  }
  if (size.value) body.size = size.value
  if (quality.value) body.quality = quality.value

  submitting.value = true
  try {
    const key = 'my-images-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10)
    const data = await request<any>('/image-studio/generate', {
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
  if (p.size && sizeOptions.value.indexOf(String(p.size)) >= 0) size.value = String(p.size)
  if (p.quality && qualityOptions.value.indexOf(String(p.quality)) >= 0) quality.value = String(p.quality)
  if (p.max_images) maxImages.value = Math.min(Number(p.max_images), maxImagesLimit.value)

  const a = (record.assets || [])[0]
  if (a) {
    const url = assetUrl(a.url)
    const dim = await readImageMetaFromUrl(url)
    const bytes = await remoteSize(url)
    refs.value = [
      {
        asset_id: a.id,
        url: a.url,
        size_bytes: bytes || 0,
        file_name: '来自记录 ' + a.url.split('/').pop(),
        format: 'png',
        width: dim.width,
        height: dim.height,
        from_record: true
      }
    ]
  }
  toast('已回填提示词与参数，并把这张图作为参考图，可直接再次生成')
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
    size.value = sizeOptions.value[0] || ''
    quality.value = qualityOptions.value[0] || ''
    maxImages.value = 1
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
        <h1 class="page-title">我的图片</h1>
        <div class="muted small">左侧出图，右侧留存历史素材，可下载、删除或再次生成</div>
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
              {{ currentModel.description }} · 单张起步 {{ currentModel.pricing?.unit_points }} 积分
            </div>
          </div>

          <div class="row">
            <div class="field">
              <label class="label">尺寸</label>
              <select v-model="size" class="select">
                <option v-for="s in sizeOptions" :key="s" :value="s">{{ s }}</option>
              </select>
            </div>
            <div class="field">
              <label class="label">画质</label>
              <select v-model="quality" class="select">
                <option v-for="q in qualityOptions" :key="q" :value="q">{{ q }}</option>
              </select>
            </div>
            <div class="field">
              <label class="label">张数</label>
              <input v-model.number="maxImages" class="input" type="number" min="1" :max="maxImagesLimit">
            </div>
          </div>

          <div class="field">
            <label class="label">参考图（最多 {{ maxRefLimit }} 张）</label>
            <MediaUploader
              v-model:assets="refs"
              endpoint="/image-studio/upload/image"
              :max="maxRefLimit"
              label="上传参考图"
              hint="png / jpg / jpeg / webp / bmp，单张 ≤ 30MB；上传后计入参考图数量"
            />
          </div>

          <div class="field">
            <label class="label">提示词</label>
            <textarea
              ref="promptRef"
              v-model="prompt"
              class="textarea"
              :maxlength="promptMax"
              placeholder="描述你想要的画面，例如：黄昏海边，少女回头，发丝被海风吹起，电影感光影"
            />
            <div class="mute-2 small prompt-count" style="margin-top: 4px">{{ prompt.length }} / {{ promptMax }}</div>
          </div>

          <div class="estimate">
            <span class="muted small">预估消耗</span>
            <b class="estimate-num">{{ estimating ? '…' : estimate ? estimate.points : '—' }}</b>
            <span class="muted small">积分</span>
            <span v-if="estimateError" class="small" style="color: var(--danger)">（{{ estimateError }}）</span>
          </div>

          <button class="btn btn-primary btn-block" :disabled="submitting || running || !modelKey" @click="submit">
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
            desc="在左侧写一句提示词、选好模型，出图后记录会留在这里。"
          >
            <button class="btn btn-sm btn-primary" type="button" @click="focusPrompt">去写提示词</button>
          </EmptyState>
          <MediaRecordGrid
            v-else
            :records="recordItems"
            kind="image"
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
