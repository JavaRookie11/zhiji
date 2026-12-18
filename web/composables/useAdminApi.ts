// 后台（运营）API 客户端：与普通用户 token 完全独立。
// - token 存 localStorage：m1_admin_token（不复用 m0_access_token）
// - 401 → 清理本地 token 并跳转 /admin/login
// - 403 → 抛出后端 message（后端文案为「需要角色：…」）
// 后端接口前缀与普通用户一致：/api/v1/admin/**

export const ADMIN_TOKEN_KEY = 'm1_admin_token'
export const ADMIN_USER_KEY = 'm1_admin_user'

/** 允许写操作（新增 / 修改 / 下线 / 改价）的角色 */
export const ADMIN_WRITE_ROLES = ['super_admin', 'operator']

/** 角色中文标签 */
export const ADMIN_ROLE_LABELS: Record<string, string> = {
  super_admin: '超级管理员',
  operator: '运营专员',
  viewer: '只读用户',
  auditor: '只读审计员',
  readonly: '只读用户'
}

export interface AdminProfile {
  id: number
  username: string
  display_name: string | null
  role: string
}

export interface AdminApiError {
  code: number
  message: string
  status: number
  data: Record<string, any> | null
}

export interface AdminRequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  /** false 表示不带 Authorization（登录接口用） */
  auth?: boolean
}

export function isAdminApiError(e: unknown): e is AdminApiError {
  return !!e && typeof e === 'object' && 'code' in (e as any) && 'message' in (e as any)
}

export function adminErrText(e: unknown): string {
  if (isAdminApiError(e)) return e.message || '请求失败'
  if (e instanceof Error) return e.message
  return '未知错误'
}

/** 角色中文标签；未知角色按只读处理 */
export function adminRoleLabel(role?: string | null): string {
  if (!role) return '未知角色'
  return ADMIN_ROLE_LABELS[role] || ('只读角色（' + role + '）')
}

export function useAdminApi() {
  const config = useRuntimeConfig()
  const router = useRouter()
  const apiBase = (config.public.apiBase as string).replace(/\/$/, '')

  const token = useState<string | null>('m1_admin_token', () => null)
  const admin = useState<AdminProfile | null>('m1_admin_user', () => null)

  /** 从 localStorage 恢复 token 与管理员信息 */
  function restore() {
    if (!import.meta.client) return
    token.value = localStorage.getItem(ADMIN_TOKEN_KEY)
    const raw = localStorage.getItem(ADMIN_USER_KEY)
    try {
      admin.value = raw ? (JSON.parse(raw) as AdminProfile) : null
    } catch {
      admin.value = null
    }
  }

  function setSession(t: string, profile: AdminProfile | null) {
    token.value = t
    admin.value = profile
    if (import.meta.client) {
      localStorage.setItem(ADMIN_TOKEN_KEY, t)
      if (profile) localStorage.setItem(ADMIN_USER_KEY, JSON.stringify(profile))
      else localStorage.removeItem(ADMIN_USER_KEY)
    }
  }

  function clearSession() {
    token.value = null
    admin.value = null
    if (import.meta.client) {
      localStorage.removeItem(ADMIN_TOKEN_KEY)
      localStorage.removeItem(ADMIN_USER_KEY)
    }
  }

  /** 是否具备写权限（super_admin / operator） */
  const canWrite = computed(() => !!admin.value && ADMIN_WRITE_ROLES.indexOf(admin.value.role) !== -1)

  async function request<T = any>(path: string, opts: AdminRequestOptions = {}): Promise<T> {
    const headers: Record<string, string> = {}
    let body: string | undefined
    if (opts.body !== undefined) {
      headers['Content-Type'] = 'application/json'
      body = JSON.stringify(opts.body)
    }
    if (opts.auth !== false) {
      const t = (import.meta.client ? localStorage.getItem(ADMIN_TOKEN_KEY) : null) || token.value
      if (t) headers['Authorization'] = 'Bearer ' + t
    }

    let res: Response
    try {
      res = await fetch(apiBase + path, {
        method: opts.method || 'GET',
        headers,
        body
      })
    } catch {
      throw {
        code: 0,
        message: '无法连接后端 ' + apiBase + '，请确认 API 服务已启动',
        status: 0,
        data: null
      } satisfies AdminApiError
    }

    let json: any = null
    try {
      json = await res.json()
    } catch {
      json = null
    }

    if (res.status === 401) {
      clearSession()
      if (router.currentRoute.value.path !== '/admin/login') {
        router.replace('/admin/login')
      }
    }

    if (!res.ok || (json && typeof json.code === 'number' && json.code !== 0)) {
      throw {
        code: json?.code ?? res.status,
        message: json?.message ?? ('请求失败（HTTP ' + res.status + '）'),
        status: res.status,
        data: json?.data ?? null
      } satisfies AdminApiError
    }

    return (json?.data ?? null) as T
  }

  /** 拉取当前登录管理员（用于布局展示与角色判定） */
  async function fetchMe(): Promise<AdminProfile | null> {
    try {
      const me = await request<AdminProfile>('/admin/me')
      admin.value = me
      if (import.meta.client) localStorage.setItem(ADMIN_USER_KEY, JSON.stringify(me))
      return me
    } catch {
      return null
    }
  }

  return { request, apiBase, token, admin, canWrite, restore, setSession, clearSession, fetchMe }
}
