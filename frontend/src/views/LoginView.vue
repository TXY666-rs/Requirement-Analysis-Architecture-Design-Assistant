<template>
  <div class="login-page">
    <!-- Left: Visual -->
    <div class="login-visual">
      <div class="visual-bg">
        <div class="gradient-orb orb-1"></div>
        <div class="gradient-orb orb-2"></div>
        <div class="gradient-orb orb-3"></div>
      </div>
      <div class="visual-content">
        <div class="brand">
          <svg class="brand-icon" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M12 2L2 7L12 12L22 7L12 2Z" fill="url(#logo-grad)" />
            <path d="M2 17L12 22L22 17" stroke="url(#logo-grad)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M2 12L12 17L22 12" stroke="url(#logo-grad)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity="0.6" />
            <defs>
              <linearGradient id="logo-grad" x1="2" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse">
                <stop stop-color="#6366f1" />
                <stop offset="1" stop-color="#a855f7" />
              </linearGradient>
            </defs>
          </svg>
          <h1 class="brand-name">FullStack AI</h1>
        </div>
        <p class="brand-tagline">多 Agent 协作<br />智能代码生成平台</p>
        <div class="features">
          <div class="feature">
            <div class="feature-icon">⚡</div>
            <span>10 个专业 Agent 协作</span>
          </div>
          <div class="feature">
            <div class="feature-icon">🎯</div>
            <span>自然语言描述需求</span>
          </div>
          <div class="feature">
            <div class="feature-icon">🚀</div>
            <span>一键生成可运行项目</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Right: Form -->
    <div class="login-form-section">
      <div class="form-container">
        <div class="form-header">
          <h2>{{ activeTab === 'login' ? '欢迎回来' : '创建账号' }}</h2>
          <p>{{ activeTab === 'login' ? '登录以继续使用' : '注册开始使用 AI 助手' }}</p>
        </div>

        <el-tabs v-model="activeTab" class="auth-tabs">
          <el-tab-pane label="登录" name="login">
            <el-form :model="loginForm" @submit.prevent="handleLogin" label-position="top" class="auth-form">
              <el-form-item label="用户名">
                <el-input
                  v-model="loginForm.username"
                  placeholder="输入用户名"
                  size="large"
                  prefix-icon="User"
                />
              </el-form-item>
              <el-form-item label="密码">
                <el-input
                  v-model="loginForm.password"
                  type="password"
                  placeholder="输入密码"
                  size="large"
                  prefix-icon="Lock"
                  show-password
                />
              </el-form-item>
              <el-button
                type="primary"
                :loading="loading"
                @click="handleLogin"
                size="large"
                class="submit-btn"
              >
                登录
              </el-button>
            </el-form>
          </el-tab-pane>

          <el-tab-pane label="注册" name="register">
            <el-form :model="registerForm" @submit.prevent="handleRegister" label-position="top" class="auth-form">
              <el-form-item label="用户名">
                <el-input
                  v-model="registerForm.username"
                  placeholder="选择一个用户名"
                  size="large"
                  prefix-icon="User"
                />
              </el-form-item>
              <el-form-item label="邮箱">
                <el-input
                  v-model="registerForm.email"
                  placeholder="your@email.com"
                  size="large"
                  prefix-icon="Message"
                />
              </el-form-item>
              <el-form-item label="密码">
                <el-input
                  v-model="registerForm.password"
                  type="password"
                  placeholder="至少 6 个字符"
                  size="large"
                  prefix-icon="Lock"
                  show-password
                />
              </el-form-item>
              <el-button
                type="primary"
                :loading="loading"
                @click="handleRegister"
                size="large"
                class="submit-btn"
              >
                创建账号
              </el-button>
            </el-form>
          </el-tab-pane>
        </el-tabs>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const activeTab = ref('login')
const loading = ref(false)

const loginForm = reactive({ username: '', password: '' })
const registerForm = reactive({ username: '', email: '', password: '' })

async function handleLogin() {
  loading.value = true
  try {
    await auth.login(loginForm.username, loginForm.password)
    ElMessage.success('登录成功')
    router.push('/')
  } catch {} finally {
    loading.value = false
  }
}

async function handleRegister() {
  loading.value = true
  try {
    await auth.register(registerForm.username, registerForm.email, registerForm.password)
    ElMessage.success('注册成功')
    router.push('/')
  } catch {} finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* === Left Visual === */
.login-visual {
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.visual-bg {
  position: absolute;
  inset: 0;
  background: var(--color-bg-primary);
}

.gradient-orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(80px);
  opacity: 0.6;
}

.orb-1 {
  width: 400px;
  height: 400px;
  background: #6366f1;
  top: -100px;
  left: -100px;
  animation: float 8s ease-in-out infinite;
}

.orb-2 {
  width: 300px;
  height: 300px;
  background: #a855f7;
  bottom: -50px;
  right: -50px;
  animation: float 10s ease-in-out infinite reverse;
}

.orb-3 {
  width: 200px;
  height: 200px;
  background: #ec4899;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  animation: float 12s ease-in-out infinite;
}

@keyframes float {
  0%, 100% { transform: translate(0, 0); }
  50% { transform: translate(20px, -20px); }
}

.visual-content {
  position: relative;
  z-index: 1;
  text-align: center;
  padding: var(--space-8);
}

.brand {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-4);
  margin-bottom: var(--space-8);
}

.brand-icon {
  width: 48px;
  height: 48px;
}

.brand-name {
  font-size: var(--text-3xl);
  font-weight: var(--weight-bold);
  background: var(--gradient-accent);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.brand-tagline {
  font-size: var(--text-xl);
  color: var(--color-text-secondary);
  line-height: var(--leading-relaxed);
  margin-bottom: var(--space-12);
}

.features {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.feature {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  background: rgba(255, 255, 255, 0.05);
  border-radius: var(--radius-lg);
  backdrop-filter: blur(8px);
}

.feature-icon {
  font-size: var(--text-xl);
}

.feature span {
  color: var(--color-text-primary);
  font-size: var(--text-base);
}

/* === Right Form === */
.login-form-section {
  width: 480px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-bg-secondary);
  border-left: 1px solid var(--color-border);
}

.form-container {
  width: 100%;
  max-width: 360px;
  padding: var(--space-8);
}

.form-header {
  margin-bottom: var(--space-8);
}

.form-header h2 {
  font-size: var(--text-2xl);
  font-weight: var(--weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.form-header p {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.auth-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.auth-form :deep(.el-form-item__label) {
  color: var(--color-text-secondary) !important;
  font-size: var(--text-sm) !important;
  font-weight: var(--weight-medium) !important;
}

.submit-btn {
  width: 100%;
  height: 44px;
  font-size: var(--text-base);
  font-weight: var(--weight-semibold);
  background: var(--gradient-accent) !important;
  border: none !important;
  transition: opacity var(--transition-fast);
}

.submit-btn:hover {
  opacity: 0.9;
}

/* Tabs Override */
.auth-tabs :deep(.el-tabs__header) {
  margin-bottom: var(--space-6);
}

.auth-tabs :deep(.el-tabs__item) {
  font-size: var(--text-base);
  font-weight: var(--weight-medium);
}

/* === Responsive === */
@media (max-width: 768px) {
  .login-visual {
    display: none;
  }

  .login-form-section {
    width: 100%;
    border-left: none;
  }
}
</style>
