import type { SSEEvent } from '@/types'

export function subscribeProject(
  projectId: string,
  token: string,
  onEvent: (event: SSEEvent) => void,
  onError?: (error: Event) => void,
): EventSource {
  const url = `/api/v2/generate/${projectId}/stream?token=${encodeURIComponent(token)}`
  const source = new EventSource(url)

  source.onmessage = (event) => {
    try {
      const data: SSEEvent = JSON.parse(event.data)
      onEvent(data)
      // 只在最终完成、致命错误或中断时关闭连接
      // graph_paused 不关闭 — 保持流活跃等待恢复
      if (data.event_type === 'completed' || data.event_type === 'error' || data.event_type === 'interrupted') {
        source.close()
      }
    } catch (e) {
      console.error('SSE 解析失败', e)
    }
  }

  source.onerror = () => {
    // 不主动关闭连接 — 让 EventSource 内置重连机制工作
    // 浏览器会自动尝试重连（默认每 3 秒）
    // 只在连接彻底关闭后通知外部
    if (source.readyState === EventSource.CLOSED) {
      onError?.(new Event('SSE connection closed'))
    }
  }

  return source
}
