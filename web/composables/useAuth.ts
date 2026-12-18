export const TOKEN_KEY = 'm0_access_token'
export const REFRESH_KEY = 'm0_refresh_token'
export const USER_KEY = 'm0_user'

export interface SessionUser {
  id: number
  phone: string
  nickname: string
}

export function useAuth() {
  const token = useState<string | null>('m0_token', () => null)
  const refreshToken = useState<string | null>('m0_refresh_token', () => null)
  const user = useState<SessionUser | null>('m0_user', () => null)

  function setSession(accessToken: string, refresh: string | null, u: SessionUser) {
    token.value = accessToken
    refreshToken.value = refresh
    user.value = u
    if (import.meta.client) {
      localStorage.setItem(TOKEN_KEY, accessToken)
      if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
      localStorage.setItem(USER_KEY, JSON.stringify(u))
    }
  }

  function clearSession() {
    token.value = null
    refreshToken.value = null
    user.value = null
    if (import.meta.client) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(REFRESH_KEY)
      localStorage.removeItem(USER_KEY)
    }
  }

  function restore() {
    if (!import.meta.client) return
    token.value = localStorage.getItem(TOKEN_KEY)
    refreshToken.value = localStorage.getItem(REFRESH_KEY)
    const raw = localStorage.getItem(USER_KEY)
    try {
      user.value = raw ? JSON.parse(raw) : null
    } catch {
      user.value = null
    }
  }

  return { token, refreshToken, user, setSession, clearSession, restore }
}
