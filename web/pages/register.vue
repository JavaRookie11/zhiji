<script setup lang="ts">
import { errText } from '~/composables/useApi'

interface DocItem {
  id: number
  doc_type: string
  version: string
  title: string
  content_url: string
}

const { request } = useApi()
const { setSession } = useAuth()
const router = useRouter()
const route = useRoute()

/** 注册后回到来源页；没有来源就去工作台。 */
function afterRegister() {
  const redirect = String(route.query.redirect || '')
  router.push(redirect.startsWith('/') ? redirect : '/workspace')
}
const assetUrl = useAssetUrl()

const docs = ref<DocItem[]>([])
const agreed = ref<string[]>([])
const phone = ref('')
const password = ref('')
const nickname = ref('')
const loadingDocs = ref(false)
const submitting = ref(false)
const errorMsg = ref('')

const phoneOk = computed(() => /^1[3-9]\d{9}$/.test(phone.value.trim()))
const allAgreed = computed(
  () => docs.value.length > 0 && docs.value.every((d) => agreed.value.indexOf(d.doc_type) >= 0)
)

function toggle(docType: string) {
  const i = agreed.value.indexOf(docType)
  if (i >= 0) agreed.value.splice(i, 1)
  else agreed.value.push(docType)
}

onMounted(async () => {
  loadingDocs.value = true
  try {
    docs.value = await request<DocItem[]>('/site-documents/current', { auth: false })
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    loadingDocs.value = false
  }
})

async function submit() {
  errorMsg.value = ''
  if (!phoneOk.value) {
    errorMsg.value = '请输入正确的 11 位手机号'
    return
  }
  if (password.value.length < 6) {
    errorMsg.value = '密码至少 6 位'
    return
  }
  if (!allAgreed.value) {
    errorMsg.value = '请阅读并勾选全部协议'
    return
  }
  submitting.value = true
  try {
    const body: Record<string, any> = {
      phone: phone.value.trim(),
      password: password.value,
      doc_consents: agreed.value.slice()
    }
    const name = nickname.value.trim()
    if (name) body.display_name = name
    const data = await request<any>('/auth/register', { method: 'POST', auth: false, body })
    setSession(data.access_token, data.refresh_token, data.user)
    afterRegister()
  } catch (e) {
    errorMsg.value = errText(e)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="page-narrow">
    <NuxtLink to="/" class="back-home">← 返回首页</NuxtLink>
    <div style="text-align: center; margin-bottom: 22px">
      <div style="font-size: 24px; font-weight: 700" class="gradient-text">注册账号</div>
      <div class="muted small" style="margin-top: 6px">躬行元跞 · 知几，让未来触手可及</div>
    </div>

    <div class="card">
      <div v-if="errorMsg" class="alert alert-error">{{ errorMsg }}</div>

      <div class="field">
        <label class="label">手机号</label>
        <input v-model="phone" class="input" type="tel" maxlength="11" placeholder="11 位手机号">
      </div>
      <div class="field">
        <label class="label">密码</label>
        <input v-model="password" class="input" type="password" placeholder="至少 6 位">
      </div>
      <div class="field">
        <label class="label">昵称（选填）</label>
        <input v-model="nickname" class="input" type="text" maxlength="64" placeholder="展示名称">
      </div>

      <div class="field">
        <label class="label">服务协议</label>
        <div v-if="loadingDocs" class="muted small">协议加载中…</div>
        <div v-else-if="!docs.length" class="muted small">未获取到协议，可稍后重试</div>
        <div v-else class="doc-list">
          <label v-for="d in docs" :key="d.doc_type" class="doc-item">
            <input
              type="checkbox"
              :checked="agreed.indexOf(d.doc_type) >= 0"
              @change="toggle(d.doc_type)"
            >
            <span>
              <a :href="assetUrl(d.content_url)" target="_blank" rel="noopener">{{ d.title }}</a>
              <span class="mute-2 small">{{ d.version }}</span>
            </span>
          </label>
        </div>
      </div>

      <button class="btn btn-primary btn-block" :disabled="submitting || !allAgreed" @click="submit">
        {{ submitting ? '注册中…' : '注册并登录' }}
      </button>

      <hr class="sep">
      <div class="small muted" style="text-align: center">
        已有账号？<NuxtLink to="/login">去登录</NuxtLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.back-home { display: inline-block; margin-bottom: 14px; font-size: 12px; color: var(--text-dim); text-decoration: none; }
.back-home:hover { color: var(--text); text-decoration: none; }
.doc-list { display: flex; flex-direction: column; gap: 8px; }
.doc-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  cursor: pointer;
  line-height: 1.5;
}
.doc-item input { margin-top: 3px; accent-color: #5b6cff; }
</style>
