<template>
  <div class="forbidden-page">
    <el-result icon="warning" title="403" sub-title="当前角色无权访问该页面，或登录状态已发生变化。">
      <template #extra>
        <el-button type="primary" @click="goHome">返回角色首页</el-button>
        <el-button @click="goBack">返回上一页</el-button>
      </template>
    </el-result>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useUserStore } from '@/store'
import { getRoleHome } from '@/utils/role-home'

const router = useRouter()
const userStore = useUserStore()
const goHome = () => router.push(getRoleHome(userStore.userInfo.role))
const goBack = () => router.go(-1)
</script>

<style scoped>
.forbidden-page { display: grid; place-items: center; min-height: 60vh; padding: var(--page-padding); }
.forbidden-page :deep(.el-result__title p) { font-size: 42px; color: var(--color-primary-700); }
</style>
