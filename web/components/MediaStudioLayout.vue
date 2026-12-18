<template>
  <div class="ms-grid">
    <div class="ms-tool">
      <slot name="tool" />
    </div>
    <div class="ms-records">
      <slot name="records" />
    </div>
  </div>
</template>

<style scoped>
.ms-grid {
  display: grid;
  grid-template-columns: 40% minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}
.ms-tool {
  position: sticky;
  top: 76px;
  min-width: 0;
  max-height: calc(100vh - 96px);
  overflow-y: auto;
}
.ms-records { min-width: 0; }
@media (max-width: 1080px) {
  .ms-grid { grid-template-columns: 1fr; }
  .ms-tool { position: static; max-height: none; overflow: visible; }
}
</style>
