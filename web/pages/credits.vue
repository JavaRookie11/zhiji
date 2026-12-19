<script setup lang="ts">
import { errText } from '~/composables/useApi'

definePageMeta({ middleware: 'auth' })

const { request } = useApi()

interface Balance {
  available_points: number
  frozen_points: number
  by_source: { gift: number; subscribe: number; purchase: number }
}

interface TxItem {
  id: number
  change_type: string
  points: number
  balance_after: number
  order_id: number | null
  task_id: number | null
  project_type: string | null
  project_id: number | null
  remark: string | null
  created_at: string | null
}

interface ExpiringItem {
  grant_id: number
  remaining_points: number
  expires_at: string | null
  source_type: string
}

const TX_TYPES = [
  { value: 'grant', label: '积分到账' },
  { value: 'freeze', label: '预扣冻结' },
  { value: 'unfreeze', label: '解冻退回' },
  { value: 'consume', label: '任务消耗' },
  { value: 'refund', label: '失败退回' },
  { value: 'expire', label: '过期清空' },
  { value: 'adjust', label: '人工调整' }
]

const TX_LABEL: Record<string, string> = {
  grant: '积分到账',
  freeze: '预扣冻结',
  unfreeze: '解冻退回',
  consume: '任务消耗',
  refund: '失败退回',
  expire: '过期清空',
  adjust: '人工调整'
}

/** 到账类再按备注细分「充值到账 / 订阅到账 / 赠送到账」（与计划 §2.6.4 的类型一致）。 */
function txLabel(t: TxItem): string {
  if (t.change_type === 'grant') {
    const remark = t.remark || ''
    if (remark.includes('订阅')) return '订阅到账'
    if (remark.includes('充值')) return '充值到账'
    if (remark.includes('赠送') || remark.includes('活动')) return '赠送到账'
  }
  return TX_LABEL[t.change_type] || t.change_type
}

const balance = ref<Balance | null>(null)
const expiring = ref<ExpiringItem[]>([])
const txItems = ref<TxItem[]>([])
const nextCursor = ref<number | null>(null)
const changeType = ref('')

const loading = ref(false)
const loadingMore = ref(false)
const errorMsg = ref('')

const hasMore = computed(() => nextCursor.value !== null)

function fmtTime(s: string | null | undefined): string {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

function fmtPoints(n: number): string {
  return n > 0 ? '+' + n : String(n)
}

async function loadBalance() {
  try {
    balance.value = await request<Balance>('/credits/balance')
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function loadExpiring() {
  try {
    const rows = await request<ExpiringItem[]>('/credits/expiring')
    expiring.value = rows || []
  } catch (e) {
    errorMsg.value = errText(e)
  }
}

async function loadTx(reset: boolean) {
  const q = new URLSearchParams()
  q.set('limit', '20')
  if (!reset && nextCursor.value != null) q.set('cursor', String(nextCursor.value))
  if (changeType.value) q.set('change_type', changeType.value)

  if (reset) loading.value = true
  else loadingMore.value = true
  try {
    const data = await request<{ items: TxItem[]; next_cursor: number | null }>('/credits/transactions?' + q.toString())
    const rows = data.items || []
    if (reset) {
      txItems.value = rows
    } else {
      const seen = new Set(txItems.value.map((i) => i.id))
      txItems.value = txItems.value.concat(rows.filter((i) => !seen.has(i.id)))
    }
    nextCursor.value = data.next_cursor == null ? null : data.next_cursor
    errorMsg.value = ''
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
    loadingMore.value = false
  }
}

function onFilterChange() {
  nextCursor.value = null
  txItems.value = []
  loadTx(true)
}

async function refreshAll() {
  errorMsg.value = ''
  await Promise.all([loadBalance(), loadExpiring(), loadTx(true)])
}

onMounted(refreshAll)
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">积分明细</h1>
        <div class="muted small">积分余额、来源分布与每一笔收支流水</div>
      </div>
      <div class="head-right">
        <button class="btn btn-sm btn-ghost" :disabled="loading" @click="refreshAll">
          {{ loading ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <div class="msg" data-testid="credits-msg">
      <span v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</span>
      <span v-else class="muted small">
        {{ loading ? '加载中…' : '共 ' + txItems.length + ' 条流水' }}
      </span>
    </div>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />积分余额</h2>
        <span class="card-sub">可用积分可直接消费，冻结积分在任务结算后释放</span>
      </div>

      <div class="bal-row">
        <div class="bal-box">
          <span class="muted small">可用积分</span>
          <b class="bal-num" data-testid="balance-available">{{ balance ? balance.available_points : '—' }}</b>
        </div>
        <div class="bal-box">
          <span class="muted small">冻结积分</span>
          <b class="bal-num frozen" data-testid="balance-frozen">{{ balance ? balance.frozen_points : '—' }}</b>
        </div>
      </div>

      <hr class="sep">

      <div class="src-row">
        <div class="src-box">
          <span class="muted small">赠送</span>
          <b class="src-num" data-testid="source-gift">{{ balance ? balance.by_source.gift : '—' }}</b>
        </div>
        <div class="src-box">
          <span class="muted small">订阅</span>
          <b class="src-num" data-testid="source-subscribe">{{ balance ? balance.by_source.subscribe : '—' }}</b>
        </div>
        <div class="src-box">
          <span class="muted small">充值</span>
          <b class="src-num" data-testid="source-purchase">{{ balance ? balance.by_source.purchase : '—' }}</b>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />即将过期</h2>
        <span class="card-sub">30 天内到期的积分批次</span>
      </div>

      <div v-if="!expiring.length" class="empty">近期没有即将过期的积分</div>
      <ul v-else class="exp-list">
        <li v-for="e in expiring" :key="e.grant_id" class="exp-item" data-testid="expiring-item">
          <span class="exp-num">{{ e.remaining_points }}</span>
          <span class="exp-text">积分将在 <b>{{ fmtTime(e.expires_at) }}</b> 前过期</span>
          <span class="pill pill-brand">{{ e.source_type }}</span>
        </li>
      </ul>
    </section>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />积分流水</h2>
        <div class="head-right">
          <select v-model="changeType" class="select type-select" data-testid="tx-filter" @change="onFilterChange">
            <option value="">全部</option>
            <option v-for="t in TX_TYPES" :key="t.value" :value="t.value">{{ t.label }}</option>
          </select>
        </div>
      </div>

      <SkeletonList v-if="loading" variant="rows" :count="5" />
      <EmptyState
        v-else-if="!txItems.length"
        icon="◎"
        title="还没有积分流水"
        desc="充值或发起一次生成后，积分的每一笔变动都会记在这里。"
      >
        <NuxtLink to="/packages" class="btn btn-sm btn-primary">去充值</NuxtLink>
      </EmptyState>

      <table v-else class="tbl">
        <thead>
          <tr>
            <th>类型</th>
            <th>积分</th>
            <th>变动后余额</th>
            <th>说明</th>
            <th>关联</th>
            <th>时间</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in txItems" :key="t.id" class="tx-row" data-testid="tx-row">
            <td>
              <span class="pill" :class="'pill-' + t.change_type">{{ txLabel(t) }}</span>
            </td>
            <td class="mono" :class="t.points >= 0 ? 'pos' : 'neg'">{{ fmtPoints(t.points) }}</td>
            <td class="mono">{{ t.balance_after }}</td>
            <td class="muted">{{ t.remark || '—' }}</td>
            <td class="muted small">
              <span v-if="t.order_id" class="mono">订单 #{{ t.order_id }}</span>
              <span v-else-if="t.task_id" class="mono">任务 #{{ t.task_id }}</span>
              <span v-else>—</span>
            </td>
            <td class="mono muted">{{ fmtTime(t.created_at) }}</td>
          </tr>
        </tbody>
      </table>

      <div class="more">
        <button
          v-if="hasMore"
          class="btn btn-sm"
          data-testid="tx-more"
          :disabled="loadingMore"
          @click="loadTx(false)"
        >
          {{ loadingMore ? '加载中…' : '加载更多' }}
        </button>
        <span v-else class="mute-2 small">已加载完</span>
      </div>
    </section>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.page-title { font-size: 18px; font-weight: 700; margin: 0; }
.head-right { display: flex; align-items: center; gap: 12px; }
.type-select { width: 160px; }

.msg { min-height: 20px; }
.msg .alert { margin-bottom: 0; }

.bal-row { display: flex; gap: 14px; flex-wrap: wrap; }
.bal-box {
  flex: 1 1 180px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 16px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}
.bal-num {
  font-size: 26px;
  font-weight: 700;
  background: var(--grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.bal-num.frozen {
  background: none;
  -webkit-text-fill-color: var(--text-dim);
  color: var(--text-dim);
}

.src-row { display: flex; gap: 12px; flex-wrap: wrap; }
.src-box {
  flex: 1 1 140px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
}
.src-num { font-size: 18px; font-weight: 600; }

.exp-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.exp-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
  flex-wrap: wrap;
}
.exp-num { font-size: 16px; font-weight: 700; color: var(--warn); }
.exp-text { flex: 1; min-width: 0; }

.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
.tbl th {
  text-align: left;
  color: var(--text-mute);
  font-weight: 500;
  font-size: 12px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
.tbl td {
  padding: 9px 10px;
  border-bottom: 1px solid var(--border-soft);
  vertical-align: top;
}
.pos { color: var(--ok); }
.neg { color: var(--danger); }

.pill-grant { color: #6ee7b7; border-color: rgba(52, 211, 153, .35); background: rgba(52, 211, 153, .1); }
.pill-freeze { color: #fcd34d; border-color: rgba(251, 191, 36, .35); background: rgba(251, 191, 36, .1); }
.pill-unfreeze { color: #c7d2fe; border-color: rgba(91, 108, 255, .4); background: rgba(91, 108, 255, .14); }
.pill-consume { color: #fca5a5; border-color: rgba(248, 113, 113, .35); background: rgba(248, 113, 113, .1); }
.pill-refund { color: #93c5fd; border-color: rgba(96, 165, 250, .35); background: rgba(96, 165, 250, .1); }
.pill-adjust { color: var(--text-mute); }

.more { display: flex; justify-content: center; padding-top: 12px; }
</style>
