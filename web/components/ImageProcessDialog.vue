<script setup lang="ts">
// 画布图像处理弹窗：裁剪 / 宫格 / 标注 / 放大 / 扩图 / 抠图 / 擦除 / 重绘 / 全景。
import { errText } from '~/composables/useApi'
import { useCanvasApi, type AssetItem } from '~/composables/useCanvas'

const props = defineProps<{
  open: boolean
  assetId: number | null
  assetUrl: string
  assetName?: string
}>()
const emit = defineEmits(['close', 'apply'])

const api = useCanvasApi()

const OPERATIONS = [
  { value: 'crop', label: '裁剪' },
  { value: 'grid', label: '宫格切分' },
  { value: 'annotate', label: '标注' },
  { value: 'upscale', label: '高清放大' },
  { value: 'outpaint', label: '扩图' },
  { value: 'matting', label: '抠图' },
  { value: 'erase', label: '擦除' },
  { value: 'redraw', label: '重绘' },
  { value: 'panorama', label: '720 全景' }
]

const operation = ref('crop')
const aspect = ref('1:1')
const rows = ref(2)
const cols = ref(2)
const text = ref('')
const scale = ref(2)
const tolerance = ref(36)
const prompt = ref('')
const panoWidth = ref(2048)
const region = reactive({ x: 25, y: 25, w: 50, h: 50 })

const running = ref(false)
const errorMsg = ref('')
const results = ref<AssetItem[]>([])

function reset() {
  errorMsg.value = ''
  results.value = []
  running.value = false
}

watch(
  () => props.open,
  (open) => {
    if (open) reset()
  }
)

function params(): Record<string, any> {
  const base = {
    x: region.x / 100,
    y: region.y / 100,
    w: region.w / 100,
    h: region.h / 100
  }
  if (operation.value === 'crop') return { aspect: aspect.value }
  if (operation.value === 'grid') return { rows: rows.value, cols: cols.value }
  if (operation.value === 'annotate') return { text: text.value || '标注' }
  if (operation.value === 'upscale') return { scale: scale.value }
  if (operation.value === 'outpaint') return { aspect: aspect.value }
  if (operation.value === 'matting') return { tolerance: tolerance.value }
  if (operation.value === 'erase') return base
  if (operation.value === 'redraw') return { ...base, prompt: prompt.value || '重绘' }
  if (operation.value === 'panorama') return { width: panoWidth.value }
  return {}
}

async function run() {
  if (!props.assetId) {
    errorMsg.value = '当前节点还没有可处理的图片，请先生成或上传'
    return
  }
  running.value = true
  errorMsg.value = ''
  results.value = []
  try {
    const data = await api.processImage(props.assetId, operation.value, params())
    results.value = data.assets || []
    if (!results.value.length) errorMsg.value = '处理完成但没有产出'
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    running.value = false
  }
}

function apply(asset: AssetItem) {
  emit('apply', asset)
  emit('close')
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ip-mask" data-testid="image-process-modal" @click.self="emit('close')">
      <div class="ip-panel">
        <div class="ip-head">
          <h3>图像处理</h3>
          <button class="ip-close" data-testid="image-process-close" @click="emit('close')">×</button>
        </div>

        <div class="ip-body">
          <div class="ip-source">
            <img v-if="assetUrl" :src="assetUrl" alt="" >
            <div class="small muted">{{ assetName || '当前图片' }}</div>
          </div>

          <div class="ip-tabs">
            <button
              v-for="op in OPERATIONS"
              :key="op.value"
              class="ip-tab"
              :class="{ on: operation === op.value }"
              :data-testid="'image-op-' + op.value"
              @click="operation = op.value; results = []"
            >
              {{ op.label }}
            </button>
          </div>

          <div class="ip-fields">
            <label v-if="['crop', 'outpaint'].includes(operation)" class="ip-field">
              <span>比例</span>
              <select v-model="aspect" class="select">
                <option value="1:1">1:1</option>
                <option value="16:9">16:9</option>
                <option value="9:16">9:16</option>
                <option value="4:3">4:3</option>
                <option value="3:4">3:4</option>
              </select>
            </label>

            <template v-if="operation === 'grid'">
              <label class="ip-field">
                <span>行</span>
                <input v-model.number="rows" class="input" type="number" min="1" max="10" >
              </label>
              <label class="ip-field">
                <span>列</span>
                <input v-model.number="cols" class="input" type="number" min="1" max="10" >
              </label>
            </template>

            <label v-if="operation === 'annotate'" class="ip-field ip-field--wide">
              <span>标注文字</span>
              <input v-model="text" class="input" maxlength="200" placeholder="输入要烧录到图上的文字" >
            </label>

            <label v-if="operation === 'upscale'" class="ip-field">
              <span>倍数</span>
              <select v-model.number="scale" class="select">
                <option :value="2">2x</option>
                <option :value="4">4x</option>
              </select>
            </label>

            <label v-if="operation === 'matting'" class="ip-field">
              <span>容差</span>
              <input v-model.number="tolerance" class="input" type="number" min="1" max="120" >
            </label>

            <label v-if="operation === 'panorama'" class="ip-field">
              <span>宽度</span>
              <input v-model.number="panoWidth" class="input" type="number" min="1024" max="6144" step="256" >
            </label>

            <label v-if="operation === 'redraw'" class="ip-field ip-field--wide">
              <span>重绘提示词</span>
              <input v-model="prompt" class="input" maxlength="200" placeholder="例如：把背景改成雪夜" >
            </label>

            <template v-if="['erase', 'redraw'].includes(operation)">
              <div class="ip-field ip-field--wide">
                <span>处理区域（百分比）</span>
                <div class="region-row">
                  <input v-model.number="region.x" class="input" type="number" min="0" max="99" title="x" >
                  <input v-model.number="region.y" class="input" type="number" min="0" max="99" title="y" >
                  <input v-model.number="region.w" class="input" type="number" min="1" max="100" title="w" >
                  <input v-model.number="region.h" class="input" type="number" min="1" max="100" title="h" >
                </div>
              </div>
            </template>
          </div>

          <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>

          <button class="btn btn-primary btn-block" data-testid="image-process-run" :disabled="running" @click="run">
            {{ running ? '处理中…' : '开始处理' }}
          </button>

          <div v-if="results.length" class="ip-results">
            <div v-for="a in results" :key="a.id" class="ip-result" data-testid="image-result-item">
              <img :src="a.url" alt="" >
              <div class="small muted">{{ a.width }}×{{ a.height }}</div>
              <button class="btn btn-sm" :data-testid="'image-result-apply-' + a.id" @click="apply(a)">使用这张</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.ip-mask {
  position: fixed;
  inset: 0;
  z-index: 9500;
  background: rgba(0, 0, 0, .65);
  backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  font-family: 'Noto Sans SC', ui-sans-serif, system-ui, sans-serif;
}
.ip-panel {
  width: min(560px, calc(100vw - 32px));
  max-height: min(90vh, 760px);
  overflow: auto;
  background: #141414;
  border: 1px solid rgba(255, 255, 255, .08);
  border-radius: 14px;
  color: #fff;
}
.ip-head { display: flex; align-items: center; justify-content: space-between; padding: 16px 18px; border-bottom: 1px solid rgba(255,255,255,.08); }
.ip-head h3 { margin: 0; font-size: 15px; }
.ip-close { background: transparent; border: 0; color: rgba(255,255,255,.55); font-size: 20px; cursor: pointer; }
.ip-body { padding: 16px 18px 18px; }
.ip-source { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
.ip-source img { width: 96px; height: 68px; object-fit: cover; border-radius: 8px; }
.ip-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
.ip-tab {
  padding: 5px 10px; font-size: 12px; border-radius: 7px; cursor: pointer;
  background: #1b1b1b; border: 1px solid rgba(255,255,255,.08); color: rgba(255,255,255,.72);
  font-family: inherit;
}
.ip-tab.on { border-color: #7c3aed; color: #fff; background: rgba(124, 58, 237, .18); }
.ip-fields { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }
.ip-field { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: rgba(255,255,255,.55); flex: 1 1 120px; }
.ip-field--wide { flex-basis: 100%; }
.ip-fields .select, .ip-fields .input { background: #111; border: 1px solid rgba(255,255,255,.08); color: #fff; }
.region-row { display: flex; gap: 6px; }
.region-row .input { width: 25%; }
.ip-results { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; margin-top: 16px; }
.ip-result { display: flex; flex-direction: column; gap: 6px; background: #1b1b1b; border: 1px solid rgba(255,255,255,.08); border-radius: 10px; padding: 8px; }
.ip-result img { width: 100%; height: 90px; object-fit: cover; border-radius: 6px; }
.alert { margin-bottom: 12px; }
</style>
