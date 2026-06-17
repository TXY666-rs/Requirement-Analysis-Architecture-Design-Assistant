import axios from 'axios'
import { useAuthStore } from '@/stores/auth'
import { ElMessage } from 'element-plus'

const api = axios.create({
  baseURL: '',
  timeout: 30000,
})

api.interceptors.request.use((config) => {
  const auth = useAuthStore()
  if (auth.token) {
    config.headers.Authorization = `Bearer ${auth.token}`
  }
  return config
})

// ★ B18 修复：并发请求同时 401 时去重，避免多次 logout + 多次跳转 + 多次 toast
let _isHandling401 = false

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // 只让第一个 401 触发登出与跳转，后续并发的 401 静默丢弃
      if (!_isHandling401) {
        _isHandling401 = true
        const auth = useAuthStore()
        auth.logout()
        ElMessage.error('登录已过期，请重新登录')
        // 用 location 跳转确保彻底重置路由状态
        window.location.href = '/login'
      }
      return Promise.reject(error)
    }
    const msg = error.response?.data?.detail || '请求失败'
    ElMessage.error(msg)
    return Promise.reject(error)
  },
)

export default api
