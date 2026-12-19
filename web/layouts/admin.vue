<template>
  <div class="admin-shell">
    <aside class="side">
      <div class="side-brand">
        <div class="side-title gradient-text">运营后台</div>
        <div class="mute-2 small">AI 短剧创作平台 · M1</div>
      </div>

      <nav class="side-nav">
        <NuxtLink to="/admin/models" class="nav-item" active-class="on">模型管理</NuxtLink>
        <NuxtLink to="/admin/pricing" class="nav-item" active-class="on">计价管理</NuxtLink>
      </nav>

      <div class="side-foot mute-2 small">
        内部系统 · 仅限授权人员操作
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div class="crumb">{{ pageTitle }}</div>

        <div class="admin-box">
          <div class="admin-meta">
            <div class="admin-name">{{ admin?.display_name || admin?.username || '未登录' }}</div>
            <div class="mute-2 small mono">
              {{ admin?.username || '-' }} · {{ adminRoleLabel(admin?.role) }}
            </div>
          </div>
          <span class="pill" :class="canWrite ? 'pill-brand' : ''">{{ adminRoleLabel(admin?.role) }}</span>
          <button class="btn btn-sm" :disabled="loggingOut" @click="logout">
            {{ loggingOut ? '退出中…' : '退出' }}
          </button>
        </div>
      </header>

      <main class="content">
        <slot />
      </main>
    </div>
    <ToastHost />
  </div>
</template>

<script setup lang="ts">
import { useAdminApi, adminRoleLabel, ADMIN_TOKEN_KEY } from '~/composables/useAdminApi'

const { request, admin, canWrite, restore, clearSession, fetchMe } = useAdminApi()
const router = useRouter()
const route = useRoute()
const loggingOut = ref(false)

const pageTitle = computed(() => {
  const p = route.path
  if (p.indexOf('/admin/pricing') === 0) return '计价管理'
  if (p.indexOf('/admin/models') === 0) return '模型管理'
  return '运营后台'
})

onMounted(async () => {
  restore()
  if (localStorage.getItem(ADMIN_TOKEN_KEY)) {
    await fetchMe()
  }
})

async function logout() {
  loggingOut.value = true
  try {
    await request('/admin/auth/logout', { method: 'POST' })
  } catch {
    // 登出接口失败不阻塞本地清理
  }
  clearSession()
  loggingOut.value = false
  router.replace('/admin/login')
}
</script>

<style scoped>
.admin-shell {
  min-height: 100vh;
  display: flex;
  background:
    radial-gradient(900px 500px at 6% -10%, rgba(91, 108, 255, 0.14), transparent 60%),
    var(--bg);
}

.side {
  width: 208px;
  flex: 0 0 208px;
  border-right: 1px solid var(--border);
  background: var(--bg-soft);
  padding: 20px 14px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.side-title { font-size: 17px; font-weight: 700; }
.side-brand { display: flex; flex-direction: column; gap: 4px; }

.side-nav { display: flex; flex-direction: column; gap: 6px; }

.nav-item {
  padding: 9px 12px;
  border-radius: 10px;
  color: var(--text-dim);
  border: 1px solid transparent;
  font-size: 14px;
}
.nav-item:hover { background: var(--panel); color: var(--text); text-decoration: none; }
.nav-item.on {
  background: var(--panel);
  border-color: var(--border);
  color: var(--text);
  box-shadow: inset 3px 0 0 var(--brand-1);
}

.side-foot { margin-top: auto; }

.main { flex: 1; min-width: 0; display: flex; flex-direction: column; }

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 24px;
  border-bottom: 1px solid var(--border);
  background: rgba(15, 18, 28, .8);
}

.crumb { font-size: 15px; font-weight: 600; }

.admin-box { display: flex; align-items: center; gap: 12px; }
.admin-meta { text-align: right; line-height: 1.35; }
.admin-name { font-size: 13px; }

.content { padding: 22px 24px 60px; }
</style>
