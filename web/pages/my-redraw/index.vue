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

const TongJi = ref<RedrawStats>({ projects: 0, episodes: 0, segments: 0, producing: 0, done: 0 })
const XiangMuLieBiao = ref<RedrawProject[]>([])
const ZongShu = ref(0)
const GuanJianCi = ref('')
const JiaZaiZhong = ref(true)
const CuoWuXinXi = ref('')
const ChuangJianKuang = ref(false)
const ChuangJianZhong = ref(false)
const BiaoDan = reactive({ name: '' })
const ChuangJianMianBan = ref<HTMLElement | null>(null)
const BiaoDanCuoWu = ref('')

// 新建弹窗：Esc 关闭、打开聚焦项目名、填过内容先确认、提交中不可关
const {
  confirming: ChuangJianQueRen,
  requestClose: qingQiuGuanBi,
  forceClose: qiangZhiGuanBi,
  cancelConfirm: quXiaoQueRen
} = useDialog({
  open: ChuangJianKuang,
  panel: ChuangJianMianBan,
  busy: ChuangJianZhong,
  onClose: () => { ChuangJianKuang.value = false },
  isDirty: () => !!BiaoDan.name.trim()
})

const TongJiKaPian = computed(() => [
  { label: '项目', value: TongJi.value.projects },
  { label: '剧集', value: TongJi.value.episodes },
  { label: '分镜', value: TongJi.value.segments },
  { label: '制作中', value: TongJi.value.producing },
  { label: '已完成', value: TongJi.value.done }
])

async function load() {
  JiaZaiZhong.value = true
  CuoWuXinXi.value = ''
  // 统计和项目列表一起拉，进页面就能同时看到；其中一个失败统一提示，不单独抛给页面。
  try {
    const [s, data] = await Promise.all([
      api.stats(),
      api.projects({ page: 1, page_size: 60, keyword: GuanJianCi.value || undefined })
    ])
    TongJi.value = s
    XiangMuLieBiao.value = data.items
    ZongShu.value = data.total
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    JiaZaiZhong.value = false
  }
}

function openCreate() {
  BiaoDan.name = ''
  BiaoDanCuoWu.value = ''
  ChuangJianKuang.value = true
}

async function createProject() {
  if (ChuangJianZhong.value) return
  if (!BiaoDan.name.trim()) {
    BiaoDanCuoWu.value = '请填写项目名称'
    return
  }
  BiaoDanCuoWu.value = ''
  ChuangJianZhong.value = true
  try {
    const p = await api.createProject({ name: BiaoDan.name.trim() })
    ChuangJianKuang.value = false
    // 建完直接进项目台，用户不用再去列表里找刚建的项目。
    router.push(`/my-redraw/${p.id}`)
  } catch (e) {
    BiaoDanCuoWu.value = errText(e)
  } finally {
    ChuangJianZhong.value = false
  }
}

function continueProject(p: RedrawProject) {
  router.push(`/my-redraw/${p.id}`)
}

async function removeProject(p: RedrawProject) {
  // 项目是转绘的根，误删后剧集/分镜都不再可见，所以必须先二次确认。
  if (!confirm('删除项目「' + p.name + '」？')) return
  try {
    await api.deleteProject(p.id)
    await load()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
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
          <button class="btn btn-primary" data-testid="redraw-start" @click="ChuangJianKuang = true">开始重绘 →</button>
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

    <ErrorState v-if="CuoWuXinXi && !JiaZaiZhong" :message="CuoWuXinXi" @retry="load" />

    <section class="stat-bar" data-testid="redraw-stats">
      <div v-for="s in TongJiKaPian" :key="s.label" class="stat-item">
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
            v-model="GuanJianCi"
            class="input search"
            placeholder="搜索项目"
            data-testid="redraw-search"
            @keyup.enter="load"
          >
          <button class="btn btn-sm" @click="load">搜索</button>
          <button class="btn btn-sm btn-primary" data-testid="redraw-new" @click="openCreate">新建项目</button>
        </div>
      </div>

      <SkeletonList v-if="JiaZaiZhong" variant="cards" :count="6" />
      <EmptyState
        v-else-if="!CuoWuXinXi && !XiangMuLieBiao.length"
        data-testid="redraw-empty"
        icon="▧"
        title="还没有转绘项目"
        desc="点「新建项目」上传第一集原片，再提取资产、反推分镜。"
      >
        <button class="btn btn-primary" @click="openCreate">新建项目</button>
      </EmptyState>
      <div v-else-if="!CuoWuXinXi" class="project-grid">
        <article
          v-for="p in XiangMuLieBiao"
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

    <div v-if="ChuangJianKuang" class="mask" data-testid="redraw-create-modal" @click.self="qingQiuGuanBi()">
      <div ref="ChuangJianMianBan" class="panel" role="dialog" aria-modal="true" aria-label="新建转绘项目">
        <h3 class="panel-title">新建转绘项目</h3>
        <div class="field">
          <label class="label" for="redraw-name">项目名称</label>
          <input
            id="redraw-name"
            v-model="BiaoDan.name"
            class="input"
            maxlength="40"
            data-autofocus
            placeholder="例如：雪夜追光 · 重绘"
            data-testid="redraw-name"
            @keydown.enter.prevent="createProject"
          >
          <div v-if="BiaoDanCuoWu" class="field-error">{{ BiaoDanCuoWu }}</div>
        </div>
        <p class="muted small">创建后进入项目台，上传剧集原片并提取资产。</p>
        <div v-if="ChuangJianQueRen" class="confirm-bar">
          <span>已填写的项目名还没保存，确定关闭？</span>
          <button class="btn btn-sm btn-ghost" type="button" @click="quXiaoQueRen()">继续编辑</button>
          <button class="btn btn-sm danger" type="button" @click="qiangZhiGuanBi()">关闭</button>
        </div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" :disabled="ChuangJianZhong" @click="qingQiuGuanBi()">取消</button>
          <button class="btn btn-sm btn-primary" :disabled="ChuangJianZhong" data-testid="redraw-create" @click="createProject">
            {{ ChuangJianZhong ? '创建中…' : '创建并进入' }}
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
.field-error { margin-top: 6px; font-size: 12px; color: #fca5a5; }
.confirm-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 4px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid rgba(251, 191, 36, .35);
  background: rgba(251, 191, 36, .08);
  color: #fcd34d;
  font-size: 12px;
}
.confirm-bar span { flex: 1; min-width: 160px; }
@media (max-width: 900px) {
  .hero { flex-direction: column; align-items: flex-start; }
  .stat-bar { grid-template-columns: repeat(2, 1fr); }
}
</style>
