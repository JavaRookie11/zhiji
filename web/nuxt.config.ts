export default defineNuxtConfig({
  compatibilityDate: '2025-01-01',
  // 纯前端演示：全部依赖 localStorage token + 客户端请求，关闭 SSR 最省事。
  ssr: false,
  devtools: { enabled: false },
  css: ['~/assets/css/main.css'],
  app: {
    head: {
      title: '躬行元跞 - AI 短剧创作平台',
      htmlAttrs: { lang: 'zh-CN' },
      meta: [
        { charset: 'utf-8' },
        { name: 'viewport', content: 'width=device-width, initial-scale=1' }
      ]
    }
  },
  runtimeConfig: {
    public: {
      // 后端 API 前缀
      apiBase: 'http://127.0.0.1:8000/api/v1',
      // 静态素材根地址（/static/...）
      assetBase: 'http://127.0.0.1:8000'
    }
  }
})
