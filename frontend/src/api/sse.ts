import type { SSEEvent } from '@/types'

/**
 * 订阅项目 SSE 事件流。
 *
 * ★ B19 修复：旧代码注释说"让浏览器自动重连"，但若服务端返回 401/403（token 过期），
 * EventSource 会无限重连失败且 onerror 永远拿不到 readyState=CLOSED，前端无法察觉。
 * 现在：onerror 时用 fetch 探测一次状态码，401/403 触发 onError 让上层登出；
 * 同时限制最大重连次数，避免无限重连。
 */
export function subscribeProject(
  projectId: string,
  token: string,
  onEvent: (event: SSEEvent) => void,
  onError?: (error: Event) => void,
): EventSource {
  const url = `/api/v2/generate/${projectId}/stream?token=${encodeURIComponent(token)}`
  const source = new EventSource(url)

  // ★ B19 修复：重连计数，超过上限则放弃（防止 token 失效后无限重连）
  let errorCount = 0
  const MAX_ERRORS = 5
  let authChecked = false // 一次 SSE 生命周期内只探测一次鉴权，避免风暴

  source.onmessage = (event) => {
    // 收到正常事件说明连接健康，重置错误计数
    errorCount = 0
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

  source.onerror = async () => {
    errorCount += 1

    // ★ B19 修复：连接已关闭（非重连），或错误次数超限，直接终止
    if (source.readyState === EventSource.CLOSED || errorCount >= MAX_ERRORS) {
      // 关闭并通知外部（上层会把会话置为非 generating）
      source.close()
      onError?.(new Event('SSE connection closed'))
      return
    }

    // ★ B19 修复：用 fetch 探测鉴权状态。EventSource 拿不到状态码，
    // 但 token 过期时服务端会返回 401，导致 EventSource 无限重连。
    // 这里在首次出错时探测一次，401/403 触发 onError（上层会登出跳转登录）。
    if (!authChecked) {
      authChecked = true
      try {
        const probe = await fetch(url, { method: 'GET', redirect: 'manual' })
        if (probe.status === 401 || probe.status === 403) {
          source.close()
          onError?.(new Event('SSE auth failed'))
          return
        }
      } catch {
        // fetch 自身失败（网络断开）— 让 EventSource 继续重连
      }
    }
    // 其它情况（网络抖动）— 让 EventSource 内置重连机制工作
  }

  return source
}
