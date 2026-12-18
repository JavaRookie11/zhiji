<script setup lang="ts">
import type { MediaRecord } from '~/composables/useMediaRecords'

withDefaults(
  defineProps<{
    records: MediaRecord[]
    kind: 'image' | 'video'
  }>(),
  { kind: 'image' }
)

const emit = defineEmits<{
  (e: 'delete', record: MediaRecord): void
  (e: 'regenerate', record: MediaRecord): void
  (e: 'error', msg: string): void
}>()
</script>

<template>
  <div class="masonry">
    <MediaRecordCard
      v-for="r in records"
      :key="r.task_no"
      :record="r"
      :kind="kind"
      @delete="emit('delete', $event)"
      @regenerate="emit('regenerate', $event)"
      @error="emit('error', $event)"
    />
  </div>
</template>

<style scoped>
/* CSS 多列实现瀑布流：卡片按列高自动排列（右侧记录区约占 60% 宽，默认两列） */
.masonry { column-count: 2; column-gap: 14px; }
@media (max-width: 1080px) { .masonry { column-count: 3; } }
@media (max-width: 780px) { .masonry { column-count: 2; } }
@media (max-width: 560px) { .masonry { column-count: 1; } }
</style>
