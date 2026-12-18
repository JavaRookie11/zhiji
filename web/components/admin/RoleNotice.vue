<template>
  <div v-if="!canWrite" class="alert alert-warn">
    当前账号为只读角色（{{ adminRoleLabel(admin?.role) }}），仅可查看数据；新建 / 修改 / 下线 / 改价等写操作按钮已隐藏。
  </div>
</template>

<script setup lang="ts">
import { useAdminApi, adminRoleLabel } from '~/composables/useAdminApi'

const { canWrite, admin } = useAdminApi()
</script>
