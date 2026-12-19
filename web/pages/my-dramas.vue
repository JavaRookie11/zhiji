<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { useDramaApi, statusLabel, type DramaModel, type DramaProject } from '~/composables/useDrama'

definePageMeta({ middleware: 'auth' })

const api = useDramaApi()
const router = useRouter()
const { toast } = useToast()

const XiangMuLieBiao = ref<DramaProject[]>([])
const JiaZaiZhong = ref(false)
const CuoWuXinXi = ref('')
const GuanJianCi = ref('')

const ChuangJianKuang = ref(false)
const ChuangJianZhong = ref(false)
const BiaoDanCuoWu = ref('')
const MoXingLieBiao = ref<DramaModel[]>([])
const JiaoBenLaiYuan = ref<'upload' | 'range'>('upload')
const JiaoBenWenBen = ref('')
const JiaoBenWenJianMing = ref('')
const JiShuQiShi = ref('')
const JiShuJieShu = ref('')
const DanJingShangXian30 = ref(true)
const ChuangJianMianBan = ref<HTMLElement | null>(null)
const MingChengCuoWu = ref('')

const BiaoDan = reactive({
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
  isDirty: () =>
    !!BiaoDan.name.trim() ||
    !!JiaoBenWenBen.value.trim() ||
    !!BiaoDan.world_name.trim() ||
    !!BiaoDan.world_desc.trim() ||
    !!BiaoDan.style_ref.trim()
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

const DangQianMoXing = computed(() => MoXingLieBiao.value.find((m) => m.id === BiaoDan.default_video_model_id) || null)
const FenBianLvXuanXiang = computed(() => {
  const caps = DangQianMoXing.value?.capabilities || {}
  const list = caps.resolution_options || []
  return Array.isArray(list) && list.length ? list.map(String) : ['720P']
})

watch(
  () => BiaoDan.default_video_model_id,
  () => {
    if (!FenBianLvXuanXiang.value.includes(BiaoDan.default_resolution)) {
      BiaoDan.default_resolution = FenBianLvXuanXiang.value[0] || '720P'
    }
  }
)

async function load() {
  JiaZaiZhong.value = true
  CuoWuXinXi.value = ''
  try {
    // 搜索词为空就不传，后端按“全部项目”返回；保留 data.items 兜底，避免接口空数组时模板报错。
    const data = await api.listProjects(GuanJianCi.value.trim() || undefined)
    XiangMuLieBiao.value = data.items || []
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    JiaZaiZhong.value = false
  }
}

async function openCreate() {
  BiaoDan.name = ''
  BiaoDan.style = 'realistic'
  BiaoDan.aspect_ratio = '9:16'
  BiaoDan.duration_mode = 'auto'
  BiaoDan.default_video_model_id = null
  BiaoDan.default_resolution = '720P'
  BiaoDan.world_name = ''
  BiaoDan.world_desc = ''
  BiaoDan.style_ref = ''
  JiaoBenLaiYuan.value = 'upload'
  JiaoBenWenBen.value = ''
  JiaoBenWenJianMing.value = ''
  BiaoDanCuoWu.value = ''
  MingChengCuoWu.value = ''
  DanJingShangXian30.value = true
  ChuangJianKuang.value = true
  try {
    // 模型列表弹窗打开时再拉，避免首页多一次请求；拉不到也不影响建项目，用户可以先建再选模型。
    MoXingLieBiao.value = await api.videoModels()
    if (MoXingLieBiao.value.length && !BiaoDan.default_video_model_id) {
      BiaoDan.default_video_model_id = MoXingLieBiao.value[0].id
    }
  } catch {
    MoXingLieBiao.value = []
  }
}

function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  // 剧本是纯文本，10MB 已经够几十万字；超过这个大小基本是传错文件，先在本地拦掉。
  if (file.size > 10 * 1024 * 1024) {
    BiaoDanCuoWu.value = '剧本文本文件不能超过 10MB'
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    JiaoBenWenBen.value = String(reader.result || '')
    JiaoBenWenJianMing.value = file.name
  }
  reader.readAsText(file, 'utf-8')
}

async function submitCreate() {
  if (ChuangJianZhong.value) return
  BiaoDanCuoWu.value = ''
  MingChengCuoWu.value = ''
  const name = BiaoDan.name.trim()
  if (!name) {
    MingChengCuoWu.value = '请填写项目名称'
    return
  }
  ChuangJianZhong.value = true
  try {
    // 先建项目、再导剧本；导入失败时项目本身会留下，用户可以在项目台重新导入，不至于整次创建白填。
    const project = await api.createProject({
      name,
      style: BiaoDan.style,
      aspect_ratio: BiaoDan.aspect_ratio,
      duration_mode: BiaoDan.duration_mode,
      duration_value: BiaoDan.duration_value,
      max_shot_seconds: DanJingShangXian30.value ? 30 : 10,
      default_video_model_id: BiaoDan.default_video_model_id,
      default_resolution: BiaoDan.default_resolution,
      script_source: JiaoBenLaiYuan.value,
      episode_range:
        JiaoBenLaiYuan.value === 'range' && (JiShuQiShi.value || JiShuJieShu.value)
          ? `${JiShuQiShi.value || '1'}-${JiShuJieShu.value || '?'}`
          : null,
      world_name: BiaoDan.world_name.trim() || null,
      world_desc: BiaoDan.world_desc.trim() || null,
      style_ref: BiaoDan.style_ref.trim() || null
    })
    if (JiaoBenWenBen.value.trim()) {
      await api.importScript(project.id, JiaoBenWenBen.value, true)
    }
    ChuangJianKuang.value = false
    await router.push('/drama/' + project.id)
  } catch (e) {
    BiaoDanCuoWu.value = errText(e)
  } finally {
    ChuangJianZhong.value = false
  }
}

function openProject(p: DramaProject) {
  router.push('/drama/' + p.id)
}

async function removeProject(p: DramaProject) {
  if (!confirm('确认删除「' + p.name + '」？')) return
  try {
    await api.deleteProject(p.id)
    XiangMuLieBiao.value = XiangMuLieBiao.value.filter((x) => x.id !== p.id)
    toast('项目已删除')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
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
        <input v-model="GuanJianCi" class="input search" type="search" placeholder="搜索项目" @input="load" >
        <button class="btn btn-primary" data-testid="drama-new" @click="openCreate">新建项目</button>
      </div>
    </header>

    <ErrorState v-if="CuoWuXinXi && !JiaZaiZhong" :message="CuoWuXinXi" @retry="load" />

    <SkeletonList v-if="JiaZaiZhong" variant="cards" :count="6" />
    <EmptyState
      v-else-if="!CuoWuXinXi && !XiangMuLieBiao.length"
      icon="▤"
      title="开始你的第一部 AI 短剧"
      desc="新建项目后粘贴剧本，一键解析分集与分镜，再逐镜生成成片。"
    >
      <button class="btn btn-primary" data-testid="drama-empty-new" @click="openCreate">新建项目</button>
    </EmptyState>

    <div v-else-if="!CuoWuXinXi" class="proj-grid">
      <article v-for="p in XiangMuLieBiao" :key="p.id" class="card proj-card" data-testid="drama-card" :data-project-id="p.id">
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

    <div v-if="ChuangJianKuang" class="mask" data-testid="drama-create-modal" @click.self="qingQiuGuanBi()">
      <div ref="ChuangJianMianBan" class="panel" role="dialog" aria-modal="true" aria-label="新建一键成片项目">
        <h3 class="panel-title">新建一键成片项目</h3>

        <div class="field">
          <label class="label" for="drama-name">项目名称（{{ BiaoDan.name.length }}/40）</label>
          <input
            id="drama-name"
            v-model="BiaoDan.name"
            class="input"
            maxlength="40"
            data-autofocus
            data-testid="drama-name"
            placeholder="例如：雪夜追踪"
            @keydown.enter.prevent="submitCreate"
          >
          <div v-if="MingChengCuoWu" class="field-error">{{ MingChengCuoWu }}</div>
        </div>

        <div class="field">
          <label class="label">项目风格</label>
          <div class="chips">
            <button
              v-for="s in STYLES"
              :key="s.value"
              class="chip"
              :class="{ on: BiaoDan.style === s.value }"
              @click="BiaoDan.style = s.value"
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
              :class="{ on: BiaoDan.aspect_ratio === a.value }"
              @click="BiaoDan.aspect_ratio = a.value"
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
              :class="{ on: BiaoDan.duration_mode === d.value }"
              @click="BiaoDan.duration_mode = d.value"
            >
              {{ d.label }}
            </button>
          </div>
        </div>

        <div class="field">
          <label class="label">视频模型及分辨率</label>
          <label class="check-row">
            <input v-model="DanJingShangXian30" type="checkbox" >
            单镜时长上限 30 秒
          </label>
          <div class="row">
            <select v-model.number="BiaoDan.default_video_model_id" class="select" data-testid="drama-model">
              <option :value="null">默认视频模型</option>
              <option v-for="m in MoXingLieBiao" :key="m.id" :value="m.id">{{ m.display_name }}</option>
            </select>
            <select v-model="BiaoDan.default_resolution" class="select" data-testid="drama-resolution">
              <option v-for="r in FenBianLvXuanXiang" :key="r" :value="r">{{ r }}</option>
            </select>
          </div>
        </div>

        <div class="field">
          <label class="label">脚本来源</label>
          <div class="chips">
            <button class="chip" :class="{ on: JiaoBenLaiYuan === 'upload' }" @click="JiaoBenLaiYuan = 'upload'">本地上传</button>
            <button class="chip" :class="{ on: JiaoBenLaiYuan === 'range' }" @click="JiaoBenLaiYuan = 'range'">指定集数范围</button>
          </div>
          <template v-if="JiaoBenLaiYuan === 'upload'">
            <input class="input file-input" type="file" accept=".txt,.docx,text/plain" @change="onFile" >
            <textarea
              v-model="JiaoBenWenBen"
              class="textarea"
              rows="5"
              maxlength="200000"
              data-testid="drama-script"
              placeholder="上传 TXT 后会自动填到这里，也可以直接粘贴剧本"
            />
            <div class="muted small">{{ JiaoBenWenJianMing || '支持 TXT / DOCX（DOCX 需先转 TXT），也可以直接粘贴' }}</div>
          </template>
          <template v-else>
            <div class="row">
              <input v-model="JiShuQiShi" class="input" type="number" min="1" placeholder="起始集" >
              <span class="muted">—</span>
              <input v-model="JiShuJieShu" class="input" type="number" min="1" placeholder="结束集" >
            </div>
          </template>
        </div>

        <div class="field">
          <label class="label">世界设定（可选）</label>
          <input v-model="BiaoDan.world_name" class="input" maxlength="40" placeholder="世界名称">
          <textarea v-model="BiaoDan.world_desc" class="textarea" rows="2" placeholder="世界描述" />
        </div>

        <div class="field">
          <label class="label">画风参考（可选）</label>
          <textarea v-model="BiaoDan.style_ref" class="textarea" rows="2" maxlength="300" placeholder="一句话描述画风" />
        </div>

        <div v-if="BiaoDanCuoWu" class="alert alert-error">{{ BiaoDanCuoWu }}</div>

        <div v-if="ChuangJianQueRen" class="confirm-bar">
          <span>已填写的内容还没保存，确定关闭？</span>
          <button class="btn btn-sm btn-ghost" type="button" @click="quXiaoQueRen()">继续编辑</button>
          <button class="btn btn-sm danger" type="button" @click="qiangZhiGuanBi()">关闭</button>
        </div>

        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" :disabled="ChuangJianZhong" @click="qingQiuGuanBi()">取消</button>
          <button class="btn btn-sm btn-primary" :disabled="ChuangJianZhong" data-testid="drama-create-submit" @click="submitCreate">
            {{ ChuangJianZhong ? '创建中…' : '确认创建并进入工作台' }}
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
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { padding: 6px 12px; border-radius: 999px; border: 1px solid var(--border); background: var(--bg-soft); color: var(--text-dim); font-size: 12px; cursor: pointer; font-family: inherit; }
.chip.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.16); }
.check-row { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-dim); margin-bottom: 8px; }
.file-input { margin-bottom: 8px; }
.textarea { margin-top: 8px; }
</style>
