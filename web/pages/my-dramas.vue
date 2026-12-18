<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { useDramaApi, statusLabel, type DramaModel, type DramaProject } from '~/composables/useDrama'

definePageMeta({ middleware: 'auth' })

const api = useDramaApi()
const router = useRouter()

const projects = ref<DramaProject[]>([])
const loading = ref(false)
const errorMsg = ref('')
const okMsg = ref('')
const keyword = ref('')

const showCreate = ref(false)
const creating = ref(false)
const formError = ref('')
const models = ref<DramaModel[]>([])
const scriptSource = ref<'upload' | 'range'>('upload')
const scriptText = ref('')
const scriptFileName = ref('')
const rangeStart = ref('')
const rangeEnd = ref('')
const maxShot30 = ref(true)

const form = reactive({
  name: '',
  style: 'realistic',
  aspect_ratio: '9:16',
  duration_mode: 'auto',
  duration_value: null as number | null,
  default_video_model_id: null as number | null,
  default_resolution: '720P',
  world_name: '',
  world_desc: '',
  style_ref: ''
})

const STYLES = [
  { value: 'realistic', label: '仿真人' },
  { value: '3d', label: '3D 动漫' },
  { value: '2.5d', label: '2.5D 动漫' },
  { value: '2d', label: '2D 动漫' }
]
const ASPECTS = [
  { value: '9:16', label: '竖版 9:16' },
  { value: '16:9', label: '横版 16:9' }
]
const DURATION_MODES = [
  { value: 'per_1000_words', label: '每千字' },
  { value: 'per_episode', label: '每集' },
  { value: 'auto', label: '自动' },
  { value: 'ai_decide', label: '由 AI 按内容决定' }
]

const currentModel = computed(() => models.value.find((m) => m.id === form.default_video_model_id) || null)
const resolutionOptions = computed(() => {
  const caps = currentModel.value?.capabilities || {}
  const list = caps.resolution_options || []
  return Array.isArray(list) && list.length ? list.map(String) : ['720P']
})

watch(
  () => form.default_video_model_id,
  () => {
    if (!resolutionOptions.value.includes(form.default_resolution)) {
      form.default_resolution = resolutionOptions.value[0] || '720P'
    }
  }
)

async function load() {
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await api.listProjects(keyword.value.trim() || undefined)
    projects.value = data.items || []
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

async function openCreate() {
  form.name = ''
  form.style = 'realistic'
  form.aspect_ratio = '9:16'
  form.duration_mode = 'auto'
  form.default_video_model_id = null
  form.default_resolution = '720P'
  form.world_name = ''
  form.world_desc = ''
  form.style_ref = ''
  scriptSource.value = 'upload'
  scriptText.value = ''
  scriptFileName.value = ''
  formError.value = ''
  maxShot30.value = true
  showCreate.value = true
  try {
    models.value = await api.videoModels()
    if (models.value.length && !form.default_video_model_id) {
      form.default_video_model_id = models.value[0].id
    }
  } catch {
    models.value = []
  }
}

function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (file.size > 10 * 1024 * 1024) {
    formError.value = '剧本文本文件不能超过 10MB'
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    scriptText.value = String(reader.result || '')
    scriptFileName.value = file.name
  }
  reader.readAsText(file, 'utf-8')
}

async function submitCreate() {
  if (creating.value) return
  formError.value = ''
  const name = form.name.trim()
  if (!name) {
    formError.value = '请填写项目名称'
    return
  }
  creating.value = true
  try {
    const project = await api.createProject({
      name,
      style: form.style,
      aspect_ratio: form.aspect_ratio,
      duration_mode: form.duration_mode,
      duration_value: form.duration_value,
      max_shot_seconds: maxShot30.value ? 30 : 10,
      default_video_model_id: form.default_video_model_id,
      default_resolution: form.default_resolution,
      script_source: scriptSource.value,
      episode_range:
        scriptSource.value === 'range' && (rangeStart.value || rangeEnd.value)
          ? `${rangeStart.value || '1'}-${rangeEnd.value || '?'}`
          : null,
      world_name: form.world_name.trim() || null,
      world_desc: form.world_desc.trim() || null,
      style_ref: form.style_ref.trim() || null
    })
    if (scriptText.value.trim()) {
      await api.importScript(project.id, scriptText.value, true)
    }
    showCreate.value = false
    await router.push('/drama/' + project.id)
  } catch (e) {
    formError.value = errText(e)
  } finally {
    creating.value = false
  }
}

function openProject(p: DramaProject) {
  router.push('/drama/' + p.id)
}

async function removeProject(p: DramaProject) {
  if (!confirm('确认删除「' + p.name + '」？')) return
  try {
    await api.deleteProject(p.id)
    projects.value = projects.value.filter((x) => x.id !== p.id)
    okMsg.value = '项目已删除'
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">一键成片</h1>
        <div class="muted small">从剧本到成片：剧本解析 → 资产设定 → 分镜设计 → 制作剪辑</div>
      </div>
      <div class="head-right">
        <input v-model="keyword" class="input search" type="search" placeholder="搜索项目" @input="load" >
        <button class="btn btn-primary" data-testid="drama-new" @click="openCreate">新建项目</button>
      </div>
    </header>

    <div class="msg-wrap">
      <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
      <div v-if="okMsg" class="alert alert-ok">{{ okMsg }}</div>
    </div>

    <div v-if="loading" class="card empty">加载中…</div>
    <section v-else-if="!projects.length" class="card empty-state">
      <div class="empty-title">开始你的第一部 AI 短剧</div>
      <div class="muted small">新建项目后粘贴剧本，一键解析分集与分镜，再逐镜生成成片</div>
      <button class="btn btn-primary" data-testid="drama-empty-new" @click="openCreate">新建项目</button>
    </section>

    <div v-else class="proj-grid">
      <article v-for="p in projects" :key="p.id" class="card proj-card" data-testid="drama-card" :data-project-id="p.id">
        <div class="cover">
          <img v-if="p.cover_url" :src="p.cover_url" alt="" >
          <div v-else class="cover-fallback">{{ p.name.slice(0, 4) }}</div>
          <span class="status-pill">{{ statusLabel(p.status) }}</span>
        </div>
        <div class="proj-body">
          <div class="proj-name">{{ p.name }}</div>
          <div class="muted small">
            {{ p.style_label }} · {{ p.aspect_ratio }} · {{ p.episode_count || 0 }} 集 / {{ p.shot_count || 0 }} 镜
          </div>
          <div class="muted small">成片 {{ p.done_shot_count || 0 }} 镜 · 导出 {{ p.export_count || 0 }} 次</div>
          <div class="proj-actions">
            <button class="btn btn-sm btn-primary" data-testid="drama-open" @click="openProject(p)">打开</button>
            <button class="btn btn-sm danger" data-testid="drama-delete" @click="removeProject(p)">删除</button>
          </div>
        </div>
      </article>
    </div>

    <div v-if="showCreate" class="mask" data-testid="drama-create-modal">
      <div class="panel">
        <h3 class="panel-title">新建一键成片项目</h3>

        <div class="field">
          <label class="label">项目名称（{{ form.name.length }}/40）</label>
          <input v-model="form.name" class="input" maxlength="40" data-testid="drama-name" placeholder="例如：雪夜追踪">
        </div>

        <div class="field">
          <label class="label">项目风格</label>
          <div class="chips">
            <button
              v-for="s in STYLES"
              :key="s.value"
              class="chip"
              :class="{ on: form.style === s.value }"
              @click="form.style = s.value"
            >
              {{ s.label }}
            </button>
          </div>
        </div>

        <div class="field">
          <label class="label">画面比例</label>
          <div class="chips">
            <button
              v-for="a in ASPECTS"
              :key="a.value"
              class="chip"
              :class="{ on: form.aspect_ratio === a.value }"
              @click="form.aspect_ratio = a.value"
            >
              {{ a.label }}
            </button>
          </div>
        </div>

        <div class="field">
          <label class="label">单集时长控制方式</label>
          <div class="chips">
            <button
              v-for="d in DURATION_MODES"
              :key="d.value"
              class="chip"
              :class="{ on: form.duration_mode === d.value }"
              @click="form.duration_mode = d.value"
            >
              {{ d.label }}
            </button>
          </div>
        </div>

        <div class="field">
          <label class="label">视频模型及分辨率</label>
          <label class="check-row">
            <input v-model="maxShot30" type="checkbox" >
            单镜时长上限 30 秒
          </label>
          <div class="row">
            <select v-model.number="form.default_video_model_id" class="select" data-testid="drama-model">
              <option :value="null">默认视频模型</option>
              <option v-for="m in models" :key="m.id" :value="m.id">{{ m.display_name }}</option>
            </select>
            <select v-model="form.default_resolution" class="select" data-testid="drama-resolution">
              <option v-for="r in resolutionOptions" :key="r" :value="r">{{ r }}</option>
            </select>
          </div>
        </div>

        <div class="field">
          <label class="label">脚本来源</label>
          <div class="chips">
            <button class="chip" :class="{ on: scriptSource === 'upload' }" @click="scriptSource = 'upload'">本地上传</button>
            <button class="chip" :class="{ on: scriptSource === 'range' }" @click="scriptSource = 'range'">指定集数范围</button>
          </div>
          <template v-if="scriptSource === 'upload'">
            <input class="input file-input" type="file" accept=".txt,.docx,text/plain" @change="onFile" >
            <textarea
              v-model="scriptText"
              class="textarea"
              rows="5"
              maxlength="200000"
              data-testid="drama-script"
              placeholder="上传 TXT 后会自动填到这里，也可以直接粘贴剧本"
            />
            <div class="muted small">{{ scriptFileName || '支持 TXT / DOCX（DOCX 需先转 TXT），也可以直接粘贴' }}</div>
          </template>
          <template v-else>
            <div class="row">
              <input v-model="rangeStart" class="input" type="number" min="1" placeholder="起始集" >
              <span class="muted">—</span>
              <input v-model="rangeEnd" class="input" type="number" min="1" placeholder="结束集" >
            </div>
          </template>
        </div>

        <div class="field">
          <label class="label">世界设定（可选）</label>
          <input v-model="form.world_name" class="input" maxlength="40" placeholder="世界名称">
          <textarea v-model="form.world_desc" class="textarea" rows="2" placeholder="世界描述" />
        </div>

        <div class="field">
          <label class="label">画风参考（可选）</label>
          <textarea v-model="form.style_ref" class="textarea" rows="2" maxlength="300" placeholder="一句话描述画风" />
        </div>

        <div v-if="formError" class="alert alert-error">{{ formError }}</div>

        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="showCreate = false">取消</button>
          <button class="btn btn-sm btn-primary" :disabled="creating" data-testid="drama-create-submit" @click="submitCreate">
            {{ creating ? '创建中…' : '确认创建并进入工作台' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.page-title { font-size: 18px; font-weight: 700; margin: 0; }
.head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.search { width: 200px; }
.msg-wrap:empty { display: none; }
.alert { margin-bottom: 14px; }
.empty-state { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 46px 20px; }
.empty-title { font-size: 16px; font-weight: 600; }
.proj-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.proj-card { padding: 0; overflow: hidden; display: flex; flex-direction: column; }
.cover { position: relative; height: 150px; background: var(--bg-soft); display: flex; align-items: center; justify-content: center; border-bottom: 1px solid var(--border); }
.cover img { width: 100%; height: 100%; object-fit: cover; }
.cover-fallback { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; font-size: 26px; font-weight: 700; color: #c7d2fe; background: linear-gradient(135deg, rgba(91,108,255,.18), rgba(139,92,246,.1)); }
.status-pill { position: absolute; top: 10px; left: 10px; font-size: 11px; padding: 2px 8px; border-radius: 999px; background: rgba(0,0,0,.55); border: 1px solid var(--border); }
.proj-body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
.proj-name { font-size: 15px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.proj-actions { display: flex; gap: 8px; margin-top: 8px; }
.danger { color: #fca5a5; border-color: rgba(248,113,113,.4); background: rgba(248,113,113,.08); }
.mask { position: fixed; inset: 0; z-index: 100; background: rgba(6,8,14,.72); display: flex; align-items: center; justify-content: center; padding: 20px; }
.panel { width: 560px; max-width: 100%; max-height: 90vh; overflow: auto; background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px; }
.panel-title { margin: 0 0 16px; font-size: 16px; }
.panel-foot { display: flex; justify-content: flex-end; gap: 10px; margin-top: 16px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { padding: 6px 12px; border-radius: 999px; border: 1px solid var(--border); background: var(--bg-soft); color: var(--text-dim); font-size: 12px; cursor: pointer; font-family: inherit; }
.chip.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.16); }
.check-row { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-dim); margin-bottom: 8px; }
.file-input { margin-bottom: 8px; }
.textarea { margin-top: 8px; }
</style>
