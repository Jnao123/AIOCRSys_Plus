<script setup>
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useUserStore } from '@/store'
import {
  HomeFilled,
  Upload,
  List,
  DataAnalysis,
  Setting,
  Management,
  User,
  DataLine,
  Monitor,
  Key,
  TrophyBase
} from '@element-plus/icons-vue'

defineProps({
  collapsed: { type: Boolean, default: false }
})
const emit = defineEmits(['navigate'])

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const menuItems = {
  student: [
    { index: '/student/dashboard', title: '首页', icon: HomeFilled },
    { index: '/upload/material', title: '材料上传', icon: Upload },
    { index: '/analysis/material', title: '材料分析', icon: DataAnalysis },
    { index: '/results', title: '结果列表', icon: List }
  ],
  teacher: [
    { index: '/teacher/dashboard', title: '首页', icon: HomeFilled },
    { index: '/upload/score', title: '成绩上传', icon: Upload },
    { index: '/teacher/students', title: '学生列表', icon: User },
    { index: '/analysis/score', title: '成绩分析', icon: DataAnalysis },
    { index: '/teacher/visualization', title: '成绩可视化', icon: DataLine },
    { index: '/teacher/ranking', title: '班级排名', icon: TrophyBase },
    { index: '/results', title: '结果列表', icon: List }
  ],
  admin: [
    { index: '/admin/dashboard', title: '首页', icon: HomeFilled },
    { index: '/upload/rule', title: '规则上传', icon: Upload },
    { index: '/admin/comprehensive-score-config', title: '综测配置', icon: Setting },
    { index: '/admin/database', title: '数据库管理', icon: Management },
    { index: '/admin/license', title: '授权码管理', icon: Key },
    { index: '/admin/system-monitor', title: '系统监控', icon: Monitor },
    { index: '/results', title: '结果列表', icon: List }
  ]
}

const currentMenuItems = computed(() => menuItems[userStore.userInfo.role] || [])
const activeMenu = computed(() => route.path)

const handleSelect = (index) => {
  router.push(index)
  emit('navigate')
}
</script>

<template>
  <nav class="sidebar" :class="{ 'is-collapsed': collapsed }">
    <el-menu
      :default-active="activeMenu"
      :collapse="collapsed"
      :collapse-transition="false"
      class="sidebar-menu"
      @select="handleSelect"
    >
      <el-menu-item
        v-for="item in currentMenuItems"
        :key="item.index"
        :index="item.index"
      >
        <el-icon><component :is="item.icon" /></el-icon>
        <template #title>{{ item.title }}</template>
      </el-menu-item>
    </el-menu>
  </nav>
</template>

<style scoped>
.sidebar {
  width: 100%;
  height: 100%;
  overflow-y: auto;
  padding: var(--spacing-3) 0;
}

.sidebar-menu,
.sidebar-menu.el-menu--collapse {
  width: 100%;
  border-right: none;
  background: transparent;
}

.sidebar-menu :deep(.el-menu-item) {
  position: relative;
  height: 40px;
  line-height: 40px;
  margin: 2px var(--spacing-3);
  padding: 0 var(--spacing-3) !important;
  border-radius: var(--radius-lg);
  color: var(--text-secondary);
  font-size: var(--font-size-sm);
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.sidebar-menu :deep(.el-menu-item .el-icon) {
  font-size: 18px;
  margin-right: var(--spacing-3);
  color: var(--text-tertiary);
  transition: color var(--transition-fast);
}

.sidebar-menu :deep(.el-menu-item:hover) {
  background: var(--color-gray-100);
  color: var(--text-primary);
}

.sidebar-menu :deep(.el-menu-item.is-active) {
  background: var(--color-primary-50);
  color: var(--color-primary-700);
  font-weight: var(--font-weight-medium);
}

.sidebar-menu :deep(.el-menu-item.is-active .el-icon) {
  color: var(--color-primary-600);
}

.sidebar-menu :deep(.el-menu-item:focus-visible) {
  outline: none;
  box-shadow: var(--focus-ring);
}

/* 折叠态：图标居中 */
.is-collapsed .sidebar-menu :deep(.el-menu-item) {
  justify-content: center;
  padding: 0 !important;
}

.is-collapsed .sidebar-menu :deep(.el-menu-item .el-icon) {
  margin-right: 0;
}
</style>
