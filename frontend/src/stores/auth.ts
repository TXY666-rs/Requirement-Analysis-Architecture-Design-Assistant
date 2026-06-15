import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { login as loginApi, register as registerApi } from '@/api/auth'
import type { User } from '@/types'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('token') || '')
  const user = ref<User | null>(null)

  const isLoggedIn = computed(() => !!token.value)

  async function login(username: string, password: string) {
    const { data } = await loginApi({ username, password })
    token.value = data.access_token
    localStorage.setItem('token', data.access_token)
    // 解析 user from token
    try {
      const payload = JSON.parse(atob(data.access_token.split('.')[1]))
      user.value = { user_id: parseInt(payload.sub), username: payload.username }
    } catch {}
  }

  async function register(username: string, email: string, password: string) {
    const { data } = await registerApi({ username, email, password })
    token.value = data.access_token
    localStorage.setItem('token', data.access_token)
    try {
      const payload = JSON.parse(atob(data.access_token.split('.')[1]))
      user.value = { user_id: parseInt(payload.sub), username: payload.username }
    } catch {}
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem('token')
  }

  // 初始化时解析 token
  if (token.value) {
    try {
      const payload = JSON.parse(atob(token.value.split('.')[1]))
      user.value = { user_id: parseInt(payload.sub), username: payload.username }
    } catch {
      token.value = ''
      localStorage.removeItem('token')
    }
  }

  return { token, user, isLoggedIn, login, register, logout }
})
