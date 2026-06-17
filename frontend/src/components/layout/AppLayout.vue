<template>
  <div class="app-layout">
    <!-- Mobile Overlay：点击关闭侧边栏 -->
    <div
      v-if="sidebarOpen"
      class="sidebar-overlay"
      @click="sidebarOpen = false"
    />

    <!-- Sidebar -->
    <aside class="sidebar" :class="{ collapsed: sidebarCollapsed, open: sidebarOpen }">
      <!-- Logo -->
      <div class="sidebar-logo" @click="goHome">
        <div class="logo-icon">
          <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M12 2L2 7L12 12L22 7L12 2Z" fill="url(#gradient)" />
            <path d="M2 17L12 22L22 17" stroke="url(#gradient)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M2 12L12 17L22 12" stroke="url(#gradient)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity="0.6" />
            <defs>
              <linearGradient id="gradient" x1="2" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse">
                <stop stop-color="#6366f1" />
                <stop offset="1" stop-color="#a855f7" />
              </linearGradient>
            </defs>
          </svg>
        </div>
        <transition name="fade">
          <span v-if="!sidebarCollapsed" class="logo-text">FullStack AI</span>
        </transition>
      </div>

      <!-- Navigation -->
      <nav class="sidebar-nav">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: isActive(item.path) }"
          @click="closeMobileSidebar"
        >
          <el-icon :size="20"><component :is="item.icon" /></el-icon>
          <transition name="fade">
            <span v-if="!sidebarCollapsed" class="nav-label">{{ item.label }}</span>
          </transition>
        </router-link>
      </nav>

      <!-- Bottom Actions -->
      <div class="sidebar-footer">
        <div class="nav-item user-info" @click="goModels">
          <el-icon :size="20"><Setting /></el-icon>
          <transition name="fade">
            <span v-if="!sidebarCollapsed" class="nav-label">{{ auth.user?.username || '设置' }}</span>
          </transition>
        </div>
        <div class="nav-item" @click="handleLogout">
          <el-icon :size="20"><SwitchButton /></el-icon>
          <transition name="fade">
            <span v-if="!sidebarCollapsed" class="nav-label">退出登录</span>
          </transition>
        </div>
      </div>

      <!-- Collapse Toggle（桌面端） -->
      <button class="sidebar-toggle" @click="sidebarCollapsed = !sidebarCollapsed">
        <el-icon :size="16">
          <Fold v-if="!sidebarCollapsed" />
          <Expand v-else />
        </el-icon>
      </button>
    </aside>

    <!-- Main Content -->
    <main class="main-content">
      <!-- Mobile Topbar：含汉堡按钮 -->
      <div class="mobile-topbar">
        <button class="hamburger" @click="sidebarOpen = !sidebarOpen" aria-label="切换菜单">
          <el-icon :size="22"><Expand /></el-icon>
        </button>
        <span class="mobile-topbar-title">FullStack AI</span>
      </div>
      <router-view v-slot="{ Component }">
        <transition name="page" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const sidebarCollapsed = ref(false)
// ★ B11 修复：移动端侧边栏开合状态（桌面端始终可见，不依赖此值）
const sidebarOpen = ref(false)

const navItems = [
  { path: '/', label: '项目', icon: 'Folder' },
  { path: '/chat', label: '新建对话', icon: 'ChatDotRound' },
  { path: '/knowledge', label: '知识库', icon: 'Collection' },
  { path: '/models', label: '模型配置', icon: 'Setting' },
]

function isActive(path: string) {
  if (path === '/') return route.path === '/'
  return route.path.startsWith(path)
}

// ★ B11 修复：移动端点击导航项后关闭侧边栏
function closeMobileSidebar() {
  sidebarOpen.value = false
}

function goHome() {
  router.push('/')
  closeMobileSidebar()
}

function goModels() {
  router.push('/models')
  closeMobileSidebar()
}

function handleLogout() {
  auth.logout()
  router.push('/login')
}

// ★ B11 修复：路由切换时关闭移动端侧边栏（如点 logo、浏览器前进/后退）
watch(() => route.path, () => {
  sidebarOpen.value = false
})
</script>

<style scoped>
.app-layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* === Sidebar === */
.sidebar {
  width: var(--sidebar-width);
  background: var(--color-bg-secondary);
  border-right: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  transition: width var(--transition-base);
  position: relative;
  z-index: var(--z-sticky);
}

.sidebar.collapsed {
  width: var(--sidebar-collapsed);
}

/* Logo */
.sidebar-logo {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-5) var(--space-4);
  cursor: pointer;
  transition: opacity var(--transition-fast);
}

.sidebar-logo:hover {
  opacity: 0.8;
}

.logo-icon {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
}

.logo-icon svg {
  width: 100%;
  height: 100%;
}

.logo-text {
  font-size: var(--text-lg);
  font-weight: var(--weight-bold);
  background: var(--gradient-accent);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  white-space: nowrap;
}

/* Navigation */
.sidebar-nav {
  flex: 1;
  padding: var(--space-2) var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.nav-item {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-3);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  text-decoration: none;
  transition: all var(--transition-fast);
  cursor: pointer;
  white-space: nowrap;
}

.nav-item:hover {
  color: var(--color-text-primary);
  background: var(--color-surface-hover);
}

.nav-item.active {
  color: var(--color-accent);
  background: var(--color-accent-subtle);
}

.nav-item.active .el-icon {
  color: var(--color-accent);
}

.nav-label {
  font-size: var(--text-sm);
  font-weight: var(--weight-medium);
}

/* Footer */
.sidebar-footer {
  padding: var(--space-3);
  border-top: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.user-info {
  opacity: 0.8;
}

/* Collapse Toggle */
.sidebar-toggle {
  position: absolute;
  right: -12px;
  top: 50%;
  transform: translateY(-50%);
  width: 24px;
  height: 24px;
  border-radius: var(--radius-full);
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all var(--transition-fast);
  z-index: 1;
}

.sidebar-toggle:hover {
  background: var(--color-surface-hover);
  color: var(--color-text-primary);
  border-color: var(--color-border-hover);
}

/* === Main Content === */
.main-content {
  flex: 1;
  overflow-y: auto;
  background: var(--color-bg-primary);
}

/* === Mobile Topbar === */
.mobile-topbar {
  display: none; /* 默认隐藏，768px 以下显示 */
}

.hamburger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border: none;
  background: transparent;
  color: var(--color-text-primary);
  cursor: pointer;
  border-radius: var(--radius-md);
  transition: background var(--transition-fast);
}

.hamburger:hover {
  background: var(--color-surface-hover);
}

.mobile-topbar-title {
  font-size: var(--text-lg);
  font-weight: var(--weight-bold);
  background: var(--gradient-accent);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

/* === Mobile Sidebar Overlay === */
.sidebar-overlay {
  display: none; /* 默认隐藏，768px 以下显示 */
}

/* === Transitions === */
.fade-enter-active,
.fade-leave-active {
  transition: opacity var(--transition-fast);
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.page-enter-active {
  transition: all var(--transition-slow);
}

.page-leave-active {
  transition: all var(--transition-fast);
}

.page-enter-from {
  opacity: 0;
  transform: translateY(8px);
}

.page-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

/* === Responsive === */
@media (max-width: 768px) {
  /* 移动端侧边栏变为抽屉：默认隐藏，.open 时滑入 */
  .sidebar {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    z-index: var(--z-modal);
    transform: translateX(-100%);
    transition: transform var(--transition-base);
  }

  /* ★ B11 修复：模板现在会切换 .open 类，移动端可以正常打开侧边栏 */
  .sidebar.open {
    transform: translateX(0);
  }

  /* 移动端始终展开宽度（没有折叠态），由抽屉模式控制可见性 */
  .sidebar.collapsed {
    width: var(--sidebar-width);
  }

  .sidebar-toggle {
    display: none;
  }

  /* 遮罩层：移动端可见 */
  .sidebar-overlay {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.5);
    z-index: calc(var(--z-modal) - 1);
    animation: fade-in var(--transition-fast);
  }

  @keyframes fade-in {
    from { opacity: 0; }
    to { opacity: 1; }
  }

  /* 顶部栏：含汉堡按钮 */
  .mobile-topbar {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-3) var(--space-4);
    background: var(--color-bg-secondary);
    border-bottom: 1px solid var(--color-border);
    position: sticky;
    top: 0;
    z-index: var(--z-sticky);
  }
}
</style>
