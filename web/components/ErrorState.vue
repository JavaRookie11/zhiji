<script setup lang="ts">
// 错误态：说清楚失败原因，并给一个真的能重试的按钮。
defineProps<{ message: string }>()
const emit = defineEmits<{ (e: 'retry'): void }>()
</script>

<template>
  <div class="state-box empty is-error" role="alert">
    <div class="state-icon" aria-hidden="true">!</div>
    <div class="state-title">加载失败</div>
    <div class="state-desc">{{ message }}</div>
    <button class="btn btn-sm" type="button" @click="emit('retry')">重试</button>
  </div>
</template>
