<script setup lang="ts">
// 列表 / 详情的加载占位：占住和真实内容差不多的高度，避免数据回来时布局跳动。
withDefaults(
  defineProps<{ variant?: 'cards' | 'rows' | 'block'; count?: number }>(),
  { variant: 'cards', count: 6 }
)
</script>

<template>
  <div
    class="sk"
    :class="{ 'sk-cards': variant === 'cards', 'sk-rows': variant === 'rows' }"
    role="status"
    aria-live="polite"
    aria-busy="true"
  >
    <span class="sr-only">加载中</span>
    <template v-if="variant === 'cards'">
      <div v-for="i in count" :key="i" class="sk-card">
        <div class="sk-thumb" />
        <div class="sk-line sk-w60" />
        <div class="sk-line sk-w40" />
      </div>
    </template>
    <template v-else-if="variant === 'rows'">
      <div v-for="i in count" :key="i" class="sk-row">
        <div class="sk-line sk-w40" />
        <div class="sk-line" />
      </div>
    </template>
    <template v-else>
      <div class="sk-line sk-w60" />
      <div class="sk-line sk-w80" />
      <div class="sk-line sk-w40" />
    </template>
  </div>
</template>
