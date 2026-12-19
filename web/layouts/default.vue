<script setup lang="ts">
const { user, refreshToken, clearSession } = useAuth()
const { request } = useApi()
const router = useRouter()
const route = useRoute()

const links = [
  { to: '/workspace', label: '工作台' },
  { to: '/my-canvas', label: '画布' },
  { to: '/my-dramas', label: '一键成片' },
  { to: '/my-images', label: '我的图片' },
  { to: '/my-videos', label: '我的视频' },
  { to: '/packages', label: '套餐' },
  { to: '/orders', label: '订单' },
  { to: '/credits', label: '积分' },
  { to: '/account', label: '我的' }
]

// 登录 / 注册页不显示顶部导航
const showNav = computed(() => route.path !== '/login' && route.path !== '/register')

const points = ref<number | null>(null)
const menuOpen = ref(false)
const menuRef = ref<HTMLElement | null>(null)

const pointsText = computed(() => (points.value === null ? '—' : String(points.value)))
const initial = computed(() => (user.value?.nickname || '?').trim().slice(0, 1).toUpperCase())

/** 顶部积分胶囊：只做展示，失败不打扰用户（页面内有自己的错误态）。 */
async function loadPoints() {
  if (!user.value) return
  try {
    const b = await request<any>('/credits/balance')
    points.value = b.available_points
  } catch {
    // 忽略：积分页 / 工作台会给出明确错误
  }
}

function onDocClick(e: MouseEvent) {
  if (!menuOpen.value) return
  if (menuRef.value && !menuRef.value.contains(e.target as Node)) menuOpen.value = false
}

function onDocKey(e: KeyboardEvent) {
  if (e.key === 'Escape') menuOpen.value = false
}

onMounted(() => {
  loadPoints()
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onDocKey)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onDocKey)
})

// 换页时关掉下拉，并刷新积分（生成 / 充值后返回导航能立刻看到变化）
watch(
  () => route.fullPath,
  () => {
    menuOpen.value = false
    loadPoints()
  }
)

async function logout() {
  menuOpen.value = false
  try {
    if (refreshToken.value) {
      await request('/auth/logout', {
        method: 'POST',
        auth: false,
        body: { refresh_token: refreshToken.value }
      })
    }
  } catch {
    // 登出失败不阻塞本地清理
  }
  clearSession()
  // 退出后回公开首页，不要停在登录页；用户想体验功能时再自己点登录。
  router.push('/')
}
</script>

<template>
  <div class="app-shell">
    <nav v-if="showNav" class="topnav">
      <div class="topnav-inner">
        <NuxtLink to="/" class="topnav-brand" aria-label="躬行元跞">
          <img src="/landing/logo_full_left.png" alt="躬行元跞" class="topnav-logo" >
        </NuxtLink>

        <div class="topnav-links">
          <NuxtLink
            v-for="l in links"
            :key="l.to"
            :to="l.to"
            class="topnav-link"
            :class="{ on: route.path.startsWith(l.to) }"
          >
            {{ l.label }}
          </NuxtLink>
        </div>

        <div v-if="user" class="topnav-user">
          <NuxtLink to="/credits" class="credits-pill" title="查看积分明细">
            <span class="credits-label">可用积分</span>
            <b class="credits-num">{{ pointsText }}</b>
          </NuxtLink>

          <div ref="menuRef" class="user-menu">
            <button
              type="button"
              class="user-btn"
              aria-haspopup="menu"
              :aria-expanded="menuOpen ? 'true' : 'false'"
              @click="menuOpen = !menuOpen"
            >
              <span class="avatar" aria-hidden="true">{{ initial }}</span>
              <span class="user-name">{{ user.nickname || '未命名用户' }}</span>
              <span class="caret" aria-hidden="true">▾</span>
            </button>

            <div v-if="menuOpen" class="user-drop" role="menu">
              <NuxtLink to="/account" class="drop-item" role="menuitem">账号设置</NuxtLink>
              <NuxtLink to="/orders" class="drop-item" role="menuitem">我的订单</NuxtLink>
              <NuxtLink to="/credits" class="drop-item" role="menuitem">积分明细</NuxtLink>
              <button type="button" class="drop-item danger" role="menuitem" @click="logout">退出登录</button>
            </div>
          </div>
        </div>
      </div>
    </nav>
    <slot />
    <ToastHost />
  </div>
</template>

<style scoped>
.topnav {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(11, 13, 20, .88);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border);
}
.topnav-inner {
  max-width: 1180px;
  margin: 0 auto;
  padding: 12px 24px;
  display: flex;
  align-items: center;
  gap: 20px;
}
.topnav-brand { display: inline-flex; align-items: center; text-decoration: none; flex: none; }
.topnav-logo { height: 26px; width: auto; display: block; }

/* 窄屏不换行、不撑宽页面：链接区自己横向滚动 */
.topnav-links {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: 1;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}
.topnav-links::-webkit-scrollbar { display: none; }

.topnav-link {
  position: relative;
  flex: none;
  font-size: 13px;
  color: var(--text-dim);
  text-decoration: none;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid transparent;
  white-space: nowrap;
  transition: color .15s ease, background .15s ease, border-color .15s ease;
}
.topnav-link:hover { color: var(--text); text-decoration: none; }
.topnav-link.on {
  color: #dbe2ff;
  background: rgba(91, 108, 255, .16);
  border-color: rgba(91, 108, 255, .45);
  box-shadow: inset 0 -2px 0 var(--brand-1);
}

.topnav-user { display: flex; align-items: center; gap: 10px; flex: none; }

.credits-pill {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-soft);
  color: var(--text-dim);
  font-size: 12px;
  text-decoration: none;
  white-space: nowrap;
}
.credits-pill:hover { border-color: var(--brand-1); text-decoration: none; }
.credits-num { color: var(--text); font-size: 13px; }

.user-menu { position: relative; }
.user-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px 4px 4px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--panel-2);
  color: var(--text);
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
}
.user-btn:hover { border-color: #3a4258; }
.avatar {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--grad);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.user-name { max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.caret { color: var(--text-mute); font-size: 10px; }

.user-drop {
  position: absolute;
  right: 0;
  top: calc(100% + 8px);
  min-width: 150px;
  padding: 6px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--panel);
  box-shadow: 0 18px 40px rgba(0, 0, 0, .45);
  display: flex;
  flex-direction: column;
  gap: 2px;
  z-index: 30;
}
.drop-item {
  display: block;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: 8px;
  border: 0;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
  text-decoration: none;
}
.drop-item:hover { background: var(--panel-2); text-decoration: none; }
.drop-item.danger { color: #fca5a5; }

@media (max-width: 860px) {
  .topnav-inner { padding: 10px 14px; gap: 10px; }
  .topnav-link { padding: 6px 10px; }
  .credits-label, .user-name { display: none; }
}
</style>
