<script setup lang="ts">
import { errText } from '~/composables/useApi'

const { request } = useApi()
const { setSession } = useAuth()
const router = useRouter()
const route = useRoute()

/** 登录后回到来源页；没有来源就去工作台（首页是公开落地页）。 */
function afterLogin() {
  const redirect = String(route.query.redirect || '')
  router.push(redirect.startsWith('/') ? redirect : '/workspace')
}

const tab = ref<'password' | 'sms'>('password')
const phone = ref('')
const password = ref('')
const code = ref('')
const devCode = ref('')
const cooldown = ref(0)
const submitting = ref(false)
const sending = ref(false)
const errorMsg = ref('')
const infoMsg = ref('')

let timer: any = null

function startCooldown(sec: number) {
  cooldown.value = sec
  if (timer) clearInterval(timer)
  timer = setInterval(() => {
    cooldown.value -= 1
    if (cooldown.value <= 0 && timer) {
      clearInterval(timer)
      timer = null
    }
  }, 1000)
}

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})

function switchTab(next: 'password' | 'sms') {
  tab.value = next
  errorMsg.value = ''
  infoMsg.value = ''
  devCode.value = ''
}

const phoneOk = computed(() => /^1[3-9]\d{9}$/.test(phone.value.trim()))

async function submitPassword() {
  errorMsg.value = ''
  infoMsg.value = ''
  if (!phoneOk.value) {
    errorMsg.value = '请输入正确的 11 位手机号'
    return
  }
  if (!password.value) {
    errorMsg.value = '请输入密码'
    return
  }
  submitting.value = true
  try {
    const data = await request<any>('/auth/login', {
      method: 'POST',
      auth: false,
      body: { phone: phone.value.trim(), password: password.value }
    })
    setSession(data.access_token, data.refresh_token, data.user)
    afterLogin()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    submitting.value = false
  }
}

async function sendCode() {
  errorMsg.value = ''
  infoMsg.value = ''
  if (!phoneOk.value) {
    errorMsg.value = '请输入正确的 11 位手机号'
    return
  }
  sending.value = true
  try {
    const data = await request<any>('/auth/sms/send', {
      method: 'POST',
      auth: false,
      body: { phone: phone.value.trim(), scene: 'login' }
    })
    devCode.value = data.dev_code || ''
    infoMsg.value = '验证码已发送，' + data.expires_in + ' 秒内有效'
    startCooldown(60)
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    sending.value = false
  }
}

async function submitSms() {
  errorMsg.value = ''
  infoMsg.value = ''
  if (!phoneOk.value) {
    errorMsg.value = '请输入正确的 11 位手机号'
    return
  }
  if (!code.value.trim()) {
    errorMsg.value = '请输入验证码'
    return
  }
  submitting.value = true
  try {
    const data = await request<any>('/auth/sms/login', {
      method: 'POST',
      auth: false,
      body: { phone: phone.value.trim(), code: code.value.trim(), doc_consents: [] }
    })
    setSession(data.access_token, data.refresh_token, data.user)
    afterLogin()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page-narrow">
    <NuxtLink to="/" class="back-home" data-testid="login-home">← 返回首页</NuxtLink>
    <div style="text-align: center; margin-bottom: 22px">
      <div style="font-size: 24px; font-weight: 700" class="gradient-text">躬行元跞</div>
      <div class="muted small" style="margin-top: 6px">知几 · AI 短剧创作平台</div>
    </div>

    <div class="card">
      <div class="card-head">
        <div class="tabs">
          <button class="tab" :class="{ on: tab === 'password' }" @click="switchTab('password')">密码登录</button>
          <button class="tab" :class="{ on: tab === 'sms' }" @click="switchTab('sms')">验证码登录</button>
        </div>
      </div>

      <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>
      <div v-if="infoMsg" class="alert alert-info">{{ infoMsg }}</div>

      <div class="field">
        <label class="label">手机号</label>
        <input v-model="phone" class="input" type="tel" maxlength="11" placeholder="11 位手机号" autocomplete="username" data-testid="login-phone">
      </div>

      <template v-if="tab === 'password'">
        <div class="field">
          <label class="label">密码</label>
          <input v-model="password" class="input" type="password" placeholder="请输入密码" autocomplete="current-password" data-testid="login-password">
        </div>
        <button class="btn btn-primary btn-block" :disabled="submitting" data-testid="login-submit" @click="submitPassword">
          {{ submitting ? '登录中…' : '登录' }}
        </button>
      </template>

      <template v-else>
        <div class="field">
          <label class="label">验证码</label>
          <div class="row">
            <input v-model="code" class="input" type="text" inputmode="numeric" maxlength="6" placeholder="6 位验证码">
            <button class="btn" style="flex: 0 0 128px" :disabled="sending || cooldown > 0" @click="sendCode">
              {{ cooldown > 0 ? cooldown + ' s 后重发' : sending ? '发送中…' : '获取验证码' }}
            </button>
          </div>
        </div>
        <div v-if="devCode" class="alert alert-warn">
          开发环境 mock 短信通道，验证码为 <b class="mono">{{ devCode }}</b>
        </div>
        <button class="btn btn-primary btn-block" :disabled="submitting" @click="submitSms">
          {{ submitting ? '登录中…' : '登录 / 注册' }}
        </button>
      </template>

      <hr class="sep">
      <div class="small muted" style="text-align: center">
        还没有账号？<NuxtLink to="/register">立即注册</NuxtLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tabs { display: flex; gap: 8px; }
.back-home { display: inline-block; margin-bottom: 14px; font-size: 12px; color: var(--text-dim); text-decoration: none; }
.back-home:hover { color: var(--text); text-decoration: none; }
.tab {
  border: 1px solid var(--border);
  background: var(--panel-2);
  color: var(--text-dim);
  border-radius: 999px;
  padding: 5px 16px;
  font-size: 13px;
  cursor: pointer;
  font-family: inherit;
}
.tab.on { background: rgba(91, 108, 255, .16); border-color: var(--brand-1); color: #dbe2ff; }
</style>
