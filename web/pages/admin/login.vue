<template>
  <div class="login-shell">
    <div class="login-card">
      <div class="login-head">
        <div class="badge mono">ADMIN CONSOLE</div>
        <h1 class="login-title">运营后台</h1>
        <p class="login-sub mute-2 small">
          AI 短剧创作平台 · M1 模型与计价管理<br />
          本后台使用独立账号体系，与前台用户登录互不影响
        </p>
      </div>

      <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>

      <form @submit.prevent="submit">
        <div class="field">
          <label class="label">管理员账号</label>
          <input
            v-model="username"
            class="input mono"
            type="text"
            autocomplete="username"
            placeholder="请输入管理员账号"
          />
        </div>

        <div class="field">
          <label class="label">密码</label>
          <input
            v-model="password"
            class="input"
            type="password"
            autocomplete="current-password"
            placeholder="请输入密码"
          />
        </div>

        <button class="btn btn-primary btn-block" type="submit" :disabled="submitting">
          {{ submitting ? '登录中…' : '进入后台' }}
        </button>
      </form>

      <div class="login-foot mute-2 small">
        会话有效期 12 小时 · 写操作需要 super_admin / operator 角色
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useAdminApi, adminErrText } from '~/composables/useAdminApi'

definePageMeta({ layout: false })

const { request, setSession } = useAdminApi()
const router = useRouter()

const username = ref('')
const password = ref('')
const submitting = ref(false)
const errorMsg = ref('')

async function submit() {
  errorMsg.value = ''
  if (!username.value.trim()) {
    errorMsg.value = '请输入管理员账号'
    return
  }
  if (!password.value) {
    errorMsg.value = '请输入密码'
    return
  }

  submitting.value = true
  try {
    const data = await request<any>('/admin/auth/login', {
      method: 'POST',
      auth: false,
      body: { username: username.value.trim(), password: password.value }
    })
    setSession(data.token, data.admin || null)
    router.replace('/admin/models')
  } catch (e) {
    errorMsg.value = adminErrText(e)
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.login-shell {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background:
    radial-gradient(800px 460px at 50% -10%, rgba(124, 58, 237, 0.18), transparent 62%),
    radial-gradient(700px 420px at 10% 110%, rgba(91, 108, 255, 0.14), transparent 60%),
    #07090f;
}

.login-card {
  width: 420px;
  max-width: 100%;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 30px 28px 24px;
  box-shadow: 0 30px 80px rgba(0, 0, 0, .5);
}

.login-head { margin-bottom: 22px; }

.badge {
  display: inline-block;
  font-size: 11px;
  letter-spacing: .16em;
  color: #c7d2fe;
  background: rgba(91, 108, 255, .14);
  border: 1px solid rgba(91, 108, 255, .38);
  border-radius: 999px;
  padding: 3px 10px;
  margin-bottom: 12px;
}

.login-title { margin: 0 0 8px; font-size: 22px; font-weight: 700; letter-spacing: .5px; }
.login-sub { margin: 0; line-height: 1.7; }

.login-foot { margin-top: 18px; text-align: center; }
</style>
