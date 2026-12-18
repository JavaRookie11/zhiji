<script setup lang="ts">
import { errText } from '~/composables/useApi'

definePageMeta({ middleware: 'auth' })

const { request } = useApi()
const { user, refreshToken, clearSession } = useAuth()
const router = useRouter()

const available = ref(0)
const frozen = ref(0)
const txItems = ref<any[]>([])
const loading = ref(false)
const errorMsg = ref('')

const TX_LABEL: Record<string, string> = {
  grant: '充值到账',
  freeze: '预扣冻结',
  unfreeze: '解冻退回',
  consume: '消费扣除',
  refund: '退款'
}

async function refreshAll() {
  loading.value = true
  errorMsg.value = ''
  try {
    const b = await request<any>('/credits/balance')
    available.value = b.available_points
    frozen.value = b.frozen_points
    const t = await request<any>('/credits/transactions?limit=20')
    txItems.value = t.items || []
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loading.value = false
  }
}

async function logout() {
  try {
    if (refreshToken.value) {
      await request('/auth/logout', { method: 'POST', auth: false, body: { refresh_token: refreshToken.value } })
    }
  } catch {
    // 登出失败不阻塞本地清理
  }
  clearSession()
  router.push('/')
}

function fmtTime(v: string | null) {
  if (!v) return ''
  return String(v).replace('T', ' ').slice(0, 19)
}

onMounted(refreshAll)
</script>

<template>
  <div class="page">
    <header class="topbar card">
      <div class="brand">
        <div class="brand-name gradient-text">躬行元跞</div>
        <div class="muted small">知几 · AI 短剧创作平台</div>
      </div>

      <div class="balance-box">
        <div class="balance-item">
          <span class="muted small">可用积分</span>
          <b class="balance-num">{{ available }}</b>
        </div>
        <div class="balance-item">
          <span class="muted small">冻结积分</span>
          <b class="balance-num dim">{{ frozen }}</b>
        </div>
        <button class="btn btn-sm btn-ghost" :disabled="loading" @click="refreshAll">刷新</button>
      </div>

      <div class="user-box">
        <div class="small">{{ user?.nickname || '未命名用户' }}</div>
        <div class="mute-2 small mono">{{ user?.phone }}</div>
        <button class="btn btn-sm" @click="logout">退出</button>
      </div>
    </header>

    <div v-if="errorMsg" class="alert alert-error" style="margin-top: 16px">{{ errorMsg }}</div>

    <RechargePanel style="margin-top: 20px" @paid="refreshAll" />
    <ImageStudioPanel style="margin-top: 20px" @done="refreshAll" />

    <section class="card" style="margin-top: 20px">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />积分流水</h2>
        <span class="card-sub">最近 20 条</span>
      </div>
      <div v-if="!txItems.length" class="empty">暂无积分流水</div>
      <table v-else class="tx-table">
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
    </section>
  </div>
</template>

<style scoped>
.topbar { display: flex; align-items: center; gap: 24px; flex-wrap: wrap; }
.brand-name { font-size: 18px; font-weight: 700; }
.balance-box {
  display: flex;
  align-items: center;
  gap: 22px;
  margin-left: auto;
  padding: 8px 16px;
  background: var(--bg-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}
.balance-item { display: flex; align-items: baseline; gap: 8px; }
.balance-num { font-size: 20px; background: var(--grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.balance-num.dim { background: none; color: var(--text); }
.user-box { display: flex; align-items: center; gap: 10px; }
.tx-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.tx-table th {
  text-align: left;
  color: var(--text-mute);
  font-weight: 500;
  font-size: 12px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--border);
}
.tx-table td { padding: 8px 10px; border-bottom: 1px solid var(--border-soft); }
.pos { color: var(--ok); }
.neg { color: var(--danger); }
</style>
