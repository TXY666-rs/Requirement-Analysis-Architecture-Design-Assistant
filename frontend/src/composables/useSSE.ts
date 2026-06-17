import { useProjectStore } from '@/stores/project'
import { useAuthStore } from '@/stores/auth'
import { subscribeProject } from '@/api/sse'

export function useSSE() {
  const projectStore = useProjectStore()
  const authStore = useAuthStore()

  /**
   * 为指定项目启动 SSE 订阅。
   * 事件通过 projectStore.handleEvent 路由到正确的会话，
   * 因此即使切走到其他会话，事件仍会更新原会话的状态。
   */
  function startSSE(projectId: string) {
    // 如果该会话已有活跃 SSE，不重复订阅
    const existing = projectStore.sessions[projectId]
    if (existing?.eventSource) return

    // 标记会话为 generating
    if (projectStore.sessions[projectId]) {
      projectStore.sessions[projectId].isGenerating = true
    }

    const source = subscribeProject(
      projectId,
      authStore.token,
      (event) => projectStore.handleEvent(event),
      (err) => {
        // onError: SSE 连接彻底关闭或鉴权失败
        const s = projectStore.sessions[projectId]
        if (s) {
          s.isGenerating = false
          s.eventSource = null
        }
        // ★ B19 修复：鉴权失败时登出跳转（与 api/index.ts 401 处理对齐）
        if (err.type === 'SSE auth failed') {
          authStore.logout()
          window.location.href = '/login'
        }
      },
    )

    projectStore.setEventSource(projectId, source)
  }

  /** 停止当前会话的 SSE */
  function stopSSE() {
    projectStore.pauseCurrentSSE()
  }

  /** 停止指定会话的 SSE */
  function stopSSEFor(projectId: string) {
    projectStore.closeSSE(projectId)
  }

  return { startSSE, stopSSE, stopSSEFor }
}
