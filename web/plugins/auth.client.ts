// 客户端启动时把 localStorage 里的 token / 用户信息恢复进全局 state。
export default defineNuxtPlugin(() => {
  useAuth().restore()
})
