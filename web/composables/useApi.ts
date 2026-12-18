// 统一 API 客户端：拼 base、注入 Bearer、解包 {code,message,data}、401 跳登录。
import { TOKEN_KEY, USER_KEY } from './useAuth'

export interface ApiErrorPayload {
  code: number
  message: string
  status: number
  data: Record<string, any> | null
}

export function isApiError(e: unknown): e is ApiErrorPayload {
  return !!e && typeof e === 'object' && 'code' in (e as any) && 'message' in (e as any)
}

export function errText(e: unknown): string {
  if (isApiError(e)) return e.message || '请求失败'
  if (e instanceof Error) return e.message
  return '未知错误'
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  auth?: boolean
  headers?: Record<string, string>
}

export function useApi() {
  const config = useRuntimeConfig()
  const router = useRouter()
  const apiBase = (config.public.apiBase as string).replace(/\/$/, '')

  async function request<T = any>(path: string, opts: RequestOptions = {}): Promise<T> {
    const headers: Record<string, string> = { ...(opts.headers || {}) }
    let body: BodyInit | undefined
    if (opts.body !== undefined) {
      if (typeof FormData !== 'undefined' && opts.body instanceof FormData) {
        // multipart 上传：boundary 要交给浏览器自己生成，不能手动设 Content-Type
        body = opts.body as unknown as BodyInit
      } else {
        headers['Content-Type'] = 'application/json'
        body = JSON.stringify(opts.body)
      }
    }
    if (opts.auth !== false && import.meta.client) {
      const token = localStorage.getItem(TOKEN_KEY)
      if (token) headers['Authorization'] = `Bearer ${token}`
    }

    let res: Response
    try {
      res = await fetch(`${apiBase}${path}`, {
        method: opts.method || 'GET',
        headers,
        body
      })
    } catch {
      throw {
        code: 0,
        message: `无法连接后端 ${apiBase}，请确认 API 服务已启动`,
        status: 0,
        data: null
      } satisfies ApiErrorPayload
    }

    let json: any = null
    try {
      json = await res.json()
    } catch {
      json = null
    }

    if (res.status === 401) {
      if (import.meta.client) {
        localStorage.removeItem(TOKEN_KEY)
        localStorage.removeItem(USER_KEY)
      }
      if (router.currentRoute.value.path !== '/login') {
        router.replace('/login')
      }
    }

    if (!res.ok || (json && typeof json.code === 'number' && json.code !== 0)) {
      throw {
        code: json?.code ?? res.status,
        message: json?.message ?? `请求失败（HTTP ${res.status}）`,
        status: res.status,
        data: json?.data ?? null
      } satisfies ApiErrorPayload
    }

    return (json?.data ?? null) as T
  }

  return { request, apiBase }
}

/** 把后端返回的相对素材路径拼成绝对地址。 */
export function useAssetUrl() {
  const config = useRuntimeConfig()
  const base = (config.public.assetBase as string).replace(/\/$/, '')
  return (p: string | null | undefined): string => {
    if (!p) return ''
    if (/^https?:\/\//i.test(p) || p.startsWith('data:') || p.startsWith('blob:')) return p
    return base + (p.startsWith('/') ? p : '/' + p)
  }
}
