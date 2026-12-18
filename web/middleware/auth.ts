import { TOKEN_KEY } from '~/composables/useAuth'

export default defineNuxtRouteMiddleware((to) => {
  if (!import.meta.client) return
  const token = localStorage.getItem(TOKEN_KEY)
  if (!token) {
    return navigateTo('/login?redirect=' + encodeURIComponent(to.fullPath))
  }
  const auth = useAuth()
  if (!auth.token.value) auth.token.value = token
})
