<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { relativeTime, useCanvasApi, type CanvasProject } from '~/composables/useCanvas'

definePageMeta({ middleware: 'auth' })

const api = useCanvasApi()
const router = useRouter()
const assetUrl = useAssetUrl()
const { toast, toastError } = useToast()

const XiangMuLieBiao = ref<CanvasProject[]>([])
const ZongShu = ref(0)
const JiaZaiZhong = ref(true)
const CuoWuXinXi = ref('')

const GuanJianCi = ref('')
const PaiXuFangShi = ref('last_edited')
const PaiXuFangXiang = ref('desc')

const ChuangJianKuang = ref(false)
const XiangMuMingCheng = ref('')
const XiangMuMiaoShu = ref('')
const ChuangJianZhong = ref(false)
const BiaoDanCuoWu = ref('')
const ChuangJianMianBan = ref<HTMLElement | null>(null)

const ChongMingMuBiao = ref<CanvasProject | null>(null)
const ChongMingMingCheng = ref('')
const ChongMingMianBan = ref<HTMLElement | null>(null)
const ShanChuMuBiao = ref<CanvasProject | null>(null)
const ShanChuMianBan = ref<HTMLElement | null>(null)
const MangLuZhuangTai = ref(false)
const CaoZuoCuoWu = ref('')

let searchTimer: any = null

// 三个弹窗各自的键盘行为：Esc 关闭、打开聚焦第一个输入、填过内容先确认
const createDialogRaw = useDialog({
  open: ChuangJianKuang,
  panel: ChuangJianMianBan,
  busy: ChuangJianZhong,
  onClose: () => { ChuangJianKuang.value = false },
  isDirty: () => !!XiangMuMingCheng.value.trim() || !!XiangMuMiaoShu.value.trim()
})
const renameDialogRaw = useDialog({
  open: computed(() => !!ChongMingMuBiao.value),
  panel: ChongMingMianBan,
  busy: MangLuZhuangTai,
  onClose: () => { ChongMingMuBiao.value = null },
  isDirty: () => !!ChongMingMuBiao.value && ChongMingMingCheng.value.trim() !== ChongMingMuBiao.value.name
})
const deleteDialogRaw = useDialog({
  open: computed(() => !!ShanChuMuBiao.value),
  panel: ShanChuMianBan,
  busy: MangLuZhuangTai,
  onClose: () => { ShanChuMuBiao.value = null }
})

const {
  confirming: ChuangJianQueRen,
  requestClose: qingQiuGuanBiChuangJian,
  forceClose: qiangZhiGuanBiChuangJian,
  cancelConfirm: quXiaoChuangJianQueRen
} = createDialogRaw
const {
  confirming: ChongMingQueRen,
  requestClose: qingQiuGuanBiChongMing,
  forceClose: qiangZhiGuanBiChongMing,
  cancelConfirm: quXiaoChongMingQueRen
} = renameDialogRaw
const {
  requestClose: qingQiuGuanBiShanChu
} = deleteDialogRaw

async function load() {
  JiaZaiZhong.value = true
  CuoWuXinXi.value = ''
  try {
    // 列表页一次拉 60 条就够首屏；排序/搜索都交给后端，不在前端二次排序。
    const data = await api.listProjects({
      keyword: GuanJianCi.value.trim() || undefined,
      sort: PaiXuFangShi.value,
      order: PaiXuFangXiang.value,
      page: 1,
      page_size: 60
    })
    XiangMuLieBiao.value = data.items || []
    ZongShu.value = data.total || 0
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    JiaZaiZhong.value = false
  }
}

function onSearch() {
  // 搜索框每敲一个字都请求会很吵，等 300ms 没新输入再查。
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(load, 300)
}

function onSortChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  if (v === 'created_desc') {
    PaiXuFangShi.value = 'created_at'
    PaiXuFangXiang.value = 'desc'
  } else if (v === 'created_asc') {
    PaiXuFangShi.value = 'created_at'
    PaiXuFangXiang.value = 'asc'
  } else {
    PaiXuFangShi.value = 'last_edited'
    PaiXuFangXiang.value = 'desc'
  }
  load()
}

function openCreate() {
  XiangMuMingCheng.value = ''
  XiangMuMiaoShu.value = ''
  BiaoDanCuoWu.value = ''
  ChuangJianKuang.value = true
}

async function submitCreate() {
  if (ChuangJianZhong.value) return
  BiaoDanCuoWu.value = ''
  const n = XiangMuMingCheng.value.trim()
  if (!n) {
    BiaoDanCuoWu.value = '请填写项目名称'
    return
  }
  ChuangJianZhong.value = true
  try {
    // 后端会同时建好项目和第一张画布，前端拿两个 id 直接进编辑器，省一次跳转。
    const data = await api.createProject({ name: n, description: XiangMuMiaoShu.value.trim() })
    ChuangJianKuang.value = false
    await router.push(`/my-canvas/${data.project.id}/canvas/${data.canvas.id}`)
  } catch (e) {
    BiaoDanCuoWu.value = errText(e)
  } finally {
    ChuangJianZhong.value = false
  }
}

function openProject(p: CanvasProject) {
  const canvasId = p.last_canvas_id
  if (!canvasId) return
  router.push(`/my-canvas/${p.id}/canvas/${canvasId}`)
}

function startRename(p: CanvasProject) {
  CaoZuoCuoWu.value = ''
  ChongMingMingCheng.value = p.name
  ChongMingMuBiao.value = p
}

async function submitRename() {
  const p = ChongMingMuBiao.value
  if (!p || MangLuZhuangTai.value) return
  const name = ChongMingMingCheng.value.trim()
  if (!name) {
    CaoZuoCuoWu.value = '项目名称不能为空'
    return
  }
  MangLuZhuangTai.value = true
  CaoZuoCuoWu.value = ''
  try {
    const updated = await api.patchProject(p.id, { name })
    XiangMuLieBiao.value = XiangMuLieBiao.value.map((x) => (x.id === p.id ? { ...x, ...updated } : x))
    ChongMingMuBiao.value = null
    toast('项目已重命名')
  } catch (e) {
    CaoZuoCuoWu.value = errText(e)
  } finally {
    MangLuZhuangTai.value = false
  }
}

async function submitDelete() {
  const p = ShanChuMuBiao.value
  if (!p || MangLuZhuangTai.value) return
  MangLuZhuangTai.value = true
  CaoZuoCuoWu.value = ''
  try {
    await api.deleteProject(p.id)
    // 后端是软删除，这里同步把本地列表/总数减掉，避免用户误以为没删成功。
    XiangMuLieBiao.value = XiangMuLieBiao.value.filter((x) => x.id !== p.id)
    ZongShu.value = Math.max(0, ZongShu.value - 1)
    ShanChuMuBiao.value = null
    toast('项目已删除')
  } catch (e) {
    CaoZuoCuoWu.value = errText(e)
  } finally {
    MangLuZhuangTai.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">我的画布项目</h1>
        <div class="muted small">用节点把文本、图片、视频串成创作流程 · 共 {{ ZongShu }} 个项目</div>
      </div>
      <div class="head-right">
        <input
          v-model="GuanJianCi"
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

    <ErrorState v-if="CuoWuXinXi && !JiaZaiZhong" :message="CuoWuXinXi" @retry="load" />

    <SkeletonList v-if="JiaZaiZhong" variant="cards" :count="6" />

    <EmptyState
      v-else-if="!CuoWuXinXi && !XiangMuLieBiao.length"
      icon="▧"
      title="开始你的画布创作"
      desc="新建一个项目，在画布上用节点串起文本、图片与视频。"
    >
      <button class="btn btn-primary" data-testid="canvas-empty-new" @click="openCreate">新建项目</button>
    </EmptyState>

    <div v-else-if="!CuoWuXinXi" class="proj-grid">
      <article
        v-for="p in XiangMuLieBiao"
        :key="p.id"
        class="card proj-card"
        data-testid="canvas-card"
        :data-project-id="p.id"
      >
        <div class="cover" @click="openProject(p)">
          <img v-if="p.cover_url" :src="assetUrl(p.cover_url)" alt="" loading="lazy" >
          <div v-else class="cover-fallback">画布</div>
        </div>
        <div class="proj-body">
          <div class="proj-name" :title="p.name">{{ p.name }}</div>
          <div class="muted small">编辑于 {{ relativeTime(p.last_edited_at) }} · {{ p.canvas_count }} 张画布</div>
          <div class="proj-actions">
            <button class="btn btn-sm btn-primary" data-testid="canvas-open" @click="openProject(p)">打开</button>
            <button class="btn btn-sm" data-testid="canvas-rename" @click="startRename(p)">重命名</button>
            <button class="btn btn-sm danger" data-testid="canvas-delete" @click="ShanChuMuBiao = p">删除</button>
          </div>
        </div>
      </article>
    </div>

    <div v-if="ChuangJianKuang" class="mask" data-testid="canvas-create-modal" @click.self="qingQiuGuanBiChuangJian()">
      <div ref="ChuangJianMianBan" class="panel" role="dialog" aria-modal="true" aria-label="新建画布项目">
        <h3 class="panel-title">新建画布项目</h3>
        <div class="field">
          <label class="label" for="canvas-create-name">项目名称（1–40 字）</label>
          <input
            id="canvas-create-name"
            v-model="XiangMuMingCheng"
            class="input"
            maxlength="40"
            data-autofocus
            data-testid="canvas-create-name"
            placeholder="例如：第 1 集分镜探索"
            @keydown.enter.prevent="submitCreate"
          >
          <div v-if="BiaoDanCuoWu" class="field-error">{{ BiaoDanCuoWu }}</div>
        </div>
        <div class="field">
          <label class="label" for="canvas-create-desc">项目描述（选填，≤200 字）</label>
          <textarea
            id="canvas-create-desc"
            v-model="XiangMuMiaoShu"
            class="textarea"
            maxlength="200"
            data-testid="canvas-create-desc"
            placeholder="这个项目想做什么"
          />
        </div>
        <div v-if="ChuangJianQueRen" class="confirm-bar">
          <span>已填写的内容还没保存，确定关闭？</span>
          <button class="btn btn-sm btn-ghost" type="button" @click="quXiaoChuangJianQueRen()">继续编辑</button>
          <button class="btn btn-sm danger" type="button" @click="qiangZhiGuanBiChuangJian()">关闭</button>
        </div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" data-testid="canvas-create-cancel" :disabled="ChuangJianZhong" @click="qingQiuGuanBiChuangJian()">取消</button>
          <button class="btn btn-sm btn-primary" data-testid="canvas-create-submit" :disabled="ChuangJianZhong" @click="submitCreate">
            {{ ChuangJianZhong ? '创建中…' : '创建并打开' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="ChongMingMuBiao" class="mask" @click.self="qingQiuGuanBiChongMing()">
      <div ref="ChongMingMianBan" class="panel" role="dialog" aria-modal="true" aria-label="重命名项目">
        <h3 class="panel-title">重命名项目</h3>
        <div class="field">
          <label class="label" for="canvas-rename-name">项目名称</label>
          <input
            id="canvas-rename-name"
            v-model="ChongMingMingCheng"
            class="input"
            maxlength="40"
            data-autofocus
            data-testid="canvas-rename-name"
            @keydown.enter.prevent="submitRename"
          >
          <div v-if="CaoZuoCuoWu" class="field-error">{{ CaoZuoCuoWu }}</div>
        </div>
        <div v-if="ChongMingQueRen" class="confirm-bar">
          <span>名称还没保存，确定关闭？</span>
          <button class="btn btn-sm btn-ghost" type="button" @click="quXiaoChongMingQueRen()">继续编辑</button>
          <button class="btn btn-sm danger" type="button" @click="qiangZhiGuanBiChongMing()">关闭</button>
        </div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" :disabled="MangLuZhuangTai" @click="qingQiuGuanBiChongMing()">取消</button>
          <button class="btn btn-sm btn-primary" data-testid="canvas-rename-submit" :disabled="MangLuZhuangTai" @click="submitRename">
            {{ MangLuZhuangTai ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="ShanChuMuBiao" class="mask" @click.self="qingQiuGuanBiShanChu()">
      <div ref="ShanChuMianBan" class="panel" role="dialog" aria-modal="true" aria-label="删除项目">
        <h3 class="panel-title">删除项目</h3>
        <p class="muted small">确认删除「{{ ShanChuMuBiao.name }}」？项目下的画布会一起软删除。</p>
        <div v-if="CaoZuoCuoWu" class="field-error">{{ CaoZuoCuoWu }}</div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" data-autofocus :disabled="MangLuZhuangTai" @click="qingQiuGuanBiShanChu()">取消</button>
          <button class="btn btn-sm danger" data-testid="canvas-delete-confirm" :disabled="MangLuZhuangTai" @click="submitDelete">
            {{ MangLuZhuangTai ? '删除中…' : '确认删除' }}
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
.sort { width: 190px; }

.proj-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; margin-top: 16px; }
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
</style>
