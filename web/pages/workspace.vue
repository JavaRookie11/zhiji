<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { relativeTime } from '~/composables/useCanvas'

definePageMeta({ middleware: 'auth' })

const { request } = useApi()
const { user } = useAuth()
const canvasApi = useCanvasApi()
const dramaApi = useDramaApi()
const redrawApi = useRedrawApi()

const available = ref(0)
const frozen = ref(0)
const txItems = ref<any[]>([])
const loading = ref(true)
const errorMsg = ref('')
const greeting = ref('你好')
const toolsOpen = ref(false)

interface RecentItem {
  key: string
  kind: 'canvas' | 'drama' | 'redraw'
  kindLabel: string
  name: string
  time: string | null
  to: string
}
const recentProjects = ref<RecentItem[]>([])
const recentTasks = ref<any[]>([])

const TX_LABEL: Record<string, string> = {
  grant: '充值到账',
  freeze: '预扣冻结',
  unfreeze: '解冻退回',
  consume: '消费扣除',
  refund: '退款',
  expire: '过期清空'
}

const TASK_LABEL: Record<string, string> = {
  queued: '排队中',
  pending: '排队中',
  running: '生成中',
  succeeded: '已完成',
  failed: '失败',
  canceled: '已取消'
}

const ENTRIES = [
  {
    to: '/my-images',
    title: '我的图片',
    desc: '文生图 / 参考图，生成记录可查可下载',
    path: 'M4 5h16v14H4z M8.5 11a1.8 1.8 0 100-3.6 1.8 1.8 0 000 3.6z M4 17l5-5 4 4 3-3 4 4'
  },
  {
    to: '/my-videos',
    title: '我的视频',
    desc: '文生视频 / 首帧图，生成记录管理',
    path: 'M4 6h11v12H4z M15 10.5l5-3v9l-5-3z'
  },
  {
    to: '/my-canvas',
    title: '我的画布',
    desc: '节点式创作，把文本、图片、视频串成流程',
    path: 'M4 4h6v6H4z M14 14h6v6h-6z M10 7h4v10h-4 M7 10v4h3'
  },
  {
    to: '/my-dramas',
    title: '一键成片',
    desc: '剧本 → 分镜 → 逐镜生成 → 导出成片',
    path: 'M4 4h16v16H4z M4 9h16 M4 15h16 M9 4v5 M15 4v5 M9 15v5 M15 15v5'
  },
  {
    to: '/my-redraw',
    title: '我的转绘',
    desc: '原片换角色换场景，重绘整部短剧',
    path: 'M11 3l1.7 4.3L17 9l-4.3 1.7L11 15l-1.7-4.3L5 9l4.3-1.7z M18 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z'
  }
]

const continueItem = computed(() => recentProjects.value[0] || null)

function taskLabel(status: string) {
  return TASK_LABEL[status] || status
}

function fmtTime(v: string | null) {
  if (!v) return ''
  return String(v).replace('T', ' ').slice(0, 19)
}

/** 把三类项目统一成「最近项目」列表，按更新时间倒序取前 6 个。 */
function buildRecent(canvas: any, drama: any, redraw: any): RecentItem[] {
  const items: RecentItem[] = []
  for (const p of canvas?.items || []) {
    if (!p.last_canvas_id) continue
    items.push({
      key: 'canvas-' + p.id,
      kind: 'canvas',
      kindLabel: '画布',
      name: p.name,
      time: p.last_edited_at,
      to: `/my-canvas/${p.id}/canvas/${p.last_canvas_id}`
    })
  }
  for (const p of drama?.items || []) {
    items.push({
      key: 'drama-' + p.id,
      kind: 'drama',
      kindLabel: '一键成片',
      name: p.name,
      time: p.updated_at,
      to: '/drama/' + p.id
    })
  }
  for (const p of redraw?.items || []) {
    items.push({
      key: 'redraw-' + p.id,
      kind: 'redraw',
      kindLabel: '转绘',
      name: p.name,
      time: p.updated_at,
      to: '/my-redraw/' + p.id
    })
  }
  const ts = (v: string | null) => (v ? new Date(v).getTime() || 0 : 0)
  return items.sort((a, b) => ts(b.time) - ts(a.time)).slice(0, 6)
}

async function refreshAll() {
  loading.value = true
  errorMsg.value = ''
  try {
    const [b, t, canvas, drama, redraw, tasks] = await Promise.all([
      request<any>('/credits/balance'),
      request<any>('/credits/transactions?limit=20'),
      // 三个项目域和任务列表属于「锦上添花」，单独失败不拖垮首页
      canvasApi.listProjects({ sort: 'last_edited', order: 'desc', page: 1, page_size: 6 }).catch(() => null),
      dramaApi.listProjects().catch(() => null),
      redrawApi.projects({ page: 1, page_size: 6 }).catch(() => null),
      request<any>('/tasks?limit=6').catch(() => null)
    ])
    available.value = b.available_points
    frozen.value = b.frozen_points
    txItems.value = t.items || []
    recentProjects.value = buildRecent(canvas, drama, redraw)
    recentTasks.value = tasks?.items || []
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  const h = new Date().getHours()
  greeting.value = h < 6 ? '夜深了' : h < 12 ? '早上好' : h < 18 ? '下午好' : '晚上好'
  refreshAll()
})
</script>

<template>
  <div class="page">
    <header class="ws-head">
      <div>
        <h1 class="ws-title">{{ greeting }}，{{ user?.nickname || '创作者' }}</h1>
        <div class="muted small">从下面任一入口开始，或接着上次没做完的那一稿继续。</div>
      </div>
      <div class="ws-actions">
        <button class="btn btn-sm" :disabled="loading" @click="refreshAll">
          {{ loading ? '刷新中…' : '刷新' }}
        </button>
        <NuxtLink to="/packages" class="btn btn-sm btn-primary">充值 / 订阅</NuxtLink>
      </div>
    </header>

    <ErrorState v-if="errorMsg" :message="errorMsg" @retry="refreshAll" />

    <section class="ws-top">
      <div class="card points-card">
        <div class="points-row">
          <div class="points-item">
            <span class="muted small">可用积分</span>
            <b class="balance-num">{{ available }}</b>
          </div>
          <div class="points-item">
            <span class="muted small">冻结积分</span>
            <b class="balance-num dim">{{ frozen }}</b>
          </div>
        </div>
        <div class="points-foot">
          <NuxtLink to="/credits">积分明细</NuxtLink>
          <NuxtLink to="/packages">充值 / 订阅</NuxtLink>
        </div>
      </div>

      <div class="card continue-card">
        <div class="card-head">
          <h2 class="card-title"><span class="dot" />继续上次创作</h2>
          <span v-if="continueItem" class="card-sub">{{ relativeTime(continueItem.time) }}</span>
        </div>
        <template v-if="continueItem">
          <div class="continue-name" :title="continueItem.name">{{ continueItem.name }}</div>
          <div class="muted small">{{ continueItem.kindLabel }}</div>
          <NuxtLink :to="continueItem.to" class="btn btn-sm btn-primary continue-btn">继续创作</NuxtLink>
        </template>
        <template v-else>
          <div class="muted small">还没有进行中的项目。选一个入口开始第一次创作。</div>
        </template>
      </div>
    </section>

    <section class="entry-grid">
      <NuxtLink v-for="e in ENTRIES" :key="e.to" :to="e.to" class="entry-card">
        <span class="entry-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
            <path :d="e.path" />
          </svg>
        </span>
        <span class="entry-body">
          <span class="entry-title">{{ e.title }}</span>
          <span class="entry-desc">{{ e.desc }}</span>
        </span>
      </NuxtLink>
    </section>

    <section class="ws-two">
      <div class="card">
        <div class="card-head">
          <h2 class="card-title"><span class="dot" />最近项目</h2>
          <span class="card-sub">画布 / 一键成片 / 转绘</span>
        </div>
        <SkeletonList v-if="loading" variant="rows" :count="4" />
        <EmptyState
          v-else-if="!recentProjects.length"
          icon="▧"
          title="还没有项目"
          desc="新建一个画布项目，用节点把文本、图片、视频串起来。"
        >
          <NuxtLink to="/my-canvas" class="btn btn-sm btn-primary">去新建画布项目</NuxtLink>
        </EmptyState>
        <ul v-else class="recent-list">
          <li v-for="p in recentProjects" :key="p.key" class="recent-row">
            <span class="pill">{{ p.kindLabel }}</span>
            <NuxtLink :to="p.to" class="recent-name" :title="p.name">{{ p.name }}</NuxtLink>
            <span class="mute-2 small recent-time">{{ relativeTime(p.time) }}</span>
          </li>
        </ul>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title"><span class="dot" />最近任务</h2>
          <span class="card-sub">最近 6 条生成任务</span>
        </div>
        <SkeletonList v-if="loading" variant="rows" :count="4" />
        <EmptyState
          v-else-if="!recentTasks.length"
          icon="○"
          title="还没有生成任务"
          desc="去我的图片或我的视频发起第一次生成，任务会出现在这里。"
        >
          <NuxtLink to="/my-images" class="btn btn-sm btn-primary">去生成图片</NuxtLink>
        </EmptyState>
        <ul v-else class="recent-list">
          <li v-for="t in recentTasks" :key="t.task_no" class="recent-row">
            <span class="pill" :class="'st-' + t.status">{{ taskLabel(t.status) }}</span>
            <span class="recent-name" :title="t.capability || t.biz_type">{{ t.capability || t.biz_type }}</span>
            <span class="mute-2 small recent-time">{{ relativeTime(t.created_at) }}</span>
          </li>
        </ul>
      </div>
    </section>

    <section class="card tx-card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />积分流水</h2>
        <NuxtLink to="/credits" class="card-sub">查看全部 →</NuxtLink>
      </div>
      <SkeletonList v-if="loading" variant="rows" :count="4" />
      <EmptyState
        v-else-if="!txItems.length"
        icon="◎"
        title="暂无积分流水"
        desc="充值或发起一次生成后，积分的每一笔变动都会记在这里。"
      >
        <NuxtLink to="/packages" class="btn btn-sm btn-primary">去充值</NuxtLink>
      </EmptyState>
      <div v-else class="table-wrap">
        <table class="tx-table">
          <thead>
            <tr>
              <th>类型</th>
              <th>积分</th>
              <th>余额</th>
              <th>说明</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in txItems" :key="t.id">
              <td><span class="pill">{{ TX_LABEL[t.change_type] || t.change_type }}</span></td>
              <td :class="t.points >= 0 ? 'pos' : 'neg'">{{ t.points > 0 ? '+' : '' }}{{ t.points }}</td>
              <td class="muted">{{ t.balance_after }}</td>
              <td class="muted small">{{ t.remark }}</td>
              <td class="mute-2 small mono">{{ fmtTime(t.created_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card tools-card">
      <button type="button" class="tools-toggle" :aria-expanded="toolsOpen ? 'true' : 'false'" @click="toolsOpen = !toolsOpen">
        <span class="card-title"><span class="dot" />快捷工具：充值 / 生图</span>
        <span class="card-sub">{{ toolsOpen ? '收起' : '展开' }}</span>
      </button>
      <div v-show="toolsOpen" class="tools-body">
        <RechargePanel @paid="refreshAll" />
        <ImageStudioPanel @done="refreshAll" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.ws-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.ws-title { font-size: 22px; font-weight: 700; margin: 0 0 4px; }
.ws-actions { display: flex; align-items: center; gap: 10px; }

.ws-top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
  gap: 16px;
  margin-bottom: 16px;
}
.points-card { display: flex; flex-direction: column; justify-content: space-between; gap: 14px; }
.points-row { display: flex; gap: 28px; flex-wrap: wrap; }
.points-item { display: flex; flex-direction: column; gap: 2px; }
.balance-num {
  font-size: 26px;
  line-height: 1.2;
  background: var(--grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.balance-num.dim { background: none; color: var(--text); }
.points-foot { display: flex; gap: 16px; font-size: 13px; }

.continue-card { display: flex; flex-direction: column; }
.continue-name {
  font-size: 16px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.continue-btn { align-self: flex-start; margin-top: 12px; }

.entry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.entry-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--panel);
  color: var(--text);
  text-decoration: none;
  transition: border-color .15s ease, transform .12s ease;
}
.entry-card:hover { border-color: var(--brand-1); transform: translateY(-2px); text-decoration: none; }
.entry-icon {
  flex: none;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: rgba(91, 108, 255, .14);
  color: #a5b4fc;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.entry-icon svg { width: 18px; height: 18px; }
.entry-body { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.entry-title { font-size: 14px; font-weight: 600; }
.entry-desc { font-size: 12px; color: var(--text-dim); line-height: 1.5; }

.ws-two {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}
.recent-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.recent-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 0;
  border-bottom: 1px solid var(--border-soft);
}
.recent-row:last-child { border-bottom: 0; }
.recent-name {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.recent-time { flex: none; }
.pill.st-succeeded { color: #6ee7b7; border-color: rgba(52, 211, 153, .35); }
.pill.st-failed { color: #fca5a5; border-color: rgba(248, 113, 113, .35); }
.pill.st-running, .pill.st-queued, .pill.st-pending { color: #c7d2fe; border-color: rgba(91, 108, 255, .4); }

.tx-card { margin-bottom: 16px; }
.table-wrap { overflow-x: auto; }
.tx-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.tx-table th {
  text-align: left;
  color: var(--text-mute);
  font-weight: 500;
  font-size: 12px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
.tx-table td { padding: 8px 10px; border-bottom: 1px solid var(--border-soft); }
.pos { color: var(--ok); }
.neg { color: var(--danger); }

.tools-card { padding: 14px 20px; }
.tools-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: transparent;
  border: 0;
  padding: 4px 0;
  color: var(--text);
  font-family: inherit;
  cursor: pointer;
  text-align: left;
}
.tools-body { margin-top: 14px; display: flex; flex-direction: column; gap: 16px; }

@media (max-width: 860px) {
  .ws-top { grid-template-columns: 1fr; }
  .ws-title { font-size: 19px; }
}
</style>
