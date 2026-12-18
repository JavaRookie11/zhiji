<template>
  <div class="card">
    <div class="empty">正在跳转到模型管理…</div>
  </div>
</template>

<script setup lang="ts">
definePageMeta({ layout: 'admin', middleware: ['admin'] })

const router = useRouter()

onMounted(() => {
  router.replace('/admin/models')
})
</script>
