<script setup lang="ts">
// 参考站同款登录弹窗：手机号验证码登录（未注册自动注册）+ 微信扫码占位。
import { errText } from '~/composables/useApi'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits(['close', 'success'])

const { request } = useApi()
const { setSession } = useAuth()

const phone = ref('')
const code = ref('')
const devCode = ref('')
const errorMsg = ref('')
const sending = ref(false)
const submitting = ref(false)
const cooldown = ref(0)
const remember = ref(false)

let cooldownTimer: any = null

function reset() {
  phone.value = ''
  code.value = ''
  devCode.value = ''
  errorMsg.value = ''
  sending.value = false
  submitting.value = false
  cooldown.value = 0
  if (cooldownTimer) clearInterval(cooldownTimer)
  cooldownTimer = null
}

function startCooldown(sec: number) {
  cooldown.value = sec
  if (cooldownTimer) clearInterval(cooldownTimer)
  cooldownTimer = setInterval(() => {
    cooldown.value -= 1
    if (cooldown.value <= 0) {
      clearInterval(cooldownTimer)
      cooldownTimer = null
    }
  }, 1000)
}

const phoneOk = computed(() => /^1[3-9]\d{9}$/.test(phone.value.trim()))

async function sendCode() {
  errorMsg.value = ''
  if (!phoneOk.value) {
    errorMsg.value = '请输入正确的 11 位手机号'
    return
  }
  if (cooldown.value > 0 || sending.value) return
  sending.value = true
  try {
    const data = await request<any>('/auth/sms/send', {
      method: 'POST',
      auth: false,
      body: { phone: phone.value.trim(), scene: 'login' }
    })
    devCode.value = data.dev_code || ''
    if (devCode.value) code.value = devCode.value
    startCooldown(60)
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    sending.value = false
  }
}

async function submit() {
  errorMsg.value = ''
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
    emit('success')
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    submitting.value = false
  }
}

function close() {
  emit('close')
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') close()
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      reset()
      document.body.style.overflow = 'hidden'
      window.addEventListener('keydown', onKeydown)
    } else {
      document.body.style.overflow = ''
      window.removeEventListener('keydown', onKeydown)
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  window.removeEventListener('keydown', onKeydown)
  if (cooldownTimer) clearInterval(cooldownTimer)
})
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="auth-backdrop" data-testid="auth-modal" @click.self="close">
      <div class="auth-panel" role="dialog" aria-modal="true" aria-labelledby="auth-title">
        <button type="button" class="auth-close" aria-label="关闭" data-testid="auth-close" @click="close">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M18 6 6 18" /><path d="m6 6 12 12" />
          </svg>
        </button>

        <div class="auth-scroll">
          <div class="auth-header">
            <h2 id="auth-title" class="auth-title">欢迎回来</h2>
            <p class="auth-sub">请登录您的 躬行元跞 账号</p>
          </div>

          <div class="auth-split">
            <div class="auth-col auth-col--sms">
              <h3 class="auth-section-title">手机号登录</h3>

              <div v-if="errorMsg" class="auth-alert">{{ errorMsg }}</div>

              <div class="auth-field">
                <label class="auth-label" for="auth-phone">手机号</label>
                <div class="auth-phone-row">
                  <span class="auth-prefix">+86</span>
                  <input
                    id="auth-phone"
                    v-model="phone"
                    class="auth-input"
                    type="tel"
                    maxlength="11"
                    placeholder="请输入手机号"
                    autocomplete="tel"
                    data-testid="auth-phone"
                  >
                </div>
              </div>

              <div class="auth-field">
                <label class="auth-label" for="auth-code">验证码</label>
                <div class="auth-code-row">
                  <input
                    id="auth-code"
                    v-model="code"
                    class="auth-input"
                    type="text"
                    inputmode="numeric"
                    maxlength="6"
                    placeholder="请输入验证码"
                    data-testid="auth-code"
                  >
                  <button
                    type="button"
                    class="auth-code-btn"
                    :disabled="sending || cooldown > 0"
                    data-testid="auth-send-code"
                    @click="sendCode"
                  >
                    {{ cooldown > 0 ? cooldown + 's' : sending ? '发送中…' : '获取验证码' }}
                  </button>
                </div>
                <div v-if="devCode" class="auth-devcode" data-testid="auth-dev-code">mock 验证码：{{ devCode }}</div>
              </div>

              <div class="auth-field">
                <label class="auth-label" for="auth-invite">推荐码（选填）</label>
                <input id="auth-invite" class="auth-input" type="text" placeholder="如有推荐码请填写" >
              </div>

              <label class="auth-remember">
                <input v-model="remember" type="checkbox" >
                记住我
              </label>

              <button type="button" class="auth-submit" :disabled="submitting" data-testid="auth-submit" @click="submit">
                {{ submitting ? '登录中…' : '登录 / 注册' }}
              </button>
              <p class="auth-foot">未注册手机号将自动注册</p>
            </div>

            <div class="auth-divider" />

            <div class="auth-col auth-col--wechat">
              <h3 class="auth-section-title">微信扫码登录</h3>
              <div class="auth-qr" data-testid="auth-qr">
                <img src="/landing/wechat-qr.png" alt="微信登录暂未接入" >
              </div>
              <p class="auth-qr-text">使用微信扫码快捷登录</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.auth-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9000;
  background: rgba(0, 0, 0, .65);
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  font-family: 'Noto Sans SC', ui-sans-serif, system-ui, -apple-system, sans-serif;
}

.auth-panel {
  position: relative;
  width: min(720px, calc(100vw - 32px));
  max-height: min(90vh, 760px);
  background: #141414;
  border: 1px solid rgba(255, 255, 255, .08);
  border-radius: 14px;
  box-shadow: 0 24px 70px rgba(0, 0, 0, .5);
  color: #fff;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.auth-close {
  position: absolute;
  right: 16px;
  top: 16px;
  z-index: 3;
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: 9999px;
  background: transparent;
  color: rgba(255, 255, 255, .55);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background .15s, color .15s;
}

.auth-close:hover {
  background: rgba(255, 255, 255, .08);
  color: #fff;
}

.auth-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 36px 28px 30px;
}

.auth-header {
  text-align: center;
  margin-bottom: 30px;
}

.auth-title {
  margin: 0 0 8px;
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -.02em;
}

.auth-sub {
  margin: 0;
  font-size: 14px;
  color: rgba(255, 255, 255, .55);
}

.auth-split {
  display: flex;
  align-items: stretch;
}

.auth-col {
  flex: 1;
  min-width: 0;
}

.auth-col--sms {
  padding-right: 28px;
}

.auth-col--wechat {
  padding-left: 42px;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.auth-divider {
  width: 1px;
  background: rgba(255, 255, 255, .08);
  flex: 0 0 1px;
}

.auth-section-title {
  margin: 0 0 24px;
  font-size: 14px;
  font-weight: 600;
  text-align: center;
  color: #fff;
}

.auth-field {
  margin-bottom: 20px;
}

.auth-label {
  display: block;
  margin-bottom: 8px;
  font-size: 13px;
  color: rgba(255, 255, 255, .55);
}

.auth-phone-row,
.auth-code-row {
  display: flex;
  gap: 10px;
  align-items: center;
}

.auth-prefix {
  flex: 0 0 48px;
  height: 47px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #111;
  border: 1px solid rgba(255, 255, 255, .08);
  border-radius: 8px;
  color: rgba(255, 255, 255, .75);
  font-size: 14px;
}

.auth-input {
  width: 100%;
  min-width: 0;
  height: 47px;
  padding: 12px 14px;
  background: #111;
  border: 1px solid rgba(255, 255, 255, .08);
  border-radius: 8px;
  color: #fff;
  font-size: 14px;
  font-family: inherit;
  outline: none;
  transition: border-color .15s;
}

.auth-input::placeholder { color: rgba(255, 255, 255, .3); }
.auth-input:focus { border-color: rgba(124, 58, 237, .65); }

.auth-code-btn {
  flex: 0 0 91px;
  height: 44px;
  padding: 0 12px;
  background: #111;
  border: 1px solid rgba(255, 255, 255, .08);
  border-radius: 8px;
  color: rgba(255, 255, 255, .72);
  font-size: 13px;
  font-weight: 500;
  font-family: inherit;
  cursor: pointer;
  white-space: nowrap;
}

.auth-code-btn:disabled { opacity: .5; cursor: not-allowed; }

.auth-devcode {
  margin-top: 6px;
  font-size: 12px;
  color: #fbbf24;
}

.auth-remember {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 6px 0 20px;
  font-size: 13px;
  color: rgba(255, 255, 255, .72);
  cursor: pointer;
}

.auth-remember input { accent-color: #5b6cff; width: 14px; height: 14px; }

.auth-submit {
  width: 100%;
  height: 48px;
  border: 0;
  border-radius: 9999px;
  background: linear-gradient(135deg, #5b6cff, #7c3aed);
  color: #fff;
  font-size: 14px;
  font-weight: 500;
  font-family: inherit;
  cursor: pointer;
  transition: opacity .15s;
}

.auth-submit:hover:not(:disabled) { opacity: .92; }
.auth-submit:disabled { opacity: .55; cursor: not-allowed; }

.auth-foot {
  margin: 16px 0 0;
  text-align: center;
  font-size: 12px;
  color: rgba(255, 255, 255, .35);
}

.auth-alert {
  margin-bottom: 14px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(248, 113, 113, .12);
  border: 1px solid rgba(248, 113, 113, .3);
  color: #fca5a5;
  font-size: 12px;
}

.auth-qr {
  position: relative;
  width: 158px;
  height: 158px;
  background: #fff;
  border-radius: 6px;
  padding: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.auth-qr img {
  width: 138px;
  height: 138px;
  display: block;
}

.auth-qr-text {
  margin: 16px 0 0;
  font-size: 12px;
  color: rgba(255, 255, 255, .45);
  text-align: center;
}

@media (max-width: 767px) {
  .auth-split { flex-direction: column; }
  .auth-divider { display: none; }
  .auth-col--sms { padding-right: 0; }
  .auth-col--wechat { display: none; }
  .auth-scroll { padding: 30px 18px 22px; }
}
</style>
