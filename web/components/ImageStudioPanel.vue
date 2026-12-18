<script setup lang="ts">
import { errText, isApiError } from '~/composables/useApi'

interface ModelItem {
  id: number
  model_key: string
  display_name: string
  description: string
  capabilities: {
    size_options?: string[]
    quality_options?: string[]
    max_images?: number
    prompt_max?: number
  }
  pricing?: {
    billing_mode: string
    unit_points: number
    formula?: { factors?: Record<string, Record<string, number>> }
  }
}

interface AssetItem {
  id: number
  url: string
  thumbnail_url: string | null
  asset_type: string
}

interface TaskItem {
  task_no: string
  status: string
  estimated_points: number
  actual_points: number | null
  result: { assets?: AssetItem[] } | null
  error: { code: number | null; message: string | null } | null
}

const emit = defineEmits<{ (e: 'done'): void }>()

const { request } = useApi()
const assetUrl = useAssetUrl()

const models = ref<ModelItem[]>([])
const modelKey = ref('')
const size = ref('')
const quality = ref('')
const maxImages = ref(1)
const prompt = ref('')

const estimate = ref<any>(null)
const estimating = ref(false)
const estimateError = ref('')

const task = ref<TaskItem | null>(null)
const submitting = ref(false)
const running = ref(false)
const errorMsg = ref('')
const okMsg = ref('')

let pollTimer: any = null
let estimateTimer: any = null

const currentModel = computed(
  () => models.value.filter((m) => m.model_key === modelKey.value)[0] || null
)

function factorKeys(dim: string): string[] | null {
  const m = currentModel.value
  const f = m && m.pricing && m.pricing.formula && m.pricing.formula.factors
  const table = f ? f[dim] : null
  if (!table || typeof table !== 'object') return null
  return Object.keys(table)
}

// 能力集里声明的可选值可能没有对应计价系数（后端数据不一致），
// 这里取交集，避免请求被 44002 拒绝。
function pickOptions(dim: string, caps: string[] | undefined): string[] {
  const list = (caps || []).slice()
  const keys = factorKeys(dim)
  if (!keys) return list
  const inter = list.filter((v) => keys.indexOf(v) >= 0)
  return inter.length ? inter : keys
}

const sizeOptions = computed(() =>
  pickOptions('size', currentModel.value ? currentModel.value.capabilities.size_options : [])
)
const qualityOptions = computed(() =>
  pickOptions('quality', currentModel.value ? currentModel.value.capabilities.quality_options : [])
)
const maxImagesLimit = computed(() => {
  const m = currentModel.value
  const v = m && m.capabilities ? m.capabilities.max_images : 1
  return Math.max(1, v || 1)
})

watch(modelKey, () => {
  size.value = sizeOptions.value[0] || ''
  quality.value = qualityOptions.value[0] || ''
  maxImages.value = 1
})

watch([size, quality, maxImages], () => scheduleEstimate())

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
  if (size.value) q.set('size', size.value)
  if (quality.value) q.set('quality', quality.value)
  q.set('max_images', String(maxImages.value))
  q.set('reference_image_count', '0')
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
    const t = await request<TaskItem>('/tasks/' + taskNo)
    task.value = t
    const terminal = ['succeeded', 'failed', 'canceled', 'timeout']
    if (terminal.indexOf(t.status) >= 0) {
      running.value = false
      if (t.status === 'succeeded') {
        okMsg.value = '生成成功，本次消耗 ' + (t.actual_points != null ? t.actual_points : '?') + ' 积分'
      } else {
        const reason = (t.error && t.error.message) || t.status
        errorMsg.value = '生成失败（' + t.status + '）：' + reason + '。预扣积分已退回，可用积分已恢复。'
      }
      emit('done')
      return
    }
  } catch (e) {
    errorMsg.value = errText(e)
  }
  pollTimer = setTimeout(() => pollTask(taskNo), 2000)
}

async function submit() {
  errorMsg.value = ''
  okMsg.value = ''
  task.value = null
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
    reference_image_count: 0
  }
  if (size.value) body.size = size.value
  if (quality.value) body.quality = quality.value

  submitting.value = true
  try {
    const key = 'm0-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10)
    const data = await request<any>('/image-studio/generate', {
      method: 'POST',
      headers: { 'Idempotency-Key': key },
      body
    })
    task.value = {
      task_no: data.task_no,
      status: data.status,
      estimated_points: data.estimated_points,
      actual_points: null,
      result: null,
      error: null
    }
    running.value = true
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

onMounted(async () => {
  try {
    models.value = await request<ModelItem[]>('/image-studio/models')
    if (models.value.length) {
      modelKey.value = models.value[0].model_key
      // 同步初始化选项后再预估，避免 watcher 尚未触发导致参数缺失
      size.value = sizeOptions.value[0] || ''
      quality.value = qualityOptions.value[0] || ''
      maxImages.value = 1
      await refreshEstimate()
    }
  } catch (e) {
    errorMsg.value = errText(e)
  }
})

onBeforeUnmount(() => {
  stopPolling()
  if (estimateTimer) clearTimeout(estimateTimer)
})
</script>

<template>
  <section class="card">
    <div class="card-head">
      <h2 class="card-title"><span class="dot" />生图</h2>
      <span class="card-sub">预扣积分 → 调用通道 → 结算</span>
    </div>

    <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
    <div v-if="okMsg" class="alert alert-ok">{{ okMsg }}</div>

    <div class="studio">
      <div class="studio-form">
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
            <label class="label">质量</label>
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
          <label class="label">提示词</label>
          <textarea
            v-model="prompt"
            class="textarea"
            :placeholder="'描述你想要的画面，例如：黄昏海边，少女回头，发丝被海风吹起，电影感光影'"
          />
          <div class="mute-2 small" style="margin-top: 4px">
            最长 {{ currentModel?.capabilities?.prompt_max || 32000 }} 字
          </div>
        </div>

        <div class="estimate">
          <span class="muted small">预估消耗</span>
          <b class="estimate-num">{{ estimating ? '…' : estimate ? estimate.points : '—' }}</b>
          <span class="muted small">积分</span>
          <span v-if="estimateError" class="small" style="color: var(--danger)">（{{ estimateError }}）</span>
        </div>

        <button class="btn btn-primary btn-block" :disabled="submitting || running" @click="submit">
          {{ submitting ? '提交中…' : running ? '生成中…' : '开始生成' }}
        </button>
      </div>

      <div class="studio-result">
        <div v-if="task" class="task-box">
          <div class="row" style="align-items: baseline">
            <span class="pill pill-brand">{{ task.status }}</span>
            <span class="mono small">{{ task.task_no }}</span>
            <span class="muted small" style="margin-left: auto">
              预扣 {{ task.estimated_points }}
              <template v-if="task.actual_points != null"> · 实扣 {{ task.actual_points }}</template>
            </span>
          </div>

          <div v-if="running" class="running">
            <div class="spinner" />
            <span class="muted small">通道生成中，正在轮询任务状态（每 2 秒一次）…</span>
          </div>

          <div v-if="task.result && task.result.assets && task.result.assets.length" class="assets">
            <a
              v-for="a in task.result.assets"
              :key="a.id"
              :href="assetUrl(a.url)"
              target="_blank"
              rel="noopener"
              class="asset"
            >
              <img :src="assetUrl(a.url)" :alt="a.asset_type">
              <span class="mute-2 small mono" style="word-break: break-all">{{ a.url }}</span>
            </a>
          </div>
        </div>
        <div v-else class="empty">提交任务后，生成结果会显示在这里</div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.studio { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 24px; }
@media (max-width: 900px) { .studio { grid-template-columns: 1fr; } }
.studio-form { min-width: 0; }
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
.studio-result { min-width: 0; }
.task-box {
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 14px;
}
.running { display: flex; align-items: center; gap: 10px; margin-top: 12px; }
.spinner {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid rgba(91, 108, 255, .3);
  border-top-color: var(--brand-1);
  animation: spin .8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.assets { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; margin-top: 14px; }
.asset {
  display: block;
  border: 1px solid var(--border);
  border-radius: 10px;
  overflow: hidden;
  background: var(--panel);
  text-decoration: none;
}
.asset img { display: block; width: 100%; aspect-ratio: 1 / 1; object-fit: cover; }
.asset .mono { display: block; padding: 6px 8px; }
</style>
