<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { relativeTime, useCanvasApi, type CanvasProject } from '~/composables/useCanvas'

definePageMeta({ middleware: 'auth' })

const api = useCanvasApi()
const router = useRouter()
const assetUrl = useAssetUrl()

const projects = ref<CanvasProject[]>([])
const total = ref(0)
const loading = ref(false)
const errorMsg = ref('')
const okMsg = ref('')

const keyword = ref('')
const sort = ref('last_edited')
const order = ref('desc')

const showCreate = ref(false)
const name = ref('')
const description = ref('')
const creating = ref(false)
const formError = ref('')

const renameTarget = ref<CanvasProject | null>(null)
const renameName = ref('')
const deleteTarget = ref<CanvasProject | null>(null)
const busy = ref(false)

let searchTimer: any = null

async function load() {
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await api.listProjects({
      keyword: keyword.value.trim() || undefined,
      sort: sort.value,
      order: order.value,
      page: 1,
      page_size: 60
    })
    projects.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

function onSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(load, 300)
}

function onSortChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  if (v === 'created_desc') {
    sort.value = 'created_at'
    order.value = 'desc'
  } else if (v === 'created_asc') {
    sort.value = 'created_at'
    order.value = 'asc'
  } else {
    sort.value = 'last_edited'
    order.value = 'desc'
  }
  load()
}

function openCreate() {
  name.value = ''
  description.value = ''
  formError.value = ''
  showCreate.value = true
}

async function submitCreate() {
  if (creating.value) return
  formError.value = ''
  const n = name.value.trim()
  if (!n) {
    formError.value = '请填写项目名称'
    return
  }
  creating.value = true
  try {
    const data = await api.createProject({ name: n, description: description.value.trim() })
    showCreate.value = false
    await router.push(`/my-canvas/${data.project.id}/canvas/${data.canvas.id}`)
  } catch (e) {
    formError.value = errText(e)
  } finally {
    creating.value = false
  }
}

function openProject(p: CanvasProject) {
  const canvasId = p.last_canvas_id
  if (!canvasId) return
  router.push(`/my-canvas/${p.id}/canvas/${canvasId}`)
}

function startRename(p: CanvasProject) {
  renameTarget.value = p
  renameName.value = p.name
}

async function submitRename() {
  const p = renameTarget.value
  if (!p || busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    const updated = await api.patchProject(p.id, { name: renameName.value.trim() })
    projects.value = projects.value.map((x) => (x.id === p.id ? { ...x, ...updated } : x))
    renameTarget.value = null
    okMsg.value = '项目已重命名'
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

async function submitDelete() {
  const p = deleteTarget.value
  if (!p || busy.value) return
  busy.value = true
  errorMsg.value = ''
  try {
    await api.deleteProject(p.id)
    projects.value = projects.value.filter((x) => x.id !== p.id)
    total.value = Math.max(0, total.value - 1)
    deleteTarget.value = null
    okMsg.value = '项目已删除'
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">我的画布项目</h1>
        <div class="muted small">用节点把文本、图片、视频串成创作流程 · 共 {{ total }} 个项目</div>
      </div>
      <div class="head-right">
        <input
          v-model="keyword"
          class="input search"
          type="search"
          placeholder="搜索项目名"
          data-testid="canvas-search"
          @input="onSearch"
        >
        <select class="select sort" data-testid="canvas-sort" @change="onSortChange">
          <option value="last_edited">最近编辑</option>
          <option value="created_desc">创建时间 · 从新到旧</option>
          <option value="created_asc">创建时间 · 从旧到新</option>
        </select>
        <button class="btn btn-primary" data-testid="canvas-new" @click="openCreate">新建项目</button>
      </div>
    </header>

    <div class="msg-wrap">
      <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
      <div v-if="okMsg" class="alert alert-ok">{{ okMsg }}</div>
    </div>

    <div v-if="loading" class="card empty">加载中…</div>

    <section v-else-if="!projects.length" class="card empty-state">
      <div class="empty-title">开始你的画布创作</div>
      <div class="muted small">新建一个项目，在画布上用节点串起文本、图片与视频</div>
      <button class="btn btn-primary" data-testid="canvas-empty-new" @click="openCreate">新建项目</button>
    </section>

    <div v-else class="proj-grid">
      <article
        v-for="p in projects"
        :key="p.id"
        class="card proj-card"
        data-testid="canvas-card"
        :data-project-id="p.id"
      >
        <div class="cover" @click="openProject(p)">
          <img v-if="p.cover_url" :src="assetUrl(p.cover_url)" alt="" >
          <div v-else class="cover-fallback">画布</div>
        </div>
        <div class="proj-body">
          <div class="proj-name" :title="p.name">{{ p.name }}</div>
          <div class="muted small">编辑于 {{ relativeTime(p.last_edited_at) }} · {{ p.canvas_count }} 张画布</div>
          <div class="proj-actions">
            <button class="btn btn-sm btn-primary" data-testid="canvas-open" @click="openProject(p)">打开</button>
            <button class="btn btn-sm" data-testid="canvas-rename" @click="startRename(p)">重命名</button>
            <button class="btn btn-sm danger" data-testid="canvas-delete" @click="deleteTarget = p">删除</button>
          </div>
        </div>
      </article>
    </div>

    <div v-if="showCreate" class="mask" data-testid="canvas-create-modal">
      <div class="panel">
        <h3 class="panel-title">新建画布项目</h3>
        <div class="field">
          <label class="label">项目名称（1–40 字）</label>
          <input v-model="name" class="input" maxlength="40" data-testid="canvas-create-name" placeholder="例如：第 1 集分镜探索">
        </div>
        <div class="field">
          <label class="label">项目描述（选填，≤200 字）</label>
          <textarea v-model="description" class="textarea" maxlength="200" data-testid="canvas-create-desc" placeholder="这个项目想做什么" />
        </div>
        <div v-if="formError" class="alert alert-error">{{ formError }}</div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" data-testid="canvas-create-cancel" @click="showCreate = false">取消</button>
          <button class="btn btn-sm btn-primary" data-testid="canvas-create-submit" :disabled="creating" @click="submitCreate">
            {{ creating ? '创建中…' : '创建并打开' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="renameTarget" class="mask">
      <div class="panel">
        <h3 class="panel-title">重命名项目</h3>
        <div class="field">
          <label class="label">项目名称</label>
          <input v-model="renameName" class="input" maxlength="40" data-testid="canvas-rename-name">
        </div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="renameTarget = null">取消</button>
          <button class="btn btn-sm btn-primary" data-testid="canvas-rename-submit" :disabled="busy" @click="submitRename">保存</button>
        </div>
      </div>
    </div>

    <div v-if="deleteTarget" class="mask">
      <div class="panel">
        <h3 class="panel-title">删除项目</h3>
        <p class="muted small">确认删除「{{ deleteTarget.name }}」？项目下的画布会一起软删除。</p>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="deleteTarget = null">取消</button>
          <button class="btn btn-sm danger" data-testid="canvas-delete-confirm" :disabled="busy" @click="submitDelete">确认删除</button>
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
.sort { width: 190px; }

.msg-wrap:empty { display: none; }
.alert { margin-bottom: 14px; }

.empty-state { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 46px 20px; }
.empty-title { font-size: 16px; font-weight: 600; }

.proj-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.proj-card { padding: 0; overflow: hidden; display: flex; flex-direction: column; }
.cover {
  height: 150px;
  background: var(--bg-soft);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  border-bottom: 1px solid var(--border);
  overflow: hidden;
}
.cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
.cover-fallback {
  width: 100%; height: 100%;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, rgba(91, 108, 255, .18), rgba(139, 92, 246, .12));
  color: #c7d2fe; font-weight: 700; letter-spacing: .1em;
}
.proj-body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
.proj-name {
  font-size: 15px; font-weight: 600;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.proj-actions { display: flex; gap: 8px; margin-top: 8px; }
.danger { color: #fca5a5; border-color: rgba(248, 113, 113, .4); background: rgba(248, 113, 113, .08); }

.mask {
  position: fixed; inset: 0; z-index: 100;
  background: rgba(6, 8, 14, .72);
  display: flex; align-items: center; justify-content: center;
  padding: 20px;
}
.panel {
  width: 440px; max-width: 100%;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
}
.panel-title { margin: 0 0 16px; font-size: 16px; }
.panel-foot { display: flex; justify-content: flex-end; gap: 10px; margin-top: 16px; }
</style>
