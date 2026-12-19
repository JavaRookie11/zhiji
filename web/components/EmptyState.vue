<script setup lang="ts">
// 空态：图标 + 一句解释 + 主按钮（按钮走默认插槽，保证「点得到、真的能创建」）。
withDefaults(defineProps<{ icon?: string; title: string; desc?: string }>(), { icon: '✦' })
</script>

<template>
  <div class="state-box empty">
    <div class="state-icon" aria-hidden="true">{{ icon }}</div>
    <div class="state-title">{{ title }}</div>
    <div v-if="desc" class="state-desc">{{ desc }}</div>
    <slot />
  </div>
</template>
