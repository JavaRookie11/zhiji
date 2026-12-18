<script setup lang="ts">
import { errText } from '~/composables/useApi'
import {
  useDramaApi,
  statusLabel,
  type DramaAsset,
  type DramaEpisode,
  type DramaExport,
  type DramaModel,
  type DramaOverview,
  type DramaProject,
  type DramaShot,
  type DramaStoryboardEpisode,
  type DramaTimelineItem
} from '~/composables/useDrama'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const api = useDramaApi()
const assetUrl = useAssetUrl()
const projectId = Number(route.params.id)

const TABS = [
  { key: 'workbench', label: '工作台' },
  { key: 'script', label: '剧本设定' },
  { key: 'assets', label: '资产设定' },
  { key: 'storyboard', label: '分镜设计' },
  { key: 'production', label: '制作剪辑' },
  { key: 'timeline', label: '时间线预览' }
]

const tab = ref(String(route.query.step || 'workbench'))
const project = ref<DramaProject | null>(null)
const overview = ref<DramaOverview | null>(null)
const episodes = ref<DramaEpisode[]>([])
const assets = ref<DramaAsset[]>([])
const boards = ref<DramaStoryboardEpisode[]>([])
const timeline = ref<{ items: DramaTimelineItem[]; duration_ms: number; status?: string } | null>(null)
const exportsList = ref<DramaExport[]>([])
const models = ref<DramaModel[]>([])
const errorMsg = ref('')
const okMsg = ref('')
const loading = ref(false)
const busy = ref('')

const selectedEpisode = ref<number | null>(null)
const episodeDraft = ref('')
const episodeTitle = ref('')
const scriptImportText = ref('')

const assetType = ref<'character' | 'prop' | 'scene'>('character')
const showAssetForm = ref(false)
const assetForm = reactive({ name: '', description: '', prompt: '', episode_ids: [] as number[], imageAssetId: null as number | null, imageUrl: '' })
const assetUploading = ref(false)

const previewIndex = ref(0)
const taskPollers = new Map<string, any>()

const currentEpisode = computed(() => episodes.value.find((e) => e.id === selectedEpisode.value) || null)
const currentBoard = computed(() => boards.value.find((e) => e.id === selectedEpisode.value) || null)
const previewItem = computed(() => timeline.value?.items?.[previewIndex.value] || null)
const assetList = computed(() => assets.value.filter((a) => a.asset_type === assetType.value))
const allShots = computed<DramaShot[]>(() =>
  (currentBoard.value?.scenes || []).flatMap((sc) => sc.shots)
)

function flash(msg: string) {
  okMsg.value = msg
  setTimeout(() => {
    if (okMsg.value === msg) okMsg.value = ''
  }, 2600)
}

function setTab(key: string) {
  tab.value = key
  router.replace({ query: { ...route.query, step: key } })
  if (key === 'script') loadScript()
  if (key === 'assets') loadAssets()
  if (key === 'storyboard' || key === 'production') loadStoryboard()
  if (key === 'timeline') loadTimeline()
}

async function loadProject() {
  project.value = await api.getProject(projectId)
  overview.value = await api.overview(projectId)
  episodes.value = overview.value.episodes
  if (!selectedEpisode.value && episodes.value.length) selectedEpisode.value = episodes.value[0].id
}

async function loadScript() {
  episodes.value = await api.episodes(projectId)
  if (!selectedEpisode.value && episodes.value.length) selectedEpisode.value = episodes.value[0].id
  syncEpisodeDraft()
}

function syncEpisodeDraft() {
  const ep = currentEpisode.value
  episodeDraft.value = ep?.script_text || ''
  episodeTitle.value = ep?.title || ''
}

async function loadAssets() {
  assets.value = await api.assets(projectId)
}

async function loadStoryboard() {
  const q = selectedEpisode.value
  const data = await api.storyboard(projectId, q)
  boards.value = data.episodes || []
  if (!selectedEpisode.value && boards.value.length) selectedEpisode.value = boards.value[0].id
  if (selectedEpisode.value && !boards.value.some((b) => b.id === selectedEpisode.value) && boards.value.length) {
    selectedEpisode.value = boards.value[0].id
  }
}

async function loadTimeline() {
  if (!selectedEpisode.value) return
  timeline.value = await api.getTimeline(projectId, selectedEpisode.value)
  exportsList.value = await api.exports(projectId)
  previewIndex.value = 0
}

async function refreshAll() {
  await Promise.all([loadProject(), loadAssets()])
  if (tab.value === 'script') await loadScript()
  if (tab.value === 'storyboard' || tab.value === 'production') await loadStoryboard()
  if (tab.value === 'timeline') await loadTimeline()
}

function selectEpisode(id: number) {
  selectedEpisode.value = id
  if (tab.value === 'script') syncEpisodeDraft()
  if (tab.value === 'storyboard' || tab.value === 'production') loadStoryboard()
  if (tab.value === 'timeline') loadTimeline()
}

/* ---------------- 剧本 ---------------- */

async function importAndParse() {
  if (!scriptImportText.value.trim()) {
    errorMsg.value = '请先粘贴或上传剧本'
    return
  }
  busy.value = 'script'
  errorMsg.value = ''
  try {
    const created = await api.importScript(projectId, scriptImportText.value, true)
    await api.parseScript(projectId)
    selectedEpisode.value = created[0]?.id || null
    scriptImportText.value = ''
    await refreshAll()
    flash('剧本已导入并解析完成')
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = ''
  }
}

async function parseCurrent() {
  busy.value = 'parse'
  errorMsg.value = ''
  try {
    const r = await api.parseScript(projectId, selectedEpisode.value)
    await refreshAll()
    flash(`解析完成：${r.episodes} 集 / ${r.scenes} 场 / ${r.shots} 镜`)
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = ''
  }
}

async function saveEpisode() {
  const ep = currentEpisode.value
  if (!ep) return
  try {
    await api.patchEpisode(projectId, ep.id, { title: episodeTitle.value, script_text: episodeDraft.value })
    await loadScript()
    flash('剧集已保存')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function approveEpisode(approved: boolean) {
  const ep = currentEpisode.value
  if (!ep) return
  try {
    await api.approveEpisode(projectId, ep.id, approved)
    await refreshAll()
    flash(approved ? '剧集已审阅通过' : '已撤销审阅')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

/* ---------------- 资产 ---------------- */

function openAssetForm() {
  assetForm.name = ''
  assetForm.description = ''
  assetForm.prompt = ''
  assetForm.episode_ids = episodes.value.map((e) => e.id)
  assetForm.imageAssetId = null
  assetForm.imageUrl = ''
  showAssetForm.value = true
}

async function uploadAssetImage(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  assetUploading.value = true
  try {
    const data = await api.uploadImage(file)
    assetForm.imageAssetId = data.asset_id
    assetForm.imageUrl = data.url
  } catch (err) {
    errorMsg.value = errText(err)
  } finally {
    assetUploading.value = false
    input.value = ''
  }
}

async function createAsset() {
  if (!assetForm.name.trim()) {
    errorMsg.value = '请填写资产名称'
    return
  }
  try {
    await api.createAsset(projectId, {
      asset_type: assetType.value,
      name: assetForm.name.trim(),
      description: assetForm.description,
      prompt: assetForm.prompt,
      main_image_asset_id: assetForm.imageAssetId,
      episode_ids: assetForm.episode_ids
    })
    showAssetForm.value = false
    await Promise.all([loadAssets(), loadProject()])
    flash('资产已创建')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function setAssetImage(asset: DramaAsset, e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    const data = await api.uploadImage(file)
    await api.patchAsset(projectId, asset.id, { main_image_asset_id: data.asset_id })
    await loadAssets()
    flash('形象图已更新')
  } catch (err) {
    errorMsg.value = errText(err)
  } finally {
    input.value = ''
  }
}

async function removeAsset(asset: DramaAsset) {
  if (!confirm('删除资产「' + asset.name + '」？')) return
  try {
    await api.deleteAsset(projectId, asset.id)
    await Promise.all([loadAssets(), loadProject()])
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

/* ---------------- 分镜 ---------------- */

async function approveBoard() {
  if (!selectedEpisode.value) return
  try {
    const r = await api.approveStoryboard(projectId, selectedEpisode.value)
    await Promise.all([loadStoryboard(), loadProject()])
    flash(`分镜已确认（${r.shots} 镜）`)
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function saveShot(shot: DramaShot) {
  try {
    await api.patchShot(projectId, shot.id, { prompt: shot.prompt, duration_sec: shot.duration_sec })
    flash('镜头已保存')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function addBlankShot(sceneId: number) {
  try {
    await api.addShot(projectId, { scene_id: sceneId, script_text: '空白镜头' })
    await loadStoryboard()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function removeShot(shot: DramaShot) {
  if (!confirm('删除镜头 #' + shot.shot_no + '？')) return
  try {
    await api.deleteShot(projectId, shot.id)
    await loadStoryboard()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

/* ---------------- 制作 ---------------- */

function selectedVersion(shot: DramaShot) {
  return (shot.versions || []).find((v) => v.is_selected) || (shot.versions || [])[0] || null
}

function pollTask(taskNo: string, shotId: number) {
  if (taskPollers.has(taskNo)) return
  const timer = setInterval(async () => {
    try {
      const t = await api.task(taskNo)
      if (['succeeded', 'failed', 'canceled', 'timeout'].includes(t.status)) {
        clearInterval(timer)
        taskPollers.delete(taskNo)
        await Promise.all([loadStoryboard(), loadProject()])
        if (t.status === 'succeeded') flash('镜头生成完成')
        else errorMsg.value = t.error?.message || '镜头生成失败'
      }
    } catch {
      // 下一轮继续
    }
  }, 1500)
  taskPollers.set(taskNo, timer)
}

async function generateOne(shot: DramaShot) {
  busy.value = 'shot-' + shot.id
  errorMsg.value = ''
  try {
    const r = await api.generateShot(projectId, shot.id)
    flash(`已提交生成，预计 ${r.estimated_points} 积分`)
    pollTask(r.task_no, shot.id)
    await loadStoryboard()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = ''
  }
}

async function generateBatch() {
  busy.value = 'batch'
  errorMsg.value = ''
  try {
    const r = await api.generatePending(projectId, 5, selectedEpisode.value)
    for (const item of r.submitted) pollTask(item.task_no, item.shot_id)
    if (r.errors.length) errorMsg.value = r.errors[0].message
    flash(`已提交 ${r.submitted.length} 个镜头`)
    await loadStoryboard()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = ''
  }
}

async function chooseVersion(shot: DramaShot, versionId: number) {
  try {
    await api.selectVersion(projectId, shot.id, versionId)
    await loadStoryboard()
    flash('已选用该版本')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

/* ---------------- 时间线 ---------------- */

async function buildTimeline() {
  if (!selectedEpisode.value) return
  busy.value = 'timeline'
  try {
    timeline.value = await api.buildTimeline(projectId, selectedEpisode.value)
    previewIndex.value = 0
    flash('时间线已组装')
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = ''
  }
}

async function exportEpisode() {
  if (!selectedEpisode.value) return
  busy.value = 'export'
  try {
    const data = await api.exportEpisode(projectId, selectedEpisode.value)
    exportsList.value = await api.exports(projectId)
    flash('导出完成：' + (data.url || ''))
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = ''
  }
}

function nextPreview() {
  if (!timeline.value?.items?.length) return
  previewIndex.value = (previewIndex.value + 1) % timeline.value.items.length
}

onMounted(async () => {
  loading.value = true
  try {
    models.value = await api.videoModels().catch(() => [])
    await loadProject()
    await loadAssets()
    if (tab.value === 'storyboard' || tab.value === 'production') await loadStoryboard()
    if (tab.value === 'timeline') await loadTimeline()
    if (tab.value === 'script') await loadScript()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  for (const timer of taskPollers.values()) clearInterval(timer)
  taskPollers.clear()
})
</script>

<template>
  <div class="wb" data-testid="drama-workbench">
    <header class="wb-head">
      <NuxtLink to="/my-dramas" class="btn btn-sm btn-ghost">← 返回</NuxtLink>
      <div class="wb-title">
        <b>{{ project?.name || '一键成片' }}</b>
        <span class="muted small">{{ project?.style_label }} · {{ project?.aspect_ratio }}</span>
      </div>
      <span class="pill">{{ statusLabel(project?.status) }}</span>
      <div class="wb-actions">
        <button class="btn btn-sm" :disabled="busy === 'timeline'" @click="setTab('timeline')">时间线预览</button>
        <button class="btn btn-sm btn-ghost" @click="refreshAll">刷新</button>
      </div>
    </header>

    <div class="msg-wrap">
      <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
      <div v-if="okMsg" class="alert alert-ok">{{ okMsg }}</div>
    </div>

    <nav class="wb-tabs">
      <button
        v-for="t in TABS"
        :key="t.key"
        class="wb-tab"
        :class="{ on: tab === t.key }"
        :data-testid="'tab-' + t.key"
        @click="setTab(t.key)"
      >
        {{ t.label }}
      </button>
    </nav>

    <div v-if="loading" class="card empty">加载中…</div>

    <!-- 工作台 -->
    <section v-else-if="tab === 'workbench'" class="steps" data-testid="drama-steps">
      <article v-for="(s, idx) in overview?.steps || []" :key="s.key" class="card step-card">
        <div class="step-head">
          <span class="step-no">{{ idx + 1 }}</span>
          <h3>{{ s.name }}</h3>
          <span class="step-status" :class="'st-' + s.status">{{ statusLabel(s.status) }}</span>
        </div>
        <div class="step-stats">
          <template v-if="s.key === 'script'">
            <b>{{ s.stats.episodes }}</b> 集<template v-if="s.stats.approved"> · 已审阅</template>
          </template>
          <template v-else-if="s.key === 'assets'">
            <b>{{ s.stats.total }}</b> 个资产（角色 {{ s.stats.characters }} / 道具 {{ s.stats.props }} / 场景 {{ s.stats.scenes }}）
          </template>
          <template v-else-if="s.key === 'storyboard'">
            <b>{{ s.stats.shots }}</b> 镜 · 已确认 {{ s.stats.confirmed }}
          </template>
          <template v-else>
            成片 <b>{{ s.stats.done }}</b>/{{ s.stats.total }} · 导出 {{ s.stats.exports }} 次
          </template>
        </div>
        <p class="muted small">{{ s.hint }}</p>
        <button class="btn btn-sm btn-primary" @click="setTab(s.key === 'script' ? 'script' : s.key === 'assets' ? 'assets' : s.key === 'storyboard' ? 'storyboard' : 'production')">
          {{ s.key === 'script' ? '打开剧本设定' : s.key === 'assets' ? '查看资产' : s.key === 'storyboard' ? '进入分镜设计' : '进入制作剪辑' }}
        </button>
      </article>
    </section>

    <!-- 剧本设定 -->
    <section v-else-if="tab === 'script'" class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />剧本设定</h2>
        <button class="btn btn-sm btn-primary" data-testid="script-parse" :disabled="busy === 'script'" @click="importAndParse">
          {{ busy === 'script' ? '解析中…' : '导入并解析剧本' }}
        </button>
      </div>
      <details class="import-box">
        <summary class="muted small">粘贴 / 替换整部剧本（覆盖现有分集）</summary>
        <textarea v-model="scriptImportText" class="textarea" rows="6" placeholder="粘贴剧本，例如：第1集 ... 第2集 ..." data-testid="script-import-text" />
      </details>

      <div v-if="!episodes.length" class="empty">还没有分集，先粘贴剧本并解析</div>
      <div v-else class="script-layout">
        <aside class="ep-list">
          <button
            v-for="ep in episodes"
            :key="ep.id"
            class="ep-item"
            :class="{ on: selectedEpisode === ep.id }"
            @click="selectEpisode(ep.id)"
          >
            <b>{{ ep.title || '第 ' + ep.episode_no + ' 集' }}</b>
            <span class="muted small">{{ ep.word_count }} 字 · {{ ep.review_status === 'approved' ? '已审阅' : statusLabel(ep.parse_status) }}</span>
          </button>
        </aside>
        <div class="ep-editor">
          <div class="row">
            <input v-model="episodeTitle" class="input" placeholder="分集标题" >
            <button class="btn btn-sm" @click="saveEpisode">保存剧集</button>
            <button class="btn btn-sm btn-primary" data-testid="episode-approve" @click="approveEpisode(true)">通过并进入资产设定</button>
            <button class="btn btn-sm btn-ghost" @click="approveEpisode(false)">撤销审阅</button>
            <button class="btn btn-sm" data-testid="script-parse-current" @click="parseCurrent">重新解析本集</button>
          </div>
          <textarea v-model="episodeDraft" class="textarea script-body" data-testid="episode-text" />
        </div>
      </div>
    </section>

    <!-- 资产设定 -->
    <section v-else-if="tab === 'assets'" class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />资产设定</h2>
        <button class="btn btn-sm btn-primary" data-testid="asset-new" @click="openAssetForm">新增资产</button>
      </div>
      <div class="chips">
        <button class="chip" :class="{ on: assetType === 'character' }" @click="assetType = 'character'">角色</button>
        <button class="chip" :class="{ on: assetType === 'prop' }" @click="assetType = 'prop'">道具</button>
        <button class="chip" :class="{ on: assetType === 'scene' }" @click="assetType = 'scene'">场景</button>
      </div>
      <div v-if="!assetList.length" class="empty">还没有{{ assetType === 'character' ? '角色' : assetType === 'prop' ? '道具' : '场景' }}资产</div>
      <div class="asset-grid">
        <article v-for="a in assetList" :key="a.id" class="asset-card" data-testid="drama-asset">
          <img v-if="a.main_image_url" :src="assetUrl(a.main_image_url)" alt="" >
          <div v-else class="asset-fallback">{{ a.name.slice(0, 1) }}</div>
          <div class="asset-body">
            <b>{{ a.name }}</b>
            <div class="muted small">{{ a.description || '未填写描述' }}</div>
            <div class="asset-ops">
              <label class="btn btn-xs" :class="{ disabled: assetUploading }">
                上传形象
                <input type="file" accept="image/*" hidden @change="setAssetImage(a, $event)">
              </label>
              <button class="btn btn-xs danger" @click="removeAsset(a)">删除</button>
            </div>
          </div>
        </article>
      </div>

      <div v-if="showAssetForm" class="mask">
        <div class="panel">
          <h3 class="panel-title">新增{{ assetType === 'character' ? '角色' : assetType === 'prop' ? '道具' : '场景' }}</h3>
          <div class="field"><label class="label">名称</label><input v-model="assetForm.name" class="input" maxlength="64" data-testid="asset-name"></div>
          <div class="field"><label class="label">外观描述</label><textarea v-model="assetForm.description" class="textarea" rows="2" placeholder="黑发，白色外套" /></div>
          <div class="field"><label class="label">生成提示词</label><textarea v-model="assetForm.prompt" class="textarea" rows="2" placeholder="用于生成形象图的提示词" /></div>
          <div class="field">
            <label class="label">形象图（可选）</label>
            <input type="file" accept="image/*" class="file-input" @change="uploadAssetImage" >
            <img v-if="assetForm.imageUrl" :src="assetUrl(assetForm.imageUrl)" class="preview" alt="" >
          </div>
          <div class="panel-foot">
            <button class="btn btn-sm btn-ghost" @click="showAssetForm = false">取消</button>
            <button class="btn btn-sm btn-primary" data-testid="asset-create" @click="createAsset">创建</button>
          </div>
        </div>
      </div>
    </section>

    <!-- 分镜设计 -->
    <section v-else-if="tab === 'storyboard'" class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />分镜设计</h2>
        <div class="row">
          <select v-model.number="selectedEpisode" class="select ep-select" @change="loadStoryboard">
            <option v-for="ep in episodes" :key="ep.id" :value="ep.id">{{ ep.title || '第 ' + ep.episode_no + ' 集' }}</option>
          </select>
          <button class="btn btn-sm btn-primary" data-testid="storyboard-approve" @click="approveBoard">确认本集分镜</button>
          <button class="btn btn-sm" @click="parseCurrent">重新解析</button>
        </div>
      </div>
      <div v-if="!currentBoard" class="empty">还没有分镜，请先在剧本设定里解析</div>
      <div v-else class="scenes">
        <article v-for="scene in currentBoard.scenes" :key="scene.id" class="scene">
          <div class="scene-head">
            <b>{{ scene.name }}</b>
            <span class="muted small">{{ scene.shots.length }} 镜 · {{ statusLabel(scene.confirm_status) }}</span>
            <button class="btn btn-xs" @click="addBlankShot(scene.id)">插入空白镜头</button>
          </div>
          <div v-for="shot in scene.shots" :key="shot.id" class="shot" data-testid="storyboard-shot">
            <div class="shot-no">#{{ shot.shot_no }}</div>
            <textarea v-model="shot.prompt" class="textarea shot-prompt" rows="2" data-testid="shot-prompt" />
            <div class="shot-side">
              <input v-model.number="shot.duration_sec" class="input" type="number" min="1" :max="project?.max_shot_seconds || 30" >
              <button class="btn btn-xs" @click="saveShot(shot)">保存</button>
              <button class="btn btn-xs danger" @click="removeShot(shot)">删除</button>
            </div>
          </div>
        </article>
      </div>
    </section>

    <!-- 制作剪辑 -->
    <section v-else-if="tab === 'production'" class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />制作剪辑</h2>
        <div class="row">
          <select v-model.number="selectedEpisode" class="select ep-select" @change="loadStoryboard">
            <option v-for="ep in episodes" :key="ep.id" :value="ep.id">{{ ep.title || '第 ' + ep.episode_no + ' 集' }}</option>
          </select>
          <button class="btn btn-sm btn-primary" data-testid="shot-batch-generate" :disabled="busy === 'batch'" @click="generateBatch">
            {{ busy === 'batch' ? '提交中…' : '一键生成待生成镜头（最多 5 个）' }}
          </button>
          <button class="btn btn-sm" @click="setTab('timeline')">去时间线</button>
        </div>
      </div>
      <div v-if="!allShots.length" class="empty">还没有镜头，请先在分镜设计里解析</div>
      <div v-else class="prod-list">
        <article v-for="shot in allShots" :key="shot.id" class="prod-shot" data-testid="production-shot">
          <div class="prod-main">
            <div class="row">
              <b>#{{ shot.shot_no }}</b>
              <span class="pill">{{ statusLabel(shot.status) }}</span>
              <button class="btn btn-xs btn-primary" data-testid="shot-generate" :disabled="busy === 'shot-' + shot.id" @click="generateOne(shot)">
                {{ shot.status === 'done' ? '重新生成' : '生成' }}
              </button>
            </div>
            <div class="muted small">{{ shot.prompt }}</div>
          </div>
          <div class="prod-video">
            <video
              v-if="selectedVersion(shot)?.video_url"
              :src="assetUrl(selectedVersion(shot)?.video_url) || ''"
              controls
              class="prod-player"
              data-testid="shot-video"
            />
            <div v-else class="video-empty">待生成</div>
            <div v-if="(shot.versions || []).length > 1" class="versions">
              <button
                v-for="v in shot.versions"
                :key="v.id"
                class="btn btn-xs"
                :class="{ on: v.is_selected }"
                @click="chooseVersion(shot, v.id)"
              >
                v{{ v.id }}
              </button>
            </div>
          </div>
        </article>
      </div>
    </section>

    <!-- 时间线 -->
    <section v-else class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />时间线组装 / 预览</h2>
        <div class="row">
          <select v-model.number="selectedEpisode" class="select ep-select" @change="loadTimeline">
            <option v-for="ep in episodes" :key="ep.id" :value="ep.id">{{ ep.title || '第 ' + ep.episode_no + ' 集' }}</option>
          </select>
          <button class="btn btn-sm btn-primary" data-testid="timeline-build" :disabled="busy === 'timeline'" @click="buildTimeline">
            {{ busy === 'timeline' ? '组装中…' : '组装时间线' }}
          </button>
          <button class="btn btn-sm" data-testid="timeline-export" :disabled="busy === 'export' || !timeline?.items?.length" @click="exportEpisode">
            {{ busy === 'export' ? '导出中…' : '导出成片' }}
          </button>
        </div>
      </div>

      <div v-if="!timeline?.items?.length" class="empty">时间线为空，先到制作剪辑生成并选用镜头</div>
      <template v-else>
        <div class="preview">
          <video :src="assetUrl(previewItem?.url) || ''" controls autoplay class="preview-player" @ended="nextPreview" data-testid="timeline-video" />
          <div class="preview-meta">
            <b>镜头 #{{ previewItem?.shot_no }}</b>
            <span class="muted small">{{ previewIndex + 1 }} / {{ timeline.items.length }} · 总时长 {{ Math.round((timeline.duration_ms || 0) / 1000) }}s</span>
            <button class="btn btn-sm" @click="nextPreview">下一镜</button>
          </div>
        </div>
        <div class="timeline-items">
          <button
            v-for="(item, i) in timeline.items"
            :key="item.version_id"
            class="tl-item"
            :class="{ on: i === previewIndex }"
            @click="previewIndex = i"
          >
            <span class="tl-thumb">#{{ item.shot_no }}</span>
            <span class="tl-label">{{ Math.round((item.duration_ms || 0) / 1000) }}s</span>
          </button>
        </div>
      </template>

      <div class="exports">
        <h3 class="card-sub">导出记录</h3>
        <div v-if="!exportsList.length" class="muted small">还没有导出</div>
        <div v-for="e in exportsList" :key="e.id" class="export-row">
          <span class="mono small">{{ e.url }}</span>
          <span class="muted small">{{ Math.round((e.duration_ms || 0) / 1000) }}s · {{ Math.round((e.size_bytes || 0) / 1024) }}KB</span>
          <a v-if="e.url" :href="assetUrl(e.url)" class="btn btn-xs" data-testid="export-link" download>下载</a>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.wb { max-width: 1180px; margin: 0 auto; padding: 0 0 40px; }
.wb-head { display: flex; align-items: center; gap: 14px; padding: 14px 0; flex-wrap: wrap; }
.wb-title { display: flex; flex-direction: column; gap: 2px; }
.wb-title b { font-size: 17px; }
.wb-actions { margin-left: auto; display: flex; gap: 8px; }
.msg-wrap { display: flex; flex-direction: column; gap: 8px; }
.msg-wrap:empty { display: none; }
.wb-tabs { display: flex; gap: 6px; margin: 8px 0 16px; flex-wrap: wrap; }
.wb-tab { padding: 7px 14px; border-radius: 999px; border: 1px solid var(--border); background: var(--panel); color: var(--text-dim); cursor: pointer; font-family: inherit; font-size: 13px; }
.wb-tab.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.16); }

.steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; }
.step-card { display: flex; flex-direction: column; gap: 10px; }
.step-head { display: flex; align-items: center; gap: 8px; }
.step-no { width: 24px; height: 24px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: rgba(91,108,255,.16); border: 1px solid rgba(91,108,255,.4); font-size: 12px; }
.step-head h3 { margin: 0; font-size: 15px; }
.step-status { margin-left: auto; font-size: 11px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); color: var(--text-dim); }
.st-succeeded { color: #6ee7b7; border-color: rgba(52,211,153,.35); }
.st-running { color: #93c5fd; border-color: rgba(147,197,253,.35); }
.st-awaiting_review { color: #fbbf24; border-color: rgba(251,191,36,.35); }
.step-stats { font-size: 13px; color: var(--text-dim); }
.step-stats b { color: #fff; }

.chips { display: flex; gap: 8px; flex-wrap: wrap; margin: 10px 0; }
.chip { padding: 6px 12px; border-radius: 999px; border: 1px solid var(--border); background: var(--bg-soft); color: var(--text-dim); font-size: 12px; cursor: pointer; font-family: inherit; }
.chip.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.16); }
.import-box { margin: 10px 0 16px; }
.import-box summary { cursor: pointer; margin-bottom: 8px; }
.script-layout { display: flex; gap: 16px; align-items: flex-start; }
.ep-list { width: 220px; flex: 0 0 220px; display: flex; flex-direction: column; gap: 6px; }
.ep-item { text-align: left; padding: 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--bg-soft); color: var(--text); cursor: pointer; display: flex; flex-direction: column; gap: 3px; font-family: inherit; }
.ep-item.on { border-color: var(--brand-1); background: rgba(91,108,255,.12); }
.ep-editor { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 10px; }
.script-body { min-height: 320px; }
.row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.ep-select { width: 160px; }
.asset-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; margin-top: 12px; }
.asset-card { border: 1px solid var(--border); border-radius: 10px; background: var(--bg-soft); overflow: hidden; }
.asset-card img, .asset-fallback { width: 100%; height: 120px; object-fit: cover; display: flex; align-items: center; justify-content: center; font-size: 34px; font-weight: 700; color: #c7d2fe; background: linear-gradient(135deg, rgba(91,108,255,.18), rgba(139,92,246,.1)); }
.asset-body { padding: 10px; display: flex; flex-direction: column; gap: 5px; }
.asset-ops { display: flex; gap: 6px; margin-top: 4px; }
.asset-ops label.disabled { opacity: .5; pointer-events: none; }
.danger { color: #fca5a5; border-color: rgba(248,113,113,.4); }
.scene { border: 1px solid var(--border); border-radius: 10px; margin-bottom: 12px; overflow: hidden; }
.scene-head { display: flex; align-items: center; gap: 10px; padding: 10px 12px; background: var(--bg-soft); border-bottom: 1px solid var(--border); }
.shot { display: flex; gap: 10px; padding: 10px 12px; border-bottom: 1px solid var(--border-soft); align-items: flex-start; }
.shot-no { width: 42px; flex: 0 0 42px; font-size: 12px; color: var(--text-mute); padding-top: 8px; }
.shot-prompt { flex: 1; min-height: 52px; font-size: 12px; }
.shot-side { display: flex; flex-direction: column; gap: 6px; width: 92px; flex: 0 0 92px; }
.prod-list { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
.prod-shot { display: flex; gap: 14px; border: 1px solid var(--border); border-radius: 10px; padding: 12px; background: var(--bg-soft); }
.prod-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.prod-video { width: 260px; flex: 0 0 260px; }
.prod-player { width: 100%; height: 146px; background: #000; border-radius: 8px; }
.video-empty { height: 146px; display: flex; align-items: center; justify-content: center; border: 1px dashed var(--border); border-radius: 8px; color: var(--text-mute); font-size: 12px; }
.versions { display: flex; gap: 4px; margin-top: 6px; flex-wrap: wrap; }
.versions .on { border-color: var(--brand-1); color: #dbe2ff; }
.preview { display: flex; gap: 16px; margin: 12px 0; align-items: flex-start; flex-wrap: wrap; }
.preview-player { width: 360px; max-width: 100%; border-radius: 10px; background: #000; }
.preview-meta { display: flex; flex-direction: column; gap: 8px; }
.timeline-items { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 8px; }
.tl-item { position: relative; flex: 0 0 auto; width: 110px; height: 66px; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: linear-gradient(135deg, rgba(91,108,255,.16), rgba(139,92,246,.08)); cursor: pointer; padding: 0; display: flex; align-items: center; justify-content: center; }
.tl-item.on { border-color: var(--brand-1); }
.tl-thumb { font-size: 18px; font-weight: 700; color: #c7d2fe; }
.tl-label { position: absolute; right: 6px; bottom: 4px; font-size: 10px; color: var(--text-mute); }
.exports { margin-top: 18px; }
.export-row { display: flex; gap: 10px; align-items: center; padding: 6px 0; border-bottom: 1px solid var(--border-soft); flex-wrap: wrap; }
.preview { background: var(--bg-soft); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }
.mask { position: fixed; inset: 0; z-index: 100; background: rgba(6,8,14,.72); display: flex; align-items: center; justify-content: center; padding: 20px; }
.panel { width: 480px; max-width: 100%; max-height: 90vh; overflow: auto; background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px; }
.panel-title { margin: 0 0 14px; font-size: 16px; }
.panel-foot { display: flex; justify-content: flex-end; gap: 10px; margin-top: 14px; }
.preview img { max-width: 120px; border-radius: 8px; margin-top: 8px; }
@media (max-width: 800px) {
  .script-layout { flex-direction: column; }
  .ep-list { width: 100%; flex: auto; }
  .prod-shot { flex-direction: column; }
  .prod-video { width: 100%; flex: auto; }
}
</style>
