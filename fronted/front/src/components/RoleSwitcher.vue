<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/store'
import { ElMessage } from 'element-plus'
import { User, Avatar, Management, ArrowDown, Check } from '@element-plus/icons-vue'

const router = useRouter()
const userStore = useUserStore()

// 开发模式配置
const DISABLE_AUTH = import.meta.env.VITE_DISABLE_AUTH === 'true'

// 角色选项
const roleOptions = [
  {
    value: 'student',
    label: '学生',
    icon: User,
    color: 'var(--color-primary-600)',
    dashboard: '/student/dashboard',
    description: '查看成绩、上传证书'
  },
  {
    value: 'teacher',
    label: '教师',
    icon: Avatar,
    color: 'var(--color-success-600)',
    dashboard: '/teacher/dashboard',
    description: '管理班级、录入成绩'
  },
  {
    value: 'admin',
    label: '管理员',
    icon: Management,
    color: 'var(--color-warning-600)',
    dashboard: '/admin/dashboard',
    description: '系统管理、规则配置'
  }
]

// 当前角色
const currentRole = computed(() => userStore.userInfo.role)

// 获取当前角色信息
const currentRoleInfo = computed(() => {
  return roleOptions.find(r => r.value === currentRole.value)
})

// 切换角色
const switchRole = (role) => {
  if (role === currentRole.value) {
    return
  }
  
  const roleInfo = roleOptions.find(r => r.value === role)
  
  // 更新用户信息
  userStore.switchRole({
    id: `dev_${role}`,
    username: `dev_${role}`,
    name: `开发模式 - ${roleInfo.label}`,
    role: role,
    roleName: roleInfo.label
  })
  
  // 跳转到对应的仪表盘
  router.push(roleInfo.dashboard)
  
  ElMessage.success(`已切换为 ${roleInfo.label} 身份`)
}

// 是否显示组件（仅在开发模式下显示）
const showSwitcher = computed(() => DISABLE_AUTH)
</script>

<template>
  <div v-if="showSwitcher" class="role-switcher">
    <el-dropdown trigger="click" placement="bottom-end" @command="switchRole">
      <button type="button" class="current-role" :aria-label="`切换身份，当前：${currentRoleInfo?.label}`">
        <el-icon :style="{ color: currentRoleInfo?.color }">
          <component :is="currentRoleInfo?.icon" />
        </el-icon>
        <span class="role-text">{{ currentRoleInfo?.label }}</span>
        <el-icon class="arrow-icon"><ArrowDown /></el-icon>
      </button>

      <template #dropdown>
        <el-dropdown-menu>
          <div class="dropdown-header">
            <el-tag type="warning" size="small" effect="plain">开发模式</el-tag>
            <span>快速切换身份</span>
          </div>

          <el-dropdown-item
            v-for="role in roleOptions"
            :key="role.value"
            :command="role.value"
            :disabled="role.value === currentRole"
            :class="{ 'is-active': role.value === currentRole }"
          >
            <div class="role-option">
              <el-icon :style="{ color: role.color }">
                <component :is="role.icon" />
              </el-icon>
              <div class="role-info">
                <div class="role-name">{{ role.label }}</div>
                <div class="role-desc">{{ role.description }}</div>
              </div>
              <el-icon v-if="role.value === currentRole" class="check-icon"><Check /></el-icon>
            </div>
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </div>
</template>

<style scoped>
.role-switcher {
  display: flex;
  align-items: center;
}

.current-role {
  display: inline-flex;
  align-items: center;
  gap: var(--spacing-2);
  height: 36px;
  padding: 0 var(--spacing-3);
  background: transparent;
  border: 1px solid var(--border-light);
  border-radius: var(--radius-lg);
  color: var(--text-primary);
  cursor: pointer;
  transition: background-color var(--transition-fast), border-color var(--transition-fast);
}

.current-role:hover {
  background: var(--color-gray-50);
  border-color: var(--border-default);
}

.current-role:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.role-text {
  font-size: var(--font-size-sm);
}

.arrow-icon {
  color: var(--text-tertiary);
  font-size: 12px;
}

.dropdown-header {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-3) var(--spacing-4) var(--spacing-2);
  margin-bottom: var(--spacing-1);
  border-bottom: 1px solid var(--border-light);
  font-size: var(--font-size-xs);
  color: var(--text-secondary);
}

.role-option {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
  min-width: 240px;
  padding: var(--spacing-1) 0;
}

.role-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.role-name {
  font-size: var(--font-size-sm);
  color: var(--text-primary);
}

.role-desc {
  font-size: var(--font-size-xs);
  color: var(--text-tertiary);
}

.check-icon {
  color: var(--color-primary-600);
}

:deep(.el-dropdown-menu__item) {
  padding: var(--spacing-2) var(--spacing-4);
}

:deep(.el-dropdown-menu__item.is-active) {
  background: var(--color-primary-50);
}

:deep(.el-dropdown-menu__item.is-disabled) {
  cursor: default;
  opacity: 1;
}

@media (max-width: 640px) {
  .role-text {
    display: none;
  }

  .current-role {
    padding: 0 var(--spacing-2);
  }

  .role-option {
    min-width: 200px;
  }
}
</style>

