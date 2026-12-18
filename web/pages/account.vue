<script setup lang="ts">
import { errText } from '~/composables/useApi'
import { useAccount } from '~/composables/useAccount'

definePageMeta({ middleware: 'auth' })

const {
  me,
  loading,
  errorMsg,
  loadMe,
  updateNickname,
  uploadAvatar,
  sendBindCode,
  changePhone,
  logout
} = useAccount()

const assetUrl = useAssetUrl()

const nickname = ref('')
const nicknameMsg = ref('')
const nicknameError = ref(false)
const nicknameSaving = ref(false)

const avatarMsg = ref('支持 png / jpg / jpeg / webp，≤ 5MB')
const avatarError = ref(false)
const uploading = ref(false)

const newPhone = ref('')
const smsCode = ref('')
const smsHint = ref('输入新手机号后点击「获取验证码」')
const smsSent = ref(false)
const devCode = ref('')
const phoneMsg = ref('')
const phoneError = ref(false)
const sending = ref(false)
const submitting = ref(false)
const cooldown = ref(0)

const pageMsg = ref('资料已同步')

let timer: any = null

const avatarUrl = computed(() => (me.value?.user.avatar_url ? assetUrl(me.value.user.avatar_url) : ''))
const initial = computed(() => {
  const name = (me.value?.user.nickname || '').trim()
  if (name) return name.slice(0, 1).toUpperCase()
  const phone = (me.value?.user.phone || '').trim()
  return phone ? phone.slice(-2) : 'U'
})

function fmtTime(s: string | null | undefined): string {
  if (!s) return '—'
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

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

onMounted(async () => {
  await loadMe()
  if (me.value) nickname.value = me.value.user.nickname || ''
})

async function onAvatarChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploading.value = true
  avatarMsg.value = '上传中…'
  avatarError.value = false
  try {
    const data = await uploadAvatar(file)
    avatarMsg.value = '头像已更新（' + (data.width || '?') + '×' + (data.height || '?') + '，'
      + Math.round((data.size_bytes || 0) / 1024) + 'KB）'
    pageMsg.value = '头像已更新'
  } catch (err) {
    avatarMsg.value = errText(err)
    avatarError.value = true
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function saveNickname() {
  nicknameMsg.value = ''
  nicknameError.value = false
  const name = nickname.value.trim()
  if (!name) {
    nicknameMsg.value = '昵称不能为空'
    nicknameError.value = true
    return
  }
  nicknameSaving.value = true
  try {
    const data = await updateNickname(name)
    nickname.value = data.nickname
    nicknameMsg.value = '昵称已保存'
    pageMsg.value = '昵称已保存'
  } catch (e) {
    nicknameMsg.value = errText(e)
    nicknameError.value = true
  } finally {
    nicknameSaving.value = false
  }
}

async function sendSmsCode() {
  phoneMsg.value = ''
  phoneError.value = false
  const phone = newPhone.value.trim()
  if (!/^1[3-9]\d{9}$/.test(phone)) {
    phoneMsg.value = '请输入正确的 11 位手机号'
    phoneError.value = true
    return
  }
  if (cooldown.value > 0) {
    phoneMsg.value = '验证码发送太频繁，请 ' + cooldown.value + ' 秒后再试'
    phoneError.value = true
    return
  }
  sending.value = true
  try {
    const data = await sendBindCode(phone)
    devCode.value = data.dev_code || ''
    smsSent.value = true
    if (devCode.value) {
      smsHint.value = 'mock 通道直接显示验证码：' + devCode.value
    } else {
      smsHint.value = '验证码已发送，请在 ' + data.expires_in + ' 秒内输入'
    }
    phoneMsg.value = smsHint.value
    phoneError.value = false
    startCooldown(60)
  } catch (e) {
    devCode.value = ''
    smsSent.value = false
    phoneMsg.value = errText(e)
    phoneError.value = true
    smsHint.value = phoneMsg.value
  } finally {
    sending.value = false
  }
}

async function submitPhoneChange() {
  phoneMsg.value = ''
  phoneError.value = false
  const oldPhone = (me.value?.user.phone || '').trim()
  const target = newPhone.value.trim()
  const code = smsCode.value.trim()
  if (!/^1[3-9]\d{9}$/.test(target)) {
    phoneMsg.value = '请输入正确的新手机号'
    phoneError.value = true
    return
  }
  if (!code) {
    phoneMsg.value = '请输入验证码'
    phoneError.value = true
    return
  }
  submitting.value = true
  try {
    const data = await changePhone(oldPhone, target, code)
    phoneMsg.value = '手机号已换绑为 ' + data.phone
    phoneError.value = false
    newPhone.value = ''
    smsCode.value = ''
    smsSent.value = false
    devCode.value = ''
    smsHint.value = '换绑成功，请重新登录其它设备'
    pageMsg.value = '手机号已换绑'
  } catch (e) {
    phoneMsg.value = errText(e)
    phoneError.value = true
  } finally {
    submitting.value = false
  }
}

async function onLogout() {
  await logout()
}
</script>

<template>
  <div class="page">
    <header class="card page-head">
      <div>
        <h1 class="page-title">个人中心</h1>
        <div class="muted small">账号资料、头像与手机号换绑</div>
      </div>
      <div class="head-right">
        <button class="btn btn-sm btn-ghost" :disabled="loading" @click="loadMe">
          {{ loading ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <div class="msg" data-testid="acct-msg">
      <span v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</span>
      <span v-else class="muted small">{{ pageMsg }}</span>
    </div>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />账号信息</h2>
        <span class="card-sub">登录后可见完整资料</span>
      </div>

      <div class="profile">
        <div class="avatar-box">
          <img
            v-if="avatarUrl"
            class="avatar-img"
            data-testid="acct-avatar"
            :src="avatarUrl"
            alt="头像"
          >
          <div v-else class="avatar-fallback" data-testid="acct-avatar">{{ initial }}</div>
        </div>

        <div class="profile-info">
          <div class="info-row">
            <span class="muted small">手机号</span>
            <b class="mono" data-testid="acct-phone">{{ me ? me.user.phone : '—' }}</b>
          </div>
          <div class="info-row">
            <span class="muted small">注册时间</span>
            <b class="mono">{{ fmtTime(me?.user.created_at) }}</b>
          </div>
          <div class="info-row">
            <span class="muted small">可用积分</span>
            <b class="mono">{{ me ? me.credit_summary.available_points : '—' }}</b>
          </div>
          <div class="info-row">
            <span class="muted small">冻结积分</span>
            <b class="mono">{{ me ? me.credit_summary.frozen_points : '—' }}</b>
          </div>
          <div class="info-row">
            <span class="muted small">订阅</span>
            <b v-if="me?.subscription" class="mono">
              {{ me.subscription.product_code }} · 到期 {{ fmtTime(me.subscription.current_period_end) }}
            </b>
            <b v-else class="mono muted">未订阅</b>
          </div>
          <div class="info-row">
            <span class="muted small">登录方式</span>
            <b class="mono">手机号</b>
          </div>
        </div>
      </div>

      <div class="quick">
        <NuxtLink class="btn btn-sm" to="/credits" data-testid="acct-quick-credits">积分明细</NuxtLink>
        <NuxtLink class="btn btn-sm btn-primary" to="/packages" data-testid="acct-quick-packages">充值 / 订阅</NuxtLink>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />头像</h2>
        <span class="card-sub">上传后立即替换</span>
      </div>

      <div class="field">
        <label class="label">上传头像</label>
        <input
          class="input file-input"
          data-testid="acct-avatar-input"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          :disabled="uploading"
          @change="onAvatarChange"
        >
        <div class="small" :class="avatarError ? 'danger-text' : 'mute-2'" style="margin-top: 6px" data-testid="acct-avatar-msg">
          {{ avatarMsg }}
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />昵称</h2>
        <span class="card-sub">保存后同步到本地登录态</span>
      </div>

      <div class="field">
        <label class="label">昵称</label>
        <div class="row">
          <input
            v-model="nickname"
            class="input"
            data-testid="acct-nickname"
            type="text"
            maxlength="64"
            placeholder="请输入昵称"
          >
          <button
            class="btn btn-primary save-btn"
            data-testid="acct-nickname-save"
            :disabled="nicknameSaving"
            @click="saveNickname"
          >
            {{ nicknameSaving ? '保存中…' : '保存' }}
          </button>
        </div>
        <div class="small" :class="nicknameError ? 'danger-text' : 'mute-2'" style="margin-top: 6px" data-testid="acct-nickname-msg">
          {{ nicknameMsg }}
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />换绑手机号</h2>
        <span class="card-sub">验证码发送到新手机号</span>
      </div>

      <div class="field">
        <label class="label">新手机号</label>
        <input
          v-model="newPhone"
          class="input"
          data-testid="acct-new-phone"
          type="tel"
          maxlength="11"
          placeholder="请输入新的 11 位手机号"
        >
      </div>

      <div class="field">
        <label class="label">验证码</label>
        <div class="row">
          <input
            v-model="smsCode"
            class="input"
            data-testid="acct-sms-code"
            type="text"
            inputmode="numeric"
            maxlength="6"
            placeholder="6 位验证码"
          >
          <button
            class="btn save-btn"
            data-testid="acct-sms-send"
            :disabled="sending"
            @click="sendSmsCode"
          >
            {{ sending ? '发送中…' : cooldown > 0 ? cooldown + ' s 后重发' : '获取验证码' }}
          </button>
        </div>
        <div class="small mute-2" style="margin-top: 6px" data-testid="acct-sms-code-hint">
          {{ smsHint }}
        </div>
      </div>

      <button
        class="btn btn-primary btn-block"
        data-testid="acct-phone-submit"
        :disabled="submitting"
        @click="submitPhoneChange"
      >
        {{ submitting ? '提交中…' : '确认换绑' }}
      </button>

      <div class="small" :class="phoneError ? 'danger-text' : 'mute-2'" style="margin-top: 8px" data-testid="acct-phone-msg">
        {{ phoneMsg }}
      </div>
    </section>

    <section class="card">
      <div class="card-head">
        <h2 class="card-title"><span class="dot" />退出登录</h2>
        <span class="card-sub">吊销 refresh token 并清空本地会话</span>
      </div>
      <button class="btn danger-btn" data-testid="acct-logout" @click="onLogout">
        退出登录
      </button>
    </section>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.page-title { font-size: 18px; font-weight: 700; margin: 0; }
.head-right { display: flex; align-items: center; gap: 12px; }

.msg { min-height: 20px; }
.msg .alert { margin-bottom: 0; }

.profile { display: flex; gap: 20px; flex-wrap: wrap; align-items: flex-start; }
.avatar-box {
  width: 88px;
  height: 88px;
  border-radius: 50%;
  overflow: hidden;
  border: 1px solid var(--border);
  background: var(--bg-soft);
  flex: 0 0 auto;
}
.avatar-img { width: 100%; height: 100%; object-fit: cover; display: block; }
.avatar-fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 30px;
  font-weight: 700;
  background: var(--grad);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.profile-info { flex: 1; min-width: 240px; display: flex; flex-direction: column; gap: 8px; }
.info-row { display: flex; align-items: baseline; gap: 12px; }
.info-row .small { width: 64px; flex: 0 0 auto; }
.quick { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }

.file-input { padding: 8px 10px; font-size: 13px; cursor: pointer; }
.save-btn { flex: 0 0 108px; }
.danger-text { color: var(--danger); }
.danger-btn {
  color: #fca5a5;
  border-color: rgba(248, 113, 113, .45);
  background: rgba(248, 113, 113, .1);
}
.danger-btn:hover:not(:disabled) { border-color: var(--danger); }
</style>
