<template>
  <div>
    <AdminRoleNotice />

    <div v-if="errorMsg" class="alert alert-error">
      <span>{{ errorMsg }}</span>
      <button v-if="!models.length" class="btn btn-sm btn-ghost" type="button" @click="loadModels">重试</button>
    </div>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />模型管理</h2>
        <div class="head-actions">
          <button class="btn btn-sm" :disabled="loading" @click="loadModels">
            {{ loading ? '加载中…' : '刷新' }}
          </button>
          <button v-if="canWrite" class="btn btn-sm btn-primary" @click="openCreateModel">新建模型</button>
        </div>
      </div>

      <div class="filters">
        <div class="filter">
          <label class="label">能力筛选</label>
          <select v-model="capabilityFilter" class="select">
            <option value="">全部能力</option>
            <option v-for="c in capabilityOptions" :key="c" :value="c">{{ c }}</option>
          </select>
        </div>
        <div class="filter">
          <label class="label">搜索</label>
          <input v-model="keyword" class="input" type="search" placeholder="model_key / 显示名称" />
        </div>
        <div class="filter-stat mute-2 small">
          共 {{ models.length }} 个模型，当前显示 {{ filteredModels.length }} 个
        </div>
      </div>

      <SkeletonList v-if="loading && !models.length" variant="rows" :count="5" />
      <EmptyState
        v-else-if="!filteredModels.length"
        icon="◍"
        title="没有符合条件的模型"
        desc="换个能力筛选或清空搜索词再试。"
      >
        <button class="btn btn-sm" type="button" @click="resetFilters">清空筛选</button>
      </EmptyState>

      <table v-else class="tbl">
        <thead>
          <tr>
            <th class="col-expand">通道</th>
            <th>ID</th>
            <th>model_key</th>
            <th>显示名称</th>
            <th>能力</th>
            <th>供应商</th>
            <th>排序</th>
            <th>可见</th>
            <th>状态</th>
            <th class="col-act">操作</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="m in filteredModels" :key="m.id">
            <tr>
              <td class="col-expand">
                <button class="link-btn" type="button" @click="toggleExpand(m)">
                  {{ expandedId === m.id ? '收起' : '展开' }}
                </button>
              </td>
              <td class="mono">{{ m.id }}</td>
              <td class="mono">{{ m.model_key }}</td>
              <td>
                <div>{{ m.display_name || '—' }}</div>
                <div v-if="m.description" class="mute-2 small desc">{{ m.description }}</div>
              </td>
              <td><span class="pill pill-brand">{{ m.capability }}</span></td>
              <td class="small">
                <div>{{ m.provider_key || '—' }}</div>
                <div class="mute-2 mono">#{{ m.provider_id }}</div>
              </td>
              <td class="mono">{{ m.sort_order }}</td>
              <td>
                <span class="pill" :class="m.is_visible ? 'pill-ok' : 'pill-off'">
                  {{ m.is_visible ? '可见' : '不可见' }}
                </span>
              </td>
              <td>
                <span class="pill" :class="m.status === 1 ? 'pill-ok' : 'pill-off'">
                  {{ m.status === 1 ? '启用中' : '已下线' }}
                </span>
              </td>
              <td class="col-act">
                <div class="row-actions">
                  <button v-if="canWrite" class="btn btn-sm" @click="openEditModel(m)">编辑</button>
                  <button
                    v-if="canWrite && m.status === 1"
                    class="btn btn-sm btn-ghost danger"
                    @click="askOfflineModel(m)"
                  >
                    下线
                  </button>
                </div>
              </td>
            </tr>

            <tr v-if="expandedId === m.id">
              <td colspan="10">
                <div class="channel-box">
                  <div class="channel-head">
                    <span class="small muted">通道列表（{{ (channelsByModel[m.id] || []).length }}）</span>
                    <div class="row-actions">
                      <button class="btn btn-sm" :disabled="channelLoading" @click="loadChannels(m.id)">刷新通道</button>
                      <button v-if="canWrite" class="btn btn-sm btn-primary" @click="openCreateChannel(m)">
                        新建通道
                      </button>
                    </div>
                  </div>

                  <SkeletonList v-if="channelLoading" variant="rows" :count="2" />
                  <EmptyState
                    v-else-if="!(channelsByModel[m.id] || []).length"
                    icon="◌"
                    title="该模型暂无通道"
                    desc="新建一条通道后，模型才会真正参与调用。"
                  />

                  <table v-else class="tbl inner">
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>provider_key</th>
                        <th>provider_model_name</th>
                        <th>channel_type</th>
                        <th>priority</th>
                        <th>weight</th>
                        <th>status</th>
                        <th>config</th>
                        <th class="col-act">操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="ch in channelsByModel[m.id]" :key="ch.id">
                        <td class="mono">{{ ch.id }}</td>
                        <td class="small">
                          <div>{{ ch.provider_key || '—' }}</div>
                          <div class="mute-2 mono">#{{ ch.provider_id }}</div>
                        </td>
                        <td class="mono">{{ ch.provider_model_name }}</td>
                        <td class="small">{{ ch.channel_type || '—' }}</td>
                        <td class="mono">{{ ch.priority }}</td>
                        <td class="mono">{{ ch.weight }}</td>
                        <td>
                          <span class="pill" :class="ch.status === 1 ? 'pill-ok' : 'pill-off'">
                            {{ ch.status === 1 ? '启用中' : '已下线' }}
                          </span>
                        </td>
                        <td class="mono small cfg">{{ JSON.stringify(ch.config || {}) }}</td>
                        <td class="col-act">
                          <div class="row-actions">
                            <button v-if="canWrite" class="btn btn-sm" @click="openEditChannel(m, ch)">编辑</button>
                            <button
                              v-if="canWrite && ch.status === 1"
                              class="btn btn-sm btn-ghost danger"
                              @click="askOfflineChannel(m, ch)"
                            >
                              下线
                            </button>
                          </div>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </section>

    <!-- 模型弹窗 -->
    <AdminModal :open="modelModal" :title="modelMode === 'create' ? '新建模型' : '编辑模型'" :busy="modelSaving" @close="closeModelModal">
      <div v-if="modelFormError" class="alert alert-error">{{ modelFormError }}</div>

      <div v-if="modelMode === 'create'" class="row">
        <div class="field">
          <label class="label">model_key *</label>
          <input v-model="modelForm.model_key" class="input mono" type="text" placeholder="如 gpt-image-2" />
        </div>
        <div class="field">
          <label class="label">provider_id *</label>
          <select
            v-if="providers.length"
            class="select"
            :value="String(modelForm.provider_id)"
            @change="onModelProviderChange"
          >
            <option v-for="p in providerChoices" :key="p.id" :value="String(p.id)">
              {{ p.provider_key }} · {{ p.name }}
            </option>
          </select>
          <input v-else v-model.number="modelForm.provider_id" class="input mono" type="number" min="1" />
          <div v-if="!providers.length" class="mute-2 small">
            {{ providersError ? '供应商列表加载失败：' + providersError : '供应商列表为空' }}，请手动填写供应商 ID。
          </div>
        </div>
      </div>

      <div class="field">
        <label class="label">capability *</label>
        <input
          v-model="modelForm.capability"
          class="input mono"
          type="text"
          list="capability-options"
          placeholder="选择或输入能力标识"
          :disabled="modelMode === 'edit'"
        />
        <datalist id="capability-options">
          <option v-for="c in capabilityOptions" :key="c" :value="c" />
        </datalist>
        <div class="mute-2 small">
          {{
            modelMode === 'edit'
              ? 'capability 建库后不可修改'
              : '下拉项来自现有模型数据；能力标识可自由输入'
          }}
        </div>
      </div>

      <div v-if="modelMode === 'edit'" class="alert alert-info small">
        model_key 与 capability 建库后不可修改，本次提交只发送可编辑字段（显示名称 / 描述 / capabilities / scenes / is_visible / sort_order / status）。
      </div>

      <div class="field">
        <label class="label">显示名称</label>
        <input v-model="modelForm.display_name" class="input" type="text" placeholder="展示给用户的名称" />
      </div>

      <div class="field">
        <label class="label">描述</label>
        <textarea v-model="modelForm.description" class="textarea" rows="3" placeholder="模型说明" />
      </div>

      <div class="field">
        <label class="label">scenes</label>
        <input v-model="modelForm.scenes" class="input" type="text" placeholder="逗号分隔，如 video_studio,canvas" />
      </div>

      <AdminJsonField
        ref="modelJsonRef"
        v-model="modelForm.capabilities_json"
        label="capabilities（JSON 对象）"
        :rows="7"
        hint="必须是 JSON 对象，例如 { &quot;size_options&quot;: [&quot;1024x1024&quot;] }"
      />

      <div class="row">
        <div class="field">
          <label class="label">sort_order</label>
          <input v-model="modelForm.sort_order" class="input mono" type="number" />
        </div>
        <div class="field">
          <label class="label">is_visible</label>
          <select v-model="modelForm.is_visible" class="select">
            <option :value="1">1 · 可见</option>
            <option :value="0">0 · 不可见</option>
          </select>
        </div>
        <div class="field">
          <label class="label">status</label>
          <select v-model="modelForm.status" class="select">
            <option :value="1">1 · 启用</option>
            <option :value="0">0 · 下线</option>
          </select>
        </div>
      </div>

      <template #footer>
        <button class="btn" :disabled="modelSaving" @click="closeModelModal">取消</button>
        <button class="btn btn-primary" :disabled="modelSaving" @click="submitModel">
          {{ modelSaving ? '提交中…' : '保存' }}
        </button>
      </template>
    </AdminModal>

    <!-- 通道弹窗 -->
    <AdminModal
      :open="channelModal"
      :busy="channelSaving"
      :title="channelMode === 'create' ? '新建通道' : '编辑通道'"
      @close="closeChannelModal"
    >
      <div v-if="channelFormError" class="alert alert-error">{{ channelFormError }}</div>

      <div class="field">
        <label class="label">所属模型</label>
        <input class="input mono" type="text" :value="channelModelKey" disabled />
      </div>

      <div class="row">
        <div class="field">
          <label class="label">provider_id *</label>
          <select
            v-if="channelMode === 'create' && providers.length"
            class="select"
            :value="String(channelForm.provider_id)"
            @change="onChannelProviderChange"
          >
            <option v-for="p in providerChoices" :key="p.id" :value="String(p.id)">
              {{ p.provider_key }} · {{ p.name }}
            </option>
          </select>
          <input
            v-else-if="channelMode === 'create'"
            v-model.number="channelForm.provider_id"
            class="input mono"
            type="number"
            min="1"
          />
          <input v-else class="input mono" type="text" :value="channelProviderLabel" disabled />
          <div v-if="channelMode === 'create' && !providers.length" class="mute-2 small">
            {{ providersError ? '供应商列表加载失败：' + providersError : '供应商列表为空' }}，请手动填写供应商 ID。
          </div>
          <div v-if="channelMode === 'edit'" class="mute-2 small">provider_id 建库后不可修改</div>
        </div>
        <div class="field">
          <label class="label">channel_type</label>
          <input v-model="channelForm.channel_type" class="input" type="text" placeholder="如 official / proxy" />
        </div>
      </div>

      <div class="field">
        <label class="label">provider_model_name *</label>
        <input
          v-model="channelForm.provider_model_name"
          class="input mono"
          type="text"
          placeholder="供应商侧的模型名称"
        />
      </div>

      <div class="row">
        <div class="field">
          <label class="label">priority</label>
          <input v-model="channelForm.priority" class="input mono" type="number" />
        </div>
        <div class="field">
          <label class="label">weight</label>
          <input v-model="channelForm.weight" class="input mono" type="number" />
        </div>
        <div class="field">
          <label class="label">status</label>
          <select v-model="channelForm.status" class="select">
            <option :value="1">1 · 启用</option>
            <option :value="0">0 · 下线</option>
          </select>
        </div>
      </div>

      <AdminJsonField
        ref="channelJsonRef"
        v-model="channelForm.config_json"
        label="config（JSON 对象）"
        :rows="7"
        hint="供应商通道配置，必须是 JSON 对象，例如 { &quot;api_base&quot;: &quot;https://…&quot; }"
      />

      <div v-if="channelMode === 'edit'" class="alert alert-info small">
        model_id 与 provider_id 建库后不可修改，本次提交只发送可编辑字段（channel_type / provider_model_name / priority / weight / config / status）。
      </div>

      <template #footer>
        <button class="btn" :disabled="channelSaving" @click="closeChannelModal">取消</button>
        <button class="btn btn-primary" :disabled="channelSaving" @click="submitChannel">
          {{ channelSaving ? '提交中…' : '保存' }}
        </button>
      </template>
    </AdminModal>

    <AdminConfirmDialog
      :open="confirmOpen"
      :title="confirmTitle"
      :message="confirmMessage"
      :confirm-text="confirmText"
      :danger="true"
      :busy="confirmBusy"
      @confirm="onConfirm"
      @cancel="confirmOpen = false"
    />
  </div>
</template>

<script setup lang="ts">
import { useAdminApi, adminErrText } from '~/composables/useAdminApi'

definePageMeta({ layout: 'admin', middleware: ['admin'] })

interface AdminChannel {
  id: number
  model_id: number
  provider_id: number
  provider_key: string | null
  channel_type: string | null
  provider_model_name: string
  priority: number
  weight: number
  config: Record<string, any>
  status: number
}

interface AdminProvider {
  id: number
  provider_key: string
  name: string
  type?: string | null
  base_url?: string | null
  priority?: number
  status?: number
}

interface AdminModel {
  id: number
  model_key: string
  provider_id: number
  provider_key: string | null
  capability: string
  display_name: string | null
  description: string | null
  capabilities: Record<string, any>
  scenes: string[]
  is_visible: boolean
  sort_order: number
  status: number
  channels: AdminChannel[]
}

const { request, canWrite } = useAdminApi()

const models = ref<AdminModel[]>([])
const providers = ref<AdminProvider[]>([])
const providersError = ref('')
const loading = ref(false)
const errorMsg = ref('')
const { toast } = useToast()

const capabilityFilter = ref('')
const keyword = ref('')

function resetFilters() {
  capabilityFilter.value = ''
  keyword.value = ''
}

/** 能力下拉：来自实际模型数据，不写死 */
const capabilityOptions = computed(() => {
  const set = new Set<string>()
  models.value.forEach((m) => {
    if (m.capability) set.add(m.capability)
  })
  return Array.from(set).sort()
})

const filteredModels = computed(() => {
  const cap = capabilityFilter.value
  const kw = keyword.value.trim().toLowerCase()
  return models.value.filter((m) => {
    if (cap && m.capability !== cap) return false
    if (!kw) return true
    const key = (m.model_key || '').toLowerCase()
    const name = (m.display_name || '').toLowerCase()
    return key.indexOf(kw) !== -1 || name.indexOf(kw) !== -1
  })
})

async function loadModels() {
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await request<AdminModel[]>('/admin/models')
    models.value = Array.isArray(data) ? data : []
  } catch (e) {
    errorMsg.value = adminErrText(e)
  } finally {
    loading.value = false
  }
}

/** 供应商列表：新建模型 / 通道时用来选择 provider_id */
async function loadProviders() {
  providersError.value = ''
  try {
    const data = await request<AdminProvider[]>('/admin/providers')
    providers.value = Array.isArray(data) ? data : []
  } catch (e) {
    providers.value = []
    providersError.value = adminErrText(e)
  }
}

onMounted(() => {
  loadModels()
  loadProviders()
})

/* ------------------------------ 模型弹窗 ------------------------------ */

const modelModal = ref(false)
const modelMode = ref<'create' | 'edit'>('create')
const modelSaving = ref(false)
const modelFormError = ref('')
const modelJsonRef = ref<any>(null)

const modelForm = reactive({
  id: 0,
  model_key: '',
  provider_id: 1,
  capability: '',
  display_name: '',
  description: '',
  scenes: '',
  capabilities_json: '{}',
  sort_order: 100,
  is_visible: 1,
  status: 1
})

function resetModelForm() {
  modelFormError.value = ''
  modelForm.id = 0
  modelForm.model_key = ''
  modelForm.provider_id = providers.value.length ? providers.value[0].id : 0
  modelForm.capability = capabilityOptions.value[0] || ''
  modelForm.display_name = ''
  modelForm.description = ''
  modelForm.scenes = ''
  modelForm.capabilities_json = '{}'
  modelForm.sort_order = 100
  modelForm.is_visible = 1
  modelForm.status = 1
}

function openCreateModel() {
  modelMode.value = 'create'
  resetModelForm()
  modelModal.value = true
}

function openEditModel(m: AdminModel) {
  modelMode.value = 'edit'
  modelFormError.value = ''
  modelForm.id = m.id
  modelForm.model_key = m.model_key
  modelForm.provider_id = m.provider_id
  modelForm.capability = m.capability
  modelForm.display_name = m.display_name || ''
  modelForm.description = m.description || ''
  modelForm.scenes = (m.scenes || []).join(',')
  modelForm.capabilities_json = JSON.stringify(m.capabilities || {}, null, 2)
  modelForm.sort_order = m.sort_order
  modelForm.is_visible = m.is_visible ? 1 : 0
  modelForm.status = m.status
  modelModal.value = true
}

function closeModelModal() {
  if (modelSaving.value) return
  modelModal.value = false
  modelFormError.value = ''
}

async function submitModel() {
  modelFormError.value = ''

  const parsed = modelJsonRef.value ? modelJsonRef.value.parse() : { ok: true, value: {} }
  if (!parsed.ok) {
    modelFormError.value = 'capabilities 必须是合法的 JSON 对象'
    return
  }
  const caps = parsed.value || {}
  const scenes = modelForm.scenes
    .split(/[,，\s]+/)
    .map((s) => s.trim())
    .filter(Boolean)

  let body: Record<string, any>

  if (modelMode.value === 'create') {
    if (!modelForm.model_key.trim()) {
      modelFormError.value = '请填写 model_key'
      return
    }
    if (!modelForm.capability.trim()) {
      modelFormError.value = '请填写 capability'
      return
    }
    const pid = Number(modelForm.provider_id)
    if (!Number.isInteger(pid) || pid <= 0) {
      modelFormError.value = '请选择供应商（provider_id 必须为正整数）'
      return
    }
    body = {
      model_key: modelForm.model_key.trim(),
      provider_id: pid,
      capability: modelForm.capability.trim(),
      display_name: modelForm.display_name.trim() || null,
      description: modelForm.description.trim() || null,
      capabilities: caps,
      scenes,
      is_visible: Number(modelForm.is_visible),
      sort_order: Number(modelForm.sort_order),
      status: Number(modelForm.status)
    }
  } else {
    const target = models.value.find((m) => m.id === modelForm.id)
    if (!target) {
      modelFormError.value = '模型不存在，请刷新列表后重试'
      return
    }
    // 后端 PATCH 入参全部可选：只发要改的字段，不再回传 model_key / capability / provider_id。
    body = {
      display_name: modelForm.display_name.trim(),
      description: modelForm.description.trim(),
      capabilities: caps,
      scenes,
      is_visible: Number(modelForm.is_visible),
      sort_order: Number(modelForm.sort_order),
      status: Number(modelForm.status)
    }
  }

  modelSaving.value = true
  try {
    if (modelMode.value === 'create') {
      const res = await request<any>('/admin/models', { method: 'POST', body })
      toast('模型已创建：' + (res && res.model_key ? res.model_key : body.model_key))
    } else {
      await request<any>('/admin/models/' + modelForm.id, {
        method: 'PATCH',
        body
      })
      toast('模型已更新')
    }
    modelModal.value = false
    await loadModels()
  } catch (e) {
    modelFormError.value = adminErrText(e)
  } finally {
    modelSaving.value = false
  }
}

/* ------------------------------ 通道展开 ------------------------------ */

const expandedId = ref<number | null>(null)
const channelLoading = ref(false)
const channelsByModel = reactive<Record<number, AdminChannel[]>>({})

async function toggleExpand(m: AdminModel) {
  if (expandedId.value === m.id) {
    expandedId.value = null
    return
  }
  expandedId.value = m.id
  await loadChannels(m.id)
}

async function loadChannels(modelId: number) {
  channelLoading.value = true
  try {
    const list = await request<AdminChannel[]>('/admin/model-channels?model_id=' + modelId)
    channelsByModel[modelId] = Array.isArray(list) ? list : []
  } catch (e) {
    errorMsg.value = adminErrText(e)
    channelsByModel[modelId] = []
  } finally {
    channelLoading.value = false
  }
}

/* ------------------------------ 通道弹窗 ------------------------------ */

const channelModal = ref(false)
const channelMode = ref<'create' | 'edit'>('create')
const channelSaving = ref(false)
const channelFormError = ref('')
const channelJsonRef = ref<any>(null)
const channelModelId = ref(0)
const channelModelKey = computed(() => {
  const m = models.value.find((x) => x.id === channelModelId.value)
  return m ? m.model_key : ''
})

const channelForm = reactive({
  id: 0,
  provider_id: 1,
  provider_model_name: '',
  channel_type: '',
  priority: 100,
  weight: 100,
  config_json: '{}',
  status: 1
})

function resetChannelForm() {
  channelFormError.value = ''
  channelForm.id = 0
  channelForm.provider_id = providers.value.length ? providers.value[0].id : 0
  channelForm.provider_model_name = ''
  channelForm.channel_type = ''
  channelForm.priority = 100
  channelForm.weight = 100
  channelForm.config_json = '{}'
  channelForm.status = 1
}

function openCreateChannel(m: AdminModel) {
  channelMode.value = 'create'
  resetChannelForm()
  channelModelId.value = m.id
  channelForm.provider_id = m.provider_id > 0 ? m.provider_id : providers.value.length ? providers.value[0].id : 0
  channelModal.value = true
}

function openEditChannel(m: AdminModel, ch: AdminChannel) {
  channelMode.value = 'edit'
  channelFormError.value = ''
  channelModelId.value = m.id
  channelForm.id = ch.id
  channelForm.provider_id = ch.provider_id
  channelForm.provider_model_name = ch.provider_model_name
  channelForm.channel_type = ch.channel_type || ''
  channelForm.priority = ch.priority
  channelForm.weight = ch.weight
  channelForm.config_json = JSON.stringify(ch.config || {}, null, 2)
  channelForm.status = ch.status
  channelModal.value = true
}

function closeChannelModal() {
  if (channelSaving.value) return
  channelModal.value = false
  channelFormError.value = ''
}

async function submitChannel() {
  channelFormError.value = ''

  const parsed = channelJsonRef.value ? channelJsonRef.value.parse() : { ok: true, value: {} }
  if (!parsed.ok) {
    channelFormError.value = 'config 必须是合法的 JSON 对象'
    return
  }
  const config = parsed.value || {}

  if (!channelForm.provider_model_name.trim()) {
    channelFormError.value = '请填写 provider_model_name'
    return
  }
  const pid = Number(channelForm.provider_id)
  if (!Number.isInteger(pid) || pid <= 0) {
    channelFormError.value = '请选择供应商（provider_id 必须为正整数）'
    return
  }

  let body: Record<string, any>
  if (channelMode.value === 'create') {
    body = {
      model_id: channelModelId.value,
      provider_id: pid,
      provider_model_name: channelForm.provider_model_name.trim(),
      channel_type: channelForm.channel_type.trim() || null,
      priority: Number(channelForm.priority),
      weight: Number(channelForm.weight),
      config,
      status: Number(channelForm.status)
    }
  } else {
    // 后端 PATCH 入参全部可选：只发可编辑字段，不再回传 model_id / provider_id。
    body = {
      provider_model_name: channelForm.provider_model_name.trim(),
      channel_type: channelForm.channel_type.trim() || null,
      priority: Number(channelForm.priority),
      weight: Number(channelForm.weight),
      config,
      status: Number(channelForm.status)
    }
  }

  channelSaving.value = true
  try {
    if (channelMode.value === 'create') {
      await request<any>('/admin/model-channels', { method: 'POST', body })
      toast('通道已创建')
    } else {
      await request<any>('/admin/model-channels/' + channelForm.id, { method: 'PATCH', body })
      toast('通道已更新')
    }
    channelModal.value = false
    await loadChannels(channelModelId.value)
    await loadModels()
  } catch (e) {
    channelFormError.value = adminErrText(e)
  } finally {
    channelSaving.value = false
  }
}

/* ------------------------------ 供应商 ------------------------------ */

/** 供应商下拉：接口列表 + 当前表单里列表外的 ID（避免下拉选不中） */
const providerChoices = computed(() => {
  const list = providers.value.slice()
  const seen = new Set(list.map((p) => p.id))
  const pushExtra = (id: number) => {
    if (!id || seen.has(id)) return
    seen.add(id)
    list.push({ id, provider_key: '#' + id, name: '（未在供应商列表中）' })
  }
  pushExtra(modelForm.provider_id)
  pushExtra(channelForm.provider_id)
  return list
})

const channelProviderLabel = computed(() => {
  const p = providers.value.find((x) => x.id === channelForm.provider_id)
  return p ? p.provider_key + ' · ' + p.name : '#' + channelForm.provider_id
})

function onModelProviderChange(e: Event) {
  const v = Number((e.target as HTMLSelectElement).value)
  modelForm.provider_id = Number.isFinite(v) ? v : 0
}

function onChannelProviderChange(e: Event) {
  const v = Number((e.target as HTMLSelectElement).value)
  channelForm.provider_id = Number.isFinite(v) ? v : 0
}

/** 供应商列表晚于弹窗打开才回来时，补一个默认选中项 */
watch(providers, (list) => {
  if (!list.length) return
  if (modelMode.value === 'create' && !modelForm.provider_id) modelForm.provider_id = list[0].id
  if (channelMode.value === 'create' && !channelForm.provider_id) channelForm.provider_id = list[0].id
})

/* ------------------------------ 二次确认 ------------------------------ */

const confirmOpen = ref(false)
const confirmBusy = ref(false)
const confirmTitle = ref('')
const confirmMessage = ref('')
const confirmText = ref('确认')
const confirmAction = ref<null | (() => void | Promise<void>)>(null)

function askConfirm(title: string, message: string, action: () => void | Promise<void>, confirmLabel: string) {
  confirmTitle.value = title
  confirmMessage.value = message
  confirmAction.value = action
  confirmText.value = confirmLabel
  confirmOpen.value = true
}

async function onConfirm() {
  const action = confirmAction.value
  if (!action) {
    confirmOpen.value = false
    return
  }
  confirmBusy.value = true
  try {
    await action()
  } finally {
    confirmBusy.value = false
    confirmOpen.value = false
    confirmAction.value = null
  }
}

function askOfflineModel(m: AdminModel) {
  askConfirm(
    '下线模型',
    '确认下线模型「' +
      m.model_key +
      '」？\n\n这是「下线」不是物理删除：模型会被置为 status=0 且 is_visible=0，前台立即不可见，' +
      '但数据库记录、通道与历史计费记录都会保留，之后可重新启用。',
    async () => {
      try {
        await request<any>('/admin/models/' + m.id, { method: 'DELETE' })
        toast('模型已下线：' + m.model_key)
        await loadModels()
      } catch (e) {
        errorMsg.value = adminErrText(e)
      }
    },
    '确认下线'
  )
}

function askOfflineChannel(m: AdminModel, ch: AdminChannel) {
  askConfirm(
    '下线通道',
    '确认下线通道「' +
      ch.provider_model_name +
      '」（ID ' +
      ch.id +
      '）？\n\n这是「下线」不是物理删除：通道会被置为 status=0，不再参与路由调度，记录仍然保留。',
    async () => {
      try {
        await request<any>('/admin/model-channels/' + ch.id, { method: 'DELETE' })
        toast('通道已下线：' + ch.provider_model_name)
        await loadChannels(m.id)
        await loadModels()
      } catch (e) {
        errorMsg.value = adminErrText(e)
      }
    },
    '确认下线'
  )
}
</script>

<style scoped>
.head-actions { display: flex; gap: 8px; }
.filters { display: flex; gap: 14px; align-items: flex-end; flex-wrap: wrap; margin-bottom: 16px; }
.filter { width: 220px; }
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
.col-expand { width: 56px; }
.col-act { width: 150px; }
.desc { max-width: 260px; }
.cfg { max-width: 220px; word-break: break-all; }

.link-btn {
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text-dim);
  border-radius: 8px;
  padding: 3px 9px;
  font-size: 12px;
  font-family: inherit;
  cursor: pointer;
}
.link-btn:hover { color: var(--text); border-color: #3a4258; }

.row-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.danger { color: var(--danger); }
.danger:hover:not(:disabled) { border-color: var(--danger); }

.pill-ok { color: #6ee7b7; border-color: rgba(52, 211, 153, .35); background: rgba(52, 211, 153, .1); }
.pill-off { color: var(--text-mute); }

.channel-box {
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px;
}
.channel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
</style>
