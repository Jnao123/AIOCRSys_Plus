<script setup>
import { onMounted, onBeforeUnmount, computed, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { SwitchButton, Fold, Expand, Menu as MenuIcon } from '@element-plus/icons-vue'
import AIAssistant from './components/AIAssistant.vue'
import RoleSwitcher from './components/RoleSwitcher.vue'
import Sidebar from './components/Sidebar.vue'
import { useUserStore, useAppStore } from './store'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const appStore = useAppStore()

const PUBLIC_PAGES = ['/login', '/register', '/reset-password', '/forgot-password']
const ROLE_TEXT = { admin: '管理员', teacher: '教师', student: '学生' }

const isLoginPage = computed(() => PUBLIC_PAGES.includes(route.path))

// 响应式断点：<=768 抽屉式侧栏；769-1024 默认折叠
const viewportWidth = ref(window.innerWidth)
const isMobile = computed(() => viewportWidth.value <= 768)
const mobileOpen = ref(false)
const onResize = () => { viewportWidth.value = window.innerWidth }

const sidebarCollapsed = computed(() => !isMobile.value && appStore.sidebarCollapsed)

const toggleSidebar = () => {
  if (isMobile.value) mobileOpen.value = !mobileOpen.value
  else appStore.toggleSidebar()
}

const onKeydown = (e) => {
  if (e.key === 'Escape' && mobileOpen.value) mobileOpen.value = false
}

watch(isMobile, (mobile) => { if (!mobile) mobileOpen.value = false })
watch(() => route.path, () => { mobileOpen.value = false })

onMounted(() => {
  userStore.checkAuth()
  if (viewportWidth.value <= 1024 && viewportWidth.value > 768) appStore.sidebarCollapsed = true
  window.addEventListener('resize', onResize, { passive: true })
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('keydown', onKeydown)
})

const userName = computed(() => userStore.userInfo.name || '用户')
const roleText = computed(() => ROLE_TEXT[userStore.userInfo.role] || '用户')

const handleLogout = () => {
  userStore.logout()
  ElMessage.success('已退出登录')
  router.push('/login')
}
</script>

<template>
  <div v-if="isLoginPage || !userStore.isAuthenticated" class="login-layout">
    <router-view />
  </div>

  <div v-else class="app-root">
    <a href="#main-content" class="skip-link">跳到主要内容</a>

    <header class="app-header">
      <div class="header-left">
        <button
          type="button"
          class="icon-btn"
          :aria-label="isMobile ? '打开导航菜单' : (sidebarCollapsed ? '展开侧边栏' : '收起侧边栏')"
          :aria-expanded="isMobile ? mobileOpen : !sidebarCollapsed"
          aria-controls="app-sidebar"
          @click="toggleSidebar"
        >
          <el-icon :size="18">
            <MenuIcon v-if="isMobile" />
            <Expand v-else-if="sidebarCollapsed" />
            <Fold v-else />
          </el-icon>
        </button>

        <router-link to="/" class="brand" aria-label="综测计算助手 首页">
          <span class="brand-mark" aria-hidden="true">综</span>
          <span class="brand-text">
            <span class="brand-title">综测计算助手</span>
            <span class="brand-subtitle">智能综测评分系统</span>
          </span>
        </router-link>
      </div>

      <div class="header-actions">
        <RoleSwitcher />

        <div class="user-chip">
          <span class="user-avatar" aria-hidden="true">{{ userName.charAt(0) }}</span>
          <span class="user-meta">
            <span class="user-name">{{ userName }}</span>
            <span class="user-role">{{ roleText }}</span>
          </span>
        </div>

        <button type="button" class="logout-btn" aria-label="退出登录" @click="handleLogout">
          <el-icon :size="16"><SwitchButton /></el-icon>
          <span class="logout-text">退出</span>
        </button>
      </div>
    </header>

    <div class="app-body">
      <transition name="fade">
        <div v-if="isMobile && mobileOpen" class="sidebar-backdrop" aria-hidden="true" @click="mobileOpen = false"></div>
      </transition>

      <aside
        id="app-sidebar"
        class="app-sidebar"
        :class="{ 'is-collapsed': sidebarCollapsed, 'is-mobile': isMobile, 'is-open': mobileOpen }"
        aria-label="主导航"
      >
        <Sidebar :collapsed="sidebarCollapsed" @navigate="mobileOpen = false" />
      </aside>

      <main id="main-content" class="app-main" tabindex="-1">
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>

    <AIAssistant />
  </div>
</template>

<style scoped>
.app-root {
  min-height: 100vh;
  background: var(--bg-canvas);
}

.login-layout {
  width: 100%;
  min-height: 100vh;
}

/* ---------- 顶栏：白底 + 细分隔线 ---------- */
.app-header {
  position: sticky;
  top: 0;
  z-index: var(--z-sticky);
  height: var(--header-height);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--spacing-4);
  padding: 0 var(--page-padding);
  background: rgba(255, 255, 255, 0.92);
  border-bottom: 1px solid var(--border-light);
}

@supports (backdrop-filter: blur(8px)) {
  .app-header {
    background: rgba(255, 255, 255, 0.8);
    backdrop-filter: saturate(180%) blur(8px);
  }
}

.header-left,
.header-actions {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
  min-width: 0;
}

.icon-btn {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: var(--radius-lg);
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.icon-btn:hover {
  background: var(--color-gray-100);
  color: var(--text-primary);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--spacing-3);
  min-width: 0;
  color: inherit;
  text-decoration: none;
}

.brand-mark {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-lg);
  background: var(--color-primary-50);
  color: var(--color-primary-600);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: var(--line-height-tight);
  min-width: 0;
}

.brand-title {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--text-primary);
  white-space: nowrap;
}

.brand-subtitle {
  margin-top: 2px;
  font-size: var(--font-size-xs);
  color: var(--text-tertiary);
  white-space: nowrap;
}

.user-chip {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding-left: var(--spacing-3);
  border-left: 1px solid var(--border-light);
}

.user-avatar {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-full);
  background: var(--color-gray-100);
  color: var(--color-gray-700);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
}

.user-meta {
  display: flex;
  flex-direction: column;
  line-height: var(--line-height-tight);
}

.user-name {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--text-primary);
}

.user-role {
  margin-top: 2px;
  font-size: var(--font-size-xs);
  color: var(--text-tertiary);
}

.logout-btn {
  height: 32px;
  display: inline-flex;
  align-items: center;
  gap: var(--spacing-1);
  padding: 0 var(--spacing-3);
  border: 1px solid var(--border-light);
  border-radius: var(--radius-lg);
  background: #fff;
  color: var(--text-secondary);
  font: inherit;
  font-size: var(--font-size-sm);
  cursor: pointer;
  transition: color var(--transition-fast), border-color var(--transition-fast), background-color var(--transition-fast);
}

.logout-btn:hover {
  color: var(--color-error-600);
  border-color: var(--color-error-200);
  background: var(--color-error-50);
}

/* ---------- 主体 ---------- */
.app-body {
  display: flex;
  min-height: calc(100vh - var(--header-height));
}

.app-sidebar {
  position: sticky;
  top: var(--header-height);
  height: calc(100vh - var(--header-height));
  width: var(--sidebar-width);
  flex-shrink: 0;
  background: #fff;
  border-right: 1px solid var(--border-light);
  transition: width var(--transition-normal), transform var(--transition-normal);
  overflow: hidden;
}

.app-sidebar.is-collapsed {
  width: var(--sidebar-collapsed-width);
}

.app-sidebar.is-mobile {
  position: fixed;
  left: 0;
  z-index: var(--z-modal);
  width: min(80vw, var(--sidebar-width));
  transform: translateX(-100%);
  visibility: hidden;
  transition: transform var(--transition-normal), visibility 0s linear var(--transition-normal);
}

.app-sidebar.is-mobile.is-open {
  transform: translateX(0);
  visibility: visible;
  box-shadow: var(--shadow-xl);
  transition: transform var(--transition-normal), visibility 0s;
}

.sidebar-backdrop {
  position: fixed;
  inset: var(--header-height) 0 0 0;
  z-index: var(--z-modal-backdrop);
  background: var(--bg-overlay);
}

.app-main {
  flex: 1;
  min-width: 0;
  outline: none;
}

/* ---------- 过渡 ---------- */
.page-enter-active,
.page-leave-active {
  transition: opacity var(--transition-fast), transform var(--transition-fast);
}

.page-enter-from {
  opacity: 0;
  transform: translateY(4px);
}

.page-leave-to {
  opacity: 0;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity var(--transition-normal);
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

/* ---------- 断点 ---------- */
@media (max-width: 1024px) {
  .brand-subtitle {
    display: none;
  }
}

@media (max-width: 768px) {
  .user-meta,
  .logout-text {
    display: none;
  }

  .user-chip {
    padding-left: var(--spacing-2);
  }

  .logout-btn {
    width: 32px;
    padding: 0;
    justify-content: center;
  }
}

@media (max-width: 480px) {
  .brand-title {
    font-size: var(--font-size-sm);
  }

  .header-actions {
    gap: var(--spacing-2);
  }
}
</style>
