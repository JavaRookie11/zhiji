<script setup lang="ts">
import { errText } from '~/composables/useApi'
import {
  useRedrawApi,
  redrawStatusLabel,
  type RedrawAsset,
  type RedrawEpisode,
  type RedrawProject,
  type RedrawSegment,
  type RedrawVoice
} from '~/composables/useRedraw'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const router = useRouter()
const api = useRedrawApi()
const { request } = useApi()
const assetUrl = useAssetUrl()
const XiangMuId = Number(route.params.id)

const assetTabs = [
  { key: 'character', label: '角色' },
  { key: 'prop', label: '道具' },
  { key: 'scene', label: '场景' },
  { key: 'frame', label: '截帧' }
] as const

const TABS = [
  { key: 'episodes', label: '① 剧集原片' },
  { key: 'assets', label: '② 资产替换' },
  { key: 'storyboard', label: '③ 分镜与生成' }
]

const DangQianBiaoQian = ref('episodes')
const ZhuanHuiXiangMu = ref<(RedrawProject & { JuJiLieBiao: RedrawEpisode[] }) | null>(null)
const JuJiLieBiao = ref<RedrawEpisode[]>([])
const XuanZhongJuJiId = ref<number | null>(null)
const ZiChanLieBiao = ref<RedrawAsset[]>([])
const FenJingLieBiao = ref<RedrawSegment[]>([])
const YinSeLieBiao = ref<RedrawVoice[]>([])
const CuoWuXinXi = ref('')
const { toast } = useToast()
const JiaZaiZhong = ref(true)
const MangLuZhuangTai = ref('')

const JuJiMingCheng = ref('')
const JuJiYuanPianZiChanId = ref<number | null>(null)
const JuJiYuanPianMing = ref('')
const ShangChuanZhong = ref(false)

const ZiChanLeiXing = ref<'character' | 'prop' | 'scene' | 'frame'>('character')
const TiHuanKuang = ref(false)
const TiHuanMuBiao = ref<RedrawAsset | null>(null)
const TiHuanTiShiCi = ref('')
const TiHuanTuZiChanId = ref<number | null>(null)
const TiHuanTuDiZhi = ref('')
const TiHuanZhong = ref(false)
const ZiChanBiaoDanKuang = ref(false)
const ZiChanBiaoDan = reactive({ name: '', description: '' })

const RenWuDingShiQi = new Map<number, any>()

const DangQianJuJi = computed(() => JuJiLieBiao.value.find((e) => e.id === XuanZhongJuJiId.value) || null)
const DangQianZiChanLieBiao = computed(() => ZiChanLieBiao.value.filter((a) => a.asset_type === ZiChanLeiXing.value))
const YiWanChengShu = computed(() => FenJingLieBiao.value.filter((s) => s.status === 'done').length)
const DaiShengChengShu = computed(() => FenJingLieBiao.value.filter((s) => s.status !== 'done' && s.status !== 'generating').length)

function flash(msg: string) {
  toast(msg)
}

async function loadProject() {
  ZhuanHuiXiangMu.value = await api.getProject(XiangMuId)
  JuJiLieBiao.value = ZhuanHuiXiangMu.value.episodes
  if (!XuanZhongJuJiId.value && JuJiLieBiao.value.length) XuanZhongJuJiId.value = JuJiLieBiao.value[0].id
}

async function loadEpisodeData() {
  if (!XuanZhongJuJiId.value) {
    // 没选剧集就清空，避免切走后还显示上一集的资产/分镜。
    ZiChanLieBiao.value = []
    FenJingLieBiao.value = []
    return
  }
  // 资产和分镜互不依赖，并行拉；少等一次接口，切换剧集时体感更顺。
  const [a, b] = await Promise.all([
    api.assets(XuanZhongJuJiId.value, { scope: 'episode' }),
    api.storyboard(XuanZhongJuJiId.value)
  ])
  ZiChanLieBiao.value = a
  FenJingLieBiao.value = b.segments
}

async function loadAll() {
  JiaZaiZhong.value = true
  CuoWuXinXi.value = ''
  try {
    // 音色是页面级数据，拉失败不阻塞进项目台；用户可以先进来拍别的。
    YinSeLieBiao.value = await api.voices().catch(() => [])
    await loadProject()
    await loadEpisodeData()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    JiaZaiZhong.value = false
  }
}

function setTab(key: string) {
  DangQianBiaoQian.value = key
}

function selectEpisode(id: number) {
  XuanZhongJuJiId.value = id
  loadEpisodeData().catch((e) => (CuoWuXinXi.value = errText(e)))
}

async function onVideoPick(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  ShangChuanZhong.value = true
  CuoWuXinXi.value = ''
  try {
    // 先把原片传到素材库拿 asset_id，再用它建剧集；文件名顺手填成剧集名，用户可改。
    const data = await api.uploadVideo(file)
    JuJiYuanPianZiChanId.value = data.asset_id
    JuJiYuanPianMing.value = file.name
    if (!JuJiMingCheng.value) JuJiMingCheng.value = file.name.replace(/\.[^.]+$/, '')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    ShangChuanZhong.value = false
  }
}

async function createEpisode() {
  if (!JuJiYuanPianZiChanId.value) {
    CuoWuXinXi.value = '请先上传一集原片'
    return
  }
  MangLuZhuangTai.value = 'episode'
  try {
    const ep = await api.createEpisode(XiangMuId, {
      name: JuJiMingCheng.value.trim() || '新剧集',
      source_video_asset_id: JuJiYuanPianZiChanId.value
    })
    JuJiMingCheng.value = ''
    JuJiYuanPianZiChanId.value = null
    JuJiYuanPianMing.value = ''
    await loadProject()
    XuanZhongJuJiId.value = ep.id
    await loadEpisodeData()
    flash('剧集已添加')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    MangLuZhuangTai.value = ''
  }
}

async function extractAssets() {
  if (!DangQianJuJi.value) return
  MangLuZhuangTai.value = 'extract'
  try {
    const r = await api.extractAssets(DangQianJuJi.value.id)
    await Promise.all([loadProject(), loadEpisodeData()])
    flash(`已提取 ${r.asset_count} 个资产（角色 / 道具 / 场景）`)
    setTab('assets')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    MangLuZhuangTai.value = ''
  }
}

async function inferStoryboard() {
  if (!DangQianJuJi.value) return
  MangLuZhuangTai.value = 'infer'
  try {
    const data = await api.infer(DangQianJuJi.value.id, { segment_seconds: 3, replace: true })
    FenJingLieBiao.value = data.segments
    await loadProject()
    flash(`已反推 ${data.segments.length} 个分镜`)
    setTab('storyboard')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    MangLuZhuangTai.value = ''
  }
}

async function deleteEpisode(ep: RedrawEpisode) {
  if (!confirm('删除剧集「' + ep.name + '」及其分镜？')) return
  try {
    await api.deleteEpisode(ep.id)
    if (XuanZhongJuJiId.value === ep.id) XuanZhongJuJiId.value = null
    await loadProject()
    if (!XuanZhongJuJiId.value && JuJiLieBiao.value.length) XuanZhongJuJiId.value = JuJiLieBiao.value[0].id
    await loadEpisodeData()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

/* ---------------- 资产替换 ---------------- */

function openReplace(asset: RedrawAsset) {
  TiHuanMuBiao.value = asset
  TiHuanTiShiCi.value = ''
  TiHuanTuZiChanId.value = null
  TiHuanTuDiZhi.value = ''
  TiHuanKuang.value = true
}

async function onReplaceImage(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  try {
    const up = await request<{ asset_id: number; url: string }>('/canvas-studio/upload/image', {
      method: 'POST',
      body: (() => {
        const form = new FormData()
        form.append('file', file)
        return form
      })()
    })
    TiHuanTuZiChanId.value = up.asset_id
    TiHuanTuDiZhi.value = up.url
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

async function submitReplace() {
  if (!TiHuanMuBiao.value) return
  if (!TiHuanTuZiChanId.value && !TiHuanTiShiCi.value.trim()) {
    CuoWuXinXi.value = '上传替换图或填写提示词'
    return
  }
  TiHuanZhong.value = true
  try {
    await api.replaceAsset(TiHuanMuBiao.value.id, {
      prompt: TiHuanTiShiCi.value.trim() || undefined,
      image_asset_id: TiHuanTuZiChanId.value || undefined
    })
    TiHuanKuang.value = false
    await loadEpisodeData()
    flash('替换已应用')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    TiHuanZhong.value = false
  }
}

async function pickVoice(asset: RedrawAsset, e: Event) {
  const voiceId = (e.target as HTMLSelectElement).value
  try {
    await api.patchAsset(asset.id, { voice_id: voiceId })
    await loadEpisodeData()
    flash('音色已绑定')
  } catch (err) {
    CuoWuXinXi.value = errText(err)
  }
}

function openAssetForm() {
  ZiChanBiaoDan.name = ''
  ZiChanBiaoDan.description = ''
  ZiChanBiaoDanKuang.value = true
}

async function createAsset() {
  if (!DangQianJuJi.value || !ZiChanBiaoDan.name.trim()) return
  try {
    await api.createAsset(DangQianJuJi.value.id, {
      asset_type: ZiChanLeiXing.value,
      name: ZiChanBiaoDan.name.trim(),
      description: ZiChanBiaoDan.description
    })
    ZiChanBiaoDanKuang.value = false
    await loadEpisodeData()
    flash('资产已添加')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

/* ---------------- 分镜 ---------------- */

async function saveSegment(seg: RedrawSegment) {
  try {
    await api.patchSegment(seg.id, { prompt: seg.prompt })
    flash('分镜提示词已保存')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

async function moveSegment(seg: RedrawSegment, direction: 'up' | 'down') {
  try {
    await api.sortSegment(seg.id, direction)
    await loadEpisodeData()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

async function removeSegment(seg: RedrawSegment) {
  if (!confirm('删除分镜 #' + seg.sort_order + '？')) return
  try {
    await api.deleteSegment(seg.id)
    await loadEpisodeData()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

async function addSegment() {
  if (!DangQianJuJi.value) return
  try {
    await api.createSegment(DangQianJuJi.value.id, { prompt: '空白分镜，请补充画面描述' })
    await loadEpisodeData()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  }
}

function pollSegment(segmentId: number) {
  if (RenWuDingShiQi.has(segmentId)) return
  // 生成在后台跑，这里只轮询任务状态；完成后重拉分镜，拿到当前选用版本。
  const timer = setInterval(async () => {
    try {
      const st = await api.generateStatus(segmentId)
      if (['done', 'failed'].includes(st.status) && st.task_status !== 'running') {
        clearInterval(timer)
        RenWuDingShiQi.delete(segmentId)
        await Promise.all([loadEpisodeData(), loadProject()])
        if (st.status === 'done') flash('分镜重绘完成')
        else CuoWuXinXi.value = '分镜生成失败'
      }
    } catch {
      // 下一轮
    }
  }, 1500)
  RenWuDingShiQi.set(segmentId, timer)
}

async function generateSegment(seg: RedrawSegment) {
  MangLuZhuangTai.value = 'seg-' + seg.id
  CuoWuXinXi.value = ''
  try {
    const r = await api.generate(seg.id)
    flash(`已提交生成，预计 ${r.estimated_points} 积分`)
    pollSegment(seg.id)
    await loadEpisodeData()
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    MangLuZhuangTai.value = ''
  }
}

async function generateAll() {
  MangLuZhuangTai.value = 'all'
  CuoWuXinXi.value = ''
  let submitted = 0
  for (const seg of FenJingLieBiao.value.filter((s) => s.status !== 'done' && s.status !== 'generating')) {
    try {
      await api.generate(seg.id)
      pollSegment(seg.id)
      submitted++
    } catch (e) {
      CuoWuXinXi.value = errText(e)
      break
    }
  }
  await loadEpisodeData()
  MangLuZhuangTai.value = ''
  if (submitted) flash(`已提交 ${submitted} 个分镜`)
}

async function runProcess(seg: RedrawSegment, op: 'subtitle' | 'enhance') {
  MangLuZhuangTai.value = op + '-' + seg.id
  try {
    if (op === 'subtitle') await api.subtitleErase(seg.id)
    else await api.enhance(seg.id)
    await loadEpisodeData()
    flash(op === 'subtitle' ? '去字幕完成，已回写源视频' : '超清增强完成，已回写源视频')
  } catch (e) {
    CuoWuXinXi.value = errText(e)
  } finally {
    MangLuZhuangTai.value = ''
  }
}

onMounted(async () => {
  await loadAll()
})

onBeforeUnmount(() => {
  for (const timer of RenWuDingShiQi.values()) clearInterval(timer)
  RenWuDingShiQi.clear()
})
</script>

<template>
  <div class="rw" data-testid="redraw-workbench">
    <header class="rw-head">
      <NuxtLink to="/my-redraw" class="btn btn-sm btn-ghost" data-testid="redraw-back">← 返回</NuxtLink>
      <div class="rw-title">
        <b>{{ ZhuanHuiXiangMu?.name || '转绘项目' }}</b>
        <span class="muted small">{{ JuJiLieBiao.length }} 集 · {{ YiWanChengShu }}/{{ FenJingLieBiao.length }} 分镜完成</span>
      </div>
      <span class="pill">{{ redrawStatusLabel(ZhuanHuiXiangMu?.status) }}</span>
      <div class="rw-actions">
        <button class="btn btn-sm" @click="loadAll">刷新</button>
      </div>
    </header>

    <div v-if="CuoWuXinXi" class="alert alert-error">
      <span>{{ CuoWuXinXi }}</span>
      <button class="btn btn-sm btn-ghost" type="button" @click="loadAll">重试</button>
    </div>

    <nav class="rw-tabs">
      <button
        v-for="t in TABS"
        :key="t.key"
        class="rw-tab"
        :class="{ on: DangQianBiaoQian === t.key }"
        :data-testid="'redraw-tab-' + t.key"
        @click="setTab(t.key)"
      >
        {{ t.label }}
      </button>
    </nav>

    <SkeletonList v-if="JiaZaiZhong" variant="cards" :count="4" />

    <!-- 剧集 -->
    <section v-else-if="DangQianBiaoQian === 'episodes'" class="ep-layout">
      <aside class="card ep-side">
        <div class="card-head">
          <h2 class="card-title">剧集</h2>
          <span class="pill">{{ JuJiLieBiao.length }}</span>
        </div>
        <div class="ep-list">
          <button
            v-for="ep in JuJiLieBiao"
            :key="ep.id"
            class="ep-item"
            :class="{ on: ep.id === XuanZhongJuJiId }"
            data-testid="redraw-episode"
            @click="selectEpisode(ep.id)"
          >
            <b>{{ ep.name || '第 ' + ep.episode_no + ' 集' }}</b>
            <span class="muted small">{{ redrawStatusLabel(ep.status) }} · {{ ep.duration_ms ? Math.round(ep.duration_ms / 1000) + 's' : '—' }}</span>
          </button>
          <div v-if="!JuJiLieBiao.length" class="empty small">还没有剧集</div>
        </div>

        <div class="upload-box">
          <div class="label">新增剧集</div>
          <input v-model="JuJiMingCheng" class="input" placeholder="剧集名称（可选）" data-testid="episode-name" >
          <label class="file-label" data-testid="episode-file-label">
            {{ JuJiYuanPianMing || (ShangChuanZhong ? '上传中…' : '选择原片 MP4 / MOV / AVI') }}
            <input type="file" accept="video/*" hidden data-testid="episode-video" @change="onVideoPick" >
          </label>
          <button class="btn btn-primary btn-block" :disabled="MangLuZhuangTai === 'episode' || ShangChuanZhong" data-testid="episode-create" @click="createEpisode">
            {{ MangLuZhuangTai === 'episode' ? '创建中…' : '添加剧集' }}
          </button>
        </div>
      </aside>

      <div class="ep-main">
        <div v-if="!DangQianJuJi" class="card empty">左侧选择或新增一集</div>
        <template v-else>
          <div class="card">
            <div class="card-head">
              <h2 class="card-title">{{ DangQianJuJi.name || '第 ' + DangQianJuJi.episode_no + ' 集' }}</h2>
              <div class="row">
                <button class="btn btn-sm btn-primary" data-testid="episode-extract" :disabled="MangLuZhuangTai === 'extract'" @click="extractAssets">
                  {{ MangLuZhuangTai === 'extract' ? '提取中…' : '提取资产' }}
                </button>
                <button class="btn btn-sm" data-testid="episode-infer" :disabled="MangLuZhuangTai === 'infer'" @click="inferStoryboard">
                  {{ MangLuZhuangTai === 'infer' ? '反推中…' : '反推分镜' }}
                </button>
                <button class="btn btn-sm btn-ghost danger" @click="deleteEpisode(DangQianJuJi)">删除剧集</button>
              </div>
            </div>
            <video
              v-if="DangQianJuJi.source_video_url"
              :src="assetUrl(DangQianJuJi.source_video_url)"
              class="source-player"
              controls
              data-testid="episode-source-video"
            />
            <div class="flow">
              <div class="flow-step" :class="{ on: DangQianJuJi.status !== 'uploaded' }">
                <b>1</b><span>上传原片</span>
              </div>
              <div class="flow-step" :class="{ on: ZiChanLieBiao.length > 0 }">
                <b>2</b><span>提取资产</span>
              </div>
              <div class="flow-step" :class="{ on: FenJingLieBiao.length > 0 }">
                <b>3</b><span>反推分镜</span>
              </div>
              <div class="flow-step" :class="{ on: YiWanChengShu > 0 && YiWanChengShu === FenJingLieBiao.length }">
                <b>4</b><span>生成重绘</span>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h2 class="card-title">原片处理</h2>
              <span class="muted small">去字幕 / 超清增强会把结果回写到本集源视频</span>
            </div>
            <div class="row">
              <button class="btn btn-sm" :disabled="!FenJingLieBiao.length || MangLuZhuangTai === 'subtitle-' + FenJingLieBiao[0]?.id" @click="FenJingLieBiao[0] && runProcess(FenJingLieBiao[0], 'subtitle')">智能去字幕</button>
              <button class="btn btn-sm" :disabled="!FenJingLieBiao.length || MangLuZhuangTai === 'enhance-' + FenJingLieBiao[0]?.id" @click="FenJingLieBiao[0] && runProcess(FenJingLieBiao[0], 'enhance')">视频超清增强</button>
            </div>
          </div>
        </template>
      </div>
    </section>

    <!-- 资产 -->
    <section v-else-if="DangQianBiaoQian === 'assets'" class="card">
      <div class="card-head">
        <h2 class="card-title">资产替换</h2>
        <div class="row">
          <button class="btn btn-sm" data-testid="asset-add" @click="openAssetForm">新增资产</button>
          <button class="btn btn-sm" :disabled="!DangQianJuJi || MangLuZhuangTai === 'extract'" @click="extractAssets">
            {{ ZiChanLieBiao.length ? '重新提取' : '提取资产' }}
          </button>
        </div>
      </div>
      <div v-if="!DangQianJuJi" class="empty">先在剧集页选择一集</div>
      <template v-else>
        <div class="chips">
          <button v-for="t in assetTabs" :key="t.key" class="chip" :class="{ on: ZiChanLeiXing === t.key }" @click="ZiChanLeiXing = t.key">
            {{ t.label }}
          </button>
        </div>
        <div v-if="!DangQianZiChanLieBiao.length" class="empty small">还没有{{ ZiChanLeiXing === 'character' ? '角色' : ZiChanLeiXing === 'prop' ? '道具' : ZiChanLeiXing === 'scene' ? '场景' : '截帧' }}资产，点「提取资产」</div>
        <div class="asset-grid">
          <article v-for="a in DangQianZiChanLieBiao" :key="a.id" class="asset-card" data-testid="redraw-asset">
            <div class="asset-pair">
              <div class="asset-half">
                <span class="half-tag">原</span>
                <img v-if="a.image_url" :src="assetUrl(a.image_url)" alt="" >
                <div v-else class="asset-fallback">{{ a.name.slice(0, 1) }}</div>
              </div>
              <div class="asset-half">
                <span class="half-tag">替换</span>
                <img v-if="a.replace_image_url" :src="assetUrl(a.replace_image_url)" alt="" data-testid="replacement-img">
                <div v-else class="asset-fallback muted">未替换</div>
              </div>
            </div>
            <div class="asset-body">
              <div class="asset-title">
                <b>{{ a.name }}</b>
                <span class="pill">{{ redrawStatusLabel(a.status) }}</span>
              </div>
              <p class="muted small">{{ a.description || '未填写描述' }}</p>
              <select v-if="a.asset_type === 'character'" class="select" :value="a.voice_id" @change="pickVoice(a, $event)">
                <option value="">绑定音色（可选）</option>
                <option v-for="v in YinSeLieBiao" :key="v.voice_id + v.name" :value="v.voice_id">{{ v.name }} · {{ v.remark }}</option>
              </select>
              <div class="asset-actions">
                <button class="btn btn-xs btn-primary" data-testid="asset-replace" @click="openReplace(a)">替换</button>
                <button class="btn btn-xs danger" @click="api.deleteAsset(a.id).then(loadEpisodeData)">删除</button>
              </div>
            </div>
          </article>
        </div>
      </template>
    </section>

    <!-- 分镜 -->
    <section v-else class="card">
      <div class="card-head">
        <h2 class="card-title">分镜与生成</h2>
        <div class="row">
          <button class="btn btn-sm" data-testid="storyboard-infer" :disabled="!DangQianJuJi || MangLuZhuangTai === 'infer'" @click="inferStoryboard">
            {{ MangLuZhuangTai === 'infer' ? '反推中…' : '反推分镜' }}
          </button>
          <button class="btn btn-sm" @click="addSegment">插入空白分镜</button>
          <button class="btn btn-sm btn-primary" data-testid="storyboard-generate-all" :disabled="MangLuZhuangTai === 'all' || !DaiShengChengShu" @click="generateAll">
            {{ MangLuZhuangTai === 'all' ? '提交中…' : '批量生成待生成（' + DaiShengChengShu + '）' }}
          </button>
        </div>
      </div>
      <div v-if="!FenJingLieBiao.length" class="empty">还没有分镜，点「反推分镜」按原片时长切段</div>
      <div v-else class="seg-list">
        <article v-for="seg in FenJingLieBiao" :key="seg.id" class="seg-card" data-testid="segment-card">
          <div class="seg-meta">
            <b>#{{ seg.sort_order }}</b>
            <span class="muted small">{{ seg.start_ms != null ? (seg.start_ms / 1000).toFixed(1) : '?' }}s – {{ seg.end_ms != null ? (seg.end_ms / 1000).toFixed(1) : '?' }}s</span>
            <span class="pill">{{ redrawStatusLabel(seg.status) }}</span>
            <div class="seg-ops">
              <button class="btn btn-xs" @click="moveSegment(seg, 'up')">↑</button>
              <button class="btn btn-xs" @click="moveSegment(seg, 'down')">↓</button>
              <button class="btn btn-xs danger" @click="removeSegment(seg)">删除</button>
            </div>
          </div>
          <div class="seg-body">
            <div class="seg-left">
              <textarea v-model="seg.prompt" class="textarea" rows="4" data-testid="segment-prompt" />
              <div class="row">
                <button class="btn btn-xs" @click="saveSegment(seg)">保存提示词</button>
                <button class="btn btn-xs" :disabled="MangLuZhuangTai === 'subtitle-' + seg.id" @click="runProcess(seg, 'subtitle')">去字幕</button>
                <button class="btn btn-xs" :disabled="MangLuZhuangTai === 'enhance-' + seg.id" @click="runProcess(seg, 'enhance')">超清</button>
                <button class="btn btn-xs btn-primary" data-testid="segment-generate" :disabled="MangLuZhuangTai === 'seg-' + seg.id || seg.status === 'generating'" @click="generateSegment(seg)">
                  {{ seg.status === 'generating' ? '生成中…' : seg.status === 'done' ? '重新生成' : '生成分镜' }}
                </button>
              </div>
              <div class="muted small">引用资产：{{ seg.refs.length }} 个 · 模型 {{ seg.video_settings?.model_key || '默认' }}</div>
            </div>
            <div class="seg-video">
              <video v-if="seg.current_video_url" :src="assetUrl(seg.current_video_url)" controls class="seg-player" data-testid="segment-video" />
              <div v-else class="video-empty">{{ seg.status === 'generating' ? '生成中…' : '待生成' }}</div>
            </div>
          </div>
        </article>
      </div>
    </section>

    <!-- 替换弹窗 -->
    <div v-if="TiHuanKuang" class="mask" data-testid="replace-modal">
      <div class="panel">
        <h3 class="panel-title">替换「{{ TiHuanMuBiao?.name }}」</h3>
        <div class="field">
          <label class="label">替换提示词</label>
          <textarea v-model="TiHuanTiShiCi" class="textarea" rows="3" placeholder="例如：银发、白色风衣、冷峻气质，保持原角色动作" data-testid="replace-prompt" />
        </div>
        <div class="field">
          <label class="label">或上传参考图</label>
          <input type="file" accept="image/*" class="file-input" data-testid="replace-file" @change="onReplaceImage" >
          <img v-if="TiHuanTuDiZhi" :src="assetUrl(TiHuanTuDiZhi)" class="replace-preview" alt="" >
        </div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="TiHuanKuang = false">取消</button>
          <button class="btn btn-sm btn-primary" :disabled="TiHuanZhong" data-testid="replace-submit" @click="submitReplace">
            {{ TiHuanZhong ? '应用中…' : '确认替换' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 新增资产 -->
    <div v-if="ZiChanBiaoDanKuang" class="mask">
      <div class="panel">
        <h3 class="panel-title">新增{{ ZiChanLeiXing === 'character' ? '角色' : ZiChanLeiXing === 'prop' ? '道具' : ZiChanLeiXing === 'scene' ? '场景' : '截帧' }}资产</h3>
        <div class="field"><label class="label">名称</label><input v-model="ZiChanBiaoDan.name" class="input" maxlength="64" data-testid="asset-name"></div>
        <div class="field"><label class="label">描述</label><textarea v-model="ZiChanBiaoDan.description" class="textarea" rows="2" /></div>
        <div class="panel-foot">
          <button class="btn btn-sm btn-ghost" @click="ZiChanBiaoDanKuang = false">取消</button>
          <button class="btn btn-sm btn-primary" @click="createAsset">创建</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rw { max-width: 1180px; margin: 0 auto; padding: 0 0 44px; }
.rw-head { display: flex; align-items: center; gap: 14px; padding: 14px 0; flex-wrap: wrap; }
.rw-title { display: flex; flex-direction: column; gap: 2px; }
.rw-title b { font-size: 17px; }
.rw-actions { margin-left: auto; }
.rw-tabs { display: flex; gap: 6px; margin: 8px 0 16px; flex-wrap: wrap; }
.rw-tab { padding: 7px 14px; border-radius: 999px; border: 1px solid var(--border); background: var(--panel); color: var(--text-dim); cursor: pointer; font-family: inherit; font-size: 13px; }
.rw-tab.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.16); }

.ep-layout { display: flex; gap: 16px; align-items: flex-start; }
.ep-side { width: 290px; flex: 0 0 290px; }
.ep-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 14px; }
.ep-list { display: flex; flex-direction: column; gap: 6px; margin-bottom: 14px; }
.ep-item { text-align: left; padding: 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--bg-soft); color: var(--text); cursor: pointer; display: flex; flex-direction: column; gap: 3px; font-family: inherit; }
.ep-item.on { border-color: var(--brand-1); background: rgba(91,108,255,.12); }
.upload-box { display: flex; flex-direction: column; gap: 8px; border-top: 1px solid var(--border-soft); padding-top: 12px; }
.file-label { display: block; text-align: center; border: 1px dashed var(--border); border-radius: 8px; padding: 10px; font-size: 12px; color: var(--text-dim); cursor: pointer; }
.file-label:hover { border-color: var(--brand-1); }
.source-player { width: 100%; max-height: 340px; border-radius: 10px; background: #000; }
.flow { display: flex; gap: 8px; margin-top: 12px; flex-wrap: wrap; }
.flow-step { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-mute); border: 1px solid var(--border); border-radius: 999px; padding: 4px 10px; }
.flow-step b { width: 18px; height: 18px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: var(--bg-soft); font-size: 10px; }
.flow-step.on { color: #dbe2ff; border-color: rgba(91,108,255,.5); }
.flow-step.on b { background: var(--brand-1); color: #fff; }

.chips { display: flex; gap: 8px; flex-wrap: wrap; margin: 12px 0; }
.chip { padding: 6px 12px; border-radius: 999px; border: 1px solid var(--border); background: var(--bg-soft); color: var(--text-dim); font-size: 12px; cursor: pointer; font-family: inherit; }
.chip.on { border-color: var(--brand-1); color: #dbe2ff; background: rgba(91,108,255,.16); }
.asset-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.asset-card { border: 1px solid var(--border); border-radius: 10px; background: var(--bg-soft); overflow: hidden; }
.asset-pair { display: flex; height: 150px; }
.asset-half { position: relative; flex: 1; min-width: 0; background: #0c0d12; }
.asset-half + .asset-half { border-left: 1px solid var(--border); }
.asset-half img { width: 100%; height: 100%; object-fit: cover; }
.half-tag { position: absolute; left: 6px; top: 6px; font-size: 9px; background: rgba(0,0,0,.6); padding: 1px 6px; border-radius: 4px; color: #cbd5e1; }
.asset-fallback { height: 100%; display: flex; align-items: center; justify-content: center; font-size: 30px; color: #c7d2fe; }
.asset-body { padding: 10px; display: flex; flex-direction: column; gap: 6px; }
.asset-title { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.asset-actions { display: flex; gap: 6px; }
.replace-preview { margin-top: 8px; max-width: 140px; border-radius: 8px; }
.danger { color: #fca5a5; border-color: rgba(248,113,113,.4); }

.seg-list { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
.seg-card { border: 1px solid var(--border); border-radius: 10px; background: var(--bg-soft); padding: 10px 12px; }
.seg-meta { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.seg-ops { margin-left: auto; display: flex; gap: 4px; }
.seg-body { display: flex; gap: 14px; margin-top: 8px; align-items: flex-start; }
.seg-left { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.seg-video { width: 260px; flex: 0 0 260px; }
.seg-player { width: 100%; height: 146px; border-radius: 8px; background: #000; }
.video-empty { height: 146px; display: flex; align-items: center; justify-content: center; border: 1px dashed var(--border); border-radius: 8px; color: var(--text-mute); font-size: 12px; }
@media (max-width: 860px) {
  .ep-layout { flex-direction: column; }
  .ep-side { width: 100%; flex: auto; }
  .seg-body { flex-direction: column; }
  .seg-video { width: 100%; flex: auto; }
}
</style>
