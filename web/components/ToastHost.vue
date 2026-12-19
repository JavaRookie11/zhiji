<script setup lang="ts">
// 全局提示容器：挂在布局里，页面只需要调 useToast()。
const { items, dismiss } = useToast()
</script>

<template>
  <div class="toast-host" role="status" aria-live="polite">
    <div
      v-for="t in items"
      :key="t.id"
      class="toast"
      :class="'toast-' + t.type"
      @click="dismiss(t.id)"
    >
      {{ t.text }}
    </div>
  </div>
</template>
