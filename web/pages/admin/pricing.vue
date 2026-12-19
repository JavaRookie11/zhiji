<template>
  <div>
    <AdminRoleNotice />

    <div v-if="errorMsg" class="alert alert-error">
      <span>{{ errorMsg }}</span>
      <button v-if="!pricingList.length" class="btn btn-sm btn-ghost" type="button" @click="loadPricing">重试</button>
    </div>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />计价管理</h2>
        <div class="head-actions">
          <button class="btn btn-sm" :disabled="loading" @click="loadPricing">
            {{ loading ? '加载中…' : '刷新' }}
          </button>
          <button v-if="canWrite" class="btn btn-sm btn-primary" @click="openCreatePricing">新建计价</button>
        </div>
      </div>

      <div class="filters">
        <div class="filter">
          <label class="label">模型筛选</label>
          <select v-model="modelFilter" class="select">
            <option value="">全部模型</option>
            <option v-for="m in models" :key="m.id" :value="String(m.id)">{{ m.display_name || m.model_key }}</option>
          </select>
        </div>
        <div class="filter-stat mute-2 small">
          共 {{ pricingList.length }} 条计价规则
        </div>
      </div>

      <SkeletonList v-if="loading && !pricingList.length" variant="rows" :count="5" />
      <EmptyState
        v-else-if="!pricingList.length"
        icon="◍"
        title="暂无计价规则"
        desc="给模型建一条计价规则，前台才能预估并扣积分。"
      >
        <button v-if="canWrite" class="btn btn-sm btn-primary" type="button" @click="openCreatePricing">新建计价</button>
      </EmptyState>

      <table v-else class="tbl">
        <thead>
          <tr>
            <th>ID</th>
            <th>模型</th>
            <th>计费模式</th>
            <th>单价积分</th>
            <th>最低积分</th>
            <th>最高积分</th>
            <th>取整</th>
            <th>成本(分)</th>
            <th>生效时间</th>
            <th>失效时间</th>
            <th>状态</th>
            <th class="col-act">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in pricingList" :key="p.id">
            <td class="mono">{{ p.id }}</td>
            <td>
              <div>{{ modelLabel(p.model_id) }}</div>
              <div class="mute-2 mono small">#{{ p.model_id }}</div>
            </td>
            <td class="small">{{ p.billing_mode || '—' }}</td>
            <td class="mono">{{ p.unit_points === null ? '—' : p.unit_points }}</td>
            <td class="mono">{{ p.min_points === null ? '—' : p.min_points }}</td>
            <td class="mono">{{ p.max_points === null ? '无上限' : p.max_points }}</td>
            <td class="small">{{ p.rounding || '—' }}</td>
            <td class="mono">{{ p.cost_fen === null ? '—' : p.cost_fen }}</td>
            <td class="mono small mute-2">{{ fmtTime(p.effective_from) }}</td>
            <td class="mono small mute-2">{{ fmtTime(p.effective_to) }}</td>
            <td>
              <span class="pill" :class="p.status === 1 ? 'pill-ok' : 'pill-off'">
                {{ p.status === 1 ? '生效中' : '已停用' }}
              </span>
            </td>
            <td class="col-act">
              <div class="row-actions">
                <button v-if="canWrite" class="btn btn-sm" @click="openEditPricing(p)">改价</button>
                <button class="btn btn-sm btn-ghost" @click="openHistory(p)">变更历史</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 新建 / 改价弹窗 -->
    <AdminModal
      :open="pricingModal"
      :busy="pricingSaving"
      :title="pricingMode === 'create' ? '新建计价' : '改价'"
      width="620px"
      @close="closePricingModal"
    >
      <div v-if="pricingFormError" class="alert alert-error">{{ pricingFormError }}</div>

      <div class="field">
        <label class="label">模型 *</label>
        <select v-if="pricingMode === 'create'" v-model="pricingForm.model_id" class="select">
          <option value="">请选择模型</option>
          <option v-for="m in models" :key="m.id" :value="String(m.id)">
            {{ m.display_name || m.model_key }}（{{ m.model_key }}）
          </option>
        </select>
        <input v-else class="input mono" type="text" :value="modelLabel(pricingForm.model_id)" disabled />
      </div>

      <div class="row">
        <div class="field">
          <label class="label">计费模式</label>
          <input v-model="pricingForm.billing_mode" class="input mono" type="text" list="billing-mode-options" />
          <datalist id="billing-mode-options">
            <option v-for="b in billingModeOptions" :key="b" :value="b" />
          </datalist>
        </div>
        <div class="field">
          <label class="label">取整方式</label>
          <input v-model="pricingForm.rounding" class="input mono" type="text" placeholder="ceil / floor / round" />
        </div>
      </div>

      <div class="row">
        <div class="field">
          <label class="label">单价积分 unit_points</label>
          <input v-model="pricingForm.unit_points" class="input mono" type="number" min="0" />
        </div>
        <div class="field">
          <label class="label">最低积分 min_points</label>
          <input v-model="pricingForm.min_points" class="input mono" type="number" min="0" />
        </div>
        <div class="field">
          <label class="label">最高积分 max_points</label>
          <input
            v-model="pricingForm.max_points"
            class="input mono"
            type="number"
            min="0"
            :placeholder="pricingMode === 'create' ? '留空 = 无上限' : '留空 = 无上限（保存后清空上限）'"
          />
        </div>
      </div>

      <div class="row">
        <div class="field">
          <label class="label">成本 cost_fen（分）</label>
          <input v-model="pricingForm.cost_fen" class="input mono" type="number" min="0" />
        </div>
        <div class="field">
          <label class="label">状态 status</label>
          <select v-model="pricingForm.status" class="select">
            <option :value="1">1 · 生效中</option>
            <option :value="0">0 · 已停用</option>
          </select>
        </div>
      </div>

      <AdminJsonField
        ref="formulaRef"
        v-model="pricingForm.formula_json"
        label="formula（JSON 对象）"
        :rows="7"
        hint="计费公式，如 {&quot;quantity&quot;: &quot;duration&quot;, &quot;default_factor&quot;: 1}"
      />

      <AdminJsonField
        ref="costFormulaRef"
        v-model="pricingForm.cost_formula_json"
        label="cost_formula（JSON 对象，可选）"
        :rows="5"
        :hint="pricingMode === 'create' ? '留空表示不设置；填 {} 可清空为空对象' : '留空表示清空该公式；填 {} 设为空对象'"
      />

      <div class="row">
        <div class="field">
          <label class="label">生效时间 effective_from</label>
          <input v-model="pricingForm.effective_from" class="input mono" type="datetime-local" />
        </div>
        <div class="field">
          <label class="label">失效时间 effective_to</label>
          <input v-model="pricingForm.effective_to" class="input mono" type="datetime-local" />
        </div>
      </div>
      <div class="mute-2 small date-hint">
        留空 = {{ pricingMode === 'create' ? '不设置' : '清空' }}；按本地时间提交（如 2030-01-01T12:30），后端按 ISO 8601 解析。
      </div>

      <div class="field">
        <label class="label">改价原因 reason *</label>
        <textarea
          v-model="pricingForm.reason"
          class="textarea"
          rows="3"
          placeholder="必填：将写入计价变更历史与审计日志"
        />
      </div>

      <template #footer>
        <button class="btn" :disabled="pricingSaving" @click="closePricingModal">取消</button>
        <button class="btn btn-primary" :disabled="pricingSaving" @click="submitPricing">
          {{ pricingSaving ? '提交中…' : (pricingMode === 'create' ? '创建' : '确认改价') }}
        </button>
      </template>
    </AdminModal>

    <!-- 变更历史 -->
    <AdminModal :open="historyModal" title="计价变更历史" width="760px" @close="historyModal = false">
      <div v-if="historyError" class="alert alert-error">{{ historyError }}</div>
      <SkeletonList v-if="historyLoading" variant="rows" :count="3" />
      <EmptyState v-else-if="!historyRows.length" icon="◌" title="暂无变更记录" desc="这条计价规则还没有被改过价。" />

      <div v-else class="history-list">
        <div v-for="row in historyRows" :key="row.id" class="history-item">
          <div class="history-head">
            <span class="pill pill-brand">{{ isCreateRow(row) ? '新建' : '改价' }}</span>
            <span class="mono small mute-2">{{ fmtTime(row.created_at) }}</span>
            <span class="small mute-2">操作人 ID：{{ row.operator_id === null ? '—' : row.operator_id }}</span>
          </div>

          <div class="reason small">
            原因：<span>{{ row.reason || '（未填写）' }}</span>
          </div>

          <table class="tbl inner diff">
            <thead>
              <tr>
                <th>字段</th>
                <th>变更前</th>
                <th>变更后</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in diffOf(row)" :key="d.key">
                <td class="small">{{ d.label }}</td>
                <td class="mono small old">{{ fmtValue(d.old) }}</td>
                <td class="mono small now">{{ fmtValue(d.now) }}</td>
              </tr>
              <tr v-if="!diffOf(row).length">
                <td colspan="3" class="empty">无字段变化</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </AdminModal>
  </div>
</template>

<script setup lang="ts">
import { useAdminApi, adminErrText } from '~/composables/useAdminApi'

definePageMeta({ layout: 'admin', middleware: ['admin'] })

interface AdminModelLite {
  id: number
  model_key: string
  display_name: string | null
}

interface AdminPricing {
  id: number
  model_id: number
  billing_mode: string | null
  unit_points: number | null
  min_points: number | null
  max_points: number | null
  rounding: string | null
  formula: Record<string, any> | null
  cost_fen: number | null
  cost_formula: Record<string, any> | null
  effective_from: string | null
  effective_to: string | null
  status: number
}

interface PricingHistoryRow {
  id: number
  before: Record<string, any>
  after: Record<string, any>
  operator_id: number | null
  reason: string | null
  created_at: string | null
}

interface DiffField {
  key: string
  label: string
  old: any
  now: any
}

const FIELD_LABELS: Record<string, string> = {
  billing_mode: '计费模式',
  unit_points: '单价积分',
  min_points: '最低积分',
  max_points: '最高积分',
  rounding: '取整方式',
  formula: '计费公式',
  cost_fen: '成本(分)',
  cost_formula: '成本公式',
  status: '状态',
  effective_from: '生效时间',
  effective_to: '失效时间'
}

const { request, canWrite } = useAdminApi()

const models = ref<AdminModelLite[]>([])
const pricingList = ref<AdminPricing[]>([])
const loading = ref(false)
const errorMsg = ref('')
const { toast } = useToast()
const modelFilter = ref('')

/** 计费模式下拉：来自已有计价数据，不写死 */
const billingModeOptions = computed(() => {
  const set = new Set<string>()
  pricingList.value.forEach((p) => {
    if (p.billing_mode) set.add(p.billing_mode)
  })
  return Array.from(set).sort()
})

function modelLabel(modelId: number): string {
  const m = models.value.find((x) => x.id === modelId)
  if (!m) return '模型 #' + modelId
  return m.display_name || m.model_key
}

function fmtTime(v: string | null): string {
  if (!v) return '—'
  return String(v).replace('T', ' ').slice(0, 19)
}

function fmtValue(v: any): string {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

async function loadModels() {
  try {
    const data = await request<AdminModelLite[]>('/admin/models')
    models.value = Array.isArray(data) ? data : []
  } catch (e) {
    errorMsg.value = adminErrText(e)
  }
}

async function loadPricing() {
  loading.value = true
  errorMsg.value = ''
  try {
    const path = modelFilter.value
      ? '/admin/model-pricing?model_id=' + modelFilter.value
      : '/admin/model-pricing'
    const data = await request<AdminPricing[]>(path)
    pricingList.value = Array.isArray(data) ? data : []
  } catch (e) {
    errorMsg.value = adminErrText(e)
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await loadModels()
  await loadPricing()
})

watch(modelFilter, () => {
  loadPricing()
})

/* ------------------------------ 新建 / 改价 ------------------------------ */

const pricingModal = ref(false)
const pricingMode = ref<'create' | 'edit'>('create')
const pricingSaving = ref(false)
const pricingFormError = ref('')
const formulaRef = ref<any>(null)
const costFormulaRef = ref<any>(null)

const pricingForm = reactive<{
  id: number
  model_id: string
  billing_mode: string
  rounding: string
  unit_points: number
  min_points: number
  max_points: string | number
  cost_fen: number
  formula_json: string
  cost_formula_json: string
  effective_from: string
  effective_to: string
  status: number
  reason: string
}>({
  id: 0,
  model_id: '',
  billing_mode: '',
  rounding: '',
  unit_points: 1,
  min_points: 1,
  max_points: '',
  cost_fen: 0,
  formula_json: '{}',
  cost_formula_json: '',
  effective_from: '',
  effective_to: '',
  status: 1,
  reason: ''
})

/** 后端 ISO 时间 -> datetime-local 输入值（YYYY-MM-DDTHH:mm） */
function toDatetimeLocal(v: string | null): string {
  if (!v) return ''
  const s = String(v).trim()
  if (!s) return ''
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(s)
  if (!hasZone) {
    const m = s.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/)
    if (m) return m[1] + 'T' + m[2]
  }
  const d = new Date(s)
  if (isNaN(d.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    d.getFullYear() +
    '-' +
    pad(d.getMonth() + 1) +
    '-' +
    pad(d.getDate()) +
    'T' +
    pad(d.getHours()) +
    ':' +
    pad(d.getMinutes())
  )
}

function resetPricingForm() {
  pricingFormError.value = ''
  pricingForm.id = 0
  pricingForm.model_id = ''
  pricingForm.billing_mode = ''
  pricingForm.rounding = ''
  pricingForm.unit_points = 1
  pricingForm.min_points = 1
  pricingForm.max_points = ''
  pricingForm.cost_fen = 0
  pricingForm.formula_json = '{}'
  pricingForm.cost_formula_json = ''
  pricingForm.effective_from = ''
  pricingForm.effective_to = ''
  pricingForm.status = 1
  pricingForm.reason = ''
}

function openCreatePricing() {
  pricingMode.value = 'create'
  resetPricingForm()
  if (modelFilter.value) pricingForm.model_id = modelFilter.value
  pricingModal.value = true
}

function openEditPricing(p: AdminPricing) {
  pricingMode.value = 'edit'
  pricingFormError.value = ''
  pricingForm.id = p.id
  pricingForm.model_id = String(p.model_id)
  pricingForm.billing_mode = p.billing_mode || ''
  pricingForm.rounding = p.rounding || ''
  pricingForm.unit_points = p.unit_points === null ? 1 : p.unit_points
  pricingForm.min_points = p.min_points === null ? 1 : p.min_points
  pricingForm.max_points = p.max_points === null ? '' : p.max_points
  pricingForm.cost_fen = p.cost_fen === null ? 0 : p.cost_fen
  pricingForm.formula_json = JSON.stringify(p.formula || {}, null, 2)
  pricingForm.cost_formula_json = p.cost_formula ? JSON.stringify(p.cost_formula, null, 2) : ''
  pricingForm.effective_from = toDatetimeLocal(p.effective_from)
  pricingForm.effective_to = toDatetimeLocal(p.effective_to)
  pricingForm.status = p.status
  pricingForm.reason = ''
  pricingModal.value = true
}

function closePricingModal() {
  if (pricingSaving.value) return
  pricingModal.value = false
  pricingFormError.value = ''
}

async function submitPricing() {
  pricingFormError.value = ''

  if (!pricingForm.reason.trim()) {
    pricingFormError.value = '请填写改价原因（reason），该原因会写入变更历史与审计日志'
    return
  }
  if (pricingMode.value === 'create' && !pricingForm.model_id) {
    pricingFormError.value = '请选择模型'
    return
  }

  const formulaParsed = formulaRef.value ? formulaRef.value.parse() : { ok: true, value: {} }
  if (!formulaParsed.ok) {
    pricingFormError.value = 'formula 必须是合法的 JSON 对象'
    return
  }
  const formula = formulaParsed.value || {}

  let costFormula: Record<string, any> | undefined
  if (pricingForm.cost_formula_json.trim()) {
    const costParsed = costFormulaRef.value ? costFormulaRef.value.parse() : { ok: false }
    if (!costParsed.ok) {
      pricingFormError.value = 'cost_formula 必须是合法的 JSON 对象'
      return
    }
    costFormula = costParsed.value || {}
  }

  const billingMode = pricingForm.billing_mode.trim()
  const rounding = pricingForm.rounding.trim()

  const body: Record<string, any> = {
    unit_points: Number(pricingForm.unit_points),
    min_points: Number(pricingForm.min_points),
    formula,
    cost_fen: Number(pricingForm.cost_fen),
    status: Number(pricingForm.status),
    reason: pricingForm.reason.trim()
  }
  if (pricingMode.value === 'create') {
    // 新建：留空表示不设置，不传该字段
    body.billing_mode = billingMode || null
    body.rounding = rounding || null
    if (pricingForm.max_points !== '') {
      body.max_points = Number(pricingForm.max_points)
    }
    if (costFormula !== undefined) {
      body.cost_formula = costFormula
    }
    if (pricingForm.effective_from) {
      body.effective_from = pricingForm.effective_from
    }
    if (pricingForm.effective_to) {
      body.effective_to = pricingForm.effective_to
    }
  } else {
    // 改价：PATCH 只发要改的字段；显式 null 表示清空（后端会拒绝其它字段传 null）
    if (billingMode) {
      body.billing_mode = billingMode
    }
    if (rounding) {
      body.rounding = rounding
    }
    body.max_points = pricingForm.max_points === '' ? null : Number(pricingForm.max_points)
    body.cost_formula = costFormula === undefined ? null : costFormula
    body.effective_from = pricingForm.effective_from || null
    body.effective_to = pricingForm.effective_to || null
  }

  pricingSaving.value = true
  try {
    if (pricingMode.value === 'create') {
      body.model_id = Number(pricingForm.model_id)
      await request<any>('/admin/model-pricing', { method: 'POST', body })
      toast('计价规则已创建')
    } else {
      // PATCH：只发要改的字段，reason 用于留痕，必须一并发送。
      await request<any>('/admin/model-pricing/' + pricingForm.id, { method: 'PATCH', body })
      toast('计价规则已更新')
    }
    pricingModal.value = false
    await loadPricing()
  } catch (e) {
    pricingFormError.value = adminErrText(e)
  } finally {
    pricingSaving.value = false
  }
}

/* ------------------------------ 变更历史 ------------------------------ */

const historyModal = ref(false)
const historyLoading = ref(false)
const historyError = ref('')
const historyRows = ref<PricingHistoryRow[]>([])

async function openHistory(p: AdminPricing) {
  historyModal.value = true
  historyLoading.value = true
  historyError.value = ''
  historyRows.value = []
  try {
    const rows = await request<PricingHistoryRow[]>('/admin/model-pricing/' + p.id + '/history')
    historyRows.value = Array.isArray(rows) ? rows : []
  } catch (e) {
    historyError.value = adminErrText(e)
  } finally {
    historyLoading.value = false
  }
}

function isCreateRow(row: PricingHistoryRow): boolean {
  return !row.before || Object.keys(row.before).length === 0
}

function diffOf(row: PricingHistoryRow): DiffField[] {
  const before = row.before || {}
  const after = row.after || {}
  const keys = Array.from(new Set([...Object.keys(before), ...Object.keys(after)]))
  const norm = (v: any) => JSON.stringify(v === undefined ? null : v)
  return keys
    .filter((k) => norm(before[k]) !== norm(after[k]))
    .map((k) => ({
      key: k,
      label: FIELD_LABELS[k] || k,
      old: before[k],
      now: after[k]
    }))
}
</script>

<style scoped>
.head-actions { display: flex; gap: 8px; }
.filters { display: flex; gap: 14px; align-items: flex-end; flex-wrap: wrap; margin-bottom: 16px; }
.filter { width: 280px; }
.filter-stat { margin-left: auto; }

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
.tbl.inner th, .tbl.inner td { font-size: 12px; }
.col-act { width: 160px; }

.row-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.pill-ok { color: #6ee7b7; border-color: rgba(52, 211, 153, .35); background: rgba(52, 211, 153, .1); }
.pill-off { color: var(--text-mute); }

.date-hint { margin-top: -6px; margin-bottom: 12px; }

.history-list { display: flex; flex-direction: column; gap: 14px; }
.history-item {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  background: var(--bg-soft);
}
.history-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.reason { margin-bottom: 10px; color: var(--text-dim); word-break: break-all; }
.diff td.old { color: var(--danger); word-break: break-all; }
.diff td.now { color: var(--ok); word-break: break-all; }
</style>
