import { useAdminApi } from '~/composables/useAdminApi'

// 后台路由守卫：无后台 token 一律跳 /admin/login（登录页本身不拦）。
export default defineNuxtRouteMiddleware((to) => {
  if (to.path === '/admin/login') return
  if (!import.meta.client) return

  const api = useAdminApi()
  api.restore()
  if (!api.token.value) {
    return navigateTo('/admin/login')
  }
})
