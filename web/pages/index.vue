<script setup lang="ts">
// 公开落地页：未登录也能看，不强制登录。
// 视觉按参考站 https://www.zhijitv.cn/ 1:1 复刻：整屏背景视频 + 深色渐变 + 大字标题 + 底部公司名。
definePageMeta({ layout: false })

const router = useRouter()
const loggedIn = ref(false)
const videoReady = ref(false)
const authOpen = ref(false)
const pendingTo = ref('')

// 暂时关闭落地页登录弹窗：未登录点导航 / 登录 / 开始创作统一走 /login 密码登录页。
// 想恢复弹窗时把它改成 true 即可（AuthModal 组件与逻辑都保留着）。
const authModalEnabled = false

const navItems = [
  { label: '我的画布', to: '/my-canvas' },
  { label: '我的转绘', to: '/my-redraw' },
  { label: '我的图片', to: '/my-images' },
  { label: '我的视频', to: '/my-videos' },
  { label: '一键成片', to: '/my-dramas' },
  { label: '充值订阅', to: '/packages' }
]

useHead({
  title: '躬行元跞 - AI 短剧创作平台',
  meta: [{ name: 'description', content: '万般创意，皆可成像；知几，让未来触手可及。' }],
  link: [
    { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
    { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: '' },
    {
      rel: 'stylesheet',
      href: 'https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;600;900&display=swap'
    },
    { rel: 'icon', type: 'image/png', href: '/landing/favicon-32x32.png' }
  ]
})

onMounted(() => {
  loggedIn.value = !!localStorage.getItem('m0_access_token')
})

function go(path: string) {
  router.push(path)
}

/** 未登录统一下去 /login（密码登录 / 短信登录都在那里），并带上回跳地址。 */
function loginRedirect(path: string) {
  go('/login?redirect=' + encodeURIComponent(path))
}

/** 顶部导航：登录后直达；未登录去登录页。 */
function goNav(path: string) {
  if (loggedIn.value) go(path)
  else {
    if (authModalEnabled) {
      pendingTo.value = path
      authOpen.value = true
    } else {
      loginRedirect(path)
    }
  }
}

function openAuthOrWorkspace() {
  if (loggedIn.value) {
    go('/workspace')
    return
  }
  if (authModalEnabled) {
    pendingTo.value = '/workspace'
    authOpen.value = true
  } else {
    loginRedirect('/workspace')
  }
}

function startCreating() {
  if (loggedIn.value) {
    go('/workspace')
    return
  }
  if (authModalEnabled) {
    pendingTo.value = '/workspace'
    authOpen.value = true
  } else {
    loginRedirect('/workspace')
  }
}

function onAuthSuccess() {
  authOpen.value = false
  loggedIn.value = true
  const target = pendingTo.value || '/workspace'
  pendingTo.value = ''
  router.push(target)
}
</script>

<template>
  <div class="landing">
    <div class="landing__bg">
      <video
        class="landing__bg-video"
        :class="{ 'landing__bg-video--ready': videoReady }"
        autoplay
        muted
        loop
        playsinline
        preload="auto"
        @canplay="videoReady = true"
      >
        <source src="/landing/index.mp4" type="video/mp4">
      </video>
    </div>
    <div class="landing__bg-overlay" />
    <div class="landing__bottom-mask" />

    <header class="landing-header landing-header--home">
      <NuxtLink to="/" class="landing-header__full-logo" aria-label="躬行元跞">
        <img src="/landing/logo_full_left.png" alt="躬行元跞" >
      </NuxtLink>

      <div class="landing-header__right">
        <nav class="landing-header__nav">
          <button
            v-for="item in navItems"
            :key="item.to"
            type="button"
            class="landing-header__nav-link"
            :data-testid="'landing-nav-' + item.to.replace(/\//g, '')"
            @click="goNav(item.to)"
          >
            {{ item.label }}
          </button>
        </nav>

        <div class="auth-nav-entry">
          <button
            type="button"
            class="auth-nav-entry__cta"
            data-testid="landing-auth"
            @click="openAuthOrWorkspace"
          >
            {{ loggedIn ? '进入工作台' : '登录 / 注册' }}
          </button>
        </div>
      </div>
    </header>

    <div class="landing__hero-ui">
      <div class="landing__hero-dock">
        <div class="landing__titles">
          <h1 class="landing__headline" data-testid="landing-headline">
            <span class="landing__headline-part">知 几 其 神 乎</span>
          </h1>
          <p class="landing__tagline" data-testid="landing-tagline">
            万般创意，皆可成像；知几，让未来触手可及。
          </p>
        </div>

        <button type="button" class="landing__cta" data-testid="landing-start" @click="startCreating">
          开始创作 →
        </button>
      </div>

      <div class="landing__beian">
        <p class="landing__company-name" data-testid="landing-company">山东躬行元跞科技发展有限公司</p>
      </div>
    </div>

    <AuthModal v-if="authModalEnabled" :open="authOpen" @close="authOpen = false" @success="onAuthSuccess" />
  </div>
</template>

<style scoped>
.landing {
  color: #fff;
  font-family: 'Noto Sans SC', ui-sans-serif, system-ui, -apple-system, sans-serif;
  height: 100vh;
  overflow: hidden;
  position: relative;
  -webkit-font-smoothing: antialiased;
  background: #111;
}

.landing__bg {
  background: #111;
  inset: 0;
  overflow: hidden;
  position: absolute;
  z-index: 0;
}

.landing__bg-video {
  height: 100%;
  object-fit: cover;
  object-position: center center;
  opacity: 0;
  transition: opacity .6s ease;
  width: 100%;
}

.landing__bg-video--ready { opacity: 1; }

.landing__bg-overlay {
  background:
    linear-gradient(180deg, #0000008c, #4b3dbf14 35%, #000000b3),
    linear-gradient(90deg, rgba(75, 61, 191, .18), transparent 50%, rgba(123, 110, 232, .1)),
    radial-gradient(ellipse 80% 60% at 50% 45%, rgba(99, 85, 224, .14) 0, transparent 70%);
  inset: 0;
  position: absolute;
  z-index: 0;
}

.landing__bottom-mask {
  background: linear-gradient(180deg, transparent, rgba(0, 0, 0, .28) 38%, rgba(0, 0, 0, .62));
  bottom: 0;
  height: 41.22%;
  left: 0;
  min-height: 240px;
  pointer-events: none;
  position: absolute;
  width: 100%;
  z-index: 1;
}

/* ---------------- 顶部导航 ---------------- */
.landing-header {
  align-items: center;
  box-sizing: border-box;
  display: flex;
  font-family: 'Noto Sans SC', Inter, system-ui, 'Segoe UI', Roboto, sans-serif;
  height: 56px;
  left: 0;
  min-height: 56px;
  padding: 0 14px;
  position: fixed;
  right: 0;
  top: 0;
  z-index: 300;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

.landing-header--home {
  -webkit-backdrop-filter: none;
  backdrop-filter: none;
  background: transparent;
  box-shadow: none;
}

.landing-header__full-logo {
  align-items: center;
  background: none;
  border: 0;
  cursor: pointer;
  display: flex;
  margin-left: 12px;
  padding: 0;
  text-decoration: none;
}

.landing-header__full-logo img {
  height: 36px;
  max-height: 40px;
  object-fit: contain;
  width: auto;
}

.landing-header__right {
  align-items: center;
  display: flex;
  gap: 1.5rem;
  margin-left: auto;
}

@media (min-width: 768px) {
  .landing-header__right { gap: 2.5rem; }
}

.landing-header__nav {
  align-items: center;
  display: none;
  gap: 2.5rem;
}

@media (min-width: 768px) {
  .landing-header__nav { display: flex; }
}

.landing-header__nav-link {
  background: none;
  border: none;
  color: #ffffffe0;
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  font-weight: 400;
  line-height: 1;
  padding: 0;
  transition: color .2s;
}

.landing-header__nav-link:hover { color: #fff; }

.auth-nav-entry {
  align-items: center;
  display: flex;
  flex-shrink: 0;
}

.auth-nav-entry__cta {
  align-items: center;
  background: linear-gradient(135deg, #fe8f06 0%, #fe8f06 100%);
  border: 1px solid hsla(0, 0%, 100%, .14);
  border-radius: 9999px;
  box-shadow: 0 4px 5.25px -4px #5297ff33, 0 10px 13.125px -3px #5297ff33;
  box-sizing: border-box;
  color: #fafafa;
  cursor: pointer;
  display: inline-flex;
  flex-shrink: 0;
  font-family: inherit;
  font-size: 13px;
  font-weight: 500;
  height: 36px;
  justify-content: center;
  letter-spacing: -.02em;
  line-height: 1;
  padding: 0 16px;
  transition: opacity .15s;
}

.auth-nav-entry__cta:hover { opacity: .92; }

/* ---------------- Hero ---------------- */
.landing__hero-ui {
  align-items: center;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  height: 100%;
  inset: 0;
  justify-content: flex-end;
  pointer-events: none;
  position: absolute;
  z-index: 10;
}

.landing__hero-dock {
  align-items: center;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  max-width: 960px;
  padding: 0 clamp(20px, 2.8571vw, 48px) 26px;
  pointer-events: none;
  width: 100%;
}

.landing__hero-dock > * { pointer-events: auto; }

.landing__titles {
  align-items: center;
  display: flex;
  flex-direction: column;
  gap: 18px;
  margin-bottom: 48px;
  width: 100%;
}

.landing__headline {
  color: #fff;
  font-size: 64px;
  font-weight: 900;
  letter-spacing: 0;
  line-height: 1.1;
  margin: 0;
  max-width: 100%;
  text-align: center;
}

.landing__headline-part {
  display: inline;
  font-size: min(100px, 8vw);
}

@media (max-width: 767px) {
  .landing__headline-part { display: block; }
}

.landing__tagline {
  color: #ffffffbf;
  font-size: 13px;
  font-weight: 400;
  line-height: 1.45;
  margin: 0;
  max-width: 100%;
  text-align: center;
}

@media (min-width: 768px) {
  .landing__tagline {
    font-size: 21px;
    line-height: 1.5;
  }
}

.landing__cta {
  align-items: center;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  background: #ffffff29;
  border: 1px solid hsla(0, 0%, 100%, .4);
  border-radius: 9999px;
  box-sizing: border-box;
  color: #fff;
  cursor: pointer;
  display: inline-flex;
  flex-shrink: 0;
  font-family: inherit;
  font-size: clamp(14px, .9524vw, 16px);
  font-weight: 400;
  height: clamp(46px, 3.0952vw, 52px);
  justify-content: center;
  line-height: 1;
  margin: 0 0 28px;
  min-width: clamp(150px, 10.119vw, 170px);
  padding: clamp(12px, .8333vw, 14px) clamp(28px, 2.381vw, 40px);
  transition: background .2s, border-color .2s, color .2s, box-shadow .2s;
  white-space: nowrap;
}

.landing__cta:hover {
  background: #ffffffeb;
  border-color: #fff;
  box-shadow: 0 4px 12px -2px #0003, 0 0 10px #ffffffd9, 0 0 22px #ffffff80;
  color: #000;
}

.landing__beian {
  max-width: 960px;
  padding: 0 clamp(20px, 2.8571vw, 48px) clamp(14px, 2vw, 22px);
  pointer-events: auto;
  width: 100%;
}

.landing__company-name {
  color: #ffffff8c;
  font-size: 12px;
  margin: 0 0 8px;
  overflow-wrap: anywhere;
  text-align: center;
}

.landing__company-name:last-child { margin-bottom: 0; }

@media (max-width: 767px) {
  .landing__company-name { font-size: 11px; }
}
</style>
