<script setup lang="ts">
import { errText } from '~/composables/useApi'
import {
  useRedrawApi,
  redrawStatusLabel,
  type RedrawProject,
  type RedrawStats
} from '~/composables/useRedraw'

definePageMeta({ middleware: 'auth' })

const api = useRedrawApi()
const assetUrl = useAssetUrl()
const router = useRouter()

const stats = ref<RedrawStats>({ projects: 0, episodes: 0, segments: 0, producing: 0, done: 0 })
const projects = ref<RedrawProject[]>([])
const total = ref(0)
const keyword = ref('')
const loading = ref(true)
const errorMsg = ref('')
const createOpen = ref(false)
const creating = ref(false)
const form = reactive({ name: '' })

const statCards = computed(() => [
  { label: '项目', value: stats.value.projects },
  { label: '剧集', value: stats.value.episodes },
  { label: '分镜', value: stats.value.segments },
  { label: '制作中', value: stats.value.producing },
  { label: '已完成', value: stats.value.done }
])

async function load() {
  loading.value = true
  errorMsg.value = ''
  try {
    const [s, data] = await Promise.all([
      api.stats(),
      api.projects({ page: 1, page_size: 60, keyword: keyword.value || undefined })
    ])
    stats.value = s
    projects.value = data.items
    total.value = data.total
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

function openCreate() {
  form.name = ''
  createOpen.value = true
}

async function createProject() {
  if (!form.name.trim()) {
    errorMsg.value = '请填写项目名称'
    return
  }
  creating.value = true
  try {
    const p = await api.createProject({ name: form.name.trim() })
    createOpen.value = false
    router.push(`/my-redraw/${p.id}`)
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    creating.value = false
  }
}

function continueProject(p: RedrawProject) {
  router.push(`/my-redraw/${p.id}`)
}

async function removeProject(p: RedrawProject) {
  if (!confirm('删除项目「' + p.name + '」？')) return
  try {
    await api.deleteProject(p.id)
    await load()
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

onMounted(load)
</script>

<template>
  <div class="redraw-home">
    <section class="hero">
      <div class="hero-copy">
        <div class="hero-kicker">MY REDRAW</div>
        <h1>短剧视频重绘</h1>
        <p>一键替换人物，智能重绘画面。支持角色替换、场景保持、风格迁移，把整部短剧搬到新的视觉世界。</p>
        <div class="hero-actions">
          <button class="btn btn-primary" data-testid="redraw-start" @click="createOpen = true">开始重绘 →</button>
          <button class="btn" data-testid="redraw-projects" @click="load">刷新项目</button>
        </div>
      </div>
      <div class="hero-compare">
        <div class="compare-card">
          <span class="compare-tag">原片</span>
          <div class="compare-art before">
            <div class="face">原</div>
            <span>短剧原片</span>
          </div>
        </div>
        <div class="compare-arrow">→</div>
        <div class="compare-card">
          <span class="compare-tag">重绘</span>
          <div class="compare-art after">
            <div class="face">新</div>
            <span>角色 / 场景替换</span>
          </div>
        </div>
      </div>
    </section>

    <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>

    <section class="stat-bar" data-testid="redraw-stats">
      <div v-for="s in statCards" :key="s.label" class="stat-item">
        <b>{{ s.value }}</b>
        <span>{{ s.label }}</span>
      </div>
    </section>

    <section class="recent">
      <div class="section-head">
        <div>
          <h2>最近项目</h2>
          <p class="muted small">项目 → 剧集 → 分镜 → 重绘视频</p>
        </div>
        <div class="row">
          <input
            v-model="keyword"
            class="input search"
            placeholder="搜索项目"
            data-testid="redraw-search"
            @keyup.enter="load"
          >
          <button class="btn btn-sm" @click="load">搜索</button>
          <button class="btn btn-sm btn-primary" data-testid="redraw-new" @click="openCreate">新建项目</button>
        </div>
      </div>

      <div v-if="loading" class="card empty">加载中…</div>
      <div v-else-if="!projects.length" class="card empty" data-testid="redraw-empty">
        <div class="empty-icon">▧</div>
        <p>还没有转绘项目，点「新建项目」上传第一集原片</p>
        <button class="btn btn-primary" @click="openCreate">新建项目</button>
      </div>
      <div v-else class="project-grid">
        <article
          v-for="p in projects"
          :key="p.id"
          class="project-card"
          data-testid="redraw-card"
          @click="continueProject(p)"
        >
          <div class="project-cover">
            <img v-if="p.cover_url" :src="assetUrl(p.cover_url)" alt="" >
            <div v-else class="cover-fallback">REDRAW</div>
            <span class="status-pill" :class="'st-' + p.status">{{ redrawStatusLabel(p.status) }}</span>
          </div>
          <div class="project-body">
            <h3>{{ p.name }}</h3>
            <p class="muted small">
              {{ p.stats?.episodes || 0 }} 集 · {{ p.stats?.segments || 0 }} 分镜 · 已完成 {{ p.stats?.done || 0 }}
            </p>
            <div class="project-actions">
              <button class="btn btn-sm btn-primary" @click.stop="continueProject(p)">继续制作</button>
              <button class="btn btn-sm btn-ghost danger" @click.stop="removeProject(p)">删除</button>
            </div>
          </div>
        </article>
      </div>
    </section>

    <div v-if="createOpen" class="mask" data-testid="redraw-create-modal">
      <div class="panel">
        <h3 class="panel-title">新建转绘项目</h3>
        <div class="field">
          <label class="label">项目名称</label>
          <input v-model="form.name" class="input" maxlength="40" placeholder="例如：雪夜追光 · 重绘" data-testid="redraw-name" @keyup.enter="createProject">
        </div>
        <p class="muted small">创建后进入项目台，上传剧集原片并提取资产。</p>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="createOpen = false">取消</button>
          <button class="btn btn-sm btn-primary" :disabled="creating" data-testid="redraw-create" @click="createProject">
            {{ creating ? '创建中…' : '创建并进入' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.redraw-home { max-width: 1180px; margin: 0 auto; padding: 18px 0 50px; }
.hero { display: flex; gap: 30px; align-items: center; border: 1px solid var(--border); border-radius: 18px; padding: 28px 30px; background: radial-gradient(120% 140% at 0% 0%, rgba(91,108,255,.18), transparent 60%), var(--panel); }
.hero-copy { flex: 1; min-width: 0; }
.hero-kicker { font-size: 11px; letter-spacing: .3em; color: #8b9cff; }
.hero h1 { margin: 8px 0 10px; font-size: 32px; letter-spacing: .02em; }
.hero p { margin: 0 0 18px; color: var(--text-dim); font-size: 13px; line-height: 1.8; max-width: 560px; }
.hero-actions { display: flex; gap: 10px; }
.hero-compare { display: flex; align-items: center; gap: 10px; }
.compare-card { width: 150px; border-radius: 12px; overflow: hidden; border: 1px solid var(--border); background: #101116; }
.compare-tag { display: block; padding: 6px 10px; font-size: 11px; color: var(--text-mute); }
.compare-art { height: 120px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; font-size: 11px; color: #cbd5e1; }
.compare-art.before { background: linear-gradient(135deg, #1b2436, #10131c); }
.compare-art.after { background: linear-gradient(135deg, #3b2a5e, #17233f); }
.face { width: 46px; height: 46px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: rgba(255,255,255,.1); font-size: 18px; }
.compare-arrow { color: var(--text-mute); }
.stat-bar { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin: 16px 0 24px; }
.stat-item { border: 1px solid var(--border); border-radius: 12px; background: var(--panel); padding: 12px 14px; display: flex; flex-direction: column; gap: 2px; }
.stat-item b { font-size: 22px; }
.stat-item span { font-size: 11px; color: var(--text-mute); }
.section-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.section-head h2 { margin: 0; font-size: 18px; }
.section-head p { margin: 4px 0 0; }
.row { display: flex; gap: 8px; align-items: center; }
.search { width: 180px; }
.project-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 14px; }
.project-card { border: 1px solid var(--border); border-radius: 14px; background: var(--panel); overflow: hidden; cursor: pointer; transition: border-color .15s, transform .15s; }
.project-card:hover { border-color: rgba(91,108,255,.55); transform: translateY(-2px); }
.project-cover { position: relative; height: 130px; background: linear-gradient(135deg, #1a2233, #0d1220); }
.project-cover img { width: 100%; height: 100%; object-fit: cover; }
.cover-fallback { height: 100%; display: flex; align-items: center; justify-content: center; font-size: 12px; letter-spacing: .35em; color: #4a5568; }
.status-pill { position: absolute; top: 10px; right: 10px; font-size: 10px; padding: 3px 8px; border-radius: 999px; background: rgba(0,0,0,.55); border: 1px solid var(--border); color: var(--text-dim); }
.st-done { color: #6ee7b7; border-color: rgba(110,231,183,.4); }
.st-producing { color: #93c5fd; border-color: rgba(147,197,253,.4); }
.project-body { padding: 12px; }
.project-body h3 { margin: 0 0 4px; font-size: 15px; }
.project-actions { display: flex; gap: 8px; margin-top: 10px; }
.danger { color: #fca5a5; border-color: rgba(248,113,113,.4); }
.empty-icon { font-size: 34px; color: #3f4757; margin-bottom: 8px; }
@media (max-width: 900px) {
  .hero { flex-direction: column; align-items: flex-start; }
  .stat-bar { grid-template-columns: repeat(2, 1fr); }
}
</style>
