// 账号域请求封装：/me 资料、头像上传、换绑手机号、登出。
// 只做「请求 + 本地登录态同步」，页面负责展示与文案。
import { errText } from '~/composables/useApi'
import { USER_KEY, useAuth, type SessionUser } from '~/composables/useAuth'

export interface AccountUser extends SessionUser {
  avatar_url?: string | null
}

export interface MeSubscription {
  product_code: string
  tier_key: string | null
  billing_cycle: string | null
  status: string
  current_period_start: string
  current_period_end: string
  cancel_at_period_end: boolean
}

export interface MePayload {
  user: {
    id: number
    phone: string
    nickname: string
    avatar_url: string | null
    created_at: string | null
  }
  credit_summary: {
    available_points: number
    frozen_points: number
  }
  subscription: MeSubscription | null
}

export interface AvatarResult {
  avatar_url: string
  width: number | null
  height: number | null
  size_bytes: number
}

export interface SmsSendResult {
  phone: string
  scene: string
  expires_in: number
  dev_code?: string | null
}

export interface PhoneChangeResult {
  id: number
  phone: string
}

export function useAccount() {
  const { request } = useApi()
  const { user, refreshToken, clearSession } = useAuth()
  const router = useRouter()

  const me = ref<MePayload | null>(null)
  const loading = ref(false)
  const errorMsg = ref('')

  /** 拉取当前账号资料（昵称 / 头像 / 手机号 / 积分摘要 / 订阅）。 */
  async function loadMe() {
    loading.value = true
    errorMsg.value = ''
    try {
      me.value = await request<MePayload>('/me')
    } catch (e) {
      errorMsg.value = errText(e)
      me.value = null
    } finally {
      loading.value = false
    }
  }

  /** 改昵称：只传要改的字段，后端返回最新的 nickname / avatar_url。 */
  async function updateNickname(nickname: string) {
    const data = await request<{ id: number; nickname: string; avatar_url: string | null }>('/me', {
      method: 'PATCH',
      body: { nickname }
    })
    if (me.value) {
      me.value.user = {
        ...me.value.user,
        nickname: data.nickname,
        avatar_url: data.avatar_url ?? me.value.user.avatar_url
      }
    }
    syncLocalUser({ nickname: data.nickname, avatar_url: data.avatar_url })
    return data
  }

  /** 上传头像（multipart，字段名固定 file），后端已落库并更新 users.avatar_url。 */
  async function uploadAvatar(file: File) {
    const fd = new FormData()
    fd.append('file', file)
    const data = await request<AvatarResult>('/me/avatar/upload', { method: 'POST', body: fd })
    if (me.value) me.value.user = { ...me.value.user, avatar_url: data.avatar_url }
    syncLocalUser({ avatar_url: data.avatar_url })
    return data
  }

  /** 发送换绑验证码（scene=bind，mock 通道会直接回 dev_code）。 */
  async function sendBindCode(phone: string) {
    return await request<SmsSendResult>('/auth/sms/send', {
      method: 'POST',
      auth: false,
      body: { phone, scene: 'bind' }
    })
  }

  /** 确认换绑：old_phone 必须是当前账号手机号，code 必须是发到新号上的 bind 验证码。 */
  async function changePhone(oldPhone: string, newPhone: string, code: string) {
    const data = await request<PhoneChangeResult>('/auth/phone/change', {
      method: 'POST',
      body: { old_phone: oldPhone, new_phone: newPhone, code }
    })
    if (me.value) me.value.user = { ...me.value.user, phone: data.phone }
    syncLocalUser({ phone: data.phone })
    return data
  }

  /** 登出：吊销 refresh_token，随后清本地会话并回登录页。 */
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
    // 退出后回公开首页，不要停在登录页；想继续用再从首页点登录。
    router.push('/')
  }

  /** 把改动的字段同步回本地登录态（useAuth 的 user + localStorage 里的 m0_user）。 */
  function syncLocalUser(patch: Partial<AccountUser>) {
    const cur = (user.value || { id: 0, phone: '', nickname: '' }) as AccountUser
    const next = { ...cur, ...patch } as AccountUser
    user.value = next
    if (import.meta.client) {
      localStorage.setItem(USER_KEY, JSON.stringify(next))
    }
  }

  return {
    me,
    loading,
    errorMsg,
    loadMe,
    updateNickname,
    uploadAvatar,
    sendBindCode,
    changePhone,
    logout,
    syncLocalUser
  }
}
