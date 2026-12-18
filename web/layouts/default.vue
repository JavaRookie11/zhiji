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

async function logout() {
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
  router.push('/login')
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
            :class="{ on: l.to === '/' ? route.path === '/' : route.path.startsWith(l.to) }"
          >
            {{ l.label }}
          </NuxtLink>
        </div>
        <div v-if="user" class="topnav-user">
          <span class="small">{{ user.nickname || '未命名用户' }}</span>
          <button class="btn btn-sm btn-ghost" @click="logout">退出</button>
        </div>
      </div>
    </nav>
    <slot />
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
  gap: 24px;
}
.topnav-brand { display: inline-flex; align-items: center; text-decoration: none; }
.topnav-logo { height: 26px; width: auto; display: block; }
.topnav-links { display: flex; align-items: center; gap: 6px; }
.topnav-link {
  font-size: 13px;
  color: var(--text-dim);
  text-decoration: none;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid transparent;
}
.topnav-link:hover { color: var(--text); text-decoration: none; }
.topnav-link.on {
  color: #dbe2ff;
  background: rgba(91, 108, 255, .16);
  border-color: rgba(91, 108, 255, .45);
}
.topnav-user { display: flex; align-items: center; gap: 10px; margin-left: auto; }
@media (max-width: 700px) {
  .topnav-inner { flex-wrap: wrap; gap: 12px; }
}
</style>
